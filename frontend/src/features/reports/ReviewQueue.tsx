import { useState } from "react";
import type { FormEvent } from "react";
import { decideCommunityReport, getReviewQueue, type CommunityReport } from "../../lib/community";

interface ReviewQueueProps {
  onHome: () => void;
}

export function ReviewQueue({ onHome }: ReviewQueueProps) {
  const [tokenInput, setTokenInput] = useState("");
  const [reviewerToken, setReviewerToken] = useState<string | null>(null);
  const [reviewerId, setReviewerId] = useState("");
  const [reports, setReports] = useState<CommunityReport[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [decidingId, setDecidingId] = useState<string | null>(null);

  async function openQueue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const items = await getReviewQueue(tokenInput);
      setReviewerToken(tokenInput);
      setReports(items);
      setTokenInput("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The review queue is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function refreshQueue() {
    if (!reviewerToken) return;
    setLoading(true);
    setError(null);
    try {
      setReports(await getReviewQueue(reviewerToken));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The review queue is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function decide(reportId: string, decision: "approved" | "rejected") {
    if (!reviewerToken) return;
    const reason = reasons[reportId]?.trim();
    if (decision === "rejected" && !reason) {
      setError("Add a short reason before rejecting a report.");
      return;
    }
    if (reviewerId.trim().length < 2) {
      setError("Enter the reviewer name or ID before making a decision.");
      return;
    }

    setDecidingId(reportId);
    setError(null);
    try {
      await decideCommunityReport(reviewerToken, reportId, decision, reviewerId.trim(), reason);
      setReports((current) => current.filter((report) => report.report_id !== reportId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The review decision could not be saved.");
    } finally {
      setDecidingId(null);
    }
  }

  return (
    <main className="review-page">
      <header className="site-header">
        <button aria-label="Back to VAAYA home" className="brand brand-button" onClick={onHome} type="button">
          <span aria-hidden="true" className="brand__mark">v</span><span>vaaya</span>
        </button>
        <nav aria-label="Review navigation" className="site-nav">
          <span>Steward review</span>
          <button className="site-nav__cta" onClick={onHome} type="button">All destinations ↗</button>
        </nav>
      </header>

      <section className="review-section section">
        <div className="review-section__heading">
          <div><p className="eyebrow">Community trust</p><h1>Review <em>queue.</em></h1></div>
          <p>Pending items remain private. Approval publishes them with a community trust label and the server receipt time.</p>
        </div>

        {!reviewerToken && (
          <form className="review-access" onSubmit={openQueue}>
            <label>
              Reviewer access token
              <input
                autoComplete="current-password"
                onChange={(event) => setTokenInput(event.target.value)}
                required
                type="password"
                value={tokenInput}
              />
            </label>
            <button className="button button--dark" disabled={loading} type="submit">{loading ? "Checking…" : "Open queue"}</button>
          </form>
        )}

        {reviewerToken && (
          <div className="reviewer-controls">
            <label>
              Reviewer name or ID
              <input onChange={(event) => setReviewerId(event.target.value)} required value={reviewerId} />
            </label>
            <button className="text-button" disabled={loading} onClick={() => void refreshQueue()} type="button">Refresh queue ↻</button>
          </div>
        )}

        {error && <p className="service-message service-message--error" role="alert">{error}</p>}
        {loading && <p className="service-message" role="status">Loading private review items…</p>}
        {reviewerToken && !loading && reports.length === 0 && !error && (
          <div className="review-empty"><span aria-hidden="true">✓</span><h2>Queue is clear.</h2><p>No reports are waiting for review.</p></div>
        )}

        {reviewerToken && reports.length > 0 && (
          <div className="review-list">
            {reports.map((report) => (
              <article className="review-card" key={report.report_id}>
                <div className="review-card__media">
                  {report.content_type === "video/mp4" ? (
                    <video controls preload="metadata" src={report.media_url} aria-label={`Pending report video: ${report.headline}`} />
                  ) : (
                    <img src={report.media_url} alt={`Pending report: ${report.headline}`} />
                  )}
                </div>
                <div className="review-card__body">
                  <div className="report-card__meta"><span>{report.category.replaceAll("_", " ")}</span><span>{report.destination_id} · {report.zone_name}</span></div>
                  <h2>{report.headline}</h2>
                  <p>{report.description}</p>
                  <p className="review-card__received">Server received {new Date(report.received_at).toLocaleString()} · capture session {report.capture_session_id.slice(0, 8)}</p>
                  <label>
                    Review note {" "}<span>{report.review_reason ?? ""}</span>
                    <textarea
                      onChange={(event) => setReasons((current) => ({ ...current, [report.report_id]: event.target.value }))}
                      placeholder="Required for rejection; optional for approval"
                      rows={2}
                      value={reasons[report.report_id] ?? ""}
                    />
                  </label>
                  <div className="review-card__actions">
                    <button className="button button--dark" disabled={decidingId !== null} onClick={() => void decide(report.report_id, "approved")} type="button">Approve report</button>
                    <button className="button button--quiet" disabled={decidingId !== null} onClick={() => void decide(report.report_id, "rejected")} type="button">Reject</button>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <footer className="site-footer section"><p>Approval records a reviewer and decision time. One report does not become an official safety or operations notice.</p></footer>
    </main>
  );
}
