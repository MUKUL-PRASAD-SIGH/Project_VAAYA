import {useEffect,useRef,useState} from "react";
import {SiteHeader} from "./SiteHeader";
import {names,read,remember} from "./Explore";
import {getCommunityReports,type CommunityReport} from "./lib/community";
import {getDestinationMissions,type Mission} from "./lib/missions";
import type {DestinationPlace} from "./lib/places";
import coast from "./images/goa.jpg";

export function Actions({id,entry}:{id:string;entry:string}){
  const key="reel:"+entry;
  const [marks,set]=useState(read(key));
  const [note,say]=useState("");
  const url=location.origin+"/reels?destination="+id+"#post-"+entry;
  function toggle(action:string){
    const next=marks.includes(action)?marks.replace(action,""):marks+action;
    if(remember(key,next)){set(next);say("")}else say("")
  }
  async function share(){
    try{if(navigator.share){await navigator.share({url});return}}
    catch(e){if(e instanceof DOMException&&e.name==="AbortError")return}
    try{await navigator.clipboard.writeText(url);say("Link copied")}catch{say(url)}
  }
  const icons: Record<string, React.ReactNode> = {
    Like: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.8 8.6c0 5-8.8 11-8.8 11s-8.8-6-8.8-11a4.8 4.8 0 0 1 8.8-2.7 4.8 4.8 0 0 1 8.8 2.7Z"/></svg>,
    Save: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4.8A1.8 1.8 0 0 1 7.8 3h8.4A1.8 1.8 0 0 1 18 4.8V21l-6-4-6 4V4.8Z"/></svg>
  };
  const likes = 2 + (marks.includes("Like") ? 1 : 0);
  return <div className="actions reel-actions">
    <span className="reel-like-count">{likes}</span>{["Like","Save"].map(action=><button className="reel-icon-button" key={action} aria-label={action} title={action} aria-pressed={marks.includes(action)} onClick={()=>toggle(action)}>
      {action==="Like"&&marks.includes(action)?<svg viewBox="0 0 24 24" aria-hidden="true"><path className="icon-filled" d="M20.8 8.6c0 5-8.8 11-8.8 11s-8.8-6-8.8-11a4.8 4.8 0 0 1 8.8-2.7 4.8 4.8 0 0 1 8.8 2.7Z"/></svg>:action==="Save"&&marks.includes(action)?<svg viewBox="0 0 24 24" aria-hidden="true"><path className="icon-filled" d="M6 4.8A1.8 1.8 0 0 1 7.8 3h8.4A1.8 1.8 0 0 1 18 4.8V21l-6-4-6 4V4.8Z"/></svg>:icons[action]}
    </button>)}
    <button className="reel-icon-button" aria-label="Share" title="Share" onClick={share}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V3m0 0L7.5 7.5M12 3l4.5 4.5M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/></svg></button>
    <small role="status">{note}</small></div>
}

function useRecords(id:string){
  const [posts,feed]=useState<CommunityReport[]>();
  const [missions,board]=useState<Mission[]>();
  const [error,fail]=useState(false);
  useEffect(()=>{
    const c=new AbortController();
    const failed=()=>{if(!c.signal.aborted)fail(true)};
    getCommunityReports(id,c.signal).then(feed).catch(failed);
    getDestinationMissions(id,c.signal).then(board).catch(failed);
    return ()=>c.abort()
  },[id]);
  return {posts,missions,error}
}

export function Layers({id,area,places}:{id:string;area:string;places:DestinationPlace[]}){
  const {posts,missions,error}=useRecords(id);
  const [layer,select]=useState("Places");
  const [selected,show]=useState("");
  const rows=layer==="Places"?places.map(p=>[p.name,p.summary,"#place-"+p.id]):
    layer==="Missions"?missions?.filter(m=>!area||m.zone_id===area).map(m=>[m.title,m.zone_name,"#mission-"+m.mission_id]):
    posts?.filter(p=>!area||p.zone_id===area).map(p=>[p.headline,p.zone_name+" · "+new Date(p.received_at).toLocaleString(),"#report-"+p.report_id]);
  return <aside><p className="eyebrow">Area directory</p><div className="chips">{["Places","Observations","Missions"].map(k=><button key={k} aria-pressed={layer===k} onClick={()=>select(k)}>{k}</button>)}</div>
    
    <div className="directory">{rows?.map(([title,detail,link])=><div key={link}><button aria-expanded={selected===link} onClick={()=>show(selected===link?"":link)}>{title} {selected===link?"−":"+"}</button>{selected===link&&<p>{detail} <a href={link}>View details →</a></p>}</div>)}
    {!rows?"Loading…":!rows.length?"No entries in this area.":null}{error&&<p>Some layers are unavailable.</p>}</div>
  </aside>
}

export function Movie({src,poster,label}:{src:string;poster?:string;label:string}){
  const ref=useRef<HTMLVideoElement>(null);
  const [state,set]=useState("Loading clip…");
  useEffect(()=>{
    const video=ref.current!;
    const observer=new IntersectionObserver(([item])=>{
      if(item.intersectionRatio<0.6)video.pause();
      else if(!matchMedia("(prefers-reduced-motion: reduce)").matches&&video.currentTime===0)void video.play().catch(()=>set("Press play to start"))
    },{threshold:[0,.6]});
    observer.observe(video);
    return ()=>observer.disconnect()
  },[]);
  return <><video ref={ref} aria-label={label} controls muted loop playsInline preload="metadata" poster={poster} src={src} onLoadedMetadata={()=>set("")} onError={()=>set("Clip unavailable. Reload for a new media link.")}/>{state&&<small role="status">{state}</small>}</>
}
export function Reels({id}:{id:string}){
  const {posts,error}=useRecords(id);
  const [saved,filter]=useState(false);
  const demo=import.meta.env.MODE==="rehearsal"&&id==="goa";
  const uniquePosts = [...new Map((posts ?? []).map(post => [
    [post.destination_id, post.zone_id, post.headline.trim().toLowerCase(), post.media_url].join("|"),
    post,
  ])).values()];
  const items=[...(demo?[null]:[]),...uniquePosts].filter(p=>!saved||read("reel:"+(p?.report_id||"studio")).includes("Save"));
  useEffect(()=>{if(location.hash)document.getElementById(location.hash.slice(1))?.scrollIntoView()},[posts]);
  return <main className="cinema"><SiteHeader label="Reels navigation"><a href="/rewards">Wallet</a></SiteHeader>
    <div className="filmbar"><h1>{names[id]} reels</h1><button className="pill" aria-pressed={saved} onClick={()=>filter(!saved)}>Saved only</button></div>
    <div className="films">{items.map(p=>{
      const key=p?.report_id||"studio";
      return <article id={"post-"+key} key={key}><div className="frame">
        {p&&p.content_type!=="video/mp4"?<img loading="lazy" alt={p.headline} src={p.media_url} onError={e=>{e.currentTarget.alt="Photo unavailable · Refresh this page"}}/>:<Movie src={p?.media_url||"/rehearsal.mp4"} poster={!p?coast:undefined} label={p?.headline||"Goa photo reel"}/>}
        </div><div className="caption"><p className="eyebrow">{names[id]} / {p?.zone_name||"North Beach Belt"}</p><h2>{p?.headline||"Along the coast"}</h2>
        <p>{p?.description||"Illustrative photo reel"}</p>
        <small>{p?"Anonymous contributor · "+p.trust_status.replaceAll("_"," ")+" · "+p.content_type+" · "+(p.device_capture_time?"Captured ":"Received ")+new Date(p.device_capture_time||p.received_at).toLocaleString():"VAAYA studio · Photo animation"}</small>
        <Actions id={id} entry={key}/><a href={"/destinations/"+id}>Explore {names[id]} ↗</a></div></article>
    })}{error&&<p>Some records are unavailable. <a href={location.href}>Retry</a></p>}{!items.length&&!error&&<p>{posts?"No matching reels yet.":"Loading reels…"}</p>}</div></main>
}
