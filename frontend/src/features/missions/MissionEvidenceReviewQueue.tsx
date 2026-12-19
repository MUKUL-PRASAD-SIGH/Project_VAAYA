import { useState } from "react";
import type { FormEvent } from "react";
import {
  decideMissionEvidence,
  getMissionEvidenceQueue,
  getMissionReviewRecords,
  type Mission,
  type MissionRecordBundle,
} from "../../lib/missions";

interface MissionEvidenceReviewQueueProps {
  onHome: () => void;
}

export function MissionEvidenceReviewQueue({ onHome }: MissionEvidenceReviewQueueProps) {
  const [tokenInput, setTokenInput] = useState("");
  const [reviewerToken, setReviewerToken] = useState<string | null>(null);
  const [missions, setMissions] = useState<Mission[]>([]);
  const [recordsByMission, setRecordsByMission] = useState<Record<string, MissionRecordBundle>>({});
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [decidingId, setDecidingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function loadQueue(token: string) {
    const items = await getMissionEvidenceQueue(token);
    const records = await Promise.all(items.map(async (mission) => [mission.mission_id, await getMissionReviewRecords(token, mission.mission_id)] as const));
    setMissions(items);
    setRecordsByMission(Object.fromEntries(records));
  }

  async function openQueue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await loadQueue(tokenInput);
      setReviewerToken(tokenInput);
      setTokenInput("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The evidence review queue is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function refreshQueue() {
    if (!reviewerToken) return;
    setLoading(true);
    setError(null);
    try {
      await loadQueue(reviewerToken);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The evidence review queue is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function decide(missionId: string, decision: "approve" | "request_changes") {
    if (!reviewerToken) return;
    const reason = reasons[missionId]?.trim();
    if (decision === "request_changes" && !reason) {
      setError("Describe the evidence changes required before requesting them.");
      return;
    }
    setDecidingId(missionId);
    setError(null);
    try {
      const result = await decideMissionEvidence(reviewerToken, missionId, decision, reason);
      setMissions((current) => current.filter((mission) => mission.mission_id !== missionId));
      if (decision === "approve") {
        setNotice(result.reward_issue_status === "complete"
          ? "Completion approved and participant rewards were recorded in the idempotent ledger."
          : "Completion approved. Reward issuance is pending and can be safely retried from the steward workspace.");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The evidence decision could not be saved.");
    } finally {
      setDecidingId(null);
    }
  }

  return (
    <main className="review-page">
      <header className="site-header"><button aria-label="Back to VAAYA home" className="brand brand-button" onClick={onHome} type="button"><span aria-hidden="true" className="brand__mark">v</span><span>vaaya</span></button><nav aria-label="Evidence review navigation" className="site-nav"><a href="/review/missions">Mission proposals</a><a href="/steward">Steward workspace</a><button className="site-nav__cta" onClick={onHome} type="button">All destinations ↗</button></nav></header>
      <section className="review-section section">
        <div className="review-section__heading"><div><p className="eyebrow">Independent completion review</p><h1>Evidence <em>ledger.</em></h1></div><p>Review private before, during and after media, time-bounded check-ins, batch IDs and handover records. Only an approved completion can issue capped, non-cash points and update the destination totals.</p></div>
        {!reviewerToken && <form className="review-access" onSubmit={(event) => void openQueue(event)}><label>Reviewer access token<input autoComplete="current-password" onChange={(event) => setTokenInput(event.target.value)} required type="password" value={tokenInput} /></label><button className="button button--dark" disabled={loading} type="submit">{loading ? "Checking…" : "Open evidence queue"}</button></form>}
        {reviewerToken && <div className="reviewer-controls"><p>Reviewer identity is assigned by the backend and must differ from the mission organiser.</p><button className="text-button" disabled={loading} onClick={() => void refreshQueue()} type="button">Refresh queue ↻</button></div>}
        {error && <p className="service-message service-message--error" role="alert">{error}</p>}
        {notice && <p className="form-status" role="status">{notice}</p>}
        {loading && <p className="service-message" role="status">Loading private mission records…</p>}
        {reviewerToken && !loading && missions.length === 0 && !error && <div className="review-empty"><span aria-hidden="true">✓</span><h2>No completion reviews waiting.</h2><p>Submitted evidence remains private until an independent review decision.</p></div>}
        {missions.map((mission) => {
          const records = recordsByMission[mission.mission_id];
          return <article className="mission-review-card" key={mission.mission_id}>
            <div className="mission-card__topline"><span>{mission.destination_id} · {mission.zone_name} · {mission.mission_type.replaceAll("_", " ")}</span><span>{mission.participant_count} participants</span></div>
            <h2>{mission.title}</h2><p>{mission.description}</p>
            <p><b>Permission reference:</b> {mission.permission_reference ? <a href={mission.permission_reference} rel="noreferrer" target="_blank">Open source ↗</a> : "Missing"} · <b>Handover partner:</b> {mission.handover_partner ?? "None"}</p>
            {records && <>
              <div className="evidence-review-summary"><div><b>Check-ins</b><span>{records.checkins.length}</span></div><div><b>Evidence items</b><span>{records.evidence.length}</span></div><div><b>Collection batches</b><span>{records.batches.length}</span></div><div><b>Batch scans</b><span>{records.batch_scans.length}</span></div><div><b>Handovers</b><span>{records.handovers.length}</span></div></div>
              <div className="checkin-history">{records.checkins.map((record) => <p key={record.record_id}><b>{record.checkpoint}</b><span>Participant {record.member_id.slice(0, 8)} · {new Date(record.recorded_at).toLocaleString()} · {record.distance_m} m from meeting point · ±{Math.round(record.accuracy_m)} m accuracy</span></p>)}</div>
              <div className="participant-evidence__grid">{records.evidence.map((record) => <article className="participant-evidence-card" key={record.evidence_id}>{record.content_type === "video/mp4" ? <video controls preload="metadata" src={record.media_url} aria-label={record.headline} /> : <img alt={record.headline} loading="lazy" src={record.media_url} />}<div><span>{record.stage.replaceAll("_", " ")} · {new Date(record.received_at).toLocaleString()}</span><h4>{record.headline}</h4><p>{record.notes}</p><small>Participant {record.member_id.slice(0, 8)} · SHA-256 verified</small></div></article>)}</div>
              {records.batches.length > 0 && <section className="review-manifest"><h3>Batch manifest</h3>{records.batches.map((batch) => <p key={batch.batch_id}><b>{batch.label_code}</b> · {batch.material_category.replaceAll("_", " ")} · {batch.status.replaceAll("_", " ")}{batch.label ? ` · ${batch.label}` : ""}</p>)}</section>}
              {records.batch_scans.length > 0 && <section className="review-manifest"><h3>Participant label scans</h3>{records.batch_scans.map((scan) => <p key={scan.record_id}><b>{scan.label_code}</b> · participant {scan.member_id.slice(0, 8)} · {new Date(scan.scanned_at).toLocaleString()}</p>)}<small>Scans provide an audit signal only; they do not prove collection or handover.</small></section>}
              {records.handovers.map((handover) => <section className="review-manifest" key={handover.handover_id}><h3>Handover to {handover.partner}</h3><p>{handover.batch_ids.length} batch IDs · {handover.receipt_reference ? `Receipt ${handover.receipt_reference}` : "No receipt reference recorded"}{handover.measured_weight_kg ? ` · ${handover.measured_weight_kg} kg measured` : " · no measured weight supplied"}</p><small>Quantity is recorded for audit only; rewards are not calculated per kilogram.</small></section>)}
            </>}
            <label className="mission-review-note">Reviewer decision note<textarea onChange={(event) => setReasons((current) => ({ ...current, [mission.mission_id]: event.target.value }))} placeholder="Required when requesting changes; optional for approval" rows={2} value={reasons[mission.mission_id] ?? ""} /></label>
            <div className="review-card__actions"><button className="button button--dark" disabled={decidingId !== null || !records} onClick={() => void decide(mission.mission_id, "approve")} type="button">Approve verified completion</button><button className="button button--quiet" disabled={decidingId !== null || !records} onClick={() => void decide(mission.mission_id, "request_changes")} type="button">Request changes</button></div>
          </article>;
        })}
      </section>
      <footer className="site-footer section"><p>Evidence review records a human decision. It does not establish an official environmental metric, validate source weighing equipment or guarantee no staged activity.</p></footer>
    </main>
  );
}
