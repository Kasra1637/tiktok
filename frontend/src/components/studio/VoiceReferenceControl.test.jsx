import React, { act } from "react";
import { createRoot } from "react-dom/client";

jest.mock("../../lib/api", () => {
  const actual = jest.requireActual("../../lib/api");
  return {
    ...actual,
    api: {
      getProfileVoiceReference: jest.fn(),
      uploadProfileVoiceReference: jest.fn(),
      deleteProfileVoiceReference: jest.fn(),
    },
  };
});

import { api } from "../../lib/api";
import VoiceReferenceControl from "./VoiceReferenceControl";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

async function mount() {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  await act(async () => {
    root.render(<VoiceReferenceControl profileId="b1" />);
  });
  await act(async () => {});
  const q = (id) => container.querySelector(`[data-testid="${id}"]`);
  return {
    container, q,
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

describe("VoiceReferenceControl", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  test("with no clip standing the seat offers the upload and nothing else", async () => {
    api.getProfileVoiceReference.mockResolvedValue({ reference: null });
    const view = await mount();
    expect(view.q("profile-voice-reference-upload")).not.toBeNull();
    expect(view.q("profile-voice-reference-upload").textContent).toContain("Upload a voice clip");
    expect(view.q("profile-voice-reference-saved")).toBeNull();
    expect(view.q("profile-voice-reference-delete")).toBeNull();
    await view.unmount();
  });

  test("a standing clip reads as saved, plays back, and offers replace and delete", async () => {
    api.getProfileVoiceReference.mockResolvedValue({
      reference: { asset_id: "a1", at: "2026-12-22T10:00:00Z", media_url: "/api/media/asset/a1?sig=x" },
    });
    const view = await mount();
    expect(view.q("profile-voice-reference-saved").textContent).toContain("Your voice reference is saved");
    expect(view.q("profile-voice-reference-player")).not.toBeNull();
    expect(view.q("profile-voice-reference-upload").textContent).toContain("Replace the clip");
    expect(view.q("profile-voice-reference-delete")).not.toBeNull();
    await view.unmount();
  });

  test("picking a file uploads it at once and the saved face follows", async () => {
    api.getProfileVoiceReference.mockResolvedValue({ reference: null });
    api.uploadProfileVoiceReference.mockResolvedValue({
      reference: { asset_id: "a2", at: "2026-12-22T10:05:00Z", media_url: "/api/media/asset/a2?sig=y" },
    });
    const view = await mount();
    const input = view.container.querySelector('input[type="file"]');
    const file = new window.File(["voice"], "my-voice.mp3", { type: "audio/mpeg" });
    Object.defineProperty(input, "files", { value: [file], configurable: true });
    await act(async () => {
      input.dispatchEvent(new window.Event("change", { bubbles: true }));
    });
    await act(async () => {});
    expect(api.uploadProfileVoiceReference).toHaveBeenCalledTimes(1);
    const [profileId, form] = api.uploadProfileVoiceReference.mock.calls[0];
    expect(profileId).toBe("b1");
    expect(form.get("file")).toBe(file);
    expect(view.q("profile-voice-reference-saved")).not.toBeNull();
    await view.unmount();
  });

  test("delete removes the clip and the seat returns to the upload face", async () => {
    api.getProfileVoiceReference.mockResolvedValue({
      reference: { asset_id: "a1", at: "2026-12-22T10:00:00Z", media_url: "/api/media/asset/a1?sig=x" },
    });
    api.deleteProfileVoiceReference.mockResolvedValue({ reference: null });
    const view = await mount();
    await act(async () => {
      view.q("profile-voice-reference-delete").click();
    });
    await act(async () => {});
    expect(api.deleteProfileVoiceReference).toHaveBeenCalledWith("b1");
    expect(view.q("profile-voice-reference-saved")).toBeNull();
    expect(view.q("profile-voice-reference-upload").textContent).toContain("Upload a voice clip");
    await view.unmount();
  });
});
