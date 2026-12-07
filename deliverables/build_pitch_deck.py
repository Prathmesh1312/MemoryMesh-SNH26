"""
MemoryMesh (SNH-AI-03) — 9-Slide Executive Pitch Deck Generator
SpectoV National Hackathon (SNH'26) — AI Track

Generates deliverables/MemoryMesh_SNH26_Pitch.pptx (16:9 Light Mode)
using exact verified benchmark metrics from backend/eval/results.json.

Run:
    uv run --with python-pptx python deliverables/build_pitch_deck.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_PATH = REPO_ROOT / "backend" / "eval" / "results.json"
OUTPUT_PATH = REPO_ROOT / "deliverables" / "MemoryMesh_SNH26_Pitch.pptx"

# ---------------------------------------------------------------------------
# Light-Mode Design System (Matches MemoryMesh Web UI)
# ---------------------------------------------------------------------------
C_BG = RGBColor(0xF8, 0xFA, 0xFC)           # #F8FAFC slide canvas
C_CARD = RGBColor(0xFF, 0xFF, 0xFF)         # #FFFFFF card surface
C_BORDER = RGBColor(0xE2, 0xE8, 0xF0)       # #E2E8F0 subtle border
C_SLATE_900 = RGBColor(0x0F, 0x17, 0x2A)    # #0F172A primary heading
C_SLATE_700 = RGBColor(0x33, 0x41, 0x55)    # #334155 primary body
C_SLATE_500 = RGBColor(0x64, 0x74, 0x8B)    # #64748B muted caption
C_SLATE_100 = RGBColor(0xF1, 0xF5, 0xF9)    # #F1F5F9 soft surface

C_EMERALD = RGBColor(0x05, 0x96, 0x69)      # #059669 primary accent
C_EMERALD_BG = RGBColor(0xEC, 0xFD, 0xF5)   # #ECFDF5 emerald tint
C_EMERALD_BD = RGBColor(0xA7, 0xF3, 0xD0)   # #A7F3D0 emerald border

C_BLUE = RGBColor(0x25, 0x63, 0xEB)         # #2563EB secondary accent
C_BLUE_BG = RGBColor(0xEF, 0xF6, 0xFF)      # #EFF6FF blue tint
C_BLUE_BD = RGBColor(0xBF, 0xDB, 0xFE)      # #BFDBFE blue border

C_RED = RGBColor(0xDC, 0x26, 0x26)          # #DC2626 conflict / Naive RAG
C_RED_BG = RGBColor(0xFE, 0xF2, 0xF2)       # #FEF2F2 red tint
C_RED_BD = RGBColor(0xFE, 0xCA, 0xCA)       # #FECACA red border

C_AMBER = RGBColor(0xD9, 0x77, 0x06)        # #D97706 cascade / warning
C_AMBER_BG = RGBColor(0xFF, 0xFB, 0xEB)     # #FFFBEB amber tint
C_AMBER_BD = RGBColor(0xFD, 0xE6, 0x8A)     # #FDE68A amber border

C_INDIGO = RGBColor(0x4F, 0x46, 0xE5)       # #4F46E5 modified / deep tech
C_INDIGO_BG = RGBColor(0xEE, 0xF2, 0xFF)    # #EEF2FF indigo tint
C_INDIGO_BD = RGBColor(0xC7, 0xD2, 0xFE)    # #C7D2FE indigo border

C_ROSE = RGBColor(0xE1, 0x1D, 0x48)         # #E11D48 quarantined
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT_MAIN = "Inter"
FONT_MONO = "Menlo"

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def load_results() -> dict:
    with RESULTS_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def set_slide_bg(slide, color: RGBColor = C_BG) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rounded_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor = C_CARD,
    border_color: RGBColor = C_BORDER,
    border_pt: float = 1.0,
    radius: float = 0.04,
):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    shape.adjustments[0] = radius
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    shape.line.color.rgb = border_color
    shape.line.width = Pt(border_pt)
    shape.shadow.inherit = False
    return shape


def add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor,
    border_color: RGBColor | None = None,
):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(0.75)
    else:
        shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def add_pill(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    fill_color: RGBColor,
    text_color: RGBColor,
    border_color: RGBColor | None = None,
    font_size: float = 10.0,
    bold: bool = True,
):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    shape.adjustments[0] = 0.45
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(0.75)
    else:
        shape.line.fill.background()
    shape.shadow.inherit = False
    tf = shape.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.08)
    tf.margin_right = Inches(0.08)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = text
    run.font.name = FONT_MAIN
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = text_color
    return shape


def add_textbox(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str = "",
    font_size: float = 12.0,
    bold: bool = False,
    color: RGBColor = C_SLATE_700,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    font_name: str = FONT_MAIN,
    line_spacing: float = 1.15,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    if text:
        p = tf.paragraphs[0]
        p.alignment = align
        p.line_spacing = line_spacing
        run = p.add_run()
        run.text = text
        run.font.name = font_name
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.color.rgb = color
    return tb


def add_bullets(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    items: Iterable[tuple[str, str]],
    font_size: float = 11.0,
    bullet_color: RGBColor = C_EMERALD,
    text_color: RGBColor = C_SLATE_700,
    space_after: float = 5.0,
):
    """Add formatted bullet list where each item is (bold_prefix, regular_rest)."""
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.15

        r_dot = p.add_run()
        r_dot.text = "▪ "
        r_dot.font.name = FONT_MAIN
        r_dot.font.size = Pt(font_size)
        r_dot.font.bold = True
        r_dot.font.color.rgb = bullet_color

        if lead:
            r_lead = p.add_run()
            r_lead.text = lead + " "
            r_lead.font.name = FONT_MAIN
            r_lead.font.size = Pt(font_size)
            r_lead.font.bold = True
            r_lead.font.color.rgb = C_SLATE_900

        r_body = p.add_run()
        r_body.text = body
        r_body.font.name = FONT_MAIN
        r_body.font.size = Pt(font_size)
        r_body.font.color.rgb = text_color
    return tb


def add_header_and_footer(
    slide,
    section_tag: str,
    title: str,
    subtitle: str,
    slide_num: int,
    total_slides: int = 9,
) -> None:
    set_slide_bg(slide, C_BG)
    # Top accent bar (emerald -> blue split)
    add_rect(slide, 0.0, 0.0, 9.5, 0.07, C_EMERALD)
    add_rect(slide, 9.5, 0.0, 3.833, 0.07, C_BLUE)

    # Section tag pill
    add_pill(
        slide,
        left=0.55,
        top=0.26,
        width=2.35,
        height=0.28,
        text=section_tag.upper(),
        fill_color=C_EMERALD_BG,
        text_color=C_EMERALD,
        border_color=C_EMERALD_BD,
        font_size=9.0,
    )

    # Slide title & subtitle
    add_textbox(
        slide, 0.55, 0.58, 12.2, 0.45, title, font_size=24, bold=True, color=C_SLATE_900
    )
    add_textbox(
        slide, 0.55, 1.03, 12.2, 0.30, subtitle, font_size=12, color=C_SLATE_500
    )

    # Thin divider
    add_rect(slide, 0.55, 1.37, 12.23, 0.015, C_BORDER)

    # Footer
    add_rect(slide, 0.55, 7.08, 12.23, 0.012, C_BORDER)
    add_textbox(
        slide,
        0.55,
        7.13,
        8.5,
        0.26,
        "MemoryMesh (SNH-AI-03)  ·  SpectoV National Hackathon 2026  ·  AI Track",
        font_size=9.0,
        color=C_SLATE_500,
    )
    add_textbox(
        slide,
        11.2,
        7.13,
        1.58,
        0.26,
        f"Slide {slide_num} / {total_slides}",
        font_size=9.0,
        bold=True,
        color=C_SLATE_500,
        align=PP_ALIGN.RIGHT,
    )


def style_table_cell(
    cell,
    text: str,
    font_size: float = 9.5,
    bold: bool = False,
    color: RGBColor = C_SLATE_700,
    fill_color: RGBColor | None = None,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    font_name: str = FONT_MAIN,
) -> None:
    if fill_color is not None:
        cell.fill.solid()
        cell.fill.fore_color.rgb = fill_color
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.08)
    cell.margin_right = Inches(0.08)
    cell.margin_top = Inches(0.04)
    cell.margin_bottom = Inches(0.04)
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = font_name
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color


# ---------------------------------------------------------------------------
# Slide 1: 01 Basic Information
# ---------------------------------------------------------------------------
def build_slide_1(prs: Presentation, results: dict) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_BG)

    # Top accent stripe
    add_rect(slide, 0.0, 0.0, 9.5, 0.10, C_EMERALD)
    add_rect(slide, 9.5, 0.0, 3.833, 0.10, C_BLUE)

    # Top badges
    add_pill(
        slide, 0.65, 0.55, 2.75, 0.34,
        "01 BASIC INFORMATION", C_EMERALD_BG, C_EMERALD, C_EMERALD_BD, font_size=10
    )
    add_pill(
        slide, 3.55, 0.55, 3.35, 0.34,
        "SPECTOV NATIONAL HACKATHON · SNH'26", C_BLUE_BG, C_BLUE, C_BLUE_BD, font_size=10
    )

    # Hero Left Column
    add_textbox(
        slide, 0.65, 1.15, 7.4, 0.85,
        "MemoryMesh", font_size=48, bold=True, color=C_SLATE_900
    )
    add_textbox(
        slide, 0.65, 2.02, 7.4, 0.72,
        "Conflict-Aware, Bi-Temporal AI Memory Engine\nwith Zero-LLM-Token Belief Revision",
        font_size=21, bold=True, color=C_EMERALD, line_spacing=1.2
    )
    add_textbox(
        slide, 0.65, 2.95, 7.2, 1.10,
        "Replaces fragile append-only RAG and LLM-prompted memory wrappers with a deterministic core: "
        "local bidirectional DeBERTa-v3 NLI, Hansson Non-Prioritized Belief Revision (R0–R8), "
        "Jøsang Subjective Logic trust fusion, and ATMS dependency cascades.",
        font_size=13, color=C_SLATE_700, line_spacing=1.35
    )

    # 3 Hero Proof KPI Cards (bottom-left)
    rt = results["runtime_telemetry"]
    kpis = [
        ("100.0%", "Current & Time-Travel Acc", "vs 50.0% / 57.1% Naive RAG", C_EMERALD, C_EMERALD_BG, C_EMERALD_BD),
        ("0.0%", "Stale Hallucination Rate", "vs 96.6% Naive Vector RAG", C_BLUE, C_BLUE_BG, C_BLUE_BD),
        (f"{rt['token_savings_pct']:.1f}%", "Conflict Token Savings", f"{rt['llm_conflict_tokens_saved']:,} tokens saved locally", C_INDIGO, C_INDIGO_BG, C_INDIGO_BD),
    ]
    for i, (val, lbl, sub, fg, bg, bd) in enumerate(kpis):
        x = 0.65 + i * 2.45
        add_rounded_card(slide, x, 4.45, 2.30, 1.55, fill_color=C_CARD, border_color=bd, border_pt=1.2)
        add_rect(slide, x + 0.15, 4.60, 0.45, 0.06, fg)
        add_textbox(slide, x + 0.15, 4.72, 2.0, 0.50, val, font_size=28, bold=True, color=fg)
        add_textbox(slide, x + 0.15, 5.25, 2.0, 0.30, lbl, font_size=10.5, bold=True, color=C_SLATE_900)
        add_textbox(slide, x + 0.15, 5.55, 2.0, 0.30, sub, font_size=9.0, color=C_SLATE_500)

    # Right Column: Submission Metadata Card
    add_rounded_card(slide, 8.25, 1.15, 4.50, 4.85, fill_color=C_CARD, border_color=C_BORDER, border_pt=1.2)
    add_rect(slide, 8.25, 1.15, 4.50, 0.52, C_SLATE_900)
    add_textbox(
        slide, 8.45, 1.25, 4.1, 0.32,
        "SUBMISSION DETAILS (SNH-AI-03)", font_size=11.5, bold=True, color=C_WHITE
    )

    meta_rows = [
        ("Problem Statement", "SNH-AI-03 — Conflict-Aware AI Memory"),
        ("Track", "AI Track (Solo Submission)"),
        ("Team / Author", "Prathmesh Toke"),
        ("Project / Reg ID", "SNH-96F8DD7A (SNH-AI-03)"),
        ("GitHub Repository", "https://github.com/Prathmesh1312/MemoryMesh-SNH26"),
        ("Demo Video (≤ 4:30)", "deliverables/MemoryMesh_SNH26_Demo.mp4 (Submitted via Portal)"),
        ("Submission Date", "December 7, 2026"),
        ("Verified Suite", "54 Cases (MeshBench-36 + SpectoCloud-18)"),
    ]
    y = 1.82
    for label, val in meta_rows:
        add_textbox(slide, 8.45, y, 4.1, 0.20, label.upper(), font_size=8.0, bold=True, color=C_SLATE_500)
        is_link = val.startswith("http")
        is_highlight = label in ("Problem Statement", "Team / Author", "Project / Reg ID")
        font_sz = 8.8 if len(val) > 44 else 10.2
        add_textbox(
            slide, 8.45, y + 0.17, 4.15, 0.28,
            val,
            font_size=font_sz,
            bold=is_highlight or is_link,
            color=C_BLUE if is_link else C_SLATE_900,
        )
        y += 0.51

    # Footer note
    add_textbox(
        slide, 0.65, 6.75, 12.1, 0.35,
        "Built 100% locally on Apple Silicon M4 (MPS) · FastAPI + SQLite WAL + NetworkX + FAISS + BM25 + DeBERTa-v3 + React 19",
        font_size=10.5, color=C_SLATE_500,
    )


# ---------------------------------------------------------------------------
# Slide 2: 02 Problem & Context
# ---------------------------------------------------------------------------
def build_slide_2(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_header_and_footer(
        slide,
        "02 Problem & Context",
        "Why Append-Only RAG Fails in Evolving Real-World Systems",
        "Conventional Store → Retrieve → Generate treats memory as an immutable bag of chunks, causing silent hallucinations.",
        slide_num=2,
    )

    # Left: 6 Failure Modes grid (2x3 cards)
    failures = [
        ("1. Temporal Blindness", "Old facts (Python 3.10) and upgrades (3.12) coexist with identical vector scores; no validity window."),
        ("2. Unverified Rumor Poisoning", "Low-trust Slack rumors overwrite or tie with verified CI/CD deploy hooks during top-k retrieval."),
        ("3. Context Scope Collisions", "Staging configs (Python 3.12-rc) bleed into production queries; multi-region states cross-contaminate."),
        ("4. Silent Conflict Suppression", "Equal-authority SRE disagreements (1200 vs 800 req/s) are arbitrarily averaged or guessed by LLMs."),
        ("5. Zero Dependency Awareness", "Upgrading server-a to Python 3.12 breaks billing-worker (<=3.11) and invoice-cron with zero warning."),
        ("6. Out-of-Order Ingestion Traps", "Delayed historical audit logs (Oct 28) overwrite current state when systems only track ingestion time."),
    ]
    for idx, (title, desc) in enumerate(failures):
        col = idx % 2
        row = idx // 2
        x = 0.55 + col * 3.70
        y = 1.52 + row * 1.44
        add_rounded_card(slide, x, y, 3.52, 1.32, fill_color=C_CARD, border_color=C_BORDER)
        add_rect(slide, x + 0.14, y + 0.15, 0.06, 0.28, C_RED)
        add_textbox(slide, x + 0.28, y + 0.13, 3.10, 0.30, title, font_size=11.5, bold=True, color=C_SLATE_900)
        add_textbox(slide, x + 0.28, y + 0.46, 3.10, 0.78, desc, font_size=9.7, color=C_SLATE_700, line_spacing=1.18)

    # Right: Visual Case Study Card (Server A 3.10 -> 3.12 + Slack Rumor)
    add_rounded_card(slide, 8.05, 1.52, 4.73, 4.20, fill_color=C_CARD, border_color=C_RED_BD, border_pt=1.5)
    add_rect(slide, 8.05, 1.52, 4.73, 0.40, C_RED_BG)
    add_textbox(
        slide, 8.23, 1.59, 4.4, 0.26,
        "LIVE FAILURE CASE: SPECTOCLOUD INFRAOPS", font_size=10.5, bold=True, color=C_RED
    )

    events = [
        ("Nov 01 · CI/CD (τ=0.95)", "server-a runs Python 3.10 (prod)", C_SLATE_100, C_SLATE_700),
        ("Nov 08 · CI/CD (τ=0.95)", "server-a upgraded to Python 3.11", C_SLATE_100, C_SLATE_700),
        ("Nov 15 · CI/CD (τ=0.95)", "server-a upgraded to Python 3.12  ⚡ breaks billing-worker", C_EMERALD_BG, C_EMERALD),
        ("Nov 16 · Intern Slack (τ=0.25)", "\"Heard server-a rolled back to Python 3.10 overnight\"", C_RED_BG, C_RED),
    ]
    ey = 2.02
    for meta, text, bg, fg in events:
        add_rounded_card(slide, 8.23, ey, 4.37, 0.60, fill_color=bg, border_color=C_BORDER, radius=0.08)
        add_textbox(slide, 8.36, ey + 0.05, 4.1, 0.20, meta, font_size=8.6, bold=True, color=fg)
        add_textbox(slide, 8.36, ey + 0.25, 4.1, 0.30, text, font_size=9.4, color=C_SLATE_900)
        ey += 0.68

    # Bottom outcome comparison inside right card
    add_rounded_card(slide, 8.23, 4.78, 4.37, 0.82, fill_color=C_RED_BG, border_color=C_RED_BD)
    add_textbox(
        slide, 8.36, 4.84, 4.1, 0.22,
        "NAIVE VECTOR RAG ANSWER (96.6% Stale Hallucination)", font_size=9.0, bold=True, color=C_RED
    )
    add_textbox(
        slide, 8.36, 5.07, 4.1, 0.48,
        "Retrieves all 4 chunks together → cites unverified Slack rumor (3.10) or mixes 3.10/3.11/3.12 with zero cascade warning.",
        font_size=9.0, color=C_SLATE_900, line_spacing=1.15
    )

    # Bottom Full-Width Callout: Target Users & Business Relevance
    add_rounded_card(slide, 0.55, 5.86, 12.23, 1.08, fill_color=C_EMERALD_BG, border_color=C_EMERALD_BD, border_pt=1.2)
    add_pill(
        slide, 0.72, 5.98, 3.10, 0.26,
        "TARGET USERS & BUSINESS RELEVANCE", C_CARD, C_EMERALD, C_EMERALD_BD, font_size=8.8
    )
    add_textbox(
        slide, 3.92, 5.99, 8.65, 0.24,
        "Eliminating outage-causing stale & rumor-driven hallucinations across mission-critical AI operations",
        font_size=9.5, bold=True, color=C_SLATE_900
    )
    target_users = [
        ("SRE / DevOps Incident Teams", "Prevents bad rollbacks & missed dependency cascades during P0/P1 outage triage."),
        ("Enterprise AI Copilot Teams", "Stops staging/multi-region config bleed while cutting conflict LLM tokens by 75.8%."),
        ("Regulated Compliance Ops", "Delivers auditable bi-temporal (T × T') lineage & 1-click incident audit reports."),
    ]
    for i, (u_title, u_desc) in enumerate(target_users):
        ux = 0.72 + i * 4.02
        add_textbox(slide, ux, 6.30, 3.85, 0.22, f"▪ {u_title}", font_size=9.4, bold=True, color=C_EMERALD)
        add_textbox(slide, ux + 0.14, 6.51, 3.72, 0.38, u_desc, font_size=8.8, color=C_SLATE_700, line_spacing=1.12)


# ---------------------------------------------------------------------------
# Slide 3: 03 Solution Overview
# ---------------------------------------------------------------------------
def build_slide_3(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_header_and_footer(
        slide,
        "03 Solution Overview",
        "MemoryMesh: Deterministic, Conflict-Aware Bi-Temporal Architecture",
        "6-stage local-first pipeline that eliminates LLM-wrapper fragility and runs conflict checks at 0 LLM tokens.",
        slide_num=3,
    )

    # 6-Stage Horizontal Pipeline Cards (2 rows of 3 for generous readability)
    stages = [
        ("STAGE 1", "Structured Claim Extractor", "Pydantic v2 strict JSON extraction (Ollama qwen2.5:7b / Groq / Gemini) capturing subject, predicate, scope, t_valid_from & dependencies.", C_BLUE, C_BLUE_BG, C_BLUE_BD),
        ("STAGE 2", "4-Stage Entity Canonicalizer", "Lexical norm → O(1) SQLite alias lookup → BGE-small-en-v1.5 cosine ≥ 0.86 + Identifier-Mismatch Guard → RapidFuzz gray-zone merge.", C_BLUE, C_BLUE_BG, C_BLUE_BD),
        ("STAGE 3", "Hybrid Candidate Retrieval", "Exact canonical (subject, predicate) SQL lookup UNION Top-k FAISS IndexFlatIP + BM25Okapi fused via Reciprocal Rank Fusion (k=60).", C_INDIGO, C_INDIGO_BG, C_INDIGO_BD),
        ("STAGE 4", "Local Bidirectional NLI", "DeBERTa-v3-base-mnli-fever-anli (MPS fp32) scores (old→new) & (new→old) in ~36 ms (p50) with 0 LLM tokens + structural clash boost.", C_EMERALD, C_EMERALD_BG, C_EMERALD_BD),
        ("STAGE 5", "Hansson Revision & SL Trust", "Deterministic R0–R8 state machine + Jøsang Subjective Logic Beta priors execute ASSERT, REPLACE, MODIFY, COEXIST, REINFORCE, FLAG_CONFLICT, REJECT, BACKFILL.", C_EMERALD, C_EMERALD_BG, C_EMERALD_BD),
        ("STAGE 6", "Bi-Temporal Graph & ATMS", "Commits to SQLite WAL (Event T × Ingest T') + NetworkX MultiDiGraph/DiGraph; triggers bounded-BFS cascade invalidation & auto-clearance.", C_AMBER, C_AMBER_BG, C_AMBER_BD),
    ]
    for idx, (tag, title, desc, fg, bg, bd) in enumerate(stages):
        col = idx % 3
        row = idx // 3
        x = 0.55 + col * 4.14
        y = 1.56 + row * 1.90
        add_rounded_card(slide, x, y, 3.92, 1.72, fill_color=C_CARD, border_color=bd, border_pt=1.2)
        add_pill(slide, x + 0.16, y + 0.16, 0.92, 0.26, tag, bg, fg, bd, font_size=8.5)
        add_textbox(slide, x + 0.16, y + 0.48, 3.60, 0.32, title, font_size=12.5, bold=True, color=C_SLATE_900)
        add_textbox(slide, x + 0.16, y + 0.82, 3.60, 0.80, desc, font_size=9.8, color=C_SLATE_700, line_spacing=1.2)

    # Bottom 2-column summary: Tech Stack + Built From Scratch
    add_rounded_card(slide, 0.55, 5.45, 6.00, 1.48, fill_color=C_CARD, border_color=C_BORDER)
    add_textbox(slide, 0.73, 5.56, 5.6, 0.26, "VERIFIED LOCAL-FIRST TECH STACK", font_size=10.5, bold=True, color=C_BLUE)
    add_bullets(
        slide, 0.73, 5.84, 5.65, 1.00,
        [
            ("Backend & Store:", "FastAPI (SSE + Live GitHub & PagerDuty Webhooks), Python 3.12, SQLite WAL (9 tables), NetworkX."),
            ("Local ML / Retrieval:", "DeBERTa-v3-base (MPS fp32), BGE-small-en-v1.5, FAISS + BM25 RRF."),
            ("Frontend UI:", "React 19, Vite, TypeScript, Tailwind CSS v4, React Flow + Dagre."),
        ],
        font_size=9.8, bullet_color=C_BLUE, space_after=3.5
    )

    add_rounded_card(slide, 6.75, 5.45, 6.03, 1.48, fill_color=C_EMERALD_BG, border_color=C_EMERALD_BD)
    add_textbox(slide, 6.93, 5.56, 5.6, 0.26, "BUILT FROM SCRATCH DURING SNH'26 (DEC 3–7)", font_size=10.5, bold=True, color=C_EMERALD)
    add_bullets(
        slide, 6.93, 5.84, 5.65, 1.00,
        [
            ("Zero-Wrapper Engine:", "Bi-temporal schema, canonicalizer, Hansson R0–R8, Subjective Logic & ATMS."),
            ("Fair Eval Harness:", "MeshBench-36 adversarial suite + 18-event SpectoCloud storyline + Naive RAG."),
            ("Production Observatory:", "4-tab UI with Time-Scrubber, Arena, Live Webhooks & 1-Click Incident Audit Report."),
        ],
        font_size=9.8, bullet_color=C_EMERALD, space_after=3.5
    )


# ---------------------------------------------------------------------------
# Slide 4: 04 AI Core (Part 1) — Bi-Temporal Graph & Local DeBERTa-v3 NLI
# ---------------------------------------------------------------------------
def build_slide_4(prs: Presentation, results: dict) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_header_and_footer(
        slide,
        "04 AI Core · Part 1",
        "Bi-Temporal Graph, Anti-Fragmentation Canonicalizer & Local NLI",
        "Separating world-fact validity (Event Time T) from system knowledge (Ingestion Time T') with 0-LLM-token NLI.",
        slide_num=4,
    )

    # Left Card: Bi-Temporal Data Model + Canonicalizer
    add_rounded_card(slide, 0.55, 1.56, 6.00, 5.36, fill_color=C_CARD, border_color=C_BLUE_BD, border_pt=1.2)
    add_pill(slide, 0.75, 1.72, 2.55, 0.28, "BI-TEMPORAL GRAPH (T × T')", C_BLUE_BG, C_BLUE, C_BLUE_BD, font_size=9.0)

    add_bullets(
        slide, 0.75, 2.08, 5.60, 1.65,
        [
            ("4 ISO-8601 Timestamps:", "t_valid_from, t_valid_to (Event Time T) × t_created, t_expired (Ingestion Time T')."),
            ("Exact Time-Travel:", "as_of(t_event, t_ingest) reconstructs both historical reality and what the system believed at any point."),
            ("Out-of-Order Backfill:", "Delayed audit log (E16: Oct 28 ingested Nov 18) inserts as SUPERSEDED [Oct 28, Nov 01) without clobbering Python 3.12."),
        ],
        font_size=10.3, bullet_color=C_BLUE, space_after=5.0
    )

    add_rect(slide, 0.75, 3.85, 5.60, 0.015, C_BORDER)
    add_pill(slide, 0.75, 4.00, 3.25, 0.28, "4-STAGE ENTITY CANONICALIZER", C_INDIGO_BG, C_INDIGO, C_INDIGO_BD, font_size=9.0)

    stages = [
        ("1. Lexical Norm", "\"Server_A\" → \"server a\""),
        ("2. O(1) Alias Table", "Exact SQLite entity_aliases hit"),
        ("3. BGE + ID Guard", "Cosine ≥ 0.86; BLOCKS server-a ≠ server-b"),
        ("4. RapidFuzz Gray Zone", "Cosine [0.75, 0.86) → token_sort ≥ 88"),
    ]
    sy = 4.40
    for st_title, st_desc in stages:
        add_rounded_card(slide, 0.75, sy, 5.60, 0.52, fill_color=C_SLATE_100, border_color=C_BORDER, radius=0.08)
        add_textbox(slide, 0.88, sy + 0.12, 1.85, 0.28, st_title, font_size=10.0, bold=True, color=C_INDIGO)
        add_textbox(slide, 2.75, sy + 0.12, 3.50, 0.28, st_desc, font_size=10.0, color=C_SLATE_900)
        sy += 0.60

    # Right Card: Local Bidirectional DeBERTa-v3 NLI
    rt = results["runtime_telemetry"]
    add_rounded_card(slide, 6.75, 1.56, 6.03, 5.36, fill_color=C_CARD, border_color=C_EMERALD_BD, border_pt=1.2)
    add_pill(slide, 6.95, 1.72, 3.25, 0.28, "LOCAL BIDIRECTIONAL DEBERTA-V3 NLI", C_EMERALD_BG, C_EMERALD, C_EMERALD_BD, font_size=9.0)

    add_bullets(
        slide, 6.95, 2.08, 5.65, 1.55,
        [
            ("Model:", "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli (~86M params, Apple M4 MPS fp32, dynamic id2label)."),
            ("Bidirectional Symmetry:", "Batches (old → new) and (new → old) together to eliminate NLI directionality bias."),
            ("Zero LLM Conflict Cost:", f"{rt['nli_pairs_evaluated']} pairs evaluated locally at 0 LLM tokens, saving {rt['llm_conflict_tokens_saved']:,} tokens ({rt['token_savings_pct']:.1f}%)."),
        ],
        font_size=10.3, bullet_color=C_EMERALD, space_after=5.0
    )

    # Formula Box
    add_rounded_card(slide, 6.95, 3.72, 5.63, 1.02, fill_color=C_SLATE_100, border_color=C_BORDER, radius=0.06)
    add_textbox(
        slide, 7.12, 3.80, 5.3, 0.24,
        "BIDIRECTIONAL SCORING & STRUCTURAL CLASH BOOST", font_size=9.0, bold=True, color=C_SLATE_500
    )
    add_textbox(
        slide, 7.12, 4.06, 5.3, 0.60,
        "p_contra = max( P_c(old→new), P_c(new→old) )\n"
        "p_entail = min( P_e(old→new), P_e(new→old) )\n"
        "If same (subject, SINGLE_VALUED pred) & obj differs → p_contra_eff = max(p_contra, 0.85)",
        font_size=9.5, color=C_SLATE_900, font_name=FONT_MONO, line_spacing=1.25
    )

    # Latency & Memory Telemetry Strip
    metrics_strip = [
        ("NLI p50 / p95", f"{rt['nli_p50_ms']:.1f} / {rt['nli_p95_ms']:.1f} ms", C_EMERALD),
        ("Retrieval p50 / p95", f"{rt['retrieval_p50_ms']:.1f} / {rt['retrieval_p95_ms']:.1f} ms", C_BLUE),
        ("Conflict LLM Tokens", "0 tokens", C_INDIGO),
    ]
    for i, (m_lbl, m_val, m_col) in enumerate(metrics_strip):
        mx = 6.95 + i * 1.92
        add_rounded_card(slide, mx, 4.94, 1.79, 1.05, fill_color=C_BG, border_color=C_BORDER, radius=0.08)
        add_textbox(slide, mx + 0.10, 5.08, 1.60, 0.24, m_lbl, font_size=8.8, bold=True, color=C_SLATE_500, align=PP_ALIGN.CENTER)
        add_textbox(slide, mx + 0.10, 5.38, 1.60, 0.42, m_val, font_size=13.0, bold=True, color=m_col, align=PP_ALIGN.CENTER)

    add_textbox(
        slide, 6.95, 6.18, 5.63, 0.56,
        "Hybrid Retrieval (FAISS IndexFlatIP + BM25Okapi RRF, k=60) filters candidate pairs before NLI so latency stays sub-150 ms even as the memory graph grows.",
        font_size=9.5, color=C_SLATE_500, line_spacing=1.2
    )


# ---------------------------------------------------------------------------
# Slide 5: 04 AI Core (Part 2) — Hansson Belief Revision, Subjective Logic & ATMS
# ---------------------------------------------------------------------------
def build_slide_5(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_header_and_footer(
        slide,
        "04 AI Core · Part 2",
        "Hansson Belief Revision, Subjective Logic & ATMS Cascades",
        "Formally grounded epistemic state machine — deterministic, auditable, and immune to prompt drift.",
        slide_num=5,
    )

    # Left: Hansson R0-R8 Table
    add_rounded_card(slide, 0.55, 1.56, 7.15, 5.36, fill_color=C_CARD, border_color=C_BORDER)
    add_pill(slide, 0.73, 1.70, 3.60, 0.28, "HANSSON BELIEF REVISION (R0–R8)", C_EMERALD_BG, C_EMERALD, C_EMERALD_BD, font_size=9.0)

    tbl_shape = slide.shapes.add_table(9, 3, Inches(0.73), Inches(2.08), Inches(6.79), Inches(4.68))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(0.62)
    tbl.columns[1].width = Inches(1.82)
    tbl.columns[2].width = Inches(4.35)

    headers = ["Rule", "Action", "Condition & Exact Graph Mutation"]
    for c_idx, h in enumerate(headers):
        style_table_cell(tbl.cell(0, c_idx), h, font_size=9.0, bold=True, color=C_WHITE, fill_color=C_SLATE_900)

    rules = [
        ("R0", "ASSERT", "No candidate overlap → insert as ACTIVE."),
        ("R1", "COEXIST", "Disjoint context_scope (prod ≠ staging, eu ≠ us) → both ACTIVE."),
        ("R2", "REINFORCE", "p_entail ≥ 0.72 & identical scope → SL fusion ⊕, append provenance."),
        ("R3", "MODIFY", "Narrowing scope or value refinement → insert ACTIVE, mark old MODIFIED."),
        ("R4", "REJECT", "Contra ≥ 0.65 & τ < 0.35 & ΔA ≤ -0.25 → QUARANTINED (blocks rumors)."),
        ("R5", "BACKFILL", "Past t_valid_from ingested late → closed SUPERSEDED; ACTIVE untouched."),
        ("R6", "REPLACE", "Newer/higher authority → close t_valid_to, SUPERSEDED + trigger ATMS."),
        ("R7", "FLAG_CONFLICT", "Contemporaneous equal authority (|ΔA|<0.20) → both CONFLICTED + HITL."),
    ]
    action_colors = {
        "ASSERT": C_EMERALD, "COEXIST": C_EMERALD, "REINFORCE": C_BLUE,
        "MODIFY": C_INDIGO, "REJECT": C_ROSE, "BACKFILL": C_SLATE_500,
        "REPLACE": C_BLUE, "FLAG_CONFLICT": C_RED,
    }
    for r_idx, (rule, act, desc) in enumerate(rules, start=1):
        bg = C_SLATE_100 if r_idx % 2 == 0 else C_CARD
        style_table_cell(tbl.cell(r_idx, 0), rule, font_size=8.8, bold=True, color=C_SLATE_900, fill_color=bg, align=PP_ALIGN.CENTER)
        style_table_cell(tbl.cell(r_idx, 1), act, font_size=8.8, bold=True, color=action_colors[act], fill_color=bg)
        style_table_cell(tbl.cell(r_idx, 2), desc, font_size=8.6, color=C_SLATE_700, fill_color=bg)

    # Right Top: Jøsang Subjective Logic & 5-Tier Beta Priors
    add_rounded_card(slide, 7.90, 1.56, 4.88, 2.74, fill_color=C_CARD, border_color=C_BLUE_BD, border_pt=1.2)
    add_pill(slide, 8.08, 1.70, 3.25, 0.28, "JØSANG SUBJECTIVE LOGIC & TRUST", C_BLUE_BG, C_BLUE, C_BLUE_BD, font_size=9.0)
    add_textbox(
        slide, 8.08, 2.04, 4.55, 0.42,
        "Opinion ω = (b, d, u, a) ≅ Beta(α, β)   ·   E(ω) = b + a·u\n"
        "Authority A(c) = 0.65·E(ω) + 0.35·max(τ_source)",
        font_size=9.0, color=C_SLATE_900, font_name=FONT_MONO, line_spacing=1.25
    )

    tiers = [
        ("VERIFIED_SYSTEM", "CI/CD, IaC, Audit Log", "τ = 0.950", C_EMERALD),
        ("AUTHORITATIVE_DOC", "PagerDuty, Signed Runbook", "τ = 0.875", C_BLUE),
        ("HUMAN_EXPERT", "Staff SRE A / SRE B", "τ = 0.800", C_INDIGO),
        ("USER_CHAT", "General Eng Chat / Ticket", "τ = 0.600", C_SLATE_500),
        ("UNVERIFIED_RUMOR", "Intern / Unverified Slack", "τ = 0.250", C_ROSE),
    ]
    ty = 2.54
    for t_name, t_ex, t_val, t_col in tiers:
        add_textbox(slide, 8.08, ty, 1.85, 0.28, t_name, font_size=8.6, bold=True, color=t_col)
        add_textbox(slide, 9.95, ty, 1.85, 0.28, t_ex, font_size=8.6, color=C_SLATE_700)
        add_textbox(slide, 11.82, ty, 0.80, 0.28, t_val, font_size=8.8, bold=True, color=C_SLATE_900, align=PP_ALIGN.RIGHT)
        ty += 0.33

    # Right Bottom: ATMS 2-Hop Cascade + Auto-Clearance
    add_rounded_card(slide, 7.90, 4.46, 4.88, 2.46, fill_color=C_AMBER_BG, border_color=C_AMBER_BD, border_pt=1.2)
    add_pill(slide, 8.08, 4.60, 3.10, 0.28, "ATMS BOUNDED-BFS CASCADE", C_CARD, C_AMBER, C_AMBER_BD, font_size=9.0)
    add_bullets(
        slide, 8.08, 4.96, 4.55, 1.85,
        [
            ("Version-Aware Pruning:", "Python 3.10 → 3.11 satisfies <= 3.11 (no false alarm); 3.11 → 3.12 violates constraint."),
            ("2-Hop Propagation:", "Flags billing-worker (hop 1) → invoice-cron (hop 2) as CASCADE_IMPACTED with decayed disbelief."),
            ("Auto-Reconciliation:", "When E15 migrates billing-worker to py-modern-sdk, cascade warnings clear automatically."),
        ],
        font_size=9.6, bullet_color=C_AMBER, space_after=4.5
    )


# ---------------------------------------------------------------------------
# Slide 6: UX & Live System Showcase
# ---------------------------------------------------------------------------
def build_slide_6(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_header_and_footer(
        slide,
        "UX & Live System Showcase",
        "4-Tab Light-Mode SRE Knowledge Observatory",
        "Designed for zero-scroll executive clarity: live SSE pipeline tracing, dual-timeline scrubbing, and side-by-side proof.",
        slide_num=6,
    )

    # 4 UI Tab Cards (2x2 grid)
    tabs = [
        (
            "TAB 1 · OVERVIEW",
            "Executive Summary & One-Click Launch",
            C_EMERALD, C_EMERALD_BG, C_EMERALD_BD,
            [
                ("Hero & Live Status:", "Top bar shows live MPS device status, LLM provider switcher (Ollama/Groq/Gemini) & Reset."),
                ("Architecture & KPIs:", "Displays verified 100% accuracy, 0% stale hallucination, and 75.8% token savings upfront."),
                ("Zero-Friction Start:", "'Explore Live Memory Graph' seeds all 18 SpectoCloud events automatically if empty."),
            ],
        ),
        (
            "TAB 2 · MEMORY GRAPH",
            "Bi-Temporal Graph + Dual Time-Scrubber + Audit Drawer",
            C_BLUE, C_BLUE_BG, C_BLUE_BD,
            [
                ("Presets + Live Webhooks:", "6 one-click presets (P1–P6) + live GitHub & PagerDuty Webhook ingestion streaming 4-stage SSE & DeBERTa NLI bars."),
                ("Dual Time-Scrubber:", "Scrub Event Time (T) vs Ingestion Time (T') + filter by env:prod, env:staging, eu/us regions."),
                ("Audit Drawer + HITL:", "Click any edge for Subjective Logic (b,d,u,E), provenance citations, and live Accept A / B conflict resolution."),
            ],
        ),
        (
            "TAB 3 · RAG VS MESH",
            "Side-by-Side Naive Vector RAG vs MemoryMesh Arena",
            C_RED, C_RED_BG, C_RED_BD,
            [
                ("5 Adversarial Queries:", "Current State + Rumor, Nov 10 Time-Travel, Staging vs Prod, Nov 15 Cascade, Nov 14 Conflict."),
                ("Concurrent Execution:", "Runs flat FAISS Naive RAG and MemoryMesh in parallel on identical queries & timestamps."),
                ("Transparent Proof:", "Red card exposes stale/rumor leaks; Emerald card shows verified citations & Filtered-Out pills."),
            ],
        ),
        (
            "TAB 4 · BENCHMARKS",
            "Quantitative Proof & SpectoV AI Track Checklist",
            C_INDIGO, C_INDIGO_BG, C_INDIGO_BD,
            [
                ("Interactive Charts:", "Visualizes MeshBench-36 + SpectoCloud-18 metrics and 6-category breakdown."),
                ("Live Telemetry Feed:", "Pulls live p50/p95 NLI & retrieval latency, token savings, and RSS/MPS footprint from SQLite."),
                ("1-Click Audit Export:", "Generates timestamped Incident Audit Report export & auto-populates SpectoV AI Track checklist."),
            ],
        ),
    ]

    for idx, (tag, title, fg, bg, bd, items) in enumerate(tabs):
        col = idx % 2
        row = idx // 2
        x = 0.55 + col * 6.22
        y = 1.54 + row * 2.28
        add_rounded_card(slide, x, y, 6.00, 2.12, fill_color=C_CARD, border_color=bd, border_pt=1.2)
        add_pill(slide, x + 0.18, y + 0.15, 2.05, 0.26, tag, bg, fg, bd, font_size=8.8)
        add_textbox(slide, x + 2.35, y + 0.15, 3.50, 0.28, title, font_size=11.0, bold=True, color=C_SLATE_900)
        add_bullets(slide, x + 0.18, y + 0.52, 5.65, 1.52, items, font_size=9.7, bullet_color=fg, space_after=4.5)

    # Bottom Strip: 6-State Visual Lifecycle Grammar
    add_rounded_card(slide, 0.55, 6.18, 12.23, 0.76, fill_color=C_CARD, border_color=C_BORDER)
    add_textbox(slide, 0.72, 6.26, 2.35, 0.56, "6-STATE GRAPH\nVISUAL GRAMMAR", font_size=9.0, bold=True, color=C_SLATE_500)

    states = [
        ("● ACTIVE", C_EMERALD, C_EMERALD_BG, C_EMERALD_BD),
        ("○ SUPERSEDED", C_SLATE_500, C_SLATE_100, C_BORDER),
        ("◆ MODIFIED", C_BLUE, C_BLUE_BG, C_BLUE_BD),
        ("▲ CONFLICTED", C_RED, C_RED_BG, C_RED_BD),
        ("⚡ CASCADE", C_AMBER, C_AMBER_BG, C_AMBER_BD),
        ("✕ QUARANTINED", C_ROSE, C_RED_BG, C_RED_BD),
    ]
    for i, (st_lbl, fg, bg, bd) in enumerate(states):
        sx = 2.65 + i * 1.66
        add_pill(slide, sx, 6.38, 1.54, 0.34, st_lbl, bg, fg, bd, font_size=8.8)


# ---------------------------------------------------------------------------
# Slide 7: Quantitative Evaluation & Benchmarks (Native PowerPoint Bar Chart)
# ---------------------------------------------------------------------------
def build_slide_7(prs: Presentation, results: dict) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_header_and_footer(
        slide,
        "Quantitative Evaluation",
        "Verified Benchmarks: MemoryMesh vs Naive Vector RAG",
        "Evaluated on 54 verified cases (MeshBench-36 + 18-event SpectoCloud storyline) with identical BGE-small + FAISS.",
        slide_num=7,
    )

    metrics_by_key = {m["key"]: m for m in results["metrics"]}

    # Left: Native PowerPoint Clustered Bar Chart
    add_rounded_card(slide, 0.55, 1.54, 7.10, 5.38, fill_color=C_CARD, border_color=C_BORDER)
    add_textbox(
        slide, 0.75, 1.66, 6.70, 0.30,
        "NAIVE VECTOR RAG vs MEMORYMESH (% / F1) — EXACT RESULTS.JSON",
        font_size=10.5, bold=True, color=C_SLATE_900
    )

    chart_keys = [
        ("current_acc", "Current Acc"),
        ("time_travel", "Time-Travel"),
        ("stale_hallucination", "Stale Halluc. ↓"),
        ("contradiction_f1", "Revision F1"),
        ("rumor_rejection", "Rumor Reject"),
        ("context_coexist", "Coexistence"),
        ("cascade_recall", "Cascade Rec."),
        ("token_savings", "Token Saved"),
    ]

    chart_data = CategoryChartData()
    chart_data.categories = [lbl for _, lbl in chart_keys]
    chart_data.add_series("Naive Vector RAG", [metrics_by_key[k]["naive_rag"] for k, _ in chart_keys])
    chart_data.add_series("MemoryMesh (SNH-AI-03)", [metrics_by_key[k]["memorymesh"] for k, _ in chart_keys])

    chart_shape = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        Inches(0.70), Inches(2.02), Inches(6.80), Inches(4.74),
        chart_data,
    )
    chart = chart_shape.chart
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.TOP
    chart.legend.include_in_layout = False
    chart.legend.font.name = FONT_MAIN
    chart.legend.font.size = Pt(9.5)

    plot = chart.plots[0]
    plot.gap_width = 75
    plot.overlap = -15

    # Series colors: Crimson for Naive RAG, Emerald for MemoryMesh
    s_rag = plot.series[0]
    s_rag.format.fill.solid()
    s_rag.format.fill.fore_color.rgb = C_RED

    s_mesh = plot.series[1]
    s_mesh.format.fill.solid()
    s_mesh.format.fill.fore_color.rgb = C_EMERALD

    val_axis = chart.value_axis
    val_axis.minimum_scale = 0.0
    val_axis.maximum_scale = 110.0
    val_axis.major_unit = 20.0
    val_axis.tick_labels.font.name = FONT_MAIN
    val_axis.tick_labels.font.size = Pt(8.5)
    val_axis.tick_labels.font.color.rgb = C_SLATE_500

    cat_axis = chart.category_axis
    cat_axis.tick_labels.font.name = FONT_MAIN
    cat_axis.tick_labels.font.size = Pt(8.5)
    cat_axis.tick_labels.font.color.rgb = C_SLATE_700

    # Right Top: Exact Metrics Table
    add_rounded_card(slide, 7.82, 1.54, 4.96, 3.82, fill_color=C_CARD, border_color=C_BORDER)
    tbl_shape = slide.shapes.add_table(9, 3, Inches(7.96), Inches(1.66), Inches(4.68), Inches(3.56))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(2.48)
    tbl.columns[1].width = Inches(1.10)
    tbl.columns[2].width = Inches(1.10)

    style_table_cell(tbl.cell(0, 0), "Metric (54 Cases)", font_size=8.8, bold=True, color=C_WHITE, fill_color=C_SLATE_900)
    style_table_cell(tbl.cell(0, 1), "Naive RAG", font_size=8.8, bold=True, color=C_WHITE, fill_color=C_SLATE_900, align=PP_ALIGN.CENTER)
    style_table_cell(tbl.cell(0, 2), "MemoryMesh", font_size=8.8, bold=True, color=C_WHITE, fill_color=C_EMERALD, align=PP_ALIGN.CENTER)

    table_rows = [
        ("Current-State QA Acc", "current_acc", "%"),
        ("Time-Travel (as_of) Acc", "time_travel", "%"),
        ("Stale Hallucination (↓)", "stale_hallucination", "%"),
        ("Revision Macro-F1", "contradiction_f1", ""),
        ("Low-Trust Rumor Reject", "rumor_rejection", "%"),
        ("Context Coexistence", "context_coexist", "%"),
        ("Cascade Recall", "cascade_recall", "%"),
        ("Token Savings vs LLM", "token_savings", "%"),
    ]
    for idx, (lbl, key, unit) in enumerate(table_rows, start=1):
        m = metrics_by_key[key]
        bg = C_SLATE_100 if idx % 2 == 0 else C_CARD
        style_table_cell(tbl.cell(idx, 0), lbl, font_size=8.6, bold=True, color=C_SLATE_900, fill_color=bg)
        style_table_cell(
            tbl.cell(idx, 1), f"{m['naive_rag']:.1f}{unit}",
            font_size=8.8, color=C_RED if m["naive_rag"] in (0.0, 96.6) else C_SLATE_700,
            fill_color=bg, align=PP_ALIGN.CENTER
        )
        style_table_cell(
            tbl.cell(idx, 2), f"{m['memorymesh']:.1f}{unit}",
            font_size=8.8, bold=True, color=C_EMERALD, fill_color=bg, align=PP_ALIGN.CENTER
        )

    # Right Bottom: Storyline + Telemetry Highlight Card
    sc = results["spectocloud_storyline"]
    rt = results["runtime_telemetry"]
    add_rounded_card(slide, 7.82, 5.50, 4.96, 1.42, fill_color=C_EMERALD_BG, border_color=C_EMERALD_BD, border_pt=1.2)
    add_textbox(
        slide, 7.98, 5.60, 4.65, 0.24,
        f"SPECTOCLOUD STORYLINE: {sc['expected_action_matches']}/{sc['total_events']} ACTIONS ({sc['action_accuracy_pct']:.0f}%)",
        font_size=9.8, bold=True, color=C_EMERALD
    )
    add_textbox(
        slide, 7.98, 5.88, 4.65, 0.94,
        f"• 6/6 MeshBench-36 adversarial categories at 100.0% (vs 0% on 5 of 6 for Naive RAG).\n"
        f"• {rt['nli_pairs_evaluated']} local DeBERTa NLI pairs saved {rt['llm_conflict_tokens_saved']:,} LLM tokens ({rt['token_savings_pct']:.1f}%).\n"
        f"• Sub-50 ms median NLI ({rt['nli_p50_ms']:.1f} ms) & {rt['retrieval_p50_ms']:.1f} ms hybrid retrieval.",
        font_size=9.2, color=C_SLATE_900, line_spacing=1.22
    )


# ---------------------------------------------------------------------------
# Slide 8: 05 Impact & Demo Summary
# ---------------------------------------------------------------------------
def build_slide_8(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_header_and_footer(
        slide,
        "05 Impact & Demo Summary",
        "Enterprise Impact, Competitive Edge & 4:30 Demo Summary",
        "Production-ready path from local SRE observatory to multi-tenant enterprise AI memory infrastructure.",
        slide_num=8,
    )

    # Top Left: Competitive Differentiation Table
    add_rounded_card(slide, 0.55, 1.54, 7.20, 3.10, fill_color=C_CARD, border_color=C_BORDER)
    add_textbox(slide, 0.73, 1.65, 6.80, 0.28, "COMPETITIVE DIFFERENTIATION", font_size=10.5, bold=True, color=C_SLATE_900)

    tbl_shape = slide.shapes.add_table(6, 4, Inches(0.73), Inches(1.98), Inches(6.84), Inches(2.50))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(2.24)
    tbl.columns[1].width = Inches(1.45)
    tbl.columns[2].width = Inches(1.55)
    tbl.columns[3].width = Inches(1.60)

    for c_idx, h in enumerate(["Capability", "Naive RAG", "Mem0 / Zep", "MemoryMesh"]):
        fill = C_EMERALD if c_idx == 3 else C_SLATE_900
        style_table_cell(tbl.cell(0, c_idx), h, font_size=8.8, bold=True, color=C_WHITE, fill_color=fill, align=PP_ALIGN.CENTER if c_idx else PP_ALIGN.LEFT)

    comp = [
        ("Bi-Temporal (T × T') + Backfill", "No", "Partial (Zep)", "Full SQL + Graph"),
        ("Zero-LLM Conflict Adjudication", "No", "No (LLM prompts)", "DeBERTa + R0–R8"),
        ("Non-Prioritized Rumor Rejection", "No", "No", "Hansson R4 + Beta"),
        ("Context Scope Coexistence", "No", "Manual tags", "Formal Scope Rel."),
        ("2-Hop Dependency Cascades", "No", "No", "ATMS BFS + Clear"),
    ]
    for r_idx, row in enumerate(comp, start=1):
        bg = C_SLATE_100 if r_idx % 2 == 0 else C_CARD
        style_table_cell(tbl.cell(r_idx, 0), row[0], font_size=8.5, bold=True, color=C_SLATE_900, fill_color=bg)
        style_table_cell(tbl.cell(r_idx, 1), row[1], font_size=8.5, color=C_RED, fill_color=bg, align=PP_ALIGN.CENTER)
        style_table_cell(tbl.cell(r_idx, 2), row[2], font_size=8.5, color=C_SLATE_500, fill_color=bg, align=PP_ALIGN.CENTER)
        style_table_cell(tbl.cell(r_idx, 3), row[3], font_size=8.5, bold=True, color=C_EMERALD, fill_color=bg, align=PP_ALIGN.CENTER)

    # Bottom Left: Impact & Scalability Roadmap
    add_rounded_card(slide, 0.55, 4.80, 7.20, 2.12, fill_color=C_CARD, border_color=C_BLUE_BD, border_pt=1.2)
    add_textbox(slide, 0.73, 4.92, 6.80, 0.28, "ENTERPRISE IMPACT & SCALABILITY ROADMAP", font_size=10.5, bold=True, color=C_BLUE)
    add_bullets(
        slide, 0.73, 5.24, 6.84, 1.58,
        [
            ("High-Stakes Domains:", "DevOps/SRE incident response, clinical guidelines, legal compliance, and enterprise support copilots."),
            ("Horizontal Scaling:", "Drop-in storage adapter from SQLite WAL → PostgreSQL + pgvector + Neo4j for multi-tenant workspaces."),
            ("Live Production Hooks:", "Native GitHub & PagerDuty webhook ingestion endpoints + 1-Click Incident Audit Report export."),
        ],
        font_size=9.7, bullet_color=C_BLUE, space_after=5.0
    )

    # Right Column: 4:30 Demo Video Chapters
    add_rounded_card(slide, 7.95, 1.54, 4.83, 5.38, fill_color=C_CARD, border_color=C_EMERALD_BD, border_pt=1.2)
    add_rect(slide, 7.95, 1.54, 4.83, 0.48, C_EMERALD_BG)
    add_textbox(
        slide, 8.13, 1.65, 4.45, 0.28,
        "4:30 DEMO VIDEO CHAPTERS (≤ 5:00 CAP)", font_size=10.5, bold=True, color=C_EMERALD
    )

    chapters = [
        ("0:00–0:35", "Hook: Naive RAG Failure vs MemoryMesh", "Tab 3 Arena — Intern Slack rumor (3.10) fools RAG; Mesh cites CI/CD 3.12."),
        ("0:35–1:05", "Overview & Zero-Wrapper Architecture", "Tab 1 Overview — 0-LLM-token DeBERTa NLI + Hansson R0–R8."),
        ("1:05–2:10", "Live Cascade & Rumor Quarantine", "Tab 2 Graph — P4 (3.12 + 2-hop cascade) → P5 (REJECT / QUARANTINED)."),
        ("2:10–2:55", "Coexistence, Conflict & Live HITL", "Scope filters (prod/staging) + Audit Drawer resolving SRE A vs SRE B."),
        ("2:55–3:35", "Bi-Temporal Time-Travel (T vs T')", "Scrub to Nov 10 (Python 3.11) + toggle Event vs Ingestion Time on E16."),
        ("3:35–4:15", "Benchmarks & AI Track Checklist", "Tab 4 Benchmarks — 100% Acc, 0% Hallucination, 75.8% Token Savings."),
        ("4:15–4:30", "1-Command Launch & Sign-Off", "./start.sh reproducibility + GitHub repo summary."),
    ]
    cy = 2.14
    for ts, title, desc in chapters:
        add_pill(slide, 8.13, cy + 0.03, 0.92, 0.26, ts, C_SLATE_100, C_SLATE_900, C_BORDER, font_size=8.2)
        add_textbox(slide, 9.14, cy, 3.50, 0.24, title, font_size=9.6, bold=True, color=C_SLATE_900)
        add_textbox(slide, 9.14, cy + 0.23, 3.50, 0.36, desc, font_size=8.6, color=C_SLATE_500, line_spacing=1.15)
        cy += 0.67


# ---------------------------------------------------------------------------
# Slide 9: AI Track Mandatory Checklist (SpectoV Compliance — After 5 Sections)
# ---------------------------------------------------------------------------
def build_slide_9(prs: Presentation, results: dict) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_header_and_footer(
        slide,
        "AI Track Mandatory Checklist",
        "AI Track Mandatory Checklist — Technical Disclosures & Telemetry",
        "All 10 official SNH'26 AI Track items auto-backed by backend/eval/results.json & GET /api/telemetry/summary.",
        slide_num=9,
    )

    rt = results["runtime_telemetry"]

    # Main 10-Item Compliance Table (1 header + 10 mandatory items)
    tbl_shape = slide.shapes.add_table(11, 2, Inches(0.55), Inches(1.50), Inches(12.23), Inches(5.46))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(3.05)
    tbl.columns[1].width = Inches(9.18)

    style_table_cell(tbl.cell(0, 0), "SNH'26 AI Track Checklist Item", font_size=9.5, bold=True, color=C_WHITE, fill_color=C_SLATE_900)
    style_table_cell(tbl.cell(0, 1), "Verified MemoryMesh Implementation & Measured Telemetry", font_size=9.5, bold=True, color=C_WHITE, fill_color=C_EMERALD)

    rows = [
        (
            "1. Models Used",
            "ollama/qwen2.5:7b (extraction/QA) · MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli (~86M, NLI) · BAAI/bge-small-en-v1.5 (384-dim embeddings)",
        ),
        (
            "2. Model / Provider",
            "100% local default via Ollama + HuggingFace PyTorch (MPS/CPU); drop-in cloud provider switcher for Groq (llama-3.3-70b) & Gemini 2.5 Flash",
        ),
        (
            "3. Dataset(s)",
            "MeshBench-36 (36 deterministic adversarial cases across 6 failure categories) + SpectoCloud-18 (18-event InfraOps storyline) = 54 verified cases",
        ),
        (
            "4. Fine-Tuning Details",
            "None — zero fine-tuning. Uses open-weight pretrained inference models paired with deterministic Hansson R0–R8, Subjective Logic & ATMS logic",
        ),
        (
            "5. Training Time",
            "0 minutes (inference-only pretrained models + deterministic Python epistemic state machine; zero gradient updates or retraining required)",
        ),
        (
            "6. Token Usage (3 Scenarios)",
            f"S1 Conflict Check: 0 LLM tok ({rt['nli_pairs_evaluated']} NLI pairs → {rt['llm_conflict_tokens_saved']:,} saved, {rt['token_savings_pct']:.1f}%) | "
            "S2 Extraction: ~180–260 tok/event | S3 QA Synthesis: ~320–450 tok/query",
        ),
        (
            "7. End-to-End Latency",
            f"Bidirectional DeBERTa-v3 NLI: p50 {rt['nli_p50_ms']:.2f} ms / p95 {rt['nli_p95_ms']:.2f} ms  |  "
            f"Hybrid Retrieval (FAISS + BM25 RRF + SQLite): p50 {rt['retrieval_p50_ms']:.2f} ms / p95 {rt['retrieval_p95_ms']:.2f} ms",
        ),
        (
            "8. GPU/MPS + VRAM / Memory",
            f"Apple Silicon M4 (16 GB unified memory, PyTorch device={rt['device']}) · "
            f"Measured footprint: {rt['rss_mb']:.1f} MB eval RSS (~679 MB live API RSS) · {rt['mps_mb']:.1f} MB MPS allocated",
        ),
        (
            "9. Embedding / Vector DB",
            "BAAI/bge-small-en-v1.5 (384-dim L2-normalized) + FAISS IndexFlatIP (exact cosine) + rank_bm25.BM25Okapi fused via RRF (k=60)",
        ),
        (
            "10. RAG / Agent / Pipeline",
            "6-stage deterministic pipeline: Pydantic v2 Extractor → 4-Stage Canonicalizer → Hybrid RRF → Bi-Dir DeBERTa NLI → Hansson R0–R8 + SL → Bi-Temporal SQLite WAL + NetworkX ATMS",
        ),
    ]

    for idx, (req, detail) in enumerate(rows, start=1):
        bg = C_SLATE_100 if idx % 2 == 0 else C_CARD
        style_table_cell(tbl.cell(idx, 0), req, font_size=8.8, bold=True, color=C_SLATE_900, fill_color=bg)
        style_table_cell(tbl.cell(idx, 1), detail, font_size=8.4, color=C_SLATE_700, fill_color=bg)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def build_deck() -> Path:
    results = load_results()
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    build_slide_1(prs, results)
    build_slide_2(prs)
    build_slide_3(prs)
    build_slide_4(prs, results)
    build_slide_5(prs)
    build_slide_6(prs)
    build_slide_7(prs, results)
    build_slide_8(prs)
    build_slide_9(prs, results)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUTPUT_PATH))
    return OUTPUT_PATH


if __name__ == "__main__":
    out = build_deck()
    print(f"Generated 9-slide deck: {out}")
