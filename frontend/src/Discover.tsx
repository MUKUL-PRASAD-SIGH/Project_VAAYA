import { useEffect, useState } from "react";
import { getCommunityReports, type CommunityReport } from "./lib/community";
import { getDestinationImpact, type DestinationImpact } from "./lib/rewards";
import { getDestinationMissions, type Mission } from "./lib/missions";
import { getDestinationWeather } from "./lib/weather";
import { getDestinationPlaces, getDestinationSources, type DestinationPlace } from "./lib/places";

export function Pulse({id}:{id:string}) {
  const [weather,setWeather]=useState("Checking weather…");
  const [coverage,setCoverage]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    getDestinationWeather(id,controller.signal).then(w=>setWeather(w.temperature ? w.temperature.value+w.temperature.unit+" · "+w.status+" · Open-Meteo" : "Weather unavailable")).catch(()=>setWeather("Weather unavailable"));
    getDestinationSources(id,controller.signal).then(s=>setCoverage(s.length+" sources")).catch(()=>setCoverage("Sources unavailable"));
    return ()=>controller.abort();
  },[id]);
  return <p className="pulse">{coverage} · {weather}</p>
}

function Reel({post,id}:{post:CommunityReport,id:string}){
  const [broken,fail]=useState(false);
  const [notice,message]=useState("");
  const key="vaaya:reel:"+post.report_id;
  const [marks,update]=useState(()=>localStorage.getItem(key)||"");
  function mark(action:string){
    const next=marks.includes(action)?marks.replace(action,""):marks+action;
    try{localStorage.setItem(key,next);update(next);message("Preferences saved on this device")}catch{message("Browser storage unavailable")}
  }
  const url=location.origin+"/destinations/"+id+"#reels";
  return <article className="reel">
    {!broken && (post.content_type==="video/mp4"?<video src={post.media_url} controls playsInline loop onError={()=>fail(true)}/>:<img src={post.media_url} alt={post.headline} onError={()=>fail(true)}/>)}
    <div><small>{id.replaceAll("_"," ")} / {post.zone_name} · Anonymous contributor</small>
    <h3>{post.headline}</h3><p>{post.description}</p>
    <small>{post.trust_status.replaceAll("_"," ")} · Received {new Date(post.received_at).toLocaleString()}</small>
    {broken && <a href={url}>Reload media ↗</a>}
    <div className="journey">{["Appreciate","Save"].map(action=><button key={action} aria-pressed={marks.includes(action)} onClick={()=>mark(action)}>{marks.includes(action)?"✓ ":""}{action}</button>)}
    <button onClick={()=>navigator.clipboard.writeText(url).then(()=>message("Guide link copied")).catch(()=>message(url))}>Share</button></div>
    <small role="status">{notice}</small></div>
  </article>
}

export function Discover({id}:{id:string}){
  const [posts,feed]=useState<CommunityReport[]>();
  const [impact,stats]=useState<DestinationImpact>();
  const [missions,board]=useState<Mission[]>();
  const [places,catalog]=useState<DestinationPlace[]>([]);
  const [query,ask]=useState("");
  const [failed,error]=useState(false);
  const guide="/destinations/"+id;
  useEffect(()=>{
    const c=new AbortController();
    const unavailable=()=>{if(!c.signal.aborted)error(true)};
    getCommunityReports(id,c.signal).then(feed).catch(unavailable);
    getDestinationImpact(id,c.signal).then(stats).catch(unavailable);
    getDestinationMissions(id,c.signal).then(board).catch(unavailable);
    getDestinationPlaces(id,c.signal).then(catalog).catch(unavailable);
    return ()=>c.abort();
  },[id]);
  const open=missions?.filter(m=>m.status==="recruiting");
  const results=places.filter(p=>[p.name,p.category,p.zone_id.replaceAll("-"," "),p.summary].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  return <section className="section discover" id="reels">
    <div><p className="eyebrow">{id.replaceAll("_"," ")} / Community reels</p>
    <h2>Through local eyes.</h2>
    <div className="strip">{import.meta.env.MODE==="rehearsal" && id==="goa" && <article className="reel"><video controls loop muted playsInline autoPlay poster="/src/images/goa.jpg" src="/rehearsal.mp4"/><div>Goa · North beach belt<br/>VAAYA studio · Illustrative photo reel</div></article>}{posts?.map(p=><Reel post={p} key={p.report_id} id={id}/>)}</div>
    {!posts?.length && <p>{posts?"No reviewed posts here yet.":failed?"Feed unavailable":"Checking the feed…"}</p>}
    <a href={guide+"#community"}>Contribute a field note →</a></div>
    <div><p className="eyebrow">Community missions</p>
    <h2>{open?.[0]?.title || "Take part"}</h2>
    <p>{open?.[0]?.zone_name} {open?.length? "· "+open.length+" recruiting": "Explore the mission board for updates."}</p>
    <div className="journey"><a href={guide+"#missions"}>Visit mission board →</a><a href="/rewards">Wallet ↗</a></div>
    {impact && <div className="numbers">{[[impact.approved_missions,"Approved missions"],[impact.verified_evidence_items,"Evidence items"],[impact.reviewed_handovers,"Handovers"]].map(([n,label])=><div key={label}><strong>{n}</strong>{label}</div>)}</div>}
    {failed && <a href={guide+"#reels"}>Some records unavailable · Reload guide</a>}
    <label>Explore the guide by area or interest<input type="search" placeholder="Try beach, heritage or a zone" value={query} onChange={e=>ask(e.target.value)}/></label>
    {results.slice(0,3).map(p=><p key={p.id}><a href={guide+"#places"}>{p.name} ↗</a> · {p.summary}</p>)}
    {!results.length && <p>No matching guide entries.</p>}
    <a href={guide+"#weather-title"}>Check the forecast and its source →</a></div>
  </section>
}
