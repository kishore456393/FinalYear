export const sections = [
  {
    slug: "overview",
    title: "Overview",
    summary: "Activity across your workspace.",
    empty: "No activity recorded yet.",
  },
  {
    slug: "employees",
    title: "Employees",
    summary: "Manage your team, consent and face enrollment.",
    empty: "No employees yet.",
  },
  {
    slug: "cameras",
    title: "Cameras",
    summary: "Manage sources and check their connections.",
    empty: "No cameras connected.",
  },
  {
    slug: "live",
    title: "Live",
    summary: "Follow the camera feed and incoming alerts.",
    empty: "Start a camera to see its live feed here.",
  },
  {
    slug: "alerts",
    title: "Alerts",
    summary: "Review activity as it happens.",
    empty: "No alerts to review.",
  },
  {
    slug: "reports",
    title: "Reports",
    summary: "Explore and export recorded activity.",
    empty: "Reports appear when activity has been recorded.",
  },
  {
    slug: "settings",
    title: "Settings",
    summary: "Adjust detection rules and manage demo data.",
    empty: "No custom settings.",
  },
] as const;

export function safeDestination(value: unknown): string {
  return sections.some((section) => value === `/${section.slug}`)
    ? String(value)
    : "/overview";
}
