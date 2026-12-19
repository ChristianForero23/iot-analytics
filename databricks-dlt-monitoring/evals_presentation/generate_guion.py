# -*- coding: utf-8 -*-
"""Generates guion_presentacion.docx with the talk script, questions and answers."""
from docx import Document
from docx.shared import Pt, Inches, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import os

doc = Document()

# ---- page/margins ----
section = doc.sections[0]
section.page_width = Cm(21.59)   # US Letter
section.page_height = Cm(27.94)
for m in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
    setattr(section, m, Cm(2.2))

NAVY = RGBColor(0x0F, 0x1B, 0x2D)
ACCENT = RGBColor(0x00, 0x8F, 0x79)
GRAY = RGBColor(0x55, 0x5F, 0x6B)

# ---- base style ----
normal = doc.styles["Normal"]
normal.font.name = "Calibri"
normal.font.size = Pt(11)
normal.font.color.rgb = RGBColor(0x20, 0x20, 0x20)
normal.paragraph_format.space_after = Pt(6)

for level, size, color in [(1, 20, NAVY), (2, 15, NAVY)]:
    h = doc.styles[f"Heading {level}"]
    h.font.name = "Cambria"
    h.font.size = Pt(size)
    h.font.bold = True
    h.font.color.rgb = color
    h.paragraph_format.space_before = Pt(16 if level == 1 else 10)
    h.paragraph_format.space_after = Pt(6)

def add_shading(paragraph, hex_color):
    pPr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    pPr.append(shd)

def add_left_border(paragraph, hex_color="00C9A7", size=18):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), str(size))
    left.set(qn("w:space"), "8")
    left.set(qn("w:color"), hex_color)
    pBdr.append(left)
    pPr.append(pBdr)

def spoken(text, time_label=None):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.2
    add_left_border(p)
    add_shading(p, "F5F7FA")
    if time_label:
        r = p.add_run(f"[{time_label}]  ")
        r.italic = True
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = ACCENT
    r2 = p.add_run(text)
    r2.italic = True
    r2.font.size = Pt(11)
    r2.font.color.rgb = RGBColor(0x33, 0x3A, 0x44)
    return p

def note(text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    r = p.add_run(text)
    r.italic = True
    r.font.size = Pt(10)
    r.font.color.rgb = GRAY
    return p

def qa(question, answer):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(question)
    r.bold = True
    r.font.color.rgb = NAVY
    p2 = doc.add_paragraph()
    p2.paragraph_format.left_indent = Cm(0.5)
    p2.paragraph_format.space_after = Pt(4)
    r2 = p2.add_run(answer)
    r2.font.size = Pt(10.5)

def numbered_prompt(text):
    p = doc.add_paragraph(style="List Number")
    r = p.add_run(text)
    r.font.size = Pt(10.5)

# ================================================================ TITLE ===
title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.LEFT
r = title.add_run("Presentation script")
r.font.name = "Cambria"
r.font.size = Pt(26)
r.bold = True
r.font.color.rgb = NAVY

sub = doc.add_paragraph()
r = sub.add_run("Evals as Quality Gates for RAG and AI Agents")
r.font.name = "Cambria"
r.font.size = Pt(14)
r.italic = True
r.font.color.rgb = ACCENT

meta = doc.add_paragraph()
r = meta.add_run("Training · July 27, 2026 · Estimated duration: 30 minutes")
r.font.size = Pt(10)
r.font.color.rgb = GRAY

doc.add_paragraph()

# ================================================================ SCRIPT ===
doc.add_heading("Presentation script", level=1)

doc.add_heading("Opening", level=2)
spoken(
    "Good morning, everyone. Today we are going to talk about a topic that is becoming critical as "
    "we put LLMs and agents into production: how to know whether what we build actually "
    "works, and how to keep it from breaking without us noticing.",
    "~1 min",
)
spoken(
    "The title of the talk is “Evals as Quality Gates” — the core idea is that just as "
    "traditional software has unit tests that block a merge if something fails, "
    "LLM-based systems need their own quality-control mechanism. We will see what it is, "
    "how it is put together, and at the end I will show you a live demo running on Databricks."
)
spoken(
    "The agenda is short: problem, fundamentals, metrics, architecture on Databricks, and demo. "
    "We will leave time at the end for questions."
)

doc.add_heading("The problem", level=2)
spoken(
    "Let's start with the pain. Why does this matter? Because a RAG or an agent can fail "
    "silently. It is not like a 500 error that shows up immediately in the logs.",
    "~3 min",
)
spoken(
    "The four most common failures: hallucinations —the model makes up things that sound "
    "believable—, outdated answers because the retrieval index went stale, "
    "incorrect tool calling in agents, and the most dangerous one: invisible regressions. You change a "
    "prompt to fix one case, and without knowing it you break ten others."
)
note("→ Audience question #1 (see final section)")

doc.add_heading("From tests to evals", level=2)
spoken(
    "In traditional software we rely on the output being deterministic: same input, same "
    "output, and that is why an assert works. With LLMs that does not apply — the output is open-ended, not "
    "deterministic. That is why we need evals: a dataset, the system running end-to-end, some "
    "scorers that grade it, and a threshold that decides whether it passes or not.",
    "~5 min",
)
note("→ Audience question #2 (see final section)")

doc.add_heading("The eval as a gate", level=2)
spoken(
    "Here is the central concept of the whole talk: the eval is not just a pretty metric for "
    "a dashboard — it is a gate. Run the eval suite; if the aggregate score exceeds the "
    "threshold, it gets deployed; if not, it is blocked and the team gets feedback on which case failed. "
    "Exactly like a CI pipeline that turns red.",
    "~3 min",
)

doc.add_heading("Metrics and LLM-as-judge", level=2)
spoken(
    "Not all evals are run the same way: offline before deploying, online in production "
    "with real traffic.",
    "~7 min",
)
spoken(
    "For RAG we separate retrieval —did we bring back the right documents?— from generation —is the "
    "answer supported by those documents?—. For agents we look at whether it chose the right "
    "tool, whether it completed the task, and how many steps it took."
)
note("→ Audience question #3 (see final section)")
spoken(
    "The pattern we will use the most today is LLM-as-judge: one model evaluates another's output "
    "against a natural-language rubric. It has huge advantages in scale, but also "
    "risks — judge bias, cost, and it needs to be calibrated against human review from time to "
    "time."
)
spoken(
    "And the evaluation dataset does not come out of nowhere: production logs, edge cases, "
    "synthetic generation, or a golden set curated by domain experts."
)

doc.add_heading("Architecture on Databricks", level=2)
spoken(
    "What does this look like on Databricks specifically? A job runs mlflow.genai.evaluate with "
    "scorers such as Correctness, Guidelines, Safety, RetrievalGroundedness. Each run is "
    "traced as an MLflow experiment, auditable from Unity Catalog. And that same job can "
    "be hooked into a CI/CD pipeline: if the gate does not pass, the PR is blocked with an "
    "automatic comment — the same principle as any test suite.",
    "~4 min",
)

doc.add_heading("Transition to the demo", level=2)
spoken(
    "Now let's move to the hands-on part. I built a mini assistant that answers questions about "
    "the Northwind metro sensors — air quality, noise, vibration — using the "
    "real thresholds handled by our own project.",
    "~8 min",
)
spoken(
    "I put together a golden set of 6 questions for it, including a “trap”: I ask it about a legal "
    "regulation that does not exist — the value we use is an internal operational threshold, not a regulation. It is "
    "a classic case for detecting hallucination."
)
note("→ Run the notebook live or show the MLflow screenshot")
spoken(
    "As you can see, the result is clear-cut: the gate was blocked. Perfect relevance, but "
    "it fails on Correctness and Groundedness — that is, in several cases the answer is not "
    "well supported by the real information. And this is not a toy example built to "
    "look nice: along the way I ran into two real configuration bugs that I had to "
    "fix for the eval to work — something very representative of what this work is like in "
    "practice."
)

doc.add_heading("Best practices and closing", level=2)
spoken(
    "To wrap up, some ideas worth taking away: evals from day one, not at the end. "
    "A representative dataset, not just happy paths. Calibrate the LLM judge against human "
    "review. Thresholds per use case, not a generic magic number. And monitor in "
    "production — this is not a one-time test.",
    "~4 min",
)
note("→ Audience question #4 (see final section)")
spoken(
    "If you take away just one idea today: without evals, you do not know whether you improved the system or "
    "broke it. Start small — a dataset of 20 cases is already better than none."
)
spoken("Thank you, let's open it up for questions.")

doc.add_page_break()

# ========================================================== AUDIENCE Q&A ===
doc.add_heading("Likely audience questions + answers", level=1)

qa(
    "1. “Isn't this just another layer of work that will slow down deploys?”",
    "At first it does take time to set up, but it is the same investment we made in testing "
    "for software 15 years ago. The alternative is discovering the problem when the user "
    "complains, which is much more expensive.",
)
qa(
    "2. “How do I trust a judge that is also an LLM and can also hallucinate or be biased?”",
    "That is why LLM-as-judge is periodically calibrated against human evaluation — you take a "
    "sample, a human scores it, and you compare it against the judge to see whether there is systematic "
    "deviation. It does not replace the human, it scales them.",
)
qa(
    "3. “How expensive is it to run these evals? Is every scorer an LLM call?”",
    "Yes, every LLM-as-judge scorer involves at least one additional call per case. "
    "That is why offline evals are run on a bounded, curated dataset (not all "
    "traffic), and in production you sample instead of evaluating 100% of the traffic.",
)
qa(
    "4. “Who defines the threshold? Isn't it arbitrary?”",
    "It does have a business-judgment component, which is why I insisted that the threshold should be per "
    "use case, not generic. You calibrate it by starting with a conservative threshold and adjust it with "
    "real data on how well it correlates with user satisfaction.",
)
qa(
    "5. “In the demo, why did Correctness and Groundedness fail at first?”",
    "Two very typical configuration bugs: I was sending expected_response and "
    "expected_facts at the same time to the Correctness scorer when it only accepts one; and Groundedness "
    "needs the retrieval to be recorded as a RETRIEVER-type “span” in the MLflow "
    "trace, which I had not instrumented. I fixed them and it then produced all 5 metrics "
    "correctly.",
)
qa(
    "6. “Does this work the same way for multi-step agents, not just for single-answer "
    "RAG?”",
    "Yes, the same dataset + scorers + threshold principle applies, only the metrics change: "
    "instead of groundedness we look at tool selection, task completion rate, "
    "number of steps.",
)
qa(
    "7. “And what if the eval itself has a bug, as happened in the demo? How do I avoid false "
    "blocks?”",
    "That is why the gate reports the detail per metric, not just a yes/no — it lets you quickly tell "
    "whether the system failed or the eval failed. And that is also why it is recommended to review the "
    "eval with the same rigor as production code.",
)
qa(
    "8. “How often should the golden set be updated?”",
    "Every time the domain changes (new thresholds, new documentation) or when new edge cases "
    "show up in production that were not covered — that is when they are added to the "
    "dataset and it gets versioned.",
)

doc.add_paragraph()

# ================================================== QUESTIONS FOR THE AUDIENCE ===
doc.add_heading("Questions you can ask the audience", level=1)
note("To drive participation at specific moments of the talk.")

numbered_prompt(
    "At the start (after the problem): “Has anyone here deployed a prompt change and "
    "only realized it broke something because a user complained?”"
)
numbered_prompt(
    "After “from tests to evals”: “How do you test today, before this talk, whether a "
    "change to a prompt or to the RAG improved or worsened the answers?”"
)
numbered_prompt(
    "Before explaining LLM-as-judge: “If you had to evaluate 500 chatbot answers by "
    "hand, how long would it take you? Is it feasible to do it every time you change something?”"
)
numbered_prompt(
    "Before closing: “Thinking about your own project: what would be the first edge case you "
    "would put into a golden set if you started today?”"
)

out = os.path.join(os.path.dirname(__file__), "guion_presentacion.docx")
doc.save(out)
print("Saved:", out)
