# CXSAMAA — v5 Migration Plan

**Source of truth for the target design:** `samaa-architecture-v5.excalidraw` (Downloads)
**Decisions:** `plan/02-decision-log.md` (D18–D22)
**Branch:** `feat/v5-langgraph-migration`
**Created:** 2026-12-02

Order is fixed: backend first, then clients. The Rust admin and the mobile app only consume API endpoints, so those endpoints must exist first.

---

## Target (from the diagram, as decided)

| Area | Target | Decision |
|---|---|---|
| Audio storage | Cloudflare R2 (existing abstraction) | D18 |
| Orchestration | LangGraph + Postgres checkpointer, `thread_id = recording_id` | D19 |
| Run trigger | Manual from admin now; cron later; R2 event trigger deferred | D20 |
| Admin client | `apps/admin` Tauri (Rust) app over FastAPI | D21 |
| Voiceprints | Enroll from mobile, control from admin, matching never blocks | D22 |
| Mobile | Framework TBD (recommend Expo / React Native, reuse `packages/shared`) | open |
| Hierarchy | brand / area / branch / store / salesperson | open — see Phase 3 |

---

## Phase 1 — LangGraph orchestration (backend, do not break prod)

**Goal:** replace the hand-written stage chain with a LangGraph graph. Stage bodies are not rewritten.

Constraints found while reading the code:

1. **Runtime model.** Prod dispatches one Cloud Task per stage to the Cloud Run worker (`workers/worker_service.py`, `/stage/*` routes). Celery is used only in dev. Decision needed and recorded here:
   - **Chosen:** keep one Cloud Task per stage. Each task calls the graph with `thread_id = recording_id` and runs exactly one node, using `interrupt_after` on every node so the checkpoint is written after each stage. The task then enqueues the next stage. This preserves existing retry and OIDC behaviour and gives durable checkpoints.
   - Rejected for now: one long-running Cloud Run request per recording. Cloud Run request timeouts are too short for multi-hour batches.
2. **Stage order vs. diagram.** `STAGES` in `workers/pipeline.py` runs `diarization` (index 2) *before* `turns` and `extract-audio` (stitch). The diagram rule says "diarize after stitching, never per chunk". `workers/diarization.py` currently fans out per chunk (`needs_chunking` manifest) and reconciles speakers across chunks. **Not changed in Phase 1.** Changing this alters pipeline output, so it needs user confirmation before reordering.
3. **Dead route.** `STAGE_PATH_TO_INDEX` in `worker_service.py` lists `/stage/extract-audio` but the route is registered as `/stage/stitch`. Fix when the graph replaces this file.
4. **Existing bugs to fix while touching this code:**
   - `worker_service.py` verifies Cloud Tasks OIDC tokens with `google.oauth2.id_token.verify_firebase_token`. That is a Firebase verifier and is wrong for Google OIDC. Replace with `verify_oauth2_token` or `id_token.verify_oidc_token`, and check the audience.
   - `apps/api/Dockerfile.worker` uses `python:3.11-slim`, but `pyproject.toml` requires `>=3.12`. Align them.
   - `CLOUD_TASKS_AUDIENCE` is a placeholder URL.

**Deliverables**
- `apps/api/src/orchestration/graph.py`: `StateGraph` with the nine stage nodes (wrappers around the existing functions), conditional entry edge from a start stage, control check between nodes (pause / cancel).
- `langgraph`, `langgraph-checkpoint-postgres` added to `pyproject.toml` and `uv.lock`.
- `pipeline_state` JSONB still written by each node, so the web stepper and ops page keep working.
- `enqueue_first_stage` and `run_stage` keep their signatures; `recordings.py` callers unchanged.

**Tests (mock the stage functions):**
- full run visits all active stages in order
- resume after a simulated crash skips completed nodes
- rerun from a middle stage starts there and keeps earlier results
- pause and cancel halt between nodes

**Done when:** tests pass, the stepper still renders from `pipeline_state`, and a dev Celery run still completes end-to-end.

---

## Phase 2 — Admin API (contract for the Rust app)

Endpoints under `/api/v1/admin/` (RBAC: SUPER_ADMIN, BRAND_ADMIN, OPERATOR):

- `GET  /admin/raw-objects` — list `raw/` objects in R2 with key, ETag, size, and whether a recording already exists for that key/ETag (D20: manual, no polling loop)
- `POST /admin/runs` — start a run for selected objects (manual trigger)
- `POST /admin/runs/{id}/pause | resume | cancel`
- `POST /admin/runs/{id}/rerun-from/{stage}`
- `GET  /admin/review-queue`, `POST /admin/review-queue/{id}/resolve`
- `GET/PUT /admin/config` — thresholds, per-store mic thresholds
- `GET  /admin/audit-log`
- Later: `PUT /admin/schedule` (cron) and a scheduler-called `POST /admin/schedule/tick`

Requirements:
- OpenAPI output must be clean (operation IDs, typed schemas). Tauri client will be generated from it.
- Build manual start-run first; schedule after manual runs work.

---

## Phase 3 — Voiceprint enrollment and consent

- Alembic migration: `voiceprint_consent` (employee, store, status, consented_at, withdrawn_at, audit).
- Mobile → `POST /enrollment/upload-url` (R2 presigned PUT into `enrollment/`), then `POST /enrollment/complete`.
- Admin: approve, reject, withdraw. Withdrawal deletes the voiceprint and its samples.
- Matching outcomes: EMP_ID, Customer, REVIEW. REVIEW goes to the review queue and never blocks the pipeline.
- Customer tracking: link visits by CRM / loyalty ID or phone, never customer voiceprints (biometric consent risk; per diagram).
- Check `ai/voiceprint.py` for the ECAPA model. Confirm the model before changing it.

**Hierarchy (open):** read `services/hierarchy.py` and `models/user.py` first. Area and branch levels are a schema change. Do not start until they are read and the user confirms.

---

## Phase 4 — `apps/admin` (Tauri)

- Toolchain: `cargo` present at `~/.cargo/bin`. Verify `cargo tauri --version` before scaffolding; install `tauri-cli` if missing.
- Thin client over Phase 2 endpoints. Local config only (API base URL, token in OS keychain).
- Screens: raw objects + start run, runs (status, pause/resume/cancel/rerun), review queue, config, audit log.

---

## Phase 5 — Mobile app

- No mobile code exists in the repo. Framework is the user's decision (recommended: Expo / React Native, reusing `packages/shared` TS types).
- Scope: login + consent, guided voice samples (enrollment), resumable upload to R2, status.

---

## Open questions (user)

1. Mobile framework: Expo (React Native) recommended, or native?
2. Diarization order: move diarization after stitching and off per-chunk, as the diagram says? This changes pipeline output.
3. Area and branch roles: needed now, or later?
4. ECAPA: which model/source is the voiceprint encoder today, and is it the model in the diagram?

---

## Progress log

- 2026-12-02: branch `feat/v5-langgraph-migration` created; D18–D22 recorded; this plan written.
- 2026-12-02: Phase 1 partial. Added `langgraph` and `langgraph-checkpoint-postgres` (uv.lock: existing packages also bumped, review before merge). New `apps/api/src/orchestration/graph.py` (graph builder, one-node-per-call runner, pause/cancel/resume, rerun-from). `apps/api/tests/test_orchestration_graph.py`: 10 passing, ruff clean. **Not yet wired into production**: `workers/pipeline.py::run_stage` still runs the old chain; the Postgres checkpointer and the `worker_service.py` changes are still to do. Open items: OIDC verifier bug, Dockerfile.worker Python 3.11 vs 3.12, diarization order (needs user answer).
- 2026-12-02: Decisions answered and recorded D23–D29 (Expo; diarize after stitching; all components admin-selectable via provider registry; Python stitching; open-source-only defaults; Handy not embedded). New `apps/api/src/pipeline_config/` (provider registry + `PipelineSettings` validation, rejects unknown and hosted-closed providers unless allowed). `tests/test_pipeline_config.py`: passing. Still to do: persist `PipelineSettings` in DB (Alembic), admin endpoints for it, provider implementations behind each registry key, the diarize-after-stitch rewrite of `run_stage`, Expo app.
- 2026-12-02: Settings persistence done. `pipeline_settings` (versioned, one active row) and `admin_audit_log` migration `h8i9j0k1l2m3`, seeded with what the code runs today. Verified upgrade, seed, downgrade and re-upgrade on a local Postgres 16 (stub `users` table; pgvector not installed locally, so the full migration chain was not run). `Provider.implemented` added; validator rejects unimplemented providers. `diarize_after_stitching` removed (stage order is fixed in the graph).
- 2026-12-02: Admin settings API: `GET /api/v1/admin/pipeline/catalog`, `GET|PUT /settings`, `GET /settings/history`. Roles: SUPER_ADMIN and OPERATOR. Tested.
- 2026-12-02: LangGraph wired behind `settings.orchestrator` (default `legacy`). `workers/langgraph_runner.py` runs one node per task with `expected_stage` (stale and duplicate tasks dropped), snapshots the settings version, and uses the Postgres checkpointer (`orchestration/checkpointer.py`, psycopg 3). Integration test runs on a real Postgres when `TEST_CHECKPOINT_DB_URL` is set.
- 2026-12-02: Worker fixes: `/stage/extract-audio` route (was `/stage/stitch`, so Cloud Tasks got 404), OIDC verifier now `verify_oauth2_token` with audience `WORKER_URL`, `Dockerfile.worker` on Python 3.12.
- Baseline: full suite has 26 failures on `main` too (segmenter, pipeline_health, pipeline_integration, api_routes, workers). Same 26 on this branch; no new failures. 356 pass.
- NOT done: Phase 2 run control (raw object list, start/pause/resume/cancel/rerun endpoints); provider implementations (only the registry and the Deepgram/NIM/pyannote/Riva code that already exists); D24 diarize-after-stitch reorder (needs `segmentation.py` inputs read first); Tauri app; Expo app; GPU worker (D32).
- 2026-12-02: Phase 2 run control done. `GET /api/v1/admin/runs/raw-objects` lists storage keys with the recording that uses each key (`list_objects_sync` on R2 and local storage). `POST /api/v1/admin/runs` starts recordings. `pause`, `resume`, `cancel`, `rerun-from/{stage}` and `GET /{id}` act on the LangGraph checkpoint and return 409 unless `orchestrator=langgraph`. Stage tasks now carry `force_rerun` end to end (dev Celery, Cloud Tasks body, worker route).
- Graph change: routing no longer ends the run on pause or cancel. The runner checks the flag before each node. Ending on the flag moved the checkpoint to END and lost the run's place. Covered by a restart test on Postgres.
- Known gap: raw objects are matched to recordings by `file_url` only. ETag is not stored, so a re-uploaded object with the same key is not detected as new. Needs a `source_etag` column (next migration).
- Tests: 375 pass; the same 26 pre-existing failures as `main`. Postgres integration tests pass against a local Postgres 16 (`TEST_CHECKPOINT_DB_URL`).
- Still not done: D24 reorder (read `segmentation.py` inputs first); first open-source provider (faster-whisper needs model download and a benchmark on Samaa audio); Tauri app; Expo app; GPU worker (D32).
- 2026-12-02: STT provider 1 of N: faster-whisper (`src/ai/stt_faster_whisper.py`), implemented and marked in the registry. Admin settings: `stt_provider`, `stt_model`, `stt_device`, `stt_compute_type`, `stt_language`. `ai/stt.py` reads the active settings (not env) for the primary provider; the fallback still comes from env (`STT_FALLBACK_PROVIDER`). Tests: unit tests always run; a real-model test (macOS `say` + ffmpeg speech, `tiny` model) runs with `RUN_STT_INTEGRATION=1` and passes.
- Gaps: the STT dispatcher reads the active settings on each call, not the version pinned to the run (D31 says pin). Fallback is not yet admin-controlled. Production still seeds Deepgram; switching to faster-whisper is an admin PUT and waits on the GPU worker decision (D32).
- Suite: 378 pass; the same 26 pre-existing failures as `main`.
- 2026-12-02: M0 done and pushed (three commits): seed from environment (`env_seed.py`, unknown values fail the migration); settings version pinned per run (`pin_settings_version_sync`, cached `get_settings_by_version_sync`, used by both orchestrators and transcription); checkpointer uses `psycopg_pool` (thread-safety test on Postgres). Suite: 26 failures, same as `main`.
- Commits pushed to origin/feat/v5-langgraph-migration: deps, settings, orchestration, run control, STT, docs, M0a, M0b, M0c.
- NOT started: M1 (audit-log endpoint, source_etag, review queue, store thresholds, cron tick, enrollment admin), M2 (enrollment backend), M3 (providers: LLM, diarization, voiceprint, DeepFilterNet), M4 (D24 reorder with stage names in task payloads), M5 (Tauri `apps/admin`), M6 (Expo `apps/mobile`), M7 (GPU worker).
- M1 done (2026-12-02): `GET /admin/audit-log`; `source_etag` on recordings (set at upload confirmation, raw listing shows `is_new` for re-uploads); upload keys moved to `raw/` (diagram S3 layout; objects uploaded before this change stay under `recordings/`); review queue (`review_items`, list and resolve; `open_review_item_sync` for workers, never blocks the pipeline); per-store mic thresholds (`stores.audio_thresholds`); cron schedule (`pipeline_schedules`, croniter, UTC) and `POST /admin/schedule/tick` guarded by `SCHEDULE_TICK_TOKEN` (503 if unset). Migration i9j0k1l2m3n4 verified upgrade, downgrade, upgrade on local Postgres with stub tables. Suite: 26 failures, same as baseline.
- M2 done (backend): consent table (`voiceprint_consents`, append-only; current state = newest row), `users.salesperson_id` links mobile users to their salesperson. Endpoints: `POST /enrollment/consent`, `POST /enrollment/withdraw` (deletes voiceprints and sample audio), `POST /enrollment/upload-url` (presigned PUT into `enrollment/<salesperson>/`, needs granted consent), `POST /enrollment/complete` (202, queues Celery `enroll_voiceprint`), `GET /enrollment/status/{id}`, admin consents, voiceprint list, reject and delete. Matching: `decide_outcome` gives EMP_ID, CUSTOMER or REVIEW; REVIEW goes to the review queue and never raises. Migration j0k1l2m3n4o5 verified upgrade, downgrade, upgrade. Not verified: a real pyannote or resemblyzer embedding (tests mock the extractor); the mobile link (`users.salesperson_id`) has no admin endpoint yet; matching is not yet called from a pipeline stage.
- M3 (LLM) done: `src/ai/llm_openai_compatible.py` (OpenAI-compatible `/chat/completions`, admin-set base URL and model, JSON mode, errors as `LLMError`). Tested with `httpx.MockTransport`. Registry `openai_compatible_open_weights` is implemented. Settings `llm_base_url` and `llm_model` are validated, so `allow_hosted_closed_providers=False` is possible with an open-weight LLM. GAP: `nvidia_client.chat_completion` (used by analyzer, scorer and segmenter) still reads the LLM from environment variables, so pipeline stages do not yet call the admin-chosen LLM. Needs wiring to the pinned run settings.
- M7 written (unverified on GPU): `apps/api/Dockerfile.gpu` (CUDA 12.4 base, uv sync with ml extra, Celery solo pool). `src/workers/gpu_warmup.py` loads the configured models once per worker process (`worker_process_init`), tested with fakes. Not deployed; no GPU here, so the CUDA image and real model load are unverified.
- M4 done (LangGraph order only): graph order is segmentation, extract-audio (stitch), diarization, turns, roles, analyze, scoring (`GRAPH_ORDER`, D24). Hand-off between stages is by stage name: task payloads carry `stage_name`, the worker rejects a mismatched name, and the LangGraph worker dispatches by name. Legacy chain keeps its order and index dispatch until cutover. LIMIT: diarization still runs over the whole recording, not per interaction. Per-interaction diarization needs the diarizer changed to take a conversation's audio, and that cannot be verified without the gated pyannote weights.
- M5 done (`apps/admin`): Vite, React, TypeScript; types generated from FastAPI's OpenAPI (`apps/api/openapi.json` -> `src/api/schema.d.ts`). Screens: raw uploads and start, run control (pause, resume, cancel, rerun), settings with catalog and GPU guidance, review queue, schedule, audit log. Verified: `tsc --noEmit`, `vite build`, and `cargo check` on `src-tauri`. NOT verified: a screenshot (the Chrome DevTools tool fails to load in this environment, a module error in the tool itself); the Tauri window opening; the UI against a running API.
- M6 done (`apps/mobile`, Expo SDK 52): consent, withdrawal, status, guided recording of 5 samples of 6 seconds (16 kHz mono WAV), resumable chunked upload to presigned URLs with retry (client errors are not retried), and submit. Verified: `tsc --noEmit`, 13 Jest tests (chunking, resumable upload, retry rules, enrollment flow, base64). NOT verified: recording and upload on a real phone (expo-av and expo-file-system are device APIs); the app running against the API. The mobile app is a standalone npm project (`--no-workspaces`) because the root workspace hoisting broke Jest's babel preset.
- M7 see above (unverified on GPU).
- M3 follow-up: LLM routing done. `src/ai/llm_context.py` sets the recording context in each stage (legacy `run_stage` and the LangGraph runner); `nvidia_client.chat_completion` uses the admin-chosen open-weight server when the recording's pinned settings say so; hosted clients are unchanged. Tested without network. LIMITS: context is a contextvar, so LLM calls made inside a thread pool fall back to the default client; each LLM call reads the pinned version from the database (cached settings, one query).
- M3 status: diarization (`pyannote_community_1`) and voiceprint (`pyannote_embedding`) code exists (`ai/pyannote_diarizer.py`, `ai/voiceprint.py`). Not verified here: they need torch and gated Hugging Face weights. DeepFilterNet is blocked by a numpy conflict (D37).
- DeepFilterNet done (D38): `apps/denoiser` (own uv project, numpy<2), `denoise.py`; `src/ai/denoise.py` runs it as a subprocess; preprocessing calls it before VAD when the pinned settings choose `deepfilternet3`. Verified: real run on synthesized speech (gated test, `RUN_DENOISE_INTEGRATION=1`) and wrapper/stage tests. Provider marked implemented.
- STILL OPEN: per-interaction diarization. Stitching already writes one audio file per conversation (`preprocessed/<id>/conversations/...`, `conversation.audio_url`). The remaining work is to diarize each clip, map the speaker labels back to the transcript with each conversation's time offset, and test it with a fake diarizer; the real pyannote run needs the gated weights.

