"use client";
import { useQuery } from "@tanstack/react-query";
import { Camera as CameraIcon, Plus, Radio } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Departments, useDepartments } from "./departments";
import { api, request } from "../lib/api";
import { Badge, Empty, Modal, Notice, Skeleton } from "./workspace-ui";

export type Camera = {
  area_id: string;
  id: string;
  name: string;
  source_type: string;
  source_label: string;
  status: string;
  fps: number;
  latency_ms: number;
  gpu_memory_mb: number;
  matches: Record<string, {best_score: number | null; votes: number}>;
  rules: Record<string, {motion: number | null; phone_overlap: boolean | null; distance: number | null}>;
};
export function useCameras() {
  return useQuery({
    queryKey: ["cameras"],
    queryFn: () => api<Camera[]>("cameras"),
    refetchInterval: 4000,
  });
}

function CameraEditor({
  camera,
  close,
  saved,
}: {
  camera?: Camera;
  close: () => void;
  saved: () => void;
}) {
  const [name, setName] = useState(camera?.name ?? "");
  const [type, setType] = useState(camera?.source_type ?? "file");
  const locations = useDepartments();
  const [area, setArea] = useState(camera?.area_id ?? "");
  const [source, setSource] = useState("");
  const [image, setImage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(
    () => () => {
      if (image) URL.revokeObjectURL(image);
    },
    [image],
  );
  const data = {
    name: name || "Source test",
    source_type: type,
    source: source || null,
    area_id: area || locations.data?.find(d => d.is_default)?.id || locations.data?.[0]?.areas[0]?.id,
  };
  async function test() {
    setError("");
    setBusy(true);
    setImage("");
    try {
      const result = await request("cameras/test", {
        method: "POST",
        body: JSON.stringify(data),
      });
      setImage(URL.createObjectURL(await result.blob()));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Source unavailable.");
    } finally {
      setBusy(false);
    }
  }
  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(camera ? "cameras/" + camera.id : "cameras", {
        method: camera ? "PATCH" : "POST",
        body: JSON.stringify(data),
      });
      saved();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save camera.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal drawer title={camera ? "Edit camera" : "Add camera"} close={close}>
      <form className="stack" onSubmit={save}>
        <label className="field">
          Camera name
          <input
            required
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="field">
          Area
          <select required value={data.area_id ?? ""} onChange={e => setArea(e.target.value)}>
            <option value="" disabled>Select an area</option>
            {locations.data?.map(d => <optgroup key={d.id} label={d.name}>{d.areas.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</optgroup>)}
          </select>
        </label>
        {locations.error && <Notice error>{locations.error.message}</Notice>}
        <label className="field">
          Source type
          <select
            value={type}
            onChange={(e) => {
              setType(e.target.value);
              setSource("");
              setImage("");
            }}
          >
            <option value="file">Video file</option>
            <option value="webcam">Laptop webcam</option>
            <option value="http">HTTP / MJPEG camera</option>
            <option value="rtsp">RTSP camera</option>
          </select>
        </label>
        <label className="field">
          Private source
          <input
            type="password"
            autoComplete="off"
            value={source}
            onChange={(e) => {
              setSource(e.target.value);
              setImage("");
            }}
            required={!camera || camera.source_type !== type}
            placeholder={
              camera?.source_type === type
                ? "Leave blank to keep current source"
                : type === "file"
                  ? "Full Windows video path"
                  : type === "webcam"
                    ? "Webcam index, e.g. 0"
                    : "Enter the camera URL"
            }
          />
        </label>
        <button
          type="button"
          className="action quiet"
          disabled={busy || !source}
          onClick={test}
        >
          Test source
        </button>
        {image && (
          <img
            className="capture-video"
            src={image}
            alt="Camera source preview"
          />
        )}
        {error && <Notice error>{error}</Notice>}
        <button className="action" disabled={busy}>
          {busy ? "Working…" : "Save camera"}
        </button>
      </form>
    </Modal>
  );
}
export function Cameras() {
  const list = useCameras();
  const [editor, setEditor] = useState<Camera | "new">();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  async function change(camera: Camera, action: string) {
    setBusy(camera.id);
    setError("");
    try {
      await api("cameras/" + camera.id + "/" + action, { method: "POST" });
      await list.refetch();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Camera command failed.");
    } finally {
      setBusy("");
    }
  }
  return (
    <>
      <div className="toolbar">
        <button className="action" onClick={() => setEditor("new")}>
          <Plus size={16} />
          Add camera
        </button>
      </div>
      {error && <Notice error>{error}</Notice>}
      {list.isPending ? (
        <Skeleton />
      ) : list.error ? (
        <Notice error>{list.error.message}</Notice>
      ) : !list.data?.length ? (
        <Empty>Add a camera or a video file to start tracking.</Empty>
      ) : (
        <div className="workspace-grid">
          {list.data.map((c) => (
            <section className="panel" key={c.id}>
              <div className="camera-heading">
                <CameraIcon />
                <Badge tone={c.status === "online" ? "ok" : ""}>
                  {c.status}
                </Badge>
              </div>
              <h2>{c.name}</h2>
              <p>{c.source_label}</p>
              <div className="toolbar">
                <button className="action quiet" onClick={() => setEditor(c)}>
                  Edit
                </button>
                <button
                  className="action"
                  disabled={busy === c.id || c.status === "unavailable"}
                  onClick={() =>
                    change(
                      c,
                      ["online", "starting", "error"].includes(c.status)
                        ? "stop"
                        : "start",
                    )
                  }
                >
                  {["online", "starting", "error"].includes(c.status)
                    ? "Stop"
                    : "Start"}
                </button>
              </div>
            </section>
          ))}
        </div>
      )}
      <Departments cameras={list.data ?? []} />
      {editor && (
        <CameraEditor
          camera={editor === "new" ? undefined : editor}
          close={() => setEditor(undefined)}
          saved={() => {
            setEditor(undefined);
            void list.refetch();
          }}
        />
      )}
    </>
  );
}

export function Feed({ camera, debug = false }: { camera: Camera; debug?: boolean }) {
  const [showRules, setShowRules] = useState(false);
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    let open = true;
    let timer: ReturnType<typeof setTimeout>;
    async function renew() {
      try {
        const result = await api<{ url: string; expires_at: number }>(
          "cameras/" + camera.id + "/live-url",
          { method: "POST" },
        );
        if (open) {
          setError("");
          setUrl(result.url);
          timer = setTimeout(
            renew,
            Math.max(1000, result.expires_at * 1000 - Date.now() - 10000),
          );
        }
      } catch (e) {
        if (open) {
          setUrl("");
          setError(e instanceof Error ? e.message : "Feed unavailable.");
        }
      }
    }
    setUrl("");
    void renew();
    return () => {
      open = false;
      clearTimeout(timer);
    };
  }, [camera.id, attempt]);
  return (
    <div className="feed">
      <div className="camera-heading">
        <strong>
          <Radio size={16} />
          {camera.name}
        </strong>
        <Badge tone="ok">
          {camera.fps.toFixed(1)} FPS · {Math.round(camera.latency_ms)} ms
        </Badge>
      </div>
      {error ? (
        <Notice error>
          {error} <button onClick={() => retry(attempt + 1)}>Retry</button>
        </Notice>
      ) : url ? (
        <div style={{ position: "relative" }}>
        <img
          src={url}
          alt={"Live activity tracking at " + camera.name}
          onError={() => {
            setError("Live stream interrupted.");
            setUrl("");
          }}
        />
        {debug && showRules && (
          <div style={{ position: "absolute", bottom: 8, left: 8, background: "rgba(0,0,0,.82)", color: "white", padding: 8, fontSize: 12 }}>
            {Object.entries(camera.rules ?? {}).map(([id, rule]) => (
              <div key={id}>
                Track {id} · Motion {rule.motion?.toFixed(3) ?? "—"} · Phone {rule.phone_overlap == null ? "—" : rule.phone_overlap ? "overlap" : "no overlap"} · Nearest {rule.distance?.toFixed(2) ?? "—"}
              </div>
            ))}
          </div>
        )}
        </div>
      ) : (
        <Skeleton />
      )}
      {debug && (
        <details>
          <summary>Face match diagnostics</summary>
          {Object.entries(camera.matches).length === 0 ? <p>No active tracks.</p> : (
            <ul>
              {Object.entries(camera.matches).map(([id, match]) => (
                <li key={id}>Track {id} · Best score {match.best_score?.toFixed(2) ?? "—"} · Consistent matches {match.votes}</li>
              ))}
            </ul>
          )}
        </details>
      )}
      {debug && <label><input type="checkbox" checked={showRules} onChange={(e) => setShowRules(e.target.checked)} /> Show rule test overlay</label>}
    </div>
  );
}
export function Live() {
  const list = useCameras();
  const online = list.data?.filter((c) => c.status === "online") ?? [];
  return list.isPending ? (
    <Skeleton />
  ) : list.error ? (
    <Notice error>{list.error.message}</Notice>
  ) : online.length ? (
    online.map((c) => <Feed key={c.id} camera={c} debug />)
  ) : (
    <Empty>Start a camera on the Cameras page to view live tracking.</Empty>
  );
}
