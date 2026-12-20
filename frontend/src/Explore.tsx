import { useEffect, useState } from "react";
import type { Destination } from "./lib/destinations";
import { getDestinationPlaces } from "./lib/places";
import { getDestinationZones } from "./lib/zones";
import { getDestinationMissions } from "./lib/missions";
import { getCommunityReports, type CommunityReport } from "./lib/community";

export const names:Record<string,string>={goa:"Goa",gulmarg:"Gulmarg",kaziranga:"Kaziranga",rann_of_kutch:"Rann of Kutch"};
export function read(key:string){
  try{return localStorage.getItem("vaaya:"+key)||""}catch{return ""}
}
export function remember(key:string,value:string){
  try{localStorage.setItem("vaaya:"+key,value);return true}catch{return false}
}
export function current(){
  const path=location.pathname.split("/");
  const id=path[1]==="destinations"?path[2]:new URLSearchParams(location.search).get("destination")||read("guide");
  return Object.hasOwn(names,id)?id:"goa"
}
export function Save({id}:{id:string}){
  const key="saved:"+id;
  const [saved,set]=useState(read(key)==="yes");
  const [failed,error]=useState(false);
  return <button className="pill" aria-pressed={saved} onClick={()=>{
    if(remember(key,saved?"":"yes"))set(!saved);else error(true)
  }}>{failed?"Storage unavailable":saved?"♥ Saved":"♡ Save destination"}</button>
}
export function Settings({id}:{id:string}){
  const [theme,set]=useState(document.documentElement.dataset.theme);
  const [updates,load]=useState<CommunityReport[]>();
  const [error,fail]=useState(false);
  return <>
    <label>Appearance<select aria-label="Appearance" value={theme} onChange={e=>{
      document.documentElement.dataset.theme=e.target.value;set(e.target.value);remember("theme",e.target.value)
    }}><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></label>
    <strong>My saved guides</strong>
    {!Object.keys(names).some(k=>read("saved:"+k))&&<small>Save a guide from its destination page.</small>}
    {Object.keys(names).filter(k=>read("saved:"+k)).map(k=><a key={k} href={"/destinations/"+k}>{names[k]}</a>)}
    <button onClick={()=>{fail(false);getCommunityReports(id).then(load).catch(()=>fail(true))}}>Check {names[id]} updates</button>
    {error?"Updates unavailable":updates?.length===0?"No reviewed posts":updates?.slice(0,3).map(p=><a key={p.report_id} href={"/destinations/"+id+"#community"}>{p.headline} · {new Date(p.received_at).toLocaleDateString()}</a>)}
  </>
}

type Entry={id:string;title:string;type:string;tags:string;link:string};
export function Search({items,filter}:{items:Destination[];filter:(ids:string[]|null)=>void}){
  const [extra,set]=useState<Entry[]>([]);
  const [term,change]=useState("");
  const [open,show]=useState(false);
  const [index,focus]=useState(-1);
  const [kind,select]=useState("");
  const [partial,warn]=useState(false);
  useEffect(()=>{
    const c=new AbortController();
    async function gather(d:Destination){
      const id=d.id, url="/destinations/"+id;
      const [places,zones,missions]=await Promise.allSettled([getDestinationPlaces(id,c.signal),getDestinationZones(id,c.signal),getDestinationMissions(id,c.signal)]);
      if(!c.signal.aborted&&[places,zones,missions].some(r=>r.status==="rejected"))warn(true);
      return [
        ...zones.status==="fulfilled"?zones.value.map(z=>({id,title:z.name,type:"Areas",tags:z.summary,link:url+"?zone="+z.id+"#context-map-title"})):[],
        ...places.status==="fulfilled"?places.value.map(p=>({id,title:p.name,type:"Places",tags:p.category+" "+p.summary,link:url+"?zone="+p.zone_id+"#place-"+p.id})):[],
        ...missions.status==="fulfilled"?missions.value.map(m=>({id,title:m.title,type:"Missions",tags:m.mission_type+" "+m.description,link:url+"?zone="+m.zone_id+"#missions"})):[]
      ]
    }
    Promise.all(items.map(gather)).then(rows=>{if(!c.signal.aborted)set(rows.flat())});
    return ()=>c.abort()
  },[items]);
  const all=[...items.map(d=>({id:d.id,title:d.name,type:"Guides",tags:[d.region,...d.focus].join(" "),link:"/destinations/"+d.id})),...extra];
  const matches=all.filter(r=>(!kind||kind===r.type)&&[r.title,r.tags,names[r.id]].join(" ").toLowerCase().includes(term.trim().toLowerCase()));
  const results=matches.slice(0,9);
  function pick(row:Entry){remember("recent",row.title);location.assign(row.link)}
  return <div className="searchbox" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))show(false)}} onKeyDown={e=>{if(e.key==="Escape")show(false)}}>
    <form className="guide-search" role="search" onSubmit={e=>{
      e.preventDefault();
      if(open&&results[index])return pick(results[index]);
      show(false);filter(matches.map(m=>m.id));document.getElementById("destinations-title")?.focus()
    }}>
      <input role="combobox" aria-controls="suggest" aria-expanded={open} aria-activedescendant={open&&results[index]?"row"+index:undefined} aria-label="Find a destination or experience" placeholder="Beach, heritage or a place…" value={term} onFocus={()=>show(true)} onChange={e=>{change(e.target.value);focus(-1);show(true)}} onKeyDown={e=>{
        if(["ArrowDown","ArrowUp"].includes(e.key)&&results.length){e.preventDefault();show(true);const i=(index+(e.key==="ArrowDown"?1:-1)+results.length)%results.length;focus(i);document.getElementById("row"+i)?.scrollIntoView({block:"nearest"})}
      }}/>
      <button className="button button--dark">Search</button>
    </form>
    {open&&<div className="suggestions">
      <div className="chips">{["Guides","Places","Areas","Missions"].map(k=><button key={k} aria-pressed={kind===k} onClick={()=>{select(kind===k?"":k);focus(-1)}}>{k}</button>)}</div>
      {!term&&<div className="chips">{[...new Set(["Beach","Nature","Culture",read("recent")])].filter(Boolean).map(k=><button key={k} onClick={()=>{change(k);focus(-1)}}>{k}</button>)}</div>}
      <div id="suggest" role="listbox">{results.map((r,i)=><button id={"row"+i} role="option" aria-selected={index===i} key={r.link+r.title} onClick={()=>pick(r)}>{r.title}<small>{names[r.id]} · {r.type}</small></button>)}</div>
      {!results.length&&<p>No matches. Try another interest or clear filters.</p>}
      {partial&&<small>Some sources are unavailable.</small>}
      <button onClick={()=>{change("");select("");focus(-1);filter(null)}}>Clear filters ×</button>
    </div>}
  </div>
}
