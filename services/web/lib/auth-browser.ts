type Credentials = { email: string; password: string };
let refreshing: Promise<number> | undefined;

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
