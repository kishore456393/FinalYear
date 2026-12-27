"use client";
import { CameraHealth, QualityCheck } from "./monitoring";
import type { Quality } from "../lib/monitoring";
import { useQuery } from "@tanstack/react-query";
import { Camera as CameraIcon, Plus, Radio, ChevronDown } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { useDepartments, type Department } from "./departments";
import { api, request } from "../lib/api";
import { cameraArea, cameraAreaName, cameraIsActive, departmentCameras } from "../lib/camera-groups";
import { Badge, Empty, Modal, Notice, Skeleton } from "./workspace-ui";

type Region={station_id:string;left:number;top:number;right:number;bottom:number};
type RuleDiagnostic = {
  motion: number | null;
  phone_overlap: boolean | null;
  distance: number | null;
  motion_limit?: number | null;
  resting_pose?: boolean | null;
  inactivity_elapsed?: number | null;
  inactivity_target?: number | null;
  inactivity_fired?: boolean | null;
  resting_elapsed?: number | null;
  resting_target?: number | null;
  resting_fired?: boolean | null;
};
export type Camera = {
  face_quality?: Quality;
  stale?: boolean;
  references_ready?: boolean;
  cpu_percent?: number | null;
  ram_percent?: number | null;
  reconnects?: number;
  frame_age_seconds?: number | null;
  regions:Region[];
  area_id: string;
  mode: 'single' | 'several';
  station_id: string | null;
  id: string;
  name: string;
  source_type: string;
  source_label: string;
  status: string;
  fps: number;
  latency_ms: number;
  gpu_memory_mb: number;
  matches: Record<string, {best_score: number | null; votes: number}>;
  rules: Record<string, RuleDiagnostic>;
  rules_ready?: boolean | null;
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
  areaId,
  close,
  saved,
}: {
  camera?: Camera;
  areaId: string;
  close: () => void;
  saved: () => void;
}) {
  const [name, setName] = useState(camera?.name ?? "");
  const [type, setType] = useState(camera?.source_type ?? "http");
  const [mode,setMode]=useState(camera?.mode ?? "single");
  const [regions,setRegions]=useState<Region[]>(camera?.regions ?? []);
  const [station,setStation]=useState(camera?.station_id ?? "");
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
    regions:mode==="several"?regions:[],
    mode, station_id: mode==="single" ? station || null : null,
    ...(!camera && { area_id: areaId }),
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
    <Modal drawer title={camera ? "Edit camera" : "Add camera"} close={() => { if (!busy) close(); }}>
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
          Workstations in view<select value={mode} onChange={e=>setMode(e.target.value as Camera["mode"])}><option value="single">One workstation</option><option value="several">Several workstations</option></select>
        </label>
        {mode==="several" && <fieldset className="stack"><legend>Workstation rectangles</legend><p>Enter edges as fractions of the camera image. The bottom centre of a person’s box selects the station.</p>
          <svg viewBox="0 0 100 100" aria-label="Station region preview" role="img" style={{width:"100%",height:180,background:"var(--canvas)"}} preserveAspectRatio="none">
            {image && <image href={image} width="100" height="100" preserveAspectRatio="none"/>}
            {regions.map((r,i)=><rect key={i} x={100*r.left} y={100*r.top} width={100*Math.max(0,r.right-r.left)} height={100*Math.max(0,r.bottom-r.top)} stroke="currentColor" strokeWidth=".5" fill="var(--accent)" fillOpacity=".24"/>)}</svg>
          {regions.map((r,i)=><fieldset className="stack" key={i}><legend>Region {i+1}</legend><label>Station ID<input required value={r.station_id} onChange={e=>setRegions(regions.map((v,j)=>j===i?{...v,station_id:e.target.value}:v))}/></label>
            {(["left","top","right","bottom"] as const).map(k=><label key={k}>{k}<input type="number" min="0" max="1" step="0.01" required value={r[k]} onChange={e=>setRegions(regions.map((v,j)=>j===i?{...v,[k]:Number(e.target.value)}:v))}/></label>)}
            <button type="button" onClick={()=>setRegions(regions.filter((_,j)=>i!==j))}>Remove region</button></fieldset>)}
          <button type="button" className="action quiet" onClick={()=>setRegions([...regions,{station_id:crypto.randomUUID(),left:.1,top:.1,right:.9,bottom:.9}])}>Add region</button></fieldset>}
        {mode==="single" && <label className="field">Station ID (optional)<input value={station} onChange={e=>setStation(e.target.value)} placeholder="Shared workstation UUID"/><button type="button" className="action quiet" onClick={()=>setStation(crypto.randomUUID())}>Generate station ID</button></label>}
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
                    : type === "http"
                      ? "http://192.168.1.42:8080/video"
                      : "Enter the RTSP camera URL"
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
async function controlDepartment(id: string, action: "start" | "stop") {
  const result = await api<{ cameras: { status: string }[] }>(
    "departments/" + id + "/" + action,
    { method: "POST" },
  );
  const failures = result.cameras.filter(camera => camera.status === "error").length;
  return failures ? `${failures} camera command(s) failed. Check the camera sources and retry.` : "";
}

type SetupDialog =
  | { kind: "create" }
  | { kind: "existing"; department: Department }
  | { kind: "camera"; areaId: string; camera?: Camera }
  | { kind: "delete"; target: Camera | Department; resource: "cameras" | "departments" };

export function Cameras() {
  const list = useCameras();
  const groups = useDepartments();
  const [dialog, setDialog] = useState<SetupDialog>();
  const [lastCreated, setLastCreated] = useState("");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ text: string; error?: boolean }>();

  function open(next?: SetupDialog) {
    setValue("");
    setNotice(undefined);
    setDialog(next);
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setNotice(undefined);
    try {
      await action();
    } catch (error) {
      setNotice({ text: error instanceof Error ? error.message : "Camera setup failed.", error: true });
    } finally {
      setBusy(false);
    }
  }

  async function assignmentArea(department: Department) {
    const existing = cameraArea(department);
    if (existing) return existing.id;
    try {
      const area = await api<{ id: string }>("departments/" + department.id + "/areas", {
        method: "POST",
        body: JSON.stringify({ name: cameraAreaName }),
      });
      await groups.refetch();
      return area.id;
    } catch (error) {
      const updated = (await groups.refetch()).data?.find(group => group.id === department.id);
      const area = updated && cameraArea(updated);
      if (area) return area.id;
      throw error;
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      if (dialog?.kind === "create") {
        const department = await api<Department>("departments", {
          method: "POST",
          body: JSON.stringify({ name: value.trim() }),
        });
        await groups.refetch();
        setLastCreated(department.id);
      } else if (dialog?.kind === "existing") {
        const areaId = await assignmentArea(dialog.department);
        await api("cameras/" + value + "/area", {
          method: "PATCH",
          body: JSON.stringify({ area_id: areaId }),
        });
        await list.refetch();
      } else if (dialog?.kind === "delete") {
        const destination = value && dialog.resource === "departments"
          ? "?" + new URLSearchParams({ move_to: value })
          : "";
        await api(dialog.resource + "/" + dialog.target.id + destination, { method: "DELETE" });
        await Promise.all([groups.refetch(), list.refetch()]);
      }
      open();
    });
  }

  if (list.isPending || groups.isPending) return <Skeleton />;
  if (list.error || groups.error) return <Notice error>{list.error?.message || groups.error?.message}</Notice>;
  const cameras = list.data;
  const departments = groups.data.filter(group =>
    !group.is_default || departmentCameras(group, cameras).length > 0,
  ).sort((a, b) =>
    Number(b.id === lastCreated) - Number(a.id === lastCreated),
  );
  const outsideCameras = dialog?.kind === "existing"
    ? cameras.filter(camera => !dialog.department.areas.some(area => area.id === camera.area_id))
    : [];

  return <div className="stack">
    {groups.data.some(department => department.can_create_department) &&
      <div className="toolbar">
        <button className="action" disabled={busy} onClick={() => open({ kind: "create" })}>
          <Plus size={16} /> Create department
        </button>
      </div>}
    {!dialog && notice && <Notice error={notice.error}>{notice.text}</Notice>}
    {!departments.length && <Empty>
      {groups.data.some(department => department.can_create_department)
        ? "Create a department to add cameras."
        : "No camera departments to show."}
    </Empty>}
    {departments.map(department => {
      const members = departmentCameras(department, cameras);
      return <section className="panel stack" key={department.id}>
        <h2>{department.name}</h2>
        <div className="toolbar">
          <button className="action quiet" disabled={busy} onClick={() => open({ kind: "existing", department })}>
            Add existing camera
          </button>
          <button className="action quiet" disabled={busy} onClick={() => run(async () => {
            const areaId = await assignmentArea(department);
            open({ kind: "camera", areaId });
          })}>
            Add new camera
          </button>
          {(["start", "stop"] as const).map(action =>
            <button key={action} className={action === "start" ? "action" : "action quiet"}
              disabled={busy || !members.length} onClick={() => run(async () => {
                const failure = await controlDepartment(department.id, action);
                await list.refetch();
                setNotice(failure
                  ? { text: failure, error: true }
                  : { text: action === "start"
                    ? `${department.name} start requested. Open Live to watch the feeds.`
                    : `${department.name} cameras stopped.` });
              })}>
              {action === "start" ? "Start" : "Stop"}
            </button>,
          )}
          {!!members.length && <Link className="action quiet" href="/live">View Live</Link>}
          {!department.is_default &&
            <button className="action quiet destructive" disabled={busy} onClick={() =>
              open({ kind: "delete", target: department, resource: "departments" })}>
              Delete department
            </button>}
        </div>
        {!members.length && <Empty>Add cameras to this department to start detection.</Empty>}
        {!!members.length && <div className="workspace-grid">
          {members.map(camera => <article className="panel stack" key={camera.id}>
            <div className="camera-heading"><CameraIcon /><Badge tone={camera.status === "online" ? "ok" : ""}>{camera.status}</Badge></div>
            <h3>{camera.name}</h3>
            <p>{camera.source_label}</p>
            <div className="toolbar">
              <button className="action quiet" disabled={busy} onClick={() => open({ kind: "camera", areaId: camera.area_id, camera })}>Edit</button>
              {["online", "starting", "error", "waiting"].includes(camera.status) &&
                <button className="action quiet" disabled={busy} onClick={() => run(async () => {
                  await api("cameras/" + camera.id + "/stop", { method: "POST" });
                  await list.refetch();
                })}>Stop camera</button>}
              <button className="action quiet destructive" disabled={busy} onClick={() =>
                open({ kind: "delete", target: camera, resource: "cameras" })}>
                Delete camera
              </button>
            </div>
          </article>)}
        </div>}
      </section>;
    })}
    {dialog?.kind === "camera" && <CameraEditor camera={dialog.camera} areaId={dialog.areaId}
      close={() => open()} saved={() => { open(); void list.refetch(); }} />}
    {dialog?.kind === "delete" &&
      <Modal title={dialog.resource === "cameras" ? "Delete camera" : "Delete department"}
        close={() => { if (!busy) open(); }}>
        <form className="stack" onSubmit={submit}>
          <p>Delete <strong>{dialog.target.name}</strong>?</p>
          <p>{dialog.resource === "cameras"
            ? "Stop the camera first. Its saved alerts and coverage will remain."
            : "Stop this department’s cameras first. You can move its cameras and employees together. Recorded history stays in Reports."}</p>
          {dialog.resource === "departments" &&
            <label className="field">Move cameras and employees to
              <select value={value} onChange={event => setValue(event.target.value)}>
                <option value="">No move · delete an empty department</option>
                {groups.data.filter(group => group.id !== dialog.target.id).map(group =>
                  <option key={group.id} value={group.id}>{group.name}</option>,
                )}
              </select>
            </label>}
          {notice && <Notice error>{notice.text}</Notice>}
          <div className="toolbar">
            <button type="button" className="action quiet" disabled={busy} onClick={() => open()}>Cancel</button>
            <button className="action destructive" disabled={busy}>{value ? "Move and delete" : "Delete"}</button>
          </div>
        </form>
      </Modal>}
    {(dialog?.kind === "create" || dialog?.kind === "existing") &&
      <Modal title={dialog.kind === "create" ? "Create department" : "Add a camera to " + dialog.department.name}
        close={() => { if (!busy) open(); }}>
        <form className="stack" onSubmit={submit}>
          {dialog.kind === "create" ?
            <label className="field">Department name
              <input required maxLength={100} value={value} onChange={event => setValue(event.target.value)} />
            </label> : outsideCameras.length ?
              <label className="field">Camera to move
                <select required value={value} onChange={event => setValue(event.target.value)}>
                  <option value="" disabled>Select a stopped camera</option>
                  {outsideCameras.map(camera => {
                    const stopped = ["offline", "stopped"].includes(camera.status);
                    const current = departments.find(group => group.areas.some(area => area.id === camera.area_id));
                    return <option key={camera.id} value={camera.id} disabled={!stopped}>
                      {camera.name} · {current?.name}{stopped ? "" : " · Stop first"}
                    </option>;
                  })}
                </select>
              </label> : <Empty>No existing cameras outside this department. Use Add new camera.</Empty>}
          {notice && <Notice error={notice.error}>{notice.text}</Notice>}
          {(dialog.kind === "create" || outsideCameras.length > 0) &&
            <button className="action" disabled={busy || !value.trim()}>
              {dialog.kind === "create" ? "Create department" : "Move camera"}
            </button>}
        </form>
      </Modal>}
  </div>;
}

function ruleTimer(elapsed?: number | null, target?: number | null, fired?: boolean | null) {
  if (elapsed == null || target == null) return "—";
  return `${elapsed.toFixed(1)} / ${target} s${fired ? " (triggered)" : ""}`;
}

export function Feed({ camera, debug = false, tile = false, focused = false }: { camera: Camera; debug?: boolean; tile?: boolean; focused?: boolean }) {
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
          setUrl(result.url + (tile ? "&tile=true" : ""));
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
  }, [camera.id, attempt, tile]);
  return (
    <div className="feed">
      <div className="camera-heading">
        <strong>
          <Radio size={16} />
          {focused ? "Live feed" : camera.name}
        </strong>
        <span className="telemetry">
          {camera.fps.toFixed(1)} FPS · {Math.round(camera.latency_ms)} ms
        </span>
      </div>
      {error ? (
        <Notice error>
          {error} <button onClick={() => retry(attempt + 1)}>Retry</button>
        </Notice>
      ) : url ? (
        <div className="feed-media">
        <img
          src={url}
          alt={"Live activity tracking at " + camera.name}
          onError={() => {
            setError("Live stream interrupted.");
            setUrl("");
          }}
        />
        {debug && showRules && (
          <div className="rule-overlay">
            {camera.rules_ready === false && <div>Activity settings haven’t loaded on this camera.</div>}
            {camera.rules_ready !== false && !Object.keys(camera.rules ?? {}).length && <div>No active tracks to measure.</div>}
            {Object.entries(camera.rules ?? {}).map(([id, rule]) => (
              <div key={id}>
                <div>
                  Track {id} · {rule.motion == null ? "Motion unavailable" : `Motion ${rule.motion.toFixed(3)}`}
                  {rule.motion_limit != null && ` · Limit ${rule.motion_limit.toFixed(3)}`}
                </div>
                <div>Inactivity {ruleTimer(rule.inactivity_elapsed, rule.inactivity_target, rule.inactivity_fired)}</div>
                <div>
                  Resting {ruleTimer(rule.resting_elapsed, rule.resting_target, rule.resting_fired)}
                  {rule.resting_pose === false && " · Resting pose not detected"}
                </div>
                <div>Phone {rule.phone_overlap == null ? "—" : rule.phone_overlap ? "overlap" : "no overlap"} · Nearest {rule.distance?.toFixed(2) ?? "—"}</div>
              </div>
            ))}
          </div>
        )}
        </div>
      ) : (
        <Skeleton />
      )}
      {debug && <QualityCheck camera={camera} />}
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
  const groups = useDepartments();
  const [focus, setFocus] = useState("");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  async function control(id: string, action: "start" | "stop") {
    setBusy(id);
    setMessage("");
    try {
      setMessage(await controlDepartment(id, action));
      await list.refetch();
    } catch (e) { setMessage(e instanceof Error ? e.message : "Camera controls unavailable."); }
    finally { setBusy(""); }
  }
  if (list.isPending || groups.isPending) return <Skeleton/>;
  if (list.error || groups.error) return <Notice error>{list.error?.message || groups.error?.message}</Notice>;
  if (!groups.data.length) return <Empty>No departments assigned.</Empty>;
  const focused = list.data.find(c => c.id === focus);
  const activeDepartments = groups.data
    .map(department => ({ department, cameras: departmentCameras(department, list.data) }))
    .filter(group => group.cameras.some(cameraIsActive));
  return <div className="stack">
    {message && <Notice error>{message}</Notice>}
    {list.data.length > 0 && <CameraHealth cameras={list.data} />}
    {!activeDepartments.length && <Empty>No active departments. Start cameras on the Cameras page.</Empty>}
    {activeDepartments.map(({ department: d, cameras }) => {
      const live = cameras.filter(c=>c.status==="online").length;
      const waiting = cameras.filter(c=>c.status==="waiting").length;
      const isOpen = !collapsed.has(d.id);
      return <section key={d.id} className="panel stack">
        <div className="camera-heading"><h2><button className="department-toggle" aria-expanded={isOpen} aria-controls={"feeds-"+d.id} onClick={() => setCollapsed(prev => {
          const next = new Set(prev); if (next.has(d.id)) next.delete(d.id); else next.add(d.id); return next;
        })}><ChevronDown size={17} aria-hidden="true" />{d.name}</button></h2><span>{live} live · {waiting} waiting</span></div>
        <div className="toolbar live-actions">
          <button className="action" disabled={!cameras.length || !!busy} onClick={() => control(d.id,"start")}>Start department</button>
          <button className="action quiet" disabled={!cameras.length || !!busy} onClick={() => control(d.id,"stop")}>Stop department</button>
        </div>
        <div id={"feeds-"+d.id} hidden={!isOpen}>
          {isOpen && <div className="feed-grid">{cameras.map(c => <article className="feed-tile" key={c.id}>
                  {c.status === "online" ? <>
                    <Feed camera={c} tile={cameras.length > 1} debug={cameras.length === 1}/>
                    <div className="toolbar"><Badge tone={c.stale ? "warn" : "ok"}>{c.stale ? "Stalled" : "Live"}</Badge><button className="action quiet" onClick={()=>setFocus(c.id)}>Focus on {c.name}</button></div>
                  </> : <div className="camera-heading"><strong>{c.name}</strong><Badge>{c.status==="unavailable"?"error":c.status}</Badge></div>}
            </article>)}</div>}
        </div>
      </section>;
    })}
    {focus && <Modal title={focused?.name || "Camera"} close={()=>setFocus("")}>
      {focused?.status==="online" ? <Feed camera={focused} debug focused/> : <Empty>Camera offline.</Empty>}
    </Modal>}
  </div>;
}
