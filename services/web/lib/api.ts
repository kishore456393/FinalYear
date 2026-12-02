import { refreshSession } from "./auth-browser";

export async function request(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("X-CSRF-Protection", "1");
  if (typeof init.body === "string")
    headers.set("Content-Type", "application/json");
  const send = () =>
    fetch("/api/" + path, { ...init, headers, cache: "no-store" });
  let result = await send();
  if (result.status === 401 && (await refreshSession()) === 204)
    result = await send();
  if (result.status === 401) {
    window.location.assign(
      "/login?expired=1&next=" + encodeURIComponent(window.location.pathname),
    );
    throw new Error("Session expired.");
  }
  if (!result.ok) {
    const problem = await result.json().catch(() => ({}));
    throw new Error(
      typeof problem.detail === "string"
        ? problem.detail
        : "The request failed. Try again.",
    );
  }
  return result;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const result = await request(path, init);
  return result.status === 204 ? (undefined as T) : await result.json();
}

export type Employee = {
  id: string;
  code: string;
  name: string;
  department: string;
  consent: boolean;
  is_active: boolean;
  poses: string[];
  captures: { pose: string; quality: number }[];
};
