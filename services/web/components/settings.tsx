"use client";
import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Modal, Notice, Panel, Skeleton } from "./workspace-ui";

type Values = Record<string, number>;
type Field = [
  key: string,
  label: string,
  min: number,
  max: number,
  step: number,
];
const groups: { title: string; fields: Field[] }[] = [
  {
    title: "Activity windows",
    fields: [
      ["inactivity_seconds", "Inactivity (seconds)", 1, 3600, 1],
      ["resting_seconds", "Resting (seconds)", 1, 3600, 1],
      ["phone_seconds", "Phone use (seconds)", 1, 120, 1],
      ["interaction_seconds", "Interaction (seconds)", 1, 3600, 1],
      ["cooldown_seconds", "Cooldown (seconds)", 1, 3600, 1],
    ],
  },
  {
    title: "Motion and proximity",
    fields: [
      ["motion_ratio", "Maximum movement / body height", 0.005, 0.5, 0.001],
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
      ["phone_k", "Positive phone checks required", 1, 30, 1],
      ["phone_m", "Phone checks in window", 1, 30, 1],
      ["face_match_threshold", "Minimum face similarity", 0.1, 0.99, 0.01],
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
        "Positive checks cannot exceed the number of checks in the window.",
      );
      return;
    }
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
      {groups.map((group) => (
        <Panel key={group.title} title={group.title}>
          <div className="settings-fields">
            {group.fields.map(([key, label, min, max, step]) => (
              <label className="field" key={key}>
                {label}
                <input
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
              </label>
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
