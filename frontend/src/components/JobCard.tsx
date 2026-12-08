import { AlertCircle, CheckCircle2, Clock, Download, Loader2, RefreshCw } from 'lucide-react';
import type { Job } from '../types';
import { formatBytes, formatDateTime, formatDurationMs, savingsPercent } from '../utils/format';
import { api } from '../services/api';
import { useState } from 'react';

const STATUS_STYLE: Record<string, string> = {
  COMPLETED: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300',
  FAILED: 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300',
  PROCESSING: 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300',
  PENDING: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
  UPLOADED: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  RETRYING: 'bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300',
};

export default function JobCard({ job, onRetry }: { job: Job; onRetry?: (jobId: string) => void }) {
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState('');
  const saving = job.processedSizeBytes ? savingsPercent(job.originalSizeBytes, job.processedSizeBytes) : 0;

  async function handleDownload() {
    setError(''); setDownloading(true);
    try {
      const { files } = await api.getDownloadUrl(job.jobId);
      const target = files.find((f) => f.label !== 'original') ?? files[0];
      if (!target?.url) throw new Error('No downloadable file for this job yet.');
      await api.downloadLocal(target.url, target.filename);
    } catch (e) { setError(e instanceof Error ? e.message : 'Download failed.'); }
    finally { setDownloading(false); }
  }

  return (
    <div className="card">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate font-semibold" title={job.originalFilename}>{job.originalFilename}</p>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            {job.mediaType} · {formatBytes(job.originalSizeBytes)}
            {job.processedSizeBytes ? ` → ${formatBytes(job.processedSizeBytes)} (${saving}% smaller)` : ''}
            {' · '}{formatDateTime(job.createdAt)}
          </p>
        </div>
        <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${STATUS_STYLE[job.status] ?? STATUS_STYLE.UPLOADED}`}>
          {job.status === 'COMPLETED' && <CheckCircle2 className="h-3.5 w-3.5" />}
          {job.status === 'FAILED' && <AlertCircle className="h-3.5 w-3.5" />}
          {job.status === 'PROCESSING' && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
          {job.status === 'PENDING' && <Clock className="h-3.5 w-3.5" />}
          {job.status}
        </span>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-500 dark:text-slate-400">
        <span>Duration: {formatDurationMs(job.durationMs)}</span>
        {job.outputs && <span>Outputs: {job.outputs.map((o) => o.label).join(', ')}</span>}
        {job.errorMessage && <span className="text-red-600 dark:text-red-400">Error: {job.errorMessage}</span>}
      </div>
      <div className="mt-4 flex gap-2">
        {job.status === 'COMPLETED' && (
          <button className="btn-secondary !px-3 !py-1.5 !text-xs" onClick={handleDownload} disabled={downloading}>
            <Download className="h-3.5 w-3.5" /> {downloading ? 'Preparing…' : 'Download'}
          </button>
        )}
        {job.status === 'FAILED' && onRetry && (
          <button className="btn-secondary !px-3 !py-1.5 !text-xs" onClick={() => onRetry(job.jobId)}>
            <RefreshCw className="h-3.5 w-3.5" /> Retry
          </button>
        )}
      </div>
      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
    </div>
  );
}
