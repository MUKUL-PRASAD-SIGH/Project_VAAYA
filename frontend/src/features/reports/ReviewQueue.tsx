import { useState } from "react";
import type { FormEvent } from "react";
import { decideCommunityReport, getReviewQueue, refreshReportModerationAssist, type CommunityReport } from "../../lib/community";

interface ReviewQueueProps {
  onHome: () => void;
}

export function ReviewQueue({ onHome }: ReviewQueueProps) {
  const [tokenInput, setTokenInput] = useState("");
  const [reviewerToken, setReviewerToken] = useState<string | null>(null);
  const [reports, setReports] = useState<CommunityReport[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [decidingId, setDecidingId] = useState<string | null>(null);
  const [refreshingAssistId, setRefreshingAssistId] = useState<string | null>(null);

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
    setDecidingId(reportId);
    setError(null);
    try {
      await decideCommunityReport(reviewerToken, reportId, decision, reason);
      setReports((current) => current.filter((report) => report.report_id !== reportId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The review decision could not be saved.");
    } finally {
      setDecidingId(null);
    }
  }

  async function refreshAssist(reportId: string) {
    if (!reviewerToken) return;
    setRefreshingAssistId(reportId);
    setError(null);
    try {
      const updated = await refreshReportModerationAssist(reviewerToken, reportId);
      setReports((current) => current.map((report) => report.report_id === reportId ? updated : report));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The moderation assistance status could not be refreshed.");
    } finally {
      setRefreshingAssistId(null);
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
          <a href="/review/missions">Mission review</a>
          <a href="/review/sources">Source review</a>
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
            <p>Reviewer identity is assigned by the backend.</p>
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
                  {report.moderation_assist_status && report.moderation_assist_status !== "not_requested" && (
                    <section aria-label="Automated moderation assistance" className="moderation-assist">
                      <div>
                        <strong>Automated content labels</strong>
                        <span>Status: {report.moderation_assist_status.replaceAll("_", " ")}</span>
                      </div>
                      {report.moderation_assist_labels.length > 0 ? (
                        <ul>
                          {report.moderation_assist_labels.map((label, index) => (
                            <li key={`${label.name}-${label.timestamp_ms ?? "image"}-${index}`}>
                              {label.name}{label.parent_name ? ` · ${label.parent_name}` : ""} · {label.confidence.toFixed(1)}%
                              {label.timestamp_ms !== null ? ` · ${Math.floor(label.timestamp_ms / 1000)}s` : ""}
                            </li>
                          ))}
                        </ul>
                      ) : <p>No labels returned so far.</p>}
                      {report.moderation_assist_model_version && <small>Model {report.moderation_assist_model_version}</small>}
                      {report.moderation_assist_status === "in_progress" && (
                        <button className="text-button" disabled={refreshingAssistId !== null} onClick={() => void refreshAssist(report.report_id)} type="button">
                          {refreshingAssistId === report.report_id ? "Checking…" : "Check video analysis ↻"}
                        </button>
                      )}
                      <p>Suggestions only. Review the original media and make the decision yourself.</p>
                    </section>
                  )}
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
