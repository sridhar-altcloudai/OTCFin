"""Provider-independent AI discrepancy analyzer with strict Pydantic output validation.

Security & privacy design:
- Never sends the full Excel workbook to an LLM.
- Sends only column definitions, unmatched headers, masked format examples, rule
  descriptions, and aggregated Python validation counts.
- Never overrides deterministic Python validation counts or auto-accepts mappings.
- Falls back cleanly when disabled, unconfigured, or when an LLM call fails.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from typing import Any, Optional

from pydantic import ValidationError

from app.config import Settings
from app.models.validation_models import (
    AIAnalysisPayload,
    AIAnalysisResult,
    ColumnComparison,
    ReferenceTemplate,
    ValidationSummary,
)


logger = logging.getLogger(__name__)


_SYSTEM_PROMPT = """You are a financial data-quality analyst assisting an operations team.
You receive ONLY metadata and aggregated Python validation counts (never full spreadsheets).
Your job is strictly advisory:
1. Suggest possible semantic mappings between unmatched uploaded columns and missing reference columns.
2. Explain discrepancies clearly and concisely.
3. Note why additional columns may not match the reference template.
4. Provide 2-5 concise bullet highlights suitable for a client correction email.

Rules:
- Never invent new validation rules or change numeric counts.
- Never mark suggested mappings as confirmed or automatically applied.
- Do not fabricate client names, deadlines, or commitments.
- Respond ONLY with valid JSON matching this schema:
{
  "mapping_suggestions": [
    {
      "uploaded_column": "string",
      "suggested_reference_column": "string",
      "confidence": "high|medium|low",
      "reasoning": "string"
    }
  ],
  "discrepancy_summary": "string",
  "additional_column_notes": ["string"],
  "email_highlights": ["string"]
}
"""


def build_ai_context(
    *,
    template: ReferenceTemplate,
    column_comparison: ColumnComparison,
    summary: ValidationSummary,
    masked_samples_by_additional_col: dict[str, list[str]],
) -> dict[str, Any]:
    """Construct the minimal, privacy-safe payload sent to an LLM."""
    rule_descriptions = [
        {
            "rule_id": r.rule_id,
            "field_name": r.field_name,
            "rule_type": r.rule_type,
            "rule_value": r.rule_value,
            "description": r.error_message,
        }
        for r in template.rules
    ]
    return {
        "template_name": template.name,
        "template_version": template.version,
        "expected_columns": template.expected_columns,
        "column_descriptions": template.column_descriptions,
        "exact_matching_columns": column_comparison.exact_matches,
        "missing_columns": column_comparison.missing_columns,
        "additional_columns": column_comparison.additional_columns,
        "duplicate_headers": column_comparison.duplicate_headers,
        "masked_format_samples_for_additional_columns": {
            k: v for k, v in masked_samples_by_additional_col.items() if k in column_comparison.additional_columns
        },
        "python_validation_summary": {
            "missing_columns": summary.missing_columns,
            "additional_columns": summary.additional_columns,
            "invalid_rows": summary.invalid_rows,
            "total_cell_errors": summary.total_cell_errors,
            "duplicate_records": summary.duplicate_records,
            "structural_errors": summary.structural_errors,
            "warning_count": summary.warning_count,
            "errors_by_column": summary.errors_by_column,
        },
        "rule_descriptions": rule_descriptions,
    }


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON response, stripping optional markdown code fences safely."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("AI response JSON must be an object.")
    return parsed


class AIProvider(ABC):
    """Abstract interface for provider-independent LLM integration."""

    provider_name: str
    model_name: str

    @abstractmethod
    def analyze(self, context: dict[str, Any]) -> AIAnalysisPayload:
        """Analyze discrepancy metadata and return validated structured output."""


class DisabledAIProvider(AIProvider):
    """No-op provider used when AI_ENABLED=false or credentials are missing."""

    provider_name = "disabled"
    model_name = ""

    def analyze(self, context: dict[str, Any]) -> AIAnalysisPayload:
        raise RuntimeError("AI provider is disabled.")


class OpenAICompatibleProvider(AIProvider):
    """Calls any OpenAI-compatible Chat Completions endpoint using stdlib urllib."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "",
        timeout_seconds: int = 30,
        provider_name: str = "openai",
    ) -> None:
        self.api_key = api_key
        self.model_name = model
        self.provider_name = provider_name
        self.timeout_seconds = timeout_seconds
        base = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.endpoint = f"{base}/chat/completions"

    def analyze(self, context: dict[str, Any]) -> AIAnalysisPayload:
        payload: dict[str, Any] = {
            "model": self.model_name,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        "Analyze the following Python validation metadata and return ONLY valid JSON:\n"
                        + json.dumps(context, indent=2)
                    ),
                },
            ],
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        if self.provider_name == "openrouter":
            payload["reasoning"] = {"enabled": True}
            headers["HTTP-Referer"] = "http://localhost"
            headers["X-Title"] = "OTCFin Data Quality Triage"
        else:
            payload["response_format"] = {"type": "json_object"}

        req = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
            body = json.loads(resp.read().decode("utf-8"))

        content = body["choices"][0]["message"]["content"]
        return AIAnalysisPayload.model_validate(_extract_json_object(content))


class AnthropicProvider(AIProvider):
    """Calls Anthropic Messages API using stdlib urllib."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "",
        timeout_seconds: int = 30,
    ) -> None:
        self.api_key = api_key
        self.model_name = model
        self.provider_name = "anthropic"
        self.timeout_seconds = timeout_seconds
        base = (base_url or "https://api.anthropic.com/v1").rstrip("/")
        self.endpoint = f"{base}/messages"

    def analyze(self, context: dict[str, Any]) -> AIAnalysisPayload:
        payload = {
            "model": self.model_name,
            "max_tokens": 1200,
            "temperature": 0.1,
            "system": _SYSTEM_PROMPT,
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "Analyze the following Python validation metadata and return ONLY JSON:\n"
                        + json.dumps(context, indent=2)
                    ),
                }
            ],
        }
        req = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
            body = json.loads(resp.read().decode("utf-8"))

        content_blocks = body.get("content", [])
        text = "".join(b.get("text", "") for b in content_blocks if b.get("type") == "text")
        return AIAnalysisPayload.model_validate(_extract_json_object(text))


def create_ai_provider(settings: Settings) -> Optional[AIProvider]:
    """Instantiate configured AI provider, or return None when disabled/incomplete."""
    if not settings.ai_enabled:
        return None
    provider = settings.ai_provider.strip().lower()
    api_key = settings.ai_api_key.strip()
    model = settings.ai_model.strip()

    if not provider or not api_key or not model:
        logger.info("AI_ENABLED=true but provider/api_key/model incomplete; running without AI.")
        return None

    if provider == "openrouter":
        return OpenAICompatibleProvider(
            api_key=api_key,
            model=model,
            base_url=settings.ai_base_url or "https://openrouter.ai/api/v1",
            timeout_seconds=settings.ai_timeout_seconds,
            provider_name="openrouter",
        )
    if provider in {"openai", "openai_compatible", "azure_openai", "gemini", "ollama", "vllm"}:
        return OpenAICompatibleProvider(
            api_key=api_key,
            model=model,
            base_url=settings.ai_base_url,
            timeout_seconds=settings.ai_timeout_seconds,
            provider_name=provider,
        )
    if provider == "anthropic":
        return AnthropicProvider(
            api_key=api_key,
            model=model,
            base_url=settings.ai_base_url,
            timeout_seconds=settings.ai_timeout_seconds,
        )

    logger.warning("Unsupported AI_PROVIDER '%s'; falling back to disabled mode.", provider)
    return None


class AIAnalyzerService:
    """Runs semantic discrepancy interpretation safely with deterministic fallback."""

    def __init__(self, provider: Optional[AIProvider] = None) -> None:
        self.provider = provider

    def analyze_discrepancies(
        self,
        *,
        template: ReferenceTemplate,
        column_comparison: ColumnComparison,
        summary: ValidationSummary,
        masked_samples_by_additional_col: dict[str, list[str]],
    ) -> AIAnalysisResult:
        """Analyze only unmatched columns and aggregated discrepancies."""
        if self.provider is None:
            return AIAnalysisResult(
                enabled=False,
                executed=False,
                status_message="AI analysis is disabled; deterministic Python validation completed.",
            )

        has_discrepancy = (
            summary.missing_columns > 0
            or summary.additional_columns > 0
            or summary.invalid_rows > 0
            or summary.structural_errors > 0
            or summary.duplicate_records > 0
        )
        if not has_discrepancy:
            return AIAnalysisResult(
                enabled=True,
                executed=False,
                provider=self.provider.provider_name,
                model=self.provider.model_name,
                status_message="No discrepancies detected; AI analysis was not required.",
            )

        context = build_ai_context(
            template=template,
            column_comparison=column_comparison,
            summary=summary,
            masked_samples_by_additional_col=masked_samples_by_additional_col,
        )
        try:
            payload = self.provider.analyze(context)
            # Filter hallucinated mappings so AI only references actual missing/additional columns
            valid_missing = set(column_comparison.missing_columns)
            valid_extra = set(column_comparison.additional_columns)
            filtered_suggestions = [
                s
                for s in payload.mapping_suggestions
                if s.uploaded_column in valid_extra and s.suggested_reference_column in valid_missing
            ]
            return AIAnalysisResult(
                enabled=True,
                executed=True,
                provider=self.provider.provider_name,
                model=self.provider.model_name,
                status_message="AI discrepancy analysis completed (advisory only).",
                suggestions=filtered_suggestions,
                discrepancy_summary=payload.discrepancy_summary,
                additional_column_notes=payload.additional_column_notes,
                email_highlights=payload.email_highlights,
            )
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValidationError, KeyError, ValueError) as exc:
            logger.warning("AI analysis failed (%s); keeping deterministic report intact.", exc)
            return AIAnalysisResult(
                enabled=True,
                executed=False,
                provider=self.provider.provider_name,
                model=self.provider.model_name,
                status_message=(
                    f"AI analysis unavailable ({type(exc).__name__}); "
                    "deterministic Python validation report is unaffected."
                ),
            )
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.exception("Unexpected AI provider error: %s", exc)
            return AIAnalysisResult(
                enabled=True,
                executed=False,
                provider=self.provider.provider_name,
                model=self.provider.model_name,
                status_message=(
                    "AI analysis encountered an unexpected error; "
                    "deterministic Python validation report is unaffected."
                ),
            )
