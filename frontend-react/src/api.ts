import type {
  JobResponse,
  TemplateListResponse,
  ValidationReport,
} from "./types";

export async function fetchHealth(): Promise<{
  reference_template_ready: boolean;
  ai_enabled: boolean;
}> {
  const resp = await fetch("/health");
  if (!resp.ok) {
    throw new Error("Health check failed");
  }
  return resp.json();
}

export async function fetchTemplates(): Promise<TemplateListResponse> {
  const resp = await fetch("/api/v1/templates");
  if (!resp.ok) {
    throw new Error("Could not load reference templates.");
  }
  return resp.json();
}

export async function fetchRecentJobs(limit = 10): Promise<JobResponse[]> {
  const resp = await fetch(`/api/v1/jobs?limit=${limit}`);
  if (!resp.ok) return [];
  const data = await resp.json();
  return data.jobs || [];
}

export async function fetchJob(jobId: string): Promise<JobResponse> {
  const resp = await fetch(`/api/v1/jobs/${encodeURIComponent(jobId)}`);
  if (!resp.ok) {
    throw new Error("Failed to fetch job status.");
  }
  return resp.json();
}

export async function fetchJobReport(jobId: string): Promise<ValidationReport> {
  const resp = await fetch(`/api/v1/jobs/${encodeURIComponent(jobId)}/result`);
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error(err.detail || "Could not load validation report.");
  }
  return resp.json();
}

export async function triggerAIDraft(jobId: string): Promise<ValidationReport> {
  const resp = await fetch(
    `/api/v1/jobs/${encodeURIComponent(jobId)}/ai-draft`,
    { method: "POST" }
  );
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error(err.detail || "AI draft request failed.");
  }
  return resp.json();
}

export function uploadWorkbook(
  file: File,
  templateId: string,
  onProgress: (pct: number) => void
): Promise<{ job_id: string; filename: string; template_id: string }> {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("template_id", templateId);

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/v1/upload", true);

    xhr.upload.addEventListener("progress", (e) => {
      if (e.lengthComputable) {
        onProgress(Math.round((e.loaded / e.total) * 100));
      }
    });

    xhr.addEventListener("load", () => {
      let data: Record<string, unknown> = {};
      try {
        data = JSON.parse(xhr.responseText || "{}");
      } catch {
        // ignore JSON parse errors
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve({
          job_id: String(data.job_id),
          filename: String(data.filename),
          template_id: String(data.template_id || templateId),
        });
      } else {
        reject(new Error(String(data.detail || `Upload failed (HTTP ${xhr.status})`)));
      }
    });

    xhr.addEventListener("error", () => {
      reject(new Error("Network error while uploading workbook."));
    });

    xhr.send(formData);
  });
}
