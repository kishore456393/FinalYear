import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";

import { Brand } from "../../components/brand";
import { SignOut } from "../../components/sign-out";
import { callAuthApi, forwardCookie } from "../../lib/auth-server";
import { sections } from "../../lib/sections";

type Props = {
  params: Promise<{ section: string }>;
  searchParams: Promise<{ recovered?: string }>;
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { section } = await params;
  return { title: sections.find((item) => item.slug === section)?.title ?? "Workspace" };
}

export default async function WorkspacePage({ params, searchParams }: Props) {
  const [{ section }, query, browserCookies] = await Promise.all([
    params, searchParams, cookies(),
  ]);
  const current = sections.find((item) => item.slug === section);
  if (!current) notFound();

  const headers = new Headers();
  forwardCookie(headers, "access_token", browserCookies.get("access_token")?.value);
  const session = headers.has("Cookie") ? await callAuthApi("session", headers) : null;
  if (session === null || session?.status === 401 || session?.status === 403) {
    const state = query.recovered === "1" ? "expired=1" : "resume=1";
    redirect(`/login?next=${encodeURIComponent(`/${current.slug}`)}&${state}`);
  }
  if (session?.status !== 200) {
    return (
      <main className="service-unavailable">
        <h1>Workspace unavailable</h1>
        <p>The sign-in service could not check your session.</p>
        <a className="text-link" href={`/${current.slug}`}>Try again</a>
      </main>
    );
  }

  return (
    <div className="workspace">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside className="workspace-sidebar">
        <Brand />
        <nav aria-label="Workspace navigation">
          {sections.map((item) => (
            <Link
              key={item.slug}
              href={`/${item.slug}`}
              prefetch={false}
              aria-current={item.slug === current.slug ? "page" : undefined}
              className="nav-link"
            >
              <span className="nav-icon" aria-hidden="true">{item.glyph}</span>
              <span>{item.title}</span>
            </Link>
          ))}
        </nav>
      </aside>
      <div className="workspace-body">
        <header className="workspace-header">
          <span className="manager-status"><span aria-hidden="true" />Manager</span>
          <SignOut />
        </header>
        <main className="workspace-content" id="main-content" tabIndex={-1}>
          <h1>{current.title}</h1>
          {current.slug === "overview" ? (
            <div className="workspace-grid">
              {sections.filter((item) => item.slug !== "overview").map((item) => (
                <Link className="workspace-card" key={item.slug} href={`/${item.slug}`} prefetch={false}>
                  <span className="section-icon" aria-hidden="true">{item.glyph}</span>
                  <h2>{item.title}</h2>
                  <p>{item.summary}</p>
                </Link>
              ))}
            </div>
          ) : (
            <section className="workspace-card empty-card" aria-label={current.title}>
              <span className="section-icon" aria-hidden="true">{current.glyph}</span>
              <p>{current.empty}</p>
            </section>
          )}
        </main>
      </div>
    </div>
  );
}
