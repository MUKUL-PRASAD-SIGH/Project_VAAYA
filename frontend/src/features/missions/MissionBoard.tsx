import { useEffect, useState } from "react";
import {
  getDestinationMissions,
  joinMission,
  missionMembership,
  saveMissionMembership,
  type Mission,
} from "../../lib/missions";

interface MissionBoardProps {
  destinationId: string;
  area?:string;
  destinationName: string;
}

function formatSchedule(value: string | null): string {
  return value ? new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Schedule pending";
}

export function MissionBoard({ destinationId, destinationName, area }: MissionBoardProps) {
  const [all, setMissions] = useState<Mission[]>([]);
  const missions=all.filter(m=>!area||m.zone_id===area);
  const [scope,view]=useState("All");
  const [filter, setFilter] = useState("");
  const [acknowledged, setAcknowledged] = useState<Record<string, boolean>>({});
  const [joined, setJoined] = useState<Record<string, boolean>>({});
  const [joiningId, setJoiningId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function refresh(signal?: AbortSignal) {
    setLoading(true);
    setError(null);
    try {
      const items = await getDestinationMissions(destinationId, signal);
      setMissions(items);
      setJoined(Object.fromEntries(items.map((mission) => [mission.mission_id, Boolean(missionMembership(mission.mission_id))])));
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === "AbortError") return;
      setError(cause instanceof Error ? cause.message : "Mission information is unavailable.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [destinationId]);

  async function join(missionId: string) {
    if (!acknowledged[missionId]) return;
    setJoiningId(missionId);
    setError(null);
    try {
      const membership = await joinMission(missionId, true);
      saveMissionMembership(missionId, membership);
      setJoined((current) => ({ ...current, [missionId]: true }));
      if (!membership.already_joined) {
        setMissions((current) => current.map((mission) => mission.mission_id === missionId
          ? { ...mission, participant_count: mission.participant_count + 1 }
          : mission));
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "You could not join this mission.");
    } finally {
      setJoiningId(null);
    }
  }

  return (
    <section aria-labelledby="missions-title" className="mission-board section" id="missions">
      <div className="hub-section__heading">
        <div>
          <p className="eyebrow">Community missions</p>
          <h2 id="missions-title">Show up for <em>{destinationName}.</em></h2>
        </div>
        <p>Missions appear only after a local steward confirms permission and an independent reviewer approves the plan. Exact meeting points stay private.</p>
      </div>

      <div className="mission-board__toolbar">
        <span>Destination-scoped · steward approved</span>
        <button className="text-button" disabled={loading} onClick={() => void refresh()} type="button">Refresh missions ↻</button>
      </div>
      <div className="chips">{["All","Recruiting","Upcoming","Joined"].map(k=><button key={k} aria-pressed={scope===k} onClick={()=>view(k)}>{k}</button>)}</div>
      {error && <p className="service-message service-message--error" role="alert">{error}</p>}
      {loading && <p className="service-message" role="status">Loading approved missions…</p>}
      {!loading && !error && missions.length === 0 && (
        <div className="mission-empty"><span aria-hidden="true">✳</span><h3>No missions are open yet.</h3><p>When a local steward has permission and a reviewer approves a safe plan, it will appear here.</p></div>
      )}
      {!loading && missions.length > 0 && (
        <div className="mission-grid">
          <label style={{gridColumn:"1/-1"}}>Filter by activity, zone, safety or date<input type="search" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
          {missions.filter(m=>scope==="All"||scope==="Joined"&&joined[m.mission_id]||scope==="Upcoming"&&Date.parse(m.starts_at||"")>Date.now()||scope==="Recruiting"&&m.status==="recruiting").filter(m=>[m.title,m.zone_name,m.mission_type,m.starts_at,m.safety_class].join(" ").toLowerCase().includes(filter.toLowerCase())).map((mission) => (
            <article id={"mission-"+mission.mission_id} className="mission-card" key={mission.mission_id}>
              <div aria-hidden="true" className={"mission-cover hub-art--"+destinationId}/><div className="mission-card__topline"><span>{mission.zone_name} · {mission.mission_type.replaceAll("_", " ")}</span><span>{mission.status.replaceAll("_", " ")}</span></div>
              <h3>{mission.title}</h3>
              <p>{mission.description}</p><small>Community steward · Check-ins, evidence{mission.requires_handover?", handover":""} and independent review required.</small>
              <div className="mission-card__schedule"><span>Starts</span><strong>{formatSchedule(mission.starts_at)}</strong></div>
              <div className="mission-card__safety">
                <b>{mission.safety_class} safety scope</b>
                <p>{mission.safety_instructions}</p>
              </div>
              <div className="mission-card__footer">
                <span>{mission.participant_count} joined</span>
                {joined[mission.mission_id] ? (
                  <span className="mission-join-confirmation"><span className="mission-joined" role="status">You’re on the roster ✓</span><a className="button button--quiet" href={`/missions/${mission.mission_id}/capture`}>Open participant workspace</a></span>
                ) : mission.status === "recruiting" ? (
                  <label className="mission-join">
                    <span><input
                      checked={Boolean(acknowledged[mission.mission_id])}
                      onChange={(event) => setAcknowledged((current) => ({ ...current, [mission.mission_id]: event.target.checked }))}
                      type="checkbox"
                    /> I read and will follow these safety instructions.</span>
                    <button className="button button--dark" disabled={!acknowledged[mission.mission_id] || joiningId !== null} onClick={() => void join(mission.mission_id)} type="button">
                      {joiningId === mission.mission_id ? "Joining…" : "Join mission"}
                    </button>
                  </label>
                ) : <span className="mission-joined">Recruitment closed</span>}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
