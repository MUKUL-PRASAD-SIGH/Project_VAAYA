import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createServer } from "vite";

const testsDir = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(testsDir, "..");
const require = createRequire(import.meta.url);
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");

function withMockBrowserGlobals(pathname, callback) {
  const keys = ["window", "document", "Element", "HTMLAnchorElement", "localStorage", "sessionStorage"];
  const previous = new Map(keys.map((key) => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));

  class FakeElement {
    closest() {
      return null;
    }
  }
  class FakeAnchor extends FakeElement {
    constructor(attrs = {}, dataset = {}) {
      super();
      this._attrs = attrs;
      this.dataset = dataset;
    }
    closest(selector) {
      return selector.includes("a") ? this : null;
    }
    getAttribute(name) {
      return Object.prototype.hasOwnProperty.call(this._attrs, name) ? this._attrs[name] : null;
    }
    hasAttribute(name) {
      return Object.prototype.hasOwnProperty.call(this._attrs, name);
    }
  }

  const storageData = new Map();
  const fakeStorage = {
    getItem: (key) => (storageData.has(key) ? storageData.get(key) : null),
    setItem: (key, value) => storageData.set(key, String(value)),
    removeItem: (key) => storageData.delete(key),
    clear: () => storageData.clear(),
  };

  Object.assign(globalThis, {
    Element: FakeElement,
    HTMLAnchorElement: FakeAnchor,
    localStorage: fakeStorage,
    sessionStorage: fakeStorage,
    document: {
      addEventListener: () => {},
      removeEventListener: () => {},
    },
    window: {
      location: {
        origin: "https://vaaya.example.test",
        href: `https://vaaya.example.test${pathname}`,
        pathname: pathname.split("?")[0],
        search: pathname.includes("?") ? `?${pathname.split("?")[1]}` : "",
        hash: "",
      },
      history: {
        pushState: () => {},
      },
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => {},
      scrollTo: () => {},
    },
  });

  return Promise.resolve()
    .then(() => callback({ FakeAnchor, FakeElement, fakeStorage, storageData }))
    .finally(() => {
      for (const key of keys) {
        const desc = previous.get(key);
        if (desc) Object.defineProperty(globalThis, key, desc);
        else delete globalThis[key];
      }
    });
}

test("navigation resolveInternalPath filters external, hash, download, target=_blank, and /api links", async () => {
  await withMockBrowserGlobals("/destinations/goa?view=all", async ({ FakeAnchor, FakeElement }) => {
    const vite = await createServer({
      root: frontendRoot,
      server: { middlewareMode: true },
      appType: "custom",
      logLevel: "silent",
    });
    try {
      const { resolveInternalPath } = await vite.ssrLoadModule("/src/lib/navigation.ts");
      assert.equal(resolveInternalPath(new FakeAnchor({ href: "/rewards" })), "/rewards");
      assert.equal(
        resolveInternalPath(new FakeAnchor({ href: "/trips?destination=goa#planner" })),
        "/trips?destination=goa#planner",
      );
      assert.equal(resolveInternalPath(new FakeAnchor({ href: "#top" })), null);
      assert.equal(resolveInternalPath(new FakeAnchor({ href: "/rewards", download: "" })), null);
      assert.equal(resolveInternalPath(new FakeAnchor({ href: "/rewards", target: "_blank" })), null);
      assert.equal(resolveInternalPath(new FakeAnchor({ href: "/rewards" }, { nativeNav: "true" })), null);
      assert.equal(resolveInternalPath(new FakeAnchor({ href: "/api/v1/destinations" })), null);
      assert.equal(
        resolveInternalPath(new FakeAnchor({ href: "https://www.openstreetmap.org/#map=11/15.49/73.82" })),
        null,
      );
      assert.equal(resolveInternalPath(new FakeElement()), null);
    } finally {
      await vite.close();
    }
  });
});

test("SSR rendering across components and routes validates map loading fix, memory-only partner auth, and routing", async () => {
  await withMockBrowserGlobals("/", async () => {
    const vite = await createServer({
      root: frontendRoot,
      server: { middlewareMode: true },
      appType: "custom",
      logLevel: "silent",
    });
    try {
      const { DestinationContextMap } = await vite.ssrLoadModule(
        "/src/features/destination-hub/DestinationContextMap.tsx",
      );
      const mapHtml = renderToStaticMarkup(
        React.createElement(DestinationContextMap, {
          destination: {
            id: "goa",
            name: "Goa",
            region: "West Coast",
            tagline: "Coastal",
            summary: "Starter",
            focus: ["coast"],
            demo_focus: true,
            order: 1,
            weather_location: {
              label: "Panaji",
              latitude: 15.4909,
              longitude: 73.8278,
              timezone: "Asia/Kolkata",
              scope_note: "Representative Panaji point.",
              coordinate_source_id: "goa-src",
            },
          },
          coordinateSource: {
            id: "goa-src",
            name: "Survey Source",
            url: "https://example.invalid/source",
            source_type: "official",
            destination_ids: ["goa"],
            checked_at: "2026-12-19",
            license: null,
            attribution: null,
            limitations: "Representative point only.",
          },
        }),
      );
      assert.match(mapHtml, /Loading map around Panaji/);
      assert.match(mapHtml, /Show map frame/);
      assert.match(mapHtml, /https:\/\/www\.openstreetmap\.org\/#map=11\/15\.4909\/73\.8278/);
      assert.doesNotMatch(mapHtml, /loading="lazy"/);

      const partnerSource = await readFile(
        path.join(frontendRoot, "src/features/rewards/DemoVoucherPartnerConsole.tsx"),
        "utf8",
      );
      assert.doesNotMatch(partnerSource, /sessionStorage|localStorage/);

      const { DemoVoucherPartnerConsole } = await vite.ssrLoadModule(
        "/src/features/rewards/DemoVoucherPartnerConsole.tsx",
      );
      const partnerHtml = renderToStaticMarkup(React.createElement(DemoVoucherPartnerConsole));
      assert.match(partnerHtml, /DEMO ONLY · NO CASH VALUE\./);
      assert.match(partnerHtml, /autoComplete="off"/);
      assert.doesNotMatch(partnerHtml, /Issued codes\./);

      const { default: App } = await vite.ssrLoadModule("/src/App.tsx");
      for (const [route, expectedPattern] of [
        ["/", /Destinations/],
        ["/review", /Review <em>queue\.<\/em>/],
        ["/review/missions", /Mission/i],
        ["/review/missions/evidence", /Evidence/i],
        ["/review/sources", /Source|Review/i],
        ["/rewards", /Participant|Reward|Wallet/i],
        ["/demo-partner", /DEMO ONLY/],
        ["/trips", /Trip/i],
        ["/missions/test-mission/capture", /Mission|Capture|Loading/i],
        ["/steward", /Loading steward workspace/],
        ["/steward/sources", /Loading source catalogue/],
        ["/destinations/goa", /Loading destination guide/],
        ["/non-existent-route", /Page not found/],
      ]) {
        globalThis.window.location.pathname = route;
        const html = renderToStaticMarkup(React.createElement(App));
        assert.match(html, expectedPattern, `Unexpected markup for route ${route}`);
      }

      // Verify empty saved trips respect ?destination= query param in TripPlanner.
      globalThis.localStorage.setItem(
        "vaaya:saved-trip",
        JSON.stringify({
          version: 1,
          trip_id: "t-empty",
          title: "Saved empty",
          destination_id: "goa",
          travel_date: "",
          updated_at: "2026-12-20T00:00:00.000Z",
          stops: [],
          last_impact: null,
        }),
      );
      globalThis.window.location.pathname = "/trips";
      globalThis.window.location.search = "?destination=gulmarg";
      const tripHtml = renderToStaticMarkup(React.createElement(App));
      assert.match(tripHtml, /Saved empty/);
      globalThis.window.location.search = "";
      globalThis.localStorage.removeItem("vaaya:saved-trip");
    } finally {
      await vite.close();
    }
  });
});

test("trips, destinations, community, and rewards API client helpers cover happy and error scenarios", async () => {
  const originalFetch = globalThis.fetch;
  await withMockBrowserGlobals("/", async ({ storageData }) => {
    const vite = await createServer({
      root: frontendRoot,
      server: { middlewareMode: true },
      appType: "custom",
      logLevel: "silent",
    });
    try {
      const [trips, destinations, community, rewards] = await Promise.all([
        vite.ssrLoadModule("/src/lib/trips.ts"),
        vite.ssrLoadModule("/src/lib/destinations.ts"),
        vite.ssrLoadModule("/src/lib/community.ts"),
        vite.ssrLoadModule("/src/lib/rewards.ts"),
      ]);

      const created = trips.createSavedTrip("gulmarg");
      assert.equal(created.destination_id, "gulmarg");
      assert.equal(created.version, 1);
      trips.persistSavedTrip(created);
      assert.equal(trips.readSavedTrip().destination_id, "gulmarg");
      storageData.set("vaaya:saved-trip", "{corrupt json");
      assert.equal(trips.readSavedTrip(), null);
      storageData.set("vaaya:saved-trip", JSON.stringify({ version: 2, trip_id: "x" }));
      assert.equal(trips.readSavedTrip(), null);

      globalThis.fetch = async () => Response.json([{ id: "goa", name: "Goa" }]);
      const list = await destinations.getDestinations();
      assert.equal(list[0].id, "goa");

      globalThis.fetch = async () => new Response("unavailable", { status: 503 });
      await assert.rejects(() => destinations.getDestinations(), /503/);

      globalThis.fetch = async (url, options = {}) => {
        if (String(url).endsWith("/media/upload-url")) {
          return Response.json({
            upload_id: "u-1",
            capture_session_id: "cs-1",
            put_url: "https://media.example.invalid/u-1",
            required_headers: { "Content-Type": "image/png" },
            expires_at: "2026-12-20T12:00:00Z",
          });
        }
        if (options.method === "PUT") {
          return new Response("forbidden", { status: 403 });
        }
        return Response.json({ report_id: "unexpected" });
      };
      await assert.rejects(
        () =>
          community.submitCommunityReport({
            destinationId: "goa",
            zoneId: "goa-north-beach-belt",
            file: new File(["TEST ONLY"], "test.png", { type: "image/png" }),
            checksum: "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
            category: "cleanliness",
            headline: "TEST ONLY",
            description: "TEST ONLY synthetic report",
            automatedModerationConsent: false,
          }),
        /private media upload did not finish/i,
      );

      const seenRequests = [];
      storageData.set(
        "vaaya:participant-profile",
        JSON.stringify({ participantId: "p-1", participantProfileToken: "tok-1" }),
      );
      globalThis.fetch = async (url, options = {}) => {
        seenRequests.push({ url: String(url), options });
        if (String(url).includes("/impact")) return Response.json({ destination_id: "goa", approved_missions: 2 });
        if (String(url).includes("/rewards/me")) {
          return Response.json({ participant_id: "p-1", points_balance: 10 });
        }
        return Response.json([{ offer_id: "goa-refill-stop" }]);
      };
      const impact = await rewards.getDestinationImpact("goa");
      assert.equal(impact.approved_missions, 2);
      const offers = await rewards.getDemoVoucherOffers("goa");
      assert.equal(offers[0].offer_id, "goa-refill-stop");
      const wallet = await rewards.getRewardWallet();
      assert.equal(wallet.points_balance, 10);
      assert.equal(seenRequests.at(-1).options.headers["X-VAAYA-Participant-ID"], "p-1");
    } finally {
      await vite.close();
    }
  }).finally(() => {
    globalThis.fetch = originalFetch;
  });
});
