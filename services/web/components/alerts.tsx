"use client";
import { reasons, explain } from "../lib/monitoring";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Trash2, X } from "lucide-react";
import { api, type Employee } from "../lib/api";
import { Badge, Empty, Modal, Notice, Skeleton } from "./workspace-ui";

export const activities: Record<string, string> = {
  phone_use: "Phone use",
  inactivity: "Inactivity",
  resting: "Resting",
  extended_interaction: "Extended interaction",
};
export type ActivityEvent = {
  partner_identity?: string | null;
  threshold_seconds?: number | null;
  rejection_reason?: string | null;
  views?: {department_id:string;department:string;area_id:string;area:string;camera_id:string;view_id:string;camera:string;is_primary:boolean;available:boolean}[];
  event_id: string;
  camera_id: string;
  camera: string;
  employee_id: string | null;
  identity: string;
  identity_confidence: number | null;
  activity: string;
  severity: string;
  started_at: string;
  ended_at: string;
  rule_fired_at: string;
  confidence: number;
  status: string;
  synthetic: boolean;
};
export function useEvents() {
  return useQuery({
    queryKey: ["events"],
    queryFn: () => api<ActivityEvent[]>("events"),
    refetchInterval: 2000,
  });
}

function DeleteAllAlerts({ disabled }: { disabled: boolean }) {
  const client = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const deletion = useMutation({
    mutationFn: () => api<{ deleted: number }>("events", { method: "DELETE" }),
    onSuccess: async () => {
      await client.cancelQueries({ queryKey: ["events"] });
      await client.invalidateQueries({ queryKey: ["events"] });
      setConfirm(false);
    },
  });

  return (
    <>
      <button
        className="action quiet destructive delete-all-alerts"
        disabled={disabled || deletion.isPending}
        onClick={() => {
          deletion.reset();
          setConfirm(true);
        }}
      >
        <Trash2 size={16} aria-hidden="true" />
        Delete all alerts
      </button>
      {deletion.isSuccess && (
        <Notice>
          {deletion.data.deleted === 0
            ? "There were no alerts to delete."
            : deletion.data.deleted === 1
              ? "Deleted 1 alert."
              : `Deleted ${deletion.data.deleted} alerts.`}
        </Notice>
      )}
      {confirm && (
        <Modal
          title="Delete all alerts?"
          close={() => {
            if (!deletion.isPending) setConfirm(false);
          }}
        >
          <div className="stack">
            <p>
              This removes all alerts in departments you can access from Alerts
              and Reports, including alerts hidden by the current filters.
            </p>
            <p>This action cannot be undone from the dashboard.</p>
            {deletion.error && <Notice error>{deletion.error.message}</Notice>}
            <div className="toolbar">
              <button
                className="action quiet"
                disabled={deletion.isPending}
                onClick={() => setConfirm(false)}
              >
                Cancel
              </button>
              <button
                className="action destructive"
                disabled={deletion.isPending}
                onClick={() => deletion.mutate()}
              >
                {deletion.isPending ? "Deleting…" : "Delete all alerts"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}

export const dateTime = (value: string) =>
  new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
export function Snapshot({ row, thumbnail = false, viewId }: { row: ActivityEvent; thumbnail?: boolean; viewId?:string }) {
  const expired = !viewId && row.views?.some(v => v.is_primary && !v.available);
  const grant = useQuery({
    enabled: !expired,
    queryKey: ["snapshot", row.event_id, viewId ?? row.camera_id],
    queryFn: () =>
      api<{ url: string }>("events/" + (viewId ? "views/"+viewId : row.event_id) + "/evidence-url", {
        method: "POST",
      }),
    staleTime: 0,
    refetchOnMount: "always",
  });
  if (expired) return <span>Snapshot expired</span>;
  return grant.error ? (
    <span>Snapshot unavailable</span>
  ) : grant.data ? (
    <img
      alt={"Evidence for " + activities[row.activity]}
      src={grant.data.url}
      width={thumbnail ? 96 : undefined}
      loading={thumbnail ? "lazy" : undefined}
    />
  ) : (
    <span aria-label="Loading evidence">…</span>
  );
}
export function ReviewActions({
  row,
  full = false,
}: {
  row: ActivityEvent;
  full?: boolean;
}) {
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const roster = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<Employee[]>("employees"),
    enabled: full,
  });
  const [reason,setReason] = useState(row.rejection_reason ?? "");
  const [selection, setSelection] = useState(row.employee_id ?? "");
  async function update(change: object) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const item = await api<ActivityEvent>("events/" + row.event_id, {
        method: "PATCH",
        body: JSON.stringify(change),
      });
      client.setQueryData<ActivityEvent[]>(["events"], (old) =>
        old?.map((e) => (e.event_id === item.event_id ? item : e)),
      );
      setMessage("Review saved.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save review.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {full && <label className="field">Rejection reason (optional)
        <select value={reason} onChange={e=>setReason(e.target.value)}>
          <option value="">No reason selected</option>
          {Object.entries(reasons).map(([key,text])=><option key={key} value={key}>{text}</option>)}
        </select>
      </label>}
      <div className="review-actions">
        <button
          disabled={busy || row.status === "confirmed"}
          onClick={() => update({ status: "confirmed" })}
        >
          <Check size={14} />
          Confirm
        </button>
        <button
          disabled={busy || (row.status === "rejected" && (!full || reason === (row.rejection_reason ?? "")))}
          onClick={() => update({ status: "rejected", rejection_reason: reason || null })}
        >
          <X size={14} />
          Reject
        </button>
      </div>
      {full && (
        <div className="stack">
          <label className="field">
            Assign identity
            <select
              value={selection}
              onChange={(e) => setSelection(e.target.value)}
            >
              <option value="">Unidentified</option>
              {roster.data
                ?.filter((e) => e.is_active && e.consent)
                .map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.name}
                  </option>
                ))}
            </select>
          </label>
          <button
            className="action quiet"
            disabled={busy || selection === (row.employee_id ?? "")}
            onClick={() => update({ employee_id: selection || null })}
          >
            Save identity
          </button>
        </div>
      )}
      {message && <Notice>{message}</Notice>}
      {error && <Notice error>{error}</Notice>}
    </>
  );
}
export function EventDetail({
  row,
  close,
}: {
  row: ActivityEvent;
  close: () => void;
}) {
  return (
    <Modal drawer title={activities[row.activity]} close={close}>
      <div className="stack">
        <div className="evidence">
          <Snapshot row={row} />
        </div>
        {row.views?.some(v=>!v.is_primary) && <section aria-label="Supporting camera views"><h3>Supporting views</h3><div className="toolbar">{row.views.filter(v=>!v.is_primary).map(v=><figure key={v.view_id}>{v.available ? <Snapshot row={row} viewId={v.view_id} thumbnail/> : <span>Snapshot expired</span>}<figcaption>{v.camera}</figcaption></figure>)}</div></section>}
        <Badge>
          {row.severity === "needs_review" ? "Needs review" : "Alert"} ·{" "}
          {row.status}
        </Badge>
        <section><h3>Why this alert fired</h3><p>{explain(row)}</p></section>
        {row.rejection_reason && <p>Rejected · {reasons[row.rejection_reason]}</p>}
        <dl>
          {Object.entries({
            ...(row.activity === "extended_interaction" ? {"Second participant": row.partner_identity ?? "Unidentified"} : {}),
            Employee: row.identity,
            Camera: row.camera,
            Started: dateTime(row.started_at),
            Ended: dateTime(row.ended_at),
            "Rule fired": dateTime(row.rule_fired_at),
            "Detection confidence": Math.round(100 * row.confidence) + "%",
            "Identity similarity": row.identity_confidence?.toFixed(2) ?? "—",
            Source: row.synthetic ? "Synthetic demo" : "Camera detection",
          }).map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
        <ReviewActions key={row.event_id} full row={row} />
      </div>
    </Modal>
  );
}
export function Alerts({ compact = false }: { compact?: boolean }) {
  const list = useEvents();
  const [activity, setActivity] = useState("");
  const [status, setStatus] = useState(compact ? "new" : "");
  const [feedback, setFeedback] = useState("");
  const [limit, setLimit] = useState(12);
  const [selected, setSelected] = useState("");
  const all = (list.data ?? []).filter(
    (e) =>
      (!activity || activity === e.activity) &&
      (!status || status === e.status) && (!feedback || feedback === e.rejection_reason),
  );
  const current = list.data?.find((e) => e.event_id === selected);
  return (
    <>
      {!compact && (
        <div className="toolbar">
          <select
            aria-label="Filter activity"
            value={activity}
            onChange={(e) => setActivity(e.target.value)}
          >
            <option value="">All activities</option>
            {Object.entries(activities).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <select aria-label="Filter rejection reason" value={feedback}
            onChange={e => {setFeedback(e.target.value); if (e.target.value) setStatus("rejected");}}>
            <option value="">All rejection reasons</option>
            {Object.entries(reasons).map(([key,text]) => <option key={key} value={key}>{text}</option>)}
          </select>
          <select
            aria-label="Filter status"
            value={status}
            onChange={(e) => { setStatus(e.target.value); if (e.target.value !== "rejected") setFeedback(""); }}
          >
            <option value="">All statuses</option>
            {["new", "confirmed", "rejected"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
          <DeleteAllAlerts disabled={list.isPending || !list.data?.length} />
        </div>
      )}
      {list.isPending ? (
        <Skeleton />
      ) : list.error ? (
        <Notice error>{list.error.message}</Notice>
      ) : !all.length ? (
        <Empty>No matching alerts.</Empty>
      ) : (
        <div className={compact ? "event-list" : "event-list review-queue"}>
          {all.slice(0, compact ? 5 : limit).map((e) => (
            <article key={e.event_id}>
              {!compact && (
                <button
                  className="thumbnail"
                  onClick={() => setSelected(e.event_id)}
                  aria-label={"View evidence for " + activities[e.activity]}
                >
                  <Snapshot row={e} />
                </button>
              )}
              <div>
                <button
                  className="event-title"
                  onClick={() => setSelected(e.event_id)}
                >
                  {activities[e.activity]}
                </button>
                <p>
                  {e.identity} · {e.camera}
                </p>
                <small>{dateTime(e.rule_fired_at)}</small>
              </div>
              <div className="event-status">
                <Badge tone={e.severity === "needs_review" ? "warn" : ""}>
                  {e.severity === "needs_review" ? "Needs review" : "Alert"} ·{" "}
                  {e.status}
                </Badge>
                {e.synthetic && <Badge>Demo</Badge>}
              </div>
              {!compact && <ReviewActions row={e} />}
            </article>
          ))}
        </div>
      )}
      {!compact && all.length > limit && (
        <button className="action quiet" onClick={() => setLimit(limit + 12)}>
          Load more
        </button>
      )}
      {current && <EventDetail row={current} close={() => setSelected("")} />}
    </>
  );
}
