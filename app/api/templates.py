"""Template metadata endpoint (read-only)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.models.job_models import TemplateInfoResponse, TemplateRuleSummary


router = APIRouter(prefix="/api/v1", tags=["template"])


@router.get("/template", response_model=TemplateInfoResponse)
def get_template_info(request: Request) -> TemplateInfoResponse:
    """Return metadata and rules for the centrally configured reference Excel template."""
    template = request.app.state.template
    settings = request.app.state.settings
    return TemplateInfoResponse(
        name=template.name,
        version=template.version,
        description=template.description,
        expected_worksheets=template.expected_worksheets,
        primary_worksheet=template.primary_worksheet,
        expected_columns=template.expected_columns,
        column_order_matters=template.column_order_matters,
        allow_additional_columns=template.allow_additional_columns,
        rule_count=len(template.rules),
        sample_record_count=template.sample_record_count,
        rules=[
            TemplateRuleSummary(
                rule_id=r.rule_id,
                field_name=r.field_name,
                rule_type=r.rule_type,
                rule_value=r.rule_value,
                severity=r.severity.value,
                error_message=r.error_message,
                description=r.description,
            )
            for r in template.rules
        ],
        configured=True,
        ai_enabled=settings.ai_configured,
        ai_provider=settings.ai_provider if settings.ai_configured else None,
        ai_model=settings.ai_model if settings.ai_configured else None,
    )
