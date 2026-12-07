"use client";
import {useState, type FormEvent} from "react";
import {useQuery} from "@tanstack/react-query";
import {api, type Employee} from "../lib/api";
import {useDepartments} from "./departments";
import {Empty, Notice, Skeleton} from "./workspace-ui";

type Shift={id:string;station_id:string;employee_id:string;starts_at:string;ends_at:string};
export function Roster({employees}:{employees:Employee[]}) {
  const groups=useDepartments();
  const [selected,select]=useState("");
  const group=groups.data?.find(g=>g.id===selected) ?? groups.data?.[0];
  const path="departments/"+group?.id+"/roster";
  const shifts=useQuery({queryKey:["roster",group?.id],enabled:!!group,queryFn:()=>api<Shift[]>(path)});
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  async function change(method:string,url:string,body?:object){
    setBusy(true);setError("");
    try{await api(url,{method,body:body && JSON.stringify(body)});await shifts.refetch();}
    catch(e){setError(e instanceof Error?e.message:"Could not change assignment.");}
    finally{setBusy(false);}
  }
  function save(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    const data=new FormData(e.currentTarget);
    void change("POST",path,{station_id:data.get("station"),employee_id:data.get("employee"),starts_at:new Date(String(data.get("start"))).toISOString(),ends_at:new Date(String(data.get("end"))).toISOString()});
  }
  return <section className="panel stack"><h2>Shift roster</h2><p>Assignments are review hints. They do not identify a person.</p>
    {groups.error && <Notice error>{groups.error.message}</Notice>}
    {groups.isPending ? <Skeleton/> : !group ? <Empty>No departments assigned.</Empty> : <>
      <label className="field">Department<select value={group.id} onChange={e=>select(e.target.value)}>{groups.data?.map(g=><option key={g.id} value={g.id}>{g.name}</option>)}</select></label>
      <form className="stack" onSubmit={save}><label className="field">Employee<select required name="employee" defaultValue=""><option value="">Select employee</option>{employees.filter(e=>e.is_active && e.consent && (e.department===group.name || (!e.department && group.is_default))).map(e=><option key={e.id} value={e.id}>{e.name}</option>)}</select></label>
      <label className="field">Station ID<input required name="station" placeholder="Workstation UUID from Cameras"/></label>
      <label className="field">Shift start<input required type="datetime-local" name="start"/></label>
      <label className="field">Shift end<input required type="datetime-local" name="end"/></label>
      <button className="action" disabled={busy}>Assign shift</button></form>
      {shifts.isPending?<Skeleton/>:shifts.error?<Notice error>{shifts.error.message}</Notice>:shifts.data?.length?shifts.data.map(s=><div key={s.id} className="panel"><strong>{employees.find(e=>e.id===s.employee_id)?.name ?? "Employee"}</strong><p>{s.station_id}</p><p>{new Date(s.starts_at).toLocaleString()} – {new Date(s.ends_at).toLocaleString()}</p><button className="action quiet" disabled={busy} onClick={()=>change("DELETE",path+"/"+s.id)}>Remove assignment</button></div>):<Empty>No shifts assigned.</Empty>}
    </>}
    {error && <Notice error>{error}</Notice>}</section>;
}
