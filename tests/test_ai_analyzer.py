"""Tests for AI analyzer disabled mode, structured output, filtering, and failure fallback."""

from __future__ import annotations

from app.models.validation_models import (
    AIAnalysisPayload,
    AIMappingSuggestion,
    ColumnComparison,
    ValidationSummary,
)
from app.services.ai_analyzer import AIAnalyzerService, AIProvider, build_ai_context


class FakeSuccessProvider(AIProvider):
    provider_name = "fake"
    model_name = "fake-1"

    def analyze(self, context):
        return AIAnalysisPayload(
            mapping_suggestions=[
                AIMappingSuggestion(
                    uploaded_column="Client_Ref",
                    suggested_reference_column="Customer_ID",
                    confidence="high",
                    reasoning="Client_Ref contains customer identifier pattern.",
                ),
                # Hallucinated suggestion must be filtered out
                AIMappingSuggestion(
                    uploaded_column="NonExistent",
                    suggested_reference_column="Currency",
                    confidence="low",
                    reasoning="Should be dropped.",
                ),
            ],
            discrepancy_summary="Two headers appear renamed.",
            additional_column_notes=["Total may represent Invoice_Amount."],
            email_highlights=["Confirm mapping for Client_Ref and Total."],
        )


class FakeFailingProvider(AIProvider):
    provider_name = "fake"
    model_name = "fake-fail"

    def analyze(self, context):
        raise TimeoutError("Provider timed out")


def _sample_comparison():
    return ColumnComparison(
        worksheet="Reference_Data",
        exact_matches=["Customer_Name", "Invoice_Number", "Invoice_Date", "Currency"],
        missing_columns=["Customer_ID", "Invoice_Amount"],
        additional_columns=["Client_Ref", "Total"],
    )


def _sample_summary():
    return ValidationSummary(
        exact_matching_columns=4,
        missing_columns=2,
        additional_columns=2,
    )


def test_ai_disabled_mode(reference_template):
    service = AIAnalyzerService(None)
    result = service.analyze_discrepancies(
        template=reference_template,
        column_comparison=_sample_comparison(),
        summary=_sample_summary(),
        masked_samples_by_additional_col={"Client_Ref": ["AAAA-9999"]},
    )
    assert result.enabled is False
    assert result.executed is False
    assert result.suggestions == []


def test_ai_context_excludes_raw_records(reference_template):
    ctx = build_ai_context(
        template=reference_template,
        column_comparison=_sample_comparison(),
        summary=_sample_summary(),
        masked_samples_by_additional_col={"Client_Ref": ["AAAA-9999"], "Region": ["AAAA"]},
    )
    assert "Region" not in ctx["masked_format_samples_for_additional_columns"]
    assert "Client_Ref" in ctx["masked_format_samples_for_additional_columns"]
    assert "rows" not in ctx


def test_ai_success_filters_hallucinations(reference_template):
    service = AIAnalyzerService(FakeSuccessProvider())
    result = service.analyze_discrepancies(
        template=reference_template,
        column_comparison=_sample_comparison(),
        summary=_sample_summary(),
        masked_samples_by_additional_col={"Client_Ref": ["AAAA-9999"]},
    )
    assert result.executed is True
    assert len(result.suggestions) == 1
    assert result.suggestions[0].uploaded_column == "Client_Ref"
    assert result.suggestions[0].suggested_reference_column == "Customer_ID"


def test_ai_failure_falls_back_gracefully(reference_template):
    service = AIAnalyzerService(FakeFailingProvider())
    result = service.analyze_discrepancies(
        template=reference_template,
        column_comparison=_sample_comparison(),
        summary=_sample_summary(),
        masked_samples_by_additional_col={},
    )
    assert result.enabled is True
    assert result.executed is False
    assert "TimeoutError" in result.status_message
