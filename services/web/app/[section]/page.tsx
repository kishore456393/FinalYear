import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";

import { Brand } from "../../components/brand";
import { SignOut } from "../../components/sign-out";
import { callAuthApi, forwardCookie } from "../../lib/auth-server";
import { sections } from "../../lib/sections";

import {
  Activity,
  Bell,
  Camera,
  ChartNoAxesCombined,
  ChevronRight,
  CircleUserRound,
  LayoutDashboard,
  Settings2,
  Users,
} from "lucide-react";
import { Employees } from "../../components/employees";
import { Cameras, Live } from "../../components/cameras";
import { Alerts } from "../../components/alerts";
import { ThemeSwitch, WorkspaceProvider } from "../../components/workspace-ui";

import { Overview, Reports } from "../../components/reports";
import { SettingsPage } from "../../components/settings";

const icons = {
  overview: LayoutDashboard,
  employees: Users,
  cameras: Camera,
  live: Activity,
  alerts: Bell,
  reports: ChartNoAxesCombined,
  settings: Settings2,
};

const navigation = [
  { label: "Monitoring", pages: ["overview", "live", "alerts", "reports"] },
  { label: "Management", pages: ["employees", "cameras", "settings"] },
] as const satisfies ReadonlyArray<{ label: string; pages: ReadonlyArray<keyof typeof icons> }>;

type Props = {
  params: Promise<{ section: string }>;
  searchParams: Promise<{ recovered?: string }>;
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { section } = await params;
  return {
    title: sections.find((item) => item.slug === section)?.title ?? "Workspace",
  };
}

export default async function WorkspacePage({ params, searchParams }: Props) {
  const [{ section }, query, browserCookies] = await Promise.all([
    params,
    searchParams,
    cookies(),
  ]);
  const current = sections.find((item) => item.slug === section);
  if (!current) notFound();

  const headers = new Headers();
  forwardCookie(
    headers,
    "access_token",
    browserCookies.get("access_token")?.value,
  );
  const session = headers.has("Cookie")
    ? await callAuthApi("session", headers)
    : null;
  if (session === null || session?.status === 401 || session?.status === 403) {
    const state = query.recovered === "1" ? "expired=1" : "resume=1";
    redirect(`/login?next=${encodeURIComponent(`/${current.slug}`)}&${state}`);
  }
  if (session?.status !== 200) {
    return (
      <main className="service-unavailable">
        <h1>Workspace unavailable</h1>
        <p>The sign-in service could not check your session.</p>
        <a className="text-link" href={`/${current.slug}`}>
          Try again
        </a>
      </main>
    );
  }

  return (
    <WorkspaceProvider>
      <div className="workspace">
        <a className="skip-link" href="#main-content">
          Skip to content
        </a>
        <aside className="workspace-sidebar">
          <Brand />
          <nav aria-label="Workspace navigation">
            {navigation.map(({ label, pages }) => (
              <div className="nav-group" key={label} role="group" aria-label={label}>
                <p className="nav-label" aria-hidden="true">{label}</p>
                {pages.map((slug) => {
                  const item = sections.find((entry) => entry.slug === slug)!;
                  const Icon = icons[item.slug];
                  return (
                    <Link
                      key={item.slug}
                      href={`/${item.slug}`}
                      prefetch={false}
                      aria-current={item.slug === current.slug ? "page" : undefined}
                      className="nav-link"
                    >
                      <span className="nav-icon" aria-hidden="true">
                        <Icon size={18} />
                      </span>
                      <span>{item.title}</span>
                    </Link>
                  );
                })}
              </div>
            ))}
          </nav>
        </aside>
        <div className="workspace-body">
          <header className="workspace-header">
            <span className="breadcrumb">
              Workspace <ChevronRight size={13} aria-hidden="true" /> <strong>{current.title}</strong>
            </span>
            <ThemeSwitch />
            <span className="manager-status">
              <CircleUserRound size={17} aria-hidden="true" />
              Manager
            </span>
            <SignOut />
          </header>
          <main className="workspace-content" id="main-content" tabIndex={-1}>
            <header className="page-heading">
              <h1>{current.title}</h1>
              <p>{current.summary}</p>
            </header>
            {current.slug === "overview" && <Overview />}
            {current.slug === "employees" && <Employees />}
            {current.slug === "cameras" && <Cameras />}
            {current.slug === "live" && (
              <div className="live-grid">
                <Live />
                <section className="panel alert-rail">
                  <h2>New alerts</h2>
                  <Alerts compact />
                </section>
              </div>
            )}
            {current.slug === "alerts" && <Alerts />}
            {current.slug === "reports" && <Reports />}
            {current.slug === "settings" && <SettingsPage />}
          </main>
        </div>
      </div>
    </WorkspaceProvider>
  );
}
