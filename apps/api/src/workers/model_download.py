"""Celery task that downloads a catalog speech model on the worker.

Models are large, and in production the worker is the machine that runs them, so
the download happens there and not in the API process.
"""

import uuid

from src.services import speech_catalog
from src.workers.celery_app import app


@app.task(name="src.workers.model_download.download_speech_model", acks_late=True)
def download_speech_model(model_id: str) -> None:
    speech_catalog.run_download(uuid.UUID(model_id))
