import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { useOverlayTaste } from "./useOverlayTaste";

// The cover text's position steps are per-video state, not brand
// taste (audit finding, Dec 10 2026). They used to seed from — and
// persist into — the overlay prefs, which are scoped per brand
// profile with a global fallback: one video's frame-specific
// position landed on every other video under the same profile, and
// on any standalone session through the global bucket. These tests
// pin the steps starting at the standing centre whatever the prefs
// hold, and the prefs never carrying the field again. Their
// remembered home is the editor's per-video draft snapshot.
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const PREFS_KEY = "hookforge.demoCta.overlayPrefs.v1";

let api;
function Probe({ scope }) {
  api = useOverlayTaste({
    overlayScope: scope,
    videoUrl: null,
    clipDuration: 0,
    recording: false,
    onCtaHeadline: () => {},
  });
  return null;
}

function mount(scope) {
  const div = document.createElement("div");
  const root = createRoot(div);
  act(() => root.render(<Probe scope={scope} />));
  return root;
}

function storedPrefs() {
  try {
    return JSON.parse(window.localStorage.getItem(PREFS_KEY) || "null");
  } catch {
    return null;
  }
}

test("cover position steps ignore the remembered taste entirely", () => {
  window.localStorage.clear();
  window.localStorage.setItem(PREFS_KEY, JSON.stringify({
    global: { coverOffsetSteps: 9 },
    byProfile: { app1: { coverOffsetSteps: -7 } },
  }));
  const root = mount("app1");
  // Neither the profile's value nor the global fallback seeds in.
  expect(api.coverOffsetSteps).toBe(0);
  // And the leaked values are dropped from the buckets the mount's
  // own prefs write owns, so they cannot seed anything later.
  const prefs = storedPrefs();
  expect(prefs?.global?.coverOffsetSteps).toBeUndefined();
  expect(prefs?.byProfile?.app1?.coverOffsetSteps).toBeUndefined();
  act(() => root.unmount());
});

test("stepping the cover never writes the steps into the taste", () => {
  window.localStorage.clear();
  const root = mount("app1");
  act(() => api.setCoverOffsetSteps(5));
  expect(api.coverOffsetSteps).toBe(5);
  const prefs = storedPrefs();
  // The taste write itself still happens (the other picks persist);
  // it simply carries no position steps, in either bucket.
  expect(prefs).not.toBeNull();
  expect(prefs?.global?.coverOffsetSteps).toBeUndefined();
  expect(prefs?.byProfile?.app1?.coverOffsetSteps).toBeUndefined();
  act(() => root.unmount());
  // A fresh mount — another video under the same profile — starts
  // at the standing centre, not at the last video's five steps.
  const second = mount("app1");
  expect(api.coverOffsetSteps).toBe(0);
  act(() => second.unmount());
});
