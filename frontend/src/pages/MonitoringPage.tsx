import { useEffect, useState } from 'react';
import { Activity, AlertTriangle, Clock, Gauge, Zap } from 'lucide-react';
import { api, isApiConfigured } from '../services/api';
import type { SystemStats } from '../types';
import StatCard from '../components/StatCard';
import EmptyState from '../components/EmptyState';
import { formatDurationMs } from '../utils/format';

/**
 * Monitoring shows ONLY data returned by GET /stats/system (CloudWatch-backed).
 * If the API is missing, it says so — it never invents Lambda/SQS numbers.
 */
export default function MonitoringPage() {
  const [stats, setStats] = useState<SystemStats | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!isApiConfigured) { setLoading(false); return; }
    api.getSystemStats().then(setStats).catch((e) => setError(e instanceof Error ? e.message : 'Failed to load system stats.')).finally(() => setLoading(false));
  }, []);

  if (!isApiConfigured) return <EmptyState title="Monitoring unavailable" body="The backend API is not configured (VITE_API_URL). System metrics come from CloudWatch via GET /stats/system once deployed — no fake metrics are displayed." />;

  return (
    <div className="space-y-6 pb-16 md:pb-0">
      <div><h1 className="text-2xl font-bold">System Monitoring</h1><p className="text-sm text-slate-500">Live CloudWatch-backed metrics. Alarms: Lambda error rate and SQS queue backlog (see infrastructure/template.yaml).</p></div>
      {error && <div className="rounded-xl bg-amber-50 p-4 text-sm text-amber-800 dark:bg-amber-950 dark:text-amber-200">Monitoring endpoint unavailable: {error} — the API may not expose /stats/system yet, or the deployment is not live. No metrics are fabricated.</div>}
      {loading ? <p className="text-slate-500">Loading metrics…</p> : stats ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard title="Lambda invocations" value={String(stats.lambdaInvocations ?? '—')} icon={Zap} />
            <StatCard title="Lambda errors" value={String(stats.lambdaErrors ?? '—')} icon={AlertTriangle} tone="text-red-600 bg-red-50 dark:bg-red-900/30" />
            <StatCard title="Avg duration" value={formatDurationMs(stats.lambdaDurationAvgMs)} icon={Gauge} />
            <StatCard title="SQS available" value={String(stats.sqsMessagesAvailable ?? '—')} subtitle={`${stats.sqsMessagesInFlight ?? '—'} in flight`} icon={Clock} />
          </div>
          <div className="card">
            <h2 className="flex items-center gap-2 font-semibold"><Activity className="h-4 w-4 text-brand-600" /> Queue health</h2>
            <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-3">
              <div><dt className="text-slate-500">Oldest message age</dt><dd className="font-semibold">{stats.sqsOldestMessageAgeSeconds === undefined ? '—' : `${stats.sqsOldestMessageAgeSeconds}s`}</dd></div>
              <div><dt className="text-slate-500">Lambda throttles</dt><dd className="font-semibold">{stats.lambdaThrottles ?? '—'}</dd></div>
              <div><dt className="text-slate-500">Generated at</dt><dd className="font-semibold">{stats.generatedAt ?? '—'}</dd></div>
            </dl>
          </div>
        </>
      ) : !error ? <EmptyState title="No metrics yet" body="The endpoint returned no data. Metrics appear once Lambda/SQS traffic exists." /> : null}
    </div>
  );
}
