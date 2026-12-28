"""Safe UUID-based local storage for uploaded workbooks and generated reports."""

from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path
from typing import BinaryIO

from app.utils.file_validation import FileValidationError, validate_job_id


logger = logging.getLogger(__name__)


class FileStorage:
    """Manages isolated upload and report directories with path traversal guards."""

    def __init__(self, upload_dir: Path, reports_dir: Path, retention_days: int = 7) -> None:
        self.upload_dir = upload_dir.resolve()
        self.reports_dir = reports_dir.resolve()
        self.retention_days = retention_days
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def generate_job_id() -> str:
        """Generate a unique lowercase UUID4 job identifier."""
        return str(uuid.uuid4())

    def _safe_child(self, base: Path, filename: str) -> Path:
        target = (base / filename).resolve()
        if base not in target.parents:
            raise FileValidationError("Resolved path escapes storage directory.")
        return target

    def upload_path_for(self, job_id: str) -> Path:
        """Return isolated storage path for an uploaded workbook by job_id."""
        safe_id = validate_job_id(job_id)
        return self._safe_child(self.upload_dir, f"{safe_id}.xlsx")

    def report_path_for(self, job_id: str) -> Path:
        """Return isolated storage path for a JSON validation report by job_id."""
        safe_id = validate_job_id(job_id)
        return self._safe_child(self.reports_dir, f"{safe_id}.json")

    def save_upload_stream(
        self,
        job_id: str,
        stream: BinaryIO,
        max_bytes: int,
        chunk_size: int = 1024 * 1024,
    ) -> tuple[Path, int]:
        """Write an upload stream safely with strict byte size enforcement."""
        target = self.upload_path_for(job_id)
        total = 0
        try:
            with target.open("wb") as out:
                while True:
                    chunk = stream.read(chunk_size)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise FileValidationError(
                            f"File exceeds maximum allowed upload size of {max_bytes // (1024 * 1024)} MB."
                        )
                    out.write(chunk)
        except Exception:
            if target.exists():
                target.unlink(missing_ok=True)
            raise

        if total == 0:
            target.unlink(missing_ok=True)
            raise FileValidationError("Uploaded file is empty.")

        return target, total

    def delete_upload(self, job_id: str) -> None:
        """Remove an uploaded workbook if present."""
        path = self.upload_path_for(job_id)
        path.unlink(missing_ok=True)

    def save_report_json(self, job_id: str, payload: str) -> Path:
        """Persist serialized ValidationReport JSON atomically."""
        target = self.report_path_for(job_id)
        tmp = self._safe_child(self.reports_dir, f"{validate_job_id(job_id)}.json.tmp")
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(target)
        return target

    def load_report_json(self, job_id: str) -> str | None:
        """Load persisted JSON report text or return None if missing."""
        path = self.report_path_for(job_id)
        if not path.exists():
            return None
        return path.read_text(encoding="utf-8")

    def cleanup_expired_files(self) -> int:
        """Remove uploads and reports older than configured retention_days."""
        cutoff = time.time() - (self.retention_days * 86400)
        removed = 0
        for directory in (self.upload_dir, self.reports_dir):
            for entry in directory.iterdir():
                if not entry.is_file() or entry.name == ".gitkeep":
                    continue
                try:
                    if entry.stat().st_mtime < cutoff:
                        entry.unlink(missing_ok=True)
                        removed += 1
                except OSError as exc:
                    logger.warning("Could not delete expired file %s: %s", entry, exc)
        return removed
