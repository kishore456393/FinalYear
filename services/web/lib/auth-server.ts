function apiUrl(path: string): URL {
  return new URL(path, process.env.API_ORIGIN ?? "http://127.0.0.1:8000");
}

export const authActions = ["login", "refresh", "logout", "session", "setup"] as const;
type AuthAction = (typeof authActions)[number];

export function isAuthAction(value: string): value is AuthAction {
  return authActions.some((action) => action === value);
}

export function authCookie(action: AuthAction): string | undefined {
  if (action === "login" || action === "setup") return undefined;
  return action === "refresh" ? "refresh_token" : "access_token";
}

export async function callAuthApi(
  action: AuthAction,
  headers: Headers,
  body?: string,
  method?: "GET" | "POST",
): Promise<Response | undefined> {
  try {
    return await fetch(apiUrl(`/auth/${action}`), {
      method: method ?? (action === "session" ? "GET" : "POST"),
      headers,
      body,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(8000),
    });
  } catch {
    return undefined;
  }
}

export function forwardCookie(headers: Headers, name: string, value?: string): void {
  if (value && /^[A-Za-z0-9_.-]{1,4096}$/.test(value)) {
    headers.set("Cookie", `${name}=${value}`);
  }
}
