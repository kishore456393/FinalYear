type Credentials = { email: string; password: string };
let refreshing: Promise<number> | undefined;

export function signInMessage(status: number): string {
  switch (status) {
    case 401: return "The email or password is incorrect.";
    case 429: return "Too many attempts. Wait a moment and try again.";
    case 503: return "Sign-in is not set up yet. Ask your administrator to finish first-run setup.";
    // The proxy uses 502 for connection failures, including an upstream 502.
    case 502: return "Can't reach the sign-in service. Try again shortly.";
    default: return "Something went wrong. Try again.";
  }
}

export async function authPost(
  action: "login" | "refresh" | "logout",
  credentials?: Credentials,
): Promise<number> {
  try {
    const response = await fetch(`/auth/${action}`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1" },
      body: credentials ? JSON.stringify(credentials) : undefined,
    });
    return response.status;
  } catch {
    return 502;
  }
}

async function recoverSession(): Promise<number> {
  if (!navigator.locks) return authPost("refresh");
  try {
    return await navigator.locks.request("workplace-manager-refresh", async () => {
      const current = await fetch("/auth/session", { cache: "no-store" });
      return current.status === 200 ? 204 : authPost("refresh");
    });
  } catch {
    return 502;
  }
}

export function refreshSession(): Promise<number> {
  refreshing ??= recoverSession().finally(() => { refreshing = undefined; });
  return refreshing;
}
