import {Actions} from "../../Reels";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { getCommunityReports, submitCommunityReport, type CommunityReport, type ReportCategory, zoneName } from "../../lib/community";
import type { DestinationZone } from "../../lib/zones";

interface CommunityReportsProps {
  destinationId: string;
  destinationName: string;
  zones: DestinationZone[];
  area?:string;
}

const categories: { id: ReportCategory; label: string }[] = [
  { id: "crowd", label: "Crowd conditions" },
  { id: "cleanliness", label: "Cleanliness" },
  { id: "access", label: "Access" },
  { id: "facility_issue", label: "Facility issue" },
  { id: "local_event", label: "Local event" },
  { id: "activity_update", label: "Activity update" },
  { id: "local_recommendation", label: "Local recommendation" },
  { id: "safety_observation", label: "Safety observation · community only" },
];

function encodeSha256(file: File): Promise<string> {
  return file.arrayBuffer().then(async (buffer) => {
    const digest = await crypto.subtle.digest("SHA-256", buffer);
    const bytes = Array.from(new Uint8Array(digest), (value) => String.fromCharCode(value)).join("");
    return btoa(bytes);
  });
}

function readableCategory(category: string): string {
  return category.replaceAll("_", " ");
}

function ReportCard({ report, zones }: { report: CommunityReport; zones: DestinationZone[] }) {
  const [mediaError, setMediaError] = useState(false);
  return (
    <article id={"report-"+report.report_id} className="report-card">
      <div className="report-card__media">
        {mediaError ? <div className="report-card__media-error" role="status"><span aria-hidden="true">▧</span><strong>Media could not be loaded</strong><small>Refresh the feed to request a new private link.</small></div> : report.content_type === "video/mp4" ? (
          <video controls playsInline preload="metadata" src={report.media_url} aria-label={`Community report video: ${report.headline}`} onError={()=>setMediaError(true)} />
        ) : (
          <img src={report.media_url} alt={`Photo submitted with community report: ${report.headline}`} loading="lazy" onError={()=>setMediaError(true)} />
        )}
      </div>
      <div className="report-card__copy">
        <div className="report-card__meta">
          <span>{readableCategory(report.category)}</span>
          <span>{zoneName(zones, report.zone_id)}</span>
        </div>
        <div className="report-card__author"><span className="report-card__avatar" aria-hidden="true">V</span><span><strong>Community contributor</strong><small>Local observation</small></span></div>
        <h3>{report.headline}</h3>
        <p>{report.description}</p>
        <div className="report-card__social"><Actions id={report.destination_id} entry={report.report_id}/><a className="report-card__mission-link" href="#missions">Explore missions <span aria-hidden="true">↗</span></a></div>
        <div className="report-card__trust">
          <span>{report.trust_status === "steward_verified" ? "Steward reviewed" : "Community reported"}</span>
          <time dateTime={report.received_at}>Received {new Date(report.received_at).toLocaleString()}</time>
        </div>
      </div>
    </article>
  );
}

export function CommunityReports({ destinationId, destinationName, zones, area }: CommunityReportsProps) {
  const formRef = useRef<HTMLFormElement>(null);
  const [mode,setMode]=useState("Latest");
  const [all, setReports] = useState<CommunityReport[]>([]);
  const reports=all.filter(r=>(!area||r.zone_id===area)&&(mode==="Latest"||mode==="Reviewed"&&r.trust_status==="steward_verified"||mode==="Environment"&&r.category==="cleanliness"||mode==="Experiences"&&["local_event","local_recommendation","activity_update"].includes(r.category))).sort((a,b)=>b.received_at.localeCompare(a.received_at));
  useEffect(()=>{if(area)setSelectedZone(area)},[area]);
  const [feedLoading, setFeedLoading] = useState(true);
  const [feedError, setFeedError] = useState<string | null>(null);
  const [selectedZone, setSelectedZone] = useState("");
  const [category, setCategory] = useState<ReportCategory>("local_recommendation");
  const [headline, setHeadline] = useState("");
  const [description, setDescription] = useState("");
  const [consent, setConsent] = useState(false);
  const [automatedModerationConsent, setAutomatedModerationConsent] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitMessage, setSubmitMessage] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const storageUnavailable = feedError?.toLowerCase().includes("not configured") ?? false;

  async function loadFeed(signal?: AbortSignal) {
    setFeedLoading(true);
    setFeedError(null);
    try {
      setReports(await getCommunityReports(destinationId, signal));
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === "AbortError") return;
      setFeedError(cause instanceof Error ? cause.message : "Community reports are unavailable.");
    } finally {
      if (!signal?.aborted) setFeedLoading(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    void loadFeed(controller.signal);
    return () => controller.abort();
  }, [destinationId]);

  useEffect(() => {
    if (zones.length > 0 && !zones.some((zone) => zone.id === selectedZone)) {
      setSelectedZone(zones[0].id);
    }
  }, [zones, selectedZone]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const file = formData.get("media");
    if (!(file instanceof File) || file.size === 0) {
      setSubmitError("Choose a photo or short MP4 video first.");
      return;
    }
    if (!selectedZone) {
      setSubmitError("Choose a destination zone before submitting.");
      return;
    }
    const maxSize = file.type === "video/mp4" ? 25 * 1024 * 1024 : 15 * 1024 * 1024;
    if (file.size > maxSize) {
      setSubmitError(`This ${file.type === "video/mp4" ? "video" : "image"} must be ${Math.floor(maxSize / (1024 * 1024))} MB or smaller.`);
      return;
    }
    if (!consent) {
      setSubmitError("Confirm that this media can appear in the community feed after review.");
      return;
    }

    setSubmitting(true);
    setSubmitError(null);
    setSubmitMessage("Checking the media file…");
    try {
      const checksum = await encodeSha256(file);
      setSubmitMessage("Uploading to private storage…");
      const report = await submitCommunityReport({
        destinationId,
        zoneId: selectedZone,
        file,
        checksum,
        category,
        headline,
        description,
        automatedModerationConsent,
      });
      setSubmitMessage(`Received ${new Date(report.received_at).toLocaleString()}. Your report is waiting for review.`);
      setHeadline("");
      setDescription("");
      setConsent(false);
      setAutomatedModerationConsent(false);
      formRef.current?.reset();
      await loadFeed();
    } catch (cause) {
      setSubmitMessage(null);
      setSubmitError(cause instanceof Error ? cause.message : "The report could not be submitted.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section aria-labelledby="community-reports-title" className="community-reports section" id="community">
      <div className="community-reports__heading">
        <div>
          <p className="eyebrow">First-hand local context</p>
          <h2 id="community-reports-title">Community <em>notes.</em></h2>
        </div>
        <p>Reports are private until a reviewer approves them. Each feed item shows its zone, server receipt time and trust state.</p>
      </div>

      <div className="community-reports__layout">
        <form className="report-form" onSubmit={handleSubmit} ref={formRef}>
          <p className="eyebrow">Share an observation</p>
          {storageUnavailable && (
            <p className="form-status form-status--error" role="status">Private S3 and DynamoDB settings are missing for this environment. Report submission is paused.</p>
          )}
          <label>
            Destination zone
            <select onChange={(event) => setSelectedZone(event.target.value)} required value={selectedZone}>
              {zones.map((zone) => <option key={zone.id} value={zone.id}>{zone.name}</option>)}
            </select>
          </label>
          <label>
            Report category
            <select onChange={(event) => setCategory(event.target.value as ReportCategory)} value={category}>
              {categories.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
            </select>
          </label>
          <label>
            Short headline
            <input maxLength={120} minLength={6} onChange={(event) => setHeadline(event.target.value)} required value={headline} />
          </label>
          <label>
            What should visitors know?
            <textarea maxLength={2000} minLength={10} onChange={(event) => setDescription(event.target.value)} required rows={4} value={description} />
          </label>
          <label>
            Photo or short MP4 video
            <input accept="image/jpeg,image/png,image/webp,video/mp4" capture="environment" name="media" required type="file" />
            <small>JPEG, PNG or WebP up to 15 MB; MP4 up to 25 MB.</small>
          </label>
          <label className="report-form__consent">
            <input checked={consent} onChange={(event) => setConsent(event.target.checked)} type="checkbox" />
            I have permission to share this media publicly if the report is approved.
          </label>
          <label className="report-form__consent">
            <input checked={automatedModerationConsent} onChange={(event) => setAutomatedModerationConsent(event.target.checked)} type="checkbox" />
            If available, allow AWS Rekognition to suggest content labels for reviewer assistance. This will not decide approval or rejection.
          </label>
          <p className="report-form__privacy">Your precise device location is not collected by this form. The selected zone and server receipt time are recorded.</p>
          <button className="button button--dark" disabled={submitting || zones.length === 0 || storageUnavailable} type="submit">
            {submitting ? "Submitting…" : "Send for review"} <span aria-hidden="true">→</span>
          </button>
          {submitMessage && <p className="form-status" role="status">{submitMessage}</p>}
          {submitError && <p className="form-status form-status--error" role="alert">{submitError}</p>}
        </form>

        <div className="report-feed">
          <div className="report-feed__heading">
            <div><p className="eyebrow">{destinationName} · reviewed feed</p><h3>What people are noticing</h3></div>
            <button className="text-button" onClick={() => void loadFeed()} type="button">Refresh ↻</button>
          </div>
          <div className="chips">{["Latest","Reviewed","Environment","Experiences"].map(k=><button key={k} aria-pressed={mode===k} onClick={()=>setMode(k)}>{k}</button>)}</div>
          {feedLoading && <p className="service-message" role="status">Loading reviewed reports…</p>}
          {feedError && <p className="service-message service-message--error" role="alert">{feedError}</p>}
          {!feedLoading && !feedError && reports.length === 0 && (
            <div className="report-feed__empty">
              <span aria-hidden="true">✳</span>
              <h3>No matching reports.</h3>
              <p>New reports stay private until a reviewer approves them. Try another filter or area.</p>
            </div>
          )}
          {!feedLoading && !feedError && reports.length > 0 && (
            <div className="report-feed__list">
              {reports.map((report) => <ReportCard key={report.report_id} report={report} zones={zones} />)}
            </div>
          )}
        </div>
      </div>
      <p className="report-feed__attribution">A community report describes one person's observation. It is not an official safety notice, access guarantee or operator update.</p>
    </section>
  );
}
