import type { DashboardStats, DownloadFile, Job, JobStatus, PresignedUpload, ProcessingSettings, SystemStats } from '../types';
import { getIdToken } from './auth';

/** Base URL comes only from VITE_API_URL — never hardcoded. */
export const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '');
export const isApiConfigured = Boolean(API_URL && !API_URL.includes('<api-id>'));

export class ApiNotConfiguredError extends Error {
  constructor() { super('Backend API is not configured. Set VITE_API_URL (see .env.example).'); this.name = 'ApiNotConfiguredError'; }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!isApiConfigured) throw new ApiNotConfiguredError();
  const token = await getIdToken();
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.headers ?? {}),
    },
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try { const body = await res.json(); message = body.message ?? body.error ?? message; } catch { /* keep default */ }
    throw new Error(message);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  /** Ask the backend for a presigned S3 PUT URL, then upload directly to S3. */
  async requestUpload(filename: string, contentType: string, sizeBytes: number, settings: ProcessingSettings): Promise<PresignedUpload> {
    // The backend reads `processingOptions` (sizes/format/quality/
    // watermark_text); the form's `settings` shape must be mapped to it.
    // Videos use the video format (MP4/WebM); images use the image format.
    const isVideo = contentType.startsWith('video/') || /\.(mp4|mov|webm)$/i.test(filename);
    const sizes =
      settings.preset === 'thumbnail' ? ['thumbnail']
      : settings.preset === 'medium' ? ['thumbnail', 'medium']
      : ['thumbnail', 'medium', 'large'];
    const format = isVideo
      ? (settings.videoFormat ?? 'mp4')
      : settings.format === 'original' ? undefined : settings.format;
    return request<PresignedUpload>('/uploads', {
      method: 'POST',
      body: JSON.stringify({
        filename,
        contentType,
        sizeBytes,
        processingOptions: {
          sizes,
          ...(format ? { format } : {}),
          quality: settings.quality ?? 80,
          ...(settings.watermarkText ? { watermark_text: settings.watermarkText } : {}),
          ...(isVideo && settings.videoResolution ? { videoResolution: settings.videoResolution } : {}),
        },
      }),
    });
  },

  async uploadToS3(uploadUrl: string, file: File, onProgress?: (pct: number) => void): Promise<void> {
    // fetch has no upload progress; use XHR for a real progress bar.
    await new Promise<void>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('PUT', uploadUrl);
      xhr.setRequestHeader('Content-Type', file.type || 'application/octet-stream');
      xhr.upload.onprogress = (e) => { if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100)); };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) { resolve(); return; }
        // Surface S3's own XML error (e.g. SignatureDoesNotMatch,
        // AccessDenied) instead of just the status code — it names the
        // exact cause. Without this, browser uploads failed silently
        // while jobs sat at UPLOADED and S3 stayed empty.
        const detail = (xhr.responseText || '').replace(/\s+/g, ' ').slice(0, 500);
        reject(new Error(`Upload to S3 failed (${xhr.status})${detail ? `: ${detail}` : ''}`));
      };
      xhr.onerror = () => reject(new Error('Upload failed — network error: the browser could not reach S3 (check CORS / connectivity).'));
      xhr.send(file);
    });
  },

  async listJobs(status?: JobStatus | 'ALL', limit = 50): Promise<Job[]> {
    const q = status && status !== 'ALL' ? `?status=${status}&limit=${limit}` : `?limit=${limit}`;
    const data = await request<{ jobs: Job[] } | Job[]>(`/jobs${q}`);
    return Array.isArray(data) ? data : data.jobs;
  },

  async getJob(jobId: string): Promise<Job> {
    return request<Job>(`/jobs/${encodeURIComponent(jobId)}`);
  },

  async retryJob(jobId: string): Promise<Job> {
    return request<Job>(`/jobs/${encodeURIComponent(jobId)}/retry`, { method: 'POST' });
  },

  async getDownloadUrl(jobId: string, outputKey?: string): Promise<{ files: DownloadFile[] }> {
    const q = outputKey ? `?output=${encodeURIComponent(outputKey)}` : '';
    return request<{ files: DownloadFile[] }>(`/jobs/${encodeURIComponent(jobId)}/download${q}`);
  },

  /** Save a presigned URL straight to the user's device as a file. */
  async downloadLocal(url: string, filename: string): Promise<void> {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`Download failed (${res.status})`);
    const blob = await res.blob();
    const objectUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = objectUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  },

  async getStats(): Promise<DashboardStats> {
    return request<DashboardStats>('/stats');
  },

  async getSystemStats(): Promise<SystemStats> {
    return request<SystemStats>('/stats/system');
  },

  /** Conversion catalog: categories + every conversion with its status. */
  async getConversions(): Promise<import('../types').ConversionCatalog> {
    return request<import('../types').ConversionCatalog>('/conversions');
  },

  /** Ask for a presigned URL for a conversion job (Conversion Center). */
  async requestConversionUpload(
    filename: string, contentType: string, sizeBytes: number,
    conversion: import('../types').ConversionSpec,
  ): Promise<PresignedUpload> {
    return request<PresignedUpload>('/uploads', {
      method: 'POST',
      body: JSON.stringify({
        filename,
        contentType,
        sizeBytes,
        processingOptions: { conversion },
      }),
    });
  },

  /** One ZIP of the processed outputs of the given completed jobs. */
  async downloadZip(jobIds: string[]): Promise<{ url: string; filename: string; fileCount: number }> {
    return request<{ url: string; filename: string; fileCount: number }>('/downloads/zip', {
      method: 'POST',
      body: JSON.stringify({ jobIds }),
    });
  },
};
