import { useEffect, useState } from 'react';
import { Download, FileImage, FileVideo } from 'lucide-react';
import { api, isApiConfigured } from '../services/api';
import type { Job } from '../types';
import EmptyState from '../components/EmptyState';
import { formatBytes, savingsPercent } from '../utils/format';

export default function MediaLibrary() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!isApiConfigured) { setLoading(false); return; }
    api.listJobs('COMPLETED', 100).then(setJobs).catch((e) => setError(e instanceof Error ? e.message : 'Failed to load library.')).finally(() => setLoading(false));
  }, []);

  if (!isApiConfigured) return <EmptyState title="Backend not connected" body="Set VITE_API_URL to load your processed media. Previews and downloads use short-lived presigned URLs." />;

  const completed = jobs.filter((j) => j.status === 'COMPLETED');

  return (
    <div className="space-y-6 pb-16 md:pb-0">
      <div><h1 className="text-2xl font-bold">Media Library</h1><p className="text-sm text-slate-500">Completed jobs — original vs processed size, with secure downloads.</p></div>
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{error}</p>}
      {loading ? <p className="text-slate-500">Loading library…</p> : completed.length === 0 ? <EmptyState title="Library is empty" body="Processed files will appear here once a job completes." /> : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {completed.map((job) => {
            const saving = job.processedSizeBytes ? savingsPercent(job.originalSizeBytes, job.processedSizeBytes) : 0;
            return (
              <div key={job.jobId} className="card">
                <div className="flex h-32 items-center justify-center rounded-xl bg-slate-100 dark:bg-slate-800">
                  {job.fileType.startsWith('video') ? <FileVideo className="h-10 w-10 text-violet-500" /> : <FileImage className="h-10 w-10 text-brand-500" />}
                </div>
                <p className="mt-3 truncate font-semibold" title={job.originalFilename}>{job.originalFilename}</p>
                <p className="mt-1 text-xs text-slate-500">Original {formatBytes(job.originalSizeBytes)} → Processed {formatBytes(job.processedSizeBytes)} · {saving}% smaller</p>
                {job.outputs && <p className="mt-1 text-xs text-slate-500">Outputs: {job.outputs.map((o) => o.label).join(', ')}</p>}
                <button className="btn-secondary mt-3 !px-3 !py-1.5 !text-xs" onClick={async () => { const { url } = await api.getDownloadUrl(job.jobId); window.open(url, '_blank', 'noopener'); }}>
                  <Download className="h-3.5 w-3.5" /> Download
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
