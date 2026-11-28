export const sections = [
  { slug: "overview", title: "Overview", glyph: "◫" },
  { slug: "employees", title: "Employees", glyph: "◇", summary: "Enroll employees and manage consent.", empty: "Employee enrollment will be available in Phase B." },
  { slug: "live", title: "Live", glyph: "◉", summary: "View your connected camera and its live feed.", empty: "Connect a camera in Phase C to view its live feed here." },
  { slug: "alerts", title: "Alerts", glyph: "△", summary: "Follow activity events as they arrive.", empty: "Activity alerts and snapshots will be available in Phase D." },
  { slug: "reports", title: "Reports", glyph: "▥", summary: "Filter and review recorded activity.", empty: "Event review, charts, and CSV export will be available in Phase E." },
] as const;

export function safeDestination(value: unknown): string {
  return sections.some((section) => value === `/${section.slug}`)
    ? String(value)
    : "/overview";
}
