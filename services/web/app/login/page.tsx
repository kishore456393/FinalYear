import type { Metadata } from "next";

import { AuthLayout } from "../../components/auth-layout";
import { LoginForm } from "../../components/login-form";
import { safeDestination } from "../../lib/sections";
import { callAuthApi } from "../../lib/auth-server";

export const metadata: Metadata = { title: "Manager sign-in" };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string | string[]; resume?: string; expired?: string; setup?: string }>;
}) {
  const query = await searchParams;
  const setup = await callAuthApi("setup", new Headers(), undefined, "GET");
  if (setup?.status === 204) {
    return (
      <AuthLayout>
        <h1 id="auth-heading">Set up your workspace</h1>
        <p className="login-subtitle">Create the first manager account using the setup token for this installation.</p>
        <a className="action" href="/setup">Create manager account</a>
      </AuthLayout>
    );
  }
  return (
    <AuthLayout>
      <h1 id="auth-heading">Manager sign-in</h1>
      <p className="login-subtitle">Use your manager account to open the workspace.</p>
      {query.setup === "complete" && <p role="status">Account created. Sign in with the email and password you just chose.</p>}
      <LoginForm
        destination={safeDestination(query.next)}
        resume={query.resume === "1"}
        expired={query.expired === "1"}
      />
    </AuthLayout>
  );
}
