import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { getCurrentUserInfo, isAuthConfigured, login, logout, register, confirmRegistration, resendRegistrationCode, requestPasswordReset, confirmPasswordReset } from '../services/auth';

interface AuthState {
  user: { username: string; userId: string; email?: string } | null;
  loading: boolean;
  configured: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string) => Promise<void>;
  confirmSignUp: (email: string, code: string) => Promise<void>;
  resendCode: (email: string) => Promise<void>;
  forgotPassword: (email: string) => Promise<void>;
  confirmForgotPassword: (email: string, code: string, newPassword: string) => Promise<void>;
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

  const forgotPassword = useCallback(async (email: string) => {
    await requestPasswordReset(email);
  }, []);

  const confirmForgotPassword = useCallback(async (email: string, code: string, newPassword: string) => {
    await confirmPasswordReset(email, code, newPassword);
  }, []);

  const signOut = useCallback(async () => {
    await logout();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, loading, configured: isAuthConfigured, signIn, signUp, confirmSignUp, resendCode, forgotPassword, confirmForgotPassword, signOut }), [user, loading, signIn, signUp, confirmSignUp, resendCode, forgotPassword, confirmForgotPassword, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
