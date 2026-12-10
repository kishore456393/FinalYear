import { notFound } from "next/navigation";
import { callAuthApi } from "../../lib/auth-server";
import { AuthLayout } from "../../components/auth-layout";
import { SetupForm } from "../../components/setup-form";

export const dynamic = "force-dynamic";

export default async function SetupPage() {
  const response = await callAuthApi("setup", new Headers(), undefined, "GET");
  if (response?.status !== 204) notFound();
  return (
    <AuthLayout>
      <h1 id="auth-heading">First-run setup</h1>
      <p className="login-subtitle">Create the first manager account for this workspace.</p>
      <SetupForm />
    </AuthLayout>
  );
}
