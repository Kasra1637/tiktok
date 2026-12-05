import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { useEditSession } from "./editSession";
import { writeDraft } from "./draftStorage";

// The write behaviour is installed per test on the imported mock
// (this repo's Jest config resets mock implementations before every
// test, so a factory-supplied implementation would not survive).
// The two-session test installs a revision-checking store with the
// real draftStorage contract: a write names its baseline revision,
// and a stale baseline is refused with a DraftConflictError.
jest.mock("./draftStorage", () => ({
  writeDraft: jest.fn(),
}));
jest.mock("../lib/saveSignal", () => ({ signalSaved: jest.fn() }));
import { signalSaved } from "../lib/saveSignal";
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let root, host, session, current, apply;
function Probe() {
  const [edit, setEdit] = React.useState({ text: "Original", start: 0 });
  current = edit;
  apply = setEdit;
  session = useEditSession({ draftKey: "anonymous:standalone", snapshot: edit, restore: setEdit, enabled: true });
  return null;
}
beforeEach(async () => {
  jest.useFakeTimers();
  writeDraft.mockImplementation(async () => {});
  host = document.createElement("div");
  root = createRoot(host);
  await act(async () => root.render(<Probe />));
});
afterEach(async () => {
  await act(async () => root.unmount());
  jest.useRealTimers();
});

test("edits autosave the latest document and undo/redo restore whole edits", async () => {
  await act(async () => apply({ text: "New caption", start: 2 }));
  await act(async () => jest.advanceTimersByTime(600));
  expect(writeDraft).toHaveBeenLastCalledWith("anonymous:standalone", { text: "New caption", start: 2 }, 0);
  expect(session.canUndo).toBe(true);
  await act(async () => session.undo());
  expect(current).toEqual({ text: "Original", start: 0 });
  await act(async () => session.redo());
  expect(current).toEqual({ text: "New caption", start: 2 });
  await act(async () => session.undo());
  await act(async () => apply({ text: "Another direction", start: 0 }));
  expect(session.canRedo).toBe(false);
});

test("continuous typing is one undo step and unmount flushes the latest edit", async () => {
  await act(async () => apply({ text: "N", start: 0 }));
  await act(async () => jest.advanceTimersByTime(100));
  await act(async () => apply({ text: "New", start: 0 }));
  await act(async () => session.undo());
  expect(current.text).toBe("Original");
  await act(async () => apply({ text: "Last keystroke", start: 0 }));
  await act(async () => root.unmount());
  expect(writeDraft).toHaveBeenLastCalledWith("anonymous:standalone", { text: "Last keystroke", start: 0 }, 0);
  root = createRoot(host);
});

test("storage failures are visible and retry saves the current edit", async () => {
  writeDraft.mockRejectedValueOnce(new Error("Quota exceeded"));
  await act(async () => apply({ text: "Keep this", start: 0 }));
  await act(async () => jest.advanceTimersByTime(600));
  expect(session.saveStatus).toMatch(/not saved/i);
  writeDraft.mockClear();
  signalSaved.mockClear();
  await act(async () => session.saveNow());
  // The retry writes the document again; success clears the failure line and
  // leaves the acknowledgement to the chrome's saved check.
  expect(writeDraft).toHaveBeenCalledTimes(1);
  expect(writeDraft).toHaveBeenCalledWith("anonymous:standalone", { text: "Keep this", start: 0 }, 0);
  expect(session.saveStatus).toBe("");
  expect(signalSaved).toHaveBeenCalledTimes(1);
});

// The audit's two-tab loss, as two live editor sessions over one store:
// Tab A saves an edit and the save is confirmed; Tab B, holding its stale
// copy of the same draft, saves its own edit. B's write must be refused
// loudly — it must never silently erase A's confirmed save.
async function mountSession(draftKey) {
  const handle = {};
  const sessionHost = document.createElement("div");
  const sessionRoot = createRoot(sessionHost);
  function SessionProbe() {
    const [edit, setEdit] = React.useState({ text: "Original", start: 0 });
    handle.current = edit;
    handle.apply = setEdit;
    handle.session = useEditSession({ draftKey, snapshot: edit, restore: setEdit, enabled: true });
    return null;
  }
  await act(async () => sessionRoot.render(<SessionProbe />));
  handle.unmount = async () => { await act(async () => sessionRoot.unmount()); };
  return handle;
}

test("a stale tab's save cannot silently erase another tab's confirmed save", async () => {
  const records = new Map();
  writeDraft.mockImplementation(async (key, edit, baseRev) => {
    const base = typeof baseRev === "number" ? baseRev : 0;
    const storedRev = records.get(key)?.rev ?? 0;
    if (storedRev !== base) {
      const error = new Error("This draft was changed in another tab.");
      error.name = "DraftConflictError";
      throw error;
    }
    records.set(key, { rev: base + 1, edit });
    return base + 1;
  });
  const KEY = "user-1:gen-1";
  const tabA = await mountSession(KEY);
  const tabB = await mountSession(KEY);
  // Both tabs loaded the same draft at revision 0 (the editor seeds
  // each session with the revision it read). Tab A edits and saves —
  // through saveNow, the same write the autosave and the unmount
  // flush make — and the save is confirmed.
  await act(async () => tabA.apply({ text: "Tab A trim", start: 2 }));
  await act(async () => { await tabA.session.saveNow(); });
  expect(records.get(KEY)?.edit).toEqual({ text: "Tab A trim", start: 2 });
  expect(tabA.session.saveStatus).toBe("");
  signalSaved.mockClear();
  // Tab B edits its stale copy and saves. The write is refused: the
  // stored draft is still Tab A's, no saved check fires for B, and
  // B's status names the conflict instead of reporting success.
  await act(async () => tabB.apply({ text: "Tab B trim", start: 9 }));
  await act(async () => { await tabB.session.saveNow(); });
  expect(records.get(KEY)?.edit).toEqual({ text: "Tab A trim", start: 2 });
  expect(tabB.session.saveStatus).toMatch(/another tab/i);
  expect(signalSaved).not.toHaveBeenCalled();
  await tabA.unmount();
  await tabB.unmount();
});
