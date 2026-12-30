export interface TemplateRule {
  rule_id: string;
  field_name: string;
  rule_type: string;
  rule_value?: string | null;
  severity: "error" | "warning" | "info";
  error_message: string;
  description?: string | null;
}

export interface TemplateInfo {
  template_id: string;
  name: string;
  version: string;
  description: string;
  expected_worksheets: string[];
  primary_worksheet: string;
  expected_columns: string[];
  column_order_matters: boolean;
  allow_additional_columns: boolean;
  rule_count: number;
  sample_record_count: number;
  rules: TemplateRule[];
  configured: boolean;
  ai_enabled: boolean;
  ai_provider?: string | null;
  ai_model?: string | null;
}

export interface TemplateListResponse {
  templates: TemplateInfo[];
  default_template_id: string;
  ai_enabled: boolean;
  ai_provider?: string | null;
  ai_model?: string | null;
}

export interface JobResponse {
  job_id: string;
  filename: string;
  template_id: string;
  status: "uploaded" | "queued" | "processing" | "completed" | "failed";
  stage: string;
  progress_percent: number;
  rows_processed: number;
  file_size_bytes: number;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  error_message?: string | null;
  processing_time_seconds?: number | null;
  overall_status?: string | null;
}

export interface ValidationFinding {
  finding_id: string;
  rule_id?: string | null;
  worksheet: string;
  row_number?: number | null;
  column?: string | null;
  expected_condition: string;
  actual_value?: string | null;
  category: string;
  severity: "error" | "warning" | "info";
  explanation: string;
}

export interface AIMappingSuggestion {
  uploaded_column: string;
  suggested_reference_column: string;
  confidence: string;
  reasoning: string;
  validation_note: string;
}

export interface AIAnalysisResult {
  enabled: boolean;
  executed: boolean;
  provider?: string | null;
  model?: string | null;
  status_message: string;
  suggestions: AIMappingSuggestion[];
  discrepancy_summary: string;
  additional_column_notes: string[];
  email_highlights: string[];
}

export interface EmailDraft {
  subject: string;
  body: string;
  generated_by: string;
  generated_at: string;
  notes: string;
}

export interface ValidationReport {
  job_id: string;
  status: string;
  generated_at: string;
  template: {
    template_id: string;
    name: string;
    version: string;
    primary_worksheet: string;
    expected_columns: string[];
  };
  workbook: {
    filename: string;
    file_size_bytes: number;
    worksheets_found: string[];
    unexpected_worksheets: string[];
    missing_worksheets: string[];
    empty_worksheets: string[];
    sheets_processed: number;
    rows_processed: number;
    empty_rows_skipped: number;
    formula_note: string;
  };
  summary: {
    exact_matching_columns: number;
    missing_columns: number;
    additional_columns: number;
    duplicate_headers: number;
    invalid_rows: number;
    total_cell_errors: number;
    duplicate_records: number;
    structural_errors: number;
    warning_count: number;
    total_findings: number;
    sampled_findings_count: number;
    findings_truncated: boolean;
    errors_by_column: Record<string, number>;
    errors_by_rule: Record<string, number>;
  };
  column_comparison: {
    worksheet: string;
    exact_matches: string[];
    normalized_matches: Record<string, string>;
    missing_columns: string[];
    additional_columns: string[];
    duplicate_headers: string[];
    empty_header_positions: number[];
  };
  structural_findings: ValidationFinding[];
  row_findings: ValidationFinding[];
  ai_analysis: AIAnalysisResult;
  ai_suggestions: AIMappingSuggestion[];
  email_draft?: EmailDraft | null;
  overall_status: "pass" | "pass_with_warnings" | "needs_review" | "failed";
  metrics?: {
    processing_time_seconds: number;
    rows_per_second: number;
    peak_memory_mb?: number | null;
    duplicate_backend: string;
  } | null;
}

export type StepId = "upload" | "validate" | "email";
