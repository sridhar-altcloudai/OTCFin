"""Security checks for uploaded Excel files (.xlsx)."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Tuple


ALLOWED_EXTENSIONS = {".xlsx"}
_REQUIRED_OOXML_ENTRIES = ("[Content_Types].xml", "xl/workbook.xml")
_JOB_ID_RE = re.compile(r"^[a-f0-9\-]{8,64}$")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._\- ]+")


class FileValidationError(ValueError):
    """Raised when an uploaded file fails safety or format validation."""


def sanitize_display_filename(filename: str) -> str:
    """Return a safe display-only filename stripped of any path components."""
    base = Path(filename.replace("\\", "/")).name
    base = _SAFE_FILENAME_RE.sub("_", base).strip()
    if not base or base in {".", ".."}:
        return "uploaded_workbook.xlsx"
    return base[:180]


def validate_job_id(job_id: str) -> str:
    """Validate job_id format to prevent path traversal."""
    if not _JOB_ID_RE.match(job_id):
        raise FileValidationError("Invalid job identifier.")
    return job_id


def validate_extension(filename: str) -> None:
    """Ensure uploaded filename ends with an allowed Excel extension."""
    ext = Path(filename.replace("\\", "/")).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise FileValidationError(
            f"Unsupported file type '{ext or 'unknown'}'. Only .xlsx files are accepted."
        )


def validate_xlsx_archive(
    file_path: Path,
    max_uncompressed_ratio: int = 100,
    max_uncompressed_bytes: int = 1024 * 1024 * 1024,
) -> Tuple[int, int]:
    """Verify file is a valid, non-encrypted OOXML .xlsx archive safe from zip bombs.

    Returns (compressed_size, uncompressed_size).
    """
    if not file_path.exists() or file_path.stat().st_size == 0:
        raise FileValidationError("Uploaded file is empty.")

    compressed_file_size = file_path.stat().st_size
    # Check ZIP magic header quickly
    with file_path.open("rb") as fh:
        magic = fh.read(4)
    if magic not in (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"):
        raise FileValidationError(
            "Invalid workbook format. The file is not a valid .xlsx (OOXML ZIP) archive."
        )

    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            names = set(zf.namelist())
            for required in _REQUIRED_OOXML_ENTRIES:
                if required not in names:
                    raise FileValidationError(
                        f"Invalid .xlsx workbook: missing required structure '{required}'."
                    )

            total_uncompressed = 0
            total_compressed = 0
            for info in zf.infolist():
                # Reject suspicious traversal paths inside archive
                if info.filename.startswith("/") or ".." in info.filename.split("/"):
                    raise FileValidationError("Archive contains unsafe internal paths.")
                if info.flag_bits & 0x1:
                    raise FileValidationError("Encrypted or password-protected workbooks are not supported.")
                total_uncompressed += max(0, info.file_size)
                total_compressed += max(0, info.compress_size)

            if total_uncompressed > max_uncompressed_bytes:
                raise FileValidationError(
                    "Workbook uncompressed content exceeds the configured safety limit."
                )

            effective_compressed = max(total_compressed, compressed_file_size, 1)
            if total_uncompressed / effective_compressed > max_uncompressed_ratio:
                raise FileValidationError(
                    "Workbook compression ratio exceeds the safety limit (possible zip bomb)."
                )

            # Quick integrity check on workbook.xml
            if zf.testzip() is not None:
                raise FileValidationError("Uploaded workbook archive is corrupted (CRC check failed).")

            return compressed_file_size, total_uncompressed
    except zipfile.BadZipFile as exc:
        raise FileValidationError("Uploaded workbook is corrupted or unreadable.") from exc
    except FileValidationError:
        raise
    except Exception as exc:
        raise FileValidationError(f"Failed to validate workbook archive: {exc}") from exc
