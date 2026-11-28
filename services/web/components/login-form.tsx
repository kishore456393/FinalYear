"use client";

import { useEffect, useState, type FormEvent } from "react";

import { authPost, refreshSession } from "../lib/auth-browser";
import { Button, Input } from "./ui";

type Props = { destination: string; resume: boolean; expired: boolean };

export function LoginForm({ destination, resume, expired }: Props) {
  const [busy, setBusy] = useState(resume);
  const [notice, setNotice] = useState(expired ? "Your session ended. Sign in again." : "");

  useEffect(() => {
    if (!resume) return;
    let active = true;
    void refreshSession().then((status) => {
      if (!active) return;
      if (status === 204) {
        window.location.replace(`${destination}?recovered=1`);
      } else {
        setBusy(false);
        if (status >= 500 || status === 429) setNotice("Sign-in is temporarily unavailable. Try again shortly.");
      }
    });
    return () => { active = false; };
  }, [destination, resume]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setNotice("");
    const status = await authPost("login", {
      email: String(data.get("email") ?? ""),
      password: String(data.get("password") ?? ""),
    });
    if (status === 204) {
      window.location.replace(`${destination}?recovered=1`);
      return;
    }
    setNotice(status === 401 ? "The email or password is incorrect."
      : status === 429 ? "Too many attempts. Wait a moment and try again."
      : status === 422 ? "Enter a valid email and password."
      : "Sign-in is temporarily unavailable. Try again shortly.");
    setBusy(false);
  }

  return (
    <form className="sign-in-form" method="post" action="/auth/login" onSubmit={signIn}>
      <div className="field">
        <label htmlFor="email">Email address</label>
        <Input id="email" name="email" type="email" autoComplete="username" maxLength={254} required disabled={busy} />
      </div>
      <div className="field">
        <label htmlFor="password">Password</label>
        <Input id="password" name="password" type="password" autoComplete="current-password" maxLength={128} required disabled={busy} />
      </div>
      {notice && <p className="form-notice" role="alert">{notice}</p>}
      <Button className="primary-button" type="submit" disabled={busy}>{busy ? "Checking session…" : "Sign in"}</Button>
    </form>
  );
}
