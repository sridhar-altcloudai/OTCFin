"""Template metadata endpoints (read-only multi-template registry)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.models.job_models import (
    TemplateInfoResponse,
    TemplateListResponse,
    TemplateRuleSummary,
)


router = APIRouter(prefix="/api/v1", tags=["template"])


def _to_response(template, settings) -> TemplateInfoResponse:
    return TemplateInfoResponse(
        template_id=template.template_id,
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


@router.get("/templates", response_model=TemplateListResponse)
def list_templates(request: Request) -> TemplateListResponse:
    """List all configured reference templates available for validation."""
    registry = getattr(request.app.state, "template_registry", {})
    default_id = getattr(request.app.state, "default_template_id", "")
    settings = request.app.state.settings
    return TemplateListResponse(
        templates=[_to_response(tpl, settings) for tpl in registry.values()],
        default_template_id=default_id,
        ai_enabled=settings.ai_configured,
        ai_provider=settings.ai_provider if settings.ai_configured else None,
        ai_model=settings.ai_model if settings.ai_configured else None,
    )


@router.get("/template", response_model=TemplateInfoResponse)
def get_template_info(request: Request, template_id: str | None = None) -> TemplateInfoResponse:
    """Return metadata and rules for the default or requested reference template."""
    settings = request.app.state.settings
    registry = getattr(request.app.state, "template_registry", {})
    if template_id:
        tpl = registry.get(template_id)
        if tpl is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Template '{template_id}' not found.",
            )
        return _to_response(tpl, settings)

    template = request.app.state.template
    if template is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No reference template is configured.",
        )
    return _to_response(template, settings)
