import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { transformWithOxc } from "vite";

test("mission evidence completes against the configured API, not the hosting origin", async () => {
  const source = await readFile(new URL("../src/lib/missions.ts", import.meta.url), "utf8");
  const originalFetch = globalThis.fetch;
  const originalStorage = globalThis.localStorage;
  try {
    for (const baseUrl of ["https://api.example.invalid", ""]) {
      const prepared = source.replace("import.meta.env.VITE_API_BASE_URL", JSON.stringify(baseUrl));
      const result = await transformWithOxc(prepared, "missions.ts");
      const module = await import(`data:text/javascript;base64,${Buffer.from(result.code).toString("base64")}`);
      const requests = [];
      globalThis.localStorage = {
        getItem: () => JSON.stringify({ participantId: "test-only-participant", participantProfileToken: "test-only-token" }),
        removeItem: () => {},
      };
      globalThis.fetch = async (url, options = {}) => {
        requests.push({ url, options });
        if (requests.length === 2) {
          return Response.json({ upload_id: "test-only-upload", put_url: "https://media.example.invalid/test-only", required_headers: { "Content-Type": "image/png" } });
        }
        return Response.json({ evidence_id: "test-only-evidence" });
      };
      const response = await module.uploadMissionEvidence({
        missionId: "test-only-mission", membership: { memberId: "test-only-member" }, stage: "baseline",
        file: new File(["TEST ONLY"], "test.png", { type: "image/png" }), checksum: "test-only-checksum",
        headline: "TEST ONLY", notes: "Synthetic test", consent: true,
      });
      assert.equal(response.evidence_id, "test-only-evidence");
      assert.equal(requests.length, 4);
      assert.equal(requests[1].url, `${baseUrl}/api/v1/missions/test-only-mission/evidence/upload-url`);
      assert.equal(requests[2].options.method, "PUT");
      assert.equal(requests[3].url, `${baseUrl}/api/v1/missions/test-only-mission/evidence`);
      assert.equal(JSON.parse(requests[3].options.body).upload_id, "test-only-upload");
    }
  } finally {
    globalThis.fetch = originalFetch;
    if (originalStorage === undefined) delete globalThis.localStorage;
    else globalThis.localStorage = originalStorage;
  }
});
