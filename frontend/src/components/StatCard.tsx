import type { LucideIcon } from 'lucide-react';

export default function StatCard({ title, value, subtitle, icon: Icon, tone = 'text-brand-600 bg-brand-50 dark:bg-brand-900/30' }: {
  title: string; value: string; subtitle?: string; icon: LucideIcon; tone?: string;
}) {
  return (
    <div className="card flex items-start justify-between">
      <div>
        <p className="text-sm font-medium text-slate-500 dark:text-slate-400">{title}</p>
        <p className="mt-1 text-3xl font-bold tracking-tight">{value}</p>
        {subtitle && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{subtitle}</p>}
      </div>
      <span className={`rounded-xl p-2.5 ${tone}`}><Icon className="h-5 w-5" /></span>
    </div>
  );
}
