import { useEffect, useMemo, useState } from "react";
import {
  claimDemoVoucher,
  getDemoVoucherOffers,
  getMyDemoVouchers,
  type DemoVoucherIssue,
  type DemoVoucherOffer,
} from "../../lib/rewards";

const destinationNames: Record<string, string> = {
  gulmarg: "Gulmarg",
  goa: "Goa",
  rann_of_kutch: "Rann of Kutch",
  kaziranga: "Kaziranga",
};

interface DemoVoucherShelfProps {
  verifiedMissionCount: number;
}

export function DemoVoucherShelf({ verifiedMissionCount }: DemoVoucherShelfProps) {
  const [offers, setOffers] = useState<DemoVoucherOffer[]>([]);
  const [vouchers, setVouchers] = useState<DemoVoucherIssue[]>([]);
  const [destinationId, setDestinationId] = useState("all");
  const [loading, setLoading] = useState(true);
  const [workingOffer, setWorkingOffer] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    Promise.allSettled([getDemoVoucherOffers(undefined, controller.signal), getMyDemoVouchers()] as const)
      .then(([catalogResult, voucherResult]) => {
        const failures: string[] = [];
        if (catalogResult.status === "fulfilled") setOffers(catalogResult.value);
        else if (!(catalogResult.reason instanceof DOMException && catalogResult.reason.name === "AbortError")) {
          failures.push(catalogResult.reason instanceof Error ? catalogResult.reason.message : "The demo voucher catalogue is unavailable.");
        }
        if (voucherResult.status === "fulfilled") setVouchers(voucherResult.value);
        else if (!(voucherResult.reason instanceof DOMException && voucherResult.reason.name === "AbortError")) {
          failures.push(voucherResult.reason instanceof Error ? voucherResult.reason.message : "Your demo vouchers are unavailable.");
        }
        if (failures.length > 0) setError(failures.join(" "));
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, []);

  const destinations = useMemo(() => Array.from(new Set(offers.map((offer) => offer.destination_id))), [offers]);
  const visibleOffers = destinationId === "all" ? offers : offers.filter((offer) => offer.destination_id === destinationId);

  async function claim(offer: DemoVoucherOffer) {
    setWorkingOffer(offer.offer_id);
    setError(null);
    setNotice(null);
    try {
      const issued = await claimDemoVoucher(offer.offer_id);
      setVouchers((current) => current.some((item) => item.record_id === issued.record_id) ? current : [issued, ...current]);
      setNotice(`Demo code ${issued.code} is ready for the simulated partner console.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "A demo voucher could not be issued.");
    } finally {
      setWorkingOffer(null);
    }
  }

  return (
    <section aria-labelledby="demo-vouchers-title" className="wallet-section demo-vouchers">
      <div className="report-feed__heading"><div><p className="eyebrow">Simulated partner flow</p><h2 id="demo-vouchers-title">Demo local shop vouchers.</h2></div><a className="button button--quiet" href="/demo-partner">Open partner console ↗</a></div>
      <p className="demo-vouchers__notice"><strong>DEMO · NO CASH VALUE.</strong> These illustrative offers do not come from contracted shops. Claiming a code does not spend Impact Points or represent a real product, discount or booking.</p>
      {loading && <p className="service-message" role="status">Loading demo offers…</p>}
      {error && <p className="service-message service-message--error" role="alert">{error}</p>}
      {notice && <p className="service-message" role="status">{notice}</p>}
      {offers.length > 0 && <label className="demo-vouchers__filter">Destination<select onChange={(event) => setDestinationId(event.target.value)} value={destinationId}><option value="all">All destinations</option>{destinations.map((id) => <option key={id} value={id}>{destinationNames[id] ?? id}</option>)}</select></label>}
      <div className="demo-voucher-grid">{visibleOffers.map((offer) => {
        const existing = vouchers.find((voucher) => voucher.offer_id === offer.offer_id);
        return <article className="demo-voucher-card" key={offer.offer_id}>
          <p className="eyebrow">{destinationNames[offer.destination_id] ?? offer.destination_id} · DEMO OFFER</p>
          <h3>{offer.name}</h3>
          <p>{offer.description}</p>
          <small>{offer.demo_partner_label}</small>
          <small>{offer.disclaimer}</small>
          {existing ? <div className="demo-voucher-code"><strong>{existing.code}</strong><span>{existing.status === "redeemed" ? "Simulated redemption complete" : "Ready for partner replay"}</span></div> : <button className="button button--dark" disabled={verifiedMissionCount < 1 || workingOffer !== null} onClick={() => void claim(offer)} type="button">{workingOffer === offer.offer_id ? "Issuing demo code…" : "Issue demo code"}</button>}
          {!existing && verifiedMissionCount < 1 && <small>Available after one independently reviewed mission.</small>}
        </article>;
      })}</div>
      {offers.length === 0 && !loading && !error && <p className="wallet-empty">No demo offers are configured.</p>}
    </section>
  );
}
