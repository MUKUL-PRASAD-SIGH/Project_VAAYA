import { useEffect, useState } from "react";
import {
  getDemoPartnerVouchers,
  redeemDemoPartnerVoucher,
  type DemoVoucherPartnerRecord,
} from "../../lib/rewards";

const demoDestinations = [
  ["gulmarg", "Gulmarg"],
  ["goa", "Goa"],
  ["rann_of_kutch", "Rann of Kutch"],
  ["kaziranga", "Kaziranga"],
] as const;

const tokenStorageKey = "vaaya:demo-partner-token";

export function DemoVoucherPartnerConsole() {
  const [token, setToken] = useState(() => sessionStorage.getItem(tokenStorageKey) ?? "");
  const [draftToken, setDraftToken] = useState(token);
  const [destinationId, setDestinationId] = useState("goa");
  const [records, setRecords] = useState<DemoVoucherPartnerRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [workingCode, setWorkingCode] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function loadRecords(accessToken: string, selectedDestination = destinationId) {
    setLoading(true);
    setError(null);
    try {
      const loaded = await getDemoPartnerVouchers(selectedDestination, accessToken);
      setRecords(loaded);
      setToken(accessToken);
      sessionStorage.setItem(tokenStorageKey, accessToken);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The demo partner console is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (token) void loadRecords(token);
    // Load once when a previously entered token exists for this browser tab.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function redeem(code: string) {
    setWorkingCode(code);
    setError(null);
    setNotice(null);
    try {
      const result = await redeemDemoPartnerVoucher(token, code);
      setNotice(result.already_redeemed ? `${code} was already replayed in this demo.` : `${code} was marked redeemed in the demo ledger.`);
      await loadRecords(token);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The demo voucher could not be replayed.");
    } finally {
      setWorkingCode(null);
    }
  }

  return (
    <main className="review-page demo-partner-page">
      <header className="site-header"><a aria-label="VAAYA home" className="brand" href="/"><span aria-hidden="true" className="brand__mark">v</span><span>vaaya</span></a><nav aria-label="Demo partner navigation" className="site-nav"><a href="/rewards">Participant wallet</a><a href="/">Destinations</a></nav></header>
      <section className="review-section section">
        <div className="review-section__heading"><div><p className="eyebrow">Simulated partner workspace</p><h1>Voucher <em>replay.</em></h1></div><p>This console records a demo redemption event so the flow can be presented end to end.</p></div>
        <p className="demo-vouchers__notice"><strong>DEMO ONLY · NO CASH VALUE.</strong> The partner names and offers are illustrative. This console does not confirm a real shop, product, discount, payment or customer transaction.</p>
        <form className="demo-partner-form" onSubmit={(event) => { event.preventDefault(); void loadRecords(draftToken.trim()); }}>
          <label>Demo partner access token<input autoComplete="off" onChange={(event) => setDraftToken(event.target.value)} type="password" value={draftToken} /></label>
          <label>Destination<select onChange={(event) => { setDestinationId(event.target.value); if (token) void loadRecords(token, event.target.value); }} value={destinationId}>{demoDestinations.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
          <button className="button button--dark" disabled={!draftToken.trim() || loading} type="submit">{loading ? "Loading…" : "Open demo records"}</button>
        </form>
        {error && <p className="service-message service-message--error" role="alert">{error}</p>}
        {notice && <p className="service-message" role="status">{notice}</p>}
        {token && <section aria-labelledby="partner-records-title" className="wallet-section"><div className="report-feed__heading"><div><p className="eyebrow">{demoDestinations.find(([id]) => id === destinationId)?.[1]} · simulated only</p><h2 id="partner-records-title">Issued codes.</h2></div></div>
          {loading ? <p className="service-message" role="status">Loading codes…</p> : records.length === 0 ? <p className="wallet-empty">No demo vouchers have been issued for this destination.</p> : <div className="demo-partner-records">{records.map((record) => <article className="demo-partner-record" key={record.code}>
            <div><strong>{record.code}</strong><span>{record.name} · {record.demo_partner_label}</span><small>Issued {new Date(record.issued_at).toLocaleString()}</small></div>
            <div><span className={`demo-voucher-status demo-voucher-status--${record.status}`}>{record.status === "redeemed" ? "Demo redeemed" : "Ready to replay"}</span>{record.redeemed_at && <small>{new Date(record.redeemed_at).toLocaleString()}</small>}{record.status === "issued" && <button className="button button--quiet" disabled={workingCode !== null} onClick={() => void redeem(record.code)} type="button">{workingCode === record.code ? "Recording…" : "Replay demo redemption"}</button>}</div>
          </article>)}</div>}
        </section>}
      </section>
      <footer className="site-footer section"><p>All partner records and redemptions are simulated. No external shop is contacted.</p></footer>
    </main>
  );
}
