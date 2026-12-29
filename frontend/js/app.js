(() => {
  "use strict";

  const STAGES = [
    "file_uploaded",
    "processing_started",
    "workbook_inspection",
    "python_validation",
    "ai_analysis",
    "report_generated",
  ];

  const state = {
    selectedFile: null,
    activeJobId: null,
    pollTimer: null,
    currentReport: null,
    templateInfo: null,
    activeFilter: "all",
    currentPage: "upload",
  };

  const el = (id) => document.getElementById(id);
  const dropzone = el("dropzone");
  const fileInput = el("file-input");
  const browseBtn = el("browse-btn");
  const uploadBtn = el("upload-btn");
  const clearBtn = el("clear-btn");
  const selectedFileLabel = el("selected-file");
  const uploadError = el("upload-error");
  const uploadProgressWrap = el("upload-progress-wrap");
  const uploadProgressBar = el("upload-progress-bar");
  const uploadProgressPct = el("upload-progress-pct");
  const uploadProgressText = el("upload-progress-text");

  function showToast(msg) {
    const toast = el("toast");
    toast.textContent = msg;
    toast.hidden = false;
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => {
      toast.hidden = true;
    }, 2600);
  }

  function formatBytes(bytes) {
    if (!bytes) return "0 B";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function formatNumber(n) {
    return Number(n || 0).toLocaleString();
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  function setError(msg) {
    if (!msg) {
      uploadError.hidden = true;
      uploadError.textContent = "";
      return;
    }
    uploadError.textContent = msg;
    uploadError.hidden = false;
  }

  // -------------------- 3-PAGE NAVIGATION --------------------
  function navigateTo(page, updateHash = true) {
    if ((page === "validate" || page === "email-draft") && !state.currentReport) {
      page = "upload";
    }
    state.currentPage = page;

    ["upload", "validate", "email-draft"].forEach((p) => {
      const view = el(`page-${p}`);
      const tab = el(`nav-${p}`);
      if (view) view.hidden = p !== page;
      if (tab) tab.classList.toggle("active", p === page);
    });

    if (updateHash) {
      window.location.hash = page;
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function updateNavAvailability() {
    const hasReport = Boolean(state.currentReport);
    el("nav-validate").disabled = !hasReport;
    el("nav-email-draft").disabled = !hasReport;
  }

  document.querySelectorAll(".step-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!btn.disabled) {
        navigateTo(btn.dataset.page);
      }
    });
  });

  window.addEventListener("hashchange", () => {
    const hash = window.location.hash.replace("#", "");
    if (["upload", "validate", "email-draft"].includes(hash)) {
      navigateTo(hash, false);
    }
  });

  el("back-to-upload-btn").addEventListener("click", () => navigateTo("upload"));
  el("back-to-validate-btn").addEventListener("click", () => navigateTo("validate"));

  // Toggle template rules table on Page 2
  el("toggle-rules-btn").addEventListener("click", () => {
    const wrap = el("tpl-rules-wrap");
    wrap.hidden = !wrap.hidden;
    el("toggle-rules-btn").textContent = wrap.hidden ? "Show Rules" : "Hide Rules";
  });

  // -------------------- TEMPLATE & SYSTEM STATUS --------------------
  function renderTemplateRules(tpl) {
    el("tpl-detail-desc").textContent = `${tpl.name} (v${tpl.version}) · Primary worksheet: ${tpl.primary_worksheet} · ${tpl.description}`;
    const tbody = el("tpl-rules-tbody");
    const rules = tpl.rules || [];
    if (rules.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">No rules defined in template.</td></tr>`;
      return;
    }
    tbody.innerHTML = rules
      .map(
        (r) => `
      <tr>
        <td class="mono">${escapeHtml(r.rule_id)}</td>
        <td class="mono">${escapeHtml(r.field_name)}</td>
        <td>${escapeHtml(r.rule_type)}</td>
        <td class="mono">${escapeHtml(r.rule_value || "—")}</td>
        <td>${severityBadge(r.severity)}</td>
        <td>${escapeHtml(r.error_message)}</td>
      </tr>`
      )
      .join("");
  }

  async function loadSystemStatus() {
    try {
      const [healthResp, tplResp] = await Promise.all([
        fetch("/health"),
        fetch("/api/v1/template"),
      ]);
      const health = await healthResp.json();
      const healthBadge = el("health-badge");
      if (healthResp.ok && health.reference_template_ready) {
        healthBadge.textContent = "System Ready";
        healthBadge.className = "badge badge-success";
      } else {
        healthBadge.textContent = "Template Missing";
        healthBadge.className = "badge badge-danger";
      }

      if (tplResp.ok) {
        const tpl = await tplResp.json();
        state.templateInfo = tpl;
        el("tpl-name").textContent = tpl.name;
        el("tpl-version").textContent = `v${tpl.version}`;
        el("tpl-worksheets").textContent = tpl.expected_worksheets.join(", ");
        el("tpl-col-count").textContent = `${tpl.expected_columns.length} columns`;
        el("tpl-rule-count").textContent = `${tpl.rule_count} rules`;
        el("template-status-badge").textContent = tpl.configured ? "Configured" : "Not Configured";

        el("tpl-columns").innerHTML = tpl.expected_columns
          .map((c) => `<span class="chip">${escapeHtml(c)}</span>`)
          .join("");

        renderTemplateRules(tpl);

        const aiBadge = el("ai-mode-badge");
        if (tpl.ai_enabled) {
          aiBadge.textContent = `AI: ${tpl.ai_provider || "enabled"} (${tpl.ai_model || "model"})`;
          aiBadge.className = "badge badge-ai";
          el("ai-step-label").textContent = "AI analysis";
        } else {
          aiBadge.textContent = "AI: Disabled (Python only)";
          aiBadge.className = "badge badge-neutral";
          el("ai-step-label").textContent = "AI analysis (skipped)";
        }
      }
    } catch (_) {
      el("health-badge").textContent = "Offline";
      el("health-badge").className = "badge badge-danger";
    }
  }

  // -------------------- PAGE 1: UPLOAD --------------------
  function handleFileSelected(file) {
    setError("");
    if (!file) {
      state.selectedFile = null;
      selectedFileLabel.textContent = "No file selected";
      uploadBtn.disabled = true;
      clearBtn.hidden = true;
      return;
    }
    if (!file.name.toLowerCase().endsWith(".xlsx")) {
      setError("Only .xlsx Excel workbooks are supported.");
      state.selectedFile = null;
      selectedFileLabel.textContent = "Invalid file type selected";
      uploadBtn.disabled = true;
      clearBtn.hidden = false;
      return;
    }
    state.selectedFile = file;
    selectedFileLabel.textContent = `${file.name} (${formatBytes(file.size)})`;
    uploadBtn.disabled = false;
    clearBtn.hidden = false;
  }

  browseBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    fileInput.click();
  });

  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });

  fileInput.addEventListener("change", () => {
    handleFileSelected(fileInput.files[0] || null);
  });

  ["dragenter", "dragover"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
  });

  ["dragleave", "drop"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
    });
  });

  dropzone.addEventListener("drop", (e) => {
    const files = e.dataTransfer?.files;
    if (files && files.length > 0) {
      handleFileSelected(files[0]);
    }
  });

  clearBtn.addEventListener("click", () => {
    fileInput.value = "";
    handleFileSelected(null);
    uploadProgressWrap.hidden = true;
  });

  uploadBtn.addEventListener("click", () => {
    if (!state.selectedFile) return;
    setError("");
    uploadBtn.disabled = true;
    uploadProgressWrap.hidden = false;
    uploadProgressText.textContent = "Uploading workbook…";
    uploadProgressBar.style.width = "0%";
    uploadProgressPct.textContent = "0%";

    const formData = new FormData();
    formData.append("file", state.selectedFile);

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/v1/upload", true);

    xhr.upload.addEventListener("progress", (e) => {
      if (e.lengthComputable) {
        const pct = Math.round((e.loaded / e.total) * 100);
        uploadProgressBar.style.width = `${pct}%`;
        uploadProgressPct.textContent = `${pct}%`;
      }
    });

    xhr.addEventListener("load", () => {
      uploadBtn.disabled = false;
      let data = {};
      try {
        data = JSON.parse(xhr.responseText || "{}");
      } catch (_) {}

      if (xhr.status >= 200 && xhr.status < 300) {
        uploadProgressText.textContent = "Uploaded successfully";
        uploadProgressBar.style.width = "100%";
        uploadProgressPct.textContent = "100%";
        startPollingJob(data.job_id, data.filename);
        loadJobsHistory();
      } else {
        setError(data.detail || `Upload failed (HTTP ${xhr.status}).`);
        uploadProgressWrap.hidden = true;
      }
    });

    xhr.addEventListener("error", () => {
      uploadBtn.disabled = false;
      uploadProgressWrap.hidden = true;
      setError("Network error while uploading workbook.");
    });

    xhr.send(formData);
  });

  function updatePipelineUI(job) {
    el("pipeline-section").hidden = false;
    el("job-meta-line").textContent = `Job ID: ${job.job_id} · File: ${job.filename}`;

    const badge = el("job-status-badge");
    badge.textContent = job.status.toUpperCase();
    if (job.status === "completed") badge.className = "badge badge-success";
    else if (job.status === "failed") badge.className = "badge badge-danger";
    else badge.className = "badge badge-info";

    const currentIdx = STAGES.indexOf(job.stage);
    const items = el("pipeline-steps").querySelectorAll(".pipe-step");
    items.forEach((li, idx) => {
      li.classList.remove("done", "active", "error");
      if (job.status === "failed") {
        if (idx <= Math.max(currentIdx, 0)) li.classList.add("error");
      } else if (job.status === "completed" || idx < currentIdx) {
        li.classList.add("done");
      } else if (idx === currentIdx) {
        li.classList.add("active");
      }
    });

    el("job-progress-bar").style.width = `${job.progress_percent || 0}%`;
    el("job-progress-pct").textContent = `${job.progress_percent || 0}%`;
    if (job.status === "failed") {
      el("job-progress-detail").textContent = job.error_message || "Validation failed.";
    } else if (job.status === "completed") {
      el("job-progress-detail").textContent = `Completed — ${formatNumber(job.rows_processed)} rows processed.`;
    } else {
      el("job-progress-detail").textContent = `Stage: ${job.stage.replace(/_/g, " ")} (${formatNumber(job.rows_processed)} rows so far)`;
    }
  }

  function startPollingJob(jobId, filename) {
    if (state.pollTimer) clearInterval(state.pollTimer);
    state.activeJobId = jobId;
    updatePipelineUI({
      job_id: jobId,
      filename: filename || "workbook.xlsx",
      status: "queued",
      stage: "file_uploaded",
      progress_percent: 5,
      rows_processed: 0,
    });

    const poll = async () => {
      try {
        const resp = await fetch(`/api/v1/jobs/${encodeURIComponent(jobId)}`);
        if (!resp.ok) return;
        const job = await resp.json();
        updatePipelineUI(job);

        if (job.status === "completed") {
          clearInterval(state.pollTimer);
          state.pollTimer = null;
          await fetchAndRenderReport(jobId, "validate");
          loadJobsHistory();
        } else if (job.status === "failed") {
          clearInterval(state.pollTimer);
          state.pollTimer = null;
          setError(job.error_message || "Validation job failed.");
          loadJobsHistory();
        }
      } catch (_) {}
    };

    poll();
    state.pollTimer = setInterval(poll, 700);
  }

  async function fetchAndRenderReport(jobId, targetPage = "validate") {
    const resp = await fetch(`/api/v1/jobs/${encodeURIComponent(jobId)}/result`);
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      setError(err.detail || "Could not load validation report.");
      return;
    }
    const report = await resp.json();
    state.activeJobId = jobId;
    state.currentReport = report;
    renderReport(report);
    updateNavAvailability();
    if (targetPage) {
      navigateTo(targetPage);
    }
  }

  // -------------------- PAGE 2: VALIDATE (TEMPLATE + RAW DISCREPANCIES) --------------------
  function renderChipList(containerId, items, cssClass, emptyText) {
    const wrap = el(containerId);
    if (!items || items.length === 0) {
      wrap.innerHTML = `<span class="hint">${escapeHtml(emptyText)}</span>`;
      return;
    }
    wrap.innerHTML = items
      .map((item) => `<span class="chip ${cssClass}">${escapeHtml(item)}</span>`)
      .join("");
  }

  function severityBadge(sev) {
    if (sev === "error") return `<span class="badge badge-danger">ERROR</span>`;
    if (sev === "warning") return `<span class="badge badge-warn">WARNING</span>`;
    return `<span class="badge badge-info">INFO</span>`;
  }

  function renderFindingsTable() {
    const report = state.currentReport;
    const tbody = el("findings-tbody");
    if (!report) return;

    const structural = report.structural_findings || [];
    const rows = report.row_findings || [];
    let combined = [...structural, ...rows];

    if (state.activeFilter === "structural") {
      combined = combined.filter((f) => ["structural", "schema"].includes(f.category));
    } else if (state.activeFilter === "row") {
      combined = combined.filter((f) => ["cell_error", "duplicate", "cross_column"].includes(f.category));
    } else if (state.activeFilter === "warning") {
      combined = combined.filter((f) => f.severity === "warning");
    }

    if (combined.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-cell">No findings match the current filter.</td></tr>`;
      return;
    }

    tbody.innerHTML = combined
      .map(
        (f) => `
      <tr>
        <td>${escapeHtml(f.worksheet)}</td>
        <td class="mono">${f.row_number != null ? escapeHtml(f.row_number) : "—"}</td>
        <td class="mono">${escapeHtml(f.column || "—")}</td>
        <td>${escapeHtml(f.expected_condition)}<div class="hint" style="margin-top:0.2rem">${escapeHtml(f.explanation)}</div></td>
        <td class="mono">${escapeHtml(f.actual_value != null ? f.actual_value : "<empty>")}</td>
        <td>${escapeHtml(String(f.category).replace(/_/g, " "))}</td>
        <td>${severityBadge(f.severity)}</td>
      </tr>`
      )
      .join("");
  }

  function renderReport(report) {
    const s = report.summary;
    const comp = report.column_comparison;
    el("report-subtitle").textContent = `${report.workbook.filename} · ${report.template.name} (v${report.template.version})`;
    el("email-page-subtitle").textContent = `Workbook: ${report.workbook.filename} · Only discrepancy metadata & aggregated counts are shared with AI`;

    const overall = el("overall-status-badge");
    overall.textContent = report.overall_status.replace(/_/g, " ").toUpperCase();
    if (report.overall_status === "pass") overall.className = "badge badge-success";
    else if (report.overall_status === "pass_with_warnings") overall.className = "badge badge-warn";
    else overall.className = "badge badge-danger";

    el("kpi-rows").textContent = formatNumber(report.workbook.rows_processed);
    el("kpi-exact").textContent = formatNumber(s.exact_matching_columns);
    el("kpi-missing").textContent = formatNumber(s.missing_columns);
    el("kpi-extra").textContent = formatNumber(s.additional_columns);
    el("kpi-invalid").textContent = formatNumber(s.invalid_rows);
    el("kpi-findings").textContent = formatNumber(s.total_findings);

    renderChipList("matched-cols-chips", comp.exact_matches, "chip-match", "None");
    renderChipList("missing-cols-chips", comp.missing_columns, "chip-missing", "None");
    renderChipList("extra-cols-chips", comp.additional_columns, "chip-extra", "None");

    const truncNote = el("truncation-note");
    if (s.findings_truncated) {
      truncNote.hidden = false;
      truncNote.textContent = `Showing ${formatNumber(s.sampled_findings_count)} sample findings out of ${formatNumber(s.total_findings)} total findings. All aggregate counts above are exact.`;
    } else {
      truncNote.hidden = true;
    }

    const m = report.metrics;
    el("metrics-line").textContent = m
      ? `Processed in ${m.processing_time_seconds.toFixed(3)}s (${formatNumber(Math.round(m.rows_per_second))} rows/sec) · Duplicate tracker: ${m.duplicate_backend} · ${report.workbook.formula_note}`
      : report.workbook.formula_note;

    renderFindingsTable();
    renderAIPage(report);
  }

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.activeFilter = btn.dataset.filter;
      renderFindingsTable();
    });
  });

  // -------------------- PAGE 3: AI REVIEW & EMAIL DRAFT --------------------
  function renderAIPage(report) {
    const s = report.summary;
    const comp = report.column_comparison;

    el("sent-to-ai-summary").innerHTML = `
      <div class="kpi-card">
        <span class="kpi-label">Missing Columns</span>
        <strong class="kpi-value kpi-danger">${formatNumber(s.missing_columns)}</strong>
        <span class="hint">${escapeHtml(comp.missing_columns.join(", ") || "None")}</span>
      </div>
      <div class="kpi-card">
        <span class="kpi-label">Additional Columns</span>
        <strong class="kpi-value kpi-warn">${formatNumber(s.additional_columns)}</strong>
        <span class="hint">${escapeHtml(comp.additional_columns.join(", ") || "None")}</span>
      </div>
      <div class="kpi-card">
        <span class="kpi-label">Invalid Rows / Errors</span>
        <strong class="kpi-value kpi-danger">${formatNumber(s.invalid_rows)} / ${formatNumber(s.total_cell_errors)}</strong>
        <span class="hint">${formatNumber(s.duplicate_records)} duplicates</span>
      </div>
      <div class="kpi-card">
        <span class="kpi-label">Columns With Errors</span>
        <strong class="kpi-value">${formatNumber(Object.keys(s.errors_by_column || {}).length)}</strong>
        <span class="hint">${escapeHtml(Object.keys(s.errors_by_column || {}).join(", ") || "None")}</span>
      </div>
    `;

    const ai = report.ai_analysis || {};
    el("ai-status-msg").textContent = ai.status_message || "AI analysis disabled.";
    const aiBody = el("ai-suggestions-body");
    const suggestions = report.ai_suggestions || [];

    const parts = [];
    if (ai.discrepancy_summary) {
      parts.push(`<p style="margin:0">${escapeHtml(ai.discrepancy_summary)}</p>`);
    }
    if (suggestions.length > 0) {
      suggestions.forEach((sug) => {
        parts.push(`
          <div class="ai-mapping-card">
            <div class="ai-mapping-title">
              ${escapeHtml(sug.uploaded_column)} → ${escapeHtml(sug.suggested_reference_column)}
              <span class="badge badge-ai" style="margin-left:0.4rem">${escapeHtml(sug.confidence)} confidence</span>
            </div>
            <p style="margin:0.2rem 0">${escapeHtml(sug.reasoning)}</p>
            <p class="hint" style="margin:0.25rem 0 0">${escapeHtml(sug.validation_note)}</p>
          </div>`);
      });
    } else if (!ai.discrepancy_summary) {
      parts.push(
        `<p class="hint" style="margin:0">No AI mapping suggestions yet. Click "Send Discrepancies to AI & Draft Email" or "Regenerate with AI" to run analysis.</p>`
      );
    }
    if (ai.additional_column_notes && ai.additional_column_notes.length > 0) {
      parts.push(
        `<div><strong>Additional Column Notes:</strong><ul style="margin:0.35rem 0 0">${ai.additional_column_notes.map((n) => `<li>${escapeHtml(n)}</li>`).join("")}</ul></div>`
      );
    }
    aiBody.innerHTML = parts.join("");

    const draft = report.email_draft;
    if (draft) {
      el("email-subject").value = draft.subject || "";
      el("email-body").value = draft.body || "";
      el("email-meta").textContent = `Generated by: ${draft.generated_by.replace(/_/g, " ")} · ${draft.notes}`;
    }
  }

  async function triggerAIDraft(navigateAfter = false) {
    if (!state.activeJobId) return;
    const sendBtn = el("send-to-ai-btn");
    const regenBtn = el("regen-email-btn");
    const banner = el("ai-loading-banner");

    sendBtn.disabled = true;
    regenBtn.disabled = true;
    if (navigateAfter) {
      navigateTo("email-draft");
    }
    banner.hidden = false;

    try {
      const resp = await fetch(`/api/v1/jobs/${encodeURIComponent(state.activeJobId)}/ai-draft`, {
        method: "POST",
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        showToast(err.detail || "AI draft request failed");
        return;
      }
      const updatedReport = await resp.json();
      state.currentReport = updatedReport;
      renderAIPage(updatedReport);
      showToast(
        updatedReport.ai_analysis?.executed
          ? "AI analysis and email draft updated"
          : "Deterministic email draft generated"
      );
    } catch (_) {
      showToast("Network error while contacting AI draft endpoint");
    } finally {
      banner.hidden = true;
      sendBtn.disabled = false;
      regenBtn.disabled = false;
    }
  }

  el("send-to-ai-btn").addEventListener("click", () => triggerAIDraft(true));
  el("regen-email-btn").addEventListener("click", () => triggerAIDraft(false));

  async function copyText(text, label) {
    try {
      await navigator.clipboard.writeText(text);
      showToast(`${label} copied to clipboard`);
    } catch (_) {
      showToast(`Unable to copy ${label}`);
    }
  }

  el("copy-subject-btn").addEventListener("click", () => copyText(el("email-subject").value, "Subject"));
  el("copy-body-btn").addEventListener("click", () => copyText(el("email-body").value, "Email body"));

  // -------------------- RECENT JOBS --------------------
  async function loadJobsHistory() {
    try {
      const resp = await fetch("/api/v1/jobs?limit=15");
      if (!resp.ok) return;
      const data = await resp.json();
      const tbody = el("jobs-tbody");
      if (!data.jobs || data.jobs.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">No validation jobs yet.</td></tr>`;
        return;
      }
      tbody.innerHTML = data.jobs
        .map((j) => {
          const outcome = j.overall_status ? j.overall_status.replace(/_/g, " ").toUpperCase() : "—";
          const created = new Date(j.created_at).toLocaleString();
          const btnHtml =
            j.status === "completed"
              ? `<button type="button" class="btn btn-secondary btn-sm view-job-btn" data-job="${escapeHtml(j.job_id)}">Inspect Discrepancies</button>`
              : "—";
          return `
          <tr>
            <td>${escapeHtml(j.filename)}</td>
            <td>${escapeHtml(j.status)}</td>
            <td>${escapeHtml(outcome)}</td>
            <td class="mono">${formatNumber(j.rows_processed)}</td>
            <td>${escapeHtml(created)}</td>
            <td>${btnHtml}</td>
          </tr>`;
        })
        .join("");

      tbody.querySelectorAll(".view-job-btn").forEach((b) => {
        b.addEventListener("click", () => {
          fetchAndRenderReport(b.dataset.job, "validate");
        });
      });
    } catch (_) {}
  }

  el("refresh-jobs-btn").addEventListener("click", loadJobsHistory);

  // Boot
  loadSystemStatus();
  loadJobsHistory();
  updateNavAvailability();
})();
