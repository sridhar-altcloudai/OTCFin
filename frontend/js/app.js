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
    activeFilter: "all",
    aiEnabled: false,
  };

  // DOM refs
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
        state.aiEnabled = Boolean(tpl.ai_enabled);
        el("tpl-name").textContent = tpl.name;
        el("tpl-version").textContent = `v${tpl.version}`;
        el("tpl-worksheets").textContent = tpl.expected_worksheets.join(", ");
        el("tpl-col-count").textContent = `${tpl.expected_columns.length} columns`;
        el("tpl-rule-count").textContent = `${tpl.rule_count} rules`;
        el("template-status-badge").textContent = tpl.configured ? "Configured" : "Not Configured";

        const colWrap = el("tpl-columns");
        colWrap.innerHTML = tpl.expected_columns
          .map((c) => `<span class="chip">${escapeHtml(c)}</span>`)
          .join("");

        const aiBadge = el("ai-mode-badge");
        if (tpl.ai_enabled) {
          aiBadge.textContent = `AI: Enabled (${tpl.ai_provider || "configured"})`;
          aiBadge.className = "badge badge-ai";
          el("ai-step-label").textContent = "AI analysis";
          el("regen-email-btn").hidden = false;
        } else {
          aiBadge.textContent = "AI: Disabled (Python only)";
          aiBadge.className = "badge badge-neutral";
          el("ai-step-label").textContent = "AI analysis (skipped)";
          el("regen-email-btn").hidden = false;
        }
      }
    } catch (err) {
      el("health-badge").textContent = "Offline";
      el("health-badge").className = "badge badge-danger";
    }
  }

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

  // Dropzone wiring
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

  // Upload with XHR for genuine upload progress bar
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
    el("report-container").hidden = true;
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
          await fetchAndRenderReport(jobId);
          loadJobsHistory();
        } else if (job.status === "failed") {
          clearInterval(state.pollTimer);
          state.pollTimer = null;
          setError(job.error_message || "Validation job failed.");
          loadJobsHistory();
        }
      } catch (err) {
        // retry on next tick
      }
    };

    poll();
    state.pollTimer = setInterval(poll, 700);
  }

  async function fetchAndRenderReport(jobId) {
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
  }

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
    el("report-container").hidden = false;

    const s = report.summary;
    const comp = report.column_comparison;
    el("report-subtitle").textContent = `${report.workbook.filename} · ${report.template.name} (v${report.template.version})`;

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

    // AI suggestions (separate section)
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
        `<p class="hint" style="margin:0">No AI mapping suggestions for this job. Deterministic Python validation counts are complete and authoritative.</p>`
      );
    }
    if (ai.additional_column_notes && ai.additional_column_notes.length > 0) {
      parts.push(
        `<div><strong>Additional Column Notes:</strong><ul style="margin:0.35rem 0 0">${ai.additional_column_notes.map((n) => `<li>${escapeHtml(n)}</li>`).join("")}</ul></div>`
      );
    }
    aiBody.innerHTML = parts.join("");

    // Email draft
    const draft = report.email_draft;
    if (draft) {
      el("email-subject").value = draft.subject || "";
      el("email-body").value = draft.body || "";
      el("email-meta").textContent = `Generated by: ${draft.generated_by.replace(/_/g, " ")} · ${draft.notes}`;
    }

    el("report-container").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // Filter tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.activeFilter = btn.dataset.filter;
      renderFindingsTable();
    });
  });

  // Copy buttons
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

  el("regen-email-btn").addEventListener("click", async () => {
    if (!state.activeJobId) return;
    const btn = el("regen-email-btn");
    btn.disabled = true;
    try {
      const resp = await fetch(`/api/v1/jobs/${encodeURIComponent(state.activeJobId)}/regenerate-email`, {
        method: "POST",
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        showToast(err.detail || "Could not regenerate draft");
        return;
      }
      const draft = await resp.json();
      el("email-subject").value = draft.subject;
      el("email-body").value = draft.body;
      el("email-meta").textContent = `Generated by: ${draft.generated_by.replace(/_/g, " ")} · ${draft.notes}`;
      showToast("Email draft regenerated");
    } finally {
      btn.disabled = false;
    }
  });

  // Recent jobs history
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
              ? `<button type="button" class="btn btn-secondary btn-sm view-job-btn" data-job="${escapeHtml(j.job_id)}">View Report</button>`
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
          el("pipeline-section").hidden = true;
          fetchAndRenderReport(b.dataset.job);
        });
      });
    } catch (_) {}
  }

  el("refresh-jobs-btn").addEventListener("click", loadJobsHistory);

  // Boot
  loadSystemStatus();
  loadJobsHistory();
})();
