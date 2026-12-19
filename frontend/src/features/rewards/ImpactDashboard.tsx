import { useEffect, useState } from "react";
import { getDestinationImpact, type DestinationImpact as DestinationImpactData } from "../../lib/rewards";

interface ImpactDashboardProps {
  destinationId: string;
}

export function ImpactDashboard({ destinationId }: ImpactDashboardProps) {
  const [impact, setImpact] = useState<DestinationImpactData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    getDestinationImpact(destinationId, controller.signal)
      .then(setImpact)
      .catch((cause: unknown) => {
        if (cause instanceof DOMException && cause.name === "AbortError") return;
        setError(cause instanceof Error ? cause.message : "Verified impact is unavailable.");
      });
    return () => controller.abort();
  }, [destinationId]);

  return (
    <article className="hub-panel impact-panel" id="impact">
      <span className="hub-panel__icon">03</span>
      <p className="eyebrow">Verified impact</p>
      <h3>Outcomes with evidence.</h3>
      {error ? <p className="impact-panel__note">{error}</p> : !impact ? <p className="impact-panel__note">Loading independently reviewed activity…</p> : <>
        <dl className="impact-metrics"><div><dt>Approved missions</dt><dd>{impact.approved_missions}</dd></div><div><dt>Verified participations</dt><dd>{impact.verified_participations}</dd></div><div><dt>Reviewed evidence items</dt><dd>{impact.verified_evidence_items}</dd></div><div><dt>Handed-over batches</dt><dd>{impact.handed_over_batches}</dd></div><div><dt>Reviewed handovers</dt><dd>{impact.reviewed_handovers}</dd></div><div><dt>Impact Points issued</dt><dd>{impact.impact_points_awarded}</dd></div><div><dt>Demo voucher redemptions</dt><dd>{impact.demo_voucher_redemptions}</dd></div></dl>
        <p className="impact-panel__weight">{impact.reported_weight_kg === null ? "No handover weight has been recorded." : `${impact.reported_weight_kg.toLocaleString()} kg reported by stewards across reviewed handovers.`}</p>
        <small className="impact-panel__asof">Updated {new Date(impact.as_of).toLocaleString()}</small>
      </>}
      <p className="impact-panel__disclaimer">Weight is self-reported and not calibrated. Points are non-cash and never based on weight.</p>
      <p className="impact-panel__disclaimer">Voucher redemptions are simulated demo records and do not represent shop transactions.</p>
      <a className="hub-panel__status" href="/rewards">Open your reward wallet ↗</a>
    </article>
  );
}
