export function formatBytes(bytes?: number | null): string {
  if (bytes === undefined || bytes === null || Number.isNaN(bytes)) return '—';
  if (bytes === 0) return '0 B';
  if (bytes < 0) return `-${formatBytes(-bytes)}`;
  const units = ['B', 'KB', 'MB', 'GB'];
  const i = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  const value = bytes / Math.pow(1024, i);
  return `${value >= 100 ? Math.round(value) : value.toFixed(1)} ${units[i]}`;
}

export function formatDurationMs(ms?: number | null): string {
  if (ms === undefined || ms === null) return '—';
  if (ms < 1000) return `${Math.round(ms)} ms`;
  const s = ms / 1000;
  return s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`;
}

export function formatDateTime(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

export function savingsPercent(original?: number, processed?: number): number {
  if (!original || !processed || original <= 0) return 0;
  return Math.round(((original - processed) / original) * 100);
}

/** Honest before/after label: never calls a larger output "smaller". */
export function sizeChangeLabel(original?: number | null, processed?: number | null): string {
  if (!original || !processed || original <= 0) return '';
  const pct = Math.round(((processed - original) / original) * 100);
  if (pct > 0) return `+${pct}% larger`;
  if (pct < 0) return `${-pct}% smaller`;
  return 'same size';
}

/** Processing duration from the fields the API actually returns. */
export function jobDurationMs(job: {
  processingDurationMs?: number | null;
  processingStartedAt?: string | null;
  createdAt?: string;
  updatedAt?: string;
  status?: string;
}): number | null {
  if (typeof job.processingDurationMs === 'number') return job.processingDurationMs;
  const start = job.processingStartedAt ?? job.createdAt;
  if (start && job.updatedAt && (job.status === 'COMPLETED' || job.status === 'FAILED')) {
    const ms = new Date(job.updatedAt).getTime() - new Date(start).getTime();
    if (Number.isFinite(ms) && ms >= 0) return ms;
  }
  return null;
}

/** Uploads/completions per day for the last `days` days, from real jobs. */
export function buildUploadTrend(
  jobs: { createdAt?: string; status?: string }[],
  days = 14,
): { date: string; uploads: number; completed: number }[] {
  const out: { date: string; uploads: number; completed: number }[] = [];
  const today = new Date();
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(today);
    d.setDate(today.getDate() - i);
    const date = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    out.push({ date, uploads: 0, completed: 0 });
  }
  for (const job of jobs) {
    if (!job.createdAt) continue;
    const local = new Date(job.createdAt);
    if (Number.isNaN(local.getTime())) continue;
    const key = `${local.getFullYear()}-${String(local.getMonth() + 1).padStart(2, '0')}-${String(local.getDate()).padStart(2, '0')}`;
    const day = out.find((x) => x.date === key);
    if (!day) continue;
    day.uploads += 1;
    if (job.status === 'COMPLETED') day.completed += 1;
  }
  return out;
}

export function statusLabel(status: string): string {
  return status.charAt(0) + status.slice(1).toLowerCase();
}

export function isConfigured(): boolean {
  return Boolean(import.meta.env.VITE_API_URL && !String(import.meta.env.VITE_API_URL).includes('<api-id>'));
}
