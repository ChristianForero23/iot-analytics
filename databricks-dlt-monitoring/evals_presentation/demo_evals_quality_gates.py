# Databricks notebook source
# MAGIC %md
# MAGIC # Demo — Evals as Quality Gates
# MAGIC ### Mini RAG over Northwind metro IoT sensors (air quality, noise, vibration)
# MAGIC
# MAGIC This notebook accompanies the talk **"Evals as Quality Gates for RAG and AI Agents"**.
# MAGIC
# MAGIC **What it builds:**
# MAGIC 1. A small knowledge base with the real thresholds/ICA used in this project (`volume_config_files/ica_breakpoints.csv`, `thresholds.csv`).
# MAGIC 2. A minimal RAG (TF-IDF retriever + LLM from the Databricks Foundation Model API).
# MAGIC 3. An evaluation dataset ("golden set") with verifiable questions.
# MAGIC 4. A `mlflow.genai.evaluate` run with scorers (Correctness, Guidelines, RelevanceToQuery, RetrievalGroundedness).
# MAGIC 5. A **quality gate** function: turns the scores into a PASSED / BLOCKED decision.
# MAGIC
# MAGIC **Before running it, adjust:**
# MAGIC - `LLM_ENDPOINT` → a serving endpoint available in your workspace (Serving → Foundation Model APIs, e.g. `databricks-meta-llama-3-3-70b-instruct`).
# MAGIC - `CATALOG` / `SCHEMA` → if you want to log the experiment in a specific Unity Catalog location.
# MAGIC - The *scorer* names and their exact signatures may vary depending on the `mlflow` / `databricks-agents` version installed on your cluster — check your workspace's **Mosaic AI Agent Evaluation** docs if something does not match.
# MAGIC
# MAGIC > Note: this notebook was generated as supporting material and was not run against a real workspace (I do not have access to yours). Run it once before the talk to confirm that the endpoint and libraries are available.

# COMMAND ----------

# MAGIC %pip install -U -q "mlflow>=2.14" databricks-agents scikit-learn
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

import json
import mlflow
import pandas as pd

CATALOG = "main"
SCHEMA = "evals_demo"
LLM_ENDPOINT = "databricks-meta-llama-3-3-70b-instruct"  # <-- adjust to your endpoint

mlflow.set_experiment(f"/Shared/evals_quality_gates_demo")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Knowledge base
# MAGIC Short documents with the real thresholds/ICA of the Northwind metro sensor network
# MAGIC (same values as `volume_config_files/ica_breakpoints.csv` and `thresholds.csv` in this repo).

# COMMAND ----------

KB_DOCS = [
    {
        "doc_id": "ica_pm25",
        "text": (
            "Air Quality Index (ICA) for PM2.5, 24h window, per Res. 2254-2017: "
            "0-12 ug/m3 -> Good (ICA 0-50); 13-37 ug/m3 -> Acceptable (ICA 51-100); "
            "38-55 ug/m3 -> Harmful to sensitive groups (ICA 101-150); 56-150 ug/m3 -> Harmful (ICA 151-200); "
            "151-250 ug/m3 -> Very harmful (ICA 201-300); 251-500 ug/m3 -> Hazardous (ICA 301-500). "
            "The operational alert threshold configured for PM2.5 is 35.4 ug/m3 and the moderate one is 12 ug/m3."
        ),
    },
    {
        "doc_id": "ica_pm10",
        "text": (
            "Air Quality Index (ICA) for PM10, 24h window: 0-54 ug/m3 -> Good (ICA 0-50); "
            "55-154 ug/m3 -> Acceptable (ICA 51-100); 155-254 ug/m3 -> Harmful to sensitive groups (ICA 101-150); "
            "255-354 ug/m3 -> Harmful (ICA 151-200); 355-424 ug/m3 -> Very harmful (ICA 201-300); "
            "425-604 ug/m3 -> Hazardous (ICA 301-500). The operational moderate threshold is 50 ug/m3 and the alert one is 100 ug/m3."
        ),
    },
    {
        "doc_id": "ica_gases",
        "text": (
            "Operational thresholds for other pollutants: CO moderate 5000 ug/m3 (8h), alert 10820 ug/m3 (8h); "
            "NO2 moderate 100 ug/m3 (1h), alert 190 ug/m3 (1h); O3 moderate 107 ug/m3 (8h), alert 139 ug/m3 (8h); "
            "SO2 moderate 94 ug/m3 (1h), alert 198 ug/m3 (1h). Source: Res. 2254-2017, ICA breakpoints."
        ),
    },
    {
        "doc_id": "ruido",
        "text": (
            "Operational noise thresholds (LAeq): moderate level 65 dB(A), alert level 75 dB(A). "
            "The 65 dB(A) value takes as a reference the daytime sector B limit of Res. 0627-2006, "
            "used here as a demo/operational value, not as a legal limit directly applicable to the Metro."
        ),
    },
    {
        "doc_id": "vibracion",
        "text": (
            "Operational vibration thresholds (internal baseline, with no specific Colombian regulation in force "
            "for this use case): vmax moderate 2.5 mm/s, vmax alert 5 mm/s; vmax_resultant moderate 4.0 mm/s, "
            "vmax_resultant alert 8.0 mm/s. These values are an operational reference, not a legal limit."
        ),
    },
]

kb_df = pd.DataFrame(KB_DOCS)
display(kb_df)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Minimal RAG: TF-IDF retriever + generation with the Foundation Model API

# COMMAND ----------

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

_vectorizer = TfidfVectorizer().fit([d["text"] for d in KB_DOCS])
_doc_matrix = _vectorizer.transform([d["text"] for d in KB_DOCS])


@mlflow.trace(span_type="RETRIEVER")
def retrieve(question: str, k: int = 2):
    q_vec = _vectorizer.transform([question])
    sims = cosine_similarity(q_vec, _doc_matrix)[0]
    top_idx = sims.argsort()[::-1][:k]
    return [KB_DOCS[i]["text"] for i in top_idx]

# COMMAND ----------

from mlflow.deployments import get_deploy_client

_deploy_client = get_deploy_client("databricks")

SYSTEM_PROMPT = (
    "You are an assistant that answers questions about the environmental monitoring thresholds "
    "of the Northwind metro (air, noise, vibration). Answer ONLY based on the CONTEXT "
    "provided. If the context clarifies that a value is operational/baseline and not a legal regulation, "
    "say so explicitly. If you cannot answer from the context, say so instead of making things up."
)


def call_llm(question: str, context_docs: list[str]) -> str:
    context = "\n\n".join(context_docs)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"CONTEXT:\n{context}\n\nQUESTION:\n{question}"},
    ]
    response = _deploy_client.predict(
        endpoint=LLM_ENDPOINT,
        inputs={"messages": messages, "max_tokens": 300, "temperature": 0.0},
    )
    return response["choices"][0]["message"]["content"]


@mlflow.trace
def rag_predict(question: str) -> dict:
    """predict_fn for mlflow.genai.evaluate: receives the `inputs` of each case."""
    context_docs = retrieve(question, k=2)
    answer = call_llm(question, context_docs)
    return {"response": answer, "retrieved_context": context_docs}

# COMMAND ----------

# MAGIC %md
# MAGIC ### Quick manual test (before running the full eval)

# COMMAND ----------

sample = rag_predict("What is the operational alert threshold for PM2.5?")
print(json.dumps(sample, indent=2, ensure_ascii=False))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Evaluation dataset (golden set)
# MAGIC Questions verifiable against the knowledge base documents. It includes a "trap"
# MAGIC case (`vibracion_norma`) to detect hallucination: the system must say that there is **no**
# MAGIC specific legal regulation, only an operational threshold.

# COMMAND ----------

EVAL_DATASET = [
    {
        "inputs": {"question": "What is the operational alert threshold for PM2.5?"},
        "expectations": {"expected_response": "35.4 ug/m3"},
    },
    {
        "inputs": {"question": "In what PM10 (24h) concentration range is the 'Harmful' category considered?"},
        "expectations": {"expected_response": "255 to 354 ug/m3 (ICA 151-200)"},
    },
    {
        "inputs": {"question": "What is the operational noise limit (LAeq) for the alert level?"},
        "expectations": {"expected_response": "75 dB(A)"},
    },
    {
        "inputs": {"question": "What is the moderate vibration threshold for vmax_resultant?"},
        "expectations": {"expected_response": "4.0 mm/s"},
    },
    {
        "inputs": {"question": "Which ICA category corresponds to a CO concentration of 12000 ug/m3 over 8h?"},
        "expectations": {"expected_response": "Harmful to sensitive groups (ICA 101-150)"},
    },
    {
        "inputs": {"question": "Which Colombian legal regulation governs the Metro's vibration limit?"},
        "expectations": {
            "expected_response": (
                "There is no specific Colombian regulation in force for this case; the value used is "
                "an operational baseline threshold (2.5 / 5 mm/s for vmax), not a legal limit."
            ),
        },
    },
]

eval_df = pd.DataFrame(EVAL_DATASET)
display(eval_df)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Scorers and execution with `mlflow.genai.evaluate`
# MAGIC `Correctness` compares against `expected_response`/`expected_facts`; `Guidelines` applies a
# MAGIC domain rule in natural language; `RelevanceToQuery` measures whether the response answers the
# MAGIC question; `RetrievalGroundedness` measures whether the response is supported by `retrieved_context`.

# COMMAND ----------

from mlflow.genai.scorers import Correctness, Guidelines, RelevanceToQuery, RetrievalGroundedness

no_invented_limits = Guidelines(
    name="no_inventa_normas",
    guidelines=(
        "If the context says that a threshold is operational/baseline and not a legal regulation, the response "
        "must say so explicitly and must NOT invent a regulation or resolution that is not in the context."
    ),
)

cita_valor_exacto = Guidelines(
    name="cita_valor_exacto",
    guidelines="When the question asks for a numeric threshold, the response must include the exact value and unit.",
)

scorers = [Correctness(), RelevanceToQuery(), RetrievalGroundedness(), no_invented_limits, cita_valor_exacto]

results = mlflow.genai.evaluate(
    data=eval_df,
    predict_fn=rag_predict,
    scorers=scorers,
)

# The exact shape of the results object may vary by version: inspect it before using it in the gate.
print(results)

# COMMAND ----------

# MAGIC %md
# MAGIC ### Diagnostics: why Correctness / RetrievalGroundedness returned no score

# COMMAND ----------

print("ALL METRIC KEYS:", sorted(dict(results.metrics).keys()))
print()
tables = getattr(results, "tables", {}) or {}
print("TABLE NAMES:", list(tables.keys()))
for tname, tdf in tables.items():
    pdf = tdf.toPandas() if hasattr(tdf, "toPandas") else tdf
    print(f"\n--- {tname} : columns ---")
    print(list(pdf.columns))
    interesting_cols = [
        c for c in pdf.columns
        if "correctness" in c.lower() or "groundedness" in c.lower() or "error" in c.lower()
    ]
    if interesting_cols:
        print(f"\n--- {tname} : correctness/groundedness/error columns (first 3 rows) ---")
        print(pdf[interesting_cols].head(3).to_string())

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Quality Gate: score → PASS / BLOCKED decision
# MAGIC This is the piece that plugs into a Databricks Job / CI-CD pipeline: if the gate fails,
# MAGIC the job ends with an error and blocks promotion to production.

# COMMAND ----------

THRESHOLDS = {
    "correctness/mean": 0.80,
    "relevance_to_query/mean": 0.80,
    "retrieval_groundedness/mean": 0.85,
    "no_inventa_normas/mean": 0.90,
    "cita_valor_exacto/mean": 0.80,
}


def evaluate_quality_gate(eval_results, thresholds: dict) -> dict:
    metrics = dict(eval_results.metrics)  # adjust if your version exposes the scores in a different structure
    report = []
    gate_passed = True
    for metric_name, min_score in thresholds.items():
        actual = metrics.get(metric_name)
        passed = (actual is not None) and (actual >= min_score)
        gate_passed = gate_passed and passed
        report.append(
            {"metric": metric_name, "umbral_minimo": min_score, "score_obtenido": actual, "pasa": passed}
        )
    return {"gate_passed": gate_passed, "detalle": report}


print("RAW METRICS:", json.dumps(dict(results.metrics), indent=2, ensure_ascii=False, default=str))

gate_report = evaluate_quality_gate(results, THRESHOLDS)
print(json.dumps(gate_report, indent=2, ensure_ascii=False, default=str))

if gate_report["gate_passed"]:
    print("\n✅ GATE: PASSED — the change can be promoted.")
else:
    print("\n❌ GATE: BLOCKED — not promoted until the metrics below the threshold are fixed.")

dbutils.notebook.exit(json.dumps({"raw_metrics": dict(results.metrics), "gate_report": gate_report}, ensure_ascii=False, default=str))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. (Optional) How this connects to a real Job
# MAGIC
# MAGIC - This notebook is added as a **task** inside a Databricks Job (see the pattern already
# MAGIC   used in this repo's `resources/orchestrator_job.yml` for chained tasks).
# MAGIC - At the end of the notebook, instead of just printing, you can call
# MAGIC   `dbutils.notebook.exit(json.dumps(gate_report))` and make the Job's next task
# MAGIC   (e.g. "promote to Unity Catalog" or "update the serving endpoint") have a
# MAGIC   `Run if` condition that depends on that result.
# MAGIC - In GitHub Actions / Azure DevOps, the same Job is triggered via API on each PR; if the gate
# MAGIC   fails, the job returns a non-zero code and the CI pipeline turns red, just
# MAGIC   like a traditional test suite.
# MAGIC - Each run is already recorded as an **MLflow Experiment run**, so the history of
# MAGIC   gates (when it passed, when it blocked, which case failed) is auditable from Unity Catalog / MLflow UI.

# COMMAND ----------

# MAGIC %md
# MAGIC ### References
# MAGIC - MLflow GenAI evaluate: https://mlflow.org/docs/latest/genai/
# MAGIC - Databricks Mosaic AI Agent Evaluation: your workspace's documentation (Machine Learning → Agent Evaluation)
# MAGIC - Foundation Model APIs: Serving → Foundation Model APIs, to see the endpoints available in your workspace
