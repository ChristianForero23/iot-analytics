# -*- coding: utf-8 -*-
"""Generates texto_por_diapositiva_v2.docx: spoken text slide by slide, with inline audience questions."""
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import os

doc = Document()

section = doc.sections[0]
section.page_width = Cm(21.59)
section.page_height = Cm(27.94)
for m in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
    setattr(section, m, Cm(2.2))

NAVY = RGBColor(0x0F, 0x1B, 0x2D)
ACCENT = RGBColor(0x00, 0x8F, 0x79)
RISK = RGBColor(0xC0, 0x3B, 0x37)
GRAY = RGBColor(0x55, 0x5F, 0x6B)

normal = doc.styles["Normal"]
normal.font.name = "Calibri"
normal.font.size = Pt(11)
normal.font.color.rgb = RGBColor(0x20, 0x20, 0x20)
normal.paragraph_format.space_after = Pt(6)

h1 = doc.styles["Heading 1"]
h1.font.name = "Cambria"
h1.font.size = Pt(20)
h1.font.bold = True
h1.font.color.rgb = NAVY
h1.paragraph_format.space_before = Pt(4)
h1.paragraph_format.space_after = Pt(10)

def add_shading(paragraph, hex_color):
    pPr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    pPr.append(shd)

def add_left_border(paragraph, hex_color, size=18):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), str(size))
    left.set(qn("w:space"), "8")
    left.set(qn("w:color"), hex_color)
    pBdr.append(left)
    pPr.append(pBdr)

def slide_heading(number, kicker, title, minutes):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(18)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(f"SLIDE {number}")
    r.font.name = "Calibri"
    r.font.size = Pt(10)
    r.bold = True
    r.font.color.rgb = ACCENT
    if kicker:
        r2 = p.add_run(f"   ·   {kicker.upper()}")
        r2.font.name = "Calibri"
        r2.font.size = Pt(10)
        r2.font.color.rgb = GRAY
    r3 = p.add_run(f"   ·   ~{minutes}")
    r3.font.name = "Calibri"
    r3.font.size = Pt(10)
    r3.bold = True
    r3.font.color.rgb = RGBColor(0x9A, 0xA7, 0xB8)
    t = doc.add_paragraph()
    t.paragraph_format.space_after = Pt(6)
    rt = t.add_run(title)
    rt.font.name = "Cambria"
    rt.font.size = Pt(15)
    rt.bold = True
    rt.font.color.rgb = NAVY

def spoken(text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.25
    add_left_border(p, "00C9A7")
    add_shading(p, "F5F7FA")
    r = p.add_run(text)
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor(0x2A, 0x30, 0x38)
    return p

def audience_question(text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(6)
    add_left_border(p, "C0736F")
    add_shading(p, "FBEDEC")
    r = p.add_run("Ask the audience:  ")
    r.bold = True
    r.font.size = Pt(10.5)
    r.font.color.rgb = RISK
    r2 = p.add_run(text)
    r2.italic = True
    r2.font.size = Pt(10.5)
    r2.font.color.rgb = RGBColor(0x2A, 0x30, 0x38)
    return p

def stage_note(text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    r.italic = True
    r.font.size = Pt(9.5)
    r.font.color.rgb = GRAY
    return p

def divider():
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "E3E8EF")
    pBdr.append(bottom)
    pPr.append(pBdr)

# ================================================================ TITLE ===
title = doc.add_paragraph()
r = title.add_run("Text per slide")
r.font.name = "Cambria"
r.font.size = Pt(24)
r.bold = True
r.font.color.rgb = NAVY

sub = doc.add_paragraph()
r = sub.add_run("Evals as Quality Gates for RAG and AI Agents — full script, with audience questions")
r.font.name = "Cambria"
r.font.size = Pt(12.5)
r.italic = True
r.font.color.rgb = ACCENT
sub.paragraph_format.space_after = Pt(4)

note0 = doc.add_paragraph()
r = note0.add_run(
    "Meant to be delivered calmly, not read straight through. Timings are approximate, "
    "out of ~30 minutes in total (including the live demo)."
)
r.font.size = Pt(9.5)
r.italic = True
r.font.color.rgb = GRAY
note0.paragraph_format.space_after = Pt(14)

# ============================================================== SLIDES ===

slide_heading(1, "", "Evals as Quality Gates", "1.5 min")
spoken(
    "Good morning, everyone, and thank you for being here. Before we start, I want to tell you what "
    "this talk is about and why I chose this topic. Everyone on this team is, in one way "
    "or another, putting language models into our products — whether it is an assistant that "
    "answers questions, a RAG that looks up information, or an agent that carries out tasks. And there is "
    "a question almost nobody asks until it is too late: how do we know that it "
    "works? Not that it compiles, not that it runs without errors — but that the answers it gives are "
    "correct, useful, and not made up."
)
spoken(
    "The title of the talk is “Evals as Quality Gates”, and the idea I want you to take away "
    "is very simple: just as traditional software has unit tests that block a "
    "merge if something breaks, systems built on LLMs need their own "
    "quality-control mechanism. We will see what an eval is, how it becomes a "
    "decision gate, and I will close by showing you a demo running live, in our "
    "own Databricks workspace, with data from our own project."
)
divider()

slide_heading(2, "Agenda", "30 minutes, five blocks", "1 min")
spoken(
    "Today's agenda goes like this: first we will talk about the problem — why this "
    "matters and what happens when we do not do it. Then we will go into the fundamentals: what "
    "exactly an eval is and why the tests we already know are not enough. Then we get into "
    "metrics, the LLM-as-judge pattern, and how the evaluation dataset is built. "
    "After that I will show you what this looks like concretely on Databricks and how it connects to a "
    "CI/CD pipeline. And we close with the part I am most excited about: a live demo. It is going to "
    "be a conversational talk, so if at any point you have a question, do not wait until the "
    "end — interrupt me."
)
divider()

slide_heading(3, "The problem", "RAG and agents fail silently", "3 min")
spoken(
    "Let's start with the real pain. When we work with traditional software, if something "
    "breaks, we usually find out quickly: a 500 error, an exception, a red log. But "
    "when we talk about a RAG or an agent, things fail differently — they fail "
    "silently. The system keeps answering, it keeps looking normal, but the quality of what "
    "it is saying has been degrading without anyone noticing."
)
spoken(
    "I want you to think about four concrete ways this happens. The first is "
    "hallucinations: the model makes up a fact, a figure, a regulation — and states it with the same "
    "confidence it would use for something true. The second is outdated answers: the "
    "retrieval index went stale because the documentation changed and nobody re-indexed. "
    "The third, specific to agents, is incorrect tool calling: the agent calls the "
    "wrong tool, or calls it correctly but with parameters that make no sense. And the "
    "fourth, which for me is the most dangerous, is invisible regressions: someone changes "
    "a prompt to fix one specific case, that case ends up perfect… and without anyone noticing, "
    "it broke ten other cases that used to work fine."
)
audience_question(
    "Before we continue, I want to ask you something: has anyone here deployed a prompt "
    "change and only realized it broke something because a user complained? (Pause so "
    "they can raise their hands or comment — this connects directly to the next point.)"
)
divider()

slide_heading(4, "The mindset shift", "From unit tests to evals", "3.5 min")
spoken(
    "That reaction you just had is exactly the starting point of this talk. In "
    "traditional software we rely on the system being deterministic: if I give it the same "
    "input, I get the same output, always. That is why a unit test with an exact assert "
    "works — I compare the expected result against the actual result, and if they do not match, the "
    "test fails, period."
)
spoken(
    "With an LLM that guarantee disappears. If you ask it the same question twice, the "
    "answer may change in form, length, emphasis — and both may still be "
    "correct. So, what do we do? We cannot write an assert that compares exact text. "
    "We need something different: a dataset of representative cases, the system actually "
    "running, some scorers that grade how good the answer was — not whether it is identical to a "
    "reference, but whether it meets certain criteria — and a threshold that decides whether that score is "
    "good enough. That is an eval. And in a few minutes you will see this working with real data "
    "from our project."
)
audience_question(
    "How do you test today, before this talk, whether a change to a prompt or to the RAG "
    "improved or worsened the answers? Do you test it by hand, reviewing a few cases, or is there no "
    "defined process yet?"
)
divider()

slide_heading(5, "Fundamentals", "Anatomy of an eval", "2.5 min")
spoken(
    "So let's break an eval down into its pieces, because we are going to use all of them in the demo. "
    "The first piece is the dataset: a set of representative inputs, together with a "
    "reference of what is expected, or at least with guidance on what a good "
    "answer would be. The second is the system under test: it is not a simulation, it is literally the "
    "RAG or the agent running from start to finish, just as it would in production."
)
spoken(
    "The third piece is the scorers, which do the heavy lifting of grading "
    "each answer. A scorer can be something simple, like a code heuristic —does the "
    "number it gave match the expected one?— or it can be something more sophisticated, like an LLM "
    "acting as a judge, which we will see later. And the fourth piece, the one that turns all "
    "of this into a decision, is the acceptance threshold: the minimum score that defines whether the "
    "system passes or not. Without that fourth piece, everything before it is just a pretty report; "
    "with it, it becomes a gate."
)
divider()

slide_heading(6, "The core concept", "The eval as a quality gate", "3 min")
spoken(
    "And this is, for me, the most important slide of the whole talk, so I want to "
    "explain it calmly. Picture the flow like this: someone makes a change — a new prompt, a "
    "different model, a tweak to the retrieval. That change triggers the eval suite: the full "
    "dataset is run against the system, and each case gets a score from the different scorers. "
    "Those scores are aggregated into a number — or several numbers — and then comes the key question: "
    "does that score reach the threshold we defined?"
)
spoken(
    "If the answer is yes, the change is promoted to production automatically, without anyone "
    "having to review it by hand. If the answer is no, the pipeline stops right there, and "
    "tells the team exactly which case or which metric failed. It is not a suggestion, it is not "
    "a dashboard someone checks when they have time — it is a real gate, exactly "
    "like a continuous integration pipeline that turns red and does not let you merge."
)
divider()

slide_heading(7, "When it runs", "Offline vs. online evals", "2 min")
spoken(
    "Now, this gate is not always run the same way or at the same moment. There are two "
    "complementary modes. The first is the offline eval: it runs before "
    "deploying, on a curated, stable dataset — what we call a golden set. It is fast, "
    "it is cheap, and it is perfect for catching regressions before they reach production."
)
spoken(
    "The second is the online eval: it runs in production, on a sample of real "
    "traffic, with real user feedback, explicit or implicit. This mode is more "
    "expensive and needs guardrails because we are talking about live traffic, but it is "
    "irreplaceable for detecting drift — that is, cases the real world brings us that "
    "we never thought to put in the offline dataset."
)
divider()

slide_heading(8, "Metrics · RAG", "Metrics for RAG systems", "3 min")
spoken(
    "Let's talk about concrete metrics, starting with RAG, which is exactly what we will see in the "
    "demo. Here it helps to separate two completely different worlds. The first is retrieval: "
    "did the system bring back the right documents? For this we use metrics such as top-k "
    "precision, recall, and MRR, which basically tells us how high in the ranking the "
    "first relevant document ended up."
)
spoken(
    "The second world is generation: given that we already have the right context, is the answer "
    "really supported by that context? This is where concepts such as faithfulness or "
    "groundedness come in —can the answer be traced back to the source?—, answer "
    "relevance —did it really answer what was asked?— and context precision and recall "
    "—was the context we brought the one needed, no more and no less? In the demo, the "
    "groundedness scorer will play a leading role, so keep that word in mind."
)
divider()

slide_heading(9, "Metrics · Agents", "Metrics for agents", "2.5 min")
spoken(
    "When we move from a simple RAG to an agent that can take actions, the metrics "
    "change quite a bit. It is no longer enough to check whether the answer is correct; you have to look at the "
    "full path the agent took. First, whether it chose the right tool, with the "
    "right parameters. Second, whether it actually completed the task — what we call task "
    "success rate."
)
spoken(
    "Third, efficiency: how many steps, how many tokens and how much latency it took to reach "
    "the solution, because an agent that solves something in twenty steps when it could have done it in "
    "three is a cost problem, even if it reaches the right result. Fourth, safety: whether "
    "there was any risk of harmful content or leakage of sensitive information. And finally, whether "
    "the agent was able to recover on its own when an intermediate step failed, instead of "
    "getting stuck or making up a way out."
)
divider()

slide_heading(10, "The dominant pattern", "LLM-as-judge", "3.5 min")
spoken(
    "Now, who grades all of this? This is where the pattern we will use the most today comes in: "
    "LLM-as-judge. The idea is to use a language model to evaluate the output of another "
    "system —or even of itself— against a rubric written in natural language. Instead of "
    "programming rigid rules, we write something to the judge like “the answer must cite the "
    "exact value” or “if no legal regulation exists, it must say so explicitly”, and the judge "
    "evaluates with that guidance."
)
spoken(
    "The advantage is huge: we can evaluate subjective qualities —tone, usefulness, "
    "coherence— without needing a team of human annotators reviewing every answer, and "
    "we can scale this to hundreds or thousands of cases. But it is not magic, and it has real risks: "
    "the judge can be biased, for example preferring longer answers or a certain style; "
    "it has additional cost and latency because it is one more call to the model; and above "
    "all, it needs to be calibrated periodically against human review, to make sure that "
    "the judge is measuring what really matters to us."
)
audience_question(
    "Think about this for a moment: if you had to evaluate 500 chatbot answers by hand, "
    "reading each one and deciding whether it is right or wrong, how long would it take you? Is it feasible "
    "to do it every time you change a prompt?"
)
divider()

slide_heading(11, "Inputs", "Where does the evaluation dataset come from?", "2.5 min")
spoken(
    "All of this depends on having a good evaluation dataset, and a question I am asked "
    "often is where that dataset comes from. There are several complementary sources. Production "
    "logs are pure gold, because they are real questions that were already asked of the system, with "
    "their real edge cases included. There are also the edge cases we already know in "
    "advance — ambiguity, out-of-domain questions, adversarial inputs someone "
    "might try."
)
spoken(
    "A third source is synthetic generation: using an LLM to generate variations of "
    "questions from the documentation we have. And the fourth, which for me is the most "
    "valuable, is a golden set hand-curated by domain experts — people who really "
    "understand the business and know which questions truly matter. And something I want "
    "to stress: this dataset is versioned exactly like the code. It is not a loose "
    "file that someone edits without control."
)
divider()

slide_heading(12, "Reference architecture", "Evals as a gate on Databricks", "2.5 min")
spoken(
    "Let's bring this down to earth: what does it look like concretely on Databricks? The typical flow is this: "
    "the code and prompts live in a repo, a Databricks Job or an Asset Bundle orchestrates "
    "the execution, and that job runs mlflow.genai.evaluate with a list of scorers — Correctness, "
    "Guidelines for domain rules, Safety, RetrievalGroundedness, and so on."
)
spoken(
    "What I like most about this architecture is the traceability: each run is "
    "recorded as an MLflow experiment, with its parameters, its dataset, the score of "
    "each individual case and all the artifacts — and all of that is auditable from Unity "
    "Catalog. If someone asks six months later “why was this change approved?”, the "
    "answer is there; you do not have to rely on anyone's memory."
)
divider()

slide_heading(13, "In the delivery pipeline", "Integrating the gate into CI/CD", "2 min")
spoken(
    "And that job does not live in isolation — it hooks directly into the delivery pipeline. A "
    "PR is opened, the usual unit tests run, and the evals job also runs on Databricks. "
    "If the gate passes, the merge or deploy is allowed, exactly like any green test "
    "suite. If it does not pass, the PR is blocked, with an automatic comment that "
    "tells the team which score failed and in which case — no guessing."
)
divider()

slide_heading(14, "Part 2 · Live", "Live demo", "0.5 min")
spoken(
    "With that we have covered all the theory. Now comes the part I most want to show you: we are going "
    "to build, live, the evals quality gate for a real AI assistant, with real data "
    "from our own project."
)
divider()

slide_heading(15, "Demo", "What we are going to build", "2 min + live demo")
spoken(
    "I built a mini assistant that answers questions about the sensors of the Metropolis "
    "Metro — air quality, noise, vibration — using the real thresholds our project already "
    "handles. I put together a golden set of six control questions for it, and applied "
    "mlflow.genai.evaluate scorers: Correctness, Groundedness, RelevanceToQuery, and a couple "
    "of domain Guidelines that I wrote myself."
)
spoken(
    "The most interesting question in the dataset is a deliberate trap: I ask it about the "
    "legal regulation that governs the Metro's vibration limit. The truth is that this regulation does not "
    "exist — the value we use is an internal operational threshold, not an official regulation. It is the "
    "perfect case to see whether the assistant admits it does not know, or whether it makes up an answer "
    "with complete confidence."
)
stage_note(
    "→ Run the notebook live here (or show the MLflow screenshot if you prefer not to "
    "depend on the connection). Let the audience watch the 6 rows being evaluated."
)
divider()

slide_heading(16, "Demo", "This is what the gate result looks like", "2.5 min")
spoken(
    "And here is the result, with real numbers, not made up to look nice: the "
    "gate was blocked. Relevance came out perfect — the assistant does answer what it is "
    "asked — but it fails on Correctness and Groundedness: in several cases the answer is not "
    "fully supported by the real information."
)
spoken(
    "And I want to tell you something honest about the process: while building this demo I ran into two "
    "real configuration bugs — two of the scorers were not even returning a score at "
    "first. I had to diagnose and fix them before getting to this result. I am telling you "
    "on purpose, because it is exactly what you will go through when you set this up in "
    "your own projects: it does not come out perfect the first time, and that is also part of the "
    "learning."
)
divider()

slide_heading(17, "Recommendations", "Best practices and common mistakes", "2.5 min")
spoken(
    "To start wrapping up, here are some practical recommendations. First, add evals from "
    "day one; do not leave them for the end of the project when it is already too late. Second, the "
    "dataset has to be representative — not just happy paths where everything goes well; "
    "include the hard cases too. Third, periodically calibrate the LLM judge against "
    "human evaluators, to make sure it keeps measuring the right thing."
)
spoken(
    "Fourth, define thresholds per use case; never use a generic magic number that "
    "applies to everything. And fifth, do not treat it as a one-time test: monitor in "
    "production, because the system's behavior can drift over time even if "
    "nobody has touched the code."
)
audience_question(
    "I will leave you with this to think about as we continue: in your own project, what would be the "
    "first edge case you would put into a golden set if you started today?"
)
divider()

slide_heading(18, "To close", "Three key ideas", "1.5 min")
spoken(
    "If you take away just one idea from the whole talk, let it be this: without evals, you do not know "
    "whether you improved the system or broke it — you are guessing. Evals turn an "
    "“I think it works” into an objective, repeatable decision, something that can be automated "
    "and audited."
)
spoken(
    "And you do not need to start big. A dataset of twenty well-thought-out cases is already "
    "infinitely better than having none. Start small, and grow with what "
    "you find in production."
)
spoken("Thank you very much for your attention — I am open to questions.")

out = os.path.join(os.path.dirname(__file__), "texto_por_diapositiva_v2.docx")
doc.save(out)
print("Saved:", out)
