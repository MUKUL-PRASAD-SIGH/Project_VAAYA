import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { Destination } from "../../lib/destinations";
import {
  createMissionDraft,
  getMissionRoster,
  getStewardMissionRecords,
  getMissionTemplates,
  getStewardMissions,
  recordMissionHandover,
  registerMissionBatch,
  reconcileMissionRewards,
  submitMissionForEvidenceReview,
  startMission,
  submitMission,
  type MissionRecordBundle,
  type Mission,
  type MissionDraftInput,
  type MissionMemberView,
  type MissionTemplate,
} from "../../lib/missions";
import { getDestinationZones, type DestinationZone } from "../../lib/zones";
import { MissionBatchLabel } from "./MissionBatchLabel";

interface StewardWorkspaceProps {
  destinations: Destination[];
  onHome: () => void;
}

function initialDraft(destinationId: string): MissionDraftInput {
  return {
    destination_id: destinationId,
    zone_id: "",
    template_id: "",
    title: "",
    description: "",
    starts_at: null,
    ends_at: null,
    safety_class: "moderate",
    public_safety_instructions: "",
    steward_safety_plan: "",
    permission_status: "unknown",
    permission_reference: null,
    handover_partner: null,
    meeting_latitude: null,
    meeting_longitude: null,
    checkin_radius_m: null,
  };
}

function localDateValue(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function schedule(value: string | null): string {
  return value ? new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Not scheduled";
}

export function StewardWorkspace({ destinations, onHome }: StewardWorkspaceProps) {
  const [tokenInput, setTokenInput] = useState("");
  const [stewardToken, setStewardToken] = useState<string | null>(null);
  const [destinationId, setDestinationId] = useState(destinations[0]?.id ?? "");
  const [zones, setZones] = useState<DestinationZone[]>([]);
  const [templates, setTemplates] = useState<MissionTemplate[]>([]);
  const [missions, setMissions] = useState<Mission[]>([]);
  const [draft, setDraft] = useState<MissionDraftInput>(() => initialDraft(destinations[0]?.id ?? ""));
  const [rosters, setRosters] = useState<Record<string, MissionMemberView[]>>({});
  const [recordsByMission, setRecordsByMission] = useState<Record<string, MissionRecordBundle>>({});
  const [batchCategories, setBatchCategories] = useState<Record<string, "recyclable_plastic" | "mixed_non_hazardous" | "other_non_hazardous">>({});
  const [batchLabels, setBatchLabels] = useState<Record<string, string>>({});
  const [handoverSelections, setHandoverSelections] = useState<Record<string, string[]>>({});
  const [handoverReceipts, setHandoverReceipts] = useState<Record<string, string>>({});
  const [handoverWeights, setHandoverWeights] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [savingDraft, setSavingDraft] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!destinationId) return;
    const controller = new AbortController();
    setDraft((current) => ({ ...current, destination_id: destinationId, zone_id: "", template_id: "" }));
    Promise.all([
      getDestinationZones(destinationId, controller.signal),
      getMissionTemplates(destinationId, controller.signal),
    ]).then(([nextZones, nextTemplates]) => {
      setZones(nextZones);
      setTemplates(nextTemplates);
    }).catch((cause: unknown) => {
      if (cause instanceof DOMException && cause.name === "AbortError") return;
      setError(cause instanceof Error ? cause.message : "Mission setup information is unavailable.");
    });
    return () => controller.abort();
  }, [destinationId]);

  async function openWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const items = await getStewardMissions(tokenInput);
      setMissions(items);
      setStewardToken(tokenInput);
      setTokenInput("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Steward access is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function refreshMissions() {
    if (!stewardToken) return;
    setLoading(true);
    setError(null);
    try {
      setMissions(await getStewardMissions(stewardToken));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Your missions could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  function setField<K extends keyof MissionDraftInput>(key: K, value: MissionDraftInput[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function saveDraft(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!stewardToken) return;
    setSavingDraft(true);
    setError(null);
    setNotice(null);
    try {
      const created = await createMissionDraft(stewardToken, draft);
      setMissions((current) => [created, ...current]);
      setDraft(initialDraft(destinationId));
      setNotice("Private draft saved. It will not appear on the destination board until permission is confirmed and an independent reviewer approves it.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The mission draft could not be saved.");
    } finally {
      setSavingDraft(false);
    }
  }

  async function transition(missionId: string, action: "submit" | "start") {
    if (!stewardToken) return;
    setError(null);
    setNotice(null);
    try {
      if (action === "submit") await submitMission(stewardToken, missionId);
      else await startMission(stewardToken, missionId);
      await refreshMissions();
      setNotice(action === "submit" ? "Mission sent to the independent review queue." : "Mission is active for its approved schedule.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The mission state could not be updated.");
    }
  }

  async function loadRoster(missionId: string) {
    if (!stewardToken) return;
    setError(null);
    try {
      const roster = await getMissionRoster(stewardToken, missionId);
      setRosters((current) => ({ ...current, [missionId]: roster }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The participant roster is unavailable.");
    }
  }

  async function loadMissionRecords(missionId: string) {
    if (!stewardToken) return;
    setError(null);
    try {
      const records = await getStewardMissionRecords(stewardToken, missionId);
      setRecordsByMission((current) => ({ ...current, [missionId]: records }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Private mission records are unavailable.");
    }
  }

  async function addBatch(missionId: string) {
    if (!stewardToken) return;
    setError(null);
    try {
      await registerMissionBatch(stewardToken, missionId, batchCategories[missionId] ?? "mixed_non_hazardous", batchLabels[missionId]);
      setBatchLabels((current) => ({ ...current, [missionId]: "" }));
      await loadMissionRecords(missionId);
      setNotice("A unique collection label was registered. Record the batch only after the baseline capture.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The collection batch could not be registered.");
    }
  }

  async function saveHandover(missionId: string) {
    if (!stewardToken) return;
    setError(null);
    try {
      const weightText = handoverWeights[missionId]?.trim();
      await recordMissionHandover(
        stewardToken,
        missionId,
        handoverSelections[missionId] ?? [],
        handoverReceipts[missionId],
        weightText ? Number(weightText) : undefined,
      );
      await Promise.all([refreshMissions(), loadMissionRecords(missionId)]);
      setNotice("The batch handover is recorded against the approved local partner. An independent review is still required.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The handover could not be recorded.");
    }
  }

  async function sendEvidenceForReview(missionId: string) {
    if (!stewardToken) return;
    setError(null);
    setNotice(null);
    try {
      await submitMissionForEvidenceReview(stewardToken, missionId);
      await refreshMissions();
      setNotice("Mission evidence and handover records were sent to an independent reviewer. Rewards are issued only after approval.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Mission evidence could not be submitted for review.");
    }
  }

  async function retryRewardIssuance(missionId: string) {
    if (!stewardToken) return;
    setError(null);
    setNotice(null);
    try {
      const result = await reconcileMissionRewards(stewardToken, missionId);
      await refreshMissions();
      setNotice(`Reward ledger is complete. ${result.participants_credited} participant wallet${result.participants_credited === 1 ? " was" : "s were"} credited in this retry.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Reward issuance remains pending.");
    }
  }

  const selectedTemplate = templates.find((template) => template.id === draft.template_id);

  return (
    <main className="review-page">
      <header className="site-header">
        <button aria-label="Back to VAAYA home" className="brand brand-button" onClick={onHome} type="button"><span aria-hidden="true" className="brand__mark">v</span><span>vaaya</span></button>
        <nav aria-label="Steward navigation" className="site-nav"><a href="/steward/sources">Source curator</a><a href="/review/missions">Mission review</a><a href="/review/missions/evidence">Evidence review</a><button className="site-nav__cta" onClick={onHome} type="button">All destinations ↗</button></nav>
      </header>

      <section className="review-section section">
        <div className="review-section__heading">
          <div><p className="eyebrow">Permission before publication</p><h1>Steward <em>workspace.</em></h1></div>
          <p>Define a public activity, private steward safeguards and a precise check-in area. Missions stay private drafts until an independent review approves them.</p>
        </div>

        {!stewardToken && (
          <form className="review-access" onSubmit={openWorkspace}>
            <label>Steward access token<input autoComplete="current-password" onChange={(event) => setTokenInput(event.target.value)} required type="password" value={tokenInput} /></label>
            <button className="button button--dark" disabled={loading} type="submit">{loading ? "Checking…" : "Open workspace"}</button>
          </form>
        )}
        {stewardToken && <div className="reviewer-controls"><p>Steward identity is assigned by the API. Exact meeting points and participant rosters are restricted to this workspace.</p><button className="text-button" disabled={loading} onClick={() => void refreshMissions()} type="button">Refresh workspace ↻</button></div>}
        {error && <p className="service-message service-message--error" role="alert">{error}</p>}
        {notice && <p className="form-status" role="status">{notice}</p>}

        {stewardToken && (
          <>
            <section aria-labelledby="mission-draft-title" className="mission-editor">
              <div><p className="eyebrow">Create a private draft</p><h2 id="mission-draft-title">Plan the activity.</h2><p>Use a public visitor area only. Never direct volunteers into protected, restricted or hazardous locations.</p></div>
              <form className="mission-form" onSubmit={(event) => void saveDraft(event)}>
                <label>Destination<select onChange={(event) => setDestinationId(event.target.value)} value={destinationId}>{destinations.map((destination) => <option key={destination.id} value={destination.id}>{destination.name}</option>)}</select></label>
                <label>Starter template<select onChange={(event) => {
                  const template = templates.find((item) => item.id === event.target.value);
                  setField("template_id", event.target.value);
                  if (template) setField("title", template.title);
                }} required value={draft.template_id}><option value="">Choose a mission type</option>{templates.map((template) => <option key={template.id} value={template.id}>{template.title}</option>)}</select>{selectedTemplate && <small>{selectedTemplate.summary} {selectedTemplate.safety_note}</small>}</label>
                <label>Zone<select onChange={(event) => setField("zone_id", event.target.value)} required value={draft.zone_id}><option value="">Choose a public visitor area</option>{zones.map((zone) => <option key={zone.id} value={zone.id}>{zone.name}</option>)}</select></label>
                <label>Mission title<input maxLength={120} minLength={6} onChange={(event) => setField("title", event.target.value)} required value={draft.title} /></label>
                <label className="mission-form__wide">Activity description<textarea maxLength={2000} minLength={10} onChange={(event) => setField("description", event.target.value)} required rows={3} value={draft.description} /></label>
                <label>Start time<input onChange={(event) => setField("starts_at", event.target.value ? new Date(event.target.value).toISOString() : null)} type="datetime-local" value={localDateValue(draft.starts_at)} /></label>
                <label>End time<input onChange={(event) => setField("ends_at", event.target.value ? new Date(event.target.value).toISOString() : null)} type="datetime-local" value={localDateValue(draft.ends_at)} /></label>
                <label>Safety class<select onChange={(event) => setField("safety_class", event.target.value as MissionDraftInput["safety_class"])} value={draft.safety_class}><option value="low">Low</option><option value="moderate">Moderate</option><option value="high">High · cannot be published</option></select></label>
                <label>Permission status<select onChange={(event) => setField("permission_status", event.target.value as MissionDraftInput["permission_status"])} value={draft.permission_status}><option value="unknown">Unknown</option><option value="pending">Pending</option><option value="confirmed">Confirmed</option></select></label>
                <label className="mission-form__wide">Permission reference URL<input onChange={(event) => setField("permission_reference", event.target.value || null)} placeholder="Official letter, permit or partner reference" type="url" value={draft.permission_reference ?? ""} /></label>
                <label className="mission-form__wide">Public safety instructions<textarea maxLength={1200} minLength={20} onChange={(event) => setField("public_safety_instructions", event.target.value)} placeholder="Participants will see this before joining. Do not include private contact or exact access details." required rows={3} value={draft.public_safety_instructions} /></label>
                <label className="mission-form__wide">Private steward safety plan<textarea maxLength={2000} minLength={20} onChange={(event) => setField("steward_safety_plan", event.target.value)} placeholder="Internal hazard review, permission checks, abort criteria and responsible local contacts." required rows={3} value={draft.steward_safety_plan} /></label>
                {selectedTemplate?.requires_handover && <label className="mission-form__wide">Authorised handover partner<input maxLength={160} onChange={(event) => setField("handover_partner", event.target.value || null)} placeholder="Named authorised collector or receiving organisation" value={draft.handover_partner ?? ""} /></label>}
                <div className="mission-form__location mission-form__wide"><p>Private check-in area <span>Only the steward and independent reviewer can see this point.</span></p><div className="mission-form__coordinates"><label>Latitude<input max="90" min="-90" onChange={(event) => setField("meeting_latitude", event.target.value ? Number(event.target.value) : null)} step="any" type="number" value={draft.meeting_latitude ?? ""} /></label><label>Longitude<input max="180" min="-180" onChange={(event) => setField("meeting_longitude", event.target.value ? Number(event.target.value) : null)} step="any" type="number" value={draft.meeting_longitude ?? ""} /></label><label>Check-in radius, metres<input max="1000" min="25" onChange={(event) => setField("checkin_radius_m", event.target.value ? Number(event.target.value) : null)} type="number" value={draft.checkin_radius_m ?? ""} /></label></div></div>
                <button className="button button--dark" disabled={savingDraft} type="submit">{savingDraft ? "Saving draft…" : "Save private draft"}</button>
              </form>
            </section>

            <section aria-labelledby="steward-missions-title" className="steward-missions">
              <div className="report-feed__heading"><div><p className="eyebrow">Your mission lifecycle</p><h3 id="steward-missions-title">Stewarded missions</h3></div></div>
              {missions.length === 0 ? <div className="mission-empty"><span aria-hidden="true">✳</span><h3>No drafts or approved missions yet.</h3><p>New drafts are private and visible only to this steward workspace.</p></div> : <div className="mission-list">{missions.map((mission) => {
                const records = recordsByMission[mission.mission_id];
                const eligibleBatches = records?.batches.filter((batch) => batch.status === "collected") ?? [];
                return <article className="mission-steward-card" key={mission.mission_id}>
                  <div className="mission-card__topline"><span>{mission.destination_id} · {mission.zone_name}</span><span>{mission.status.replaceAll("_", " ")}</span></div>
                  <h3>{mission.title}</h3><p>{mission.description}</p>
                  <dl className="mission-facts"><div><dt>Permission</dt><dd>{mission.permission_status}{mission.permission_reference ? <> · <a href={mission.permission_reference} rel="noreferrer" target="_blank">reference ↗</a></> : " · no reference"}</dd></div><div><dt>Window</dt><dd>{schedule(mission.starts_at)} – {schedule(mission.ends_at)}</dd></div><div><dt>Private check-in</dt><dd>{mission.meeting_latitude != null && mission.meeting_longitude != null ? `${mission.meeting_latitude}, ${mission.meeting_longitude} · ${mission.checkin_radius_m} m radius` : "Not set"}</dd></div><div><dt>Handover partner</dt><dd>{mission.handover_partner ?? "Not required or not set"}</dd></div></dl>
                  <p className="mission-steward-card__private"><b>Private safety plan:</b> {mission.steward_safety_plan ?? "Available to the steward and reviewer."}</p>
                  {mission.status === "approved_complete" && <p className={mission.reward_issue_status === "complete" ? "form-status" : "form-status form-status--error"}><b>Verified reward ledger:</b> {mission.reward_issue_status === "complete" ? "complete" : "pending; retries are safe and idempotent"}</p>}
                  {mission.review_reason && <p className="form-status form-status--error"><b>Reviewer feedback:</b> {mission.review_reason}</p>}
                  <div className="mission-steward-card__actions">
                    {mission.status === "draft" && <button className="button button--dark" onClick={() => void transition(mission.mission_id, "submit")} type="button">Submit for review</button>}
                    {mission.status === "approved_complete" && mission.reward_issue_status !== "complete" && <button className="button button--dark" onClick={() => void retryRewardIssuance(mission.mission_id)} type="button">Retry reward ledger</button>}
                    {mission.status === "recruiting" && <button className="button button--dark" onClick={() => void transition(mission.mission_id, "start")} type="button">Start approved mission</button>}
                    {["recruiting", "active", "handover_pending"].includes(mission.status) && <button className="button button--quiet" onClick={() => void loadRoster(mission.mission_id)} type="button">View roster ({mission.participant_count})</button>}
                    {["active", "handover_pending", "evidence_submitted", "independent_review", "evidence_changes_requested", "approved_complete"].includes(mission.status) && <button className="button button--quiet" onClick={() => void loadMissionRecords(mission.mission_id)} type="button">View private activity records</button>}
                  </div>
                  {rosters[mission.mission_id] && <ul className="mission-roster">{rosters[mission.mission_id].map((member) => <li key={member.member_id}><span>{member.display_name}</span><time>{new Date(member.joined_at).toLocaleString()}</time></li>)}</ul>}
                  {mission.status === "active" && <a className="mission-workspace-link" href={`/missions/${mission.mission_id}/capture`}>Participant capture workspace ↗</a>}
                  {mission.requires_handover && mission.status === "active" && <div className="mission-operations">
                    <h4>Collection batch labels</h4><p>Register a label only after baseline capture. Hazardous and unknown material is out of scope.</p>
                    <div className="batch-create-form"><select aria-label="Material category" onChange={(event) => setBatchCategories((current) => ({ ...current, [mission.mission_id]: event.target.value as "recyclable_plastic" | "mixed_non_hazardous" | "other_non_hazardous" }))} value={batchCategories[mission.mission_id] ?? "mixed_non_hazardous"}><option value="recyclable_plastic">Recyclable plastic</option><option value="mixed_non_hazardous">Mixed non-hazardous</option><option value="other_non_hazardous">Other non-hazardous</option></select><input aria-label="Optional batch label" maxLength={80} onChange={(event) => setBatchLabels((current) => ({ ...current, [mission.mission_id]: event.target.value }))} placeholder="Optional label" value={batchLabels[mission.mission_id] ?? ""} /><button className="button button--quiet" onClick={() => void addBatch(mission.mission_id)} type="button">Create unique label</button></div>
                  </div>}
                  {records && <div className="mission-operations">
                    <h4>Mission evidence and check-ins</h4>
                    <p>{records.checkins.length} check-ins · {records.evidence.length} evidence items · {records.batches.length} batches · {records.handovers.length} handovers</p>
                    <div className="mission-record-strip">{records.evidence.map((item) => <a href={item.media_url} key={item.evidence_id} rel="noreferrer" target="_blank"><span>{item.stage.replaceAll("_", " ")}</span><b>{item.headline}</b><small>{new Date(item.received_at).toLocaleString()}</small></a>)}</div>
                    {records.checkins.map((record) => <p className="mission-checkin-line" key={record.record_id}>{record.checkpoint} · participant {record.member_id.slice(0, 8)} · {new Date(record.recorded_at).toLocaleString()} · {record.distance_m} m from meeting point</p>)}
                    {records.batches.length > 0 && <div className="mission-batch-list"><h5>Batch manifest</h5>{records.batches.map((batch) => <label key={batch.batch_id}><input checked={(handoverSelections[mission.mission_id] ?? []).includes(batch.batch_id)} disabled={batch.status !== "collected" || mission.status !== "active"} onChange={(event) => setHandoverSelections((current) => ({ ...current, [mission.mission_id]: event.target.checked ? [...(current[mission.mission_id] ?? []), batch.batch_id] : (current[mission.mission_id] ?? []).filter((id) => id !== batch.batch_id) }))} type="checkbox" /><span><b>{batch.label_code}</b> · {batch.material_category.replaceAll("_", " ")} · {batch.status.replaceAll("_", " ")}</span></label>)}</div>}
                    {records.batches.length > 0 && <div className="mission-batch-labels"><h5>Printable QR labels</h5><div>{records.batches.map((batch) => <MissionBatchLabel batch={batch} key={batch.batch_id} missionId={mission.mission_id} />)}</div><small>QR data contains the mission ID and public batch code only. Download the SVG and print it for the registered physical batch.</small></div>}
                    {records.batch_scans.length > 0 && <div className="batch-scan-history"><h5>Participant scan log</h5>{records.batch_scans.map((scan) => <p key={scan.record_id}><b>{scan.label_code}</b><span>Participant {scan.member_id.slice(0, 8)} · {new Date(scan.scanned_at).toLocaleString()}</span></p>)}<small>Scans are audit signals, not proof of custody or handover.</small></div>}
                    {mission.requires_handover && mission.status === "active" && <div className="handover-form"><h4>Record authorised handover</h4><p>Only hand over to the mission’s approved partner. Measurements are for review; no rewards use weight.</p><label>Receipt reference<input maxLength={240} onChange={(event) => setHandoverReceipts((current) => ({ ...current, [mission.mission_id]: event.target.value }))} placeholder="Optional partner receipt ID" value={handoverReceipts[mission.mission_id] ?? ""} /></label><label>Measured total weight (kg)<input max="10000" min="0.001" onChange={(event) => setHandoverWeights((current) => ({ ...current, [mission.mission_id]: event.target.value }))} step="any" type="number" value={handoverWeights[mission.mission_id] ?? ""} /></label><button className="button button--dark" disabled={eligibleBatches.length === 0 || (handoverSelections[mission.mission_id] ?? []).length === 0} onClick={() => void saveHandover(mission.mission_id)} type="button">Record selected batches handed over</button></div>}
                    {records.handovers.map((handover) => <p className="mission-checkin-line" key={handover.handover_id}>Handover to {handover.partner} · {handover.batch_ids.length} batch IDs · {handover.receipt_reference ?? "no receipt ref"}{handover.measured_weight_kg ? ` · ${handover.measured_weight_kg} kg measured` : ""}</p>)}
                  </div>}
                  {["active", "handover_pending", "evidence_changes_requested"].includes(mission.status) && <div className="mission-steward-card__actions"><button className="button button--dark" onClick={() => void sendEvidenceForReview(mission.mission_id)} type="button">Submit evidence for independent review</button></div>}
                </article>;
              })}</div>}
            </section>
          </>
        )}
      </section>
      <footer className="site-footer section"><p>Steward credentials are held in memory for this page and sent only to the VAAYA API. Permission, safety and partner claims still require real local verification.</p></footer>
    </main>
  );
}
