"""SQLite persistence for validation job metadata and status tracking."""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.models.job_models import JobResponse, JobStatus, ProcessingStage


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobDatabase:
    """Thread-safe lightweight SQLite store for job lifecycle metadata."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path.resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    def _init_schema(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS jobs (
                        job_id TEXT PRIMARY KEY,
                        filename TEXT NOT NULL,
                        storage_path TEXT NOT NULL,
                        report_path TEXT,
                        status TEXT NOT NULL,
                        stage TEXT NOT NULL,
                        progress_percent INTEGER NOT NULL DEFAULT 0,
                        rows_processed INTEGER NOT NULL DEFAULT 0,
                        file_size_bytes INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        started_at TEXT,
                        completed_at TEXT,
                        error_message TEXT,
                        processing_time_seconds REAL,
                        overall_status TEXT,
                        template_id TEXT NOT NULL DEFAULT 'invoice'
                    )
                    """
                )
                # Safe additive migration for pre-existing SQLite databases
                cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()}
                if "template_id" not in cols:
                    conn.execute(
                        "ALTER TABLE jobs ADD COLUMN template_id TEXT NOT NULL DEFAULT 'invoice'"
                    )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_jobs_created_at ON jobs(created_at DESC)"
                )
                conn.commit()
            finally:
                conn.close()

    def create_job(
        self,
        job_id: str,
        filename: str,
        storage_path: str,
        file_size_bytes: int,
        template_id: str = "invoice",
        status: JobStatus = JobStatus.UPLOADED,
        stage: ProcessingStage = ProcessingStage.FILE_UPLOADED,
    ) -> JobResponse:
        now = _utc_now_iso()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO jobs (
                        job_id, filename, storage_path, template_id, status, stage,
                        progress_percent, rows_processed, file_size_bytes, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        filename,
                        storage_path,
                        template_id,
                        status.value,
                        stage.value,
                        5,
                        0,
                        file_size_bytes,
                        now,
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_job(job_id)  # type: ignore[return-value]

    def update_job(
        self,
        job_id: str,
        *,
        status: Optional[JobStatus] = None,
        stage: Optional[ProcessingStage] = None,
        progress_percent: Optional[int] = None,
        rows_processed: Optional[int] = None,
        started_at: Optional[str] = None,
        completed_at: Optional[str] = None,
        error_message: Optional[str] = None,
        report_path: Optional[str] = None,
        processing_time_seconds: Optional[float] = None,
        overall_status: Optional[str] = None,
    ) -> None:
        fields: list[str] = []
        values: list[object] = []

        if status is not None:
            fields.append("status = ?")
            values.append(status.value)
        if stage is not None:
            fields.append("stage = ?")
            values.append(stage.value)
        if progress_percent is not None:
            fields.append("progress_percent = ?")
            values.append(max(0, min(100, progress_percent)))
        if rows_processed is not None:
            fields.append("rows_processed = ?")
            values.append(rows_processed)
        if started_at is not None:
            fields.append("started_at = ?")
            values.append(started_at)
        if completed_at is not None:
            fields.append("completed_at = ?")
            values.append(completed_at)
        if error_message is not None:
            fields.append("error_message = ?")
            values.append(error_message)
        if report_path is not None:
            fields.append("report_path = ?")
            values.append(report_path)
        if processing_time_seconds is not None:
            fields.append("processing_time_seconds = ?")
            values.append(processing_time_seconds)
        if overall_status is not None:
            fields.append("overall_status = ?")
            values.append(overall_status)

        if not fields:
            return

        values.append(job_id)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    f"UPDATE jobs SET {', '.join(fields)} WHERE job_id = ?",
                    values,
                )
                conn.commit()
            finally:
                conn.close()

    def _row_to_job(self, row: sqlite3.Row) -> JobResponse:
        return JobResponse(
            job_id=row["job_id"],
            filename=row["filename"],
            template_id=row["template_id"] if "template_id" in row.keys() else "invoice",
            status=JobStatus(row["status"]),
            stage=ProcessingStage(row["stage"]),
            progress_percent=row["progress_percent"],
            rows_processed=row["rows_processed"],
            file_size_bytes=row["file_size_bytes"],
            created_at=datetime.fromisoformat(row["created_at"]),
            started_at=datetime.fromisoformat(row["started_at"]) if row["started_at"] else None,
            completed_at=datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
            error_message=row["error_message"],
            processing_time_seconds=row["processing_time_seconds"],
            overall_status=row["overall_status"],
        )

    def get_job(self, job_id: str) -> Optional[JobResponse]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
                return self._row_to_job(row) if row else None
            finally:
                conn.close()

    def list_jobs(self, limit: int = 25) -> tuple[list[JobResponse], int]:
        with self._lock:
            conn = self._connect()
            try:
                total_row = conn.execute("SELECT COUNT(*) AS cnt FROM jobs").fetchone()
                total = int(total_row["cnt"]) if total_row else 0
                rows = conn.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
                return [self._row_to_job(r) for r in rows], total
            finally:
                conn.close()
