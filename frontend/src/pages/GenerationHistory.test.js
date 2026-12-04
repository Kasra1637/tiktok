import React, { act } from "react";
import { createRoot } from "react-dom/client";

// react-router-dom v7 and lucide-react cannot be resolved by this repo's
// jest version, so the card's visual imports are stubbed: the tests assert
// copy, controls, and outbox behavior, never icon glyphs or navigation.
jest.mock(
  "react-router-dom",
  () => {
    const ReactStub = require("react");
    return {
      Link: ({ to, children, ...rest }) =>
        ReactStub.createElement("a", { href: to, ...rest }, children),
    };
  },
  { virtual: true }
);

jest.mock("lucide-react", () => {
  const ReactStub = require("react");
  const Icon = () => ReactStub.createElement("span", null);
  return {
    AlertTriangle: Icon,
    ChevronRight: Icon,
    Download: Icon,
    RotateCcw: Icon,
  };
});

jest.mock("../components/ui/button", () => {
  const ReactStub = require("react");
  return {
    Button: ({ asChild, variant, size, busy, children, ...rest }) =>
      ReactStub.createElement(
        "button",
        { ...rest, ...(busy ? { "data-busy": "true", "aria-busy": "true" } : {}) },
        children
      ),
  };
});

jest.mock("../components/ui/alert", () => {
  const ReactStub = require("react");
  return {
    Alert: ({ children, ...rest }) => ReactStub.createElement("div", rest, children),
    AlertDescription: ({ children, ...rest }) =>
      ReactStub.createElement("div", rest, children),
  };
});

jest.mock("../lib/api", () => {
  const actual = jest.requireActual("../lib/api");
  return { ...actual, api: { ...actual.api, saveDemoCtaExport: jest.fn() } };
});

import { api } from "../lib/api";
import {
  historyActionError,
  needsHistoryRepairRow,
  isAwaitingProvider,
  isThrottlingError,
  getHistoryAttention,
  describeHistoryAttention,
  historyAttentionLink,
  shouldShowHistoryEmpty,
  shouldOfferDraftLink,
  shouldApplyDeepLinkPage,
  pageForRowIndex,
} from "./historyRepair";
import { PendingSaveCard, PendingSaveRecovery } from "./PendingSaveCard";
import { AccountOwner } from "../components/auth/AccountOwner";
import {
  __resetPendingSavesForTests,
  listPendingSaves,
  recordFailedSave,
} from "../demoCta/saveOutbox";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const owner = "user_alex";

beforeEach(() => {
  __resetPendingSavesForTests();
  global.URL.createObjectURL = jest.fn(() => "blob:mock-card");
  global.URL.revokeObjectURL = jest.fn();
});

async function renderCard(entry, onResolved) {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  await act(async () => {
    root.render(<PendingSaveCard entry={entry} owner={owner} onResolved={onResolved} />);
  });
  const text = container.textContent;
  return { container, root, text };
}

describe("historyActionError", () => {
  test("a handler detail wins over the action wording", () => {
    expect(
      historyActionError({ response: { status: 413, data: { detail: "Too large." } } }, "retry this save")
    ).toBe("Too large.");
  });

  test("a bodyless 413 names the Download-first remedy, not the status code", () => {
    const message = historyActionError(
      { response: { status: 413 }, message: "Request failed with status code 413" },
      "retry this save"
    );
    expect(message).toContain("Download");
    expect(message).not.toContain("413");
  });

  test("an offline failure names the action and the retry", () => {
    const message = historyActionError({ message: "Network Error" }, "recover this clip's copy");
    expect(message).toContain("recover this clip's copy");
    expect(message).toContain("try again");
  });

  test("anything else falls back with the action attached", () => {
    expect(historyActionError(null, "load History")).toContain("load History");
  });
});

describe("needsHistoryRepairRow", () => {
  test.each([
    ["failed", { status: "failed" }, true],
    ["generating with no bytes yet", { status: "generating" }, true],
    ["generating with bytes", { status: "generating", video_url: "/api/media/x.mp4" }, false],
    ["completed with no durable copy", { status: "completed" }, true],
    ["completed with a signed playback copy", { status: "completed", playback_url: "/api/media/x.mp4?sig=1" }, false],
    ["completed with an R2 copy", { status: "completed", r2_url: "https://cdn.example/x.mp4" }, false],
    ["archived", { status: "archived" }, false],
    ["missing row", null, false],
  ])("%s", (_label, row, expected) => {
    expect(needsHistoryRepairRow(row)).toBe(expected);
  });
});

describe("history deep-link and pager helpers", () => {
  test("a deep link jumps to its page exactly once", () => {
    expect(shouldApplyDeepLinkPage(null, "abc")).toBe(true);
    expect(shouldApplyDeepLinkPage("abc", "abc")).toBe(false);
    expect(shouldApplyDeepLinkPage("abc", "")).toBe(false);
  });

  test("row 50 of 50-per-page lives on page 2", () => {
    expect(pageForRowIndex(0)).toBe(1);
    expect(pageForRowIndex(49)).toBe(1);
    expect(pageForRowIndex(50)).toBe(2);
  });
});

const FILED_COPY = "https://cdn.example/x.mp4";

describe("history attention contract", () => {
  test("no rows means no banner", () => {
    expect(getHistoryAttention([])).toBeNull();
  });

  test.each([
    ["a repair beats a kit-less render", [{ id: "k1", status: "completed", post_kit: null, r2_url: FILED_COPY }, { id: "f1", status: "failed" }], "repair", "f1"],
  ])("selects %s", (_label, rows, kind, firstId) => {
    const attention = getHistoryAttention(rows);
    expect(attention.kind).toBe(kind);
    expect(attention.first.id).toBe(firstId);
  });

  // ADR 0207: a finished render that merely lacks post copy raises no
  // page attention — its own card's Generate post copy offer (ADR 0060)
  // is the only path, so kit-less rows alone draw no banner.
  test.each([
    ["a filed copy with no kit", [{ id: "k1", status: "completed", post_kit: null, r2_url: FILED_COPY }]],
    ["an archived filed copy with no kit", [{ id: "a1", status: "archived", post_kit: null, r2_url: FILED_COPY }]],
    ["two filed copies with no kit", [{ id: "k1", status: "completed", post_kit: null, r2_url: FILED_COPY }, { id: "k2", status: "completed", post_kit: null, r2_url: FILED_COPY }]],
  ])("no banner for %s", (_label, rows) => {
    expect(getHistoryAttention(rows)).toBeNull();
  });

  test.each([
    ["failed", [{ id: "f1", status: "failed" }], "1 clip needs attention.", "provider reason", "Review repair"],
    ["two failed", [{ id: "f1", status: "failed" }, { id: "f2", status: "failed" }], "2 clips need attention.", "Open each card", "Review repair"],
    ["awaiting", [{ id: "g1", status: "generating" }], "1 clip needs attention.", "keeps checking on its own", "Review repair"],
    ["missing durable copy", [{ id: "c1", status: "completed" }], "1 clip needs attention.", "Retry durable save", "Review repair"],
  ])("words: %s", (_label, rows, summary, guidance, cta) => {
    const words = describeHistoryAttention(getHistoryAttention(rows));
    expect(words.summary).toContain(summary);
    expect(words.guidance).toContain(guidance);
    expect(words.cta).toBe(cta);
  });

  // The page passes the live URLSearchParams object, not a string.
  // The link names its first clip by anchor, clears the hook-text
  // search so the target is never filtered out, and carries no copy
  // param — the list no longer splits on post copy or plan context.
  // Server filters (app, status) ride along untouched.
  test.each([
    ["repair links to its first clip and drops the search", [{ id: "f1", status: "failed", audience: "QA" }], "q=pier", "", "#generation-f1"],
    ["repair keeps the server filters and drops a stale copy param", [{ id: "f1", status: "failed", audience: "QA" }], "profile=b1&status=failed&copy=without", "?profile=b1&status=failed", "#generation-f1"],
  ])("link: %s", (_label, rows, params, search, hash) => {
    const link = historyAttentionLink(new URLSearchParams(params), getHistoryAttention(rows));
    expect(link.search).toBe(search);
    expect(link.hash).toBe(hash);
  });

  test("only a 429 reads as throttling", () => {
    expect(isThrottlingError({ response: { status: 429 } })).toBe(true);
    expect(isThrottlingError({ response: { status: 502 } })).toBe(false);
    expect(isThrottlingError(null)).toBe(false);
  });
});

describe("history queued repair", () => {
  test("submitted rows without bytes are awaiting the provider", () => {
    expect(isAwaitingProvider({ status: "submitted" })).toBe(true);
    expect(isAwaitingProvider({ status: "submitted", video_url: "/api/media/x.mp4" })).toBe(false);
  });

  test("submitted rows without bytes need repair", () => {
    expect(needsHistoryRepairRow({ status: "submitted" })).toBe(true);
  });
});

describe("history empty state", () => {
  test("a load failure never reads as an empty account", () => {
    expect(shouldShowHistoryEmpty({ loading: false, error: "boom", rowsLength: 0 })).toBe(false);
    expect(shouldShowHistoryEmpty({ loading: false, error: null, rowsLength: 0 })).toBe(true);
  });
});

describe("history draft links", () => {
  test("a confirmed-gone draft offers no link, even for non-winners", () => {
    expect(shouldOfferDraftLink("gone", new Set(["kept"]))).toBe(false);
  });

  test("an unverified list fails open to the draft link", () => {
    expect(shouldOfferDraftLink("maybe", null)).toBe(true);
    expect(shouldOfferDraftLink("kept", new Set(["kept"]))).toBe(true);
  });
});

describe("PendingSaveCard", () => {
  test("a cloud storage failure leaves Download and retries the same MP4 without encoding again", async () => {
    const bytes = new Blob(["the finished MP4"], { type: "video/mp4" });
    const entry = recordFailedSave({
      owner,
      generationId: "gen-1",
      filename: "demo-cta.mp4",
      message: "Cloud storage didn't confirm it. Download it now, then try saving again.",
      blob: bytes,
    });
    api.saveDemoCtaExport.mockResolvedValueOnce({ id: "durable" });
    const onResolved = jest.fn();
    const { container, root } = await renderCard(entry, onResolved);
    try {
      const download = container.querySelector(`[data-testid="pending-save-download-${entry.id}"]`);
      expect(download.getAttribute("href")).toBe("blob:mock-card");
      expect(download.getAttribute("download")).toBe(entry.filename);
      expect(URL.createObjectURL).toHaveBeenCalledWith(bytes);
      await act(async () => { container.querySelector(`[data-testid="pending-save-retry-${entry.id}"]`).click(); });
      expect(api.saveDemoCtaExport).toHaveBeenCalledWith("gen-1", bytes, entry.filename, owner);
      expect(onResolved).toHaveBeenCalledTimes(1);
      expect(listPendingSaves(owner)).toEqual([]);
    } finally {
      await act(async () => { root.unmount(); });
      container.remove();
    }
  });

  test("a same-tab failure offers Download and Retry save", async () => {
    const entry = recordFailedSave({
      owner,
      generationId: "gen-1",
      filename: "demo-cta.mp4",
      message: "Too large to save in one request.",
      blob: new Blob(["bytes"], { type: "video/mp4" }),
    });
    const { container, root, text } = await renderCard(entry);
    expect(text).toContain("couldn't be saved");
    expect(text).toContain("Too large to save in one request.");
    expect(text).toContain("Download it here so nothing is lost");
    expect(container.querySelector('[data-testid^="pending-save-download-"]')).not.toBeNull();
    expect(container.querySelector('[data-testid^="pending-save-retry-"]')).not.toBeNull();
    await act(async () => {
      root.unmount();
    });
    container.remove();
  });

  test("a reloaded-tab failure sends the founder back to re-export", async () => {
    const entry = recordFailedSave({ owner, generationId: null, filename: "demo-cta.mp4", message: "Too large." });
    const { container, root, text } = await renderCard(entry);
    expect(text).toContain("re-export it from Demo + CTA");
    expect(container.querySelector('[data-testid^="pending-save-reexport-"]')).not.toBeNull();
    expect(container.querySelector('[data-testid^="pending-save-retry-"]')).toBeNull();
    await act(async () => {
      root.unmount();
    });
    container.remove();
  });

  test("dismissing drops the entry and resolves", async () => {
    const onResolved = jest.fn();
    const entry = recordFailedSave({ owner, filename: "demo-cta.mp4", blob: new Blob(["x"]) });
    const { container, root } = await renderCard(entry, onResolved);
    await act(async () => {
      container.querySelector('[data-testid^="pending-save-dismiss-"]').click();
    });
    expect(listPendingSaves(owner)).toHaveLength(0);
    expect(onResolved).toHaveBeenCalled();
    await act(async () => {
      root.unmount();
    });
    container.remove();
  });
});

test("History removes the previous account's recovery links when identity changes", async () => {
  const first = recordFailedSave({ owner, filename: "first.mp4", blob: new Blob(["one"]) });
  const second = recordFailedSave({ owner: "user_blair", filename: "second.mp4", blob: new Blob(["two"]) });
  localStorage.setItem("hookforge.demo-cta-pending-saves", JSON.stringify([{ id: "legacy", filename: "legacy.mp4" }]));
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  const show = async (value) => act(async () => {
    root.render(<AccountOwner.Provider value={value}><PendingSaveRecovery /></AccountOwner.Provider>);
  });
  try {
    await show(owner);
    expect(container.querySelector(`[data-testid="pending-save-download-${first.id}"]`)).not.toBeNull();
    await show(null);
    expect(container.textContent).toBe("");
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:mock-card");
    await show("user_blair");
    expect(container.textContent).not.toMatch(/first\.mp4|legacy\.mp4/);
    expect(container.querySelector(`[data-testid="pending-save-retry-${first.id}"]`)).toBeNull();
    expect(container.querySelector(`[data-testid="pending-save-download-${second.id}"]`)).not.toBeNull();
    await show(owner);
    expect(container.textContent).toContain("first.mp4");
    expect(container.textContent).not.toContain("second.mp4");
  } finally {
    await act(async () => { root.unmount(); });
    container.remove();
  }
});
