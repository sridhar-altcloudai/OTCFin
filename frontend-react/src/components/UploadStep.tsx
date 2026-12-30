import { useRef, useState } from "react";
import type { JobResponse, TemplateInfo } from "../types";

interface Props {
  templates: TemplateInfo[];
  selectedTemplateId: string;
  onSelectTemplate: (templateId: string) => void;
  onUploadStart: (file: File) => void;
  uploading: boolean;
  uploadProgress: number;
  activeJob: JobResponse | null;
  error: string | null;
  recentJobs: JobResponse[];
  onOpenJob: (jobId: string) => void;
  onRefreshJobs: () => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function UploadStep({
  templates,
  selectedTemplateId,
  onSelectTemplate,
  onUploadStart,
  uploading,
  uploadProgress,
  activeJob,
  error,
  recentJobs,
  onOpenJob,
  onRefreshJobs,
}: Props) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);

  const activeTemplate = templates.find((t) => t.template_id === selectedTemplateId);

  function pickFile(file: File | undefined) {
    setLocalError(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    if (!file.name.toLowerCase().endsWith(".xlsx")) {
      setLocalError("Only .xlsx Excel workbooks are supported.");
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
  }

  function handleSubmit() {
    if (!selectedFile || !selectedTemplateId) return;
    onUploadStart(selectedFile);
  }

  return (
    <>
      {/* 1. Reference Template Selector */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2>1. Choose Reference Template</h2>
            <p className="subtitle-sm">
              Select the template schema your client Excel submission will be validated against.
            </p>
          </div>
          <span className="badge badge-info">{templates.length} Templates Available</span>
        </div>

        <div className="template-grid">
          {templates.map((tpl) => {
            const isSelected = tpl.template_id === selectedTemplateId;
            return (
              <button
                key={tpl.template_id}
                type="button"
                className={`template-card ${isSelected ? "selected" : ""}`}
                onClick={() => onSelectTemplate(tpl.template_id)}
              >
                <div className="template-card-top">
                  <span className="template-card-title">{tpl.name}</span>
                  <span className={`badge ${isSelected ? "badge-info" : "badge-neutral"}`}>
                    {isSelected ? "Selected" : `v${tpl.version}`}
                  </span>
                </div>
                <p className="template-card-desc">{tpl.description}</p>
                <div className="chip-list">
                  {tpl.expected_columns.map((col) => (
                    <span key={col} className="chip">
                      {col}
                    </span>
                  ))}
                </div>
                <span className="template-card-meta">
                  Sheet: <strong>{tpl.primary_worksheet}</strong> · {tpl.rule_count} rules
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* 2. Excel Upload */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2>2. Upload Client Excel Workbook</h2>
            <p className="subtitle-sm">
              Validating against:{" "}
              <strong>{activeTemplate ? activeTemplate.name : "Select a template"}</strong>
              {activeTemplate ? ` (tab: ${activeTemplate.primary_worksheet})` : ""}
            </p>
          </div>
          <span className="badge badge-neutral">.xlsx only</span>
        </div>

        <div
          className={`dropzone ${dragActive ? "dragover" : ""}`}
          role="button"
          tabIndex={0}
          onClick={() => fileInputRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            pickFile(e.dataTransfer.files?.[0]);
          }}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".xlsx"
            hidden
            onChange={(e) => pickFile(e.target.files?.[0])}
          />
          <div className="dropzone-icon">↑</div>
          <p style={{ margin: 0 }}>
            Drag and drop your <strong>.xlsx</strong> file here, or click to browse
          </p>
          <p className="hint">
            {selectedFile
              ? `${selectedFile.name} (${formatBytes(selectedFile.size)})`
              : "No file selected"}
          </p>
        </div>

        <div className="action-group" style={{ marginTop: "1rem" }}>
          <button
            type="button"
            className="btn btn-primary"
            disabled={!selectedFile || !selectedTemplateId || uploading}
            onClick={handleSubmit}
          >
            {uploading ? "Processing…" : "Upload & Validate →"}
          </button>
          {selectedFile && !uploading && (
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => {
                setSelectedFile(null);
                setLocalError(null);
                if (fileInputRef.current) fileInputRef.current.value = "";
              }}
            >
              Clear
            </button>
          )}
        </div>

        {(uploading || (activeJob && activeJob.status !== "completed")) && (
          <div className="progress-wrap">
            <div className="progress-label">
              <span>
                {activeJob
                  ? `Stage: ${activeJob.stage.replace(/_/g, " ")} (${activeJob.rows_processed.toLocaleString()} rows)`
                  : "Uploading workbook…"}
              </span>
              <span>{activeJob ? activeJob.progress_percent : uploadProgress}%</span>
            </div>
            <div className="progress-track">
              <div
                className="progress-fill"
                style={{ width: `${activeJob ? activeJob.progress_percent : uploadProgress}%` }}
              />
            </div>
          </div>
        )}

        {(localError || error) && (
          <p className="alert alert-error" role="alert">
            {localError || error}
          </p>
        )}
      </section>

      {/* Collapsible Recent Jobs */}
      <section className="card">
        <div className="card-header" style={{ marginBottom: showHistory ? "0.85rem" : 0 }}>
          <div>
            <h2>Recent Validation Jobs ({recentJobs.length})</h2>
            <p className="subtitle-sm">Optional — reopen a completed discrepancy report anytime.</p>
          </div>
          <div className="action-group">
            {showHistory && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={onRefreshJobs}>
                Refresh
              </button>
            )}
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setShowHistory((s) => !s)}
            >
              {showHistory ? "Hide History" : "Show History"}
            </button>
          </div>
        </div>

        {showHistory && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Filename</th>
                  <th>Template</th>
                  <th>Outcome</th>
                  <th>Rows</th>
                  <th>Created</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {recentJobs.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="empty-cell">
                      No validation jobs yet.
                    </td>
                  </tr>
                ) : (
                  recentJobs.map((j) => (
                    <tr key={j.job_id}>
                      <td>{j.filename}</td>
                      <td className="mono">{j.template_id}</td>
                      <td>
                        <span
                          className={`badge ${
                            j.overall_status === "pass"
                              ? "badge-success"
                              : j.overall_status === "pass_with_warnings"
                              ? "badge-warn"
                              : "badge-danger"
                          }`}
                        >
                          {(j.overall_status || j.status).replace(/_/g, " ").toUpperCase()}
                        </span>
                      </td>
                      <td className="mono">{j.rows_processed.toLocaleString()}</td>
                      <td>{new Date(j.created_at).toLocaleString()}</td>
                      <td>
                        {j.status === "completed" ? (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => onOpenJob(j.job_id)}
                          >
                            Open Report
                          </button>
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
