import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { validateEmail, validatePassword } from '../utils/validation';
import Navbar from '../components/Navbar';

type Mode = 'login' | 'forgot' | 'reset' | 'done';

export default function Login() {
  const { signIn, forgotPassword, confirmForgotPassword, configured } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<Mode>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault(); setError('');
    if (!validateEmail(email)) { setError('Enter a valid email address.'); return; }
    setBusy(true);
    try { await signIn(email, password); navigate('/dashboard'); }
    catch (err) { setError(err instanceof Error ? err.message : 'Login failed.'); }
    finally { setBusy(false); }
  }

  async function sendResetCode(e: FormEvent) {
    e.preventDefault(); setError(''); setNotice('');
    if (!validateEmail(email)) { setError('Enter a valid email address.'); return; }
    setBusy(true);
    try {
      await forgotPassword(email);
      setNotice(`Reset code sent to ${email} — check your inbox (and spam).`);
      setMode('reset');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not send a reset code.');
    } finally { setBusy(false); }
  }

  async function resetPassword(e: FormEvent) {
    e.preventDefault(); setError('');
    const pw = validatePassword(newPassword);
    if (!pw.valid) { setError(pw.error ?? 'Invalid password.'); return; }
    if (!code.trim()) { setError('Enter the code from your email.'); return; }
    setBusy(true);
    try {
      await confirmForgotPassword(email, code, newPassword);
      setMode('done');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Password reset failed — check the code and try again.');
    } finally { setBusy(false); }
  }

  function backToLogin() {
    setMode('login'); setError(''); setNotice(''); setCode(''); setNewPassword('');
  }

  return (
    <div className="min-h-screen"><Navbar />
      <main className="mx-auto max-w-md px-4 py-16">
        <div className="card">
          {mode === 'login' && (
            <>
              <h1 className="text-2xl font-bold">Welcome back</h1>
              <p className="mt-1 text-sm text-slate-500">Sign in to your media workspace.</p>
              {!configured && <p className="mt-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-950 dark:text-amber-200">Authentication is not configured yet — set VITE_COGNITO_USER_POOL_ID and VITE_COGNITO_CLIENT_ID (see .env.example). No demo login is provided.</p>}
              <form onSubmit={submit} className="mt-6 space-y-4">
                <div><label className="label" htmlFor="email">Email</label><input id="email" className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></div>
                <div>
                  <label className="label" htmlFor="password">Password</label>
                  <input id="password" className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
                  <div className="mt-1 text-right">
                    <button type="button" className="text-xs font-semibold text-brand-600 hover:underline" onClick={() => { setMode('forgot'); setError(''); }}>Forgot password?</button>
                  </div>
                </div>
                {error && <p className="text-sm text-red-600">{error}</p>}
                <button className="btn-primary w-full" disabled={busy || !configured}>{busy ? 'Signing in…' : 'Sign in'}</button>
              </form>
              <p className="mt-4 text-center text-sm text-slate-500">No account? <Link to="/register" className="font-semibold text-brand-600">Register</Link></p>
            </>
          )}
          {mode === 'forgot' && (
            <>
              <h1 className="text-2xl font-bold">Forgot password</h1>
              <p className="mt-1 text-sm text-slate-500">Enter your email and we’ll send you a reset code.</p>
              <form onSubmit={sendResetCode} className="mt-6 space-y-4">
                <div><label className="label" htmlFor="forgot-email">Email</label><input id="forgot-email" className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></div>
                {error && <p className="text-sm text-red-600">{error}</p>}
                <button className="btn-primary w-full" disabled={busy || !configured}>{busy ? 'Sending…' : 'Send reset code'}</button>
              </form>
              <p className="mt-4 text-center text-sm text-slate-500"><button type="button" className="font-semibold text-brand-600 hover:underline" onClick={backToLogin}>Back to sign in</button></p>
            </>
          )}
          {mode === 'reset' && (
            <>
              <h1 className="text-2xl font-bold">Reset your password</h1>
              <p className="mt-1 text-sm text-slate-500">Enter the code sent to <span className="font-semibold text-slate-700 dark:text-slate-200">{email}</span>, then choose a new password.</p>
              {notice && <p className="mt-4 rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">{notice}</p>}
              <form onSubmit={resetPassword} className="mt-6 space-y-4">
                <div><label className="label" htmlFor="reset-code">Reset code</label><input id="reset-code" className="input" value={code} onChange={(e) => setCode(e.target.value)} placeholder="123456" required /></div>
                <div><label className="label" htmlFor="new-password">New password</label><input id="new-password" className="input" type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required /><p className="mt-1 text-xs text-slate-500">At least 8 characters, with upper-case, lower-case and a number.</p></div>
                {error && <p className="text-sm text-red-600">{error}</p>}
                <button className="btn-primary w-full" disabled={busy || !configured}>{busy ? 'Resetting…' : 'Reset password'}</button>
              </form>
              <p className="mt-4 text-center text-sm text-slate-500">Didn’t get a code? <button type="button" className="font-semibold text-brand-600 hover:underline" onClick={sendResetCode}>Resend code</button> · <button type="button" className="font-semibold text-brand-600 hover:underline" onClick={backToLogin}>Back to sign in</button></p>
            </>
          )}
          {mode === 'done' && (
            <>
              <h1 className="text-2xl font-bold">Password reset</h1>
              <p className="mt-4 rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">Your password was changed. Sign in with your new password.</p>
              <button className="btn-primary mt-6 w-full" onClick={() => { setPassword(''); backToLogin(); }}>Back to sign in</button>
            </>
          )}
        </div>
      </main>
    </div>
  );
}
