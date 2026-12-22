import React, { act } from "react";
import { createRoot } from "react-dom/client";
import VoiceModeControl from "./VoiceModeControl";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

async function mount(props = {}) {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  const onChange = jest.fn();
  await act(async () => {
    root.render(<VoiceModeControl value="talking" onChange={onChange} {...props} />);
  });
  const q = (id) => container.querySelector(`[data-testid="${id}"]`);
  return {
    container, q, onChange,
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

describe("VoiceModeControl", () => {
  test("offers exactly the two choices, in gender-neutral words", async () => {
    // Two stops since the App's choice removal (Nov 28 2026,
    // Kasra's order): Character talks / Character stays silent.
    // The App's choice stop that led the set is gone, and the
    // Voiceover stop was already removed on Nov 27 2026. Since
    // the toggle sweep (Dec 12 2026) the default form is the
    // one drop-down button: the standing mode names the button
    // and the two choices stand in its menu.
    const view = await mount();
    expect(view.q("voice-mode-button").textContent).toContain("Character talks");
    await act(async () => { view.q("voice-mode-button").click(); });
    expect(view.q("voice-mode-auto")).toBeNull();
    expect(view.q("voice-mode-voiceover")).toBeNull();
    expect(view.q("voice-mode-talking").textContent).toBe("Character talks");
    expect(view.q("voice-mode-silent").textContent).toBe("Character stays silent");
    expect(view.q("voice-mode-talking").getAttribute("aria-selected")).toBe("true");
    expect(view.q("voice-mode-silent").getAttribute("aria-selected")).toBe("false");
    expect(view.q("voice-mode-silent-note")).toBeNull();
    // Nov 27 2026 (Kasra's order): talking mode stands with no
    // line under the pick — the long descriptive sentence that
    // stood there is removed whole, on every caller.
    expect(view.container.textContent).not.toContain("The character speaks the line on camera");
    await view.unmount();
  });

  test("an explicitly unpicked face marks no choice and no note rises on the change onto silent", async () => {
    // ADR 0361: Create passes pickedValue="" for a project standing
    // on its defaults — no option in the menu reads as chosen. The
    // text-to-speech handover note is removed whole (Kasra's order,
    // later Nov 27 2026 — it duplicated what the silent pick
    // already says), so no note stands for the standing state and
    // none rises on the change onto silent either.
    const view = await mount({ value: "silent", pickedValue: "" });
    expect(view.q("voice-mode-button").textContent).toContain("Character stays silent");
    await act(async () => { view.q("voice-mode-button").click(); });
    expect(view.q("voice-mode-talking").getAttribute("aria-selected")).toBe("false");
    expect(view.q("voice-mode-silent").getAttribute("aria-selected")).toBe("false");
    expect(view.q("voice-mode-silent-note")).toBeNull();
    await act(async () => { view.q("voice-mode-silent").click(); });
    expect(view.q("voice-mode-silent-note")).toBeNull();
    await view.unmount();
  });

  test("no note stands in either mode — the handover note is removed whole", async () => {
    // The silent note is gone on every caller (Kasra's order,
    // later Nov 27 2026): it duplicated what the silent pick
    // already says, and no explainer line stands either. The
    // drop-down and its picked faces are untouched, and talking
    // mode carries no line of its own at all (Nov 27 2026).
    const silent = await mount({ value: "silent" });
    expect(silent.q("voice-mode-silent-note")).toBeNull();
    await act(async () => { silent.q("voice-mode-button").click(); });
    expect(silent.q("voice-mode-silent").getAttribute("aria-selected")).toBe("true");
    expect(silent.container.textContent).not.toContain("The character stays silent in this video");
    expect(silent.container.textContent).not.toContain("paste this line");
    await silent.unmount();
    const talking = await mount({ value: "talking" });
    expect(talking.container.textContent).not.toContain("The character speaks the line on camera");
    await act(async () => { talking.q("voice-mode-button").click(); });
    expect(talking.q("voice-mode-talking").getAttribute("aria-selected")).toBe("true");
    await talking.unmount();
  });

  test("picking silent reports the choice", async () => {
    const view = await mount();
    await act(async () => { view.q("voice-mode-button").click(); });
    await act(async () => { view.q("voice-mode-silent").click(); });
    expect(view.onChange).toHaveBeenCalledWith("silent");
    await view.unmount();
  });

  test("picking talking from a silent pick reports the choice", async () => {
    const view = await mount({ value: "silent" });
    await act(async () => { view.q("voice-mode-button").click(); });
    expect(view.q("voice-mode-silent").getAttribute("aria-selected")).toBe("true");
    await act(async () => { view.q("voice-mode-talking").click(); });
    expect(view.onChange).toHaveBeenCalledWith("talking");
    await view.unmount();
  });

  test("changing onto silent raises no handover note and shows no line for pasting", async () => {
    // Kasra's order (later Nov 27 2026): the "For a voice on
    // TikTok, paste this line into TikTok's text-to-speech" note
    // is removed whole — it duplicated what the silent pick
    // already says. No explainer line stands under the pick
    // either (pinned in the slider case below).
    const view = await mount({ value: "silent" });
    expect(view.q("voice-mode-silent-note")).toBeNull();
    await act(async () => { view.q("voice-mode-button").click(); });
    await act(async () => { view.q("voice-mode-silent").click(); });
    expect(view.q("voice-mode-silent-note")).toBeNull();
    expect(view.container.textContent).not.toContain("paste this line");
    expect(view.container.textContent).not.toContain("will appear here once it is written");
    await view.unmount();
  });

  test("the drop-down form rests on the standing mode with no pick lit", async () => {
    // Nov 27 2026 (Kasra's order): HookSnap passes asSlider —
    // the seat inside the direction rows. Since Dec 11 2026
    // (the unified selection design) that seat is the one
    // drop-down button: unpicked (ADR 0361), no option reads
    // as chosen, and the button names the mode that will
    // render. No note ever stands: the text-to-speech handover
    // note is removed whole (Kasra's order, later Nov 27 2026),
    // for the standing pick and for the change onto silent
    // alike.
    const view = await mount({ value: "silent", pickedValue: "", asSlider: true });
    expect(view.q("voice-mode")).not.toBeNull();
    expect(view.q("voice-mode-button").textContent).toContain("Character stays silent");
    expect(view.q("voice-mode-talking")).toBeNull();
    await act(async () => { view.q("voice-mode-button").click(); });
    expect(view.q("voice-mode-talking").getAttribute("aria-selected")).toBe("false");
    expect(view.q("voice-mode-silent").getAttribute("aria-selected")).toBe("false");
    expect(view.q("voice-mode-silent-note")).toBeNull();
    await act(async () => { view.q("voice-mode-talking").click(); });
    expect(view.onChange).toHaveBeenCalledWith("talking");
    await view.unmount();
  });

  test("the default rendering wears the one drop-down button", async () => {
    // The toggle sweep (Kasra's order, Dec 11 2026, built
    // Dec 12 2026): the pill row the default form wore is gone —
    // the default rendering is the same one drop-down button as
    // every other host, its menu closed until opened, no knob.
    const view = await mount();
    expect(view.q("voice-mode-button")).not.toBeNull();
    expect(view.q("voice-mode-button").textContent).toContain("Character talks");
    expect(view.q("voice-mode-talking")).toBeNull();
    expect(view.q("voice-mode-knob")).toBeNull();
    await view.unmount();
  });

  test("an unset value reads as talking, the left stop", async () => {
    // Kasra's order (Nov 27 2026): every toggle rests on the left
    // by default — an unset voice value is talking, never silent.
    const view = await mount({ value: undefined });
    expect(view.q("voice-mode-button").textContent).toContain("Character talks");
    await act(async () => { view.q("voice-mode-button").click(); });
    expect(view.q("voice-mode-talking").getAttribute("aria-selected")).toBe("true");
    expect(view.q("voice-mode-silent").getAttribute("aria-selected")).toBe("false");
    await view.unmount();
  });

  test("the drop-down carries two options and no explainer ever stands", async () => {
    // Kasra's orders: the Voiceover stop was removed Nov 27 2026
    // and the App's choice stop Nov 28 2026 — two options remain,
    // both real choices, and no third is invented to fill his
    // 3–4 range (he was told Voice drops to two by name and did
    // not object). No explainer line stands under any toggle —
    // standing or after a change, the pick's name is the whole
    // information.
    const view = await mount({ value: "talking", pickedValue: "", asSlider: true });
    await act(async () => { view.q("voice-mode-button").click(); });
    const options = [...view.container.querySelectorAll('[data-testid="voice-mode"] [role="option"]')]
      .map((b) => b.dataset.value);
    expect(options).toEqual(["talking", "silent"]);
    expect(view.q("voice-mode-explain")).toBeNull();
    await act(async () => { view.q("voice-mode-silent").click(); });
    expect(view.q("voice-mode-explain")).toBeNull();
    await view.unmount();
  });

  test("a legacy voiceover value reads as talking, never as a dead stop", async () => {
    // Stored projects from the few hours the Voiceover stop
    // stood must not break: the control maps the dead value to
    // talking, the closest standing behavior.
    const view = await mount({ value: "voiceover" });
    expect(view.q("voice-mode-button").textContent).toContain("Character talks");
    await act(async () => { view.q("voice-mode-button").click(); });
    expect(view.q("voice-mode-talking").getAttribute("aria-selected")).toBe("true");
    await view.unmount();
  });

  test("a stored auto value reads as talking, never as a dead stop", async () => {
    // The heal for the removed App's choice stop (Nov 28 2026):
    // a project still stored "auto" stands on talking, the first
    // standing pick — the same heal the read path applies.
    const view = await mount({ value: "auto" });
    expect(view.q("voice-mode-button").textContent).toContain("Character talks");
    await act(async () => { view.q("voice-mode-button").click(); });
    expect(view.q("voice-mode-talking").getAttribute("aria-selected")).toBe("true");
    expect(view.q("voice-mode-auto")).toBeNull();
    await view.unmount();
  });

  test("no whose-voice pick stands without a saved voice", async () => {
    // Dec 21 2026: the whose-voice pick exists only for a
    // character carrying a saved voice. Without one the control
    // renders exactly as it stood before the pick existed.
    const view = await mount({ hasSavedVoice: false, onVoiceSourceChange: jest.fn() });
    expect(view.q("voice-source")).toBeNull();
    expect(view.q("voice-source-button")).toBeNull();
    await view.unmount();
  });

  test("the whose-voice pick offers the model's voice and My voice, and reports the pick", async () => {
    // A talking render with a saved voice standing gains the
    // second pick, resting on the model's own voice; picking
    // My voice reports through its own change hand.
    const onVoiceSourceChange = jest.fn();
    const view = await mount({
      hasSavedVoice: true, voiceSource: "model", onVoiceSourceChange,
    });
    expect(view.q("voice-source-button").textContent).toContain("The model's voice");
    await act(async () => { view.q("voice-source-button").click(); });
    expect(view.q("voice-source-model").textContent).toBe("The model's voice");
    expect(view.q("voice-source-mine").textContent).toBe("My voice");
    expect(view.q("voice-source-model").getAttribute("aria-selected")).toBe("true");
    await act(async () => { view.q("voice-source-mine").click(); });
    expect(onVoiceSourceChange).toHaveBeenCalledWith("mine");
    await view.unmount();
  });

  test("a silent pick never offers the whose-voice pick", async () => {
    // The overlay starts from a talking render by construction:
    // while the character stays silent there is no voice to
    // choose, saved or not.
    const view = await mount({
      value: "silent", hasSavedVoice: true, voiceSource: "mine",
      onVoiceSourceChange: jest.fn(),
    });
    expect(view.q("voice-source")).toBeNull();
    await view.unmount();
  });
});
