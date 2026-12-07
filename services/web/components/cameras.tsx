"use client";
import { useQuery } from "@tanstack/react-query";
import { Camera as CameraIcon, Plus, Radio } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { CoveragePanel } from "./coverage";
import { Departments, useDepartments } from "./departments";
import { api, request } from "../lib/api";
import { Badge, Empty, Modal, Notice, Skeleton } from "./workspace-ui";

type Region={station_id:string;left:number;top:number;right:number;bottom:number};
export type Camera = {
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
          Workstations in view<select value={mode} onChange={e=>setMode(e.target.value as Camera["mode"])}><option value="single">One workstation</option><option value="several">Several workstations</option></select>
        </label>
        {mode==="several" && <fieldset className="stack"><legend>Workstation rectangles</legend><p>Enter edges as fractions of the camera image. The bottom centre of a person?s box selects the station.</p>
          <svg viewBox="0 0 100 100" aria-label="Station region preview" role="img" style={{width:"100%",height:180,background:"var(--canvas)"}} preserveAspectRatio="none">
            {image && <image href={image} width="100" height="100" preserveAspectRatio="none"/>}
            {regions.map((r,i)=><rect key={i} x={100*r.left} y={100*r.top} width={100*Math.max(0,r.right-r.left)} height={100*Math.max(0,r.bottom-r.top)} stroke="currentColor" strokeWidth=".5" fill="rgba(60,160,110,.25)"/>)}</svg>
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
                      ["online", "starting", "error", "waiting"].includes(c.status)
                        ? "stop"
                        : "start",
                    )
                  }
                >
                  {["online", "starting", "error", "waiting"].includes(c.status)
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

export function Feed({ camera, debug = false, tile = false }: { camera: Camera; debug?: boolean; tile?: boolean }) {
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
  const groups = useDepartments();
  const [focus, setFocus] = useState("");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  async function control(id: string, action: "start" | "stop") {
    setBusy(id);
    setMessage("");
    try {
      const result = await api<{cameras: {status: string}[]}>("departments/"+id+"/"+action,{method:"POST"});
      const failures = result.cameras.filter(c => c.status === "error").length;
      if (failures) setMessage(failures+" camera command(s) failed. Check the camera sources and retry.");
      await list.refetch();
    } catch (e) { setMessage(e instanceof Error ? e.message : "Camera controls unavailable."); }
    finally { setBusy(""); }
  }
  if (list.isPending || groups.isPending) return <Skeleton/>;
  if (list.error || groups.error) return <Notice error>{list.error?.message || groups.error?.message}</Notice>;
  if (!groups.data.length) return <Empty>No departments assigned.</Empty>;
  const focused = list.data.find(c => c.id === focus);
  return <div className="stack">
    {message && <Notice error>{message}</Notice>}
    {groups.data.map(d => {
      const rooms = new Set(d.areas.map(a=>a.id));
      const cameras = list.data.filter(c=>rooms.has(c.area_id));
      const live = cameras.filter(c=>c.status==="online").length;
      const waiting = cameras.filter(c=>c.status==="waiting").length;
      const isOpen = !collapsed.has(d.id);
      return <section key={d.id} className="panel stack">
        <div className="camera-heading"><h2><button className="action quiet" aria-expanded={isOpen} aria-controls={"rooms-"+d.id} onClick={() => setCollapsed(prev => {
          const next = new Set(prev); if (next.has(d.id)) next.delete(d.id); else next.add(d.id); return next;
        })}>{d.name}</button></h2><span>{live} live ? {waiting} waiting</span></div>
        <div className="toolbar">
          <button className="action" disabled={!cameras.length || !!busy} onClick={() => control(d.id,"start")}>Start department</button>
          <button className="action quiet" disabled={!cameras.length || !!busy} onClick={() => control(d.id,"stop")}>Stop department</button>
        </div>
        {isOpen && <div className="stack" id={"rooms-"+d.id}>
          {!d.areas.length && <Empty>No areas in this department.</Empty>}
          {d.areas.map(a => {
            const members = cameras.filter(c=>c.area_id===a.id);
            return <section key={a.id}><h3>{a.name}</h3>
              {!members.length ? <Empty>No cameras in this area.</Empty> :
                <div className="workspace-grid">{members.map(c => <article className="panel stack" key={c.id}>
                  {c.status === "online" ? <>
                    <Feed camera={c} tile={cameras.length > 1} debug={cameras.length === 1}/>
                    <div className="toolbar"><Badge tone="ok">Live</Badge><button className="action quiet" onClick={()=>setFocus(c.id)}>Focus on {c.name}</button></div>
                  </> : <div className="camera-heading"><strong>{c.name}</strong><Badge>{c.status==="unavailable"?"error":c.status}</Badge></div>}
                </article>)}</div>}
            </section>;
          })}
        </div>}
      </section>;
    })}
    <CoveragePanel live/>
    {focus && <Modal title={focused?.name || "Camera"} close={()=>setFocus("")}>
      {focused?.status==="online" ? <Feed camera={focused} debug/> : <Empty>Camera offline.</Empty>}
    </Modal>}
  </div>;
}
