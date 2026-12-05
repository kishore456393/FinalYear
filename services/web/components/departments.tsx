"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, MapPin, Pencil, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../lib/api";
import type { Camera } from "./cameras";
import { Empty, Modal, Notice, Skeleton } from "./workspace-ui";

type Room = { id: string; name: string };
type Department = Room & { areas: Room[]; is_default: boolean; can_create_department: boolean };
type Edit = { title: string; path: string; method: "POST" | "PATCH" | "DELETE"; name: string };

export function useDepartments() {
  return useQuery({queryKey: ["departments"], queryFn: () => api<Department[]>("departments")});
}

export function Departments({ cameras }: { cameras: Camera[] }) {
  const list = useDepartments();
  const cache = useQueryClient();
  const [edit, setEdit] = useState<Edit>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  function open(title: string, path: string, method: Edit["method"], name = "") {
    setError("");
    setEdit({title, path, method, name});
  }
  async function save(e: FormEvent) {
    e.preventDefault();
    if (!edit) return;
    setBusy(true);
    setError("");
    try {
      await api(edit.path, {method: edit.method, body: edit.method === "DELETE" ? undefined : JSON.stringify({name: edit.name})});
      await Promise.all(["departments","employees","cameras"].map(key => cache.invalidateQueries({queryKey: [key]})));
      setEdit(undefined);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save the location.");
    } finally { setBusy(false); }
  }
  function controls(location: Room, path: string) {
    return <>
      <button className="icon-button" aria-label={"Rename " + location.name} onClick={() => open("Rename location", path, "PATCH", location.name)}><Pencil size={16}/></button>
      <button className="icon-button" aria-label={"Delete " + location.name} onClick={() => open("Delete location", path, "DELETE", location.name)}><Trash2 size={16}/></button>
    </>;
  }
  return <section className="panel stack">
    <div className="camera-heading"><h2>Departments and areas</h2>
      {list.data?.some(d => d.can_create_department) && <button className="action quiet" onClick={() => open("Add department","departments","POST")}><Plus size={16}/>Add department</button>}
    </div>
    {list.isPending ? <Skeleton/> : list.error ? <Notice error>{list.error.message}</Notice> :
      !list.data.length ? <Empty>No departments assigned.</Empty> : list.data.map(d => <details key={d.id} open>
        <summary><Building2 size={16}/> {d.name}</summary>
        <div className="toolbar"><button className="action quiet" onClick={() => open("Add area","departments/"+d.id+"/areas","POST")}><Plus size={16}/>Add area</button>
          {!d.is_default && controls(d,"departments/"+d.id)}</div>
        {d.areas.length === 0 && <p>No areas yet.</p>}
        {d.areas.map(a => <div key={a.id} className="camera-heading"><span><MapPin size={16}/> {a.name}</span>
          <span>{cameras.filter(c => c.area_id === a.id).map(c => c.name).join(", ") || "No cameras"}</span>
          <span>{!(d.is_default && a.id === d.id) && controls(a,"areas/"+a.id)}</span>
        </div>)}
      </details>)}
    {edit && <Modal title={edit.title} close={() => {if (!busy) setEdit(undefined);}}>
      <form className="stack" onSubmit={save}>
        {edit.method === "DELETE" ? <p>Delete {edit.name}? Only empty locations without recorded history can be deleted.</p> :
          <label className="field">Name<input required maxLength={100} value={edit.name} onChange={e => setEdit({...edit,name:e.target.value})}/></label>}
        {error && <Notice error>{error}</Notice>}
        <button className="action" disabled={busy}>{busy ? "Saving…" : edit.method === "DELETE" ? "Delete" : "Save"}</button>
      </form>
    </Modal>}
  </section>;
}
