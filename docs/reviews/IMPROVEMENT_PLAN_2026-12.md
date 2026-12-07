# CXSAMAA Improvement Plan (December 2026)

**Reviewed commit:** `f0ff94b` (branch `feat/v5-langgraph-migration`)
**Overall score:** 4.5 / 10. Expected to reach about 7 once Phases 0 and 1 are done.

This plan comes from a full-repo review of the backend API, the AI pipeline, the web, admin and mobile apps, and CI/deploy. Items marked **✓ verified** were confirmed by re-reading the code. The rest are reviewer findings that look credible, so check each one before fixing it. Line numbers refer to `f0ff94b`.

---

## Scorecard

| Area | Score | Summary |
|---|---|---|
| Security & privacy | 3 | Every endpoint checks the user's role, but almost none check which brand the data belongs to. The JWT secret has a hard-coded default. Customer audio is committed to git. |
| Backend correctness | 6 | The migrations chain correctly and are safe on existing data. There are smaller issues with commit ordering and a nullable unique key. |
| Pipeline correctness | 3 | A run can stop after speech-to-text, status shows "completed" between stages, and chunk timestamps are wrong after a forced split. |
| Performance | 5 | ffmpeg streaming and model caching are good. Whole recordings are read into memory several times, and the GGUF model reloads for every chunk. |
| Architecture | 5.5 | Clean service/schema layering and a tidy LangGraph module. Two orchestrators coexist and retries are stacked three deep. |
| Frontend | 5 | Types are strict and typechecking passes. Each app has its own API client, error states are weak and mobile uploads are fragile. |
| Testing | 4 | Backend: 634 passed, 12 failed, 8 skipped. The documented `uv run pytest` command doesn't run. Only mobile has frontend tests. Web lint fails. |
| DevOps | 4 | Pushing to `main` deploys with no test or lint step. Build cache files are committed. |
| Docs | 7 | The README, architecture diagrams and pipeline diagrams are strong. |

---

## Phase 0: Stop the bleeding (security and privacy), about 2–3 days

These need fixing before any further customer use.

- [x] **P0-1. Make every data endpoint check the user's brand.** ✓ verified
  - Problem: handlers accept `_user` but never use it, so any account can read any brand's data by ID or by passing `brand_id`.
  - Affected:
    - `apps/api/src/api/v1/recordings.py:797-891`: `/{id}`, `/audio`, `/transcript`, `/speaker-role`
    - `apps/api/src/api/v1/conversations.py:26-110`
    - `apps/api/src/api/v1/analytics.py:22-50`
    - `apps/api/src/api/v1/search.py:14-32`
    - `apps/api/src/api/v1/brands.py:15-41`
  - Fix: add one shared access-check dependency (for example `scope_for(user)` returning the allowed brand and store IDs) and an `assert_can_access(user, recording)` helper. Apply them to every `{id}` route and every `brand_id`/`store_id` filter. Ignore client-supplied `brand_id` for users who aren't super admins.
  - Tests: one cross-tenant test per router, where user A requests brand B's resource and gets 404.

- [~] **P0-2. Close role-escalation paths.**
  - `services/user_admin.py:18-22`: brand admins must not be able to create OPERATOR or SUPER_ADMIN users.
  - `api/v1/enrollment.py:56-57`: `_authorize` must check that a brand admin's brand matches the salesperson's brand.
  - `api/v1/brands.py:23-28`: only SUPER_ADMIN can create brands.
  - Decide whether a manager should be able to grant *biometric* consent on someone else's behalf. Consent should normally come from the data subject.

- [x] **P0-3. Refuse to start in production with the default JWT secret.** ✓ verified
  - `apps/api/src/config.py:21`: add a validator that raises if `app_env != "development"` and `jwt_secret` is the default or shorter than 32 bytes.
  - Also default `app_debug` to `False`, because debug mode turns on SQL echo in `database.py:10`.

- [~] **P0-4. Remove customer audio from git.** ✓ verified
  - 16 files are tracked under `apps/api/uploads/` (mp3, m4a, wav).
  - Add `apps/api/uploads/` to `.gitignore` and run `git rm -r --cached apps/api/uploads`.
  - If these are real customer recordings, purge them from history with `git filter-repo` and have everyone re-clone.

- [x] **P0-5. Stop the LLM test endpoint from leaking the API key.**
  - `api/v1/pipeline_admin.py:210-256`: `/admin/pipeline/llm/test` sends the server's API key to any `base_url` an operator enters, which also allows SSRF.
  - Allow-list base URLs, or require the caller to supply their own key when the URL isn't the configured one.

- [x] **P0-6. Limit upload size and allowed types.**
  - `services/recording.py:119-152` reads the whole upload into memory with no size limit.
  - Stream uploads to storage, enforce a maximum size, and allow-list extensions and content types.

---

## Phase 1: Make the pipeline trustworthy, about 1 week

- [x] **P1-1. Status must not read COMPLETED between stages.** ✓ verified
  - `services/pipeline_progress.py:44-54`: `log_stage_complete("completed")` maps to `RecordingStatus.COMPLETED`, so a run that died partway looks finished.
  - Progress messages are also written into `error_message`. Use a separate progress field and set COMPLETED only from the final stage.

- [x] **P1-2. Build Cloud Tasks stage indices from one stage list.**
  - Task bodies take the index from the full `STAGES` map (`workers/pipeline.py:60,355-361`).
  - The next path comes from the stage list filtered by database settings (`:379`).
  - The worker shifts the expected index using the environment's `enable_diarization`, which defaults to False.
  - Result: in production, `/stage/turns` gets rejected with 400 and the run dies after STT.
  - Fix: send the stage *name* rather than an index, or compute indices from the run's pinned stage list in one place. Remove the duplicate `STAGE_PATH_TO_INDEX`.

- [x] **P1-3. Fix chunk timestamp offsets.**
  - Chunks are cut from `audio_start_ms` (`workers/preprocessing.py:427,437`), but the merges add `start_ms` (`transcription.py:585`, `diarization.py:298`).
  - After a forced split, words land 30 s late and overlap words get duplicated.
  - Add a unit test for `_build_chunk_manifest` plus the merge.

- [x] **P1-4. Run voiceprint matching on chunked recordings (over 10 minutes).**
  - `preprocessed/{id}/audio.wav` is uploaded only for recordings that aren't chunked (`preprocessing.py:815-818`).
  - `voiceprint_roles.py:162-164` and `segmentation.py:119` always download that file, and a broad except hides the failure (`role_classification.py:116`).
  - Always upload the full WAV, or make these stages read the chunks. Log the failure instead of swallowing it.

- [ ] **P1-5. Make LangGraph retries safe.**
  - If `enqueue_next` fails after the checkpoint is saved (`langgraph_runner.py:148-149`), the retry is dropped by the duplicate-task check (`graph.py:190-193`) and the run stops for good.
  - Enqueue before the checkpoint is committed, or make the duplicate-task check allow re-enqueueing the *next* stage.

- [~] **P1-6. Don't retry expected failures.**
  - `retry.py:33-37` retries everything, including `PipelineHalted`.
  - Exclude errors that can't succeed on retry, keep one retry layer (Cloud Tasks *or* tenacity), and increment `retry_count` once per delivery.
  - Make sure denoise × retries fits inside the Cloud Tasks dispatch deadline (550 s).

- [ ] **P1-7. Fix reprocessing in production.**
  - `force_rerun` is dropped on the production path (`api/v1/recordings.py:299`, `workers/pipeline.py:344`).
  - Reprocessing should start a fresh LangGraph run, with a new thread ID or a cleared checkpoint.

- [x] **P1-8. Fix the legacy duplicate-task check** (`workers/pipeline.py:189`).
  - It compares against the recording status, which reads TRANSCRIBING for every stage.
  - Track the current stage explicitly instead.

- [ ] **P1-9. Keep the graph in step with settings.**
  - The graph is cached once per process (`langgraph_runner.py:49-60`), but `langgraph_stages()` reads the active settings, not the run's pinned ones (`pipeline.py:83`).
  - Key the cache by stage list and use pinned settings.

---

## Phase 2: Mobile and frontend reliability, about 1 week

- [x] **P2-1. Don't lose a recording when upload fails.** ✓ verified
  - `apps/mobile/src/screens/RecordScreen.tsx:60-71`: on failure, `reset()` is never called. The clip URI is dropped and Record throws until the app restarts.
  - Save clips to a persistent upload queue and retry with backoff. Reset the recorder even when the upload fails.

- [ ] **P2-2. Keep recording when the phone locks** (Android).
  - `continuousRecorder.ts:6-7` notes the foreground service is missing, and there is no handling for the app going to the background.
  - Add an Android foreground service and handle background/foreground transitions.

- [ ] **P2-3. Make the upload transaction atomic.**
  - `recordingUpload.ts:51-56` creates the server record before the file PUT, which is never retried.
  - Retry the PUT, and add a server-side sweeper for recordings stuck in "pending upload".
  - S3 presigned URLs don't support ranged PUTs (`upload.ts`). Use multipart upload for files over 5 MiB.

- [x] **P2-4. Handle expired sessions.**
  - Admin: `apps/admin/src/api/client.ts:43` has no handling for 401. Add refresh, then sign out if refresh fails.
  - Web: `lib/api-client.ts:18-46` starts a separate refresh for every concurrent 401. Share one in-flight refresh.

- [~] **P2-5. Show error states on web.**
  - No page under `apps/web/src/app` uses `isError`, so when the API is down the pages show "no recordings".
  - Add a shared `<QueryState>` component that renders loading, error with retry, and empty states.

- [ ] **P2-6. Web auth hardening.**
  - `middleware.ts:23-26` passes every request through, and tokens are stored in localStorage.
  - Plan a move to httpOnly cookies and enforce auth on the server.

- [x] **P2-7. Fix web lint** (8 errors, 38 warnings).
  - Start with `operations/page.tsx:149-207`: setState inside effects, a variable used before it is declared, and an impure call during render.

- [~] **P2-8. Low-severity fixes.**
  - `startedAt` leaves out paused time (`RecordScreen.tsx:62`).
  - Duplicate `session-expired` listeners (`store/auth.ts:51`).
  - The audio blob URL is never released (`waveform-player.tsx:104-115`).

---

## Phase 3: Quality gates and tooling, about 3–4 days

- [x] **P3-1. Gate deploys on tests.** ✓ verified
  - `.github/workflows/deploy-gcp.yml` deploys on push to `main` with no test or lint step.
  - Add a `ci.yml` that runs on pull requests (pytest, web lint, `tsc` for admin/web/mobile, mobile jest), and make deploy depend on it.

- [x] **P3-2. Make `uv run pytest` work.**
  - It fails with `No module named 'src'`, and `--cov` fails because pytest-cov isn't installed.
  - Fix `pythonpath` in `pyproject.toml` and add `pytest-cov` to the dev dependencies.

- [x] **P3-3. Fix the 12 failing tests.**
  - Tests mock `pipeline_worker.run_stage`, which no longer exists.
  - The GGUF engine stubs have the wrong number of arguments.
  - One `MagicMock` fails response validation.

- [~] **P3-4. Add missing pipeline tests.**
  - Untested: `_build_chunk_manifest`, both chunk merges, `run_stage_by_name`, `_handle_stage_failure`, `speaker_embedding`, `detect_for_run`, `compute_enrollment_sync`, `release_models` and the Cloud Tasks index mapping.

- [ ] **P3-5. Add lint scripts to admin and mobile.** Add basic tests for admin, at least for the API client and its 401 handling.

- [~] **P3-6. Clean up the repo.**
  - Untrack `.turbo/cache/`, which is ignored but already committed.
  - Untrack `.DS_Store`.
  - Move the root `untitled*.excalidraw` files into `docs/` or delete them.

---

## Phase 4: Performance and architecture, ongoing

- [ ] **P4-1. Use one orchestrator.** Finish the LangGraph migration and delete the legacy Cloud Tasks index path.
- [ ] **P4-2. Stream audio instead of loading it all into memory.**
  - Denoise reads the full WAV into RAM (`preprocessing.py:693-696`).
  - Catalog VAD holds bytes, then float32 samples, then a temp WAV, then the Rust buffer (`vad_provider.py:31`, `gguf_engine.py:75-79`).
  - Process in windows instead.
- [ ] **P4-3. Keep the GGUF model loaded.** Run the transcriber as a long-lived process instead of starting it per chunk (`transcription.py:439`).
- [ ] **P4-4. Free model memory.**
  - Call `release_models` on the LangGraph path.
  - Include the `speaker_embedding._extractors` cache in it.
- [x] **P4-5. Use one database engine per process.** `pipeline_state.py:194-292` creates a new engine on every call and never disposes it.
- [ ] **P4-6. Add a timeout to `_to_pcm16k`** (`stt_parakeet.py:61`).
- [ ] **P4-7. Fix the Celery broker URL.** `celery_app.py:14` is hard-coded and should read `settings.celery_broker_url`.
- [ ] **P4-8. Fix ordering bugs.**
  - Enqueue Celery tasks *after* the commit (`enrollment.py:166`).
  - Delete storage files *after* the database commit (`recordings.py:551-562`).
- [ ] **P4-9. Catalog uniqueness.**
  - Make `file` non-null, or use `NULLS NOT DISTINCT` (Postgres 15+), in `p6q7r8s9t0u1`.
  - Declare the constraint on the ORM model.
  - Make the downgrade safe when two rows share a `source_repo`.
- [ ] **P4-10. Share one API client.**
  - Put one typed API client in `packages/shared`, generated from `openapi.json`, and use it in web, admin and mobile.
  - Split `operations/page.tsx` (1,069 lines) and `recordings/[id]/page.tsx` (782 lines).
  - Split `api/v1/recordings.py` (948 lines).
- [ ] **P4-11. Token lifecycle.**
  - Shorten access-token lifetime (currently 24 h).
  - Revoke refresh tokens on logout.
  - Re-check the user on refresh.

---

## What's already good (keep it)

- Clean separation between the service and schema layers. Invite and enrollment code is careful.
- Subprocess calls use argument lists, never a shell, and have timeouts. Model loading is protected by locks.
- The LangGraph module has injected hooks, a checkpointer and a duplicate-task check.
- Mobile stores tokens in secure storage and has good accessibility labels. Admin uses types generated from the OpenAPI spec.
- The backend test suite is large (650+ tests) and runs in under 40 s with no database.
- The README and architecture diagrams are clear and current.

---

## Progress log

### 2026-12-04: first pass (nothing committed yet)

`[x]` = done and tested, `[~]` = partly done (see notes), `[ ]` = not started.

**Verified results:**
- **API without a database:** 725 passed, 0 failed. The starting point was 631 passed, 15 failed.
- **API in CI mode:** with a fresh Postgres, `alembic upgrade head` then pytest: 734 passed, coverage 52%.
- **Lint and typecheck:**
  - Web lint: 0 errors (was 8).
  - Web, admin and mobile typecheck clean.
  - Python lint gate (`ruff --select E9,F63,F7,F82`) clean.
- **Mobile:** 25 tests pass (was 19).

**Security (Phase 0):**
- **P0-1, tenant isolation.** New `src/api/scope.py`, applied to every recording, conversation, analytics, search, brand, store, salesperson and hierarchy route.
  - Analytics filters are now ANDed; they used `elif`, which let a `salesperson_id` filter bypass a brand filter.
  - The DailyMetrics trend lookup checks the client-supplied store or salesperson id.
  - `tests/test_tenant_scope.py` walks every `{recording_id}`/`{conversation_id}` route and requires a scope 404 (or a role 403).
  - Mutation-tested: disabling the scope check fails every route a brand admin can reach.
- **P0-2, partly done.**
  - Brand admins can no longer create OPERATOR users or brands.
  - Enrollment checks the brand for brand admins.
  - *Open (decision):* the consent policy. Also, `_scope_ok` still requires a brand for OPERATOR, so decide whether operators are platform staff (current code) or brand-scoped.
  - *Open (action):* existing OPERATOR users created by brand admins keep cross-brand access. Audit them.
- **P0-3:** startup fails when `APP_ENV` is not development/dev/local/test and `JWT_SECRET` is the default or shorter than 32 characters. **This applies to the API, the Cloud Run worker and Celery**, so check each one's secret before deploying.
- **P0-4, partly done.**
  - `apps/api/uploads/` and `.turbo/cache/` are untracked (files kept on disk).
  - *Open:* purging them from git history (`git filter-repo` plus a force-push; needs approval).
- **P0-5:** the LLM test endpoint attaches the server key only to endpoints saved in the catalog.
- **P0-6:** proxied uploads have an extension allow-list, a `MAX_UPLOAD_MB` limit (returns 413) and bounded reads.

**Pipeline (Phase 1):**
- **P1-1:** a stage finishing never sets COMPLETED. Progress text is not written to `error_message`.
- **P1-2:** the worker resolves a stage's index from its name and the run's active stages, and enqueue uses the same list.
- **P1-3:** chunk merges offset by `audio_start_ms`.
- **P1-4:** the full preprocessed WAV is always uploaded (voiceprints on recordings over 10 minutes).
  - *Note:* segmentation and voiceprint still read that WAV fully into memory, about 230 MB per 2 hours of audio. Check the worker's memory limit (see P4-2).
- **P1-6, partly done.** `pipeline_retry` skips `PipelineHalted` and validation errors. *Open:* collapse the three retry layers into one.
- **P1-8:** the status-label duplicate check is replaced by an atomic stage claim.
  - The claim is a 120-second lease renewed by a heartbeat while the stage runs.
  - A held claim returns a retryable 409.
  - Cloud Tasks `max_attempts` goes from 3 to 5, so retries outlast one lease and a stage whose worker died is taken over.
  - Tested against real Postgres in `test_stage_claim_db.py`.

**Clients (Phase 2):**
- **P2-1:** mobile recordings are saved to a persistent queue (moved out of the OS cache) *before* upload.
  - The recorder always resets, so the next recording can start.
  - Uploads retry with backoff, and "Tap to retry" shows how many are waiting.
  - The success message reflects that specific clip.
- **P2-4:**
  - Admin: refresh on 401 (one shared request), then sign-out.
  - Web: concurrent refreshes share one request.
- **P2-5, partly done.** A global query-error toast, plus inline error states on the recordings, conversations and stores lists.
- **P2-7:** web lint errors fixed.
- **P2-8, partly done.** `startedAt` leaves out paused time, and only one session listener is added. *Open:* releasing the waveform blob URL.

**Quality gates (Phase 3):**
- **P3-1:** `.github/workflows/ci.yml` runs on pull requests and is required by `deploy-gcp.yml`. It is green on GitHub (PR #12), with Postgres and Redis services; mobile tests run with `NODE_PATH=./node_modules` because `expo` is not hoisted to the root.
- **P3-2, P3-3:** `uv run pytest` works, all failing tests fixed, and database tests skip without Postgres.
- **P4-5:** one database engine per process in `pipeline_state`.

**Bugs found along the way (not in the original review):**
- Migrations failed on any fresh database: nothing created the `vector` extension. It's now created in the initial migration.
- `STAGE_ORDER` used `"stitch"` while the stage is `"extract-audio"`, so the stitcher's completion never matched and resume from that stage failed.
- Resume and retry used `STAGE_ORDER.index`, which is off by one when diarization is off.
- `PyannoteDiarizer.check_requirements()` always raised `UnboundLocalError`.
- `pipeline.py` imported its Celery helpers only when `APP_ENV=development`.
- `/admin/runs` resolved the run controller before checking the role.

### Score after this pass: about 7 / 10 (was 4.5)

| Area | Before | Now | Why |
|---|---|---|---|
| Security & privacy | 3 | 7 | Brand isolation is enforced and proven by tests, there's a secret guard and upload limits. Open: purging history, the consent and operator decisions, cookie-based web auth. |
| Backend correctness | 6 | 7.5 | Migrations work from empty, plus the naming and index bugs above. |
| Pipeline correctness | 3 | 6.5 | Status, stage index, timestamps, voiceprints, duplicate handling and retries fixed. P1-5, P1-7 and P1-9 are open. |
| Performance | 5 | 5.5 | Engine leak fixed. Whole-file reads and per-chunk GGUF reloads remain. |
| Architecture | 5.5 | 6 | One scope module and one stage list. Two orchestrators still coexist. |
| Frontend | 5 | 6.5 | Sessions are handled, errors are visible and mobile uploads are durable. |
| Testing | 4 | 7 | 734 tests, with route-walking tenant tests and real-database claim tests. Admin has no tests. |
| DevOps | 4 | 6.5 | A CI gate before deploy, but it hasn't run on GitHub yet. |
| Docs | 7 | 7 | Unchanged. |

**What still stands between this and 9–10:**
- P1-5 (failed LangGraph enqueue), P1-7 (reprocess in production) and P1-9 (graph out of step with settings).
- Android foreground service (P2-2), an upload idempotency key, and an atomic presign→PUT→confirm flow (P2-3).
- httpOnly cookie auth on web (P2-6).
- Admin tests, and missing pipeline tests (P3-4).
- Phase 4 performance: streaming audio, a long-lived GGUF process, one orchestrator.
- The history purge and the policy decisions above.
