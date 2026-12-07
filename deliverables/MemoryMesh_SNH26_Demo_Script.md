# MemoryMesh — Demo Presentation & Voiceover Script

| Field | Value |
| :--- | :--- |
| **Title** | MemoryMesh: Conflict-Aware, Bi-Temporal AI Memory Engine |
| **Author** | Prathmesh Toke |
| **Project ID / Problem Statement** | `SNH-96F8DD7A` / `SNH-AI-03` (SpectoV National Hackathon '26 — AI Track) |
| **Video Deliverable** | [`deliverables/MemoryMesh_SNH26_Demo.mp4`](MemoryMesh_SNH26_Demo.mp4) (1920×1080, 30 fps, H.264 + AAC) |
| **Total Duration** | **3:53** (exact: `3:52.87` / `232.87s`) |
| **Repository URL** | https://github.com/Prathmesh1312/MemoryMesh-SNH26 |
| **Quick Launch** | `./start.sh` (Frontend: `http://127.0.0.1:5173`, Backend: `http://127.0.0.1:8000`) |

---

## Chapter Overview

| # | Chapter | Timestamp | Duration | Shots |
| :-: | :--- | :---: | :---: | :--- |
| **00** | **Title Slate — Intro** | `0:00 – 0:08` | 7.8s | `00_title` |
| **01** | **Hook — Naive Vector RAG vs MemoryMesh Arena** | `0:08 – 0:40` | 32.3s | `01_arena_current` |
| **02** | **Overview & Zero-Wrapper Architecture** | `0:40 – 1:12` | 31.9s | `02_overview_top`, `02_overview_arch` |
| **03** | **Live Supersession, 2-Hop Cascade & Rumor Quarantine** | `1:12 – 1:54` | 42.4s | `03_graph_p4_cascade`, `03_graph_p5_quarantine` |
| **04** | **Context Coexistence & Live HITL Conflict Resolution** | `1:54 – 2:26` | 31.8s | `04_audit_conflict_open`, `04_audit_conflict_resolved` |
| **05** | **Bi-Temporal Event vs Ingestion Time-Scrubber** | `2:26 – 3:01` | 34.5s | `05_scrubber_event_nov10`, `05_scrubber_ingest_mode`, `05_arena_timetravel` |
| **06** | **Verified Benchmarks, Webhooks & AI Track Checklist** | `3:01 – 3:43` | 42.1s | `06_benchmarks_top`, `06_benchmarks_checklist`, `06_webhooks_export` |
| **07** | **Outro — Auditable, Deterministic AI Memory** | `3:43 – 3:53` | 10.0s | `07_outro` |

---

## Scene-by-Scene Script

### Intro — Title Slate (`0:00 – 0:08` · 7.8s)

- **Shot `00_title`** (`0:00.0 – 0:07.8`)
- **On-Screen Visual / Action:**
  - Dark-slate 1080p title card (`SPECTOV NATIONAL HACKATHON '26 · SNH-AI-03`) with subtle Ken Burns zoom.
  - Displays **MemoryMesh — Conflict-Aware, Bi-Temporal AI Memory Engine**, core engines (*Local DeBERTa-v3 NLI · Hansson R0–R8 · Jøsang Subjective Logic · ATMS Cascades*), and four headline KPI cards: **100.0%** Current & Time-Travel QA, **0.0%** Stale Hallucinations (vs 96.6%), **75.8%** LLM Tokens Saved (54,250), and **48.9 ms** Local DeBERTa-v3 NLI p50.
  - Footer shows Author (`Prathmesh Toke`), Project ID (`SNH-96F8DD7A`), and GitHub URL.
- **Exact Spoken Script:**
  > Welcome to MemoryMesh — a conflict-aware, bi-temporal AI memory engine built for the SpectoV National Hackathon AI Track.
- **Live Delivery Cue:** *Confident, steady opening pace; pause half a beat after "MemoryMesh" so the four KPI cards register visually.*

---

### Chapter 01 — Naive Vector RAG vs MemoryMesh Arena (`0:08 – 0:40` · 32.3s)

- **Shot `01_arena_current`** (`0:07.8 – 0:40.1`)
- **On-Screen Visual / Action:**
  - Lower-third overlay: `01 · HOOK — RAG VS MESH ARENA` — *Side-by-side live comparison: Naive Vector RAG cites stale & rumored versions; MemoryMesh returns verified Python 3.12*.
  - Live **RAG vs Mesh** tab with presets P1–P5 loaded and the **Current State** query executed.
  - **Left pane (Naive Vector RAG):** Retrieves top-k semantically similar chunks indiscriminately — mixing stale Nov 1 deployments and an unverified intern Slack rumor claiming a rollback to 3.10.
  - **Right pane (MemoryMesh):** Returns **Python 3.12** verified by the CI/CD Deploy Hook, with an explicit provenance panel showing superseded versions and the quarantined rumor filtered out.
- **Exact Spoken Script:**
  > Ask a standard RAG agent a simple production question: what Python version is running on server-a right now? On the left, Naive Vector RAG retrieves every semantically similar chunk — stale deployments from November first, and even an unverified intern Slack rumor claiming a rollback to 3.10 — causing a 96.6 percent stale hallucination rate in our benchmark. On the right, MemoryMesh answers cleanly: Python 3.12, verified by the CI/CD Deploy Hook, while explicitly surfacing the superseded versions and quarantined rumor it filtered out.
- **Live Delivery Cue:** *Gesture left when contrasting Naive Vector RAG ("96.6 percent stale hallucination rate"), then right for MemoryMesh's verified answer. If presenting live, click the **Current State** chip and **Run Comparison**.*

---

### Chapter 02 — Overview & Zero-Wrapper Architecture (`0:40 – 1:12` · 31.9s)

- **Shot 2a — `02_overview_top`** (`0:40.1 – 0:57.7` · 17.6s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `02 · OVERVIEW — ZERO-WRAPPER ARCHITECTURE` — *Executive KPIs: 100% Accuracy · 0% Stale Hallucination · 75.8% Token Savings · Live MPS*.
    - Live **Overview** tab showing top executive KPI cards, live Apple Silicon MPS inference badge, and zero-wrapper problem statement framing.
- **Shot 2b — `02_overview_arch`** (`0:57.7 – 1:12.0` · 14.4s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `02 · OVERVIEW — 6/6 SNH-AI-03 CAPABILITIES` — *Deterministic pipeline: Canonicalizer → Hybrid RRF → Local DeBERTa NLI → Hansson R0–R8 → ATMS Cascade*.
    - Scrolled **Overview** tab displaying the end-to-end deterministic pipeline diagram and 6/6 SNH-AI-03 capability matrix.
- **Exact Spoken Script:**
  > Most AI memory tools are fragile prompt wrappers that burn thousands of LLM tokens asking a model to emit add, update, or delete. MemoryMesh replaces that with a deterministic, local-first core running on Apple Silicon MPS. Incoming claims pass through a four-stage entity canonicalizer, hybrid FAISS plus BM25 retrieval, and a local bidirectional DeBERTa-v3 NLI model that detects contradictions in 49 milliseconds at zero LLM tokens — governed by Hansson Belief Revision rules, Jøsang Subjective Logic, and an ATMS cascade engine.
- **Live Delivery Cue:** *Emphasize **"49 milliseconds at zero LLM tokens"** — this directly answers the jury's "why not just wrap an LLM?" question. Scroll smoothly down the Overview tab right as you say "Incoming claims pass through..."*

---

### Chapter 03 — Live Supersession, 2-Hop Cascade & Rumor Quarantine (`1:12 – 1:54` · 42.4s)

- **Shot 3a — `03_graph_p4_cascade`** (`1:12.0 – 1:35.4` · 23.3s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `03 · MEMORY GRAPH — P4 BREAKING UPGRADE & 2-HOP CASCADE` — *DeBERTa NLI (0 LLM tokens) → REPLACE (R6) → billing-worker & invoice-cron flagged CASCADE_IMPACTED*.
    - Live **Memory Graph** tab after triggering preset **P4** (CI/CD deploys Python 3.12 to `server-a`). Left pipeline trace shows DeBERTa-v3 NLI contradiction detection at 0 LLM tokens and Hansson Rule R6 `REPLACE`. Graph edges update non-destructively (`3.11` superseded, `3.12` active) and bounded-BFS flags `billing-worker` and downstream `invoice-cron` as `CASCADE_IMPACTED`.
- **Shot 3b — `03_graph_p5_quarantine`** (`1:35.4 – 1:54.5` · 19.1s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `03 · MEMORY GRAPH — P5 RUMOR QUARANTINE (HANSSON R4)` — *Intern Slack rumor (τ = 0.25) quarantined for audit; verified Python 3.12 remains ACTIVE*.
    - Live **Memory Graph** tab after triggering preset **P5** (unverified intern Slack message claiming rollback to `3.10`). Left trace shows trust prior comparison (`0.25` vs `0.95`) and Hansson Rule R4 `QUARANTINE`; `Python 3.12` remains emerald `ACTIVE` while the rumor is isolated for auditability.
- **Exact Spoken Script:**
  > Let's watch the engine live on the Memory Graph. Starting from Python 3.11 on server-a, we trigger preset P4: CI/CD upgrades production to Python 3.12. In the left pipeline trace, local DeBERTa-v3 flags the contradiction at zero LLM tokens, Hansson Rule R6 non-destructively supersedes 3.11, and our bounded-BFS cascade engine propagates a two-hop impact warning to billing-worker and downstream invoice-cron. Next, preset P5 injects an unverified intern Slack rumor claiming a rollback to 3.10. Because its Beta trust prior is 0.25 against CI/CD's 0.95, Hansson Rule R4 quarantines the rumor for auditability without ever touching production truth.
- **Live Delivery Cue:** *Point to the left pipeline trace for **0 LLM tokens** and **R6** on P4, then click **P5** right on "Next, preset P5 injects..." Highlight that nothing is deleted — both superseded facts and quarantined rumors stay auditable.*

---

### Chapter 04 — Context Coexistence & Live HITL Conflict Resolution (`1:54 – 2:26` · 31.8s)

- **Shot 4a — `04_audit_conflict_open`** (`1:54.5 – 2:12.9` · 18.5s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `04 · HITL CONFLICT RESOLUTION — CLAIM A VS CLAIM B` — *Audit Drawer displays bi-temporal provenance, Jøsang (b, d, u, E) opinion bars, and Accept A / Accept B*.
    - Live **Memory Graph** with the crimson `CONFLICTED` edge on `payments-api` (`rate_limit: 1200 req/s` vs `800 req/s`) clicked open in the right-hand **Audit Drawer**, revealing bi-temporal provenance, Jøsang Subjective Logic `(b, d, u, E)` bars, and the **Accept Claim A** / **Accept Claim B** HITL buttons.
- **Shot 4b — `04_audit_conflict_resolved`** (`2:12.9 – 2:26.3` · 13.4s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `04 · HITL CONFLICT RESOLVED LIVE` — *Claim B (800 req/s PCI cap) promoted to ACTIVE; Claim A cleanly marked SUPERSEDED in audit log*.
    - Immediately after clicking **Accept Claim B**: the crimson conflicted edge transitions live to emerald `ACTIVE` (`800 req/s`), while Claim A (`1200 req/s`) is cleanly recorded as `SUPERSEDED` in the audit trail.
- **Exact Spoken Script:**
  > MemoryMesh is also context-scoped: server-a runs Python 3.12 in production and 3.12-rc in staging with zero false conflicts. But when two equal-authority Staff SREs disagree on payments-api rate limits — 1200 versus 800 requests per second — MemoryMesh refuses to silently guess. Clicking the crimson conflicted edge opens the Audit Drawer with full provenance, Subjective Logic belief-disbelief-uncertainty bars, and a live human-in-the-loop resolver. One click accepts Claim B and resolves the conflict live to emerald active.
- **Live Delivery Cue:** *Pause briefly on "refuses to silently guess" — judges love principled abstention over silent hallucination. Click the crimson edge on "Clicking the crimson conflicted edge", and click **Accept Claim B** right on "One click accepts Claim B".*

---

### Chapter 05 — Bi-Temporal Event vs Ingestion Time-Scrubber (`2:26 – 3:01` · 34.5s)

- **Shot 5a — `05_scrubber_event_nov10`** (`2:26.3 – 2:38.7` · 12.4s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `05 · BI-TEMPORAL TIME-SCRUBBER — EVENT TIME (NOV 10)` — *Rewinding Event Time T to Nov 10 reconstructs Incident #402: server-a ACTIVE on Python 3.11*.
    - Preset **P6** executed (clears `billing-worker` cascade + ingests delayed Oct 28 audit log on Nov 18 without clobbering `3.12`), followed by scrubbing the bottom **Event Time (T)** slider back to **Nov 10**, reconstructing the exact Incident #402 state where `server-a` was `ACTIVE` on `Python 3.11`.
- **Shot 5b — `05_scrubber_ingest_mode`** (`2:38.7 – 2:49.0` · 10.3s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `05 · BI-TEMPORAL TIME-SCRUBBER — INGESTION TIME (T')` — *Ingestion Time axis isolates out-of-order historical backfills without clobbering active truth*.
    - Bottom scrubber toggled to **Ingestion Time (T')** mode, showing what the system knew as of any ingestion date independently of when the event occurred.
- **Shot 5c — `05_arena_timetravel`** (`2:49.0 – 3:00.8` · 11.7s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `05 · TIME-TRAVEL QA — AS_OF NOV 10 ARENA COMPARISON` — *MemoryMesh answers Python 3.11 with 100% as_of precision while Naive RAG mixes 3.10 and 3.12*.
    - **RAG vs Mesh** tab with the **Time-Travel** query (`as_of Nov 10`) executed: MemoryMesh returns **Python 3.11** with 100% precision while Naive Vector RAG mixes `3.10` and `3.12`.
- **Exact Spoken Script:**
  > Running preset P6 clears the cascade once billing-worker upgrades its SDK, and ingests a delayed October 28th audit log on November 18th. Because MemoryMesh is bi-temporal — separating Event Time T from Ingestion Time T-prime — that late log backfills historically without overwriting Python 3.12. Scrubbing Event Time back to November 10th reconstructs the exact graph during Incident 402, when Python 3.11 was active. Toggling to Ingestion Time shows what the system knew on any date, and the Arena's time-travel query answers Python 3.11 with 100 percent precision.
- **Live Delivery Cue:** *Enunciate **"Event Time T"** vs **"Ingestion Time T-prime"** clearly. In a live demo: click P6 → drag slider to ~Nov 10 → click **Ingestion Time** → switch to **RAG vs Mesh** and click **Time-Travel**.*

---

### Chapter 06 — Verified Benchmarks, Webhooks & AI Track Checklist (`3:01 – 3:43` · 42.1s)

- **Shot 6a — `06_benchmarks_top`** (`3:00.8 – 3:19.7` · 18.9s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `06 · BENCHMARKS — MESHBENCH-36 + SPECTOCLOUD-18 (54 CASES)` — *100% Current & Time-Travel Accuracy · 0.0% Stale Hallucinations (vs 96.6% Naive RAG) · 18/18 Storyline*.
    - Live **Benchmarks** tab showing head-to-head comparison charts and category breakdown across all 54 reproducible evaluation cases (`MeshBench-36` + `SpectoCloud-18`).
- **Shot 6b — `06_benchmarks_checklist`** (`3:19.7 – 3:34.4` · 14.7s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `06 · SPECTOV AI TRACK MANDATORY CHECKLIST & TELEMETRY` — *54,250 Tokens Saved (75.8%) · 48.9 ms NLI p50 · 17.9 ms Hybrid Retrieval · Local Apple Silicon MPS*.
    - Scrolled **Benchmarks** tab displaying the SpectoV AI Track Mandatory Checklist and live telemetry metrics (`54,250` tokens saved / `75.8%` reduction, `48.9 ms` NLI p50, `17.9 ms` hybrid retrieval).
- **Shot 6c — `06_webhooks_export`** (`3:34.4 – 3:42.8` · 8.4s)
  - **On-Screen Visual / Action:**
    - Lower-third overlay: `06 · PRODUCTION WEBHOOKS & 1-CLICK AUDIT EXPORT` — *Live GitHub Deploy & PagerDuty Alert webhook triggers + TopBar Markdown Incident Audit Report export*.
    - **Memory Graph** tab with the **Custom** panel open, triggering a live **GitHub Deploy** webhook alongside the **PagerDuty Alert** trigger and the TopBar one-click Markdown Incident Audit Report export button.
- **Exact Spoken Script:**
  > Finally, on the Benchmarks tab, every metric comes from our reproducible 54-case evaluation suite — MeshBench-36 plus all 18 SpectoCloud events — tested apples-to-apples against Naive Vector RAG. MemoryMesh achieves 100 percent current-state and time-travel accuracy, drops stale hallucinations from 96.6 percent to zero, and hits 100 percent across rumor rejection, context coexistence, and cascade recall. Below, our live SpectoV AI Track telemetry records 54,250 LLM tokens saved — a 75.8 percent reduction — with 49 millisecond median NLI latency, live GitHub and PagerDuty webhook ingestion, and one-click Markdown audit export.
- **Live Delivery Cue:** *Slow slightly on the headline numbers (**100 percent**, **96.6 percent to zero**, **54,250 LLM tokens saved**, **49 millisecond**). Mention that every benchmark number is reproducible via the repo's evaluation scripts.*

---

### Outro — Auditable, Deterministic AI Memory (`3:43 – 3:53` · 10.0s)

- **Shot `07_outro`** (`3:42.8 – 3:52.9`)
- **On-Screen Visual / Action:**
  - Dark-slate 1080p closing card (`MEMORYMESH · SNH-AI-03` — *Deterministic, Auditable AI Memory*) with subtle Ken Burns zoom.
  - Summary table covering **6 / 6 SNH-AI-03 Capabilities**, **54 / 54 Verified Cases**, **Production Integrations** (GitHub Deploy & PagerDuty Alert Webhooks + 1-Click Markdown Incident Audit Report), and **Public GitHub & Launch** (`github.com/Prathmesh1312/MemoryMesh-SNH26 | Run: ./start.sh`).
  - Footer: `Thank you for watching! — Prathmesh Toke (SNH-96F8DD7A)` with clean fade-out over the final second.
- **Exact Spoken Script:**
  > MemoryMesh turns brittle AI memory into an auditable, deterministic knowledge engine — launching with a single start script from our public GitHub repository. Thank you for watching!
- **Live Delivery Cue:** *Warm, crisp closing; transition directly to "Happy to take any questions or run a custom claim live in the UI."*

---

## Live Q&A Quick-Reference Card

| Metric / Fact | Verified Value |
| :--- | :--- |
| **Evaluation Suite** | 54 cases total (`MeshBench-36` + `SpectoCloud-18`) |
| **Current-State & Time-Travel QA Accuracy** | **100.0%** (MemoryMesh) |
| **Stale Hallucination Rate** | **0.0%** vs **96.6%** (Naive Vector RAG) |
| **Rumor Rejection / Context Coexistence / Cascade Recall** | **100.0%** across all three |
| **LLM Tokens Saved** | **54,250 tokens** (**75.8%** reduction vs LLM-wrapper memory) |
| **Local DeBERTa-v3 NLI Latency (p50)** | **48.9 ms** on Apple Silicon MPS (**0 LLM tokens**) |
| **Hybrid Retrieval Latency (FAISS + BM25 RRF)** | **17.9 ms** |
| **Formal Foundations** | Hansson Belief Revision (`R0–R8`), Jøsang Subjective Logic `(b, d, u, E)`, ATMS bounded-BFS cascades |
| **Production Integrations** | GitHub Deploy & PagerDuty Alert Webhooks, 1-Click Markdown Incident Audit Report |
