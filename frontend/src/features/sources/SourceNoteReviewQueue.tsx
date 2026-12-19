import { useState } from "react";
import type { FormEvent } from "react";
import { decideSourceNote, getSourceNoteReviewQueue, type SourceNote } from "../../lib/sourceNotes";

export function SourceNoteReviewQueue({ onHome }: { onHome: () => void }) {
  const [tokenInput, setTokenInput] = useState("");
  const [reviewerToken, setReviewerToken] = useState<string | null>(null);
  const [notes, setNotes] = useState<SourceNote[]>([]);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [decidingId, setDecidingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadQueue(token: string) {
    setLoading(true);
    setError(null);
    try {
      setNotes(await getSourceNoteReviewQueue(token));
      setReviewerToken(token);
      setTokenInput("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The source review queue is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function decide(noteId: string, decision: "approved" | "rejected") {
    if (!reviewerToken) return;
    const reason = reasons[noteId]?.trim();
    if (decision === "rejected" && !reason) {
      setError("Add a reason before rejecting this observation.");
      return;
    }
    setDecidingId(noteId);
    setError(null);
    try {
      await decideSourceNote(reviewerToken, noteId, decision, reason);
      setNotes((current) => current.filter((note) => note.note_id !== noteId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The source review decision could not be saved.");
    } finally {
      setDecidingId(null);
    }
  }

  return (
    <main className="review-page">
      <header className="site-header"><button aria-label="Back to VAAYA home" className="brand brand-button" onClick={onHome} type="button"><span aria-hidden="true" className="brand__mark">v</span><span>vaaya</span></button><nav aria-label="Source review navigation" className="site-nav"><a href="/review">Report review</a><a href="/review/missions">Mission review</a><a href="/steward/sources">Source curator</a><button className="site-nav__cta" onClick={onHome} type="button">All destinations ↗</button></nav></header>
      <section className="review-section section source-review-section">
        <div className="review-section__heading"><div><p className="eyebrow">Independent source check</p><h1>Review <em>source notes.</em></h1></div><p>Open the original official page, check the submitted paraphrase and approve it only when it is supported by that source.</p></div>
        {!reviewerToken && <form className="review-access" onSubmit={(event: FormEvent<HTMLFormElement>) => { event.preventDefault(); void loadQueue(tokenInput); }}><label>Reviewer access token<input autoComplete="current-password" onChange={(event) => setTokenInput(event.target.value)} required type="password" value={tokenInput} /></label><button className="button button--dark" disabled={loading} type="submit">{loading ? "Checking…" : "Open queue"}</button></form>}
        {reviewerToken && <div className="reviewer-controls"><p>Reviewer identity is configured by the backend. The submitter cannot review their own note.</p><button className="text-button" disabled={loading} onClick={() => void loadQueue(reviewerToken)} type="button">Refresh queue ↻</button></div>}
        {error && <p className="service-message service-message--error" role="alert">{error}</p>}
        {loading && <p className="service-message" role="status">Loading private source notes…</p>}
        {reviewerToken && !loading && notes.length === 0 && !error && <div className="review-empty"><span aria-hidden="true">✓</span><h2>Queue is clear.</h2><p>No source observations are waiting for review.</p></div>}
        {reviewerToken && notes.length > 0 && <div className="source-note-review-list">{notes.map((note) => <article className="source-note-review-card" key={note.note_id}>
          <p className="eyebrow">{note.destination_id} · submitted {new Date(note.submitted_at).toLocaleString()}</p>
          <h2>{note.source_name}</h2>
          <a href={note.source_url} rel="noreferrer" target="_blank">Open original source ↗</a>
          <small>Source limitation: {note.source_limitations}</small>
          <blockquote>{note.summary}</blockquote>
          <label>Review note<textarea onChange={(event) => setReasons((current) => ({ ...current, [note.note_id]: event.target.value }))} placeholder="Required for rejection; optional for approval" rows={2} value={reasons[note.note_id] ?? ""} /></label>
          <div className="review-card__actions"><button className="button button--dark" disabled={decidingId !== null} onClick={() => void decide(note.note_id, "approved")} type="button">Approve manual note</button><button className="button button--quiet" disabled={decidingId !== null} onClick={() => void decide(note.note_id, "rejected")} type="button">Reject</button></div>
        </article>)}</div>}
      </section>
      <footer className="site-footer section"><p>Approval means a reviewer confirmed that this paraphrase is supported by its linked page at review time.</p><span>NOT AUTOMATICALLY MONITORED</span></footer>
    </main>
  );
}
