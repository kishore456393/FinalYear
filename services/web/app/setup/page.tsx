import { notFound } from "next/navigation";
import { callAuthApi } from "../../lib/auth-server";
import { SetupForm } from "../../components/setup-form";

export const dynamic = "force-dynamic";

export default async function SetupPage() {
  const response = await callAuthApi("setup", new Headers(), undefined, "GET");
  if (response?.status !== 204) notFound();
  return <main className="login-content"><div className="login-box"><h1>First-run setup</h1><SetupForm /></div></main>;
}
