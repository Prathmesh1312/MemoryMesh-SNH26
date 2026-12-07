# MemoryMesh (`SNH-AI-03`) — Implementation Plan

> **Master Spec:** [docs/MEMORYMESH_BLUEPRINT.md](./MEMORYMESH_BLUEPRINT.md)  
> **Target Environment:** macOS Apple Silicon (M4, 16 GB RAM), Python 3.12 (`uv`), Node.js + `npm` (Vite + React 19 + TypeScript + Tailwind v4)

---

## 1. Architecture Overview & Module Ownership

MemoryMesh is a **conflict-aware, bi-temporal AI memory engine** built from scratch on:
- **Persistence:** SQLite WAL (`backend/app/db.py`) with 9 canonical tables (`entities`, `entity_aliases`, `sources`, `claims`, `provenance`, `conflicts`, `dependencies`, `telemetry_events`, `revision_audit`).
- **In-Memory Projections:** NetworkX `MultiDiGraph` (`G_mem`), NetworkX `DiGraph` (`G_dep`), FAISS `IndexFlatIP` (384-dim BGE), and `BM25Okapi`.
- **Local ML/NLP (Zero-LLM-Token Conflict Detection):**
  - `BAAI/bge-small-en-v1.5` (384-dim L2-normalized embeddings, MPS/CPU)
  - `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` (bidirectional NLI, MPS `float32` / CPU fallback)
  - 4-stage anti-fragmentation entity canonicalizer with strict identifier-mismatch guard (`server-a` ≠ `server-b`)
- **Provider-Agnostic LLM Layer (`ollama` | `groq` | `gemini`):**
  - Default local: **Ollama** (`qwen2.5:7b`, fallback `llama3.2:1b`) when no cloud API key is configured
  - Cloud options: **Groq** (`llama-3.3-70b-versatile`) and **Google Gemini** (`gemini-2.5-flash`)
- **Deterministic Belief Revision & Cascade Core:**
  - Jøsang Subjective Logic Binomial Opinions $\omega = (b, d, u, a)$ with 5-tier Beta priors
  - Hansson Non-Prioritized Belief Revision State Machine (`R0`–`R8`, `contemporaneous_window_sec = 3600`)
  - ATMS Bounded-BFS Dependency Cascade (`max_depth = 4`, version constraint evaluation, auto-reconciliation)
  - Bi-temporal `as_of(t_event, t_ingest)` retrieval + conflict-aware QA packager + apples-to-apples Naive RAG baseline
- **Frontend Mission Control (`frontend/`):**
  - 3-Tab Dark-Mode SRE Knowledge Observatory:
    1. Live Graph & Ingestion (React Flow + Dagre + 6-state lifecycle grammar + Dual-Timeline Time-Scrubber + 4-stage SSE trace + Audit Drawer with HITL conflict resolver)
    2. Naive RAG vs MemoryMesh Arena (concurrent side-by-side comparison)
    3. Benchmark Proof & SpectoV AI Track Checklist (Recharts + live telemetry)

---

## 2. Phased Implementation Plan

### Phase 1: Environment, Config, Models & SQLite Foundation
- [x] Create `backend/.venv` (Python 3.12 via `uv`) and install all 23 backend dependencies.
- [x] Configure local Ollama (`qwen2.5:7b`) + multi-provider support (`ollama`, `groq`, `gemini`).
- [x] Implement `backend/app/config.py` (`Settings`, `RevisionConfig`, `SOURCE_TIER_PRIORS`).
- [x] Implement `backend/app/models.py` (all canonical enums, Pydantic v2 domain/extraction/API schemas).
- [x] Implement `backend/app/db.py` (9 SQLite WAL tables, 6 indexes, default 5-tier SpectoCloud sources, CRUD helpers).
- [x] Create `.gitignore`, `.env.example`, `backend/pyproject.toml`, `docs/IMPLEMENTATION_PLAN.md`, `PROGRESS_LOG.md`.

### Phase 2: Local ML & NLP Stack (`backend/app/nlp/`)
- [ ] `embeddings.py`: `BAAI/bge-small-en-v1.5` encoder + FAISS `IndexFlatIP` + `BM25Okapi` index manager.
- [ ] `nli.py`: Bidirectional `DeBERTa-v3-base-mnli-fever-anli` (MPS `float32`, dynamic `id2label`, batch ≤ 16, CPU fallback) + structural functional-dependency clash boost.
- [ ] `canonicalizer.py`: 4-stage entity canonicalizer (lexical norm → `entity_aliases` O(1) → BGE cosine ≥ 0.86 + identifier-mismatch guard → `rapidfuzz` gray zone).
- [ ] `llm_client.py`: Unified adapter for Ollama (`httpx`), Groq (`groq`), and Gemini (`google-genai`) with token & latency tracking.
- [ ] `extractor.py`: Strict Pydantic v2 JSON claim & dependency extractor (`ClaimExtractionResult`).

### Phase 3: Deterministic Belief Revision, Cascade, Retrieval & Telemetry (`backend/app/core/`, `telemetry/`, `demo/`)
- [ ] `core/trust.py`: Subjective Logic `(r, s) -> (b, d, u, E)`, cumulative fusion $\oplus$ (deduped by `source_id`), epistemic authority $A(c)$.
- [ ] `core/revision.py`: Context scope relation (`DISJOINT`/`IDENTICAL`/`NARROWING`/`BROADENING`), bi-temporal relation (`CONTEMPORANEOUS`/`STRICTLY_NEWER`/`HISTORICAL_BACKFILL`), and strict `R0`–`R8` state machine.
- [ ] `core/cascade.py`: NetworkX `G_dep` bounded-BFS cascade (`max_depth=4`), version condition evaluator (`python <= 3.11`), disbelief propagation, and auto-reconciliation on downstream fix.
- [ ] `core/retrieval.py`: Bi-temporal `as_of(t_event, t_ingest)` SQL filter, hybrid RRF + 1-hop `G_mem` boost + confidence & scope multiplier, conflict-aware 4-section QA packager.
- [ ] `core/naive_rag.py`: Flat FAISS `IndexFlatIP` Naive RAG baseline (same embeddings, same QA LLM, zero conflict/temporal filtering).
- [ ] `telemetry/recorder.py`: Writes `telemetry_events`, computes p50/p95 latencies, token savings %, RSS/MPS MB, exports SpectoV AI Track Checklist JSON/Markdown.
- [ ] `demo/spectocloud.py`: 18-event `SpectoCloud InfraOps` storyline grouped into 6 one-click presets (`P1`–`P6`).

### Phase 4: FastAPI Server, SSE & Unit Tests (`backend/app/api/`, `backend/tests/`)
- [ ] `api/routes.py` & `main.py`: All 12 REST/SSE endpoints (`/api/health`, `/api/graph`, `/api/ingest`, `/api/ingest/stream`, `/api/query`, `/api/query/compare`, `/api/claims/{id}/audit`, `/api/conflicts/{id}/resolve`, `/api/telemetry/summary`, `/api/benchmarks`, `/api/demo/reset`, `/api/demo/preset/{id}`).
- [ ] `tests/`: Unit & integration tests covering Subjective Logic, R0–R8 transitions, entity canonicalizer ID guard, ATMS cascade + auto-reconciliation, bi-temporal time-travel, and all 18 SpectoCloud events.

### Phase 5: Frontend Mission Control (`frontend/`)
- [ ] Scaffold Vite + React 19 + TypeScript + Tailwind CSS v4 + `@xyflow/react` + `@dagrejs/dagre` + `recharts` + `lucide-react`.
- [ ] Build Top Bar + 3-Tab shell (`App.tsx`), typed API/SSE client (`src/api/client.ts`).
- [ ] Tab 1: `GraphCanvas.tsx`, `TimeScrubber.tsx`, `IngestionConsole.tsx`, `AuditDrawer.tsx`.
- [ ] Tab 2: `ArenaTab.tsx` (5 preset queries + custom query + side-by-side Naive RAG vs MemoryMesh).
- [ ] Tab 3: `BenchmarkTab.tsx` (Recharts charts + live SpectoV AI Track Checklist).

### Phase 6: Evaluation Benchmarks & Submission Polish (`eval/`, `README.md`)
- [ ] `eval/meshbench_36.json` + `eval/run_meshbench.py` (36 adversarial cases across 6 categories).
- [ ] `eval/run_longmemeval.py` (`LongMemEval-40`, `seed=42`).
- [ ] Generate `eval/results.json`, verify end-to-end demo flow, write `README.md` with 1-command startup.
