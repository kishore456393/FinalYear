import type { Metadata } from "next";

import { Brand } from "../../components/brand";
import { LoginForm } from "../../components/login-form";
import { safeDestination } from "../../lib/sections";
import { callAuthApi } from "../../lib/auth-server";

export const metadata: Metadata = { title: "Manager sign-in" };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string | string[]; resume?: string; expired?: string }>;
}) {
  const query = await searchParams;
  const setup = await callAuthApi("setup", new Headers(), undefined, "GET");
  return (
    <main className="login">
      <aside className="login-cover" aria-label="Workplace Activity">
        <Brand />
        <div className="camera-diagram" aria-hidden="true">
          <div className="camera-grid" />
          <div className="camera-frame"><span /><span /><span /><span /></div>
          <div className="camera-ring camera-ring-outer" />
          <div className="camera-ring camera-ring-inner" />
          <div className="camera-center">+</div>
        </div>
        <p className="cover-caption">Manager workspace</p>
      </aside>
      <section className="login-content" aria-labelledby="login-heading">
        <div className="login-box">
          <div className="login-mobile-brand"><Brand /></div>
          <h1 id="login-heading">Manager sign-in</h1>
          <p className="login-subtitle">Use your manager account to open the workspace.</p>
          {setup?.status === 204 && <p><a href="/setup">Create your first manager account</a></p>}
          <LoginForm
            destination={safeDestination(query.next)}
            resume={query.resume === "1"}
            expired={query.expired === "1"}
          />
        </div>
      </section>
    </main>
  );
}
