import { useEffect, useState } from 'react';
import { api, isApiConfigured } from '../services/api';
import type { DashboardStats } from '../types';
import StatCard from '../components/StatCard';
import EmptyState from '../components/EmptyState';
import { JobsByStatusChart, UploadTrendChart } from '../components/Charts';
import { CheckCircle2, TrendingDown, XCircle } from 'lucide-react';
import { formatBytes } from '../utils/format';

export default function AnalyticsPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [trend, setTrend] = useState<{ date: string; uploads: number; completed: number }[]>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!isApiConfigured) return;
    api.getStats().then(setStats).catch((e) => setError(e instanceof Error ? e.message : 'Failed to load analytics.'));
    // Upload trend is built from the real job list: uploads and
    // completions per day over the last 14 days (never sample data).
    api.listJobs('ALL', 100).then((jobs) => {
      const days: { date: string; uploads: number; completed: number }[] = [];
      const today = new Date();
      for (let i = 13; i >= 0; i--) {
        const d = new Date(today);
        d.setDate(today.getDate() - i);
        days.push({ date: d.toISOString().slice(0, 10), uploads: 0, completed: 0 });
      }
      for (const job of jobs) {
        const day = days.find((x) => x.date === (job.createdAt ?? '').slice(0, 10));
        if (!day) continue;
        day.uploads += 1;
        if (job.status === 'COMPLETED') day.completed += 1;
      }
      setTrend(days);
    }).catch(() => { /* stats card errors are shown; trend stays empty */ });
  }, []);

  if (!isApiConfigured) return <EmptyState title="Backend not connected" body="Analytics are computed from real /stats data. Set VITE_API_URL — no sample charts are shown." />;

  const total = stats?.totalJobs ?? 0;
  const successRate = total ? Math.round(((stats?.completedJobs ?? 0) / total) * 100) : 0;
  const failureRate = total ? Math.round(((stats?.failedJobs ?? 0) / total) * 100) : 0;

  return (
    <div className="space-y-6 pb-16 md:pb-0">
      <div><h1 className="text-2xl font-bold">Analytics</h1><p className="text-sm text-slate-500">Real usage, computed from your jobs — not sample data.</p></div>
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{error}</p>}
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard title="Success rate" value={`${successRate}%`} icon={CheckCircle2} />
        <StatCard title="Failure rate" value={`${failureRate}%`} icon={XCircle} tone="text-red-600 bg-red-50 dark:bg-red-900/30" />
        <StatCard title="Compression savings" value={formatBytes(stats?.totalSavingsBytes)} subtitle={`${stats?.savingsPercent ?? 0}% average`} icon={TrendingDown} tone="text-emerald-600 bg-emerald-50 dark:bg-emerald-900/30" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card"><h2 className="font-semibold">Upload trend</h2><div className="mt-2"><UploadTrendChart data={trend} /></div></div>
        <div className="card"><h2 className="font-semibold">Jobs by status</h2><div className="mt-2"><JobsByStatusChart data={stats ? [{ status: 'Completed', count: stats.completedJobs }, { status: 'Pending', count: stats.pendingJobs }, { status: 'Failed', count: stats.failedJobs }] : []} /></div></div>
      </div>
    </div>
  );
}
