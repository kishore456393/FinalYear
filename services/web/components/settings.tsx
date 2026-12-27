"use client";
import { AuditHistory } from "./monitoring";
import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { activityProfiles, selectedProfile } from "../lib/activity-profiles";
import { api } from "../lib/api";
import { Modal, Notice, Panel, Skeleton } from "./workspace-ui";

type Values = Record<string, number>;
const examples: Record<string, string> = {
  shared_fps:"Frames processed each second across active cameras. For example, 10 gives four cameras 2.5 FPS each.",
  minimum_camera_fps:"Minimum target for each active camera. For example, six cameras at 2 FPS target 12 FPS total.",
  active_camera_cap:"Maximum cameras processed together. For example, with a cap of 6, camera 7 waits.",
  primary_retention_days:"Zero keeps primary images indefinitely. A positive number permanently deletes older primary images at the next scheduled cleanup. Event metadata stays available.",
  retention_days:"Days to keep supporting snapshots. For example, 30 keeps supporting images for one month.",
  fusion_window_seconds:"Maximum start-time difference when combining views. For example, 5 joins matching events within five seconds.",
  inactivity_seconds: "How long someone must stay still. For example, 60 requires a full minute.",
  resting_seconds: "How long someone must stay still with a resting posture. For example, 30 requires half a minute.",
  phone_seconds: "How long phone evidence must persist. For example, 3 requires three seconds.",
  interaction_seconds: "How long two people must stay close and still. For example, 90 requires a minute and a half.",
  cooldown_seconds: "Minimum time before another alert of the same kind on the same track. For example, 20 sets a 20-second gap.",
  motion_ratio: "Movement allowed before a person counts as moving. For example, 0.05 allows 5% of the longer side of the person’s box.",
  interaction_distance: "Maximum distance between person centers. For example, 1 allows one average body height.",
  phone_region_ratio: "Extra margin around a detected phone box. For example, 0.12 adds 12% of the person's height when checking the hand or face.",
  phone_k: "Each unit requires 0.3 seconds of overlap. For example, 4 requires 1.2 seconds.",
  phone_m: "Each unit spans 0.3 seconds. For example, 6 uses the last 1.8 seconds.",
  face_unverified_seconds: "Seconds to keep a verified name on the same track after the last confident face match. For example, 15 lets someone briefly turn away.",
  face_match_threshold: "Lowest face similarity that can count toward a match. For example, 0.35 rejects scores below 0.35.",
};
type Field = [
  key: string,
  label: string,
  min: number,
  max: number,
  step: number,
];
const groups: { title: string; fields: Field[] }[] = [
  {
    title:"Camera processing and evidence",
    fields:[["shared_fps","Shared FPS budget",1,15,1],["minimum_camera_fps","Minimum FPS per camera",1,15,1],["active_camera_cap","Active camera cap",1,64,1],["fusion_window_seconds","Fusion window (seconds)",0,60,1],["retention_days","Supporting snapshot retention (days)",1,3650,1],["primary_retention_days","Primary snapshot retention (days)",0,3650,1]]
  },{
    title: "Activity windows",
    fields: [
      ["inactivity_seconds", "Inactivity (seconds)", 1, 3600, 1],
      ["resting_seconds", "Resting (seconds)", 1, 3600, 1],
      ["phone_seconds", "Phone use (seconds)", 3, 120, 1],
      ["interaction_seconds", "Interaction (seconds)", 1, 3600, 1],
      ["cooldown_seconds", "Cooldown (seconds)", 1, 3600, 1],
    ],
  },
  {
    title: "Motion and proximity",
    fields: [
      ["motion_ratio", "Maximum movement / body size", 0.005, 0.5, 0.001],
      [
        "interaction_distance",
        "Interaction distance / body height",
        0.1,
        4,
        0.01,
      ],
      [
        "phone_region_ratio",
        "Hand or face radius / body height",
        0.01,
        0.5,
        0.01,
      ],
    ],
  },
  {
    title: "Phone and identity evidence",
    fields: [
      ["phone_k", "Required phone overlap (0.3 s units)", 1, 30, 1],
      ["phone_m", "Phone evidence window (0.3 s units)", 1, 30, 1],
      ["face_match_threshold", "Minimum face similarity", 0.1, 0.99, 0.01],
      ["face_unverified_seconds", "Unverified after (seconds)", 3, 60, 1],
    ],
  },
];

function ThresholdEditor({ values }: { values: Values }) {
  const client = useQueryClient();
  const [draft, setDraft] = useState<Values>(values);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function save(e: FormEvent) {
    e.preventDefault();
    setError("");
    setMessage("");
    if (draft.phone_k > draft.phone_m) {
      setError(
        "Required overlap cannot exceed the evidence window.",
      );
      return;
    }
    if (draft.primary_retention_days > 0 && draft.primary_retention_days !== values.primary_retention_days &&
        !window.confirm("Permanently delete primary snapshots older than " + draft.primary_retention_days + " days during scheduled cleanup? This includes existing images.")) return;
    setBusy(true);
    try {
      const saved = await api<Values>("settings", {
        method: "PATCH",
        body: JSON.stringify(draft),
      });
      client.setQueryData(["settings"], saved);
      setMessage("Settings saved. Active cameras refresh within 30 seconds.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save settings.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="stack" onSubmit={save}>
      <Panel title="Activity profile">
        <label className="field">
          Timing preset
          <select value={selectedProfile(draft)} onChange={(e) => {
            const name = e.target.value;
            if (name === "demo" || name === "shift") {
              setDraft({ ...draft, ...activityProfiles[name] });
              setMessage("");
            }
          }}>
            <option value="demo">Demo</option>
            <option value="shift">Shift</option>
            <option value="custom" disabled>Custom windows</option>
          </select>
          <small>Demo uses 10 seconds of inactivity and 8 seconds of rest for short recordings.
            Shift uses 60 seconds of inactivity and 30 seconds of rest for a working day.
            Both require 3 seconds of phone evidence. Save thresholds to apply your selection.</small>
        </label>
      </Panel>
      {groups.map((group) => (
        <Panel key={group.title} title={group.title}>
          <div className="settings-fields">
            {group.fields.map(([key, label, min, max, step]) => (
              <div className="field" key={key}>
                <label htmlFor={key}>{label}</label>
                <input
                  id={key}
                  aria-describedby={key + "-help"}
                  required
                  type="number"
                  min={min}
                  max={max}
                  step={step}
                  value={Number.isFinite(draft[key]) ? draft[key] : ""}
                  onChange={(e) => {
                    setDraft({ ...draft, [key]: e.target.valueAsNumber });
                    setMessage("");
                  }}
                />
                <small id={key + "-help"}>{examples[key]}</small>
              </div>
            ))}
          </div>
        </Panel>
      ))}
      {error && <Notice error>{error}</Notice>}
      {message && <Notice>{message}</Notice>}
      <div>
        <button className="action" disabled={busy}>
          {busy ? "Saving…" : "Save thresholds"}
        </button>
      </div>
    </form>
  );
}
export function SettingsPage() {
  const query = useQuery({
    queryKey: ["settings"],
    queryFn: () => api<Values>("settings"),
  });
  const client = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function seed() {
    setBusy(true);
    setMessage("");
    setError("");
    try {
      const result = await api<{ added: number }>("settings/demo-data", {
        method: "POST",
      });
      setMessage(
        result.added
          ? "Added " + result.added + " synthetic events."
          : "The demo events are already present.",
      );
      await Promise.all(
        ["events", "employees", "cameras"].map((key) =>
          client.invalidateQueries({ queryKey: [key] }),
        ),
      );
      setConfirm(false);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Demo data could not be added.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack">
      {query.isPending ? (
        <Skeleton />
      ) : query.error ? (
        <Notice error>{query.error.message}</Notice>
      ) : (
        <ThresholdEditor values={query.data!} />
      )}
      <AuditHistory />
      <Panel title="Demo data">
        <p>
          Populate the workspace with labelled synthetic events and generated
          snapshots.
        </p>
        <button
          className="action quiet"
          onClick={() => {
            setConfirm(true);
            setError("");
          }}
        >
          Add demo data
        </button>
        {message && <Notice>{message}</Notice>}
      </Panel>
      {confirm && (
        <Modal title="Add demo data?" close={() => setConfirm(false)}>
          <div className="stack">
            <p>
              This adds up to 24 demo events and three synthetic employee
              records to this organization.
            </p>
            {error && <Notice error>{error}</Notice>}
            <button disabled={busy} className="action" onClick={seed}>
              {busy ? "Adding…" : "Add demo data"}
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
