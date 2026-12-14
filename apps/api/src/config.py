from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "change-me-to-a-random-secret-in-production"
MIN_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = "postgresql+asyncpg://cxsamaa:cxsamaa_dev_password@localhost:5432/cxsamaa"
    database_url_sync: str = "postgresql://cxsamaa:cxsamaa_dev_password@localhost:5432/cxsamaa"

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    upstash_redis_rest_url: str = ""  # Optional: Upstash REST API URL
    upstash_redis_rest_token: str = ""  # Optional: Upstash REST API token

    # JWT
    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 1440  # 24 hours for sharing
    jwt_refresh_token_expire_days: int = 30

    # Storage
    # Largest accepted audio upload. An 8-hour AAC recording at 64 kbps is ~230 MB.
    max_upload_mb: int = 1024
    storage_backend: str = "local"  # "local" or "r2"
    local_upload_dir: str = "./uploads"

    # Cloudflare R2 (when STORAGE_BACKEND=r2)
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = "cxsamaa-audio"
    r2_public_url: str = ""  # Optional: public bucket URL for direct access

    # NVIDIA NIM
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_stt_model: str = "nvidia/parakeet-ctc-1.1b"
    nvidia_diarization_model: str = "nvidia/streusand-rnnt"
    nvidia_llm_model: str = "meta/llama-3.3-70b-instruct"
    nvidia_embedding_model: str = "nvidia/llama-3.2-nv-embedqa-1b-v2"
    nvidia_timeout: int = 300  # 5 minutes per API call

    # STT Provider (Deepgram with built-in diarization)
    stt_provider: str = "deepgram"  # STT provider (default: "deepgram" — includes speaker diarization)
    stt_fallback_provider: str = "riva"  # Fallback STT when Deepgram fails (default: "riva")

    # Deepgram STT (fallback provider)
    deepgram_api_key: str = ""
    deepgram_model: str = "nova-3"  # Deepgram STT model (nova-3, nova-2, etc.)
    deepgram_language: str = "en"  # Language code (en, hi, ar, etc.)
    deepgram_timeout: int = 300  # 5 minutes per API call

    # DeepSeek LLM (V4) with NVIDIA fallback
    llm_provider: str = "deepseek"  # Primary LLM provider: "deepseek" or "nvidia"
    llm_fallback_provider: str = "nvidia"  # Fallback LLM when primary fails (default: "nvidia")
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_llm_model: str = "deepseek-v4-flash"  # or "deepseek-v4-pro"
    deepseek_timeout: int = 120

    # Pyannote.audio (Local Diarization)
    enable_diarization: bool = False  # Disabled pyannote; using Deepgram built-in diarization instead
    diarization_use_pyannote: bool = True  # Enable pyannote as primary diarizer
    pyannote_hf_token: str = ""  # HuggingFace token for gated pyannote models
    pyannote_model_name: str = "pyannote/speaker-diarization-3.1"
    pyannote_device: str = ""  # 'cpu', 'cuda', 'mps' (empty = auto-detect)

    # Silero VAD (Voice Activity Detection)
    vad_use_silero: bool = True  # Enable Silero VAD for speech region detection
    vad_threshold: float = 0.5  # Speech probability threshold (0.0-1.0)
    vad_min_speech_duration_ms: int = 250  # Minimum speech segment duration
    vad_min_silence_duration_ms: int = 500  # Minimum silence to mark boundary
    vad_filter_before_stt: bool = True  # Strip silence from chunks before sending to STT (saves 40-60% cost)
    vad_min_chunk_seconds: float = 3.0  # Skip VAD filtering for chunks shorter than this (not worth the overhead)

    # Audio Chunking for Long Recordings
    # 10 min of 16 kHz mono WAV ≈ 19.2 MB (well under typical API limits)
    audio_chunk_duration_minutes: int = 10  # 10-minute chunks (max)
    audio_chunk_overlap_seconds: int = 30  # 30-second overlap between chunks (only at forced splits)
    max_audio_chunk_bytes: int = 25 * 1024 * 1024  # 25MB max per chunk

    # VAD-driven chunking (replaces time-based chunking with speech-aware boundaries)
    vad_driven_chunking: bool = True  # Use VAD speech segments as primary split points
    vad_chunk_min_silence_for_boundary: float = 2.0  # Minimum silence (seconds) between VAD segments to create a chunk boundary

    # GCP Cloud Run & Cloud Tasks
    gcp_project: str = ""  # Set to your GCP project ID
    gcp_region: str = "us-central1"  # Cloud Run region
    # API key for the open-weight LLM server, if it needs one (optional).
    llm_open_api_key: str = ""
    # Shared secret that Cloud Scheduler sends to POST /admin/schedule/tick.
    schedule_tick_token: str = ""
    # Pipeline orchestrator: "legacy" (custom chain, default) or "langgraph".
    orchestrator: str = "legacy"
    worker_url: str = ""  # Set to https://samaa-worker-xxxxx-uc.a.run.app
    gcp_worker_sa_email: str = ""  # Service account email for worker
    pipeline_version: str = "v1"  # Pipeline version for message tracking
    cloud_tasks_queue: str = "pipeline-queue"  # Cloud Tasks queue name
    
    # Celery (Local Development Only)
    celery_broker_url: str = "redis://localhost:6379/0"  # Redis broker for Celery
    celery_result_backend: str = "redis://localhost:6379/1"  # Redis backend for results

    # Pipeline Mode
    # "full"       = upload + auto-enqueue pipeline (dev/local with Celery)
    # "cloud-only" = upload + dashboard only, no pipeline dispatch (GCP Cloud Run)
    pipeline_mode: str = "full"

    # App
    app_env: str = "development"
    app_debug: bool = False  # True turns on SQL echo; set APP_DEBUG=true locally
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # CORS
    cors_origins: str = "http://localhost:3000,https://*.ngrok-free.dev,http://localhost:8081"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @property
    def is_managed_redis(self) -> bool:
        """Check if using managed Redis (Upstash) vs local Docker."""
        return "upstash.io" in self.redis_url or bool(self.upstash_redis_rest_url)

    @property
    def is_managed_database(self) -> bool:
        """Check if using managed database (Neon/Supabase) vs local Docker."""
        return "neon.tech" in self.database_url or "supabase.co" in self.database_url

    @model_validator(mode="after")
    def _refuse_weak_secrets_outside_development(self) -> "Settings":
        """Never run a non-development environment on a guessable JWT secret.

        Anyone who knows the default could mint a SUPER_ADMIN token.
        """
        if self.app_env.lower() in ("development", "dev", "local", "test"):
            return self
        if self.jwt_secret == DEFAULT_JWT_SECRET or len(self.jwt_secret) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET must be set to a random value of at least "
                f"{MIN_JWT_SECRET_LENGTH} characters when APP_ENV={self.app_env}"
            )
        return self


settings = Settings()
