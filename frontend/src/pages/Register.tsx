import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { validateEmail, validatePassword } from '../utils/validation';
import Navbar from '../components/Navbar';

export default function Register() {
  const { signUp, confirmSignUp, resendCode, configured } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault(); setError('');
    if (!validateEmail(email)) { setError('Enter a valid email address.'); return; }
    const pw = validatePassword(password);
    if (!pw.valid) { setError(pw.error ?? 'Invalid password.'); return; }
    setBusy(true);
    try { await signUp(email, password); setDone(true); }
    catch (err) { setError(err instanceof Error ? err.message : 'Registration failed.'); }
    finally { setBusy(false); }
  }

  async function submitCode(e: FormEvent) {
    e.preventDefault(); setError('');
    if (!code.trim()) { setError('Enter the verification code from your email.'); return; }
    setBusy(true);
    try { await confirmSignUp(email, code); setConfirmed(true); }
    catch (err) { setError(err instanceof Error ? err.message : 'Verification failed.'); }
    finally { setBusy(false); }
  }

  return (
    <div className="min-h-screen"><Navbar />
      <main className="mx-auto max-w-md px-4 py-16">
        <div className="card">
          <h1 className="text-2xl font-bold">Create your account</h1>
          <p className="mt-1 text-sm text-slate-500">Register with Amazon Cognito — passwords are never stored by this app.</p>
          {!configured && <p className="mt-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-950 dark:text-amber-200">Authentication is not configured yet — set VITE_COGNITO_USER_POOL_ID and VITE_COGNITO_CLIENT_ID (see .env.example).</p>}
          {confirmed ? (
            <div className="mt-6 rounded-xl bg-emerald-50 p-4 text-sm text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">
              Email verified. You can now <button className="font-semibold underline" onClick={() => navigate('/login')}>sign in</button>.
            </div>
          ) : done ? (
            <form onSubmit={submitCode} className="mt-6 space-y-4">
              <p className="rounded-xl bg-emerald-50 p-4 text-sm text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">
                Account created for <strong>{email}</strong>. We sent a verification code to your email — enter it below to activate your account.
              </p>
              <div><label className="label" htmlFor="code">Verification code</label><input id="code" className="input" type="text" inputMode="numeric" value={code} onChange={(e) => setCode(e.target.value)} required /></div>
              {error && <p className="text-sm text-red-600">{error}</p>}
              <button className="btn-primary w-full" disabled={busy}>{busy ? 'Verifying…' : 'Verify email'}</button>
              <button type="button" className="w-full text-center text-sm font-semibold text-brand-600" onClick={async () => { setError(''); try { await resendCode(email); setError(''); } catch (err) { setError(err instanceof Error ? err.message : 'Could not resend the code.'); } }}>Resend code</button>
            </form>
          ) : (
            <form onSubmit={submit} className="mt-6 space-y-4">
              <div><label className="label" htmlFor="email">Email</label><input id="email" className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></div>
              <div><label className="label" htmlFor="password">Password</label><input id="password" className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required /><p className="mt-1 text-xs text-slate-500">At least 8 characters, with upper-case, lower-case and a number.</p></div>
              {error && <p className="text-sm text-red-600">{error}</p>}
              <button className="btn-primary w-full" disabled={busy || !configured}>{busy ? 'Creating account…' : 'Create account'}</button>
            </form>
          )}
          <p className="mt-4 text-center text-sm text-slate-500">Already have an account? <Link to="/login" className="font-semibold text-brand-600">Sign in</Link></p>
        </div>
      </main>
    </div>
  );
}
