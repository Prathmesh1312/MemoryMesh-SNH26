# MemoryMesh — ElevenLabs TTS Voiceover Script

| Field | Value |
| :--- | :--- |
| **Synced Video** | [`deliverables/MemoryMesh_SNH26_Demo.mp4`](MemoryMesh_SNH26_Demo.mp4) (`3:53` / `232.87s`) |
| **Source Script** | [`deliverables/MemoryMesh_SNH26_Demo_Script.md`](MemoryMesh_SNH26_Demo_Script.md) |
| **Structure** | 8 per-chapter copy-paste clips (Chapters 00–07) + 1 continuous single-take block |

---

## Recommended ElevenLabs Settings

| Setting | Recommended Value | Notes |
| :--- | :--- | :--- |
| **Model** | **Eleven Multilingual v2** *(best vocal polish)* or **Eleven Turbo / Flash v2.5** *(fast iteration)* | Both support `<break time="..." />` SSML pause tags reliably. |
| **Stability** | **45% – 55%** | Keeps technical narration steady without sounding robotic. |
| **Similarity** | **75%** | Preserves natural voice clarity across all 8 clips. |
| **Style** | **15% – 25%** | Adds subtle presenter emphasis on headline metrics. |
| **Speed** | **1.00x – 1.05x** | Matches the exact `3:53` chapter pacing of `MemoryMesh_SNH26_Demo.mp4`. |

> **SSML Pause Tag Note:** The blocks below use `<break time="0.4s" />` through `<break time="1.0s" />` tags at key visual beats (for example, `<break time="0.5s" />` before major transitions). If you generate in **ElevenLabs v3** or another **non-SSML mode**, strip all `<break ... />` tags before generating — the commas, colons, and periods are already structured to pace the delivery naturally.

### Pronunciation Normalizations Applied

Every copy-paste block below is pre-normalized for natural ElevenLabs pronunciation with zero markdown or raw symbols:

- `DeBERTa-v3` -> `DeBerta v3` · `NLI` -> `N-L-I` · `CI/CD` -> `C-I-C-D` · `ATMS` -> `A-T-M-S`
- `FAISS` -> `Fays` · `BM25` -> `B-M twenty-five` · `Jøsang` -> `Yoh-sang` · `p50` -> `median`
- `server-a` -> `server A` · `billing-worker` -> `billing worker` · `invoice-cron` -> `invoice cron` · `payments-api` -> `payments A-P-I`
- `1200 req/s` -> `twelve hundred requests per second` · `Python 3.12` -> `Python three point twelve`
- **Bonus Spoken Forms (if customizing):** `SQLite WAL` -> `Sequel-Lite wall` · `SNH-AI-03` -> `S-N-H, A-I, zero three` · `<= 3.11` -> `three point eleven or lower` · `./start.sh` -> `start dot S-H`

---

## Per-Chapter Copy-Paste Blocks (Synced to `MemoryMesh_SNH26_Demo.mp4`)

Generate these 8 clips individually for effortless chapter-by-chapter alignment in your video editor.

### Chapter 00 — Title Slate (Intro)
- **Timestamp:** `0:00 – 0:08` | **Target Duration:** `7.8s`

```text
Welcome to MemoryMesh, <break time="0.4s" /> a conflict-aware, bi-temporal AI memory engine built for the Specto-V National Hackathon AI Track.
```

---

### Chapter 01 — Hook: Naive Vector RAG vs MemoryMesh Arena
- **Timestamp:** `0:08 – 0:40` | **Target Duration:** `32.3s`

```text
Ask a standard RAG agent a simple production question: <break time="0.4s" /> what Python version is running on server A right now? <break time="0.7s" /> On the left, Naive Vector RAG retrieves every semantically similar chunk, including stale deployments from November first, and even an unverified intern Slack rumor claiming a rollback to three point ten, <break time="0.4s" /> causing a 96.6 percent stale hallucination rate in our benchmark. <break time="0.7s" /> On the right, MemoryMesh answers cleanly: Python three point twelve, verified by the C-I-C-D Deploy Hook, while explicitly surfacing the superseded versions and quarantined rumor it filtered out.
```

---

### Chapter 02 — Overview & Zero-Wrapper Architecture
- **Timestamp:** `0:40 – 1:12` | **Target Duration:** `31.9s`

```text
Most AI memory tools are fragile prompt wrappers that burn thousands of L-L-M tokens asking a model to emit add, update, or delete. <break time="0.6s" /> MemoryMesh replaces that with a deterministic, local-first core running on Apple Silicon M-P-S. <break time="0.5s" /> Incoming claims pass through a four-stage entity canonicalizer, hybrid Fays plus B-M twenty-five retrieval, and a local bidirectional DeBerta v3 N-L-I model that detects contradictions in 49 milliseconds at zero L-L-M tokens, <break time="0.4s" /> governed by Hansson Belief Revision rules, Yoh-sang Subjective Logic, and an A-T-M-S cascade engine.
```

---

### Chapter 03 — Live Supersession, 2-Hop Cascade & Rumor Quarantine
- **Timestamp:** `1:12 – 1:54` | **Target Duration:** `42.4s`

```text
Let's watch the engine live on the Memory Graph. <break time="0.5s" /> Starting from Python three point eleven on server A, we trigger preset P-4: C-I-C-D upgrades production to Python three point twelve. <break time="0.4s" /> In the left pipeline trace, local DeBerta v3 flags the contradiction at zero L-L-M tokens, Hansson Rule R-6 non-destructively supersedes three point eleven, and our bounded B-F-S cascade engine propagates a two-hop impact warning to billing worker and downstream invoice cron. <break time="0.7s" /> Next, preset P-5 injects an unverified intern Slack rumor claiming a rollback to three point ten. <break time="0.4s" /> Because its Beta trust prior is 0.25 against C-I-C-D's 0.95, Hansson Rule R-4 quarantines the rumor for auditability without ever touching production truth.
```

---

### Chapter 04 — Context Coexistence & Live HITL Conflict Resolution
- **Timestamp:** `1:54 – 2:26` | **Target Duration:** `31.8s`

```text
MemoryMesh is also context-scoped: server A runs Python three point twelve in production and three point twelve R-C in staging with zero false conflicts. <break time="0.6s" /> But when two equal-authority Staff S-R-Es disagree on payments A-P-I rate limits, twelve hundred versus eight hundred requests per second, <break time="0.5s" /> MemoryMesh refuses to silently guess. <break time="0.5s" /> Clicking the crimson conflicted edge opens the Audit Drawer with full provenance, Subjective Logic belief, disbelief, and uncertainty bars, and a live human-in-the-loop resolver. <break time="0.4s" /> One click accepts Claim B and resolves the conflict live to emerald active.
```

---

### Chapter 05 — Bi-Temporal Event vs Ingestion Time-Scrubber
- **Timestamp:** `2:26 – 3:01` | **Target Duration:** `34.5s`

```text
Running preset P-6 clears the cascade once billing worker upgrades its S-D-K, and ingests a delayed October twenty-eighth audit log on November eighteenth. <break time="0.5s" /> Because MemoryMesh is bi-temporal, separating Event Time T from Ingestion Time T prime, <break time="0.4s" /> that late log backfills historically without overwriting Python three point twelve. <break time="0.6s" /> Scrubbing Event Time back to November tenth reconstructs the exact graph during Incident four oh two, when Python three point eleven was active. <break time="0.5s" /> Toggling to Ingestion Time shows what the system knew on any date, and the Arena's time-travel query answers Python three point eleven with 100 percent precision.
```

---

### Chapter 06 — Verified Benchmarks, Webhooks & AI Track Checklist
- **Timestamp:** `3:01 – 3:43` | **Target Duration:** `42.1s`

```text
Finally, on the Benchmarks tab, every metric comes from our reproducible 54-case evaluation suite, MeshBench thirty-six plus all 18 Specto Cloud events, tested apples-to-apples against Naive Vector RAG. <break time="0.6s" /> MemoryMesh achieves 100 percent current-state and time-travel accuracy, drops stale hallucinations from 96.6 percent to zero, <break time="0.4s" /> and hits 100 percent across rumor rejection, context coexistence, and cascade recall. <break time="0.7s" /> Below, our live Specto-V AI Track telemetry records 54,250 L-L-M tokens saved, a 75.8 percent reduction, with 49 millisecond median N-L-I latency, live GitHub and PagerDuty webhook ingestion, and one-click Markdown audit export.
```

---

### Chapter 07 — Outro: Auditable, Deterministic AI Memory
- **Timestamp:** `3:43 – 3:53` | **Target Duration:** `10.0s`

```text
MemoryMesh turns brittle AI memory into an auditable, deterministic knowledge engine, <break time="0.4s" /> launching with a single start script from our public GitHub repository. <break time="0.5s" /> Thank you for watching!
```

---

## Full Continuous Single-Take Script (`0:00 – 3:53` · `232.87s`)

Paste this entire block into ElevenLabs for a single continuous voiceover track with `1.0s` transitions between chapters.

```text
Welcome to MemoryMesh, <break time="0.4s" /> a conflict-aware, bi-temporal AI memory engine built for the Specto-V National Hackathon AI Track. <break time="1.0s" />
Ask a standard RAG agent a simple production question: <break time="0.4s" /> what Python version is running on server A right now? <break time="0.7s" /> On the left, Naive Vector RAG retrieves every semantically similar chunk, including stale deployments from November first, and even an unverified intern Slack rumor claiming a rollback to three point ten, <break time="0.4s" /> causing a 96.6 percent stale hallucination rate in our benchmark. <break time="0.7s" /> On the right, MemoryMesh answers cleanly: Python three point twelve, verified by the C-I-C-D Deploy Hook, while explicitly surfacing the superseded versions and quarantined rumor it filtered out. <break time="1.0s" />
Most AI memory tools are fragile prompt wrappers that burn thousands of L-L-M tokens asking a model to emit add, update, or delete. <break time="0.6s" /> MemoryMesh replaces that with a deterministic, local-first core running on Apple Silicon M-P-S. <break time="0.5s" /> Incoming claims pass through a four-stage entity canonicalizer, hybrid Fays plus B-M twenty-five retrieval, and a local bidirectional DeBerta v3 N-L-I model that detects contradictions in 49 milliseconds at zero L-L-M tokens, <break time="0.4s" /> governed by Hansson Belief Revision rules, Yoh-sang Subjective Logic, and an A-T-M-S cascade engine. <break time="1.0s" />
Let's watch the engine live on the Memory Graph. <break time="0.5s" /> Starting from Python three point eleven on server A, we trigger preset P-4: C-I-C-D upgrades production to Python three point twelve. <break time="0.4s" /> In the left pipeline trace, local DeBerta v3 flags the contradiction at zero L-L-M tokens, Hansson Rule R-6 non-destructively supersedes three point eleven, and our bounded B-F-S cascade engine propagates a two-hop impact warning to billing worker and downstream invoice cron. <break time="0.7s" /> Next, preset P-5 injects an unverified intern Slack rumor claiming a rollback to three point ten. <break time="0.4s" /> Because its Beta trust prior is 0.25 against C-I-C-D's 0.95, Hansson Rule R-4 quarantines the rumor for auditability without ever touching production truth. <break time="1.0s" />
MemoryMesh is also context-scoped: server A runs Python three point twelve in production and three point twelve R-C in staging with zero false conflicts. <break time="0.6s" /> But when two equal-authority Staff S-R-Es disagree on payments A-P-I rate limits, twelve hundred versus eight hundred requests per second, <break time="0.5s" /> MemoryMesh refuses to silently guess. <break time="0.5s" /> Clicking the crimson conflicted edge opens the Audit Drawer with full provenance, Subjective Logic belief, disbelief, and uncertainty bars, and a live human-in-the-loop resolver. <break time="0.4s" /> One click accepts Claim B and resolves the conflict live to emerald active. <break time="1.0s" />
Running preset P-6 clears the cascade once billing worker upgrades its S-D-K, and ingests a delayed October twenty-eighth audit log on November eighteenth. <break time="0.5s" /> Because MemoryMesh is bi-temporal, separating Event Time T from Ingestion Time T prime, <break time="0.4s" /> that late log backfills historically without overwriting Python three point twelve. <break time="0.6s" /> Scrubbing Event Time back to November tenth reconstructs the exact graph during Incident four oh two, when Python three point eleven was active. <break time="0.5s" /> Toggling to Ingestion Time shows what the system knew on any date, and the Arena's time-travel query answers Python three point eleven with 100 percent precision. <break time="1.0s" />
Finally, on the Benchmarks tab, every metric comes from our reproducible 54-case evaluation suite, MeshBench thirty-six plus all 18 Specto Cloud events, tested apples-to-apples against Naive Vector RAG. <break time="0.6s" /> MemoryMesh achieves 100 percent current-state and time-travel accuracy, drops stale hallucinations from 96.6 percent to zero, <break time="0.4s" /> and hits 100 percent across rumor rejection, context coexistence, and cascade recall. <break time="0.7s" /> Below, our live Specto-V AI Track telemetry records 54,250 L-L-M tokens saved, a 75.8 percent reduction, with 49 millisecond median N-L-I latency, live GitHub and PagerDuty webhook ingestion, and one-click Markdown audit export. <break time="1.0s" />
MemoryMesh turns brittle AI memory into an auditable, deterministic knowledge engine, <break time="0.4s" /> launching with a single start script from our public GitHub repository. <break time="0.5s" /> Thank you for watching!
```
