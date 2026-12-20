import { SiteHeader } from "../../SiteHeader";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  createMissionCheckin,
  getMission,
  missionBatchQrMatchesMission,
  getParticipantMissionRecords,
  missionMembership,
  recordMissionBatchScan,
  uploadMissionEvidence,
  type Mission,
  type MissionCheckin,
  type MissionEvidence,
  type MissionEvidenceStage,
  type MissionBatchScan,
} from "../../lib/missions";
import { MissionBatchScanner } from "./MissionBatchScanner";

interface MissionCaptureProps {
  missionId: string;
}

function checksum(file: File): Promise<string> {
  return file.arrayBuffer().then(async (buffer) => {
    const digest = await crypto.subtle.digest("SHA-256", buffer);
    const bytes = Array.from(new Uint8Array(digest), (value) => String.fromCharCode(value)).join("");
    return btoa(bytes);
  });
}

function geolocation(): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error("This browser does not provide location for a private check-in."));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, () => reject(new Error("Location permission was not granted or could not be read.")), {
      enableHighAccuracy: true,
      timeout: 15_000,
      maximumAge: 0,
    });
  });
}

export function MissionCapture({ missionId }: MissionCaptureProps) {
  const [mission, setMission] = useState<Mission | null>(null);
  const [membership] = useState(() => missionMembership(missionId));
  const [checkins, setCheckins] = useState<MissionCheckin[]>([]);
  const [evidence, setEvidence] = useState<MissionEvidence[]>([]);
  const [batchScans, setBatchScans] = useState<MissionBatchScan[]>([]);
  const [manualBatchCode, setManualBatchCode] = useState("");
  const [scannerOpen, setScannerOpen] = useState(false);
  const [stage, setStage] = useState<MissionEvidenceStage>("baseline");
  const [headline, setHeadline] = useState("");
  const [notes, setNotes] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function refreshRecords(currentMembership = membership) {
    if (!currentMembership) return;
    const records = await getParticipantMissionRecords(missionId, currentMembership);
    setCheckins(records.checkins);
    setEvidence(records.evidence);
    setBatchScans(records.batch_scans);
  }

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const publicMission = await getMission(missionId, controller.signal);
        setMission(publicMission);
        if (membership) await refreshRecords(membership);
      } catch (cause) {
        if (cause instanceof DOMException && cause.name === "AbortError") return;
        setError(cause instanceof Error ? cause.message : "Mission information is unavailable.");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void load();
    return () => controller.abort();
  }, [missionId, membership]);

  async function checkIn(checkpoint: "arrival" | "departure") {
    if (!membership) return;
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const position = await geolocation();
      const record = await createMissionCheckin(missionId, membership, checkpoint, {
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        accuracy: position.coords.accuracy,
      });
      setCheckins((current) => [...current.filter((item) => item.checkpoint !== checkpoint), record]);
      setNotice(`${checkpoint === "arrival" ? "Arrival" : "Departure"} recorded within the steward's private check-in area. Your raw coordinates were not stored.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The check-in could not be recorded.");
    } finally {
      setWorking(false);
    }
  }

  async function submitEvidence(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!membership || !file || !consent) return;
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const checksumValue = await checksum(file);
      const uploaded = await uploadMissionEvidence({
        missionId,
        membership,
        stage,
        file,
        checksum: checksumValue,
        headline,
        notes,
        consent,
      });
      setEvidence((current) => [...current, uploaded]);
      setFile(null);
      setHeadline("");
      setNotes("");
      setConsent(false);
      setNotice("Evidence was saved privately for the steward and independent reviewer.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Mission evidence could not be saved.");
    } finally {
      setWorking(false);
    }
  }

  async function saveBatchScan(qrPayload: string) {
    if (!membership) return;
    setScannerOpen(false);
    setError(null);
    setNotice(null);
    if (!missionBatchQrMatchesMission(missionId, qrPayload)) {
      setError("That QR does not match a batch label for this mission. Check the mission before scanning.");
      return;
    }
    setWorking(true);
    try {
      const record = await recordMissionBatchScan(missionId, membership, qrPayload);
      setBatchScans((current) => current.some((item) => item.record_id === record.record_id) ? current : [...current, record]);
      setManualBatchCode("");
      setNotice(record.already_scanned ? `${record.label_code} was already recorded for your profile.` : `${record.label_code} scan recorded. Scans are audit signals, not proof of handover or a reward trigger.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The batch label could not be recorded.");
    } finally {
      setWorking(false);
    }
  }

  function submitManualBatchCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const labelCode = manualBatchCode.trim().toUpperCase();
    if (!labelCode) return;
    void saveBatchScan(`VAAYA:BATCH:1:${missionId}:${labelCode}`);
  }

  const arrival = checkins.some((record) => record.checkpoint === "arrival");
  const departure = checkins.some((record) => record.checkpoint === "departure");
  const canCapture = mission && ["active", "handover_pending", "evidence_changes_requested"].includes(mission.status);
  const canCheckIn = mission && ["active", "handover_pending"].includes(mission.status);
  const stageCounts = evidence.reduce<Record<string, number>>((counts, record) => ({ ...counts, [record.stage]: (counts[record.stage] ?? 0) + 1 }), {});

  return (
    <main className="review-page">
      <SiteHeader label="Mission capture navigation">
        <a href={mission ? `/destinations/${mission.destination_id}#missions` : "/"}>Mission board</a>
        <a className="site-nav__wallet" href="/rewards">Rewards wallet</a>
      </SiteHeader>
      <section className="review-section section">
        {!mission && <div className="review-section__heading"><div><p className="eyebrow">Participant workspace</p><h1>Mission <em>capture.</em></h1></div></div>}
        {loading && <p className="service-message" role="status">Loading mission activity…</p>}
        {!mission && error && <a className="text-link" href="/">Browse destination mission boards →</a>}
        {error && <p className="service-message service-message--error" role="alert">{error}</p>}
        {mission && <>
          <div className="review-section__heading"><div><p className="eyebrow">{mission.zone_name} · {mission.status.replaceAll("_", " ")}</p><h1>Mission <em>capture.</em></h1></div><p>{mission.title}<br />{mission.description}</p></div>
          <div className="capture-safety"><b>Before you begin</b><p>{mission.safety_instructions}</p><small>Check-in sends your current coordinates to verify the private geofence. The API keeps only the distance, reported accuracy and server time; it does not store the coordinates.</small></div>
          {!membership && <div className="mission-empty"><span aria-hidden="true">↗</span><h3>Join this mission first.</h3><p>Your anonymous participant profile stays in this browser. Return to the mission board and join before checking in or submitting evidence.</p><a className="button button--dark" href={`/destinations/${mission.destination_id}#missions`}>Return to mission board</a></div>}
          {membership && <>
            <section aria-labelledby="checkins-title" className="capture-panel"><div><p className="eyebrow">Time and place</p><h2 id="checkins-title">Participant check-ins.</h2><p>Check in when you arrive and again before you leave. A check-in is accepted only inside the steward-defined radius.</p></div><div className="checkin-actions"><div><span>{arrival ? "Arrival recorded ✓" : "Arrival not recorded"}</span><button className="button button--dark" disabled={working || arrival || !canCheckIn} onClick={() => void checkIn("arrival")} type="button">Check in at arrival</button></div><div><span>{departure ? "Departure recorded ✓" : "Departure not recorded"}</span><button className="button button--quiet" disabled={working || !arrival || departure || !canCheckIn} onClick={() => void checkIn("departure")} type="button">Check out at departure</button></div></div></section>

            {mission.requires_handover && <section aria-labelledby="batch-scan-title" className="capture-panel"><div><p className="eyebrow">Registered collection labels</p><h2 id="batch-scan-title">Scan a batch QR.</h2><p>Scan a steward-registered label or type its printed code. A scan is stored against your mission profile as an audit signal; it does not prove collection, handover or reward eligibility.</p></div><div className="batch-scan-actions">
              {canCheckIn && <button className="button button--dark" disabled={working || scannerOpen} onClick={() => setScannerOpen(true)} type="button">Open camera scanner</button>}
              {scannerOpen && <MissionBatchScanner onCancel={() => setScannerOpen(false)} onDecoded={(value) => void saveBatchScan(value)} />}
              {canCheckIn && <form className="batch-scan-manual" onSubmit={submitManualBatchCode}><label>Printed batch code<input autoCapitalize="characters" maxLength={80} onChange={(event) => setManualBatchCode(event.target.value)} placeholder="VAAYA-GOA-…" value={manualBatchCode} /></label><button className="button button--quiet" disabled={working || !manualBatchCode.trim()} type="submit">Record code</button></form>}
              {batchScans.length > 0 ? <div className="batch-scan-history">{batchScans.map((scan) => <p key={scan.record_id}><b>{scan.label_code}</b><span>{new Date(scan.scanned_at).toLocaleString()}{scan.already_scanned ? " · duplicate scan" : " · recorded"}</span></p>)}</div> : <small>No batch labels have been scanned for this participant profile.</small>}
            </div></section>}

            {canCapture ? <section aria-labelledby="evidence-title" className="capture-panel capture-panel--evidence"><div><p className="eyebrow">Evidence chain</p><h2 id="evidence-title">Capture the work.</h2><p>Use multiple views of the same public area. Start with baseline before work, then record progress and the after state. {mission.requires_handover ? "A receipt photo can be added after the steward logs handover." : ""}</p><div className="evidence-stage-counts"><span>Before · {stageCounts.baseline ?? 0}/2</span><span>During · {stageCounts.during ?? 0}/1</span><span>After · {stageCounts.after ?? 0}/2</span></div></div>
              <form className="mission-form" onSubmit={(event) => void submitEvidence(event)}>
                <label>Evidence stage<select onChange={(event) => setStage(event.target.value as MissionEvidenceStage)} value={stage}><option value="baseline">Before work · baseline</option><option value="during">During activity</option><option value="after">After work</option>{mission.requires_handover && ["handover_pending", "evidence_changes_requested"].includes(mission.status) && <option value="handover_receipt">Handover receipt</option>}</select></label>
                <label>Evidence caption<input maxLength={120} minLength={6} onChange={(event) => setHeadline(event.target.value)} required value={headline} /></label>
                <label className="mission-form__wide">Context notes<textarea maxLength={1200} onChange={(event) => setNotes(event.target.value)} placeholder="Describe the view and what changed. Avoid personal or sensitive information." rows={3} value={notes} /></label>
                <label className="mission-form__wide">Photo or short video<input accept="image/jpeg,image/png,image/webp,video/mp4" onChange={(event) => setFile(event.target.files?.[0] ?? null)} required type="file" /><small>Media remains private to the steward and reviewer. Files may include camera metadata; avoid faces, license plates and personal details without consent.</small></label>
                <label className="mission-consent mission-form__wide"><input checked={consent} onChange={(event) => setConsent(event.target.checked)} type="checkbox" /><span>I consent to store this media privately for the mission steward and independent reviewer. It will not be published automatically.</span></label>
                <button className="button button--dark" disabled={working || !file || !consent} type="submit">{working ? "Saving evidence…" : "Save private evidence"}</button>
              </form>
            </section> : <p className="service-message">This mission is no longer accepting participant evidence.</p>}

            <section aria-labelledby="my-evidence-title" className="participant-evidence"><div className="report-feed__heading"><div><p className="eyebrow">Private to you and the mission reviewers</p><h3 id="my-evidence-title">Your activity record</h3></div></div><div className="checkin-history">{checkins.map((record) => <p key={record.record_id}><b>{record.checkpoint}</b><span>{new Date(record.recorded_at).toLocaleString()} · {record.distance_m} m from meeting point · ±{Math.round(record.accuracy_m)} m reported accuracy</span></p>)}</div><div className="participant-evidence__grid">{evidence.map((record) => <article className="participant-evidence-card" key={record.evidence_id}>{record.content_type === "video/mp4" ? <video controls preload="metadata" src={record.media_url} aria-label={record.headline} /> : <img alt={record.headline} loading="lazy" src={record.media_url} />}<div><span>{record.stage.replaceAll("_", " ")} · {new Date(record.received_at).toLocaleString()}</span><h4>{record.headline}</h4><p>{record.notes}</p></div></article>)}</div>{checkins.length === 0 && evidence.length === 0 && <div className="mission-empty"><p>No participant check-ins or evidence have been recorded in this session.</p></div>}</section>
          </>}
        </>}
      </section>
    </main>
  );
}
