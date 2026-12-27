"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { qualityAdvice, qualitySummary } from "../lib/monitoring";
import type { Camera } from "./cameras";
import { Panel } from "./workspace-ui";

export function QualityCheck({camera}: {camera: Camera}) {
  const counts = camera.face_quality;
  if (!counts) return null;
  const {total, issues} = qualitySummary(counts);
  return <details>
    <summary>Camera quality · {total ? counts.usable + " of " + total + " samples usable" : "No samples"}</summary>
    {camera.stale ? <p>Waiting for a fresh frame.</p> :
      !camera.references_ready ? <p>Waiting for eligible enrollment references. Check the department and worker connection.</p> :
      !total ? <p>Waiting for a tracked person.</p> : <>
        <p>Recent face checks across all tracks. Usable samples may still be unidentified.</p>
        {issues.map(key => <p key={key}><strong>{counts[key]} {key}</strong> · {qualityAdvice[key]}</p>)}
      </>}
  </details>;
}

export function CameraHealth({cameras}: {cameras: Camera[]}) {
  const host = cameras.find(c => c.cpu_percent != null);
  return <Panel title="Camera health & performance">
    <p>Worker CPU {host?.cpu_percent?.toFixed(0) ?? "—"}% · RAM {host?.ram_percent?.toFixed(0) ?? "—"}% · GPU memory reserved {host ? Math.round(Math.max(...cameras.map(c => c.gpu_memory_mb))) + " MiB" : "—"}</p>
    <div className="monitor-table"><table>
      <thead><tr>{["Camera", "State", "Last frame", "FPS", "Processing", "Reconnects"].map(s => <th key={s}>{s}</th>)}</tr></thead>
      <tbody>{cameras.map(c => {
        const live = c.status === "online";
        return <tr key={c.id}>
          <td>{c.name}</td><td><strong>{c.stale ? "Stalled" : c.status}</strong></td>
          <td>{c.frame_age_seconds == null ? "—" : c.frame_age_seconds.toFixed(1) + " s ago"}</td>
          <td>{live && !c.stale ? c.fps.toFixed(1) : "—"}</td>
          <td>{live && !c.stale ? Math.round(c.latency_ms) + " ms" : "—"}</td>
          <td>{c.reconnects ?? "—"}</td>
        </tr>;
      })}</tbody>
    </table></div>
    {cameras.some(c => c.stale || ["error","unavailable"].includes(c.status)) &&
      <p role="status">Check the source and worker connection. Alerts may be missing while a feed is interrupted.</p>}
  </Panel>;
}

type Audit = {at:string; action:string; user_id:string; target_id:string|null};
export function AuditHistory() {
  const [filter,setFilter] = useState("");
  const log = useQuery({queryKey:["site-audit"],queryFn:()=>api<Audit[]>("settings/audit"),retry:false,refetchInterval:30000});
  if (log.error) return <p>Audit history unavailable. Site-wide access is required.</p>;
  const rows = (log.data ?? []).filter(r => [r.action,r.user_id,r.target_id].some(v => v?.toLowerCase().includes(filter.trim().toLowerCase())));
  return <Panel title="Security audit history">
    <p>Latest 100 recorded actions · local time · refreshes every 30 seconds</p>
    <div className="toolbar"><input type="search" aria-label="Filter audit entries" placeholder="Action or ID" value={filter} onChange={e=>setFilter(e.target.value)}/>
    <button type="button" disabled={log.isFetching} onClick={()=>void log.refetch()}>Refresh</button></div>
    {!rows.length ? <p>{log.isPending ? "Loading…" : "No matching entries."}</p> :
      <div className="monitor-table"><table><thead><tr><th>Time</th><th>Action</th><th>Manager ID</th><th>Target ID</th></tr></thead>
      <tbody>{rows.map((r,i)=><tr key={i}><td>{new Date(r.at).toLocaleString()}</td><td>{r.action}</td><td>{r.user_id}</td><td>{r.target_id ?? "—"}</td></tr>)}</tbody></table></div>}
  </Panel>;
}
