import { Amplify } from 'aws-amplify';
import { fetchAuthSession, getCurrentUser, signIn, signOut, signUp, confirmSignUp, resendSignUpCode } from 'aws-amplify/auth';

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
    return { username: user.username, userId: user.userId };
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

export async function logout() {
  await signOut();
}
