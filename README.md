# MemoryMesh (`SNH-AI-03`)

**Conflict-Aware, Bi-Temporal AI Memory Engine — Built for SpectoV National Hackathon (SNH'26) AI Track**

> Conventional `Store → Retrieve → Generate` (Naive RAG) treats memory as an append-only bag of chunks. When facts evolve (`Python 3.10 → 3.11 → 3.12`), conflict across sources, arrive out of order, or carry environment scopes (`prod` vs `staging`), vector similarity retrieves stale, contradictory, and unverified facts side-by-side—causing silent hallucinations.
>
> **MemoryMesh** replaces fragile LLM-prompted `ADD/UPDATE/DELETE` wrappers with a **deterministic, zero-LLM-revision-cost core**: local bidirectional `DeBERTa-v3` NLI + **Hansson Non-Prioritized Belief Revision (R0–R8)** + **Jøsang Subjective Logic (Beta-Binomial trust)** + **ATMS Bounded-BFS Dependency Cascades** + **Bi-Temporal SQLite WAL & NetworkX Graph**.

---

## System Architecture

```mermaid
flowchart LR
    A["Incoming Event / Doc\n(text, source, t_event, scope)"] --> B["Structured Claim Extractor\n(Pydantic v2 JSON / Ollama · Groq · Gemini)"]
    B --> C["4-Stage Entity Canonicalizer\n(Lexical + Alias + BGE + ID Guard)"]
    C --> D["Hybrid Candidate Retrieval\n(FAISS IndexFlatIP + BM25 RRF + Canonical Key)"]
    D --> E["Local Bidirectional NLI\n(DeBERTa-v3-base, MPS fp32, 0 LLM tokens)"]
    E --> F["Deterministic Belief Revision\n(Hansson R0–R8 + Jøsang Subjective Logic)"]
    F --> G["Bi-Temporal SQLite WAL + NetworkX\n(Event Time T × Ingestion Time T')"]
    F --> H["ATMS Bounded-BFS Cascade\n(Downstream Impact Propagation)"]
    G --> I["Time-Travel & Conflict-Aware QA\n(as_of + Filtered-Out Provenance)"]
    H --> I
```

---

## SNH-AI-03 Core Capabilities Checklist (6 / 6)

- [x] **1. Temporal Validity (Bi-Temporal):** Every claim stores 4 ISO-8601 UTC timestamps (`t_valid_from`, `t_valid_to`, `t_created`, `t_expired`) supporting exact `as_of(t_event, t_ingest)` time-travel queries and out-of-order `HISTORICAL_BACKFILL` without overwriting active state.
- [x] **2. Source Provenance:** Many-to-one `provenance` table links every claim to `source_id`, `source_tier`, raw excerpt, document reference, extraction confidence, and stance (`SUPPORTS` / `CONTRADICTS`).
- [x] **3. Confidence Scoring:** Jøsang Subjective Logic Binomial Opinions $\omega = (b, d, u, a) \cong \text{Beta}(\alpha, \beta)$ with 5-tier source priors (`VERIFIED_SYSTEM` 0.950 → `UNVERIFIED_RUMOR` 0.250) and cumulative fusion ($\oplus$) on independent corroboration.
- [x] **4. Contradiction Detection & Resolution:** Local bidirectional `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` + structural functional-dependency clash boost driving 8 deterministic revision actions (`ASSERT`, `REPLACE`, `MODIFY`, `COEXIST`, `REINFORCE`, `FLAG_CONFLICT`, `REJECT` / `QUARANTINED`, `HISTORICAL_BACKFILL`) plus live human-in-the-loop conflict resolution.
- [x] **5. Context Awareness:** Structured `context_scope_json` (`{"env": "prod", "region": "eu-west-1"}`) with `DISJOINT` / `IDENTICAL` / `NARROWING` / `BROADENING` logic so `prod` and `staging` or multi-region configurations coexist cleanly without false conflicts.
- [x] **6. Dependency Relationships:** Typed ATMS dependency DAG (`REQUIRES`, `DEPENDS_ON`, `DEPLOYED_ON`, `DERIVED_FROM`, `COMPATIBLE_WITH`) with bounded-BFS cascade invalidation (`CASCADE_IMPACTED`), version-constraint checking (e.g., `python <= 3.11`), and automatic downstream reconciliation when fixed.

---

## Verified Benchmark Results (`backend/eval/results.json`)

Evaluated on **`MeshBench-36 + SpectoCloud InfraOps (18 Events)`** (**54 total cases**, timestamp `2026-12-05T19:51:44.761983Z`) against an apples-to-apples **Naive Vector RAG** baseline (identical chunks, identical `BAAI/bge-small-en-v1.5` embeddings, identical FAISS `IndexFlatIP`).

### Overall Metrics

| Metric | Naive Vector RAG | MemoryMesh (`SNH-AI-03`) | Unit |
| :--- | :---: | :---: | :---: |
| **Current-State QA Accuracy** | 50.0% | **100.0%** | % |
| **Time-Travel (`as_of`) Accuracy** | 57.1% | **100.0%** | % |
| **Stale-Fact Hallucination Rate** *(↓ lower is better)* | 96.6% | **0.0%** | % |
| **Contradiction / Revision Macro-F1** | 0.0 | **100.0** | F1 |
| **Low-Trust Rumor Rejection** | 0.0% | **100.0%** | % |
| **Context-Coexistence Precision** | 0.0% | **100.0%** | % |
| **Dependency Cascade Recall** | 0.0% | **100.0%** | % |
| **Conflict-Check Token Savings vs LLM-Only** | 0.0% | **75.8%** | % |

### Category Breakdown (`MeshBench-36`)

| Adversarial Category | Naive Vector RAG | MemoryMesh |
| :--- | :---: | :---: |
| Temporal Supersession | 0.0% | **100.0%** |
| Time-Travel (`as_of`) | 66.7% | **100.0%** |
| Low-Trust Rumor Rejection | 0.0% | **100.0%** |
| Context-Scoped Coexistence | 0.0% | **100.0%** |
| Equal-Trust Conflict Detection | 0.0% | **100.0%** |
| Multi-Hop Cascade & Backfill | 0.0% | **100.0%** |

### Storyline & Runtime Telemetry

- **SpectoCloud InfraOps Storyline:** **18 / 18** expected revision actions matched (**100.0%**)
- **Local NLI Latency:** p50 **48.91 ms** · p95 **136.03 ms** (`155` NLI pairs evaluated at **0 LLM tokens**)
- **Hybrid Retrieval Latency (FAISS + BM25 RRF):** p50 **17.86 ms** · p95 **24.34 ms**
- **Conflict-Check Tokens Saved vs LLM-Only:** **54,250 tokens** (**75.8%** savings)
- **Measured Footprint (Apple Silicon M4, `mps`):** Process RSS **128.53 MB** · MPS allocated **831.79 MB**

---

## SpectoV AI Track Mandatory Checklist

| Requirement | Verified Implementation & Telemetry |
| :--- | :--- |
| **Models Used** | Local NLI: `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` (`fp32` on MPS/CPU); Local Embeddings: `BAAI/bge-small-en-v1.5` (384-dim L2-normalized); Runtime-switchable Extraction/QA LLM: **Ollama (`qwen2.5:7b` default, `llama3.2:1b` fallback)**, **Groq (`llama-3.3-70b-versatile`)**, or **Gemini (`gemini-2.5-flash`)**. |
| **Retrieval & Indexing** | Hybrid `FAISS IndexFlatIP` + `rank_bm25.BM25Okapi` fused via Reciprocal Rank Fusion (`k=60`) + 1-hop NetworkX entity-graph boost + exact SQLite bi-temporal filtering. |
| **Token Usage & Savings** | Conflict detection uses **0 LLM tokens** (155 pairs evaluated locally via DeBERTa-v3, saving **54,250 tokens / 75.8%** vs LLM-only pairwise checking). Live telemetry exposed via `GET /api/telemetry/summary`. |
| **Latency (p50 / p95)** | NLI: **48.91 ms / 136.03 ms**; Hybrid Retrieval: **17.86 ms / 24.34 ms**. |
| **Hardware & Memory** | Apple Silicon M4 (16 GB unified memory), `mps` acceleration; **128.53 MB RSS**, **831.79 MB MPS** — runs fully locally with zero cloud GPU dependency. |
| **Evaluation Datasets** | `backend/eval/adversarial_suite.json` (`MeshBench-36`, 36 deterministic adversarial cases across 6 categories) + 18-event `SpectoCloud InfraOps` storyline (`54` total verified cases). |

---

## Third-Party AI, Model & Library Disclosures (`/rules/#ai-usage`)

In full compliance with SpectoV National Hackathon AI usage rules:
- **Pretrained Open-Weight Models (Inference Only):**
  - `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` (Hugging Face, MIT) — local zero-token bidirectional NLI scoring.
  - `BAAI/bge-small-en-v1.5` (Hugging Face, MIT) — local 384-dim semantic embeddings for FAISS retrieval and entity canonicalization.
  - Optional local/cloud LLMs (**Ollama `qwen2.5:7b` default** / `llama3.2:1b` fallback, **Groq `llama-3.3-70b-versatile`**, **Google `gemini-2.5-flash`**) — runtime-switchable via TopBar or `POST /api/provider`; used strictly for optional free-text claim extraction and natural-language QA synthesis; **never** used for belief revision logic or conflict adjudication.
- **Core Open-Source Libraries:** FastAPI, Uvicorn, Pydantic v2, SQLite (WAL), NetworkX, FAISS (`faiss-cpu`), `rank-bm25`, PyTorch, Hugging Face `transformers`, `sentence-transformers`, `rapidfuzz`, React 19, Vite, TypeScript, Tailwind CSS v4, `@xyflow/react`, `@dagrejs/dagre`, `lucide-react`.
- **Built From Scratch:** The bi-temporal SQLite WAL schema, 4-stage anti-fragmentation entity canonicalizer (with identifier-mismatch guard), Jøsang Subjective Logic trust & fusion module, Hansson R0–R8 deterministic belief revision state machine, ATMS bounded-BFS dependency cascade engine, Naive RAG comparison harness, telemetry recorder, `MeshBench-36` adversarial suite, and 4-tab Light-Mode Observatory UI were engineered from scratch for `SNH-AI-03`.

---

## Quick Start (1-Command Launch)

### Prerequisites
- Python 3.12 (`uv` recommended) & Node.js 18+ (`npm`)
- Optional: [Ollama](https://ollama.com/) running locally (`qwen2.5:7b` default, `llama3.2:1b` fallback), or set `GROQ_API_KEY` / `GEMINI_API_KEY` in `.env` (see `.env.example`).

### Run Both Backend & Frontend
```bash
./start.sh
```

Once started:
- **MemoryMesh Light-Mode UI (4 Tabs):** `http://localhost:5173`
  - **Tab 1 — `Overview`:** Executive KPI summary (Active Claims, Conflicts, Cascades, Quarantined Rumors, Token Savings), system architecture & capability cards, and quick-launch scenario entrypoints.
  - **Tab 2 — `Memory Graph`:** 6 one-click `SpectoCloud` presets (`P1`–`P6`), custom ingestion with 4-stage live SSE trace, Dagre React Flow bi-temporal graph, Dual-Timeline Time-Scrubber (`Event Time` vs `Ingestion Time`), and Audit Drawer with live HITL conflict resolution.
  - **Tab 3 — `RAG vs Mesh`:** Side-by-side Naive Vector RAG vs MemoryMesh comparison with `as_of` time-travel and filtered-out provenance pills.
  - **Tab 4 — `Benchmarks`:** Verified `MeshBench-36` + `SpectoCloud` charts and live SpectoV AI Track telemetry.
- **FastAPI Swagger Docs:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/api/health`

---

## Tests & Reproducible Benchmarks

```bash
# Run full backend pytest suite (7/7 end-to-end tests covering SQLite WAL, canonicalizer,
# bidirectional DeBERTa NLI, all 8 revision actions, 18-event storyline, FastAPI routes,
# and bi-temporal / diamond-DAG / audit edge cases)
KMP_DUPLICATE_LIB_OK=TRUE backend/.venv/bin/pytest backend/tests/test_memorymesh.py -v

# Re-run full 54-case benchmark suite (updates backend/eval/results.json)
KMP_DUPLICATE_LIB_OK=TRUE OMP_NUM_THREADS=1 HF_HUB_DISABLE_XET=1 \
  PYTHONPATH=backend backend/.venv/bin/python backend/eval/run_benchmarks.py

# Build production frontend bundle
cd frontend && npm run build
```

---

## Repository Layout

```text
Specto-SNH26/
├── start.sh                          # 1-command launcher (FastAPI :8000 + Vite :5173)
├── .env.example                      # LLM provider & local ML configuration template
├── PROGRESS_LOG.md                   # Session-resilient engineering & submission log
├── docs/
│   ├── MEMORYMESH_BLUEPRINT.md       # Master architecture, math, demo & 9-slide PPT spec
│   └── IMPLEMENTATION_PLAN.md        # 6-phase engineering plan
├── backend/
│   ├── pyproject.toml                # Python 3.12 dependencies
│   ├── app/
│   │   ├── main.py                   # FastAPI server (12+ REST/SSE routes & lifespan)
│   │   ├── config.py                 # Settings & RevisionConfig (R0–R8 thresholds)
│   │   ├── models.py                 # Canonical enums, Subjective Logic & Pydantic v2 schemas
│   │   ├── db.py                     # 9 SQLite WAL tables, 6 indexes, 5-tier default sources
│   │   ├── demo_data.py              # 18-event SpectoCloud InfraOps storyline (6 presets)
│   │   ├── telemetry.py              # TelemetryRecorder & SpectoV Checklist aggregator
│   │   ├── engine/
│   │   │   ├── pipeline.py           # End-to-end orchestrator (ingest, SSE, query, graph)
│   │   │   ├── revision.py           # Hansson R0–R8 deterministic belief revision + SL trust
│   │   │   ├── cascade.py            # ATMS bounded-BFS cascade + version constraint eval
│   │   │   ├── retrieval.py          # Bi-temporal as_of + FAISS/BM25 RRF + QA packager
│   │   │   └── naive_rag.py          # Apples-to-apples flat FAISS Naive RAG baseline
│   │   └── ml/
│   │       ├── embeddings.py         # BAAI/bge-small-en-v1.5 + FAISS IndexFlatIP + BM25
│   │       ├── nli.py                # Local bidirectional DeBERTa-v3-base NLI (MPS fp32)
│   │       ├── canonicalizer.py      # 4-stage entity canonicalizer + ID-mismatch guard
│   │       └── llm_client.py         # Unified Ollama / Groq / Gemini client + fallback
│   ├── eval/
│   │   ├── adversarial_suite.json    # MeshBench-36 (36 deterministic adversarial cases)
│   │   ├── run_benchmarks.py         # Reproducible 54-case benchmark runner
│   │   └── results.json              # Verified benchmark metrics served to UI Benchmarks tab
│   └── tests/
│       └── test_memorymesh.py        # 7 comprehensive pytest integration & edge-case tests
└── frontend/
    ├── vite.config.ts                # Vite dev server + /api -> :8000 proxy
    └── src/
        ├── App.tsx                   # 4-tab Light-Mode UI (Overview | Memory Graph | RAG vs Mesh | Benchmarks)
        ├── api/client.ts             # Typed REST + SSE client
        └── components/               # TopBar, OverviewTab, GraphCanvas, TimeScrubber,
                                      # IngestionConsole, AuditDrawer, ArenaTab, BenchmarkTab
```
