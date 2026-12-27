import type { ActivityEvent } from "../components/alerts";

export type Filters = {
  from: string;
  to: string;
  employee: string;
  department:string;
  area:string;
  camera: string;
  activity: string;
  status: string;
};
export const allFilters: Filters = {
  from: "",
  to: "",
  employee: "",
  department:"",area:"",
  camera: "",
  activity: "",
  status: "",
};

export function localDay(iso: string): string {
  const d = new Date(iso);
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0"),
  ].join("-");
}
export function filterEvents(
  events: ActivityEvent[],
  f: Filters,
): ActivityEvent[] {
  return events.filter((row) => {
    const day = localDay(row.rule_fired_at);
    return (
      (!f.from || day >= f.from) &&
      (!f.to || day <= f.to) &&
      ((!f.department && !f.area && !f.camera) || (row.views?.length ?
        row.views.some(v=>(!f.camera||v.camera_id===f.camera)&&(!f.area||v.area_id===f.area)&&(!f.department||v.department_id===f.department)):
        !f.area && !f.department && (!f.camera || row.camera_id===f.camera))) &&
      (!f.activity || row.activity === f.activity) &&
      (!f.status || row.status === f.status) &&
      (!f.employee || (row.employee_id ?? "unknown") === f.employee)
    );
  });
}
export function tally(
  events: ActivityEvent[],
  key: (e: ActivityEvent) => string,
) {
  const values = new Map<string, number>();
  for (const row of events) {
    const name = key(row);
    values.set(name, (values.get(name) ?? 0) + 1);
  }
  return Array.from(values, ([name, count]) => ({ name, count }));
}
export function byHour(events: ActivityEvent[]) {
  const counts = Array.from({ length: 24 }, (_, h) => ({
    name: String(h).padStart(2, "0") + ":00",
    count: 0,
  }));
  for (const row of events)
    counts[new Date(row.rule_fired_at).getHours()].count++;
  return counts;
}
function csvCell(value: string): string {
  const safe = /^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(value) ? "'" + value : value;
  return '"' + safe.replaceAll('"', '""') + '"';
}
export function exportCsv(events: ActivityEvent[]) {
  const header = [
    "Event ID",
    "Rule fired (ISO)",
    "Started (ISO)",
    "Ended (ISO)",
    "Camera",
    "Employee",
    "Activity",
    "Severity",
    "Status",
    "Detection confidence",
    "Identity similarity",
    "Synthetic","Department","Area","Camera count","Primary camera","Second participant","Threshold seconds","Rejection reason",
  ];
  const data = events.map((e) => [
    e.event_id,
    e.rule_fired_at,
    e.started_at,
    e.ended_at,
    e.camera,
    e.identity,
    e.activity,
    e.severity,
    e.status,
    String(e.confidence),
    String(e.identity_confidence ?? ""),
    String(e.synthetic),e.views?.[0]?.department ?? "",e.views?.[0]?.area ?? "",String(e.views?.length || 1),e.camera,e.partner_identity ?? "",String(e.threshold_seconds ?? ""),e.rejection_reason ?? "",
  ]);
  return (
    [header, ...data].map((row) => row.map(csvCell).join(",")).join("\r\n") +
    "\r\n"
  );
}
