"""Job status and template metadata API models."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    """Lifecycle statuses for a validation job."""

    UPLOADED = "uploaded"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ProcessingStage(str, Enum):
    """Fine-grained processing step reported to the frontend."""

    FILE_UPLOADED = "file_uploaded"
    PROCESSING_STARTED = "processing_started"
    WORKBOOK_INSPECTION = "workbook_inspection"
    PYTHON_VALIDATION = "python_validation"
    AI_ANALYSIS = "ai_analysis"
    REPORT_GENERATED = "report_generated"
    FAILED = "failed"


class TemplateRuleSummary(BaseModel):
    """Lightweight read-only view of a reference validation rule for Page 2."""

    rule_id: str
    field_name: str
    rule_type: str
    rule_value: Optional[str] = None
    severity: str
    error_message: str
    description: Optional[str] = None


class TemplateInfoResponse(BaseModel):
    """Read-only summary of a configured reference template."""

    template_id: str = "invoice"
    name: str
    version: str
    description: str
    expected_worksheets: list[str]
    primary_worksheet: str
    expected_columns: list[str]
    column_order_matters: bool
    allow_additional_columns: bool
    rule_count: int
    sample_record_count: int = 0
    rules: list[TemplateRuleSummary] = Field(default_factory=list)
    configured: bool = True
    ai_enabled: bool = False
    ai_provider: Optional[str] = None
    ai_model: Optional[str] = None


class TemplateListResponse(BaseModel):
    """List of all available reference templates."""

    templates: list[TemplateInfoResponse]
    default_template_id: str
    ai_enabled: bool = False
    ai_provider: Optional[str] = None
    ai_model: Optional[str] = None


class UploadResponse(BaseModel):
    """Response returned immediately after accepting an Excel upload."""

    job_id: str
    filename: str
    template_id: str = "invoice"
    status: JobStatus
    stage: ProcessingStage
    file_size_bytes: int
    created_at: datetime
    message: str = "Workbook uploaded and queued for validation."


class JobResponse(BaseModel):
    """Status snapshot for a validation job."""

    job_id: str
    filename: str
    template_id: str = "invoice"
    status: JobStatus
    stage: ProcessingStage
    progress_percent: int = Field(default=0, ge=0, le=100)
    rows_processed: int = 0
    file_size_bytes: int = 0
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    processing_time_seconds: Optional[float] = None
    overall_status: Optional[str] = None


class JobListResponse(BaseModel):
    """Paginated/recent list of jobs."""

    jobs: list[JobResponse]
    total: int
