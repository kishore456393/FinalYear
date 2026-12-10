"use client";
import {useQuery} from "@tanstack/react-query";
import {Bar, BarChart, CartesianGrid, ResponsiveContainer, XAxis, YAxis, Tooltip} from "recharts";
import {api} from "../lib/api";
import {Empty, Notice, Panel, Skeleton} from "./workspace-ui";

type Coverage={camera_id:string;camera:string;area_id:string;department_id:string;department:string;live_seconds:number;observed_seconds:number;gaps:{start:string;end:string}[]};
export function CoveragePanel({
  department = "",
  area = "",
  camera = "",
  from = "",
  to = "",
}: {
  department?: string;
  area?: string;
  camera?: string;
  from?: string;
  to?: string;
}) {
  const query=useQuery({queryKey:["coverage",from,to],queryFn:()=>{
    const q=new URLSearchParams();
    if(from)q.set("start",new Date(from+"T00:00:00").toISOString());
    if(to){const end=new Date(to+"T00:00:00");end.setDate(end.getDate()+1);q.set("end",end.toISOString());}
    return api<Coverage[]>("reports/coverage?"+q);
  },refetchInterval:10000});
  const rows = (query.data ?? []).filter(
    (row) =>
      (!department || department === row.department_id) &&
      (!area || area === row.area_id) &&
      (!camera || camera === row.camera_id),
  );
  const totals=new Map<string,{label:string;live:number;total:number}>();
  for(const r of rows){
    for(const [key,label] of [["d"+r.department_id,"Department · "+r.department],["c"+r.camera_id,r.camera]]){
      const v=totals.get(key)??{label,live:0,total:0};
      v.live+=r.live_seconds;v.total+=r.observed_seconds;totals.set(key,v);
    }
  }
  const chart=[...totals.values()].filter(v=>v.total>0).map(v=>({label:v.label,coverage:Math.round(1000*v.live/v.total)/10}));
  return <Panel title="Camera and department coverage">
    {query.isPending?<Skeleton/>:query.error?<Notice error>{query.error.message}</Notice>:!rows.length?<Empty>No coverage observations in this period.</Empty>:<>
      <p>Percentage of observed camera time with a live feed. The default period is the last 24 hours.</p><ResponsiveContainer width="100%" height={220}><BarChart data={chart}><CartesianGrid stroke="var(--stroke)" vertical={false} strokeDasharray="3 5"/><XAxis dataKey="label" tick={{fill:"var(--secondary)",fontSize:11}}/><YAxis tick={{fill:"var(--secondary)",fontSize:11}} domain={[0,100]} unit="%"/><Tooltip contentStyle={{background:"var(--surface)",borderColor:"var(--stroke)"}} cursor={{fill:"var(--tint)"}}/><Bar dataKey="coverage" name="Coverage (%)" fill="var(--accent)"/></BarChart></ResponsiveContainer><ul>{chart.map((c,i)=><li key={i}>{c.label} · {c.coverage}%</li>)}</ul>
      {rows.some(r=>r.gaps.length)?<ul>{rows.flatMap(r=>r.gaps.map(g=><li key={r.camera_id+g.start}>{r.camera} · {new Date(g.start).toLocaleString()} – {new Date(g.end).toLocaleString()}</li>))}</ul>:<p>No recorded gaps in this period.</p>}
    </>}
  </Panel>;
}
