"use client";

import { useState } from "react";

import { authPost, refreshSession } from "../lib/auth-browser";
import { Button } from "./ui";

export function SignOut() {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  async function signOut() {
    if (busy) return;
    setBusy(true);
    setNotice("");
    let status = await authPost("logout");
    if (status === 401) {
      const recovered = await refreshSession();
      status = recovered === 204 ? await authPost("logout") : recovered;
    }
    if (status === 204 || status === 401) {
      window.location.replace("/login");
      return;
    }
    setNotice("Could not sign out. Try again.");
    setBusy(false);
  }

  return (
    <div className="sign-out">
      <Button type="button" className="secondary-button" onClick={signOut} disabled={busy}>{busy ? "Signing out…" : "Sign out"}</Button>
      {notice && <p className="form-notice" role="alert">{notice}</p>}
    </div>
  );
}
