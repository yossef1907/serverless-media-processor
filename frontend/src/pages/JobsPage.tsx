import { useCallback, useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { api, isApiConfigured } from '../services/api';
import { hasActiveJob, useLivePolling } from '../hooks/useLivePolling';
import type { Job, JobStatus } from '../types';
import JobCard from '../components/JobCard';
import EmptyState from '../components/EmptyState';

const FILTERS: (JobStatus | 'ALL')[] = ['ALL', 'PENDING', 'PROCESSING', 'COMPLETED', 'FAILED', 'UPLOADED', 'RETRYING'];

export default function JobsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [filter, setFilter] = useState<JobStatus | 'ALL'>('ALL');
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError('');
    try { setJobs(await api.listJobs(filter)); }
    catch (e) { setError(e instanceof Error ? e.message : 'Failed to load jobs.'); }
    finally { setLoading(false); }
  }, [filter]);

  useEffect(() => { if (isApiConfigured) load(); else setLoading(false); }, [load]);

  // Live status: while any job is still running, refetch silently
  // every 3 s so rows flip to COMPLETED by themselves.
  const hasActive = hasActiveJob(jobs.map((j) => j.status));
  useLivePolling(hasActive, () => load(true));

  async function retry(jobId: string) {
    try { await api.retryJob(jobId); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Retry failed.'); }
  }

  const visible = jobs.filter((j) => j.originalFilename.toLowerCase().includes(query.toLowerCase()) || j.jobId.toLowerCase().includes(query.toLowerCase()));

  if (!isApiConfigured) return <EmptyState title="Backend not connected" body="Set VITE_API_URL to load real jobs from DynamoDB via the API. No sample jobs are shown." />;

  return (
    <div className="space-y-6 pb-16 md:pb-0">
      <div><h1 className="text-2xl font-bold">Processing Jobs</h1><p className="text-sm text-slate-500">Live status from DynamoDB — updates automatically while jobs are running, no refresh needed. Statuses: Uploaded, Pending, Processing, Completed, Failed, Retrying.</p>{hasActive && <p className="mt-1 flex items-center gap-1 text-xs text-emerald-600"><span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" /> Updating live…</p>}</div>
      <div className="flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <button key={f} onClick={() => setFilter(f)} className={`rounded-full px-3 py-1.5 text-xs font-semibold ${filter === f ? 'bg-brand-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200 dark:bg-slate-900 dark:text-slate-300 dark:ring-slate-700'}`}>{f}</button>
        ))}
      </div>
      <div className="relative"><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" /><input className="input !pl-9" placeholder="Search by filename or job ID…" value={query} onChange={(e) => setQuery(e.target.value)} /></div>
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{error}</p>}
      {loading ? <p className="text-slate-500">Loading jobs…</p> : visible.length === 0 ? <EmptyState title="No jobs match" body="Try a different filter or search, or upload a file from the Upload Center." /> : <div className="space-y-3">{visible.map((j) => <JobCard key={j.jobId} job={j} onRetry={retry} />)}</div>}
      <button className="btn-secondary" onClick={() => load()}>Refresh</button>
    </div>
  );
}
