/**
 * Stress test harness executing the REAL `static/sw.js` Service Worker inside Node.js.
 *
 * Verifies Web Share Target (POST /share-target + GET /__betag_share_claim__) across:
 * - Multilingual SMS text shares (Hindi, Hinglish, English, Emoji)
 * - Zero-PII redirect URLs (raw Aadhaar / OTP never appear in Location)
 * - Single-use read-and-delete semantics
 * - Title/text/URL deduplication & 4,000-char truncation
 * - Real PNG, JPEG (including blank OEM MIME), and WebP magic-byte validation
 * - Adversarial spoofed files (APK/HTML/SVG renamed to .png/.jpg/.webp, 0-byte files)
 * - Oversized file (>8 MB) rejection while preserving shared text
 * - Multi-file shares & malformed POST resilience
 * - TTL expiration (>120s) & path-traversal ID blocking
 * - 100-share burst stress test verifying bounded ephemeral cache (<= MAX_PENDING_SHARES)
 * - CacheStorage QuotaExceededError fallback to bounded in-memory store
 * - Strict /api/* non-interception & SW activate cleanup
 */

import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { webcrypto } from "node:crypto";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SW_PATH = path.resolve(__dirname, "..", "static", "sw.js");
const SW_SOURCE = fs.readFileSync(SW_PATH, "utf8");

const ORIGIN = "https://betag.example.test";

// Valid minimal image binary fixtures
const PNG_BYTES = Uint8Array.from([
  0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a,
  0x00, 0x00, 0x00, 0x0d, 0x49, 0x48, 0x44, 0x52,
  0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
  0x08, 0x02, 0x00, 0x00, 0x00, 0x90, 0x77, 0x53,
  0xde, 0x00, 0x00, 0x00, 0x0c, 0x49, 0x44, 0x41,
  0x54, 0x78, 0x9c, 0x63, 0xf8, 0xcf, 0xc0, 0x00,
  0x00, 0x03, 0x01, 0x01, 0x00, 0xc9, 0xfe, 0x92,
  0xef, 0x00, 0x00, 0x00, 0x00, 0x49, 0x45, 0x4e,
  0x44, 0xae, 0x42, 0x60, 0x82,
]);

const JPEG_BYTES = Uint8Array.from([
  0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x4a, 0x46,
  0x49, 0x46, 0x00, 0x01, 0x01, 0x00, 0x00, 0x01,
  0x00, 0x01, 0x00, 0x00, 0xff, 0xd9,
]);

const WEBP_BYTES = Uint8Array.from([
  0x52, 0x49, 0x46, 0x46, // RIFF
  0x14, 0x00, 0x00, 0x00, // size
  0x57, 0x45, 0x42, 0x50, // WEBP
  0x56, 0x50, 0x38, 0x20, // VP8
  0x08, 0x00, 0x00, 0x00,
  0x00, 0x00, 0x00, 0x00,
]);

class MockCache {
  constructor() {
    this.store = new Map();
  }
  _key(req) {
    return typeof req === "string" ? new URL(req, ORIGIN).toString() : req.url;
  }
  async put(req, res) {
    this.store.set(this._key(req), res.clone());
  }
  async match(req) {
    const hit = this.store.get(this._key(req));
    return hit ? hit.clone() : undefined;
  }
  async delete(req) {
    return this.store.delete(this._key(req));
  }
  async keys() {
    return Array.from(this.store.keys()).map((u) => new Request(u));
  }
  async addAll(urls) {
    for (const u of urls) {
      this.store.set(new URL(u, ORIGIN).toString(), new Response("ok", { status: 200 }));
    }
  }
}

class MockCacheStorage {
  constructor({ failOnPut = false } = {}) {
    this.buckets = new Map();
    this.failOnPut = failOnPut;
  }
  async open(name) {
    if (this.failOnPut) {
      throw new Error("QuotaExceededError: simulated storage failure");
    }
    if (!this.buckets.has(name)) {
      this.buckets.set(name, new MockCache());
    }
    return this.buckets.get(name);
  }
  async keys() {
    return Array.from(this.buckets.keys());
  }
  async delete(name) {
    return this.buckets.delete(name);
  }
  async match(req) {
    for (const bucket of this.buckets.values()) {
      const m = await bucket.match(req);
      if (m) return m;
    }
    return undefined;
  }
}

function createSwHarness({ failCache = false } = {}) {
  let fakeNow = 1_770_000_000_000;
  const listeners = new Map();
  const mockCaches = new MockCacheStorage({ failOnPut: failCache });
  let networkCalls = 0;

  const FakeDate = class extends Date {
    constructor(...args) {
      super(...(args.length ? args : [fakeNow]));
    }
    static now() {
      return fakeNow;
    }
  };

  const sandbox = {
    console,
    URL,
    URLSearchParams,
    Request,
    Response,
    Headers,
    FormData,
    Blob,
    File,
    Uint8Array,
    Map,
    Set,
    Promise,
    Number,
    String,
    Boolean,
    Array,
    JSON,
    Math,
    Error,
    Date: FakeDate,
    caches: mockCaches,
    crypto: webcrypto,
    location: new URL(`${ORIGIN}/sw.js`),
    fetch: async () => {
      networkCalls += 1;
      return new Response("network-ok", { status: 200 });
    },
    skipWaiting: async () => {},
    clients: { claim: async () => {} },
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    },
  };
  sandbox.self = sandbox;

  vm.createContext(sandbox);
  vm.runInContext(SW_SOURCE, sandbox, { filename: "static/sw.js" });

  async function dispatchFetch(request) {
    let responded = false;
    let responsePromise = null;
    const event = {
      request,
      respondWith(p) {
        responded = true;
        responsePromise = Promise.resolve(p);
      },
    };
    for (const fn of listeners.get("fetch") || []) {
      fn(event);
    }
    return {
      intercepted: responded,
      response: responded ? await responsePromise : null,
    };
  }

  async function dispatchLifecycle(type) {
    const waits = [];
    const event = {
      waitUntil(p) {
        waits.push(Promise.resolve(p));
      },
    };
    for (const fn of listeners.get(type) || []) {
      fn(event);
    }
    await Promise.all(waits);
  }

  return {
    mockCaches,
    dispatchFetch,
    dispatchLifecycle,
    advanceMs(ms) {
      fakeNow += ms;
    },
    getNetworkCalls() {
      return networkCalls;
    },
  };
}

function makeShareRequest({ title, text, url, files = [] } = {}) {
  const fd = new FormData();
  if (title !== undefined) fd.append("title", title);
  if (text !== undefined) fd.append("text", text);
  if (url !== undefined) fd.append("url", url);
  for (const f of files) {
    fd.append("image", f);
  }
  return new Request(`${ORIGIN}/share-target`, {
    method: "POST",
    body: fd,
  });
}

function extractShareId(redirectResponse) {
  assert.equal(redirectResponse.status, 303);
  const loc = redirectResponse.headers.get("location");
  assert.ok(loc, "Redirect must include Location header");
  const u = new URL(loc, ORIGIN);
  assert.equal(u.pathname, "/");
  const shareId = u.searchParams.get("shared");
  assert.ok(shareId && /^[a-z0-9-]{8,64}$/i.test(shareId), `Unexpected shareId: ${shareId}`);
  return { shareId, location: loc };
}

async function claim(harness, shareId, part = "meta") {
  const req = new Request(`${ORIGIN}/__betag_share_claim__?id=${encodeURIComponent(shareId)}&part=${encodeURIComponent(part)}`);
  const out = await harness.dispatchFetch(req);
  assert.equal(out.intercepted, true);
  return out.response;
}

let passed = 0;
async function test(name, fn) {
  await fn();
  passed += 1;
  console.log(`  [PASS] ${name}`);
}

console.log("Running BetaG Service Worker Web Share Target Stress Suite...");

await test("1. Multilingual SMS text share + Zero-PII redirect URL + strict single-use", async () => {
  const h = createSwHarness();
  const sms = "08 Nov 2026: जीवन प्रमाण ID JP2026-4491 generated. Aadhaar 1234 5678 9012 OTP: 654321";
  const { intercepted, response } = await h.dispatchFetch(makeShareRequest({ text: sms }));
  assert.equal(intercepted, true);
  assert.equal(h.getNetworkCalls(), 0, "Share handoff must never touch the network");

  const { shareId, location } = extractShareId(response);
  // Strict zero-PII URL check
  assert.ok(!location.includes("1234"), "Aadhaar must never appear in redirect URL");
  assert.ok(!location.includes("654321"), "OTP must never appear in redirect URL");
  assert.ok(!location.includes("JP2026"), "Pramaan ID must never appear in redirect URL");

  const metaRes = await claim(h, shareId, "meta");
  assert.equal(metaRes.status, 200);
  assert.match(metaRes.headers.get("cache-control") || "", /no-store/);
  const meta = await metaRes.json();
  assert.equal(meta.found, true);
  assert.equal(meta.text, sms);
  assert.equal(meta.hasImage, false);
  assert.equal(meta.error, null);

  // Single-use guarantee: second claim must 404
  const replayRes = await claim(h, shareId, "meta");
  assert.equal(replayRes.status, 404);
});

await test("2. Title + Text + URL smart deduplication", async () => {
  const h = createSwHarness();

  // Case A: URL already inside text & text starts with title
  const r1 = await h.dispatchFetch(
    makeShareRequest({
      title: "URGENT Pension Alert",
      text: "URGENT Pension Alert: Visit http://bit.ly/dlc-fix-now immediately!",
      url: "http://bit.ly/dlc-fix-now",
    })
  );
  const { shareId: id1 } = extractShareId(r1.response);
  const m1 = await (await claim(h, id1, "meta")).json();
  assert.equal(m1.text, "URGENT Pension Alert: Visit http://bit.ly/dlc-fix-now immediately!");

  // Case B: All three distinct
  const r2 = await h.dispatchFetch(
    makeShareRequest({
      title: "SBI Pension SMS",
      text: "12 Nov 2025: DLC JP2025-8812 accepted.",
      url: "https://jeevanpramaan.gov.in",
    })
  );
  const { shareId: id2 } = extractShareId(r2.response);
  const m2 = await (await claim(h, id2, "meta")).json();
  assert.equal(m2.text, "SBI Pension SMS\n12 Nov 2025: DLC JP2025-8812 accepted.\nhttps://jeevanpramaan.gov.in");
});

await test("3. Valid PNG, OEM blank-MIME JPEG, and WebP shares + filename sanitization", async () => {
  const h = createSwHarness();

  const cases = [
    { file: new File([PNG_BYTES], "../../evil/meera_sms.png", { type: "image/png" }), expectMime: "image/png", expectName: "meera_sms.png", expectBytes: PNG_BYTES },
    { file: new File([JPEG_BYTES], "IMG_20261108.jpg", { type: "" }), expectMime: "image/jpeg", expectName: "IMG_20261108.jpg", expectBytes: JPEG_BYTES },
    { file: new File([WEBP_BYTES], "Screenshot.webp", { type: "application/octet-stream" }), expectMime: "image/webp", expectName: "Screenshot.webp", expectBytes: WEBP_BYTES },
  ];

  for (const c of cases) {
    const r = await h.dispatchFetch(makeShareRequest({ text: "Check screenshot", files: [c.file] }));
    const { shareId } = extractShareId(r.response);
    const meta = await (await claim(h, shareId, "meta")).json();
    assert.equal(meta.hasImage, true);
    assert.equal(meta.imageType, c.expectMime);
    assert.equal(meta.imageName, c.expectName);
    assert.equal(meta.error, null);

    const fileRes = await claim(h, shareId, "file");
    assert.equal(fileRes.status, 200);
    assert.equal(fileRes.headers.get("content-type"), c.expectMime);
    const got = new Uint8Array(await fileRes.arrayBuffer());
    assert.deepEqual(got, c.expectBytes);

    // File must also be single-use
    assert.equal((await claim(h, shareId, "file")).status, 404);
  }
});

await test("4. Spoofed malicious files (APK/HTML/SVG renamed to image, 0-byte) rejected via magic bytes", async () => {
  const h = createSwHarness();
  const spoofedFiles = [
    new File([Uint8Array.from([0x50, 0x4b, 0x03, 0x04, 0x14, 0x00, 0x00, 0x00, 0x08, 0x00, 0x00, 0x00])], "UpdateDLC.png", { type: "image/png" }),
    new File(["<html><script>alert(1)</script></html>"], "phish.jpg", { type: "image/jpeg" }),
    new File(['<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"></svg>'], "xss.webp", { type: "image/webp" }),
    new File([], "empty.png", { type: "image/png" }),
  ];

  for (const bad of spoofedFiles) {
    const r = await h.dispatchFetch(makeShareRequest({ text: "Kya yeh sahi hai?", files: [bad] }));
    const { shareId } = extractShareId(r.response);
    const meta = await (await claim(h, shareId, "meta")).json();
    assert.equal(meta.hasImage, false, `Spoofed file ${bad.name} must be rejected`);
    assert.equal(meta.error, "invalid_image_type");
    assert.equal(meta.text, "Kya yeh sahi hai?", "Valid text must survive invalid file rejection");
    assert.equal((await claim(h, shareId, "file")).status, 404);
  }
});

await test("5. Oversized image (>8 MB) rejected cleanly while preserving shared SMS text", async () => {
  const h = createSwHarness();
  const huge = new Uint8Array(8 * 1024 * 1024 + 16);
  huge.set(PNG_BYTES.slice(0, 8), 0);
  const hugeFile = new File([huge], "huge.png", { type: "image/png" });

  const r = await h.dispatchFetch(makeShareRequest({ text: "08 Nov 2026: Pramaan ID JP2026-1111 generated.", files: [hugeFile] }));
  const { shareId } = extractShareId(r.response);
  const meta = await (await claim(h, shareId, "meta")).json();
  assert.equal(meta.hasImage, false);
  assert.equal(meta.error, "image_too_large");
  assert.equal(meta.text, "08 Nov 2026: Pramaan ID JP2026-1111 generated.");
});

await test("6. Oversized text (20,000 chars) + control chars sanitized & bounded to 4,000 chars", async () => {
  const h = createSwHarness();
  const noisy = "A\u0000B\u0007C" + "x".repeat(20_000);
  const r = await h.dispatchFetch(makeShareRequest({ text: noisy }));
  const { shareId } = extractShareId(r.response);
  const meta = await (await claim(h, shareId, "meta")).json();
  assert.equal(meta.truncated, true);
  assert.equal(meta.text.length, 4000);
  assert.ok(!meta.text.includes("\u0000") && !meta.text.includes("\u0007"));
  assert.ok(meta.text.startsWith("ABC"));
});

await test("7. Multi-file share keeps first valid PNG & invalid+valid recovers cleanly", async () => {
  const h = createSwHarness();

  // 3 valid PNGs
  const f1 = new File([PNG_BYTES], "one.png", { type: "image/png" });
  const f2 = new File([PNG_BYTES], "two.png", { type: "image/png" });
  const f3 = new File([PNG_BYTES], "three.png", { type: "image/png" });
  const r1 = await h.dispatchFetch(makeShareRequest({ files: [f1, f2, f3] }));
  const { shareId: id1 } = extractShareId(r1.response);
  const m1 = await (await claim(h, id1, "meta")).json();
  assert.equal(m1.hasImage, true);
  assert.equal(m1.imageName, "one.png");
  assert.equal(m1.skippedExtraImages, 2);
  assert.equal(m1.error, null);
  assert.equal((await claim(h, id1, "file")).status, 200);

  // Bad APK first, valid PNG second -> valid PNG accepted with error=null
  const bad = new File(["not-a-png"], "bad.apk", { type: "application/vnd.android.package-archive" });
  const r2 = await h.dispatchFetch(makeShareRequest({ files: [bad, f2] }));
  const { shareId: id2 } = extractShareId(r2.response);
  const m2 = await (await claim(h, id2, "meta")).json();
  assert.equal(m2.hasImage, true);
  assert.equal(m2.imageName, "two.png");
  assert.equal(m2.error, null);
  assert.equal((await claim(h, id2, "file")).status, 200);
});

await test("8. Empty share & corrupted non-multipart POST handled without crashing", async () => {
  const h = createSwHarness();

  const rEmpty = await h.dispatchFetch(makeShareRequest({}));
  const { shareId } = extractShareId(rEmpty.response);
  const mEmpty = await (await claim(h, shareId, "meta")).json();
  assert.equal(mEmpty.error, "share_empty");
  assert.equal(mEmpty.hasImage, false);

  const malformedReq = new Request(`${ORIGIN}/share-target`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{not-multipart}",
  });
  const rBad = await h.dispatchFetch(malformedReq);
  assert.equal(rBad.intercepted, true);
  assert.equal(rBad.response.status, 303);
  assert.equal(rBad.response.headers.get("location"), `${ORIGIN}/?share_error=malformed`);
});

await test("9. TTL expiration (>120s) rejects & purges stale shares", async () => {
  const h = createSwHarness();
  const f = new File([PNG_BYTES], "old.png", { type: "image/png" });
  const r = await h.dispatchFetch(makeShareRequest({ text: "Old SMS", files: [f] }));
  const { shareId } = extractShareId(r.response);

  h.advanceMs(125_000);
  const expiredRes = await claim(h, shareId, "meta");
  assert.equal(expiredRes.status, 404);
  const body = await expiredRes.json();
  assert.equal(body.expired, true);

  // Associated file must also be purged
  assert.equal((await claim(h, shareId, "file")).status, 404);
});

await test("10. Path traversal & malicious claim IDs blocked with 404", async () => {
  const h = createSwHarness();
  const badIds = ["../../etc/passwd", "<script>alert(1)</script>", "abc", "", "a".repeat(100), "valid-id-12345/../../foo"];
  for (const id of badIds) {
    const res = await claim(h, id, "meta");
    assert.equal(res.status, 404);
  }
  const badPart = await claim(h, "12345678-1234-1234-1234-1234567890ab", "shell");
  assert.equal(badPart.status, 404);
});

await test("11. Burst Stress Test: 100 rapid shares keep ephemeral cache strictly bounded (<= 5)", async () => {
  const h = createSwHarness();
  const ids = [];
  for (let i = 0; i < 100; i += 1) {
    h.advanceMs(5);
    const files = i % 2 === 0 ? [new File([PNG_BYTES], `burst_${i}.png`, { type: "image/png" })] : [];
    const r = await h.dispatchFetch(makeShareRequest({ text: `Burst SMS #${i}`, files }));
    const { shareId } = extractShareId(r.response);
    ids.push({ i, shareId, hasFile: files.length > 0 });
  }

  const shareBucket = h.mockCaches.buckets.get("betag-share-handoff-v1");
  assert.ok(shareBucket, "Ephemeral share cache bucket should exist");
  const storedKeys = await shareBucket.keys();
  const metaKeys = storedKeys.filter((k) => new URL(k.url).pathname.startsWith("/__betag_share_meta__/"));
  const fileKeys = storedKeys.filter((k) => new URL(k.url).pathname.startsWith("/__betag_share_file__/"));
  assert.ok(metaKeys.length <= 5, `Expected <=5 meta keys, got ${metaKeys.length}`);
  assert.ok(fileKeys.length <= 5, `Expected <=5 file keys, got ${fileKeys.length}`);

  // Oldest share (#0) must have been evicted
  assert.equal((await claim(h, ids[0].shareId, "meta")).status, 404);

  // Latest 5 shares (#95..#99) must all be cleanly claimable and leave bucket empty afterwards!
  for (const item of ids.slice(-5)) {
    const mRes = await claim(h, item.shareId, "meta");
    assert.equal(mRes.status, 200);
    const m = await mRes.json();
    assert.equal(m.text, `Burst SMS #${item.i}`);
    if (item.hasFile) {
      const fRes = await claim(h, item.shareId, "file");
      assert.equal(fRes.status, 200);
      assert.deepEqual(new Uint8Array(await fRes.arrayBuffer()), PNG_BYTES);
    }
  }
  assert.equal((await shareBucket.keys()).length, 0, "Share bucket must be 100% empty after claiming");
});

await test("12. QuotaExceededError cache fallback -> bounded in-memory handoff works seamlessly", async () => {
  const h = createSwHarness({ failCache: true });
  const ids = [];
  for (let i = 0; i < 12; i += 1) {
    const r = await h.dispatchFetch(
      makeShareRequest({
        text: `Memory fallback #${i}`,
        files: [new File([JPEG_BYTES], `mem_${i}.jpg`, { type: "image/jpeg" })],
      })
    );
    ids.push(extractShareId(r.response).shareId);
  }
  // Oldest evicted from memory store (cap = 5)
  assert.equal((await claim(h, ids[0], "meta")).status, 404);

  // Latest claimable once with exact JPEG bytes
  const lastId = ids[ids.length - 1];
  const m = await (await claim(h, lastId, "meta")).json();
  assert.equal(m.text, "Memory fallback #11");
  assert.equal(m.imageType, "image/jpeg");
  const fRes = await claim(h, lastId, "file");
  assert.equal(fRes.status, 200);
  assert.deepEqual(new Uint8Array(await fRes.arrayBuffer()), JPEG_BYTES);
  assert.equal((await claim(h, lastId, "file")).status, 404);
});

await test("13. Strict /api/* isolation & SW activate purges legacy/handoff caches", async () => {
  const h = createSwHarness();
  const apiChat = await h.dispatchFetch(new Request(`${ORIGIN}/api/chat`, { method: "POST", body: "x" }));
  assert.equal(apiChat.intercepted, false, "POST /api/chat must NEVER be intercepted by SW");
  const apiHealth = await h.dispatchFetch(new Request(`${ORIGIN}/api/health`, { method: "GET" }));
  assert.equal(apiHealth.intercepted, false, "GET /api/health must NEVER be intercepted by SW");

  // Seed legacy & handoff caches and trigger activate
  await h.mockCaches.open("betag-shell-v1");
  await h.mockCaches.open("betag-share-handoff-v1");
  await h.dispatchLifecycle("install");
  await h.dispatchLifecycle("activate");

  const remaining = await h.mockCaches.keys();
  assert.deepEqual(remaining, ["betag-shell-v2"]);
});

console.log(`\nALL ${passed} SERVICE WORKER SHARE TARGET STRESS TESTS PASSED!`);
