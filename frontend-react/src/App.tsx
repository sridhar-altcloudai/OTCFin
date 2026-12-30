import { useEffect, useRef, useState } from "react";
import {
  fetchHealth,
  fetchJob,
  fetchJobReport,
  fetchRecentJobs,
  fetchTemplates,
  triggerAIDraft,
  uploadWorkbook,
} from "./api";
import EmailDraftStep from "./components/EmailDraftStep";
import UploadStep from "./components/UploadStep";
import ValidationReportStep from "./components/ValidationReportStep";
import type { JobResponse, StepId, TemplateInfo, ValidationReport } from "./types";

export default function App() {
  const [step, setStep] = useState<StepId>("upload");
  const [systemReady, setSystemReady] = useState<boolean | null>(null);
  const [aiLabel, setAiLabel] = useState("AI: Checking…");
  const [templates, setTemplates] = useState<TemplateInfo[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState("");
  const [recentJobs, setRecentJobs] = useState<JobResponse[]>([]);

  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [activeJob, setActiveJob] = useState<JobResponse | null>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const pollRef = useRef<number | null>(null);

  function showToast(msg: string) {
    setToast(msg);
    window.setTimeout(() => setToast(null), 2600);
  }

  function clearPoll() {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }

  async function refreshJobs() {
    const jobs = await fetchRecentJobs(12);
    setRecentJobs(jobs);
  }

  useEffect(() => {
    (async () => {
      try {
        const [health, tplRes, jobs] = await Promise.all([
          fetchHealth(),
          fetchTemplates(),
          fetchRecentJobs(12),
        ]);
        setSystemReady(health.reference_template_ready);
        setTemplates(tplRes.templates);
        setSelectedTemplateId(tplRes.default_template_id || tplRes.templates[0]?.template_id || "");
        setRecentJobs(jobs);

        if (tplRes.ai_enabled) {
          setAiLabel(`AI: ${tplRes.ai_provider || "enabled"} (${tplRes.ai_model || "model"})`);
        } else {
          setAiLabel("AI: Disabled (Python only)");
        }
      } catch {
        setSystemReady(false);
        setError("Unable to reach backend API.");
      }
    })();

    return () => clearPoll();
  }, []);

  function handleSelectTemplate(templateId: string) {
    setSelectedTemplateId(templateId);
    // Clean slate when switching templates so no stale report leaks into Step 2
    setReport(null);
    setActiveJob(null);
    setError(null);
  }

  async function handleUploadStart(file: File) {
    clearPoll();
    setError(null);
    setReport(null);
    setUploading(true);
    setUploadProgress(0);
    setActiveJob(null);

    try {
      const uploaded = await uploadWorkbook(file, selectedTemplateId, (pct) =>
        setUploadProgress(pct)
      );
      const poll = async () => {
        try {
          const job = await fetchJob(uploaded.job_id);
          setActiveJob(job);
          if (job.status === "completed") {
            clearPoll();
            const rep = await fetchJobReport(uploaded.job_id);
            setReport(rep);
            setSelectedTemplateId(rep.template.template_id);
            setUploading(false);
            setStep("validate");
            refreshJobs();
          } else if (job.status === "failed") {
            clearPoll();
            setUploading(false);
            setError(job.error_message || "Validation job failed.");
            refreshJobs();
          }
        } catch {
          // keep polling briefly
        }
      };

      poll();
      pollRef.current = window.setInterval(poll, 600);
    } catch (err) {
      setUploading(false);
      setError(err instanceof Error ? err.message : "Upload failed.");
    }
  }

  async function handleOpenJob(jobId: string) {
    setError(null);
    try {
      const rep = await fetchJobReport(jobId);
      setReport(rep);
      setSelectedTemplateId(rep.template.template_id);
      setStep("validate");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load report.");
    }
  }

  async function handleSendToAI() {
    if (!report) return;
    setStep("email");
    setAiLoading(true);
    try {
      const updated = await triggerAIDraft(report.job_id);
      setReport(updated);
      showToast(
        updated.ai_analysis.executed
          ? "AI review and email draft updated"
          : "Deterministic email draft ready"
      );
    } catch (err) {
      showToast(err instanceof Error ? err.message : "AI draft failed");
    } finally {
      setAiLoading(false);
    }
  }

  const activeTemplateInfo = templates.find(
    (t) => t.template_id === (report?.template.template_id || selectedTemplateId)
  );

  return (
    <>
      <header className="topbar">
        <div className="container topbar-inner">
          <div className="brand">
            <div className="brand-mark">OT</div>
            <div>
              <h1>OTCFin — Data Quality Triage</h1>
              <p className="subtitle">
                Multi-template Python validation (`python-calamine`) + AI email drafting
              </p>
            </div>
          </div>
          <div className="header-badges">
            <span
              className={`badge ${
                systemReady === true
                  ? "badge-success"
                  : systemReady === false
                  ? "badge-danger"
                  : "badge-neutral"
              }`}
            >
              {systemReady === true
                ? "System Ready"
                : systemReady === false
                ? "Offline / Degraded"
                : "Checking…"}
            </span>
            <span className="badge badge-ai">{aiLabel}</span>
          </div>
        </div>

        <nav className="step-nav" aria-label="Workflow steps">
          <div className="container step-nav-inner">
            <button
              type="button"
              className={`step-pill ${step === "upload" ? "active" : ""}`}
              onClick={() => setStep("upload")}
            >
              <span className="step-num">1</span>
              <span>Select Template &amp; Upload</span>
            </button>
            <span className="step-arrow">→</span>
            <button
              type="button"
              className={`step-pill ${step === "validate" ? "active" : ""}`}
              disabled={!report}
              onClick={() => report && setStep("validate")}
            >
              <span className="step-num">2</span>
              <span>Discrepancy Report</span>
            </button>
            <span className="step-arrow">→</span>
            <button
              type="button"
              className={`step-pill ${step === "email" ? "active" : ""}`}
              disabled={!report}
              onClick={() => report && setStep("email")}
            >
              <span className="step-num">3</span>
              <span>AI Email Draft</span>
            </button>
          </div>
        </nav>
      </header>

      <main className="container main-stack">
        {step === "upload" && (
          <UploadStep
            templates={templates}
            selectedTemplateId={selectedTemplateId}
            onSelectTemplate={handleSelectTemplate}
            onUploadStart={handleUploadStart}
            uploading={uploading}
            uploadProgress={uploadProgress}
            activeJob={activeJob}
            error={error}
            recentJobs={recentJobs}
            onOpenJob={handleOpenJob}
            onRefreshJobs={refreshJobs}
          />
        )}

        {step === "validate" && report && (
          <ValidationReportStep
            report={report}
            templateInfo={activeTemplateInfo}
            onBack={() => setStep("upload")}
            onSendToAI={handleSendToAI}
            aiLoading={aiLoading}
          />
        )}

        {step === "email" && report && (
          <EmailDraftStep
            report={report}
            aiLoading={aiLoading}
            onBack={() => setStep("validate")}
            onRegenerate={handleSendToAI}
            onToast={showToast}
          />
        )}
      </main>

      <footer className="footer">
        <div className="container">
          OTCFin Data-Quality Triage · React + FastAPI + python-calamine · Read-only workbook checks
        </div>
      </footer>

      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </>
  );
}
