from pathlib import Path

from src.config import settings
from src.storage.base import StorageBackend


class LocalStorage(StorageBackend):
    def __init__(self):
        self.base_dir = Path(settings.local_upload_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    # --- Async methods (used by FastAPI) ---

    async def upload(self, file_data: bytes, destination: str) -> str:
        return self.upload_sync(file_data, destination)

    async def download(self, source: str) -> bytes:
        return self.download_sync(source)

    async def delete(self, path: str) -> None:
        self.delete_sync(path)

    async def get_signed_url(self, path: str, expires_in: int = 900) -> str:
        return str(self.base_dir / path)

    async def generate_presigned_upload_url(
        self, key: str, content_type: str, expires_in: int = 3600
    ) -> str:
        # Local storage doesn't support presigned URLs; return the file path for direct write
        return str(self.base_dir / key)

    # --- Sync methods (used by Celery workers) ---

    def upload_sync(self, file_data: bytes, destination: str) -> str:
        file_path = self.base_dir / destination
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(file_data)
        return destination

    def download_file_sync(self, source: str, dest_path: str) -> None:
        """Copy a stored file to dest_path without loading it into memory."""
        import shutil

        shutil.copyfile(self.base_dir / source, dest_path)

    def download_sync(self, source: str) -> bytes:
        file_path = self.base_dir / source
        return file_path.read_bytes()

    def delete_sync(self, path: str) -> None:
        file_path = self.base_dir / path
        if file_path.exists():
            file_path.unlink()

    def generate_presigned_upload_url_sync(
        self, key: str, content_type: str, expires_in: int = 3600
    ) -> str:
        # Local storage doesn't support presigned URLs; return the file path for direct write
        return str(self.base_dir / key)

    def list_objects_sync(self, prefix: str) -> list[dict]:
        """List files under ``prefix``. Keys are relative to the storage root."""
        import hashlib
        from datetime import datetime, timezone

        items: list[dict] = []
        for path in sorted(self.base_dir.rglob("*")):
            if not path.is_file():
                continue
            key = path.relative_to(self.base_dir).as_posix()
            if not key.startswith(prefix):
                continue
            stat = path.stat()
            items.append(
                {
                    "key": key,
                    "etag": hashlib.md5(path.read_bytes()).hexdigest(),
                    "size": stat.st_size,
                    "last_modified": datetime.fromtimestamp(
                        stat.st_mtime, tz=timezone.utc
                    ).isoformat(),
                }
            )
        return items


def get_storage() -> StorageBackend:
    """Factory function to get the configured storage backend."""
    if settings.storage_backend == "local":
        return LocalStorage()
    elif settings.storage_backend == "r2":
        from src.storage.r2 import R2Storage

        return R2Storage()
    raise ValueError(f"Unknown storage backend: {settings.storage_backend}")
