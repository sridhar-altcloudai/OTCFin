import { useMemo, useState } from "react";
import type { TemplateInfo, ValidationReport } from "../types";

interface Props {
  report: ValidationReport;
  templateInfo: TemplateInfo | undefined;
  onBack: () => void;
  onSendToAI: () => void;
  aiLoading: boolean;
}

type SubTab = "discrepancies" | "rules";
type FindingFilter = "all" | "structural" | "row" | "warning";

const PAGE_SIZE = 20;

export default function ValidationReportStep({
  report,
  templateInfo,
  onBack,
  onSendToAI,
  aiLoading,
}: Props) {
  const [subTab, setSubTab] = useState<SubTab>("discrepancies");
  const [filter, setFilter] = useState<FindingFilter>("all");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const allFindings = useMemo(
    () => [...(report.structural_findings || []), ...(report.row_findings || [])],
    [report]
  );

  const filteredFindings = useMemo(() => {
    const q = search.trim().toLowerCase();
    return allFindings.filter((f) => {
      if (filter === "structural" && !["structural", "schema"].includes(f.category)) return false;
      if (filter === "row" && !["cell_error", "duplicate", "cross_column"].includes(f.category))
        return false;
      if (filter === "warning" && f.severity !== "warning") return false;
      if (!q) return true;
      return (
        (f.column || "").toLowerCase().includes(q) ||
        (f.actual_value || "").toLowerCase().includes(q) ||
        f.explanation.toLowerCase().includes(q) ||
        String(f.row_number ?? "").includes(q)
      );
    });
  }, [allFindings, filter, search]);

  const totalPages = Math.max(1, Math.ceil(filteredFindings.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageRows = filteredFindings.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const s = report.summary;
  const comp = report.column_comparison;

  const overallBadgeClass =
    report.overall_status === "pass"
      ? "badge-success"
      : report.overall_status === "pass_with_warnings"
      ? "badge-warn"
      : "badge-danger";

  return (
    <>
      <section className="card action-bar">
        <div>
          <h2>Discrepancy Report — {report.workbook.filename}</h2>
          <p className="subtitle-sm">
            Validated against <strong>{report.template.name}</strong> (v{report.template.version})
            {report.metrics
              ? ` · ${report.metrics.processing_time_seconds.toFixed(3)}s (${Math.round(
                  report.metrics.rows_per_second
                ).toLocaleString()} rows/s)`
              : ""}
          </p>
        </div>
        <div className="action-group">
          <span className={`badge ${overallBadgeClass}`}>
            {report.overall_status.replace(/_/g, " ").toUpperCase()}
          </span>
          <button type="button" className="btn btn-secondary" onClick={onBack}>
            ← Change File / Template
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={onSendToAI}
            disabled={aiLoading}
          >
            {aiLoading ? "Drafting…" : "Send Discrepancies to AI & Draft Email →"}
          </button>
        </div>
      </section>

      {/* Summary KPIs */}
      <section className="card">
        <div className="kpi-grid">
          <div className="kpi-card">
            <span className="kpi-label">Rows Processed</span>
            <strong className="kpi-value">{report.workbook.rows_processed.toLocaleString()}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Matched Columns</span>
            <strong className="kpi-value kpi-success">{s.exact_matching_columns}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Missing Columns</span>
            <strong className="kpi-value kpi-danger">{s.missing_columns}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Additional Columns</span>
            <strong className="kpi-value kpi-warn">{s.additional_columns}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Invalid Rows</span>
            <strong className="kpi-value kpi-danger">{s.invalid_rows.toLocaleString()}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Total Findings</span>
            <strong className="kpi-value">{s.total_findings.toLocaleString()}</strong>
          </div>
        </div>

        <div className="diff-grid">
          <div className="diff-box">
            <h3>Matched Columns</h3>
            <div className="chip-list">
              {comp.exact_matches.length > 0 ? (
                comp.exact_matches.map((c) => (
                  <span key={c} className="chip chip-match">
                    {c}
                  </span>
                ))
              ) : (
                <span className="hint" style={{ margin: 0 }}>
                  None
                </span>
              )}
            </div>
          </div>
          <div className="diff-box">
            <h3>Missing Columns</h3>
            <div className="chip-list">
              {comp.missing_columns.length > 0 ? (
                comp.missing_columns.map((c) => (
                  <span key={c} className="chip chip-missing">
                    {c}
                  </span>
                ))
              ) : (
                <span className="hint" style={{ margin: 0 }}>
                  None
                </span>
              )}
            </div>
          </div>
          <div className="diff-box">
            <h3>Additional Columns</h3>
            <div className="chip-list">
              {comp.additional_columns.length > 0 ? (
                comp.additional_columns.map((c) => (
                  <span key={c} className="chip chip-extra">
                    {c}
                  </span>
                ))
              ) : (
                <span className="hint" style={{ margin: 0 }}>
                  None
                </span>
              )}
            </div>
          </div>
        </div>

        {s.findings_truncated && (
          <p className="alert alert-info">
            Showing {s.sampled_findings_count.toLocaleString()} sample findings out of{" "}
            {s.total_findings.toLocaleString()} total findings. All aggregate counts above are exact.
          </p>
        )}
      </section>

      {/* Clean Tabbed Area: Discrepancies vs Selected Template Rules */}
      <section className="card">
        <div className="card-header">
          <div className="subtabs" role="tablist">
            <button
              type="button"
              role="tab"
              className={`subtab ${subTab === "discrepancies" ? "active" : ""}`}
              onClick={() => setSubTab("discrepancies")}
            >
              Discrepancies ({allFindings.length})
            </button>
            <button
              type="button"
              role="tab"
              className={`subtab ${subTab === "rules" ? "active" : ""}`}
              onClick={() => setSubTab("rules")}
            >
              Template Rules ({templateInfo?.rule_count ?? 0})
            </button>
          </div>
        </div>

        {subTab === "discrepancies" ? (
          <>
            <div className="table-toolbar">
              <div className="filter-pills">
                {(["all", "structural", "row", "warning"] as FindingFilter[]).map((key) => (
                  <button
                    key={key}
                    type="button"
                    className={`filter-pill ${filter === key ? "active" : ""}`}
                    onClick={() => {
                      setFilter(key);
                      setPage(1);
                    }}
                  >
                    {key === "all"
                      ? "All"
                      : key === "structural"
                      ? "Structural / Schema"
                      : key === "row"
                      ? "Row & Cell"
                      : "Warnings"}
                  </button>
                ))}
              </div>
              <input
                type="search"
                className="search-input"
                placeholder="Search column, row, or value…"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
              />
            </div>

            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Worksheet</th>
                    <th>Row</th>
                    <th>Column</th>
                    <th>Expected Condition</th>
                    <th>Actual Value</th>
                    <th>Category</th>
                    <th>Severity</th>
                  </tr>
                </thead>
                <tbody>
                  {pageRows.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="empty-cell">
                        {allFindings.length === 0
                          ? "No discrepancies found — workbook passed all checks!"
                          : "No findings match your current filter/search."}
                      </td>
                    </tr>
                  ) : (
                    pageRows.map((f) => (
                      <tr key={f.finding_id}>
                        <td>{f.worksheet}</td>
                        <td className="mono">{f.row_number ?? "—"}</td>
                        <td className="mono">{f.column ?? "—"}</td>
                        <td>
                          {f.expected_condition}
                          <div className="hint" style={{ marginTop: "0.2rem" }}>
                            {f.explanation}
                          </div>
                        </td>
                        <td className="mono">{f.actual_value ?? "<empty>"}</td>
                        <td>{f.category.replace(/_/g, " ")}</td>
                        <td>
                          <span
                            className={`badge ${
                              f.severity === "error"
                                ? "badge-danger"
                                : f.severity === "warning"
                                ? "badge-warn"
                                : "badge-info"
                            }`}
                          >
                            {f.severity.toUpperCase()}
                          </span>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {filteredFindings.length > PAGE_SIZE && (
              <div className="pagination">
                <span>
                  Page {safePage} of {totalPages} ({filteredFindings.length} items)
                </span>
                <div className="action-group">
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={safePage <= 1}
                    onClick={() => setPage((p) => p - 1)}
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={safePage >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Rule ID</th>
                  <th>Field Name</th>
                  <th>Rule Type</th>
                  <th>Rule Value</th>
                  <th>Severity</th>
                  <th>Error Message</th>
                </tr>
              </thead>
              <tbody>
                {(templateInfo?.rules || []).map((r) => (
                  <tr key={r.rule_id}>
                    <td className="mono">{r.rule_id}</td>
                    <td className="mono">{r.field_name}</td>
                    <td>{r.rule_type}</td>
                    <td className="mono">{r.rule_value || "—"}</td>
                    <td>
                      <span
                        className={`badge ${
                          r.severity === "error"
                            ? "badge-danger"
                            : r.severity === "warning"
                            ? "badge-warn"
                            : "badge-info"
                        }`}
                      >
                        {r.severity.toUpperCase()}
                      </span>
                    </td>
                    <td>{r.error_message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
