"""API contract tests for upload validation, job polling, result retrieval, and health."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def _wait_for_job(client: TestClient, job_id: str, timeout: float = 10.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/v1/jobs/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in {"completed", "failed"}:
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def test_health_and_template_endpoints(isolated_settings):
    app = create_app(isolated_settings)
    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["reference_template_ready"] is True

        t = client.get("/api/v1/template")
        assert t.status_code == 200
        tpl = t.json()
        assert tpl["name"] == "OTCFin Invoice Reference"
        assert len(tpl["expected_columns"]) == 6
        assert len(tpl["rules"]) >= 14

        ts = client.get("/api/v1/templates")
        assert ts.status_code == 200
        tpl_list = ts.json()
        assert tpl_list["default_template_id"] == "invoice"
        assert len(tpl_list["templates"]) >= 1


def test_reject_non_xlsx_and_corrupted_file(isolated_settings):
    app = create_app(isolated_settings)
    with TestClient(app) as client:
        bad_ext = client.post(
            "/api/v1/upload",
            files={"file": ("notes.csv", b"a,b,c\n1,2,3", "text/csv")},
        )
        assert bad_ext.status_code == 400

        corrupt = client.post(
            "/api/v1/upload",
            files={
                "file": (
                    "fake.xlsx",
                    b"not actually a zip archive",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert corrupt.status_code == 400


def test_full_upload_to_report_and_email_regen(isolated_settings, test_workbooks: dict[str, Path]):
    app = create_app(isolated_settings)
    with TestClient(app) as client:
        wb_path = test_workbooks["semantic_mismatch"]
        with wb_path.open("rb") as fh:
            up = client.post(
                "/api/v1/upload",
                files={
                    "file": (
                        "semantic_mismatch.xlsx",
                        fh,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
        assert up.status_code == 202
        job_id = up.json()["job_id"]

        job = _wait_for_job(client, job_id)
        assert job["status"] == "completed"
        assert job["overall_status"] == "needs_review"

        res = client.get(f"/api/v1/jobs/{job_id}/result")
        assert res.status_code == 200
        report = res.json()
        assert report["summary"]["missing_columns"] == 2
        assert report["summary"]["additional_columns"] == 2
        assert set(report["column_comparison"]["missing_columns"]) == {
            "Customer_ID",
            "Invoice_Amount",
        }
        assert report["email_draft"]["subject"]

        regen = client.post(f"/api/v1/jobs/{job_id}/regenerate-email")
        assert regen.status_code == 200
        assert "Action Required" in regen.json()["subject"]

        ai_draft = client.post(f"/api/v1/jobs/{job_id}/ai-draft")
        assert ai_draft.status_code == 200
        assert ai_draft.json()["email_draft"]["subject"] == regen.json()["subject"]


def test_invalid_job_id_rejected(isolated_settings):
    app = create_app(isolated_settings)
    with TestClient(app) as client:
        resp = client.get("/api/v1/jobs/..secret")
        assert resp.status_code in {400, 404}
