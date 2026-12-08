import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Cloud, LogOut, Moon, Sun } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';

export default function Navbar() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const [dark, setDark] = useState(() => document.documentElement.classList.contains('dark'));

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem('smp-theme', dark ? 'dark' : 'light');
  }, [dark]);

  useEffect(() => {
    if (localStorage.getItem('smp-theme') === 'dark') setDark(true);
  }, []);

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-950/90">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <Link to={user ? '/dashboard' : '/'} className="flex items-center gap-2 font-bold">
          <span className="rounded-xl bg-brand-600 p-2 text-white"><Cloud className="h-5 w-5" /></span>
          <span className="hidden sm:inline">Media Processor</span>
          <span className="sm:hidden">SMP</span>
        </Link>
        <div className="flex items-center gap-2">
          <button aria-label="Toggle dark mode" onClick={() => setDark((d) => !d)} className="btn-secondary !px-2.5 !py-2">
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
          {user ? (
            <>
              <span className="hidden max-w-64 truncate text-sm text-slate-500 md:inline" title={user.email ?? user.username}>{user.email ?? user.username}</span>
              <button className="btn-secondary !px-3 !py-2" onClick={async () => { await signOut(); navigate('/'); }}>
                <LogOut className="h-4 w-4" /> Logout
              </button>
            </>
          ) : (
            <>
              <Link to="/login" className="btn-secondary !px-3 !py-2">Login</Link>
              <Link to="/register" className="btn-primary !px-3 !py-2">Get started</Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
