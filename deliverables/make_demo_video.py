#!/usr/bin/env python3
"""
MemoryMesh (SNH-AI-03) — Automated 1080p Jury-Ready Demo Video Builder.

Phases:
  --phase audio     Generate clean spoken voiceover WAVs via macOS `say` + `ffmpeg`.
  --phase slates    Render crisp 1920x1080 title & closing slates via Pillow.
  --phase capture   Drive live MemoryMesh UI (127.0.0.1:5173) via Playwright Chromium
                    at 1920x1080 and capture real interactive screenshots for all 6 chapters.
  --phase assemble  Compose 1080p H.264 + AAC MP4 (`deliverables/MemoryMesh_SNH26_Demo.mp4`)
                    with smooth transitions, chapter overlays, and synced voiceover.
  --phase all       Run all phases in sequence.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
DELIVERABLES = ROOT / "deliverables"
WORK_DIR = DELIVERABLES / "_demo_build"
AUDIO_DIR = WORK_DIR / "audio"
SLATES_DIR = WORK_DIR / "slates"
SHOTS_DIR = WORK_DIR / "shots"
CLIPS_DIR = WORK_DIR / "clips"
OUTPUT_MP4 = DELIVERABLES / "MemoryMesh_SNH26_Demo.mp4"

FRONTEND_URL = os.environ.get("MEMORYMESH_FRONTEND_URL", "http://127.0.0.1:5173")
BACKEND_URL = os.environ.get("MEMORYMESH_BACKEND_URL", "http://127.0.0.1:8000")
VOICE = os.environ.get("DEMO_VOICE", "Samantha")
SPEECH_RATE = os.environ.get("DEMO_RATE", "205")  # words per minute


@dataclass
class ShotSpec:
    shot_id: str
    chapter_tag: str
    caption: str
    image_path: Path
    weight: float = 1.0  # relative share of scene duration


@dataclass
class SceneSpec:
    scene_id: str
    chapter_num: str
    title: str
    subtitle: str
    narration: str
    shots: list[ShotSpec]


def build_scenes() -> list[SceneSpec]:
    return [
        SceneSpec(
            scene_id="00_intro",
            chapter_num="SNH-AI-03",
            title="MemoryMesh",
            subtitle="Conflict-Aware, Bi-Temporal AI Memory Engine",
            narration=(
                "Welcome to MemoryMesh — a conflict-aware, bi-temporal AI memory engine "
                "built for the SpectoV National Hackathon AI Track."
            ),
            shots=[
                ShotSpec(
                    "00_title",
                    "",
                    "",
                    SLATES_DIR / "00_title.png",
                    weight=1.0,
                )
            ],
        ),
        SceneSpec(
            scene_id="01_hook_arena",
            chapter_num="CHAPTER 01",
            title="Naive Vector RAG vs MemoryMesh Arena",
            subtitle="Eliminating 96.6% stale-fact hallucinations with verified provenance",
            narration=(
                "Ask a standard RAG agent a simple production question: what Python version is "
                "running on server-a right now? On the left, Naive Vector RAG retrieves every "
                "semantically similar chunk — stale deployments from November first, and even "
                "an unverified intern Slack rumor claiming a rollback to 3.10 — causing a "
                "96.6 percent stale hallucination rate in our benchmark. On the right, "
                "MemoryMesh answers cleanly: Python 3.12, verified by the CI/CD Deploy Hook, "
                "while explicitly surfacing the superseded versions and quarantined rumor it filtered out."
            ),
            shots=[
                ShotSpec(
                    "01_arena_current",
                    "01 · HOOK — RAG VS MESH ARENA",
                    "Side-by-side live comparison: Naive Vector RAG cites stale & rumored versions; MemoryMesh returns verified Python 3.12",
                    SHOTS_DIR / "01_arena_current.png",
                    weight=1.0,
                )
            ],
        ),
        SceneSpec(
            scene_id="02_overview",
            chapter_num="CHAPTER 02",
            title="Overview & Zero-Wrapper Architecture",
            subtitle="Local DeBERTa-v3 NLI + Hansson R0–R8 + Jøsang Subjective Logic",
            narration=(
                "Most AI memory tools are fragile prompt wrappers that burn thousands of LLM "
                "tokens asking a model to emit add, update, or delete. MemoryMesh replaces that "
                "with a deterministic, local-first core running on Apple Silicon MPS. Incoming "
                "claims pass through a four-stage entity canonicalizer, hybrid FAISS plus BM25 "
                "retrieval, and a local bidirectional DeBERTa-v3 NLI model that detects contradictions "
                "in 49 milliseconds at zero LLM tokens — governed by Hansson Belief Revision rules, "
                "Jøsang Subjective Logic, and an ATMS cascade engine."
            ),
            shots=[
                ShotSpec(
                    "02_overview_top",
                    "02 · OVERVIEW — ZERO-WRAPPER ARCHITECTURE",
                    "Executive KPIs: 100% Accuracy · 0% Stale Hallucination · 75.8% Token Savings · Live MPS",
                    SHOTS_DIR / "02_overview_top.png",
                    weight=0.55,
                ),
                ShotSpec(
                    "02_overview_arch",
                    "02 · OVERVIEW — 6/6 SNH-AI-03 CAPABILITIES",
                    "Deterministic pipeline: Canonicalizer → Hybrid RRF → Local DeBERTa NLI → Hansson R0–R8 → ATMS Cascade",
                    SHOTS_DIR / "02_overview_arch.png",
                    weight=0.45,
                ),
            ],
        ),
        SceneSpec(
            scene_id="03_graph_cascade_rumor",
            chapter_num="CHAPTER 03",
            title="Live Supersession, 2-Hop Cascade & Rumor Quarantine",
            subtitle="Presets P4 (Breaking 3.12 Upgrade) & P5 (Unverified Intern Slack Rumor)",
            narration=(
                "Let's watch the engine live on the Memory Graph. Starting from Python 3.11 on "
                "server-a, we trigger preset P4: CI/CD upgrades production to Python 3.12. In the "
                "left pipeline trace, local DeBERTa-v3 flags the contradiction at zero LLM tokens, "
                "Hansson Rule R6 non-destructively supersedes 3.11, and our bounded-BFS cascade "
                "engine propagates a two-hop impact warning to billing-worker and downstream "
                "invoice-cron. Next, preset P5 injects an unverified intern Slack rumor claiming "
                "a rollback to 3.10. Because its Beta trust prior is 0.25 against CI/CD's 0.95, "
                "Hansson Rule R4 quarantines the rumor for auditability without ever touching production truth."
            ),
            shots=[
                ShotSpec(
                    "03_graph_p4_cascade",
                    "03 · MEMORY GRAPH — P4 BREAKING UPGRADE & 2-HOP CASCADE",
                    "DeBERTa NLI (0 LLM tokens) → REPLACE (R6) → billing-worker & invoice-cron flagged CASCADE_IMPACTED",
                    SHOTS_DIR / "03_graph_p4_cascade.png",
                    weight=0.55,
                ),
                ShotSpec(
                    "03_graph_p5_quarantine",
                    "03 · MEMORY GRAPH — P5 RUMOR QUARANTINE (HANSSON R4)",
                    "Intern Slack rumor (τ = 0.25) quarantined for audit; verified Python 3.12 remains ACTIVE",
                    SHOTS_DIR / "03_graph_p5_quarantine.png",
                    weight=0.45,
                ),
            ],
        ),
        SceneSpec(
            scene_id="04_hitl_conflict",
            chapter_num="CHAPTER 04",
            title="Context Coexistence & Live HITL Conflict Resolution",
            subtitle="Equal-authority SRE disagreement resolved with Subjective Logic audit trail",
            narration=(
                "MemoryMesh is also context-scoped: server-a runs Python 3.12 in production and "
                "3.12-rc in staging with zero false conflicts. But when two equal-authority Staff "
                "SREs disagree on payments-api rate limits — 1200 versus 800 requests per second — "
                "MemoryMesh refuses to silently guess. Clicking the crimson conflicted edge opens "
                "the Audit Drawer with full provenance, Subjective Logic belief-disbelief-uncertainty "
                "bars, and a live human-in-the-loop resolver. One click accepts Claim B and resolves "
                "the conflict live to emerald active."
            ),
            shots=[
                ShotSpec(
                    "04_audit_conflict_open",
                    "04 · HITL CONFLICT RESOLUTION — CLAIM A VS CLAIM B",
                    "Audit Drawer displays bi-temporal provenance, Jøsang (b, d, u, E) opinion bars, and Accept A / Accept B",
                    SHOTS_DIR / "04_audit_conflict_open.png",
                    weight=0.58,
                ),
                ShotSpec(
                    "04_audit_conflict_resolved",
                    "04 · HITL CONFLICT RESOLVED LIVE",
                    "Claim B (800 req/s PCI cap) promoted to ACTIVE; Claim A cleanly marked SUPERSEDED in audit log",
                    SHOTS_DIR / "04_audit_conflict_resolved.png",
                    weight=0.42,
                ),
            ],
        ),
        SceneSpec(
            scene_id="05_bitemporal_scrubber",
            chapter_num="CHAPTER 05",
            title="Bi-Temporal Event vs Ingestion Time-Scrubber",
            subtitle="Exact as_of(T_event, T_ingest) time-travel & out-of-order historical backfill",
            narration=(
                "Running preset P6 clears the cascade once billing-worker upgrades its SDK, and "
                "ingests a delayed October 28th audit log on November 18th. Because MemoryMesh is "
                "bi-temporal — separating Event Time T from Ingestion Time T-prime — that late log "
                "backfills historically without overwriting Python 3.12. Scrubbing Event Time back "
                "to November 10th reconstructs the exact graph during Incident 402, when Python 3.11 "
                "was active. Toggling to Ingestion Time shows what the system knew on any date, and "
                "the Arena's time-travel query answers Python 3.11 with 100 percent precision."
            ),
            shots=[
                ShotSpec(
                    "05_scrubber_event_nov10",
                    "05 · BI-TEMPORAL TIME-SCRUBBER — EVENT TIME (NOV 10)",
                    "Rewinding Event Time T to Nov 10 reconstructs Incident #402: server-a ACTIVE on Python 3.11",
                    SHOTS_DIR / "05_scrubber_event_nov10.png",
                    weight=0.36,
                ),
                ShotSpec(
                    "05_scrubber_ingest_mode",
                    "05 · BI-TEMPORAL TIME-SCRUBBER — INGESTION TIME (T')",
                    "Ingestion Time axis isolates out-of-order historical backfills without clobbering active truth",
                    SHOTS_DIR / "05_scrubber_ingest_mode.png",
                    weight=0.30,
                ),
                ShotSpec(
                    "05_arena_timetravel",
                    "05 · TIME-TRAVEL QA — AS_OF NOV 10 ARENA COMPARISON",
                    "MemoryMesh answers Python 3.11 with 100% as_of precision while Naive RAG mixes 3.10 and 3.12",
                    SHOTS_DIR / "05_arena_timetravel.png",
                    weight=0.34,
                ),
            ],
        ),
        SceneSpec(
            scene_id="06_benchmarks_checklist",
            chapter_num="CHAPTER 06",
            title="Verified Benchmarks, Webhooks & AI Track Checklist",
            subtitle="MeshBench-36 + SpectoCloud-18 (54 verified cases) & Live Telemetry",
            narration=(
                "Finally, on the Benchmarks tab, every metric comes from our reproducible 54-case "
                "evaluation suite — MeshBench-36 plus all 18 SpectoCloud events — tested "
                "apples-to-apples against Naive Vector RAG. MemoryMesh achieves 100 percent "
                "current-state and time-travel accuracy, drops stale hallucinations from 96.6 "
                "percent to zero, and hits 100 percent across rumor rejection, context coexistence, "
                "and cascade recall. Below, our live SpectoV AI Track telemetry records 54,250 "
                "LLM tokens saved — a 75.8 percent reduction — with 49 millisecond median NLI "
                "latency, live GitHub and PagerDuty webhook ingestion, and one-click Markdown audit export."
            ),
            shots=[
                ShotSpec(
                    "06_benchmarks_top",
                    "06 · BENCHMARKS — MESHBENCH-36 + SPECTOCLOUD-18 (54 CASES)",
                    "100% Current & Time-Travel Accuracy · 0.0% Stale Hallucinations (vs 96.6% Naive RAG) · 18/18 Storyline",
                    SHOTS_DIR / "06_benchmarks_top.png",
                    weight=0.45,
                ),
                ShotSpec(
                    "06_benchmarks_checklist",
                    "06 · SPECTOV AI TRACK MANDATORY CHECKLIST & TELEMETRY",
                    "54,250 Tokens Saved (75.8%) · 48.9 ms NLI p50 · 17.9 ms Hybrid Retrieval · Local Apple Silicon MPS",
                    SHOTS_DIR / "06_benchmarks_checklist.png",
                    weight=0.35,
                ),
                ShotSpec(
                    "06_webhooks_export",
                    "06 · PRODUCTION WEBHOOKS & 1-CLICK AUDIT EXPORT",
                    "Live GitHub Deploy & PagerDuty Alert webhook triggers + TopBar Markdown Incident Audit Report export",
                    SHOTS_DIR / "06_webhooks_export.png",
                    weight=0.20,
                ),
            ],
        ),
        SceneSpec(
            scene_id="07_outro",
            chapter_num="MEMORYMESH · SNH-AI-03",
            title="Auditable, Deterministic AI Memory",
            subtitle="One-Command Launch · Public GitHub Repository",
            narration=(
                "MemoryMesh turns brittle AI memory into an auditable, deterministic knowledge "
                "engine — launching with a single start script from our public GitHub repository. "
                "Thank you for watching!"
            ),
            shots=[
                ShotSpec(
                    "07_outro",
                    "",
                    "",
                    SLATES_DIR / "07_outro.png",
                    weight=1.0,
                )
            ],
        ),
    ]


def run_cmd(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def get_audio_duration(path: Path) -> float:
    res = run_cmd([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ])
    return float(res.stdout.strip())


# ─────────────────────────────────────────────────────────────────────────────
# PHASE 1: AUDIO GENERATION (macOS `say` + `ffmpeg`)
# ─────────────────────────────────────────────────────────────────────────────
def generate_audio(scenes: list[SceneSpec]) -> dict[str, float]:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    durations: dict[str, float] = {}
    total = 0.0

    for scene in scenes:
        aiff_path = AUDIO_DIR / f"{scene.scene_id}.aiff"
        wav_path = AUDIO_DIR / f"{scene.scene_id}.wav"

        run_cmd([
            "say", "-v", VOICE, "-r", SPEECH_RATE,
            "-o", str(aiff_path),
            scene.narration,
        ])

        # Convert to 48kHz stereo WAV with subtle loudness normalization + 0.35s lead-in / 0.55s tail
        run_cmd([
            "ffmpeg", "-y", "-i", str(aiff_path),
            "-af", "adelay=350|350,apad=pad_dur=0.55,loudnorm=I=-16:TP=-1.5:LRA=11",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(wav_path),
        ])
        aiff_path.unlink(missing_ok=True)

        dur = get_audio_duration(wav_path)
        durations[scene.scene_id] = dur
        total += dur
        print(f"  [audio] {scene.scene_id:<26} {dur:5.2f}s")

    print(f"  [audio] TOTAL narration duration: {total:.2f}s ({int(total // 60)}:{total % 60:05.2f})")
    if total > 265.0:
        print(f"  [WARN] Audio duration {total:.1f}s is close to 270s cap!", file=sys.stderr)
    return durations


# ─────────────────────────────────────────────────────────────────────────────
# PHASE 2: SLATES RENDERING (Pillow 1920x1080)
# ─────────────────────────────────────────────────────────────────────────────
def _load_font(size: int, bold: bool = False):
    from PIL import ImageFont

    candidates = (
        [
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/Library/Fonts/Arial Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ]
        if bold
        else [
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/Library/Fonts/Arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def generate_slates() -> None:
    from PIL import Image, ImageDraw

    SLATES_DIR.mkdir(parents=True, exist_ok=True)

    # --- Intro Title Slate (1920x1080) ---
    img = Image.new("RGB", (1920, 1080), "#0B1120")
    draw = ImageDraw.Draw(img)

    # Subtle grid background
    for x in range(0, 1920, 64):
        draw.line([(x, 0), (x, 1080)], fill="#131E35", width=1)
    for y in range(0, 1080, 64):
        draw.line([(0, y), (1920, y)], fill="#131E35", width=1)

    # Top accent bar
    draw.rectangle([0, 0, 1920, 8], fill="#10B981")

    # Badge pill
    f_badge = _load_font(26, bold=True)
    f_title = _load_font(104, bold=True)
    f_sub = _load_font(40, bold=False)
    f_kpi_num = _load_font(54, bold=True)
    f_kpi_lbl = _load_font(22, bold=False)
    f_meta = _load_font(26, bold=False)

    draw.rounded_rectangle([140, 160, 740, 218], radius=29, fill="#064E3B", outline="#10B981", width=2)
    draw.text((175, 174), "SPECTOV NATIONAL HACKATHON '26  ·  SNH-AI-03", fill="#6EE7B7", font=f_badge)

    draw.text((140, 260), "MemoryMesh", fill="#F8FAFC", font=f_title)
    draw.text(
        (140, 395),
        "Conflict-Aware, Bi-Temporal AI Memory Engine",
        fill="#CBD5E1",
        font=f_sub,
    )
    draw.text(
        (140, 458),
        "Local DeBERTa-v3 NLI  ·  Hansson R0–R8  ·  Jøsang Subjective Logic  ·  ATMS Cascades",
        fill="#94A3B8",
        font=_load_font(28),
    )

    # KPI Cards
    kpis = [
        ("100.0%", "Current & Time-Travel QA", "#10B981"),
        ("0.0%", "Stale Hallucinations (vs 96.6%)", "#38BDF8"),
        ("75.8%", "LLM Tokens Saved (54,250)", "#A78BFA"),
        ("48.9 ms", "Local DeBERTa-v3 NLI p50", "#FBBF24"),
    ]
    card_w, card_h, gap = 385, 165, 32
    start_x, start_y = 140, 575
    for idx, (num, lbl, color) in enumerate(kpis):
        x0 = start_x + idx * (card_w + gap)
        draw.rounded_rectangle([x0, start_y, x0 + card_w, start_y + card_h], radius=18, fill="#111C33", outline="#1E293B", width=2)
        draw.rectangle([x0 + 24, start_y + 24, x0 + 30, start_y + card_h - 24], fill=color)
        draw.text((x0 + 52, start_y + 34), num, fill=color, font=f_kpi_num)
        draw.text((x0 + 52, start_y + 108), lbl, fill="#CBD5E1", font=f_kpi_lbl)

    # Footer metadata
    draw.line([(140, 880), (1780, 880)], fill="#1E293B", width=2)
    draw.text((140, 912), "Author: Prathmesh Toke   ·   Project ID: SNH-96F8DD7A   ·   AI Track", fill="#94A3B8", font=f_meta)
    draw.text((1180, 912), "github.com/Prathmesh1312/MemoryMesh-SNH26", fill="#6EE7B7", font=f_meta)

    img.save(SLATES_DIR / "00_title.png")

    # --- Outro Closing Slate (1920x1080) ---
    out = Image.new("RGB", (1920, 1080), "#0B1120")
    d = ImageDraw.Draw(out)
    for x in range(0, 1920, 64):
        d.line([(x, 0), (x, 1080)], fill="#131E35", width=1)
    for y in range(0, 1080, 64):
        d.line([(0, y), (1920, y)], fill="#131E35", width=1)
    d.rectangle([0, 0, 1920, 8], fill="#10B981")

    d.rounded_rectangle([140, 175, 580, 233], radius=29, fill="#064E3B", outline="#10B981", width=2)
    d.text((175, 189), "MEMORYMESH  ·  SNH-AI-03", fill="#6EE7B7", font=f_badge)

    d.text((140, 275), "Deterministic, Auditable AI Memory", fill="#F8FAFC", font=_load_font(78, bold=True))
    d.text(
        (140, 385),
        "Zero-LLM-token belief revision  ·  Bi-temporal auditability  ·  1-command local launch",
        fill="#CBD5E1",
        font=_load_font(34),
    )

    # Highlights box
    d.rounded_rectangle([140, 480, 1780, 800], radius=20, fill="#111C33", outline="#1E293B", width=2)
    rows = [
        ("6 / 6 SNH-AI-03 Capabilities", "Bi-Temporal · Provenance · Subjective Logic · DeBERTa NLI · Context Scopes · ATMS Cascades"),
        ("54 / 54 Verified Cases", "100% Accuracy · 0% Stale Hallucination · 100% Rumor Rejection & Cascade Recall"),
        ("Production Integrations", "GitHub Deploy & PagerDuty Alert Webhooks · 1-Click Markdown Incident Audit Report"),
        ("Public GitHub & Launch", "github.com/Prathmesh1312/MemoryMesh-SNH26   |   Run: ./start.sh"),
    ]
    for i, (k, v) in enumerate(rows):
        ry = 515 + i * 68
        d.text((185, ry), k, fill="#10B981", font=_load_font(26, bold=True))
        d.text((575, ry), v, fill="#E2E8F0", font=_load_font(25))

    d.text((140, 880), "Thank you for watching!   —   Prathmesh Toke (SNH-96F8DD7A)", fill="#94A3B8", font=_load_font(30))
    out.save(SLATES_DIR / "07_outro.png")
    print(f"  [slates] Rendered 00_title.png & 07_outro.png in {SLATES_DIR}")


# ─────────────────────────────────────────────────────────────────────────────
# PHASE 3: LIVE UI CAPTURE (Playwright Chromium at 1920x1080)
# ─────────────────────────────────────────────────────────────────────────────
def _api_post(path: str, payload: Optional[dict] = None) -> dict:
    import urllib.request

    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        f"{BACKEND_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def capture_live_ui() -> None:
    from playwright.sync_api import sync_playwright

    SHOTS_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            device_scale_factor=1,
        )
        page = context.new_page()
        page.set_default_timeout(30000)

        print("  [capture] Opening MemoryMesh UI at", FRONTEND_URL)
        page.goto(FRONTEND_URL, wait_until="networkidle")
        page.wait_for_timeout(1200)

        # --- Helper to click top nav tab ---
        def click_tab(label: str):
            page.locator("header button, nav button").filter(has_text=label).first.click()
            page.wait_for_timeout(900)

        # --- Helper to fit React Flow graph cleanly ---
        def fit_graph():
            fit_btn = page.locator("button.react-flow__controls-fitview, button[title*='fit view' i]").first
            if fit_btn.count() > 0:
                try:
                    fit_btn.click()
                    page.wait_for_timeout(500)
                except Exception:
                    pass

        # ------------------------------------------------------------------
        # 1. HOOK: Pre-seed P1-P5 via API, then run Arena Current State + Rumor Resistance
        # ------------------------------------------------------------------
        print("  [capture] Shot 01: RAG vs Mesh Arena (Current State + Rumor Resistance)")
        _api_post("/api/demo/reset")
        for pid in ["1", "2", "3", "4", "5"]:
            _api_post(f"/api/demo/preset/{pid}")
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(800)

        click_tab("RAG vs Mesh")
        chip = page.locator("button").filter(has_text="Current State").first
        if chip.count() > 0:
            chip.click()
            page.wait_for_timeout(400)
        run_btn = page.locator("button").filter(has_text="Run Comparison").first
        if run_btn.count() > 0:
            run_btn.click()
        # Wait for comparison results (chip click may auto-start Running...)
        page.wait_for_selector("button:has-text('Running...')", state="detached", timeout=60000)
        page.wait_for_timeout(1200)
        page.screenshot(path=str(SHOTS_DIR / "01_arena_current.png"))

        # ------------------------------------------------------------------
        # 2. OVERVIEW TAB (top KPIs + scrolled architecture)
        # ------------------------------------------------------------------
        print("  [capture] Shot 02: Overview Tab (KPIs + Architecture)")
        click_tab("Overview")
        page.wait_for_timeout(800)
        page.screenshot(path=str(SHOTS_DIR / "02_overview_top.png"))

        page.evaluate("""() => {
            const scrollers = Array.from(document.querySelectorAll('main, div')).filter(
                el => el.scrollHeight > el.clientHeight + 100 && getComputedStyle(el).overflowY !== 'visible'
            );
            if (scrollers.length > 0) scrollers[0].scrollTop = 520;
            else window.scrollTo(0, 520);
        }""")
        page.wait_for_timeout(600)
        page.screenshot(path=str(SHOTS_DIR / "02_overview_arch.png"))

        # ------------------------------------------------------------------
        # 3. MEMORY GRAPH: Reset -> P1, P2, P3 -> click P4 live -> capture -> click P5 live -> capture
        # ------------------------------------------------------------------
        print("  [capture] Shot 03a: Memory Graph P4 Breaking Upgrade + 2-Hop Cascade")
        _api_post("/api/demo/reset")
        for pid in ["1", "2", "3"]:
            _api_post(f"/api/demo/preset/{pid}")
        page.reload(wait_until="networkidle")
        click_tab("Memory Graph")
        page.wait_for_timeout(800)

        p4_btn = page.locator("button").filter(has_text="P4").first
        p4_btn.click()
        page.wait_for_selector("button:has-text('P4'):not([disabled])", timeout=30000)
        page.wait_for_timeout(1200)
        fit_graph()
        page.screenshot(path=str(SHOTS_DIR / "03_graph_p4_cascade.png"))

        print("  [capture] Shot 03b: Memory Graph P5 Rumor Quarantine")
        p5_btn = page.locator("button").filter(has_text="P5").first
        p5_btn.click()
        page.wait_for_selector("button:has-text('P5'):not([disabled])", timeout=30000)
        page.wait_for_timeout(1200)
        fit_graph()
        page.screenshot(path=str(SHOTS_DIR / "03_graph_p5_quarantine.png"))

        # ------------------------------------------------------------------
        # 4. HITL CONFLICT RESOLUTION: Open Audit Drawer on CONFLICTED edge -> Accept B
        # ------------------------------------------------------------------
        print("  [capture] Shot 04a: Audit Drawer open on CONFLICTED edge")
        conflict_edge = page.locator(".react-flow__edgelabel-renderer").locator("text=1200 req/s").first
        if conflict_edge.count() == 0:
            conflict_edge = page.locator("text=rate_limit: 1200").first
        conflict_edge.click(force=True)
        try:
            page.wait_for_selector("button:has-text('Accept Claim B')", timeout=12000)
        except Exception:
            page.wait_for_timeout(1500)
        page.wait_for_timeout(800)
        page.screenshot(path=str(SHOTS_DIR / "04_audit_conflict_open.png"))

        print("  [capture] Shot 04b: Resolve Conflict live (Accept Claim B)")
        accept_b = page.locator("button").filter(has_text="Accept Claim B").first
        if accept_b.count() > 0:
            accept_b.click()
            page.wait_for_timeout(2000)
        fit_graph()
        page.screenshot(path=str(SHOTS_DIR / "04_audit_conflict_resolved.png"))

        # Close audit drawer if open so graph + scrubber are unobstructed
        close_btn = page.locator("aside button[aria-label*='close' i], aside button:has(svg.lucide-x)").first
        if close_btn.count() > 0:
            try:
                close_btn.click()
                page.wait_for_timeout(400)
            except Exception:
                pass

        # ------------------------------------------------------------------
        # 5. BI-TEMPORAL SCRUBBER (P6 -> Event Time Nov 10 -> Ingestion Time -> Arena Time-Travel)
        # ------------------------------------------------------------------
        print("  [capture] Shot 05a: P6 Backfill + Event Time Scrubber (Nov 10)")
        p6_btn = page.locator("button").filter(has_text="P6").first
        if p6_btn.count() > 0:
            p6_btn.click()
            page.wait_for_selector("button:has-text('P6'):not([disabled])", timeout=30000)
            page.wait_for_timeout(1200)
        slider = page.locator("input[type='range']").first
        if slider.count() > 0:
            max_val = int(slider.get_attribute("max") or "10")
            target_idx = max(1, int(max_val * 0.55))
            slider.fill(str(target_idx))
            slider.dispatch_event("input")
            slider.dispatch_event("change")
            page.wait_for_timeout(1200)
        fit_graph()
        page.screenshot(path=str(SHOTS_DIR / "05_scrubber_event_nov10.png"))

        print("  [capture] Shot 05b: Ingestion Time Toggle")
        ingest_btn = page.locator("button").filter(has_text="Ingestion Time").first
        if ingest_btn.count() > 0:
            ingest_btn.click()
            page.wait_for_timeout(1200)
        fit_graph()
        page.screenshot(path=str(SHOTS_DIR / "05_scrubber_ingest_mode.png"))

        print("  [capture] Shot 05c: Arena Time-Travel (as_of Nov 10)")
        click_tab("RAG vs Mesh")
        tt_chip = page.locator("button").filter(has_text="Time-Travel").first
        if tt_chip.count() > 0:
            tt_chip.click()
            page.wait_for_timeout(400)
        run_btn = page.locator("button").filter(has_text="Run Comparison").first
        if run_btn.count() > 0:
            run_btn.click()
        page.wait_for_selector("button:has-text('Running...')", state="detached", timeout=60000)
        page.wait_for_timeout(1200)
        page.screenshot(path=str(SHOTS_DIR / "05_arena_timetravel.png"))

        # ------------------------------------------------------------------
        # 6. BENCHMARKS TAB + AI TRACK CHECKLIST + WEBHOOKS/EXPORT
        # ------------------------------------------------------------------
        print("  [capture] Shot 06a: Benchmarks Tab (Charts + Category Breakdown)")
        click_tab("Benchmarks")
        page.wait_for_timeout(1200)
        page.screenshot(path=str(SHOTS_DIR / "06_benchmarks_top.png"))

        print("  [capture] Shot 06b: Benchmarks Tab Scrolled (AI Track Checklist)")
        page.evaluate("""() => {
            const scrollers = Array.from(document.querySelectorAll('main, div')).filter(
                el => el.scrollHeight > el.clientHeight + 100 && getComputedStyle(el).overflowY !== 'visible'
            );
            if (scrollers.length > 0) scrollers[0].scrollTop = 780;
            else window.scrollTo(0, 780);
        }""")
        page.wait_for_timeout(700)
        page.screenshot(path=str(SHOTS_DIR / "06_benchmarks_checklist.png"))

        print("  [capture] Shot 06c: Live Webhook Triggers & Export Audit")
        click_tab("Memory Graph")
        custom_tab = page.locator("button[role='tab']").filter(has_text="Custom").first
        if custom_tab.count() > 0:
            custom_tab.click()
            page.wait_for_timeout(600)
        gh_btn = page.locator("button").filter(has_text="GitHub Deploy").first
        if gh_btn.count() > 0:
            gh_btn.click()
            page.wait_for_selector("button:has-text('GitHub Deploy'):not([disabled])", timeout=30000)
            page.wait_for_timeout(1200)
        fit_graph()
        page.screenshot(path=str(SHOTS_DIR / "06_webhooks_export.png"))

        browser.close()
    print(f"  [capture] All live UI screenshots saved to {SHOTS_DIR}")


# ─────────────────────────────────────────────────────────────────────────────
# PHASE 4: COMPOSITE OVERLAYS + FFMPEG VIDEO ASSEMBLY
# ─────────────────────────────────────────────────────────────────────────────
def _overlay_chapter_bar(src_path: Path, dst_path: Path, chapter_tag: str, caption: str) -> None:
    from PIL import Image, ImageDraw

    img = Image.open(src_path).convert("RGBA")
    if img.size != (1920, 1080):
        img = img.resize((1920, 1080), Image.Resampling.LANCZOS)

    if not chapter_tag and not caption:
        img.convert("RGB").save(dst_path)
        return

    overlay = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Crisp dark semi-transparent lower-third bar
    bar_h = 88
    y0 = 1080 - bar_h
    draw.rectangle([0, y0, 1920, 1080], fill=(11, 17, 32, 224))
    draw.rectangle([0, y0, 1920, y0 + 3], fill=(16, 185, 129, 255))

    f_tag = _load_font(20, bold=True)
    f_cap = _load_font(24, bold=False)

    draw.text((36, y0 + 14), chapter_tag, fill=(110, 231, 183, 255), font=f_tag)
    draw.text((36, y0 + 44), caption, fill=(241, 245, 249, 255), font=f_cap)

    out = Image.alpha_composite(img, overlay).convert("RGB")
    out.save(dst_path)


def assemble_video(scenes: list[SceneSpec]) -> None:
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    framed_dir = WORK_DIR / "framed"
    framed_dir.mkdir(parents=True, exist_ok=True)

    scene_clips: list[Path] = []
    fps = 30

    for scene in scenes:
        wav_path = AUDIO_DIR / f"{scene.scene_id}.wav"
        scene_dur = get_audio_duration(wav_path)
        total_w = sum(s.weight for s in scene.shots)

        shot_clips: list[Path] = []
        for idx, shot in enumerate(scene.shots):
            if not shot.image_path.exists():
                raise FileNotFoundError(f"Missing shot image: {shot.image_path}")

            framed_img = framed_dir / f"{shot.shot_id}.png"
            _overlay_chapter_bar(shot.image_path, framed_img, shot.chapter_tag, shot.caption)

            shot_dur = scene_dur * (shot.weight / total_w)
            shot_mp4 = CLIPS_DIR / f"{shot.shot_id}.mp4"

            # Subtle, buttery-smooth Ken Burns gentle zoom (1.0 -> 1.025) on slates, crisp static on UI shots
            if shot.shot_id in ("00_title", "07_outro"):
                frames = max(1, int(math.ceil(shot_dur * fps)))
                vf = (
                    f"scale=1920:1080,"
                    f"zoompan=z='min(zoom+0.00025,1.04)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                    f"d={frames}:s=1920x1080:fps={fps},format=yuv420p"
                )
                run_cmd([
                    "ffmpeg", "-y", "-i", str(framed_img),
                    "-vf", vf,
                    "-t", f"{shot_dur:.3f}",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-r", str(fps),
                    str(shot_mp4),
                ])
            else:
                run_cmd([
                    "ffmpeg", "-y", "-loop", "1", "-i", str(framed_img),
                    "-t", f"{shot_dur:.3f}",
                    "-vf", f"scale=1920:1080,fps={fps},format=yuv420p",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-r", str(fps),
                    str(shot_mp4),
                ])
            shot_clips.append(shot_mp4)

        # Concat shots for this scene if multiple, then mux with scene audio
        scene_video_only = CLIPS_DIR / f"{scene.scene_id}_vid.mp4"
        if len(shot_clips) == 1:
            scene_video_only = shot_clips[0]
        else:
            concat_txt = CLIPS_DIR / f"{scene.scene_id}_shots.txt"
            concat_txt.write_text("\n".join(f"file '{c.resolve()}'" for c in shot_clips))
            run_cmd([
                "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                "-i", str(concat_txt),
                "-c", "copy",
                str(scene_video_only),
            ])

        scene_muxed = CLIPS_DIR / f"{scene.scene_id}_muxed.mp4"
        run_cmd([
            "ffmpeg", "-y",
            "-i", str(scene_video_only),
            "-i", str(wav_path),
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-shortest",
            str(scene_muxed),
        ])
        scene_clips.append(scene_muxed)
        print(f"  [assemble] Built {scene_muxed.name} ({scene_dur:.2f}s)")

    # Final concatenation with clean fade-in on first frame and fade-out on last frame
    final_list = CLIPS_DIR / "final_concat.txt"
    final_list.write_text("\n".join(f"file '{c.resolve()}'" for c in scene_clips))
    raw_final = CLIPS_DIR / "raw_final.mp4"
    run_cmd([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", str(final_list),
        "-c", "copy",
        str(raw_final),
    ])

    total_dur = get_audio_duration(raw_final)
    fade_out_start = max(0.0, total_dur - 1.0)
    run_cmd([
        "ffmpeg", "-y", "-i", str(raw_final),
        "-vf", f"fade=t=in:st=0:d=0.6,fade=t=out:st={fade_out_start:.3f}:d=1.0",
        "-af", f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_start:.3f}:d=0.9",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(OUTPUT_MP4),
    ])

    size_mb = OUTPUT_MP4.stat().st_size / (1024 * 1024)
    print(f"\n[DONE] Output video: {OUTPUT_MP4}")
    print(f"       Duration:     {total_dur:.2f}s ({int(total_dur // 60)}:{total_dur % 60:05.2f})")
    print(f"       File size:    {size_mb:.2f} MB")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build MemoryMesh SNH'26 1080p Demo Video")
    parser.add_argument(
        "--phase",
        choices=["audio", "slates", "capture", "assemble", "all"],
        default="all",
    )
    args = parser.parse_args()
    scenes = build_scenes()

    if args.phase in ("audio", "all"):
        print("\n=== Phase 1: Generating Voiceover Audio ===")
        generate_audio(scenes)
    if args.phase in ("slates", "all"):
        print("\n=== Phase 2: Rendering 1080p Slates ===")
        generate_slates()
    if args.phase in ("capture", "all"):
        print("\n=== Phase 3: Capturing Live MemoryMesh UI (1920x1080) ===")
        capture_live_ui()
    if args.phase in ("assemble", "all"):
        print("\n=== Phase 4: Assembling 1080p H.264 + AAC MP4 ===")
        assemble_video(scenes)


if __name__ == "__main__":
    main()
