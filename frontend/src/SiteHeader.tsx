import { useRef, useState, type ReactNode } from "react";

interface HeaderProps {
  label: string;
  children: ReactNode;
  onHome?: () => void;
  homeHref?: string;
}

export function SiteHeader({ label, children, onHome, homeHref = "/" }: HeaderProps) {
  const [expanded, setExpanded] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const brand = <><span className="brand__mark" aria-hidden="true">v</span>VAAYA</>;
  const id = location.pathname.split("/")[1] === "destinations" ? location.pathname.split("/")[2] : "goa";
  const guide = "/destinations/" + id;

  return (
    <header className="site-header" onKeyDown={(event) => {
      if (event.key === "Escape" && expanded) {
        setExpanded(false);
        toggle.current?.focus();
      }
    }}>
      {onHome ? <button className="brand brand-button" aria-label="Back to VAAYA home" type="button" onClick={onHome}>{brand}</button>
        : <a className="brand" aria-label="VAAYA home" href={homeHref}>{brand}</a>}
      <button className="nav-toggle" type="button" ref={toggle} aria-expanded={expanded} aria-controls="site-links" onClick={() => setExpanded(!expanded)}>
        {expanded ? "Close" : "Menu"}
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 18 18" stroke="currentColor" strokeWidth="1.6">
          <path d={expanded ? "M3 3L15 15M3 15L15 3" : "M1 4H17M1 9H17M1 14H17"} />
        </svg>
      </button>
      <nav aria-label={label} id="site-links" className="site-nav" data-expanded={expanded} onClick={(event) => {
        if (event.target instanceof Element && event.target.closest("a,button")) setExpanded(false);
      }}>
        <a href="/">Discover</a><a href="/#destinations">Destinations</a>
        <a href={guide+"#community"}>Community</a><a href={guide+"#reels"}>Reels</a>
        <a href={guide+"#missions"}>Missions</a><a href="/trips">My Trips</a><a href={guide+"#impact"}>Impact</a>
        <details><summary>Workspace</summary><div>{children}<a href="/rewards">Wallet</a><a href="/steward">Steward</a><a href="/review">Review</a></div></details>
      </nav>
      <select aria-label="Destination" value={location.pathname.startsWith("/destinations/") ? id : ""} onChange={event=>location.assign("/destinations/"+event.target.value)}>
        <option disabled value="">Go to…</option>
        <option value="goa">Goa</option><option value="gulmarg">Gulmarg</option><option value="kaziranga">Kaziranga</option><option value="rann_of_kutch">Rann of Kutch</option>
      </select>
    </header>
  );
}
