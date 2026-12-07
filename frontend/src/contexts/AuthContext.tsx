import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { getCurrentUserInfo, isAuthConfigured, login, logout, register, confirmRegistration, resendRegistrationCode } from '../services/auth';

interface AuthState {
  user: { username: string; userId: string } | null;
  loading: boolean;
  configured: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string) => Promise<void>;
  confirmSignUp: (email: string, code: string) => Promise<void>;
  resendCode: (email: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthState['user']>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    getCurrentUserInfo().then((u) => { if (!cancelled) { setUser(u); setLoading(false); } });
    return () => { cancelled = true; };
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    await login(email, password);
    setUser(await getCurrentUserInfo());
  }, []);

  const signUp = useCallback(async (email: string, password: string) => {
    await register(email, password);
  }, []);

  const confirmSignUp = useCallback(async (email: string, code: string) => {
    await confirmRegistration(email, code);
  }, []);

  const resendCode = useCallback(async (email: string) => {
    await resendRegistrationCode(email);
  }, []);

  const signOut = useCallback(async () => {
    await logout();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, loading, configured: isAuthConfigured, signIn, signUp, confirmSignUp, resendCode, signOut }), [user, loading, signIn, signUp, confirmSignUp, resendCode, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
