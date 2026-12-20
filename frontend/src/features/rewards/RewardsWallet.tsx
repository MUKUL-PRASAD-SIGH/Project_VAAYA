import { SiteHeader } from "../../SiteHeader";
import { useEffect, useState } from "react";
import { getRewardWallet, type RewardWallet as RewardWalletData } from "../../lib/rewards";
import { DemoVoucherShelf } from "./DemoVoucherShelf";

function monthLabel(value: string): string {
  const date = new Date(`${value}-01T00:00:00Z`);
  return date.toLocaleDateString(undefined, { month: "long", year: "numeric", timeZone: "UTC" });
}

export function RewardsWallet() {
  const [wallet, setWallet] = useState<RewardWalletData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getRewardWallet()
      .then((data) => { if (active) setWallet(data); })
      .catch((cause: unknown) => { if (active) setError(cause instanceof Error ? cause.message : "Your reward wallet is unavailable."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  return (
    <main className="review-page rewards-page">
      <SiteHeader label="Rewards navigation">
        <a href="/">Destinations</a>
        <a href="/steward">Steward workspace</a>
      </SiteHeader>
      <section className="review-section section">
        <div className="review-section__heading"><div><p className="eyebrow">Only after an independent review</p><h1>Your <em>field wallet.</em></h1></div><p>Points and XP come from reviewed mission completion. They are non-cash demo rewards, never calculated by kilograms collected.</p></div>
        {loading && <p className="service-message" role="status">Loading your private wallet…</p>}
        {error && <div className="service-message service-message--error" role="alert">
          <div><strong>Wallet unavailable</strong><p>{error}</p></div>
          <button className="button button--quiet" type="button" onClick={() => window.location.reload()}>Try again</button>
        </div>}
        {wallet && <>
          <section aria-label="Wallet balances" className="wallet-overview">
            <article className="wallet-balance wallet-balance--primary"><span>Impact Points</span><strong>{wallet.points_balance.toLocaleString()}</strong><small>Non-cash · no redemption value</small></article>
            <article className="wallet-balance"><span>Experience points</span><strong>{wallet.xp_balance.toLocaleString()}</strong><small>{wallet.verified_mission_count} reviewed missions</small></article>
            <article className="wallet-balance"><span>{monthLabel(wallet.current_month)} caps</span><strong>{wallet.current_month_points} / {wallet.monthly_points_cap}</strong><small>Impact Points · {wallet.current_month_xp} / {wallet.monthly_xp_cap} XP issued this UTC month</small></article>
          </section>
          <section className="wallet-section"><div className="report-feed__heading"><div><p className="eyebrow">Earned milestones</p><h2>Your badges.</h2></div></div>
            {wallet.badges.length === 0 ? <p className="wallet-empty">Your first badge appears after one mission is independently approved.</p> : <div className="wallet-badges">{wallet.badges.map((badge) => <article className="wallet-badge" key={badge.id}><span aria-hidden="true">✳</span><div><h3>{badge.name}</h3><p>{badge.description}</p></div></article>)}</div>}
          </section>
          <section className="wallet-section"><div className="report-feed__heading"><div><p className="eyebrow">Auditable record</p><h2>Verified activity.</h2></div></div>
            {wallet.recent_ledger.length === 0 ? <p className="wallet-empty">No reviewed mission rewards yet. Join an approved mission and complete its evidence review.</p> : <div className="wallet-ledger">{wallet.recent_ledger.map((entry) => <article className="wallet-ledger__entry" key={entry.ledger_id}><div><strong>{entry.points_awarded} Impact Points · {entry.xp_awarded} XP</strong><span>{entry.reason === "monthly_reward_caps_reached" ? "Verified completion · monthly reward caps reached" : "Independently reviewed mission completion"}</span></div><div><a href={`/destinations/${entry.destination_id}`}>Destination mission ↗</a><time>{new Date(entry.created_at).toLocaleDateString()}</time></div></article>)}</div>}
          </section>
          <DemoVoucherShelf verifiedMissionCount={wallet.verified_mission_count} />
          <p className="wallet-privacy">Anonymous profile · {wallet.participant_id.slice(0, 8)}… · Your browser credential is needed to access this wallet. Clearing browser storage loses this profile.</p>
        </>}
      </section>
      <footer className="site-footer section"><p>Reward values are provisional, configurable, capped and non-cash. Real vouchers, settlement and merchant benefits are not promised; demo codes carry no cash value.</p></footer>
    </main>
  );
}
