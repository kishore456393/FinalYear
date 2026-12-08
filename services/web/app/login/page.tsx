import type { Metadata } from "next";

import { AuthLayout } from "../../components/auth-layout";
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
    <AuthLayout>
      <h1 id="auth-heading">Manager sign-in</h1>
      <p className="login-subtitle">Use your manager account to open the workspace.</p>
      {setup?.status === 204 && <p><a href="/setup">Create your first manager account</a></p>}
      <LoginForm
        destination={safeDestination(query.next)}
        resume={query.resume === "1"}
        expired={query.expired === "1"}
      />
    </AuthLayout>
  );
}
