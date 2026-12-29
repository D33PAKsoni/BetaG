/* BetaG (बेटा जी) Privacy-Safe Service Worker
 *
 * Strict Privacy Rules:
 * - NEVER intercepts or caches /api/* requests (no chat turns, photos, voice notes, TTS audio, or PII).
 * - Caches ONLY static app-shell assets so elders can open BetaG from their phone home screen
 *   instantly like a native app, even on spotty mobile networks.
 * - Handles Web Share Target (POST /share-target) 100% locally on-device using a short-TTL,
 *   single-use, bounded ephemeral handoff store that deletes immediately on claim and never
 *   puts shared text or PII in the redirect URL.
 */

const CACHE_NAME = "betag-shell-v2";
const SHARE_CACHE_NAME = "betag-share-handoff-v1";
const SHARE_CLAIM_PATH = "/__betag_share_claim__";
const SHARE_META_PREFIX = "/__betag_share_meta__/";
const SHARE_FILE_PREFIX = "/__betag_share_file__/";

const SHARE_TTL_MS = 120 * 1000; // 2 minutes max ephemeral lifetime
const MAX_PENDING_SHARES = 5;
const MAX_SHARED_TEXT_CHARS = 4000;
const MAX_SHARE_IMAGE_BYTES = 8 * 1024 * 1024;
const VALID_SHARE_ID_RE = /^[a-z0-9-]{8,64}$/i;

const memoryShareStore = new Map();

const APP_SHELL_URLS = [
  "/",
  "/manifest.webmanifest",
  "/static/styles.css",
  "/static/app.js",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
  "/static/icons/icon-maskable-512.png",
  "/static/icons/apple-touch-icon.png",
  "/static/icons/favicon-32.png",
  "/static/demo_samples/meera_mixed_history.png",
  "/static/demo_samples/sparsh_rejection.png",
  "/static/demo_samples/pension_scam_warning.png",
];

function generateShareId() {
  if (self.crypto && typeof self.crypto.randomUUID === "function") {
    return self.crypto.randomUUID();
  }
  if (self.crypto && typeof self.crypto.getRandomValues === "function") {
    const bytes = new Uint8Array(16);
    self.crypto.getRandomValues(bytes);
    return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  }
  return `sh-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

function cleanTextField(val) {
  if (typeof val !== "string") return "";
  // Strip NUL and C0 control chars except tab/newline/CR
  return val.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, "").trim();
}

function composeSharedText(titleRaw, textRaw, urlRaw) {
  const title = cleanTextField(titleRaw);
  const text = cleanTextField(textRaw);
  const url = cleanTextField(urlRaw);

  const parts = [];
  if (title) {
    const textStartsWithTitle = text && text.toLowerCase().startsWith(title.toLowerCase());
    if (!textStartsWithTitle) parts.push(title);
  }
  if (text) {
    parts.push(text);
  }
  if (url) {
    const combinedSoFar = parts.join("\n").toLowerCase();
    if (!combinedSoFar.includes(url.toLowerCase())) {
      parts.push(url);
    }
  }

  const joined = parts.join("\n").trim();
  if (joined.length > MAX_SHARED_TEXT_CHARS) {
    return { text: joined.slice(0, MAX_SHARED_TEXT_CHARS), truncated: true };
  }
  return { text: joined, truncated: false };
}

function detectImageMimeFromBytes(bytes) {
  if (!bytes || bytes.length < 3) return null;
  // PNG: 89 50 4E 47 0D 0A 1A 0A
  if (
    bytes.length >= 8 &&
    bytes[0] === 0x89 &&
    bytes[1] === 0x50 &&
    bytes[2] === 0x4e &&
    bytes[3] === 0x47 &&
    bytes[4] === 0x0d &&
    bytes[5] === 0x0a &&
    bytes[6] === 0x1a &&
    bytes[7] === 0x0a
  ) {
    return "image/png";
  }
  // JPEG: FF D8 FF
  if (bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) {
    return "image/jpeg";
  }
  // WebP: RIFF....WEBP
  if (
    bytes.length >= 12 &&
    bytes[0] === 0x52 &&
    bytes[1] === 0x49 &&
    bytes[2] === 0x46 &&
    bytes[3] === 0x46 &&
    bytes[8] === 0x57 &&
    bytes[9] === 0x45 &&
    bytes[10] === 0x42 &&
    bytes[11] === 0x50
  ) {
    return "image/webp";
  }
  return null;
}

function sanitizeImageFilename(rawName, mimeType) {
  const extByMime = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
  };
  const fallback = `shared-screenshot.${extByMime[mimeType] || "png"}`;
  if (typeof rawName !== "string" || !rawName.trim()) return fallback;
  const base = rawName.split(/[\\/]/).pop() || "";
  const cleaned = base
    .replace(/[\u0000-\u001F\u007F"<>|:*?]/g, "")
    .trim()
    .slice(0, 80);
  return cleaned || fallback;
}

function jsonNoStore(payload, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store, no-cache, must-revalidate",
    },
  });
}

function pruneMemoryShares(now) {
  for (const [id, entry] of memoryShareStore.entries()) {
    if (!entry || now - entry.createdAt > SHARE_TTL_MS) {
      memoryShareStore.delete(id);
    }
  }
  while (memoryShareStore.size > MAX_PENDING_SHARES) {
    const oldestKey = memoryShareStore.keys().next().value;
    if (oldestKey === undefined) break;
    memoryShareStore.delete(oldestKey);
  }
}

async function pruneShareCache(now) {
  pruneMemoryShares(now);
  if (typeof caches === "undefined") return;
  try {
    const cache = await caches.open(SHARE_CACHE_NAME);
    const keys = await cache.keys();
    const metaEntries = [];

    for (const req of keys) {
      const u = new URL(req.url);
      if (!u.pathname.startsWith(SHARE_META_PREFIX)) continue;
      const id = u.pathname.slice(SHARE_META_PREFIX.length);
      const res = await cache.match(req);
      let createdAt = 0;
      if (res) {
        try {
          const data = await res.clone().json();
          createdAt = Number(data && data.createdAt) || 0;
        } catch {
          createdAt = 0;
        }
      }
      if (!createdAt || now - createdAt > SHARE_TTL_MS) {
        await cache.delete(req);
        await cache.delete(new Request(`${self.location.origin}${SHARE_FILE_PREFIX}${id}`));
      } else {
        metaEntries.push({ id, createdAt, req });
      }
    }

    // Enforce strict upper bound so burst shares cannot exhaust storage
    if (metaEntries.length > MAX_PENDING_SHARES) {
      metaEntries.sort((a, b) => a.createdAt - b.createdAt);
      const excess = metaEntries.length - MAX_PENDING_SHARES;
      for (let i = 0; i < excess; i += 1) {
        const drop = metaEntries[i];
        await cache.delete(drop.req);
        await cache.delete(new Request(`${self.location.origin}${SHARE_FILE_PREFIX}${drop.id}`));
      }
    }

    // Clean up orphaned file entries that have no matching meta entry
    const validIds = new Set(metaEntries.slice(-MAX_PENDING_SHARES).map((e) => e.id));
    for (const req of keys) {
      const u = new URL(req.url);
      if (u.pathname.startsWith(SHARE_FILE_PREFIX)) {
        const id = u.pathname.slice(SHARE_FILE_PREFIX.length);
        if (!validIds.has(id)) {
          await cache.delete(req);
        }
      }
    }
  } catch {
    // Best-effort cleanup
  }
}

async function storePendingShare(shareId, meta, imageBlob) {
  const now = Date.now();

  let storedInCache = false;
  if (typeof caches !== "undefined") {
    try {
      const cache = await caches.open(SHARE_CACHE_NAME);
      const metaReq = new Request(`${self.location.origin}${SHARE_META_PREFIX}${shareId}`);
      await cache.put(metaReq, jsonNoStore(meta, 200));

      if (imageBlob) {
        const fileReq = new Request(`${self.location.origin}${SHARE_FILE_PREFIX}${shareId}`);
        const fileRes = new Response(imageBlob, {
          status: 200,
          headers: {
            "Content-Type": meta.imageType,
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "X-Share-Created-At": String(meta.createdAt),
          },
        });
        await cache.put(fileReq, fileRes);
      }
      storedInCache = true;
    } catch {
      storedInCache = false;
    }
  }

  if (!storedInCache) {
    memoryShareStore.set(shareId, {
      createdAt: meta.createdAt,
      meta,
      imageBlob: imageBlob || null,
      imageType: meta.imageType || null,
    });
  }

  await pruneShareCache(now);
}

async function handleShareTargetPost(request) {
  try {
    const formData = await request.formData();
    const { text, truncated } = composeSharedText(
      formData.get("title"),
      formData.get("text"),
      formData.get("url")
    );

    const candidateFiles = formData.getAll("image");
    let acceptedBlob = null;
    let imageName = null;
    let imageType = null;
    let imageSize = 0;
    let skippedExtraImages = 0;
    let errorCode = null;

    for (const entry of candidateFiles) {
      if (!entry || typeof entry === "string" || typeof entry.size !== "number") continue;
      if (acceptedBlob) {
        skippedExtraImages += 1;
        continue;
      }
      if (entry.size <= 0) {
        if (!errorCode) errorCode = "invalid_image_type";
        continue;
      }
      if (entry.size > MAX_SHARE_IMAGE_BYTES) {
        errorCode = "image_too_large";
        continue;
      }

      // Inspect magic bytes (first 12 bytes) to defeat spoofed extensions/MIME types
      // while gracefully supporting OEM gallery shares that omit file.type.
      const headerBuf = await entry.slice(0, 12).arrayBuffer();
      const detectedMime = detectImageMimeFromBytes(new Uint8Array(headerBuf));
      if (!detectedMime) {
        if (!errorCode) errorCode = "invalid_image_type";
        continue;
      }

      acceptedBlob = new Blob([await entry.arrayBuffer()], { type: detectedMime });
      imageType = detectedMime;
      imageName = sanitizeImageFilename(entry.name, detectedMime);
      imageSize = acceptedBlob.size;
      errorCode = null;
    }

    if (!text && !acceptedBlob && !errorCode) {
      errorCode = "share_empty";
    }

    const shareId = generateShareId();
    const meta = {
      found: true,
      createdAt: Date.now(),
      text,
      truncated,
      hasImage: Boolean(acceptedBlob),
      imageName,
      imageType,
      imageSize,
      skippedExtraImages,
      error: errorCode,
    };

    await storePendingShare(shareId, meta, acceptedBlob);
    const redirectUrl = new URL(`/?shared=${encodeURIComponent(shareId)}`, self.location.origin).toString();
    return Response.redirect(redirectUrl, 303);
  } catch {
    const errUrl = new URL("/?share_error=malformed", self.location.origin).toString();
    return Response.redirect(errUrl, 303);
  }
}

async function handleShareClaim(url) {
  const shareId = (url.searchParams.get("id") || "").trim();
  const part = (url.searchParams.get("part") || "meta").trim();

  if (!VALID_SHARE_ID_RE.test(shareId) || (part !== "meta" && part !== "file")) {
    return jsonNoStore({ found: false }, 404);
  }

  const now = Date.now();

  // Check in-memory fallback first
  if (memoryShareStore.has(shareId)) {
    const entry = memoryShareStore.get(shareId);
    if (!entry || now - entry.createdAt > SHARE_TTL_MS) {
      memoryShareStore.delete(shareId);
      return jsonNoStore({ found: false, expired: true }, 404);
    }
    if (part === "meta") {
      const metaCopy = entry.meta;
      entry.meta = null;
      if (!metaCopy || !metaCopy.hasImage || !entry.imageBlob) {
        memoryShareStore.delete(shareId);
      }
      if (!metaCopy) return jsonNoStore({ found: false }, 404);
      return jsonNoStore(metaCopy, 200);
    }
    const blob = entry.imageBlob;
    const mime = entry.imageType || (blob && blob.type) || "image/png";
    memoryShareStore.delete(shareId);
    if (!blob) return jsonNoStore({ found: false }, 404);
    return new Response(blob, {
      status: 200,
      headers: {
        "Content-Type": mime,
        "Cache-Control": "no-store, no-cache, must-revalidate",
      },
    });
  }

  if (typeof caches === "undefined") {
    return jsonNoStore({ found: false }, 404);
  }

  try {
    const cache = await caches.open(SHARE_CACHE_NAME);
    const metaReq = new Request(`${self.location.origin}${SHARE_META_PREFIX}${shareId}`);
    const fileReq = new Request(`${self.location.origin}${SHARE_FILE_PREFIX}${shareId}`);

    if (part === "meta") {
      const res = await cache.match(metaReq);
      if (!res) return jsonNoStore({ found: false }, 404);
      await cache.delete(metaReq);

      const data = await res.json();
      const createdAt = Number(data && data.createdAt) || 0;
      if (!createdAt || now - createdAt > SHARE_TTL_MS) {
        await cache.delete(fileReq);
        return jsonNoStore({ found: false, expired: true }, 404);
      }
      if (!data.hasImage) {
        await cache.delete(fileReq);
      }
      return jsonNoStore(data, 200);
    }

    const fileRes = await cache.match(fileReq);
    if (!fileRes) return jsonNoStore({ found: false }, 404);
    await cache.delete(fileReq);

    const createdAt = Number(fileRes.headers.get("X-Share-Created-At")) || 0;
    if (!createdAt || now - createdAt > SHARE_TTL_MS) {
      return jsonNoStore({ found: false, expired: true }, 404);
    }

    const blob = await fileRes.blob();
    return new Response(blob, {
      status: 200,
      headers: {
        "Content-Type": fileRes.headers.get("Content-Type") || "image/png",
        "Cache-Control": "no-store, no-cache, must-revalidate",
      },
    });
  } catch {
    return jsonNoStore({ found: false }, 404);
  }
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(APP_SHELL_URLS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys.filter((key) => key !== CACHE_NAME).map((oldKey) => caches.delete(oldKey))
        )
      )
      .then(() => {
        memoryShareStore.clear();
        return self.clients.claim();
      })
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Never cache or intercept API endpoints — zero persistence of user messages/PII
  if (url.pathname.startsWith("/api/")) return;

  // Handle Web Share Target POST locally on-device (zero server upload before elder confirms)
  if (request.method === "POST" && url.pathname === "/share-target") {
    event.respondWith(handleShareTargetPost(request));
    return;
  }

  // Single-use local claim endpoint for redirected page to retrieve & purge shared draft
  if (request.method === "GET" && url.pathname === SHARE_CLAIM_PATH) {
    event.respondWith(handleShareClaim(url));
    return;
  }

  if (request.method !== "GET") return;

  // Network-first with cache fallback so updates apply immediately when online,
  // while the app shell still opens cleanly if the elder's connection drops.
  event.respondWith(
    fetch(request)
      .then((networkResponse) => {
        if (networkResponse && networkResponse.status === 200 && networkResponse.type === "basic") {
          const copy = networkResponse.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy)).catch(() => {});
        }
        return networkResponse;
      })
      .catch(async () => {
        const cached = await caches.match(request);
        if (cached) return cached;
        if (request.mode === "navigate") {
          const fallbackShell = await caches.match("/");
          if (fallbackShell) return fallbackShell;
        }
        throw new Error("Offline and not in app-shell cache");
      })
  );
});
