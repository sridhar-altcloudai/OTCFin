"""Shared pytest fixtures generating real reference & test workbooks in tmp_path."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import Settings
from app.services.reference_loader import load_reference_template
from scripts.generate_reference_template import generate_reference_template
from scripts.generate_test_workbooks import (
    generate_additional_columns,
    generate_duplicate_records,
    generate_invalid_data,
    generate_large_dataset,
    generate_missing_columns,
    generate_semantic_mismatch,
    generate_valid_invoice,
)


@pytest.fixture(scope="session")
def reference_workbook_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out_dir = tmp_path_factory.mktemp("ref")
    return generate_reference_template(out_dir / "otcfin_reference_template.xlsx")


@pytest.fixture(scope="session")
def reference_template(reference_workbook_path: Path):
    return load_reference_template(reference_workbook_path)


@pytest.fixture(scope="session")
def test_workbooks(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    out_dir = tmp_path_factory.mktemp("workbooks")
    return {
        "valid": generate_valid_invoice(out_dir),
        "missing_columns": generate_missing_columns(out_dir),
        "additional_columns": generate_additional_columns(out_dir),
        "invalid_data": generate_invalid_data(out_dir),
        "semantic_mismatch": generate_semantic_mismatch(out_dir),
        "duplicate_records": generate_duplicate_records(out_dir),
        "large_10k": generate_large_dataset(out_dir, row_count=10_000, error_every=500),
    }


@pytest.fixture
def isolated_settings(tmp_path: Path, reference_workbook_path: Path) -> Settings:
    return Settings(
        template_path=str(reference_workbook_path),
        upload_dir=str(tmp_path / "uploads"),
        reports_dir=str(tmp_path / "reports"),
        database_path=str(tmp_path / "data" / "triage.db"),
        ai_enabled=False,
        max_sample_findings=50,
        duplicate_memory_threshold=2000,
    )
