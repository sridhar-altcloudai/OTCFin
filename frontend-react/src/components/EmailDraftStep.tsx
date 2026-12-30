import { useEffect, useState } from "react";
import type { ValidationReport } from "../types";

interface Props {
  report: ValidationReport;
  aiLoading: boolean;
  onBack: () => void;
  onRegenerate: () => void;
  onToast: (msg: string) => void;
}

export default function EmailDraftStep({
  report,
  aiLoading,
  onBack,
  onRegenerate,
  onToast,
}: Props) {
  const [subject, setSubject] = useState(report.email_draft?.subject || "");
  const [body, setBody] = useState(report.email_draft?.body || "");

  useEffect(() => {
    setSubject(report.email_draft?.subject || "");
    setBody(report.email_draft?.body || "");
  }, [report.email_draft?.generated_at, report.job_id]);

  async function copy(text: string, label: string) {
    try {
      await navigator.clipboard.writeText(text);
      onToast(`${label} copied to clipboard`);
    } catch {
      onToast(`Unable to copy ${label}`);
    }
  }

  const s = report.summary;
  const comp = report.column_comparison;
  const ai = report.ai_analysis;

  return (
    <>
      <section className="card action-bar">
        <div>
          <h2>AI Review &amp; Correction Email Draft</h2>
          <p className="subtitle-sm">
            Workbook: <strong>{report.workbook.filename}</strong> · Template:{" "}
            <strong>{report.template.name}</strong>
          </p>
        </div>
        <div className="action-group">
          <button type="button" className="btn btn-secondary" onClick={onBack}>
            ← Back to Discrepancies
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={aiLoading}
            onClick={onRegenerate}
          >
            {aiLoading ? "Contacting AI…" : "Regenerate with AI"}
          </button>
        </div>
      </section>

      {aiLoading && (
        <p className="alert alert-info" style={{ margin: 0 }}>
          Sending discrepancy metadata and aggregated counts to AI provider…
        </p>
      )}

      {/* Privacy-safe payload preview */}
      <section className="card">
        <div className="card-header">
          <h2>Discrepancy Summary Sent to AI</h2>
          <span className="badge badge-neutral">No Raw Workbook Rows Sent</span>
        </div>
        <div className="sent-grid">
          <div className="kpi-card">
            <span className="kpi-label">Missing Columns</span>
            <strong className="kpi-value kpi-danger">{s.missing_columns}</strong>
            <span className="hint">{comp.missing_columns.join(", ") || "None"}</span>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Additional Columns</span>
            <strong className="kpi-value kpi-warn">{s.additional_columns}</strong>
            <span className="hint">{comp.additional_columns.join(", ") || "None"}</span>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Invalid Rows / Errors</span>
            <strong className="kpi-value kpi-danger">
              {s.invalid_rows} / {s.total_cell_errors}
            </strong>
            <span className="hint">{s.duplicate_records} duplicate(s)</span>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Columns With Errors</span>
            <strong className="kpi-value">{Object.keys(s.errors_by_column || {}).length}</strong>
            <span className="hint">
              {Object.keys(s.errors_by_column || {}).join(", ") || "None"}
            </span>
          </div>
        </div>
      </section>

      {/* AI Interpretation */}
      <section className="card card-ai">
        <div className="card-header">
          <div>
            <h2>
              AI Interpretation &amp; Suggestions{" "}
              <span className="badge badge-ai">Advisory Only</span>
            </h2>
            <p className="subtitle-sm">{ai.status_message}</p>
          </div>
          {ai.provider && ai.model && (
            <span className="badge badge-neutral">
              {ai.provider} · {ai.model}
            </span>
          )}
        </div>

        {ai.discrepancy_summary && <p style={{ margin: "0 0 0.5rem" }}>{ai.discrepancy_summary}</p>}

        {report.ai_suggestions.length > 0 ? (
          report.ai_suggestions.map((sug, i) => (
            <div key={`${sug.uploaded_column}-${i}`} className="ai-mapping-card">
              <div className="ai-mapping-title">
                {sug.uploaded_column} → {sug.suggested_reference_column}{" "}
                <span className="badge badge-ai" style={{ marginLeft: "0.35rem" }}>
                  {sug.confidence} confidence
                </span>
              </div>
              <p style={{ margin: "0.2rem 0" }}>{sug.reasoning}</p>
              <p className="hint" style={{ margin: 0 }}>
                {sug.validation_note}
              </p>
            </div>
          ))
        ) : (
          !ai.discrepancy_summary && (
            <p className="hint" style={{ margin: 0 }}>
              No AI mapping suggestions for this report. Your deterministic email draft below is
              ready to review and copy.
            </p>
          )
        )}

        {ai.additional_column_notes.length > 0 && (
          <div style={{ marginTop: "0.75rem" }}>
            <strong>Additional Column Notes:</strong>
            <ul style={{ margin: "0.35rem 0 0" }}>
              {ai.additional_column_notes.map((n, idx) => (
                <li key={idx}>{n}</li>
              ))}
            </ul>
          </div>
        )}
      </section>

      {/* Editable Email Draft */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Correction Email Draft (Editable)</h2>
            <p className="subtitle-sm">
              Edit freely if needed, then copy — no emails are sent automatically.
            </p>
          </div>
          <div className="action-group">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => copy(subject, "Subject")}
            >
              Copy Subject
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => copy(body, "Email body")}
            >
              Copy Body
            </button>
          </div>
        </div>

        <div className="email-field">
          <label htmlFor="draft-subject">Subject</label>
          <input
            id="draft-subject"
            type="text"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
          />
        </div>
        <div className="email-field">
          <label htmlFor="draft-body">Email Body</label>
          <textarea
            id="draft-body"
            rows={16}
            value={body}
            onChange={(e) => setBody(e.target.value)}
          />
        </div>
        <p className="hint">
          Generated by:{" "}
          <strong>{(report.email_draft?.generated_by || "deterministic").replace(/_/g, " ")}</strong>{" "}
          · {report.email_draft?.notes}
        </p>
      </section>
    </>
  );
}
