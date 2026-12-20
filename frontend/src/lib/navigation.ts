import { useCallback, useEffect, useState } from "react";

const NAVIGATE_EVENT = "vaaya:navigate";

function readLocation() {
  return {
    pathname: window.location.pathname,
    search: window.location.search,
  };
}

export function resolveInternalPath(target: EventTarget | null): string | null {
  if (!(target instanceof Element)) return null;
  const anchor = target.closest("a[href]");
  if (!(anchor instanceof HTMLAnchorElement)) return null;
  const rawHref = anchor.getAttribute("href");
  if (!rawHref || rawHref.startsWith("#")) return null;
  if (anchor.hasAttribute("download")) return null;
  const targetAttr = anchor.getAttribute("target");
  if (targetAttr && targetAttr !== "_self") return null;
  if (anchor.dataset.nativeNav === "true") return null;

  let resolved: URL;
  try {
    resolved = new URL(rawHref, window.location.href);
  } catch {
    return null;
  }
  if (resolved.origin !== window.location.origin) return null;
  if (resolved.protocol !== "http:" && resolved.protocol !== "https:") return null;
  if (resolved.pathname.startsWith("/api/")) return null;
  if (
    resolved.pathname === window.location.pathname &&
    resolved.search === window.location.search &&
    resolved.hash !== ""
  ) {
    return null;
  }
  return `${resolved.pathname}${resolved.search}${resolved.hash}`;
}

export function useAppNavigation() {
  const [location, setLocation] = useState(readLocation);

  const navigate = useCallback((path: string) => {
    const resolved = new URL(path, window.location.origin);
    const nextHref = `${resolved.pathname}${resolved.search}${resolved.hash}`;
    const currentHref = `${window.location.pathname}${window.location.search}${window.location.hash}`;
    if (currentHref !== nextHref) {
      window.history.pushState(null, "", nextHref);
    }
    setLocation({ pathname: resolved.pathname, search: resolved.search });
    window.dispatchEvent(new Event(NAVIGATE_EVENT));
    window.scrollTo({ top: 0, behavior: "instant" });
  }, []);

  useEffect(() => {
    const syncLocation = () => setLocation(readLocation());
    const handleClick = (event: MouseEvent) => {
      if (event.defaultPrevented || event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const internalPath = resolveInternalPath(event.target);
      if (!internalPath) return;
      event.preventDefault();
      navigate(internalPath);
    };
    window.addEventListener("popstate", syncLocation);
    window.addEventListener(NAVIGATE_EVENT, syncLocation);
    document.addEventListener("click", handleClick);
    return () => {
      window.removeEventListener("popstate", syncLocation);
      window.removeEventListener(NAVIGATE_EVENT, syncLocation);
      document.removeEventListener("click", handleClick);
    };
  }, [navigate]);

  return { pathname: location.pathname, search: location.search, navigate };
}
