import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { Destination } from "../../lib/destinations";
import { getDestinationSources, type DestinationSource } from "../../lib/places";
import { createSourceNote } from "../../lib/sourceNotes";

export function SourceObservationConsole({ destinations }: { destinations: Destination[] }) {
  const [tokenInput, setTokenInput] = useState("");
  const [curatorToken, setCuratorToken] = useState<string | null>(null);
  const [destinationId, setDestinationId] = useState(destinations[0]?.id ?? "");
  const [sources, setSources] = useState<DestinationSource[]>([]);
  const [sourceId, setSourceId] = useState("");
  const [summary, setSummary] = useState("");
  const [loadingSources, setLoadingSources] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!destinationId) return;
    const controller = new AbortController();
    setLoadingSources(true);
    setError(null);
    void getDestinationSources(destinationId, controller.signal).then((items) => {
      const official = items.filter((item) => item.source_type.startsWith("official_"));
      setSources(official);
      setSourceId(official[0]?.id ?? "");
    }).catch((cause: unknown) => {
      if (cause instanceof DOMException && cause.name === "AbortError") return;
      setError(cause instanceof Error ? cause.message : "The official source catalogue is unavailable.");
    }).finally(() => { if (!controller.signal.aborted) setLoadingSources(false); });
    return () => controller.abort();
  }, [destinationId]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!curatorToken) {
      setError("Enter the source-curator token first.");
      return;
    }
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const note = await createSourceNote(curatorToken, { destinationId, sourceId, summary });
      setSummary("");
      setNotice(`Submitted ${note.source_name} for independent review. It will not appear publicly until approved.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The source observation could not be submitted.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="review-page">
      <header className="site-header">
        <a aria-label="VAAYA home" className="brand" href="/"><span aria-hidden="true" className="brand__mark">v</span><span>vaaya</span></a>
        <nav aria-label="Source steward navigation" className="site-nav"><a href="/steward">Mission steward</a><a href="/review/sources">Source review</a><a className="site-nav__cta" href="/">All destinations ↗</a></nav>
      </header>
      <section className="review-section section source-console-section">
        <div className="review-section__heading"><div><p className="eyebrow">Manual fallback · no scraping</p><h1>Source <em>observation.</em></h1></div><p>Open an official source yourself, record a concise paraphrase and submit it for an independent reviewer. This workflow does not fetch or monitor source pages automatically.</p></div>
        {!curatorToken && <form className="review-access" onSubmit={(event) => { event.preventDefault(); setCuratorToken(tokenInput); setTokenInput(""); setError(null); }}>
          <label>Source-curator access token<input autoComplete="current-password" onChange={(event) => setTokenInput(event.target.value)} required type="password" value={tokenInput} /></label>
          <button className="button button--dark" type="submit">Continue</button>
        </form>}
        {curatorToken && <div className="reviewer-controls"><p>Source observations remain private until an independent reviewer checks the original link.</p><button className="text-button" onClick={() => setCuratorToken(null)} type="button">Lock console</button></div>}
        <form className="source-note-form" onSubmit={(event) => void submit(event)}>
          <label>Destination<select onChange={(event) => setDestinationId(event.target.value)} required value={destinationId}>{destinations.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label>Official source<select disabled={loadingSources || sources.length === 0} onChange={(event) => setSourceId(event.target.value)} required value={sourceId}>{sources.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          {sourceId && <a className="source-note-form__link" href={sources.find((item) => item.id === sourceId)?.url} rel="noreferrer" target="_blank">Open official source to check it ↗</a>}
          <label>Paraphrased observation<textarea maxLength={900} minLength={20} onChange={(event) => setSummary(event.target.value)} placeholder="Summarize what the linked page currently says. Do not paste a long excerpt or infer safety/access beyond the source." required rows={5} value={summary} /></label>
          <p className="source-note-form__guidance">The API records its server submission time. A reviewer must open the source link and independently verify your note. It is not a real-time alert and does not certify conditions beyond the linked page.</p>
          {error && <p className="service-message service-message--error" role="alert">{error}</p>}
          {notice && <p className="service-message" role="status">{notice}</p>}
          <button className="button button--dark" disabled={!curatorToken || saving || loadingSources || sources.length === 0} type="submit">{saving ? "Submitting…" : "Send for review"}</button>
        </form>
      </section>
      <footer className="site-footer section"><p>Official pages remain the original source. VAAYA shows only notes that a separate reviewer has checked.</p><span>MANUAL SOURCE REVIEW</span></footer>
    </main>
  );
}
