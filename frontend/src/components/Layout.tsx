import { NavLink, Outlet } from 'react-router-dom';
import { Activity, ArrowLeftRight, BarChart3, Cloud, FolderOpen, LayoutDashboard, ListChecks, Settings, Upload } from 'lucide-react';
import Navbar from './Navbar';

const LINKS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/upload', label: 'Upload', icon: Upload },
  { to: '/convert', label: 'Convert', icon: ArrowLeftRight },
  { to: '/jobs', label: 'Jobs', icon: ListChecks },
  { to: '/library', label: 'Media Library', icon: FolderOpen },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/monitoring', label: 'Monitoring', icon: Activity },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export default function Layout() {
  return (
    <div className="min-h-screen">
      <Navbar />
      <div className="mx-auto flex max-w-7xl gap-6 px-4 py-6 sm:px-6">
        <aside className="hidden w-56 shrink-0 md:block">
          <nav className="sticky top-24 space-y-1">
            {LINKS.map(({ to, label, icon: Icon }) => (
              <NavLink key={to} to={to} className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${isActive ? 'bg-brand-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-900'}`}>
                <Icon className="h-4 w-4" /> {label}
              </NavLink>
            ))}
            <div className="card mt-6 !p-4">
              <div className="flex items-center gap-2 text-sm font-semibold"><Cloud className="h-4 w-4 text-brand-600" /> Serverless</div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">S3 · Lambda · SQS · DynamoDB · Cognito · CloudFront. Pay per use, scales automatically.</p>
            </div>
          </nav>
        </aside>
        <main className="min-w-0 flex-1"><Outlet /></main>
      </div>
      {/* Mobile bottom nav */}
      <nav className="fixed inset-x-0 bottom-0 z-40 flex justify-around border-t border-slate-200 bg-white py-2 dark:border-slate-800 dark:bg-slate-950 md:hidden">
        {LINKS.slice(0, 5).map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} aria-label={label} className={({ isActive }) => `p-2 ${isActive ? 'text-brand-600' : 'text-slate-500'}`}><Icon className="h-5 w-5" /></NavLink>
        ))}
      </nav>
    </div>
  );
}
