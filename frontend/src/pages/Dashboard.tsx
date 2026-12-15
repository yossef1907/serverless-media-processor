import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Clock, Files, HardDrive, TrendingDown, Upload } from 'lucide-react';
import { api, isApiConfigured } from '../services/api';
import type { DashboardStats, Job } from '../types';
import StatCard from '../components/StatCard';
import JobCard from '../components/JobCard';
import EmptyState from '../components/EmptyState';
import { buildUploadTrend, formatBytes } from '../utils/format';
import { JobsByStatusChart, UploadTrendChart } from '../components/Charts';

export default function Dashboard() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!isApiConfigured) { setLoading(false); return; }
    Promise.all([api.getStats(), api.listJobs(undefined, 100)])
      .then(([s, j]) => { setStats(s); setJobs(j); })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load dashboard.'))
      .finally(() => setLoading(false));
  }, []);

  if (!isApiConfigured) return <EmptyState title="Backend not connected" body="Set VITE_API_URL to your deployed API Gateway URL (see .env.example) to load live stats and jobs. Nothing here is simulated." />;

  return (
    <div className="space-y-6 pb-16 md:pb-0">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><h1 className="text-2xl font-bold">Dashboard</h1><p className="text-sm text-slate-500">Your media processing at a glance.</p></div>
        <Link to="/upload" className="btn-primary"><Upload className="h-4 w-4" /> Upload media</Link>
      </div>
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{error}</p>}
      {loading ? <p className="text-slate-500">Loading…</p> : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard title="Total files" value={String(stats?.totalJobs ?? 0)} icon={Files} />
            <StatCard title="Completed" value={String(stats?.completedJobs ?? 0)} icon={CheckCircle2} tone="text-emerald-600 bg-emerald-50 dark:bg-emerald-900/30" />
            <StatCard title="Pending" value={String(stats?.pendingJobs ?? 0)} icon={Clock} tone="text-amber-600 bg-amber-50 dark:bg-amber-900/30" />
            <StatCard title="Failed" value={String(stats?.failedJobs ?? 0)} icon={AlertTriangle} tone="text-red-600 bg-red-50 dark:bg-red-900/30" />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="card"><h2 className="font-semibold">Storage &amp; savings</h2>
              <p className="mt-3 flex items-center gap-2 text-sm"><HardDrive className="h-4 w-4 text-slate-500" /> Original: {formatBytes(stats?.originalBytes)} · Processed: {formatBytes(stats?.processedBytes)}</p>
              <p className="mt-2 flex items-center gap-2 text-sm"><TrendingDown className="h-4 w-4 text-emerald-600" /> {(stats?.savedBytes ?? 0) >= 0
                ? `Saved ${formatBytes(stats?.savedBytes)} (${stats?.savedPercent ?? 0}%)`
                : `Processed output is ${formatBytes(-(stats?.savedBytes ?? 0))} larger than the originals (${Math.abs(stats?.savedPercent ?? 0)}% growth — format conversions can grow files)`}</p>
            </div>
            <div className="card"><h2 className="font-semibold">Jobs by status</h2><div className="mt-2"><JobsByStatusChart data={stats ? Object.entries({ Completed: stats.completedJobs, Pending: stats.pendingJobs, Failed: stats.failedJobs, Processing: stats.processingJobs }).map(([status, count]) => ({ status, count })) : []} /></div></div>
          </div>
          <div className="card"><h2 className="font-semibold">Upload trend</h2><div className="mt-2"><UploadTrendChart data={buildUploadTrend(jobs)} /></div><p className="mt-1 text-xs text-slate-500">Uploads and completions per day over the last 14 days, from your real jobs.</p></div>
          <section>
            <div className="mb-3 flex items-center justify-between"><h2 className="font-semibold">Recent activity</h2><Link to="/jobs" className="text-sm font-semibold text-brand-600">View all jobs</Link></div>
            {jobs.length === 0 ? <EmptyState title="No jobs yet" body="Upload your first file and it will appear here with live status updates." /> : <div className="space-y-3">{jobs.slice(0, 5).map((j) => <JobCard key={j.jobId} job={j} />)}</div>}
          </section>
        </>
      )}
    </div>
  );
}
