# CXSAMAA — Decision Log

**Purpose:** Quick reference for all architectural and technical decisions made during planning.  
**Last Updated:** 2026-06-09  

---

## Decisions

| # | Decision | Choice | Alternatives Considered | Rationale |
|---|---|---|---|---|
| D1 | Starting approach | Full architecture design first, then implement | Start with backend or AI first | System is large, upfront design prevents rework |
| D2 | Repository structure | Monorepo (Turborepo) | Separate repos, hybrid | Shared types between API and frontend, single PR workflow |
| D3 | Backend framework | FastAPI (Python) | NestJS (TypeScript) | AI/ML ecosystem native, better for data pipeline work |
| D4 | ORM | SQLAlchemy 2.0 + Alembic | Prisma (TypeScript-only) | Best Python ORM, async support, mature migration tool |
| D5 | Job queue | Celery + Redis | BullMQ (Node.js), ARQ | Battle-tested for heavy multi-stage pipelines |
| D6 | AI runtime | NVIDIA hosted APIs (NIM) | Self-hosted GPU, alternative LLM APIs | No GPU infra needed for MVP, pay-per-use |
| D7 | File storage | Local FS + storage abstraction | AWS S3, Cloudflare R2 | Fast local dev, abstraction allows swap to S3/R2 later |
| D8 | Deployment | Deferred (Docker-based local dev first) | Multi-service cloud, single provider | Focus on building first, decide deployment later |
| D9 | Frontend framework | Next.js 15 + TypeScript | — (per PRD) | SSR, App Router, great DX |
| D10 | UI components | shadcn/ui + Tailwind CSS | — (per PRD) | Modern, accessible, customizable |
| D11 | State management | Zustand + TanStack Query | Redux Toolkit | Lightweight client state, powerful server state caching |
| D12 | Architecture pattern | FastAPI monolith with Celery workers | API + separate worker service, Python + Node split | Simplest for MVP, can split workers later |
| D13 | Documentation | Plan stored in `plan/` folder as .md files | — | User requested persistent context for future sessions |
| D14 | Future model training | NeMo Framework (train) → Riva (deploy) | Self-hosted GPU from day 1, stay on NIM forever | Train custom ASR/diarization on retail audio for better Arabic/Hindi accuracy and cost control at scale |
| D15 | Training approach | SSL pre-train → fine-tune from Parakeet/Canary weights | Train from scratch | Transfer learning is faster, cheaper, and produces better results |
| D16 | Deployment path (future) | Riva (self-hosted GPU) or Triton Inference Server | Stay on NIM API, custom Docker | Riva is NVIDIA's production-grade speech AI server, optimized for streaming + batch |
| D17 | Quick win (pre-Sprint 7) | LM fusion with retail n-gram model | Full ASR retraining | Can improve retail vocabulary accuracy without retraining the full model |
| D18 | Audio file storage (production) | Cloudflare R2 (S3-compatible, via existing storage abstraction, `STORAGE_BACKEND=r2`) | AWS S3 (as shown in architecture diagram `samaa-architecture-v5`) | Decided by user 2026-12-02. Already implemented in `apps/api/src/config.py`. Supersedes the "S3/R2 later" note in D7 |
| D19 | Pipeline orchestration | LangGraph with Postgres checkpointer (`thread_id = recording_id`). Replaces the custom stage orchestrator in `workers/pipeline.py` and the state machine in `services/pipeline_state.py` (JSONB `pipeline_state` kept as a read model for the web/ops UI) | Keep custom orchestrator (current); Celery chains only | User chose LangGraph as standard practice (2026-12-02). Supersedes D5 (Celery as orchestrator) and D12 (monolith with worker split is kept for API, orchestration moves to LangGraph) |
| D20 | Run triggering | Runs are started manually from the admin app for now. Cron is a stored schedule plus one endpoint that a scheduler calls, added after manual runs work. The R2 event trigger (new `raw/` object → run) is deferred | Automatic S3/R2 event trigger now; polling loop by ETag (rejected in diagram review) | User decision 2026-12-02: "the s3 trigger lets do it later, admin manually does it from the rust app" |
| D21 | Admin client | Separate Rust desktop app `apps/admin` built with Tauri. It is a thin client over the FastAPI admin endpoints, not a second backend. No admin logic in Rust beyond UI and local config | Keep admin inside the Next.js web app (ops module) | User decision 2026-12-02. Rust toolchain present (`cargo` 1.x at `~/.cargo/bin`) |
| D22 | Voiceprint enrollment | Enrollment happens in the mobile app (uploads to `enrollment/` in R2, then calls the API). Admin controls consent, approval, and deletion. Matching outcomes: EMP_ID / Customer / REVIEW; REVIEW never blocks the pipeline | Enrollment from web or admin only | User decision 2026-12-02: "voiceprint from mobile as well as control from admin" |
| D33 | First open-source STT provider | faster-whisper (MIT), local, CPU int8 by default. Admin selects the provider and model (`stt_model`: tiny, base, small, medium, large-v3), device, compute type and language. Like Handy, it runs the Whisper model on the machine, not on a hosted API. Handy itself is not embedded (D29) | Hosted Deepgram as default (current seed) | User decision 2026-12-02: STT controlled from the admin panel, open source only. PyAV pinned to `>=13.1,<14` because faster-whisper 1.2.1 breaks on PyAV 14+ (`metadata_errors`) |
| D34 | Apple M2 as the development machine | MLX Whisper (MIT) runs STT on the M2 GPU through Metal. faster-whisper stays on CPU because CTranslate2 has no Metal backend. Torch models (pyannote) should use MPS. The admin catalog shows, per provider and per model size, whether an accelerator is none, optional, recommended or required | faster-whisper on CPU only | User: "I have a Mac M2, use it accordingly". Measured: MLX `tiny` on the M2 GPU transcribed test speech; the real-model test asserts the default device is GPU |
| D35 | Voiceprint consent and enrollment | Consent is append-only and required before any sample upload. Withdrawal deletes voiceprints and sample audio. Samples live under enrollment/<salesperson>/ and can't be used for another person. REVIEW matches go to the review queue and never block a run | Enrollment without a recorded consent | Diagram rules ("written consent first", "delete on consent withdrawal", "REVIEW never blocks") |
| D36 | LangGraph stage order and hand-off | Graph order follows the diagram: segmentation before stitching, diarization after stitching, then turns and roles. Stages hand off by name (payload `stage_name`, validated by the worker). The legacy chain keeps its order and index dispatch until cutover | Index-based hand-off with a reordered graph (would send the wrong stage) | D24 and the stage-name requirement from the M4 review |
| D37 | Open-weight LLM routing, and the denoiser blocker | LLM calls follow each recording's pinned settings: the stage runner sets a context, and the shared client routes to the admin-chosen open-weight server. DeepFilterNet is NOT added: it needs numpy below 2.0, while the ML extra needs numpy 2.x, so the dependency set cannot resolve. `deepfilternet3` stays not implemented until the numpy conflict is resolved | Route by editing each caller; add DeepFilterNet with a pinned older numpy in the ML extra | Blocker found while adding the provider; forcing it would break the ML extra |
| D38 | DeepFilterNet in its own environment | The denoiser lives in `apps/denoiser` (numpy<2, PyTorch, DeepFilterNet 0.5.6) and runs as a subprocess. The API never imports it, so the numpy conflict with the ML extra is avoided (supersedes the blocker in D37). Preprocessing denoises before VAD when the pinned settings choose `deepfilternet3`; a denoiser failure fails the stage | Pin numpy below 2 for the whole API (breaks the ML extra) | Keeps both stacks; verified with a real DeepFilterNet run on synthesized speech |
| D30 | Orchestrator switch | `settings.orchestrator` = `legacy` (default) or `langgraph`. Legacy stays in prod until the LangGraph path has run in production. The switch lives in `workers/pipeline.py::run_stage` | Hard cutover | Lets us roll back with a config change. Both paths keep `pipeline_state` and progress logging |
| D31 | Duplicate-task safety | Every stage task passes `expected_stage`. If the graph's next node differs, the task raises `StaleStageError` and is dropped with a 200 (no retry). The first stage with no checkpoint starts the run and snapshots the active settings version. A resumed run keeps the version it started with | Trust Cloud Tasks not to duplicate | Cloud Tasks is at-least-once. Without this, a retried first task restarts the whole chain and creates a second pipeline |
| D32 | Worker runtime for open-source models | Local models need a long-lived GPU worker that keeps weights loaded (the "models stay warm" rule in the diagram). Per-stage Cloud Run requests would cold-load on every stage. Open-source providers must not be enabled in prod until this worker exists | Per-stage Cloud Run with local models | Cold model loads on every stage would make local models slower than the hosted APIs they replace |
| D23 | Mobile framework | Expo (React Native) + TypeScript, reusing `packages/shared` types | Native iOS/Android | User decision 2026-12-02 |
| D24 | Diarization order | Diarize once per stitched interaction, after stitching. No per-chunk diarization, so no cross-chunk speaker reconciliation | Per-chunk diarization with reconciliation (current code) | User agreed 2026-12-02; matches diagram rule |
| D25 | Provider selection | Every pipeline component (STT, diarization, voiceprint, LLM, preprocessing, segmentation) is a named provider chosen from a registry. The active choice and its parameters are stored in the DB and edited from the admin app. Code defaults are only fallbacks | Hard-coded models in code | User decision 2026-12-02: "everything in pipeline is controlled from admin panel" |
| D26 | Stitching & slicing | Python: `soundfile` for seek-based slicing, `numpy` for concatenation. No Rust audio code | Rust stitcher inside `apps/admin` | Admin app stays a UI client (D21). Python stack already does audio; Rust would add a second build chain for no measured gain |
| D27 | Open-source policy | New defaults must be open source. Non-commercial weights are excluded (DiariZen, CC BY-NC). Hosted closed APIs (Deepgram, NVIDIA NIM) remain as selectable providers only if the admin enables them. Each model's weight license is checked on Hugging Face before it is enabled | Closed APIs as default (current code) | User decision 2026-12-02: "use open source only" |
| D28 | Default models (proposed, to benchmark on Samaa audio before lock-in) | Preprocessing: DeepFilterNet3 (denoise), Silero VAD v5 (VAD), ffmpeg loudnorm to -23 LUFS 16 kHz mono. Diarization: pyannote speaker-diarization-community-1 (MIT code). Voiceprint: 3D-Speaker ERes2NetV2 (Apache-2.0), with WeSpeaker ResNet293 as the alternative. STT: faster-whisper, with NVIDIA Parakeet as the alternative. Segmentation: pyannote segmentation-3.0 + multilingual sentence-transformers (topic shift) + mDeBERTa zero-shot (greeting/closing) + LLM tie-breaker. LLM: any open-weight model behind an OpenAI-compatible endpoint, via LiteLLM | ECAPA-TDNN (diagram), Deepgram/NIM (current) | Proposed in response to the user's model research. Final picks depend on benchmarks |
| D29 | Handy (`cjpais/Handy`) | Not embedded. It is a desktop dictation app, not a batch STT service. Use its underlying open models (whisper / parakeet) through the STT provider registry | Embed Handy directly | Handy is built for live desktop dictation. Batch recordings need a server STT provider |

---

## NVIDIA NeMo Ecosystem Reference

Researched 2026-06-09. Key findings for CXSAMAA:

### The 4-Layer Stack
```
Layer 4: RIVA — Self-hosted GPU inference server (deploy custom models)
Layer 3: NIM — Hosted API endpoints (what CXSAMAA uses NOW)
Layer 2: NeMo Framework — Python library to train/fine-tune models (Sprint 7)
Layer 1: PyTorch + CUDA + GPU hardware
```

### What CXSAMAA Uses NOW (NIM APIs)
- **Parakeet CTC 1.1B** → STT (`nvidia_stt_model`)
- **Streusand RNNT** → Speaker diarization (`nvidia_diarization_model`)
- **Llama 3.3 70B** → Analysis + scoring (`nvidia_llm_model`)

### What CXSAMAA Will Use LATER (Sprint 7)
- **NeMo Framework** → Train custom ASR + diarization on retail audio
- **Speech SSL** → Pre-train on unlabeled store audio
- **Speech Data Processor** → Batch dataset preparation
- **NeMo Forced Aligner** → Word-level alignments for training data
- **ASR Evaluator** → Benchmark custom vs. hosted models
- **Riva** → Deploy custom models (self-hosted GPU inference)

### Not Relevant to CXSAMAA
- LLM training (Megatron) — using Llama via API
- Multimodal models — audio-only
- TTS — don't generate speech
- Computer Vision — not relevant
- Canary model — European languages only, not Arabic/Hindi
- NeMo Microservices — only for massive scale deployment

### Key Feature: LM Fusion
NeMo supports fusing an n-gram language model with ASR at inference time.
Can train a small LM on retail terminology (product names, brand names) and
fuse with Parakeet to improve retail vocabulary accuracy WITHOUT full retraining.
Possible quick win before Sprint 7 full training pipeline.

### NeMo 2.0 Note
Major API changes from 1.0 → 2.0. New NeMo Run library. When starting
training, use 2.0 APIs.

---

## Document Index

| File | Purpose |
|---|---|
| `plan/00-architecture-design.md` | Complete system architecture, folder structure, DB schema, API design, AI pipeline, frontend design |
| `plan/01-implementation-plan.md` | Sprint-by-sprint implementation plan (Sprints 1-7) with detailed tasks |
| `plan/02-decision-log.md` | This file — all decisions, ecosystem reference, and document index |
| `docs/SAMAA_PRD.md` | Original Product Requirements Document |
