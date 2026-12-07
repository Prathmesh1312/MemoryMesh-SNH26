# MemoryMesh (`SNH-AI-03`) — 4:30 Demo Video Script & Shot List

> **Target Runtime:** **4:30** *(30-second safety buffer under SpectoV's 5:00 hard cap)*  
> **UI Version:** 4-Tab Light-Mode Observatory (`Overview` | `Memory Graph` | `RAG vs Mesh` | `Benchmarks`)  
> **Pacing:** ~135–145 words/minute (clear, confident, zero rushing)

---

## 0. Pre-Recording Checklist (OBS / Loom)

Run through this 3-minute checklist before hitting **Record**:

- [ ] **Start the stack cleanly:** Run `./start.sh` from repo root and wait until `http://localhost:8000/api/health` returns `{"status": "ok"}` (models `DeBERTa-v3-base` and `bge-small-en-v1.5` pre-warmed on MPS).
- [ ] **Verify LLM provider:** Open `http://localhost:5173`. Confirm top-bar badge reads **`Live · MPS`** (green) and LLM dropdown is set to **`Ollama (qwen2.5:7b)`** (or Groq/Gemini if using cloud API).
- [ ] **Pre-seed for the Hook (Beat 1):** Click **`Memory Graph`** → click **`Seed Demo`** (or run `P1`–`P5` once) so the full `SpectoCloud` state with `P5` (Intern Slack rumor) is ready for the opening **RAG vs Mesh** hook.
- [ ] **Display & Browser Setup:**
  - Resolution: **1920×1080 (1080p, 30 fps)**
  - Browser Zoom: **110%** (makes edge labels, NLI bars, and tables crisp even on laptop screens)
  - Hide bookmarks bar (`Cmd+Shift+B`), close unrelated tabs, enable macOS **Do Not Disturb**.
- [ ] **Audio Check:** Record a 5-second mic test to confirm clean voice levels with no fan/keyboard clipping.
- [ ] **Timer Visible:** Keep a silent stopwatch next to the screen to hit each beat's target timestamp.

---

## 1. Second-by-Second Shot List & Teleprompter Script

### Beat 1 · `0:00 – 0:35` — Hook: Live Naive RAG Failure vs MemoryMesh
**Tab:** `RAG vs Mesh` *(pre-loaded with `SpectoCloud` events including the Intern Slack rumor)*

- **0:00** — **Click:** Top nav **`RAG vs Mesh`**. Click Quick Query chip **`Current State + Rumor Resistance`** (*"What Python version is currently running on server-a in production?"*) and click **Run Comparison**.
- **0:10** — **Visual Focus:** Side-by-side results render. Hover over the **Red Naive Vector RAG card** (cites stale `Python 3.10` / unverified Intern Slack rumor) and then the **Emerald MemoryMesh card** (cites `Python 3.12` from `CI/CD Deploy Hook`, plus the **`Filtered Out`** pill showing superseded & quarantined claims).

> **Teleprompter (`0:00 – 0:35`):**  
> *"Ask a standard RAG agent a simple production question: what Python version is running on `server-a` right now? On the left, Naive Vector RAG retrieves every semantically similar chunk — old deployments from November 1st, and even an unverified intern Slack rumor claiming a rollback to 3.10 — causing a 96.6% stale-hallucination rate in our benchmark. On the right, **MemoryMesh** answers cleanly: **Python 3.12**, verified by the CI/CD Deploy Hook, while explicitly showing the superseded versions and quarantined rumor it filtered out. That's MemoryMesh — a conflict-aware, bi-temporal AI memory engine built for SNH-AI-03."*

---

### Beat 2 · `0:35 – 1:05` — Overview & Zero-Wrapper Architecture
**Tab:** `Overview`

- **0:35** — **Click:** Top nav **`Overview`**.
- **0:40** — **Visual Focus:** Briefly pan across the hero KPI strip (`100% Accuracy`, `0% Stale Hallucination`, `75.8% Token Savings`) and the **Top Bar** (`Live · MPS` pill + `Ollama (qwen2.5:7b)` provider selector).

> **Teleprompter (`0:35 – 1:05`):**  
> *"Most AI memory tools are fragile LLM prompt wrappers that burn thousands of tokens asking an LLM to emit ADD, UPDATE, or DELETE. MemoryMesh replaces that with a deterministic, local-first core running on Apple Silicon MPS. Incoming claims pass through a 4-stage entity canonicalizer with an identifier-mismatch guard, hybrid FAISS plus BM25 retrieval, and a **local bidirectional DeBERTa-v3 NLI model** that evaluates contradictions in about 49 milliseconds at **zero LLM tokens**. Decisions are then made deterministically by Hansson Belief Revision rules R0 through R8, Jøsang Subjective Logic trust priors, and an ATMS dependency cascade engine."*

---

### Beat 3 · `1:05 – 2:10` — Live Supersession, 2-Hop Cascade & Rumor Quarantine
**Tab:** `Memory Graph`

- **1:05** — **Click:** Top nav **`Reset`** (clears graph cleanly) → click **`Memory Graph`**.
- **1:10** — **Click:** Left Ingestion Console → click **`P1`** (*Baseline & Context Coexistence*) → **`P2`** (*Clean Upgrade 3.10 → 3.11*) → **`P3`** (*Equal-Trust SRE Conflict*). Pause 2 seconds on the graph showing `server-a` on `Python 3.11` (compatible with `billing-worker <= 3.11` — zero false alarm).
- **1:28** — **Click:** Preset **`P4`** (*Breaking 3.12 Upgrade + Cascade*).
- **1:32** — **Visual Focus:** Point to the **Left SSE Pipeline Trace Card** (`DeBERTa NLI` contradiction bar + **`0 LLM tokens`** badge + **`REPLACE`** action) and the **Center Graph** where `Python 3.11` turns dashed gray (`SUPERSEDED`), `Python 3.12` turns solid emerald (`ACTIVE`), and **`billing-worker` → `invoice-cron`** light up with amber **`⚡ CASCADE`** badges.
- **1:48** — **Click:** Preset **`P5`** (*Reject Intern Slack Rumor*).
- **1:52** — **Visual Focus:** Point to the SSE trace showing **`REJECT / QUARANTINE`** (Hansson R4: `τ = 0.25`, `ΔA = -0.55`) and the rose strikethrough **`✕ QUARANTINED`** edge on the graph while `Python 3.12` stays `ACTIVE`.

> **Teleprompter (`1:05 – 2:10`):**  
> *"Let's watch the engine live. I've reset the graph and seeded presets P1 through P3 — `server-a` is running Python 3.11, which cleanly satisfies `billing-worker`'s constraint of Python 3.11 or lower. Now I click **P4**: CI/CD upgrades `server-a` to **Python 3.12**. Watch the 4-stage SSE trace on the left: local DeBERTa-v3 flags the contradiction at zero LLM tokens, Hansson Rule R6 non-destructively supersedes 3.11, and our ATMS bounded-BFS engine propagates a **2-hop cascade warning** to `billing-worker` and downstream `invoice-cron`. Next, I click **P5**: an unverified intern Slack rumor claims `server-a` was rolled back to 3.10. Because its Beta trust prior is 0.25 against CI/CD's 0.95, Hansson Rule R4 **quarantines** the rumor for auditability without ever touching production truth."*

---

### Beat 4 · `2:10 – 2:55` — Context Coexistence, Equal-Trust Conflict & Live HITL
**Tab:** `Memory Graph` + `Audit Drawer`

- **2:10** — **Click:** Bottom scope pills **`env:prod`** → **`env:staging`** → **`All Scopes`** to show `server-a` cleanly coexisting (`Python 3.12` in `prod`, `Python 3.12-rc` in `staging`) and `payments-api` coexisting across `eu-west-1` and `us-east-1`.
- **2:22** — **Click:** The pulsing red **`▲ CONFLICTED`** edge on `payments-api` (`1200 req/s` from Staff SRE A vs `800 req/s PCI cap` from Staff SRE B).
- **2:26** — **Visual Focus:** The **Right Audit Drawer** opens. Highlight:
  1. **Bi-Temporal Timestamps** (`t_valid_from`, `t_created`)
  2. **Subjective Logic Opinion `(b, d, u, E)`** bars & Provenance citations
  3. **Live Human-in-the-Loop Resolver** buttons (`Accept A` / `Accept B`).
- **2:42** — **Click:** **`Accept B (800 req/s)`** (or run **`P6`** right after to also show cascade clearance + backfill). Confirm the red conflict resolves live to emerald `ACTIVE`.

> **Teleprompter (`2:10 – 2:55`):**  
> *"MemoryMesh is also context-scoped. Filtering by `env:prod` versus `env:staging` shows that `server-a` running 3.12 in prod and 3.12-rc in staging coexist with zero false conflicts — same for `payments-api` across `eu-west-1` and `us-east-1`. But when two equal-authority Staff SREs disagree within 20 minutes — 1200 versus 800 requests per second — MemoryMesh refuses to silently guess. Clicking the crimson **CONFLICTED** edge opens the Audit Drawer with full provenance, Subjective Logic belief-disbelief-uncertainty bars, and a live human-in-the-loop resolver. One click resolves the conflict and updates the graph immediately."*

---

### Beat 5 · `2:55 – 3:35` — Bi-Temporal Time-Travel (`Event Time T` vs `Ingestion Time T'`)
**Tab:** `Memory Graph` → `RAG vs Mesh`

- **2:55** — **Click:** Preset **`P6`** (*Clear Cascade, Backfill & Resolve*) so `billing-worker` clears its cascade via `py-modern-sdk` and delayed audit log `E16` (`Oct 28: Python 3.9`, ingested `Nov 18`) backfills cleanly without overwriting `Python 3.12`.
- **3:05** — **Click & Drag:** Bottom **Dual Time-Scrubber** in **`Event Time`** mode back to **Nov 10** — watch `server-a` rewind to **`Python 3.11`** (`ACTIVE`).
- **3:16** — **Click:** Toggle Time-Scrubber from **`Event Time`** to **`Ingestion Time`** to show `E16` appearing only at its Nov 18 ingestion tick while preserving current truth.
- **3:24** — **Click:** Top nav **`RAG vs Mesh`** → click **`Time-Travel (as_of Nov 10)`** → click **Run Comparison**. Point to MemoryMesh answering **`Python 3.11`** for Incident #402 while Naive RAG mixes 3.10/3.12.

> **Teleprompter (`2:55 – 3:35`):**  
> *"Running P6 clears the cascade once `billing-worker` migrates to `py-modern-sdk`, and ingests a delayed October 28th audit log on November 18th. Because MemoryMesh is **bi-temporal** — tracking Event Time T separately from Ingestion Time T-prime — that late log backfills historically as superseded without clobbering Python 3.12. Scrubbing the Event Timeline back to November 10th instantly reconstructs the exact graph during Incident 402, when Python 3.11 was active. Toggling to Ingestion Time shows what the system actually knew on any date. And in the Arena, a time-travel query for November 10th gets Python 3.11 with 100% precision."*

---

### Beat 6 · `3:35 – 4:15` — Verified Benchmarks & SpectoV AI Track Checklist
**Tab:** `Benchmarks`

- **3:35** — **Click:** Top nav **`Benchmarks`**.
- **3:40** — **Visual Focus:** Hover over the grouped bar chart (`MeshBench-36 + SpectoCloud-18`, 54 verified cases):
  - **100.0%** Current-State & Time-Travel Accuracy (vs **50.0% / 57.1%** Naive RAG)
  - **0.0%** Stale-Fact Hallucination Rate (vs **96.6%** Naive RAG)
  - **100.0%** Revision Macro-F1, Rumor Rejection, Context Coexistence, and Cascade Recall
  - **18 / 18** SpectoCloud storyline actions matched
- **3:56** — **Scroll Down:** Show the live **SpectoV AI Track Checklist** telemetry table (`155` NLI pairs evaluated, **`54,250` tokens / `75.8%`** saved, NLI p50 **`48.9 ms`**, Retrieval p50 **`17.9 ms`**, Apple Silicon M4 MPS **`831.8 MB`** / **`~679 MB`** server RSS, **0 min** training).

> **Teleprompter (`3:35 – 4:15`):**  
> *"Finally, on the Benchmarks tab, every claim is backed by our reproducible 54-case evaluation suite — MeshBench-36 plus all 18 SpectoCloud events — tested apples-to-apples against Naive Vector RAG using identical BGE-small embeddings and FAISS. MemoryMesh achieves **100% current-state and time-travel accuracy**, drops stale hallucinations from **96.6% down to 0%**, and hits **100% across rumor rejection, context coexistence, and cascade recall**. Below, our live telemetry table auto-populates SpectoV's AI Track checklist: **54,250 LLM tokens saved — 75.8% savings** — with 49 millisecond median NLI latency, 18 millisecond hybrid retrieval, and zero cloud GPU required."*

---

### Beat 7 · `4:15 – 4:30` — Impact & One-Command Sign-Off
**Tab:** `Overview` *(or terminal showing `./start.sh`)*

- **4:15** — **Click:** Top nav **`Overview`** (clean final frame showing the brand, `Live · MPS`, and summary).

> **Teleprompter (`4:15 – 4:30`):**  
> *"MemoryMesh turns brittle AI memory into an auditable, deterministic knowledge engine for high-stakes DevOps, healthcare, and enterprise workflows. Everything — backend, local ML models, benchmarks, and UI — launches with a single `./start.sh` command from our public GitHub repo. Thanks for watching!"*

- **4:30** — **Stop Recording.**

---

## 2. Quick Recovery / Fallback Cues During Recording

- **If Ollama QA takes >3 seconds in `RAG vs Mesh`:** Keep narrating the `Filtered Out` pill and retrieved chunks while the synthesis text streams in — or switch the Top Bar dropdown to `Groq (llama-3.3-70b)` before recording for sub-second synthesis.
- **If the graph looks zoomed out after seeding:** Click the React Flow **Fit View** button (bottom-left of canvas) once; it snaps all nodes cleanly into frame.
- **Hard Time Check:** If you pass `3:45` before reaching Tab 4 (`Benchmarks`), tighten Beat 6 to the 4 headline numbers (`100% Acc`, `0% Hallucination`, `75.8% Token Savings`, `49 ms NLI`) so the final video stays strictly under **4:45** (never exceed 5:00).
