"use client";

import { useState, type FormEvent } from "react";
import { authPost } from "../lib/auth-browser";
import { Button, Input } from "./ui";

export function SetupForm() {
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    const email = String(data.get("email") ?? "");
    const password = String(data.get("password") ?? "");
    setBusy(true);
    try {
      const response = await fetch("/auth/setup", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1" },
        body: JSON.stringify({ email, password, token: data.get("token") }),
      });
      if (response.status === 204) {
        const status = await authPost("login", { email, password });
        window.location.replace(status === 204 ? "/" : "/login?setup=complete");
        return;
      }
      setNotice(response.status === 429 ? "Too many attempts. Wait a moment and try again." : response.status === 404 ? "Setup is no longer available." : "Setup failed. Check your details and try again.");
    } catch {
      setNotice("Can't reach the setup service. Try again shortly.");
    }
    setBusy(false);
  }
  return <form className="sign-in-form" onSubmit={submit}>
    <label>Email address<Input name="email" type="email" autoComplete="username" maxLength={254} required /></label>
    <label>Password<Input name="password" type="password" autoComplete="new-password" minLength={15} maxLength={128} aria-describedby="setup-password-help" required /></label>
    <small id="setup-password-help">Choose a password with at least 15 characters.</small>
    <label>Setup token<Input name="token" type="password" autoComplete="off" maxLength={512} aria-describedby="setup-token-help" required /></label>
    <small id="setup-token-help">Paste the value after SETUP_TOKEN= from your local configuration, or ask the person who set up this installation.</small>
    {notice && <p role="alert" className="form-notice">{notice}</p>}
    <Button className="primary-button" type="submit" disabled={busy}>Create manager account</Button>
  </form>;
}
