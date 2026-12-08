"use client";
import { CoveragePanel } from "./coverage";
import { useDepartments } from "./departments";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Bell, Camera, Download, ScanFace, Users, VideoOff } from "lucide-react";
import Link from "next/link";
import { api, type Employee } from "../lib/api";
import {
  allFilters,
  byHour,
  exportCsv,
  filterEvents,
  localDay,
  tally,
  type Filters,
} from "../lib/report";
import {
  activities,
  dateTime,
  EventDetail,
  Snapshot,
  useEvents,
  type ActivityEvent,
} from "./alerts";
import { Feed, useCameras } from "./cameras";
import {
  Badge,
  Empty,
  Notice,
  Panel,
  Skeleton,
  Stat,
  Table,
} from "./workspace-ui";

type Count = { name: string; count: number };
function Chart({ title, data }: { title: string; data: Count[] }) {
  return (
    <Panel title={title}>
      {data.some((d) => d.count > 0) ? (
        <div className="chart">
          <ResponsiveContainer width="100%" height={194} minWidth={0}>
            <BarChart
              data={data}
              margin={{ top: 12, right: 8, bottom: 0, left: -26 }}
            >
              <CartesianGrid
                vertical={false}
                stroke="var(--stroke)"
                strokeDasharray="3 5"
              />
              <XAxis
                dataKey="name"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "var(--secondary)" }}
                minTickGap={12}
              />
              <YAxis
                allowDecimals={false}
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "var(--secondary)" }}
              />
              <Tooltip
                cursor={{ fill: "var(--tint)" }}
                contentStyle={{
                  background: "var(--surface)",
                  borderColor: "var(--stroke)",
                  borderRadius: 8,
                }}
              />
              <Bar
                dataKey="count"
                name="Alerts"
                fill="var(--accent)"
                radius={[4, 4, 0, 0]}
                maxBarSize={38}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
          <details>
            <summary>Chart values</summary>
            <ul>
              {data.map((d) => (
                <li key={d.name}>
                  {d.name} · {d.count}
                </li>
              ))}
            </ul>
          </details>
        </div>
      ) : (
        <Empty>No activity in this period.</Empty>
      )}
    </Panel>
  );
}
function Options({
  label,
  value,
  set,
  choices,
}: {
  label: string;
  value: string;
  set: (s: string) => void;
  choices: [string, string][];
}) {
  return (
    <label className="field">
      {label}
      <select value={value} onChange={(e) => set(e.target.value)}>
        <option value="">All</option>
        {choices.map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
    </label>
  );
}
function rollup(rows: ActivityEvent[]) {
  return tally(rows, (e) => e.identity).sort(
    (a, b) => b.count - a.count || a.name.localeCompare(b.name),
  );
}
export function Reports() {
  const groups=useDepartments(true);
  const query = useEvents();
  const [f, setFilters] = useState<Filters>(allFilters);
  const [selected, select] = useState("");
  const [limit, setLimit] = useState(25);
  const [deleting, setDeleting] = useState("");
  const [deleteError, setDeleteError] = useState("");
  if (query.isPending) return <Skeleton />;
  if (query.error) return <Notice error>{query.error.message}</Notice>;
  const all = query.data ?? [];
  const change = (k: keyof Filters, v: string) => {
    setFilters({ ...f, [k]: v });
    setLimit(25);
  };
  const rows = filterEvents(all, f);
  const current = all.find((e) => e.event_id === selected);
  async function remove(eventId: string) {
    if (!window.confirm("Remove this activity event from the report?")) return;
    setDeleting(eventId);
    setDeleteError("");
    try {
      await api("events/" + eventId, { method: "DELETE" });
      select("");
      await query.refetch();
    } catch (error) {
      setDeleteError(error instanceof Error ? error.message : "Could not delete event.");
    } finally {
      setDeleting("");
    }
  }
  function download() {
    const file = URL.createObjectURL(
      new Blob(["\uFEFF", exportCsv(rows)], { type: "text/csv;charset=utf-8" }),
    );
    const a = document.createElement("a");
    a.href = file;
    a.download = "workplace-activity.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(file), 1000);
  }
  return (
    <div className="stack">
      <div className="filters">
        <label className="field">
          From
          <input
            type="date"
            max={f.to || undefined}
            value={f.from}
            onChange={(e) => change("from", e.target.value)}
          />
        </label>
        <label className="field">
          Through
          <input
            type="date"
            min={f.from || undefined}
            value={f.to}
            onChange={(e) => change("to", e.target.value)}
          />
        </label>
        <Options label="Department" value={f.department} set={v=>setFilters({...f,department:v,area:"",camera:""})} choices={(groups.data??[]).map(g=>[g.id,g.name])}/>
        <Options label="Area" value={f.area} set={v=>setFilters({...f,area:v,camera:""})} choices={(groups.data??[]).filter(g=>!f.department||g.id===f.department).flatMap(g=>g.areas.map(a=>[a.id,a.name] as [string,string]))}/>
        <Options
          label="Employee"
          value={f.employee}
          set={(v) => change("employee", v)}
          choices={Array.from(
            new Map(all.map((e) => [e.employee_id ?? "unknown", e.identity])),
          )}
        />
        <Options
          label="Camera"
          value={f.camera}
          set={(v) => change("camera", v)}
          choices={Array.from(new Map(all.flatMap(e=>e.views?.map(v=>[v.camera_id,v.camera] as [string,string]) ?? [[e.camera_id,e.camera] as [string,string]])))}
        />
        <Options
          label="Activity"
          value={f.activity}
          set={(v) => change("activity", v)}
          choices={Object.entries(activities)}
        />
        <Options
          label="Status"
          value={f.status}
          set={(v) => change("status", v)}
          choices={["new", "confirmed", "rejected"].map((v) => [v, v])}
        />
        <button
          className="action quiet"
          onClick={() => {
            setFilters(allFilters);
            setLimit(25);
          }}
        >
          Clear filters
        </button>
      </div>
      {f.from && f.to && f.from > f.to && (
        <Notice error>The end date must follow the start date.</Notice>
      )}
      <CoveragePanel department={f.department} area={f.area} camera={f.camera} from={f.from} to={f.to}/>
      <div className="workspace-grid">
        <Chart
          title="Alerts by activity"
          data={tally(rows, (e) => activities[e.activity])}
        />
        <Chart
          title="Daily activity"
          data={tally(rows, (e) => localDay(e.rule_fired_at)).sort((a, b) =>
            a.name.localeCompare(b.name),
          )}
        />
        <Chart title="Activity by hour" data={byHour(rows)} />
        <Chart title="Alerts by employee" data={rollup(rows)} />
      </div>
      <div className="section-head">
        <h2>
          Event log <span>{rows.length}</span>
        </h2>
        <button
          className="action quiet"
          disabled={!rows.length}
          onClick={download}
        >
          <Download size={16} />
          Export CSV
        </button>
      </div>
      {deleteError && <Notice error>{deleteError}</Notice>}
      {!rows.length ? (
        <Empty>No events match these filters.</Empty>
      ) : (
        <Table
          columns={["Time", "Activity", "Employee", "Camera", "Status", "Snapshot", "Actions"]}
        >
          {rows.slice(0, limit).map((e) => (
            <tr key={e.event_id}>
              <td>{dateTime(e.rule_fired_at)}</td>
              <td>{activities[e.activity]}</td>
              <td>{e.identity}</td>
              <td>{e.camera}</td>
              <td>
                <Badge>{e.status}</Badge>
              </td>
              <td>
                <Snapshot row={e} thumbnail />
              </td>
              <td>
                <button onClick={() => select(e.event_id)}>Details</button>
                <button disabled={!!deleting} onClick={() => void remove(e.event_id)}>
                  {deleting === e.event_id ? "Deleting…" : "Delete"}
                </button>
              </td>
            </tr>
          ))}
        </Table>
      )}
      {limit < rows.length && (
        <button className="action quiet" onClick={() => setLimit(limit + 25)}>
          Load more events
        </button>
      )}
      {current && <EventDetail row={current} close={() => select("")} />}
    </div>
  );
}
export function Overview() {
  const query = useEvents();
  const cameras = useCameras();
  const employees = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<Employee[]>("employees"),
  });
  const [selected, select] = useState("");
  if (query.isPending || cameras.isPending || employees.isPending)
    return <Skeleton />;
  const error = query.error || cameras.error || employees.error;
  if (error) return <Notice error>{error.message}</Notice>;
  const all = query.data ?? [];
  const today = filterEvents(all, {
    ...allFilters,
    from: localDay(new Date().toISOString()),
    to: localDay(new Date().toISOString()),
  });
  const online = cameras.data?.filter((c) => c.status === "online") ?? [];
  const current = all.find((e) => e.event_id === selected);
  return (
    <div className="stack">
      <div className="stats">
        <Stat icon={Users}
          label="Active employees"
          value={employees.data?.filter((e) => e.is_active).length ?? 0}
        />
        <Stat icon={Camera} label="Cameras online" value={online.length} />
        <Stat icon={Bell} label="Alerts today" value={today.length} />
        <Stat icon={ScanFace}
          label="Unidentified today"
          value={
            today.length
              ? Math.round(
                  (100 * today.filter((e) => !e.employee_id).length) /
                    today.length,
                ) + "%"
              : "—"
          }
        />
      </div>
      <div className="overview-grid">
        <Chart title="Activity today by hour" data={byHour(today)} />
        <Panel title="Live preview">
          {online[0] ? (
            <Feed camera={online[0]} />
          ) : (
            <div className="offline-preview">
              <VideoOff size={26} aria-hidden="true" />
              <strong>No camera online</strong>
              <Link href="/cameras">Manage cameras</Link>
            </div>
          )}
        </Panel>
      </div>
      <div className="overview-grid">
        <Panel title="Recent alerts">
          {all.length ? (
            <div className="recent">
              {all.slice(0, 5).map((e) => (
                <button onClick={() => select(e.event_id)} key={e.event_id}>
                  <span>
                    <strong>{activities[e.activity]}</strong>
                    <small>
                      {e.identity} · {e.camera}
                    </small>
                  </span>
                  <time>{dateTime(e.rule_fired_at)}</time>
                </button>
              ))}
            </div>
          ) : (
            <Empty>No alerts recorded.</Empty>
          )}
        </Panel>
        <Panel title="Employees by alert count">
          {all.some((e) => e.employee_id) ? (
            <ol className="ranking">
              {rollup(all.filter((e) => e.employee_id))
                .slice(0, 5)
                .map((d) => (
                  <li key={d.name}>
                    <span>{d.name}</span>
                    <strong>{d.count}</strong>
                  </li>
                ))}
            </ol>
          ) : (
            <Empty>No identified alerts.</Empty>
          )}
        </Panel>
      </div>
      {current && <EventDetail row={current} close={() => select("")} />}
    </div>
  );
}
