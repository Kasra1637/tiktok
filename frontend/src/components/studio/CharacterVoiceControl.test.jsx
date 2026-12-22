import React, { act } from "react";
import { createRoot } from "react-dom/client";

jest.mock("../../lib/api", () => {
  const actual = jest.requireActual("../../lib/api");
  return {
    ...actual,
    api: {
      getProfileVoice: jest.fn(),
      sampleProfileVoice: jest.fn(),
      acceptProfileVoice: jest.fn(),
      discardProfileVoice: jest.fn(),
      deleteProfileVoice: jest.fn(),
    },
  };
});

import { api } from "../../lib/api";
import CharacterVoiceControl from "./CharacterVoiceControl";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const AGREEMENT =
  "This is my own voice, and I give this app permission to copy it and use it to make videos for my account.";

async function mount() {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  await act(async () => {
    root.render(<CharacterVoiceControl profileId="b1" />);
  });
  await act(async () => {});
  const q = (id) => container.querySelector(`[data-testid="${id}"]`);
  return {
    container, q,
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

function setNativeValue(element, value) {
  const proto = element instanceof HTMLTextAreaElement
    ? window.HTMLTextAreaElement.prototype
    : window.HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value").set.call(element, value);
  element.dispatchEvent(new window.Event("input", { bubbles: true }));
}

describe("CharacterVoiceControl", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  test("with no voice-service key the seat says the feature is off and offers no sample", async () => {
    // The no-key face (Dec 21 2026): plain words in the seat
    // itself, no record or upload offered, no clone pretended.
    api.getProfileVoice.mockResolvedValue({ enabled: false, agreement_line: AGREEMENT, voice: null });
    const view = await mount();
    expect(view.q("profile-voice-off").textContent).toContain("Voice cloning is not switched on yet.");
    expect(view.q("profile-voice-record")).toBeNull();
    expect(view.q("profile-voice-upload")).toBeNull();
    expect(view.q("profile-voice-sample")).toBeNull();
    await view.unmount();
  });

  test("the setup shows the agreement line and both ways in", async () => {
    api.getProfileVoice.mockResolvedValue({ enabled: true, agreement_line: AGREEMENT, voice: null });
    const view = await mount();
    expect(view.q("profile-voice-agreement").textContent).toBe(AGREEMENT);
    expect(view.q("profile-voice-record")).not.toBeNull();
    expect(view.q("profile-voice-upload")).not.toBeNull();
    // Nothing can be cloned until a sample, the words and the
    // tick all stand.
    expect(view.q("profile-voice-sample").disabled).toBe(true);
    await view.unmount();
  });

  test("a saved voice stands as saved, and deleting it returns the setup", async () => {
    api.getProfileVoice.mockResolvedValue({
      enabled: true, agreement_line: AGREEMENT,
      voice: { voice_id: "fish-1", sampled_at: "2026-12-21T10:00:00Z", asset_id: "asset-1" },
    });
    api.deleteProfileVoice.mockResolvedValue({ enabled: true, agreement_line: AGREEMENT, voice: null });
    const view = await mount();
    expect(view.q("profile-voice-saved").textContent).toContain("Your voice is saved");
    await act(async () => { view.q("profile-voice-delete").click(); });
    expect(api.deleteProfileVoice).toHaveBeenCalledWith("b1");
    expect(view.q("profile-voice-agreement")).not.toBeNull();
    expect(view.q("profile-voice-saved")).toBeNull();
    await view.unmount();
  });

  test("a sample is heard back before it is kept, and keeping saves it", async () => {
    api.getProfileVoice.mockResolvedValue({ enabled: true, agreement_line: AGREEMENT, voice: null });
    api.sampleProfileVoice.mockResolvedValue({
      voice_id: "fish-1", asset_id: "asset-1",
      preview_audio: btoa("preview-bytes"), preview_media_type: "audio/mpeg",
    });
    api.acceptProfileVoice.mockResolvedValue({
      enabled: true, agreement_line: AGREEMENT,
      voice: { voice_id: "fish-1", sampled_at: "2026-12-21T10:00:00Z", asset_id: "asset-1" },
    });
    const view = await mount();
    const input = view.container.querySelector('input[type="file"]');
    const file = new window.File(["sample"], "voice-sample.webm", { type: "audio/webm" });
    Object.defineProperty(input, "files", { value: [file], configurable: true });
    await act(async () => {
      input.dispatchEvent(new window.Event("change", { bubbles: true }));
    });
    expect(view.q("profile-voice-sample-ready")).not.toBeNull();
    await act(async () => {
      setNativeValue(view.q("profile-voice-transcript"), `${AGREEMENT} Then I kept talking about my morning.`);
    });
    await act(async () => { view.q("profile-voice-agreed").click(); });
    expect(view.q("profile-voice-sample").disabled).toBe(false);
    await act(async () => { view.q("profile-voice-sample").click(); });
    expect(api.sampleProfileVoice).toHaveBeenCalledTimes(1);
    const form = api.sampleProfileVoice.mock.calls[0][1];
    expect(form.get("agreed")).toBe("true");
    expect(String(form.get("transcript"))).toContain(AGREEMENT);
    // The clone speaks before anything is saved.
    expect(view.q("profile-voice-preview")).not.toBeNull();
    await act(async () => { view.q("profile-voice-accept").click(); });
    expect(api.acceptProfileVoice).toHaveBeenCalledWith("b1", { voice_id: "fish-1", asset_id: "asset-1" });
    expect(view.q("profile-voice-saved")).not.toBeNull();
    await view.unmount();
  });

  test("record again discards the staged clone whole", async () => {
    api.getProfileVoice.mockResolvedValue({ enabled: true, agreement_line: AGREEMENT, voice: null });
    api.sampleProfileVoice.mockResolvedValue({
      voice_id: "fish-1", asset_id: "asset-1",
      preview_audio: btoa("preview-bytes"), preview_media_type: "audio/mpeg",
    });
    api.discardProfileVoice.mockResolvedValue({ enabled: true, agreement_line: AGREEMENT, voice: null });
    const view = await mount();
    const input = view.container.querySelector('input[type="file"]');
    const file = new window.File(["sample"], "voice-sample.webm", { type: "audio/webm" });
    Object.defineProperty(input, "files", { value: [file], configurable: true });
    await act(async () => {
      input.dispatchEvent(new window.Event("change", { bubbles: true }));
    });
    await act(async () => {
      setNativeValue(view.q("profile-voice-transcript"), AGREEMENT);
    });
    await act(async () => { view.q("profile-voice-agreed").click(); });
    await act(async () => { view.q("profile-voice-sample").click(); });
    expect(view.q("profile-voice-preview")).not.toBeNull();
    await act(async () => { view.q("profile-voice-discard").click(); });
    expect(api.discardProfileVoice).toHaveBeenCalledWith("b1", { voice_id: "fish-1", asset_id: "asset-1" });
    expect(view.q("profile-voice-preview")).toBeNull();
    await view.unmount();
  });
});
