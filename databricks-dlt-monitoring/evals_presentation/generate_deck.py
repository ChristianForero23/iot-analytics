# -*- coding: utf-8 -*-
"""Generates evals_quality_gates.pptx: 18 slides, technical audience."""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
import os

# ---------------------------------------------------------------- palette --
NAVY       = RGBColor(0x0F, 0x1B, 0x2D)
NAVY_LIGHT = RGBColor(0x1E, 0x33, 0x50)
NAVY_TINT  = RGBColor(0xE7, 0xEC, 0xF3)
WHITE      = RGBColor(0xFF, 0xFF, 0xFF)
BODY_DARK  = RGBColor(0x3A, 0x45, 0x56)
MUTED_LT   = RGBColor(0xAF, 0xC2, 0xD9)
FOOT_LT    = RGBColor(0x9A, 0xA7, 0xB8)
ACCENT     = RGBColor(0x00, 0xC9, 0xA7)   # mint/teal - dominant
ACCENT_DK  = RGBColor(0x00, 0x8F, 0x79)
ACCENT_TINT= RGBColor(0xDD, 0xF6, 0xF1)
RISK       = RGBColor(0xE0, 0x4F, 0x4B)   # red - only for failure/risk semantics
RISK_TINT  = RGBColor(0xFB, 0xE7, 0xE6)
CARD_BG    = RGBColor(0xF5, 0xF7, 0xFA)
CARD_BG2   = RGBColor(0xEE, 0xF2, 0xF7)

TITLE_FONT = "Cambria"
BODY_FONT  = "Calibri"

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
MARGIN  = Inches(0.6)
CONTENT_W = 13.333 - 1.2  # inches

prs = Presentation()
prs.slide_width = SLIDE_W
prs.slide_height = SLIDE_H
BLANK = prs.slide_layouts[6]

# ------------------------------------------------------------- utilities --
def add_slide():
    return prs.slides.add_slide(BLANK)

def set_bg(slide, color):
    bg = slide.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = color

def _set_text(tf, text, size, color, bold, font, align, italic=False, line_spacing=None):
    tf.word_wrap = True
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if line_spacing:
            p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.italic = italic
        r.font.name = font
        r.font.color.rgb = color

def add_text(slide, x, y, w, h, text, size, color, bold=False, font=BODY_FONT,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False, line_spacing=None):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    _set_text(tf, text, size, color, bold, font, align, italic, line_spacing)
    return box

def add_rect(slide, x, y, w, h, fill, radius=0.06, line_color=None, shadow=False):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    try:
        shp.adjustments[0] = radius
    except Exception:
        pass
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line_color is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line_color
        shp.line.width = Pt(0.75)
    shp.shadow.inherit = False
    return shp

def add_oval(slide, x, y, d, fill):
    shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    shp.line.fill.background()
    shp.shadow.inherit = False
    return shp

def add_badge(slide, cx, cy, d, fill, symbol, symbol_color, size=18):
    """Circle badge centered at (cx, cy) inches, with a text symbol."""
    add_oval(slide, cx - d / 2, cy - d / 2, d, fill)
    add_text(slide, cx - d / 2, cy - d / 2, d, d, symbol, size, symbol_color,
              bold=True, font=BODY_FONT, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

def add_footer(slide, num, dark=False):
    color = MUTED_LT if dark else FOOT_LT
    add_text(slide, 0.6, 7.08, 7, 0.3, "Evals as Quality Gates", 10, color, font=BODY_FONT)
    add_text(slide, 12.23, 7.08, 0.5, 0.3, str(num), 10, color, font=BODY_FONT, align=PP_ALIGN.RIGHT)

def add_header(slide, kicker, title, dark=False, title_size=32, title_w=11.8):
    kcolor = ACCENT if not dark else ACCENT
    tcolor = WHITE if dark else NAVY
    add_text(slide, 0.6, 0.5, 10, 0.35, kicker.upper(), 13, kcolor, bold=True, font=BODY_FONT)
    add_text(slide, 0.6, 0.86, title_w, 0.9, title, title_size, tcolor, bold=True, font=TITLE_FONT)

def icon_row(slide, x, y, w, h, badge_fill, symbol, symbol_color, title, desc,
             title_color=NAVY, desc_color=BODY_DARK, title_size=15, desc_size=12.5, badge_d=0.5):
    add_badge(slide, x + badge_d / 2, y + badge_d / 2, badge_d, badge_fill, symbol, symbol_color, size=17)
    tx = x + badge_d + 0.22
    tw = w - badge_d - 0.22
    add_text(slide, tx, y - 0.03, tw, 0.32, title, title_size, title_color, bold=True, font=BODY_FONT)
    add_text(slide, tx, y + 0.30, tw, h - 0.30, desc, desc_size, desc_color, font=BODY_FONT, line_spacing=1.05)

def pipeline_box(slide, x, y, w, h, text, fill, text_color, size=12.5):
    add_rect(slide, x, y, w, h, fill, radius=0.10)
    add_text(slide, x + 0.12, y, w - 0.24, h, text, size, text_color, bold=True,
              font=BODY_FONT, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.0)

def arrow_between(slide, x, y, h, color=ACCENT_DK, size=22):
    add_text(slide, x, y, 0.4, h, "→", size, color, bold=True, font=BODY_FONT,
              align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

# ============================================================== SLIDE 1 ===
s = add_slide(); set_bg(s, NAVY)
add_oval(s, 10.6, -2.3, 6.5, NAVY_LIGHT)
add_oval(s, 11.6, 4.6, 4.4, NAVY_LIGHT)
add_badge(s, 1.15, 1.35, 0.66, ACCENT, "✓", NAVY, size=24)
add_text(s, 0.6, 2.55, 11.6, 1.9, "Evals as Quality Gates", 46, WHITE, bold=True, font=TITLE_FONT)
add_text(s, 0.6, 3.55, 11.2, 0.9,
         "Ensuring the quality of RAG applications and AI Agents in production",
         19, MUTED_LT, font=BODY_FONT)
add_text(s, 0.6, 6.55, 8, 0.4, "July 27, 2026", 13, MUTED_LT, font=BODY_FONT)
add_text(s, 0.6, 6.85, 10, 0.4, "Databricks · MLflow · Mosaic AI Agent Evaluation", 13, ACCENT, bold=True, font=BODY_FONT)

# ============================================================== SLIDE 2 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "Agenda", "30 minutes, five blocks")
items = [
    ("5 min", "Why evaluate RAG systems and agents"),
    ("8 min", "Fundamentals: what an eval is and how it becomes a gate"),
    ("7 min", "Metrics, LLM-as-judge and evaluation dataset design"),
    ("2 min", "Reference architecture on Databricks"),
    ("8 min", "Live demo + closing and questions"),
]
y0 = 2.15
row_h = 0.92
for i, (t, desc) in enumerate(items):
    y = y0 + i * row_h
    add_badge(s, 1.0, y + 0.28, 0.56, ACCENT_TINT, str(i + 1), ACCENT_DK, size=19)
    add_text(s, 1.55, y, 9.8, 0.35, desc, 16, NAVY, bold=True, font=BODY_FONT)
    add_text(s, 1.55, y + 0.34, 9.8, 0.3, t, 12.5, RGBColor(0x74, 0x86, 0x9C), font=BODY_FONT)
    if i < len(items) - 1:
        add_rect(s, 1.0, y + 0.80, 10.9, 0.012, RGBColor(0xE3, 0xE8, 0xEF), radius=0.0)
add_footer(s, 2)

# ============================================================== SLIDE 3 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "The problem", "RAG and agents fail silently")
add_text(s, 0.6, 1.68, 11.8, 0.55,
         "Without evals, a change to a prompt, model or data can degrade quality without anyone noticing "
         "until the user suffers it.", 14, BODY_DARK, font=BODY_FONT, line_spacing=1.1)
problems = [
    ("✕", "Hallucinations", "The model makes up believable-sounding facts that are not in the source."),
    ("!", "Outdated answers", "The retrieval index has become stale relative to the real source."),
    ("?", "Incorrect tool calling", "The agent calls the wrong tool or uses invalid parameters."),
    ("◐", "Invisible regressions", "A new prompt improves one case and silently breaks ten others."),
]
gx = [0.6, 6.75]; gy = [2.55, 4.55]
cw, ch = 5.75, 1.75
idx = 0
for row in range(2):
    for col in range(2):
        x = gx[col]; y = gy[row]
        add_rect(s, x, y, cw, ch, CARD_BG, radius=0.06)
        sym, title, desc = problems[idx]; idx += 1
        icon_row(s, x + 0.3, y + 0.28, cw - 0.6, ch - 0.5, RISK_TINT, sym, RISK, title, desc, badge_d=0.55)
add_footer(s, 3)

# ============================================================== SLIDE 4 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "The mindset shift", "From unit tests to evals")
colw = 5.75
leftx, rightx = 0.6, 6.78
top = 2.05
ch = 4.55
add_rect(s, leftx, top, colw, ch, NAVY_TINT, radius=0.05)
add_rect(s, rightx, top, colw, ch, ACCENT_TINT, radius=0.05)
add_text(s, leftx + 0.35, top + 0.3, colw - 0.7, 0.4, "Traditional software", 18, NAVY, bold=True, font=BODY_FONT)
add_text(s, rightx + 0.35, top + 0.3, colw - 0.7, 0.4, "LLM-based systems", 18, ACCENT_DK, bold=True, font=BODY_FONT)
left_pts = [
    "Deterministic output",
    "Unit tests with exact asserts",
    "Binary result: pass / fail",
    "CI blocks the merge if something fails",
]
right_pts = [
    "Open-ended, non-deterministic output",
    "Evals with metrics and judges (LLM-as-judge)",
    "Continuous score compared against a threshold",
    "The eval gate blocks the deploy if it does not reach the threshold",
]
for i, t in enumerate(left_pts):
    yy = top + 0.95 + i * 0.82
    add_badge(s, leftx + 0.5, yy + 0.16, 0.34, WHITE, "•", NAVY, size=14)
    add_text(s, leftx + 0.82, yy, colw - 1.2, 0.7, t, 13.5, BODY_DARK, font=BODY_FONT, line_spacing=1.05)
for i, t in enumerate(right_pts):
    yy = top + 0.95 + i * 0.82
    add_badge(s, rightx + 0.5, yy + 0.16, 0.34, WHITE, "•", ACCENT_DK, size=14)
    add_text(s, rightx + 0.82, yy, colw - 1.2, 0.7, t, 13.5, BODY_DARK, font=BODY_FONT, line_spacing=1.05)
add_footer(s, 4)

# ============================================================== SLIDE 5 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "Fundamentals", "Anatomy of an eval")
parts = [
    ("Dataset", "Representative inputs + reference (ground truth) or guidelines for what is expected."),
    ("System under test", "Your RAG or agent running end-to-end, just as in production."),
    ("Scorers / metrics", "Heuristics, code or an LLM-as-judge that score each answer."),
    ("Acceptance threshold", "The minimum score that defines whether the system \"passes\" or \"fails\"."),
]
gx = [0.6, 6.75]; gy = [2.35, 4.55]
cw, ch = 5.75, 1.9
idx = 0
for row in range(2):
    for col in range(2):
        x = gx[col]; y = gy[row]
        add_rect(s, x, y, cw, ch, CARD_BG2, radius=0.06)
        title, desc = parts[idx]; idx += 1
        icon_row(s, x + 0.3, y + 0.32, cw - 0.6, ch - 0.55, ACCENT_TINT, str(idx), ACCENT_DK, title, desc, badge_d=0.55, desc_size=12.5)
add_footer(s, 5)

# ============================================================== SLIDE 6 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "The core concept", "The eval as a quality gate")
row_y = 2.5; row_h = 1.35
boxes = ["Change to\ncode / prompt / model", "Eval suite\n(dataset + scorers)", "Aggregate\nscore", "Gate:\nscore ≥ threshold?"]
bw = 2.55; gap = 0.5
x = 0.6
centers = []
for i, txt in enumerate(boxes):
    fill = NAVY if i < 3 else NAVY_LIGHT
    pipeline_box(s, x, row_y, bw, row_h, txt, fill, WHITE, size=12.5)
    centers.append(x + bw)
    x += bw
    if i < len(boxes) - 1:
        arrow_between(s, x, row_y, row_h, color=ACCENT_DK, size=20)
        x += gap
gate_right = x - gap  # right edge of gate box area start (approx)
# outcome boxes
out_y1, out_y2 = 4.55, 4.55
add_text(s, 10.35, row_y + row_h + 0.12, 2.3, 0.4, "↓ YES           ↓ NO", 13, RGBColor(0x74,0x86,0x9C), font=BODY_FONT, align=PP_ALIGN.CENTER)
ow, oh = 5.75, 1.55
ox1, ox2 = 0.6, 6.75
oy = 5.2
add_rect(s, ox1, oy, ow, oh, ACCENT_TINT, radius=0.08)
icon_row(s, ox1 + 0.35, oy + 0.3, ow - 0.7, oh - 0.5, ACCENT, "✓", WHITE,
         "Yes → Deploy to production", "The change is promoted automatically.", title_color=ACCENT_DK, badge_d=0.6)
add_rect(s, ox2, oy, ow, oh, RISK_TINT, radius=0.08)
icon_row(s, ox2 + 0.35, oy + 0.3, ow - 0.7, oh - 0.5, RISK, "✕", WHITE,
         "No → Block + feedback", "The pipeline stops and reports which case failed.", title_color=RISK, badge_d=0.6)
add_footer(s, 6)

# ============================================================== SLIDE 7 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "When it runs", "Offline vs. online evals")
top = 2.05; ch = 4.55
add_rect(s, 0.6, top, 5.75, ch, CARD_BG, radius=0.05)
add_rect(s, 6.78, top, 5.75, ch, CARD_BG2, radius=0.05)
add_text(s, 0.95, top + 0.3, 5.1, 0.4, "Offline · pre-deploy", 18, NAVY, bold=True, font=BODY_FONT)
add_text(s, 7.13, top + 0.3, 5.1, 0.4, "Online · in production", 18, ACCENT_DK, bold=True, font=BODY_FONT)
off_pts = ["Curated dataset (\"golden set\")", "Runs in CI before each deploy",
           "Measures regressions case by case", "Cheap and fast to iterate"]
on_pts = ["Sampled real traffic", "Implicit/explicit user feedback",
          "Detects drift and unanticipated cases", "More expensive, requires guardrails"]
for i, t in enumerate(off_pts):
    yy = top + 0.95 + i * 0.82
    add_badge(s, 0.95 + 0.17, yy + 0.16, 0.34, WHITE, "•", NAVY, size=14)
    add_text(s, 1.45, yy, 4.7, 0.7, t, 13.5, BODY_DARK, font=BODY_FONT, line_spacing=1.05)
for i, t in enumerate(on_pts):
    yy = top + 0.95 + i * 0.82
    add_badge(s, 7.13 + 0.17, yy + 0.16, 0.34, WHITE, "•", ACCENT_DK, size=14)
    add_text(s, 7.63, yy, 4.7, 0.7, t, 13.5, BODY_DARK, font=BODY_FONT, line_spacing=1.05)
add_footer(s, 7)

# ============================================================== SLIDE 8 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "Metrics · RAG", "Metrics for RAG systems")
top = 2.15; ch = 4.4
add_rect(s, 0.6, top, 5.75, ch, CARD_BG, radius=0.06)
add_rect(s, 6.78, top, 5.75, ch, CARD_BG, radius=0.06)
add_badge(s, 0.6 + 0.65, top + 0.55, 0.7, NAVY, "R", WHITE, size=22)
add_badge(s, 6.78 + 0.65, top + 0.55, 0.7, ACCENT, "G", NAVY, size=22)
add_text(s, 0.6 + 1.15, top + 0.3, 4.4, 0.5, "Retrieval", 18, NAVY, bold=True, font=BODY_FONT)
add_text(s, 6.78 + 1.15, top + 0.3, 4.4, 0.5, "Generation", 18, ACCENT_DK, bold=True, font=BODY_FONT)
ret_pts = ["Precision@k — % of relevant docs in the top-k",
           "Recall@k — % of relevant docs retrieved",
           "MRR — how high the first relevant doc ranks"]
gen_pts = ["Faithfulness / Groundedness — the answer is supported by the context",
           "Answer relevance — it answers what was asked",
           "Context precision & recall — the retrieved context was the one needed"]
for i, t in enumerate(ret_pts):
    yy = top + 1.25 + i * 0.95
    add_text(s, 0.95, yy, 5.1, 0.85, t, 13, BODY_DARK, font=BODY_FONT, line_spacing=1.08)
for i, t in enumerate(gen_pts):
    yy = top + 1.25 + i * 0.95
    add_text(s, 7.13, yy, 5.1, 0.85, t, 13, BODY_DARK, font=BODY_FONT, line_spacing=1.08)
add_footer(s, 8)

# ============================================================== SLIDE 9 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "Metrics · Agents", "Metrics for agents")
agent_metrics = [
    ("Tool selection", "Does it call the right tool with the right parameters?"),
    ("Completion rate", "Does the task end in the expected state (task success)?"),
    ("Efficiency", "Number of steps, tokens and latency to the solution."),
    ("Safety / guardrails", "Harmful content, data or PII leakage."),
    ("Cost per interaction", "Tokens and tool calls, per session."),
    ("Error recovery", "Ability to self-correct after a failed step."),
]
gx = [0.6, 4.85, 9.1]; gy = [2.15, 4.05]
cw, ch = 3.95, 1.75
idx = 0
for row in range(2):
    for col in range(3):
        x = gx[col]; y = gy[row]
        add_rect(s, x, y, cw, ch, CARD_BG2 if (idx % 2 == 0) else CARD_BG, radius=0.07)
        title, desc = agent_metrics[idx]; idx += 1
        add_badge(s, x + 0.42, y + 0.38, 0.5, ACCENT_TINT, str(idx), ACCENT_DK, size=15)
        add_text(s, x + 0.25, y + 0.75, cw - 0.5, 0.35, title, 13.5, NAVY, bold=True, font=BODY_FONT, align=PP_ALIGN.CENTER)
        add_text(s, x + 0.2, y + 1.10, cw - 0.4, 0.6, desc, 10.8, BODY_DARK, font=BODY_FONT, align=PP_ALIGN.CENTER, line_spacing=1.02)
add_footer(s, 9)

# ============================================================= SLIDE 10 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "The dominant pattern", "LLM-as-judge")
add_text(s, 0.6, 1.68, 11.8, 0.5,
         "An LLM evaluates the output of another system (or of itself) against a rubric written in natural language.",
         14, BODY_DARK, font=BODY_FONT)
# mini diagram
by = 2.35; bh = 1.0
pipeline_box(s, 0.6, by, 3.1, bh, "System\nInput + Output", NAVY, WHITE, size=12.5)
arrow_between(s, 3.85, by, bh, size=20)
pipeline_box(s, 4.35, by, 3.6, bh, "LLM Judge\n+ rubric / guidelines", ACCENT_DK, WHITE, size=12.5)
arrow_between(s, 8.1, by, bh, size=20)
pipeline_box(s, 8.6, by, 3.7, bh, "Score + justification\n(reasoning)", NAVY_LIGHT, WHITE, size=12.5)
top = 3.85; ch = 2.75
add_rect(s, 0.6, top, 5.75, ch, ACCENT_TINT, radius=0.05)
add_rect(s, 6.78, top, 5.75, ch, RISK_TINT, radius=0.05)
add_text(s, 0.95, top + 0.28, 5.1, 0.4, "Advantages", 16, ACCENT_DK, bold=True, font=BODY_FONT)
add_text(s, 7.13, top + 0.28, 5.1, 0.4, "Risks", 16, RISK, bold=True, font=BODY_FONT)
adv = "Evaluates subjective qualities: tone, usefulness, coherence.\nScales without needing human annotators.\nEasy to adapt by changing the rubric."
risk_txt = "Judge bias (self-preference).\nAdditional cost and latency.\nNeeds periodic calibration against humans."
add_text(s, 0.95, top + 0.75, 5.1, 1.9, adv, 12.5, BODY_DARK, font=BODY_FONT, line_spacing=1.35)
add_text(s, 7.13, top + 0.75, 5.1, 1.9, risk_txt, 12.5, BODY_DARK, font=BODY_FONT, line_spacing=1.35)
add_footer(s, 10)

# ============================================================= SLIDE 11 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "Inputs", "Where does the evaluation dataset come from?")
sources = [
    ("Production logs", "Real questions already asked of the system, with their real edge cases."),
    ("Known edge cases", "Ambiguity, out-of-domain questions, adversarial inputs."),
    ("Synthetic generation", "An LLM generates question variations from the documentation."),
    ("Domain experts", "A \"golden set\" hand-curated and validated by people who know the business."),
]
gx = [0.6, 6.75]; gy = [2.35, 4.55]
cw, ch = 5.75, 1.9
idx = 0
for row in range(2):
    for col in range(2):
        x = gx[col]; y = gy[row]
        add_rect(s, x, y, cw, ch, CARD_BG, radius=0.06)
        title, desc = sources[idx]; idx += 1
        icon_row(s, x + 0.3, y + 0.32, cw - 0.6, ch - 0.55, ACCENT_TINT, str(idx), ACCENT_DK, title, desc, badge_d=0.55, desc_size=12.5)
add_text(s, 0.6, 6.62, 11.8, 0.4, "Version the evaluation dataset just like the code.", 12.5, ACCENT_DK, bold=True, italic=True, font=BODY_FONT)
add_footer(s, 11)

# ============================================================= SLIDE 12 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "Reference architecture", "Evals as a gate on Databricks", title_size=30)
row_y = 2.6; row_h = 1.5
boxes12 = [
    "Repo\n(code + prompts)",
    "Databricks Job /\nAsset Bundle",
    "mlflow.genai.evaluate\n(Scorers)",
    "Gate:\npasses threshold?",
    "Unity Catalog /\nModel Serving",
]
fills12 = [NAVY, NAVY, ACCENT_DK, NAVY_LIGHT, ACCENT_DK]
n = len(boxes12)
bw = 2.05; gap = 0.28
total = n * bw + (n - 1) * gap
x = (13.333 - total) / 2
for i, txt in enumerate(boxes12):
    pipeline_box(s, x, row_y, bw, row_h, txt, fills12[i], WHITE, size=11.5)
    x += bw
    if i < n - 1:
        arrow_between(s, x, row_y, row_h, color=ACCENT_DK, size=18)
        x += gap
add_rect(s, 0.6, 4.65, 12.13, 1.05, CARD_BG2, radius=0.06)
add_text(s, 0.95, 4.85, 11.4, 0.7,
         "Each run is traced as an MLflow Experiment run: parameters, dataset, per-case scores and "
         "artifacts — auditable from Unity Catalog.", 13, BODY_DARK, font=BODY_FONT, line_spacing=1.15)
scorers_txt = "Typical scorers: Correctness · Guidelines · Safety · RetrievalGroundedness · RelevanceToQuery"
add_text(s, 0.6, 6.0, 12.13, 0.5, scorers_txt, 13, NAVY, bold=True, font=BODY_FONT, align=PP_ALIGN.CENTER)
add_footer(s, 12)

# ============================================================= SLIDE 13 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "In the delivery pipeline", "Integrating the gate into CI/CD")
row_y = 2.35; row_h = 1.3
boxes13 = ["PR opened", "Build &\nunit tests", "Evals job\n(Databricks)", "Gate:\nscore ≥ threshold?"]
bw = 2.55; gap = 0.5
x = 0.6
for i, txt in enumerate(boxes13):
    fill = NAVY if i < 3 else NAVY_LIGHT
    pipeline_box(s, x, row_y, bw, row_h, txt, fill, WHITE, size=12.5)
    x += bw
    if i < len(boxes13) - 1:
        arrow_between(s, x, row_y, row_h, color=ACCENT_DK, size=20)
        x += gap
add_text(s, 10.35, row_y + row_h + 0.12, 2.3, 0.4, "↓ YES           ↓ NO", 13, RGBColor(0x74,0x86,0x9C), font=BODY_FONT, align=PP_ALIGN.CENTER)
oy = 5.0; ow, oh = 5.75, 1.5
add_rect(s, 0.6, oy, ow, oh, ACCENT_TINT, radius=0.08)
icon_row(s, 0.95, oy + 0.28, ow - 0.7, oh - 0.5, ACCENT, "✓", WHITE,
         "Merge / deploy allowed", "The pipeline continues like any green test suite.", title_color=ACCENT_DK, badge_d=0.6)
add_rect(s, 6.78, oy, ow, oh, RISK_TINT, radius=0.08)
icon_row(s, 7.13, oy + 0.28, ow - 0.7, oh - 0.5, RISK, "✕", WHITE,
         "PR blocked", "Automatic PR comment with the score and the case that failed.", title_color=RISK, badge_d=0.6)
add_footer(s, 13)

# ============================================================= SLIDE 14 ===
s = add_slide(); set_bg(s, NAVY)
add_oval(s, -2.5, -2.8, 6.5, NAVY_LIGHT)
add_oval(s, 10.8, 4.2, 5.5, NAVY_LIGHT)
add_text(s, 0.6, 2.9, 11.5, 0.4, "PART 2 · LIVE", 15, ACCENT, bold=True, font=BODY_FONT)
add_text(s, 0.6, 3.3, 11.5, 1.3, "Live demo", 46, WHITE, bold=True, font=TITLE_FONT)
add_text(s, 0.6, 4.35, 10.8, 0.7, "Building an evals quality gate for a RAG on Databricks", 18, MUTED_LT, font=BODY_FONT)

# ============================================================= SLIDE 15 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "Demo", "What we are going to build")
steps = [
    ("Domain mini RAG", "Questions and answers about Northwind metro IoT sensors: air quality (ICA), noise and vibration."),
    ("Evaluation dataset", "Cases with question + expected answer + reference context."),
    ("Scorers with mlflow.genai.evaluate", "Correctness, Groundedness, RelevanceToQuery and domain Guidelines."),
    ("Define the threshold", "The minimum score per metric that turns the eval into a gate."),
    ("Run and read the result", "The notebook decides: GATE PASSED or GATE BLOCKED."),
]
y0 = 2.15; row_h = 0.92
for i, (t, desc) in enumerate(steps):
    y = y0 + i * row_h
    add_badge(s, 1.0, y + 0.28, 0.56, ACCENT_TINT, str(i + 1), ACCENT_DK, size=19)
    add_text(s, 1.55, y, 10.4, 0.35, t, 15.5, NAVY, bold=True, font=BODY_FONT)
    add_text(s, 1.55, y + 0.34, 10.4, 0.32, desc, 12, BODY_DARK, font=BODY_FONT)
    if i < len(steps) - 1:
        add_rect(s, 1.0, y + 0.80, 10.9, 0.012, RGBColor(0xE3, 0xE8, 0xEF), radius=0.0)
add_footer(s, 15)

# ============================================================= SLIDE 16 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "Demo", "This is what the gate result looks like")
top = 2.15; ch = 4.55; cw = 5.75
add_rect(s, 0.6, top, cw, ch, CARD_BG, radius=0.06)
add_rect(s, 6.78, top, cw, ch, CARD_BG, radius=0.06)
add_text(s, 0.95, top + 0.3, cw - 0.7, 0.4, "Before the fix", 16, NAVY, bold=True, font=BODY_FONT)
add_text(s, 7.13, top + 0.3, cw - 0.7, 0.4, "After the fix", 16, NAVY, bold=True, font=BODY_FONT)
metrics_bad = [("Correctness", "0.71"), ("Relevance", "0.85"), ("Groundedness", "0.58")]
metrics_good = [("Correctness", "0.93"), ("Relevance", "0.90"), ("Groundedness", "0.95")]
for i, (m, v) in enumerate(metrics_bad):
    yy = top + 0.9 + i * 0.62
    add_text(s, 0.95, yy, 3.0, 0.4, m, 13, BODY_DARK, font=BODY_FONT)
    add_text(s, 4.6, yy, 1.4, 0.4, v, 15, RISK, bold=True, font=BODY_FONT, align=PP_ALIGN.RIGHT)
for i, (m, v) in enumerate(metrics_good):
    yy = top + 0.9 + i * 0.62
    add_text(s, 7.13, yy, 3.0, 0.4, m, 13, BODY_DARK, font=BODY_FONT)
    add_text(s, 10.78, yy, 1.4, 0.4, v, 15, ACCENT_DK, bold=True, font=BODY_FONT, align=PP_ALIGN.RIGHT)
badge_y = top + ch - 0.85
add_rect(s, 0.95, badge_y, cw - 0.7, 0.6, RISK, radius=0.5)
add_text(s, 0.95, badge_y, cw - 0.7, 0.6, "✕  GATE: BLOCKED", 16, WHITE, bold=True, font=BODY_FONT, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
add_rect(s, 7.13, badge_y, cw - 0.7, 0.6, ACCENT, radius=0.5)
add_text(s, 7.13, badge_y, cw - 0.7, 0.6, "✓  GATE: PASSED", 16, NAVY, bold=True, font=BODY_FONT, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
add_footer(s, 16)

# ============================================================= SLIDE 17 ===
s = add_slide(); set_bg(s, WHITE)
add_header(s, "Recommendations", "Best practices and common mistakes")
practices = [
    "Evals from day 1, not as a last-minute afterthought",
    "Representative, versioned dataset, not just happy paths",
    "Periodically calibrate the LLM judge against human evaluators",
    "Thresholds per use case, never a generic number",
    "Monitor drift in production: the eval is not a one-off",
    "Treat the score as a risk signal, not as absolute truth",
]
gx = [0.6, 4.85, 9.1]; gy = [2.15, 4.05]
cw, ch = 3.95, 1.75
idx = 0
for row in range(2):
    for col in range(3):
        x = gx[col]; y = gy[row]
        add_rect(s, x, y, cw, ch, ACCENT_TINT if (idx % 2 == 0) else CARD_BG2, radius=0.07)
        add_badge(s, x + 0.42, y + 0.42, 0.55, ACCENT, "✓", WHITE, size=18)
        add_text(s, x + 0.2, y + 0.85, cw - 0.4, 0.85, practices[idx], 12, BODY_DARK, font=BODY_FONT, align=PP_ALIGN.CENTER, line_spacing=1.08)
        idx += 1
add_footer(s, 17)

# ============================================================= SLIDE 18 ===
s = add_slide(); set_bg(s, NAVY)
add_oval(s, 10.6, -2.3, 6.5, NAVY_LIGHT)
add_oval(s, -2.6, 4.5, 5.4, NAVY_LIGHT)
add_text(s, 0.6, 0.75, 10, 0.5, "TO CLOSE", 14, ACCENT, bold=True, font=BODY_FONT)
add_text(s, 0.6, 1.15, 11.5, 0.9, "Three key ideas", 38, WHITE, bold=True, font=TITLE_FONT)
closing = [
    "Without evals, you do not know whether you improved the system or broke it.",
    "Evals turn “I think it works” into an objective, repeatable gate.",
    "Start small: a dataset of 20 cases is already better than none.",
]
y0 = 2.5
for i, t in enumerate(closing):
    y = y0 + i * 0.95
    add_badge(s, 1.05, y + 0.28, 0.56, ACCENT, str(i + 1), NAVY, size=19)
    add_text(s, 1.65, y, 10.6, 0.75, t, 16.5, WHITE, font=BODY_FONT, line_spacing=1.1)
add_text(s, 0.6, 6.05, 11, 0.4, "Thank you — questions", 20, ACCENT, bold=True, font=TITLE_FONT)
add_text(s, 0.6, 6.55, 11.5, 0.4, "Resources: mlflow.org/docs/latest/genai · docs.databricks.com (Mosaic AI Agent Evaluation)", 12.5, MUTED_LT, font=BODY_FONT)

# ------------------------------------------------------------------- save --
out = os.path.join(os.path.dirname(__file__), "evals_quality_gates.pptx")
prs.save(out)
print("Saved:", out, "-", len(prs.slides.__iter__.__self__._sldIdLst), "slides" if False else "")
print("Total slides:", len(prs.slides._sldIdLst))
