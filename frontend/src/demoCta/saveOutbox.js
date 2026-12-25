/**
 * Pending-save outbox: failed Demo + CTA saves that created no server row.
 *
 * A 413 (or any save failure) leaves the export bytes in the editor but no
 * History row, so History would silently miss the clip. The save path records
 * the failure here — metadata in localStorage (survives navigation) plus the
 * bytes in a same-tab memory map (blobs cannot live in localStorage) — and
 * GenerationHistory reads it back as a retry/download repair card.
 *
 * Copy policy stays single-owned: entries carry the message the save path
 * already showed (via getErrorMessage), and History renders its own
 * historyActionError wording around them. This module stores and retries;
 * it never invents user-facing sentences.
 */

const STORAGE_PREFIX = "hookforge.demo-cta-pending-saves.v2:";
const MAX_ENTRIES = 10;
export const PENDING_SAVES_CHANGED = "hookforge:pending-saves-changed";

// The old, shared key is intentionally never read. Its entries have no
// trustworthy owner (including in local development).
const keyFor = (owner) => typeof owner === "string" && owner ? `${STORAGE_PREFIX}${encodeURIComponent(owner)}` : null;

// Same-tab only: blobs cannot be serialized to localStorage, so the bytes
// live here while the tab does. Entries whose blob is gone (reload,
// another tab) still render — with a re-export step instead of Download.
const blobById = new Map();
const exportIds = new WeakMap();
const saveFlights = new Map();

function notify() {
  try {
    window.dispatchEvent(new CustomEvent(PENDING_SAVES_CHANGED));
  } catch {
    // Non-browser (tests without jsdom globals): readers just poll on mount.
  }
}

function readStored(owner) {
  const key = keyFor(owner);
  if (!key) return [];
  try {
    const raw = localStorage.getItem(key);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((entry) => entry?.owner === owner) : [];
  } catch {
    return [];
  }
}

function writeStored(owner, entries) {
  const key = keyFor(owner);
  if (!key) return;
  try {
    localStorage.setItem(key, JSON.stringify(entries.slice(0, MAX_ENTRIES)));
  } catch {
    // Storage full or unavailable: the in-memory bytes still serve this tab.
  }
  notify();
}

function newEntryId() {
  try {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
      return crypto.randomUUID();
    }
  } catch {
    // Fall through to the Math.random fallback below.
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

// A new encode gets a new id, even when the source and filename match.
export function exportIdFor({ owner, generationId, filename, blob }) {
  const destination = JSON.stringify([owner, generationId || null, filename]);
  let ids = exportIds.get(blob);
  if (!ids) {
    ids = new Map();
    exportIds.set(blob, ids);
  }
  if (!ids.has(destination)) ids.set(destination, newEntryId());
  return ids.get(destination);
}

export function runExportSave(id, save) {
  if (saveFlights.has(id)) return saveFlights.get(id);
  const flight = Promise.resolve().then(save).finally(() => saveFlights.delete(id));
  saveFlights.set(id, flight);
  return flight;
}

/**
 * Record a save that failed before any server row existed. Returns the entry.
 */
export function recordFailedSave({ owner, generationId = null, filename = "demo-cta.mp4", size = 0, mime = "video/mp4", message = "", blob = null }) {
  if (!keyFor(owner)) return null;
  const entry = {
    id: blob ? exportIdFor({ owner, generationId, filename, blob }) : newEntryId(),
    owner,
    generationId,
    filename,
    size,
    mime,
    message,
    at: new Date().toISOString(),
  };
  if (blob) blobById.set(entry.id, { owner, blob });
  const next = [entry, ...readStored(owner).filter((pending) => pending.id !== entry.id)].slice(0, MAX_ENTRIES);
  const kept = new Set(next.map((e) => e.id));
  for (const [id, bytes] of blobById) {
    if (bytes.owner === owner && !kept.has(id)) blobById.delete(id);
  }
  // Also cap total tab memory across account switches.
  while (blobById.size > MAX_ENTRIES) blobById.delete(blobById.keys().next().value);
  writeStored(owner, next);
  return entry;
}

/** Newest-first metadata for every still-pending failed save. */
export function listPendingSaves(owner) {
  return readStored(owner);
}

/** The failed-save bytes for this tab, or null (reload, another tab, evicted). */
export function getPendingBlob(id, owner) {
  const bytes = blobById.get(id);
  return bytes?.owner === owner ? bytes?.blob || null : null;
}

/** Drop one entry (after a successful retry, a dismissal, or a re-export). */
export function clearPendingSave(id, owner) {
  const entries = readStored(owner);
  if (!entries.some((e) => e.id === id)) return;
  if (blobById.get(id)?.owner === owner) blobById.delete(id);
  writeStored(owner, entries.filter((e) => e.id !== id));
}

/** Drop only retries of these exact bytes, never other edits sharing a filename. */
export function clearPendingSavesFor({ owner, generationId = null, filename = "", blob = null } = {}) {
  if (!keyFor(owner) || !blob) return;
  const entries = readStored(owner);
  const remaining = entries.filter(
    (e) => !(e.filename === filename && (e.generationId || null) === (generationId || null) && getPendingBlob(e.id, owner) === blob)
  );
  if (remaining.length !== entries.length) {
    const kept = new Set(remaining.map((e) => e.id));
    for (const e of entries) {
      if (!kept.has(e.id) && blobById.get(e.id)?.owner === owner) blobById.delete(e.id);
    }
    writeStored(owner, remaining);
  }
}

/**
 * Retry one pending save through the real save function
 * (`api.saveDemoCtaExport`). Resolves to the saved row and clears the entry;
 * rejects with the save error and refreshes the entry's message and time.
 */
export async function retryPendingSave(id, saveFn, owner) {
  const entry = readStored(owner).find((e) => e.id === id);
  if (!entry) throw new Error("That pending export is no longer listed. Re-export it from the editor.");
  const blob = getPendingBlob(id, owner);
  if (!blob) throw new Error("The file bytes are gone (the tab reloaded). Re-export it from the editor.");
  try {
    const row = await runExportSave(id, () => saveFn(entry.generationId || null, blob, entry.filename, id));
    clearPendingSave(id, owner);
    return row;
  } catch (err) {
    const message = err?.response?.data?.detail || err?.message || "The retry failed. Try again.";
    writeStored(owner, readStored(owner).map((e) => (e.id === id ? { ...e, message, at: new Date().toISOString() } : e)));
    throw err;
  }
}

/** Test seam: forget everything, including in-memory bytes. */
export function __resetPendingSavesForTests() {
  blobById.clear();
  try {
    for (const key of Object.keys(localStorage)) {
      if (key.startsWith(STORAGE_PREFIX) || key === "hookforge.demo-cta-pending-saves") localStorage.removeItem(key);
    }
  } catch {
    // Ignore: no storage in this environment.
  }
}
