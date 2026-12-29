# OTCFin — Data Quality Triage Agent (MVP)

A lightweight, standalone web application for automating initial data-quality validation of client-submitted Excel (`.xlsx`) workbooks using a **hybrid deterministic Python + optional AI** architecture.

- **No frontend framework** — FastAPI serves HTML5, CSS3, and Vanilla JavaScript directly.
- **Deterministic first** — Python + OpenPyXL validate workbook structure, headers, rows, cell rules, and duplicates completely without requiring an LLM API key.
- **Optional advisory AI** — Only unmatched headers, rule descriptions, masked format examples, and aggregated counts are sent to a configured LLM provider. AI never alters Python validation counts or auto-accepts mappings.
- **Human-in-the-loop** — Generates copy-ready correction email drafts. Never sends emails automatically and never modifies uploaded Excel files.

---

## Architecture

```
Browser (HTML5 + CSS3 + Vanilla JS)
   │  Upload .xlsx / Poll Job / View Report / Copy Email
   ▼
FastAPI (app/main.py)
   ├── /api/v1/template         (Read-only reference template metadata)
   ├── /api/v1/upload           (Validation, UUID storage, background job)
   ├── /api/v1/jobs/{id}        (SQLite-backed status & progress)
   ├── /api/v1/jobs/{id}/result (Consolidated ValidationReport JSON)
   └── /health                  (App & template readiness check)
   │
   ▼
Single-Pass Validation Engine (app/services/validation_engine.py)
   1. OpenPyXL read_only=True, data_only=True inspection
   2. Schema & column comparison (exact, missing, extra, duplicate, order)
   3. Streaming row validator (bounded memory + SQLite spill duplicate check)
   4. Result aggregator (exact counts + capped sample findings)
   5. Optional AI analyzer (disabled fallback by default)
   6. Correction email draft generator (deterministic fallback)
```

---

## Quick Start (Docker Compose — Recommended)

```bash
cd data-quality-triage
docker compose up --build
```

Open: **http://127.0.0.1:8000** (if port `8000` is already in use on your machine, run with `HOST_PORT=8010 docker compose up --build` on bash or `$env:HOST_PORT=8010; docker compose up --build` in PowerShell).

Health check: **http://127.0.0.1:8000/health**

Persistent volumes mount:
- `./uploads` — uploaded client workbooks (stored under UUID filenames)
- `./reports` — consolidated JSON validation reports
- `./data` — SQLite job metadata database (`triage.db`)
- `./templates/reference` — configured reference workbook (`otcfin_reference_template.xlsx`)

---

## Quick Start (Local Python 3.11+)

```bash
cd data-quality-triage
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Generate sample reference workbook and test workbooks
python scripts/generate_reference_template.py
python scripts/generate_test_workbooks.py

# Run test suite (works with AI_ENABLED=false, no API key required)
pytest -v

# Start server bound to localhost
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

---

## Configuration

Copy `.env.example` to `.env` to override defaults:

| Variable | Default | Description |
| --- | --- | --- |
| `AI_ENABLED` | `false` | Set `true` to enable advisory LLM analysis |
| `AI_PROVIDER` | *(empty)* | `openai`, `openai_compatible`, `azure_openai`, `gemini`, `ollama`, `vllm`, or `anthropic` |
| `AI_API_KEY` | *(empty)* | Provider API key (never hardcoded) |
| `AI_MODEL` | *(empty)* | Model identifier |
| `AI_BASE_URL` | *(empty)* | Optional custom endpoint URL |
| `MAX_UPLOAD_SIZE_MB` | `100` | Maximum `.xlsx` upload size |
| `MAX_SAMPLE_FINDINGS` | `200` | Max detailed findings stored in report JSON (aggregate counts remain exact) |
| `DUPLICATE_MEMORY_THRESHOLD` | `100000` | Unique keys kept in RAM before spilling to temp SQLite disk index |
| `RETENTION_DAYS` | `7` | Auto-cleanup window for stored uploads/reports on startup |

---

## Sample Reference Workbook & Assumptions

Running `scripts/generate_reference_template.py` creates:

`templates/reference/otcfin_reference_template.xlsx`

Worksheets:
1. **`Reference_Data`** — 12 illustrative customer/invoice rows (`Customer_ID`, `Customer_Name`, `Invoice_Number`, `Invoice_Date`, `Invoice_Amount`, `Currency`). Illustrative only — not an exhaustive list of allowed values.
2. **`Validation_Rules`** — Structured rules (`Rule_ID`, `Field_Name`, `Rule_Type`, `Rule_Value`, `Severity`, `Error_Message`, `Rule_Description`).
3. **`Template_Metadata`** — Template name, version, description, expected client worksheets, expected columns, `column_order_matters`, and `allow_additional_columns`.

> **Assumption documented:** Client-uploaded workbooks are expected to include the `Reference_Data` worksheet (`expected_worksheets=Reference_Data`). They are *not* required to include the reference-only `Validation_Rules` or `Template_Metadata` worksheets.

---

## Test Workbooks Generator

Generate sample QA workbooks (plus configurable large dataset):

```bash
python scripts/generate_test_workbooks.py
# Custom stress-test dataset size:
python scripts/generate_test_workbooks.py --large-rows 100000 --only-large
```

Generates: `valid_invoice.xlsx`, `missing_columns.xlsx`, `additional_columns.xlsx`, `invalid_data.xlsx`, `semantic_mismatch.xlsx`, `duplicate_records.xlsx`, and `large_dataset.xlsx`.

---

## Formula Limitation (`data_only=True`)

OpenPyXL reads workbooks with `read_only=True` and `data_only=True`. If a client workbook contains Excel formulas whose **cached values** were never calculated and saved by Excel/LibreOffice, those cells evaluate to `None` (empty). Inform clients to save calculated values before uploading.

---

## Measured Streaming Performance

Measured inside the Python 3.12 Docker image (`otcfin-triage-app`) using `python-calamine` streaming + Python validation rules on files from `scripts/generate_test_workbooks.py`:

| Rows | `.xlsx` Size | Elapsed Time | Throughput | Peak Python RAM (`tracemalloc`) | Invalid Rows Found |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 350 KB | 0.502 s | 19,940.9 rows/s | 1.08 MB | 20 |
| 100,000 | 3.36 MB | 4.110 s | 24,330.2 rows/s | 10.47 MB | 200 |

When unique values exceed `DUPLICATE_MEMORY_THRESHOLD` (default `100,000`), duplicate tracking spills seamlessly to a temporary disk-backed SQLite index (verified by `pytest`). A full 1,000,000-row stress test has not yet been executed; at ~24,000 rows/s via `python-calamine`, expect roughly 40–45 seconds wall-clock time (plus SQLite duplicate spill overhead).

---

## Security Notes (MVP vs Production)

Implemented for the MVP:
- `.xlsx` extension, ZIP magic header, OOXML structure (`[Content_Types].xml`, `xl/workbook.xml`), CRC integrity, and zip-bomb ratio checks.
- Encrypted/macro execution avoided (read-only parsing; no VBA/external links executed).
- UUID-based storage paths, job-ID regex validation, and path traversal prevention.
- Privacy-safe AI payload (only metadata, masked format samples, and aggregated counts).
- Localhost-only default port binding (`127.0.0.1:8000`).

Required before production deployment:
- Authentication & role-based authorization (SSO/OIDC/API tokens).
- HTTPS/TLS termination and strict network/firewall controls.
- Persistent task queue (e.g., Celery/Redis/SQS) for multi-worker concurrency.
- Object storage (e.g., S3/Azure Blob) with encryption at rest and malware scanning.
- Audit logging and formal data retention/deletion workflows.
