import { Amplify } from 'aws-amplify';
import { confirmResetPassword, fetchAuthSession, fetchUserAttributes, getCurrentUser, resetPassword, signIn, signOut, signUp, confirmSignUp, resendSignUpCode } from 'aws-amplify/auth';

/**
 * Cognito configuration — all values come from VITE_ env vars (see .env.example).
 * If they are absent, Amplify is not configured and the app runs in
 * "not configured" mode with a clear empty state instead of fake auth.
 */
export const isAuthConfigured = Boolean(
  import.meta.env.VITE_COGNITO_USER_POOL_ID &&
    import.meta.env.VITE_COGNITO_CLIENT_ID &&
    !String(import.meta.env.VITE_COGNITO_USER_POOL_ID).includes('XXX'),
);

if (isAuthConfigured) {
  Amplify.configure({
    Auth: {
      Cognito: {
        userPoolId: import.meta.env.VITE_COGNITO_USER_POOL_ID as string,
        userPoolClientId: import.meta.env.VITE_COGNITO_CLIENT_ID as string,
      },
    },
  });
}

export async function getIdToken(): Promise<string | null> {
  if (!isAuthConfigured) return null;
  try {
    const session = await fetchAuthSession();
    return session.tokens?.idToken?.toString() ?? null;
  } catch {
    return null;
  }
}

export async function getCurrentUserInfo() {
  if (!isAuthConfigured) return null;
  try {
    const user = await getCurrentUser();
    // Cognito's `username` is the internal sub UUID (e.g.
    // 40fc191c-b0a1-...), not the email — show the email instead.
    // Prefer the verified `email` attribute, fall back to the login
    // id from the last sign-in.
    let email: string | undefined;
    try {
      const attrs = await fetchUserAttributes();
      email = attrs.email ?? undefined;
    } catch { /* fall through to loginId */ }
    email ??= user.signInDetails?.loginId ?? undefined;
    return { username: user.username, userId: user.userId, email };
  } catch {
    return null;
  }
}

export async function login(email: string, password: string) {
  return signIn({ username: email, password });
}

export async function register(email: string, password: string) {
  return signUp({ username: email, password, options: { userAttributes: { email } } });
}

export async function confirmRegistration(email: string, code: string) {
  return confirmSignUp({ username: email, confirmationCode: code.trim() });
}

export async function resendRegistrationCode(email: string) {
  return resendSignUpCode({ username: email });
}

/** Forgot password, step 1: email a reset code to the user. */
export async function requestPasswordReset(email: string) {
  return resetPassword({ username: email });
}

/** Forgot password, step 2: set the new password with the emailed code. */
export async function confirmPasswordReset(email: string, code: string, newPassword: string) {
  return confirmResetPassword({ username: email, confirmationCode: code.trim(), newPassword });
}

export async function logout() {
  await signOut();
}
