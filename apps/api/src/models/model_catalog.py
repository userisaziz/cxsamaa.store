"""Catalog of speech models and language-model endpoints, managed in the admin app.

Speech models are downloaded from a Hugging Face repository the admin names.
Language-model endpoints are an address and a model name. API keys are not
stored here; they come from the server environment, named per endpoint.
"""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base


class SpeechModel(Base):
    __tablename__ = "speech_models"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    source_repo: Mapped[str] = mapped_column(String(200), nullable=False)
    # Which pipeline step uses the model: stt, diarizer, vad, voiceprint or
    # text-embedding. See services/speech_catalog.py.
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="stt")
    # How to load the files, for example whisper or gguf. Each kind has its own.
    family: Mapped[str] = mapped_column(String(20), nullable=False)
    # One file inside a repository that holds several models, when needed.
    file: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # downloading | ready | error
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="downloading"
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # The repository commit the files were downloaded at, so a model cannot change
    # underneath a saved version.
    revision: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # True when every large file matched the checksum Hugging Face reports.
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Speed (times real time) and word error rate (0 to 1) on the reference clip.
    bench_rtf: Mapped[float | None] = mapped_column(Float, nullable=True)
    bench_wer: Mapped[float | None] = mapped_column(Float, nullable=True)
    bench_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class LlmEndpoint(Base):
    __tablename__ = "llm_endpoints"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    # Name of the server environment variable that holds this endpoint's key, or empty.
    api_key_env: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    temperature: Mapped[float] = mapped_column(Float, nullable=False, default=0.1)
    max_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=1024)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_test_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
