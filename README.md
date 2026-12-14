# CXSAMAA — Customer Experience Audio Management & AI Analysis

CXSAMAA captures in-store customer conversations, processes them through proprietary AI, and delivers actionable insights that improve store performance, employee coaching, and business outcomes.



## Screenshots

### Authentication

![Login View](screenshots/auth-view/auth.png)

### Interaction Details
![Recording Details](screenshots/dashboard-view/interaction-recording-details.png)
![Interaction Details 2](screenshots/dashboard-view/interaction-details-2.png)
![Interaction Details 1](screenshots/dashboard-view/interaction-details-1.png)



### Features

![Recording List](screenshots/dashboard-view/recording-list.png)
![Conversation List](screenshots/dashboard-view/conversation-list.png)
![Salespeople List](screenshots/dashboard-view/salespeople-list.png)
![Stores List](screenshots/dashboard-view/stores-list.png)


![Coaching View](screenshots/dashboard-view/coaching.png)
<!-- 
### Dashboard Views

![Brand Dashboard 1](screenshots/dashboard-view/brand-1.png)
![Brand Dashboard 2](screenshots/dashboard-view/brand-2.png)
![Brand Dashboard 3](screenshots/dashboard-view/brand-3.png)
 -->



### Operations

![Operations Page](screenshots/ops-view/ops-page.png)
---

## Workflow Video

Watch the complete CXSAMAA workflow demonstration:

🎥 [**Watch Workflow Video**](https://flonnect.com/video/5767d219690c-4854-b71b-fefeb93a86b7)

---
---

## Architecture

### System Overview

```
cxsamaa.store/
├── apps/
│   ├── api/          ← FastAPI backend (Python 3.12+, Celery workers, LangGraph orchestrator)
│   ├── admin/        ← Admin app (React + Vite, Tauri shell): runs, pipeline settings, model catalog
│   ├── web/          ← Next.js 16 dashboard (React 19, Tailwind CSS, shadcn/ui)
│   ├── mobile/       ← Mobile app (Expo / React Native): recording and voice enrollment
│   ├── landing/      ← Marketing site
│   ├── denoiser/     ← DeepFilterNet3 in its own Python environment (needs numpy<2)
│   └── transcriber/  ← Rust helper: runs one GGUF speech model on one WAV file
├── packages/
│   └── shared/       ← Shared TypeScript types
├── docker-compose.yml   ← PostgreSQL (pgvector) + Redis
└── turbo.json           ← Turborepo config
```

```mermaid
graph LR
subgraph Clients
MOB["Mobile app<br/>record, enroll voice"]
WEB["Web dashboard"]
ADM["Admin app<br/>runs, settings, models"]
end
subgraph Backend
API["FastAPI<br/>/api/v1"]
Q["Celery + Redis"]
W["Pipeline workers"]
DB[("PostgreSQL<br/>pgvector")]
ST[("Storage<br/>local or S3/R2")]
end
subgraph "Local models (this machine)"
DN["DeepFilterNet3<br/>apps/denoiser"]
VAD["Silero VAD"]
STT["Speech-to-text<br/>Whisper, Parakeet, GGUF"]
DIA["Diarization and<br/>voiceprint (sherpa-onnx)"]
EMB["Sentence-transformers"]
end
LLM["Language model<br/>hosted or open-weight"]
MOB --> API
WEB --> API
ADM --> API
API --> DB
API --> ST
API --> Q --> W
W --> DB
W --> ST
W --> DN
W --> VAD
W --> STT
W --> DIA
W --> EMB
W --> LLM
```

### Backend Architecture

The system follows a layered architecture with clear separation of concerns:

```mermaid
graph TB
subgraph "Presentation"
V1["API v1 Router<br/>prefix=/api/v1"]
AuthR["Auth, Brands, Stores,<br/>Salespeople, Recordings,<br/>Conversations, Enrollment"]
AdminR["Admin: pipeline settings,<br/>runs, model catalog"]
end
subgraph "Business Logic"
Svc["Services<br/>(pipeline settings, model catalogs,<br/>recording views, voiceprint roles)"]
end
subgraph "Data Access"
DB["Async Sessions"]
ORM["SQLAlchemy ORM Models"]
end
subgraph "Infrastructure"
Celery["Celery App"]
Pipeline["Pipeline orchestrator<br/>(legacy chain or LangGraph)"]
Storage["Storage (local / S3)"]
end
V1 --> AuthR
V1 --> AdminR
AuthR --> Svc
AdminR --> Svc
Svc --> DB --> ORM
Svc --> Pipeline
Pipeline --> Celery
Pipeline --> Storage
```

### AI Processing Pipeline

Each recording passes through nine stages. Every run is pinned to the pipeline settings
version that was active when it started, so a later settings change never alters a run in
progress. A failed stage can be retried from the admin app.

The target order (LangGraph, decision D24, selected with `ORCHESTRATOR=langgraph`):

```mermaid
graph LR
UP["Upload"] --> PRE["1 preprocess"]
PRE --> STT["2 stt"]
STT --> SEG["3 segmentation"]
SEG --> EXT["extract-audio"]
EXT --> DIA["4 diarization<br/>(optional)"]
DIA --> TRN["turns"]
TRN --> ROL["roles"]
ROL --> ANA["5 analyze"]
ANA --> SCR["scoring"]
SCR --> DONE["COMPLETED"]
```

| Stage | What it does |
|-------|--------------|
| `preprocess` | Convert to WAV, loudness-normalize, optional DeepFilterNet3 noise reduction, Silero VAD, silence detection, split into chunks of at most 10 minutes at speech boundaries |
| `stt` | Speech-to-text on the chunks, with silence stripped first and timestamps mapped back |
| `segmentation` | Split the recording into separate customer conversations: silence and greeting rules, an optional audio or text signal, and the language model |
| `extract-audio` | Stitch the audio of each conversation |
| `diarization` | Who spoke when. Skipped when the diarization provider is "none" |
| `turns` | Build speaker turns from the transcript and speaker labels |
| `roles` | Classify speakers as salesperson or customer, using voiceprint matching and the language model |
| `analyze` | Language-model analysis of each conversation |
| `scoring` | Score the salesperson |

The legacy chain (`ORCHESTRATOR=legacy`, the current default) runs diarization, turns and
roles right after `stt`, then segmentation and `extract-audio`. The stage code lives in
`apps/api/src/workers/pipeline.py`; the graph order is in `apps/api/src/orchestration/stages.py`.

```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "Recordings endpoint"
participant Orch as "Orchestrator"
participant Wrk as "Stage workers"
participant DB as "PostgreSQL"
Client->>API: "Upload and start processing"
API->>DB: "Pin the active settings version to the run"
API->>Orch: "Enqueue the first stage"
loop "each stage"
Orch->>Wrk: "Run stage with the pinned settings"
Wrk->>DB: "Save results and stage state"
Wrk-->>Orch: "Done, or failed (retry from this stage)"
end
Orch-->>DB: "Recording COMPLETED"
```

### Admin pipeline settings

The admin app (`apps/admin`, Settings) edits the pipeline as saved, numbered versions. Tabs
follow the stage order:

| Tab | Controls |
|-----|----------|
| 1. Preprocessing | Noise reduction (DeepFilterNet3), speech detection (Silero VAD) with threshold, minimum speech, minimum silence and padding |
| 2. Speech-to-text | Engine, model, decoding options, catalog of downloaded speech models |
| 3. Conversation segmentation | Optional audio signal (pyannote segmentation) or text signal (multilingual sentence-transformers) and its thresholds |
| 4. Speakers and voice | Diarization and voiceprint providers |
| 5. Language model | Provider and sampling, shared by roles, segmentation, analysis and scoring |
| Versions | Every saved version, with download and guarded delete |

"Allow hosted closed-source providers" sits above the tabs because it gates speech-to-text,
diarization and the language model. Local models are downloaded once from the admin app
(or with `python -m src.ai.model_downloads`) and then selected. A model cannot be deleted
while it, or another selected provider that shares its files, is in use.

---

## Prerequisites

| Tool | Version | Notes |
|------|---------|-------|
| Python | ≥ 3.12 | Backend API & workers |
| Node.js | ≥ 20 | Frontend (Next.js) |
| npm | ≥ 10 | Workspaces + Turborepo |
| Docker & Docker Compose | v2+ | PostgreSQL + Redis |
| ffmpeg | latest | Audio preprocessing (pydub) |
| uv | latest | Python package manager for the API |

---

## Quick Start

### 1. Clone & install infrastructure

```bash
git clone <repo-url> && cd xsamaa-ai-pipeline

# Start PostgreSQL (pgvector/pgvector:pg16) and Redis 7
docker compose up -d
```

### 2. Configure environment variables

```bash
# Root .env — copy from example and edit
cp .env.example .env
```

Edit `.env` and set at minimum:

| Variable | Required | Default |
|----------|----------|---------|
| `DATABASE_URL` | No | `postgresql+asyncpg://samaa:samaa_dev_password@localhost:5432/samaa` |
| `REDIS_URL` | No | `redis://localhost:6379/0` |
| `NVIDIA_API_KEY` | **Yes** | — (get from [NVIDIA NIM](https://build.nvidia.com/)) |
| `JWT_SECRET` | **Yes** (prod) | `change-me-to-a-random-secret-in-production` |
| `STORAGE_BACKEND` | No | `local` |
| `LOCAL_UPLOAD_DIR` | No | `./uploads` |

The frontend reads its API URL from `apps/web/.env.local`:

```
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
```

### 3. Set up the API

```bash
cd apps/api

# Create a virtual environment and install dependencies
uv venv .venv
source .venv/bin/activate
uv pip install -e ".[dev]"

# Symlink the root .env so the API can read it
ln -sf ../../.env .env

# Run database migrations
alembic upgrade head

# (Optional) Seed the database with sample data
python scripts/seed.py
```

> **Note:** The API's config (`pydantic-settings`) reads `.env` from the current working directory.
> The symlink ensures it picks up the root-level `.env` you created in step 2.

### 4. Set up the frontend

```bash
# From the repo root
npm install
```

---

## Running the Apps

### Option A: Auto-start everything (recommended)

```bash
./start_servers.sh
```

This single command handles everything:
1. Checks prerequisites (Docker, Node.js, Python deps)
2. Copies `.env.example` → `.env` if missing
3. Symlinks `.env` into `apps/api/`
4. Starts PostgreSQL + Redis via Docker Compose
5. Waits for databases to be ready
6. Runs Alembic migrations
7. Launches FastAPI, Celery worker, and Next.js
8. Logs go to `.logs/` directory

Press **Ctrl+C** to stop all services.

### Option B: Manual (separate terminals)

You need **4 processes** running. Open separate terminals:

#### Terminal 1 — Infrastructure (if not already running)

```bash
docker compose up -d
```

#### Terminal 2 — FastAPI server

```bash
cd apps/api
source .venv/bin/activate
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

API docs: [http://localhost:8000/docs](http://localhost:8000/docs)

#### Terminal 3 — Celery worker (pipeline processing)

```bash
cd apps/api
source .venv/bin/activate
celery -A src.workers.celery_app worker --loglevel=info --concurrency=4
```

#### Terminal 4 — Next.js frontend

```bash
# From the repo root
npm run dev:web
```

Frontend: [http://localhost:3000](http://localhost:3000)

### Default Login (after seeding)

| Role | Email | Password |
|------|-------|----------|
| Super Admin | `admin@samaa.com` | `admin123` |
| Brand Admin | `brand@retailmax.com` | `brand123` |
| Store Manager | `manager@retailmax.com` | `manager123` |
| Salesperson | `alice@retailmax.com` | `sales123` |

---

## Project Structure

### Backend (`apps/api/`)

| Directory | Purpose |
|-----------|---------|
| `src/api/v1/` | Route handlers (auth, brands, conversations, recordings, etc.) |
| `src/models/` | SQLAlchemy ORM models |
| `src/schemas/` | Pydantic request/response schemas |
| `src/services/` | Business logic layer |
| `src/ai/` | Model code: speech-to-text, diarization, voiceprint, VAD, denoise, segmentation signal, language-model clients |
| `src/pipeline_config/` | Provider registry and validated pipeline settings |
| `src/orchestration/` | LangGraph stage order and runner |
| `src/workers/` | Celery tasks for the async processing pipeline |
| `src/storage/` | File storage abstraction (local / S3) |
| `alembic/` | Database migrations |

### Admin app (`apps/admin/`)

| Directory | Purpose |
|-----------|---------|
| `src/screens/` | Runs, Operations and pipeline Settings screens |
| `src/components/` | Model download cards, stage stepper, brain settings, tables |
| `src/api/` | API client and the generated `schema.d.ts` (run `npm run gen:api` after changing `apps/api/openapi.json`) |

### Frontend (`apps/web/`)

| Directory | Purpose |
|-----------|---------|
| `src/app/` | Next.js App Router pages (auth, dashboard) |
| `src/components/` | React components (features, layout, UI primitives) |
| `src/lib/` | API client, utilities |
| `src/store/` | Zustand state management (auth) |

### Shared (`packages/shared/`)

TypeScript types shared between the frontend and the monorepo. Imported as `@samaa/shared`.

---

## Database Migrations

```bash
cd apps/api
source .venv/bin/activate

# Create a new migration after changing models
alembic revision --autogenerate -m "describe your change"

# Apply pending migrations
alembic upgrade head

# Roll back one step
alembic downgrade -1
```

---

## Testing

```bash
cd apps/api
source .venv/bin/activate
pytest
```

---

## Storage

By default, audio files are stored locally in `./uploads` (configurable via `LOCAL_UPLOAD_DIR`).

To use S3-compatible storage (AWS S3, Cloudflare R2, etc.), set in `.env`:

```env
STORAGE_BACKEND=s3
AWS_ACCESS_KEY_ID=<your-key>
AWS_SECRET_ACCESS_KEY=<your-secret>
AWS_S3_BUCKET=<your-bucket>
AWS_S3_REGION=us-east-1
AWS_S3_ENDPOINT=<optional-endpoint-for-r2>
```

---

## Tech Stack

**Backend:** FastAPI · SQLAlchemy (async) · Celery · Redis · LangGraph · PostgreSQL + pgvector · Alembic · ffmpeg · Silero VAD · DeepFilterNet3 · sherpa-onnx · faster-whisper / MLX / Parakeet / GGUF · sentence-transformers · hosted or open-weight LLMs

**Admin and mobile:** React + Vite + Tauri (admin) · Expo / React Native (mobile)

**Frontend:** Next.js 16 · React 19 · Tailwind CSS 4 · shadcn/ui · TanStack Query · Zustand · Recharts

**Monorepo:** Turborepo · npm workspaces

---

## Environment Reference

<details>
<summary>Full <code>.env</code> variable list</summary>

```env
# Database
DATABASE_URL=postgresql+asyncpg://samaa:samaa_dev_password@localhost:5432/samaa
DATABASE_URL_SYNC=postgresql://samaa:samaa_dev_password@localhost:5432/samaa

# Redis
REDIS_URL=redis://localhost:6379/0

# JWT
JWT_SECRET=change-me-to-a-random-secret-in-production
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

# Storage (local or s3)
STORAGE_BACKEND=local
LOCAL_UPLOAD_DIR=./uploads

# S3 (when STORAGE_BACKEND=s3)
# AWS_ACCESS_KEY_ID=
# AWS_SECRET_ACCESS_KEY=
# AWS_S3_BUCKET=
# AWS_S3_REGION=us-east-1
# AWS_S3_ENDPOINT=

# NVIDIA NIM
NVIDIA_API_KEY=
NVIDIA_STT_MODEL=parakeet-rnnt-1.1b
NVIDIA_DIARIZATION_MODEL=streusand-rnnt
NVIDIA_LLM_MODEL=meta/llama-3.3-70b-instruct

# Application
APP_ENV=development
APP_DEBUG=true
APP_HOST=0.0.0.0
APP_PORT=8000

# CORS
CORS_ORIGINS=http://localhost:3000
```

</details>

---

## Documentation Index

For detailed technical documentation, explore the repository wiki:

### Backend Architecture
- [**Backend Architecture Overview**](.qoder/repowiki/en/content/System%20Architecture/Backend%20Architecture.md) - FastAPI service structure, routing, dependency injection, and security
- [Backend Configuration Management](.qoder/repowiki/knowledge/en/Sales%20Intelligence%20Web%20Application/) - Environment settings and Pydantic configuration

### AI Processing Pipeline
- [**Pipeline Architecture & Orchestration**](.qoder/repowiki/en/content/AI%20Processing%20Pipeline/Pipeline%20Architecture%20&%20Orchestration.md) - Complete Celery-based pipeline workflow
- Pipeline Stages:
  - [Preprocessing Task](.qoder/repowiki/en/content/AI%20Processing%20Pipeline/Pipeline%20Architecture%20&%20Orchestration.md#preprocessing-task)
  - [Transcription Task (STT)](.qoder/repowiki/en/content/AI%20Processing%20Pipeline/Pipeline%20Architecture%20&%20Orchestration.md#transcription-task)
  - [Segmentation Task](.qoder/repowiki/en/content/AI%20Processing%20Pipeline/Pipeline%20Architecture%20&%20Orchestration.md#segmentation-task)
  - [Diarization Task](.qoder/repowiki/en/content/AI%20Processing%20Pipeline/Pipeline%20Architecture%20&%20Orchestration.md#diarization-task)
  - [Analysis Task (LLM)](.qoder/repowiki/en/content/AI%20Processing%20Pipeline/Pipeline%20Architecture%20&%20Orchestration.md#analysis-task)
  - [Scoring Task](.qoder/repowiki/en/content/AI%20Processing%20Pipeline/Pipeline%20Architecture%20&%20Orchestration.md#scoring-task)

### Business Logic Layer
- [Authentication & Session Management](.qoder/repowiki/knowledge/en/Sales%20Intelligence%20Web%20Application/Authentication%20&%20Session%20Management/overview.md) - JWT auth, token refresh, session handling
- [Dashboard Management](.qoder/repowiki/knowledge/en/Sales%20Intelligence%20Web%20Application/Dashboard%20Management/overview.md) - Dashboard architecture and layout structure
- [Conversation Analysis & Coaching](.qoder/repowiki/knowledge/en/Sales%20Intelligence%20Web%20Application/Conversation%20Analysis%20&%20Coaching%20Dashboard/overview.md) - AI insights and coaching dashboard

### Data Models
- [Recording Model](apps/api/src/models/recording.py) - Audio recording metadata and status
- [Conversation Model](apps/api/src/models/conversation.py) - Sales conversation data
- [Transcript Model](apps/api/src/models/transcript.py) - ASR-generated text segments
- [Metrics Model](apps/api/src/models/metrics.py) - Scoring results and analytics

### Frontend Architecture
- [Sales Intelligence Web Application](.qoder/repowiki/knowledge/en/Sales%20Intelligence%20Web%20Application/overview.md) - Next.js app structure and routing
- [Dashboard Layout & UI Components](.qoder/repowiki/knowledge/en/Sales%20Intelligence%20Web%20Application/Dashboard%20Layout%20&%20UI%20Components/overview.md) - Component library and layout system
- [Shared UI Component Library](.qoder/repowiki/knowledge/en/Sales%20Intelligence%20Web%20Application/Shared%20UI%20Component%20Library%20&%20Web%20Utilities/overview.md) - Reusable UI primitives

### API Reference
- [API Documentation (Swagger)](http://localhost:8000/docs) - Interactive API docs (when running)
- [API Router Structure](apps/api/src/api/v1/router.py) - Route organization
- Domain Routers: [Auth](apps/api/src/api/v1/auth.py) · [Brands](apps/api/src/api/v1/brands.py) · [Recordings](apps/api/src/api/v1/recordings.py) · [Conversations](apps/api/src/api/v1/conversations.py)

### Infrastructure
- [Docker Compose Configuration](docker-compose.yml) - PostgreSQL + Redis deployment
- [Database Migrations](apps/api/alembic/) - Alembic migration scripts
- [Celery Worker Configuration](apps/api/src/workers/celery_app.py) - Task queue setup
- [Storage Abstraction](apps/api/src/storage/) - Local and S3 storage backends

