/** Browser-local editing documents. IndexedDB preserves uploaded bytes, not expiring blob URLs. */
const DATABASE = "hookforge-demo-cta-drafts";
const STORE = "drafts";

// A draft is a whole-document snapshot, so two tabs holding the same
// draft hold two copies of one document. Each record carries a
// revision, and a write names the revision it was based on: writeDraft
// compares that baseline against the stored revision inside the write
// transaction itself, and a stale tab's write is refused with a
// DraftConflictError instead of silently erasing a save another tab
// already confirmed. The refused tab keeps its own copy on screen and
// is told to reload; the confirmed save is never overwritten. Records
// written before revisions existed count as revision 0.
const revisionOf = (record) => (record && typeof record.rev === "number" ? record.rev : 0);

export function draftConflictError() {
  const error = new Error("This draft was changed in another tab.");
  error.name = "DraftConflictError";
  return error;
}

function openDatabase() {
  return new Promise((resolve, reject) => {
    if (!window.indexedDB) return reject(new Error("Browser draft storage is unavailable."));
    const request = window.indexedDB.open(DATABASE, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onerror = () => reject(request.error);
    request.onblocked = () => reject(new Error("Close other HookForge tabs to enable draft storage."));
    request.onsuccess = () => resolve(request.result);
  });
}

async function readRecord(key) {
  const db = await openDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, "readonly");
      const request = tx.objectStore(STORE).get(key);
      tx.oncomplete = () => resolve(request.result);
      tx.onerror = () => reject(tx.error || request.error);
      tx.onabort = () => reject(tx.error || new Error("Draft storage was interrupted."));
    });
  } finally { db.close(); }
}

export async function readDraftRecord(key) {
  const stored = await readRecord(key);
  if (!stored) return null;
  if (stored.version !== 1 || !stored.edit || typeof stored.edit !== "object") {
    throw new Error("This draft cannot be opened by this version of HookForge.");
  }
  return { edit: stored.edit, rev: revisionOf(stored) };
}

export async function readDraft(key) {
  const record = await readDraftRecord(key);
  return record ? record.edit : null;
}

/** The stored revision alone, whatever shape the record is in. A caller
 * that deliberately does not restore the document (the standalone route
 * starts blank) still needs the baseline its first save is measured
 * against, or that save could overwrite a draft it never read. */
export async function readDraftRev(key) {
  return revisionOf(await readRecord(key));
}

export async function writeDraft(key, edit, baseRev) {
  const base = typeof baseRev === "number" ? baseRev : 0;
  const db = await openDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      const store = tx.objectStore(STORE);
      let settled = false;
      const request = store.get(key);
      request.onsuccess = () => {
        if (revisionOf(request.result) !== base) {
          settled = true;
          tx.abort();
          reject(draftConflictError());
          return;
        }
        store.put({ version: 1, rev: base + 1, savedAt: Date.now(), edit }, key);
        tx.oncomplete = () => { settled = true; resolve(base + 1); };
      };
      request.onerror = () => { if (!settled) { settled = true; reject(request.error); } };
      tx.onerror = () => { if (!settled) { settled = true; reject(tx.error || new Error("Draft storage was interrupted.")); } };
      tx.onabort = () => { if (!settled) { settled = true; reject(tx.error || new Error("Draft storage was interrupted.")); } };
    });
  } finally { db.close(); }
}
