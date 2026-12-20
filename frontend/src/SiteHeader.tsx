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
  const brand = <><span className="brand__mark" aria-hidden="true">v</span>vaaya</>;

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
      }}>{children}</nav>
    </header>
  );
}
