import { readDraft, readDraftRecord, readDraftRev, writeDraft } from "./draftStorage";

/**
 * The two-tab draft loss (the audit's Tab A / Tab B reproduction): a draft
 * is a whole-document snapshot in IndexedDB, so two tabs holding the same
 * draft hold two copies of one document. These tests run the REAL storage
 * module against a fake IndexedDB and prove the revision contract: a
 * write names the revision it was based on, and a write based on a stale
 * revision is refused — it can never silently erase a save another tab
 * already confirmed.
 */

function createFakeIndexedDB() {
  const records = new Map();
  let chain = Promise.resolve();
  const tick = () => new Promise((resolve) => queueMicrotask(resolve));
  const clone = (value) => (value === undefined ? undefined : JSON.parse(JSON.stringify(value)));
  const makeDb = () => ({
    createObjectStore: () => ({}),
    close: () => {},
    transaction: () => {
      const pending = [];
      let started = false;
      const tx = {
        error: null,
        oncomplete: null,
        onerror: null,
        onabort: null,
        aborted: false,
        abort() {
          tx.aborted = true;
          queueMicrotask(() => tx.onabort && tx.onabort());
        },
        objectStore: () => store,
      };
      const store = {
        get(key) {
          const request = { result: undefined, error: null, onsuccess: null, onerror: null };
          pending.push({ request, run: () => { request.result = clone(records.get(key)); } });
          start();
          return request;
        },
        put(value, key) {
          const request = { result: undefined, error: null, onsuccess: null, onerror: null };
          pending.push({
            request,
            run: () => {
              if (!tx.aborted) records.set(key, clone(value));
              request.result = key;
            },
          });
          start();
          return request;
        },
      };
      function start() {
        if (started) return;
        started = true;
        // Transactions run one at a time, in order, like IndexedDB's.
        chain = chain.then(async () => {
          while (pending.length) {
            const op = pending.shift();
            op.run();
            await tick();
            if (op.request.onsuccess) op.request.onsuccess();
            if (tx.aborted) {
              pending.length = 0;
              break;
            }
          }
          if (!tx.aborted) {
            await tick();
            if (tx.oncomplete) tx.oncomplete();
          }
        });
      }
      return tx;
    },
  });
  let created = false;
  return {
    open: () => {
      const request = {
        result: undefined,
        error: null,
        onsuccess: null,
        onerror: null,
        onupgradeneeded: null,
        onblocked: null,
      };
      queueMicrotask(() => {
        request.result = makeDb();
        if (!created) {
          created = true;
          if (request.onupgradeneeded) request.onupgradeneeded();
        }
        if (request.onsuccess) request.onsuccess();
      });
      return request;
    },
    seed: (key, record) => records.set(key, clone(record)),
    stored: (key) => clone(records.get(key)),
  };
}

const KEY = "user-1:gen-1";
let fake;
beforeEach(() => {
  fake = createFakeIndexedDB();
  window.indexedDB = fake;
});
afterEach(() => {
  delete window.indexedDB;
});

test("a draft round-trips and each save raises the revision", async () => {
  expect(await readDraft(KEY)).toBeNull();
  await writeDraft(KEY, { text: "First" }, 0);
  expect(fake.stored(KEY)?.rev).toBe(1);
  await writeDraft(KEY, { text: "Second" }, 1);
  expect(fake.stored(KEY)?.rev).toBe(2);
  const record = await readDraftRecord(KEY);
  expect(record.edit).toEqual({ text: "Second" });
  expect(record.rev).toBe(2);
  expect(await readDraftRev(KEY)).toBe(2);
});

test("a stale tab's write is refused and the confirmed save stands", async () => {
  // Both tabs read the same empty draft (baseline revision 0).
  expect(await readDraft(KEY)).toBeNull();
  // Tab A saves its In trim and the save is confirmed.
  await writeDraft(KEY, { text: "Tab A trim", start: 2 }, 0);
  // Tab B, still holding its stale copy, saves its Out trim against the
  // same baseline. The write must be refused, loudly, and Tab A's
  // confirmed save must still be the stored draft.
  await expect(writeDraft(KEY, { text: "Tab B trim", start: 9 }, 0)).rejects.toMatchObject({
    name: "DraftConflictError",
  });
  expect(fake.stored(KEY)?.edit).toEqual({ text: "Tab A trim", start: 2 });
  expect(fake.stored(KEY)?.rev).toBe(1);
  // After re-reading, Tab B's baseline is current and its save lands.
  const reread = await readDraftRecord(KEY);
  expect(reread.edit).toEqual({ text: "Tab A trim", start: 2 });
  await writeDraft(KEY, { text: "Tab B trim", start: 9 }, reread.rev);
  expect(fake.stored(KEY)?.edit).toEqual({ text: "Tab B trim", start: 9 });
  expect(fake.stored(KEY)?.rev).toBe(2);
});

test("a record written before revisions existed counts as revision 0", async () => {
  fake.seed(KEY, { version: 1, savedAt: 1, edit: { text: "Written before revisions" } });
  expect(await readDraft(KEY)).toEqual({ text: "Written before revisions" });
  expect(await readDraftRev(KEY)).toBe(0);
  await writeDraft(KEY, { text: "Saved again" }, 0);
  expect(fake.stored(KEY)?.rev).toBe(1);
});
