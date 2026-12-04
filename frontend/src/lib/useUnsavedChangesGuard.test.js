import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { useUnsavedChangesGuard } from "./useUnsavedChangesGuard";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

function Probe({ dirty }) {
  useUnsavedChangesGuard(dirty);
  return null;
}

function fire() {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

async function mount(dirty) {
  const host = document.createElement("div");
  const root = createRoot(host);
  const setDirty = async (next) => {
    await act(async () => root.render(<Probe dirty={next} />));
  };
  await setDirty(dirty);
  return { root, setDirty };
}

test("a clean page never blocks the tab from closing", async () => {
  const { root } = await mount(false);
  try {
    expect(fire()).toBe(false);
  } finally {
    await act(async () => root.unmount());
  }
});

test("unsaved edits block a tab close and stop blocking once clean", async () => {
  const { root, setDirty } = await mount(true);
  try {
    expect(fire()).toBe(true);
    await setDirty(false);
    expect(fire()).toBe(false);
  } finally {
    await act(async () => root.unmount());
  }
});

test("an unmounted page no longer blocks a tab close", async () => {
  const { root } = await mount(true);
  await act(async () => root.unmount());
  expect(fire()).toBe(false);
});
