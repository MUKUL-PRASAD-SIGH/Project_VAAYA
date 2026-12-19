import { useState } from "react";
import type { FormEvent } from "react";
import { getMissionReviewQueue, reviewMission, type Mission } from "../../lib/missions";

interface MissionReviewQueueProps {
  onHome: () => void;
}

export function MissionReviewQueue({ onHome }: MissionReviewQueueProps) {
  const [tokenInput, setTokenInput] = useState("");
  const [reviewerToken, setReviewerToken] = useState<string | null>(null);
  const [missions, setMissions] = useState<Mission[]>([]);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [decidingId, setDecidingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function openQueue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      setMissions(await getMissionReviewQueue(tokenInput));
      setReviewerToken(tokenInput);
      setTokenInput("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The mission review queue is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function refreshQueue() {
    if (!reviewerToken) return;
    setLoading(true);
    setError(null);
    try {
      setMissions(await getMissionReviewQueue(reviewerToken));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The mission review queue is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function decide(missionId: string, decision: "approve" | "reject") {
    if (!reviewerToken) return;
    const reason = reasons[missionId]?.trim();
    if (decision === "reject" && !reason) {
      setError("Add a short reason before rejecting this mission.");
      return;
    }
    setDecidingId(missionId);
    setError(null);
    try {
      await reviewMission(reviewerToken, missionId, decision, reason);
      setMissions((current) => current.filter((mission) => mission.mission_id !== missionId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The review decision could not be saved.");
    } finally {
      setDecidingId(null);
    }
  }

  return (
    <main className="review-page">
      <header className="site-header">
        <button aria-label="Back to VAAYA home" className="brand brand-button" onClick={onHome} type="button"><span aria-hidden="true" className="brand__mark">v</span><span>vaaya</span></button>
        <nav aria-label="Review navigation" className="site-nav"><a href="/review/missions/evidence">Evidence review</a><a href="/steward">Steward workspace</a><a href="/review">Report review</a><button className="site-nav__cta" onClick={onHome} type="button">All destinations ↗</button></nav>
      </header>

      <section className="review-section section">
        <div className="review-section__heading">
          <div><p className="eyebrow">Independent permission and safety review</p><h1>Mission <em>queue.</em></h1></div>
          <p>Check permission evidence, public instructions, internal safeguards and the private check-in area. The API prevents an organiser from approving their own mission.</p>
        </div>
        {!reviewerToken && <form className="review-access" onSubmit={(event) => void openQueue(event)}><label>Reviewer access token<input autoComplete="current-password" onChange={(event) => setTokenInput(event.target.value)} required type="password" value={tokenInput} /></label><button className="button button--dark" disabled={loading} type="submit">{loading ? "Checking…" : "Open mission queue"}</button></form>}
        {reviewerToken && <div className="reviewer-controls"><p>Reviewer identity is assigned by the backend and must differ from the mission organiser.</p><button className="text-button" disabled={loading} onClick={() => void refreshQueue()} type="button">Refresh queue ↻</button></div>}
        {error && <p className="service-message service-message--error" role="alert">{error}</p>}
        {loading && <p className="service-message" role="status">Loading private mission proposals…</p>}
        {reviewerToken && !loading && missions.length === 0 && !error && <div className="review-empty"><span aria-hidden="true">✓</span><h2>Mission queue is clear.</h2><p>No steward proposals are waiting for independent review.</p></div>}
        {reviewerToken && missions.length > 0 && <div className="mission-list">{missions.map((mission) => <article className="mission-review-card" key={mission.mission_id}>
          <div className="mission-card__topline"><span>{mission.destination_id} · {mission.zone_name} · {mission.mission_type.replaceAll("_", " ")}</span><span>Proposed by {mission.organizer_id ?? "local steward"}</span></div>
          <h2>{mission.title}</h2><p>{mission.description}</p>
          <div className="mission-review-grid">
            <section><h3>Permission</h3><p>Status: <b>{mission.permission_status}</b></p>{mission.permission_reference ? <a href={mission.permission_reference} rel="noreferrer" target="_blank">Open permission reference ↗</a> : <p>No reference provided.</p>}<p>Cleanup handover: {mission.requires_handover ? mission.handover_partner ?? "Partner missing" : "Not required by this template"}</p></section>
            <section><h3>Safety and meeting area</h3><p>Class: <b>{mission.safety_class}</b></p><p>{mission.safety_instructions}</p><p><b>Private steward plan</b><br />{mission.steward_safety_plan ?? "No internal plan provided."}</p><p><b>Private check-in point</b><br />{mission.meeting_latitude ?? "Missing"}, {mission.meeting_longitude ?? "Missing"} · {mission.checkin_radius_m ?? "Missing"} m radius</p></section>
            <section><h3>Schedule and participation</h3><p>{mission.starts_at ? new Date(mission.starts_at).toLocaleString() : "No start"} – {mission.ends_at ? new Date(mission.ends_at).toLocaleString() : "No end"}</p><p>{mission.participant_count} participants registered</p></section>
          </div>
          <label className="mission-review-note">Review note<textarea onChange={(event) => setReasons((current) => ({ ...current, [mission.mission_id]: event.target.value }))} placeholder="Required for rejection; optional for approval" rows={2} value={reasons[mission.mission_id] ?? ""} /></label>
          <div className="review-card__actions"><button className="button button--dark" disabled={decidingId !== null} onClick={() => void decide(mission.mission_id, "approve")} type="button">Approve for recruitment</button><button className="button button--quiet" disabled={decidingId !== null} onClick={() => void decide(mission.mission_id, "reject")} type="button">Reject proposal</button></div>
        </article>)}</div>}
      </section>
      <footer className="site-footer section"><p>Approval authorizes recruitment for the recorded schedule and public scope. It does not certify live conditions or replace day-of local checks.</p></footer>
    </main>
  );
}
