import { useEffect, useState } from "react";
import { getDestinationSourceNotes, type SourceNote } from "../../lib/sourceNotes";

function freshnessLabel(note: SourceNote): string {
  const checkedAt = Date.parse(note.reviewed_at ?? note.submitted_at);
  if (!Number.isFinite(checkedAt) || Date.now() - checkedAt > 7 * 24 * 60 * 60 * 1000) return "OLDER THAN 7 DAYS";
  return "WITHIN 7 DAYS";
}

export function SourceNotesPanel({ destinationId, destinationName }: { destinationId: string; destinationName: string }) {
  const [notes, setNotes] = useState<SourceNote[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    void getDestinationSourceNotes(destinationId, controller.signal)
      .then(setNotes)
      .catch((cause: unknown) => {
        if (cause instanceof DOMException && cause.name === "AbortError") return;
        setError(cause instanceof Error ? cause.message : "Manual source observations are unavailable.");
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [destinationId]);

  return (
    <section aria-labelledby="source-notes-title" className="source-notes section">
      <div className="hub-section__heading">
        <div><p className="eyebrow">Manual source review</p><h2 id="source-notes-title">Recent <em>source notes.</em></h2></div>
        <p>Stewards submit paraphrased observations from official pages. A separate reviewer checks the original link before a note appears here. No automatic page polling is active.</p>
      </div>
      {loading && <p className="service-message" role="status">Loading reviewed source notes…</p>}
      {error && <p className="service-message">{error.includes("not configured") ? "Manual source review is not connected for this deployment. Official links remain available in the destination guide." : error}</p>}
      {!loading && !error && notes.length === 0 && <p className="wallet-empty">No reviewer-approved source notes are recorded for {destinationName}.</p>}
      {!loading && notes.length > 0 && <div className="source-note-list">{notes.map((note) => (
        <article className="source-note-card" key={note.note_id}>
          <div className="report-card__meta"><span>MANUALLY REVIEWED · {freshnessLabel(note)}</span><time dateTime={note.reviewed_at ?? note.submitted_at}>{new Date(note.reviewed_at ?? note.submitted_at).toLocaleString()}</time></div>
          <h3>{note.source_name}</h3>
          <p>{note.summary}</p>
          <small>Source limitation: {note.source_limitations}</small>
          <a href={note.source_url} rel="noreferrer" target="_blank">Open original source ↗</a>
        </article>
      ))}</div>}
    </section>
  );
}
