import { Navigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import type { ReactNode } from 'react';

export default function ProtectedRoute({ children }: { children: ReactNode }) {
  const { user, loading, configured } = useAuth();
  if (loading) return <div className="flex min-h-[50vh] items-center justify-center text-slate-500">Loading…</div>;
  if (!configured) return <Navigate to="/login" replace />;
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}
