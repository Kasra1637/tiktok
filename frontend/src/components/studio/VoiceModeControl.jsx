import { AudioLines, Mic } from "lucide-react";
import { GroupLabel } from "../SectionCard";
import { PickDropDown } from "./PickSelect";

/**
 * The presenter voice pick (ADR 0246), shared by the Hook + CTA
 * direction card and Create Video's direction section — the two
 * places movement and direction are set.
 *
 * Two choices: the character talks (voice, lips moving
 * with the words), or the character stays silent (no voice, and
 * NO lip movement at all: the mouth stays closed and still for
 * the whole clip, while the opening and closing actions still
 * happen). The pick stood on three stops from Nov 27 2026 — the
 * two above plus the app's choice, which resolved at generation
 * (talking unless the angle or profile carried a silent
 * direction) — until Kasra ordered the App's choice stop removed
 * from every toggle on Nov 28 2026. Voice drops to two stops,
 * both real choices; Kasra was told by name and did not object,
 * and no third stop is invented to fill the count range. A
 * fourth stop, Voiceover, stood here for a few hours on Nov 27
 * 2026 and Kasra ordered it removed the same day — TikTok itself
 * offers a voiceover, so the pick duplicated the platform. A
 * project still stored as "voiceover" or "auto" heals to
 * talking on read and at generation.
 *
 * The words are gender-neutral (ADR 0248): the founder uploads
 * the face, and the app does not know — or presume — whose it
 * is, so the pick says "character", never a pronoun. The same
 * neutrality ADR 0089 already required of the render directions.
 *
 * The pick is the project's, saved through the same draft PATCH
 * as every other direction pick; this control only reports the
 * choice. A caller may pass `pickedValue` to say which choice
 * the buttons show as picked, separately from the mode `value`
 * (ADR 0361: Create passes "" while a project stands on its
 * defaults, so no button reads as chosen before a click).
 *
 * No line stands under this pick (Kasra's orders, Nov 27 2026):
 * the text-to-speech handover note that rose on changing onto
 * silent is removed whole — it duplicated what the silent pick
 * already says — and the brief explainer line every toggle
 * carried the same day is removed with all the others: the
 * pick's name is the whole information.
 */
const OPTIONS = [
  { value: "talking", label: "Character talks" },
  { value: "silent", label: "Character stays silent" },
];

// Whose voice a talking render speaks in (Dec 21 2026): the video
// model's own voice, or the founder's saved clone ("My voice"),
// which the save lays over the render in place of the model's
// track. The pick stands only while a saved voice stands on the
// character and the mode is talking — the overlay starts from a
// talking render by construction, so a silent pick never offers
// it — and a host that passes no saved voice renders this control
// exactly as it stood before the pick existed.
const SOURCE_OPTIONS = [
  { value: "model", label: "The model's voice" },
  { value: "mine", label: "My voice" },
];

export default function VoiceModeControl({
  value = "talking",
  pickedValue,
  onChange,
  disabled = false,
  testId = "voice-mode",
  asSlider = false,
  voiceSource = "model",
  voiceSourcePicked,
  onVoiceSourceChange,
  hasSavedVoice = false,
}) {
  // The current mode the slider names and rests on: the stored
  // pick itself when it is one of the two stops, and talking for
  // an unset or unrecognized value — a legacy "voiceover" and
  // the removed "auto" included (the heal, Nov 28 2026) — never
  // silence.
  const current = OPTIONS.some((option) => option.value === value) ? value : "talking";
  // Which choice the buttons may show as picked (ADR 0361): a
  // caller that tracks picks separately from the effective mode
  // passes pickedValue — "" stands for no pick made, so neither
  // button wears the picked face. A caller that passes nothing
  // keeps the original face: the buttons follow the value itself.
  const pickedCurrent = pickedValue === undefined ? current : pickedValue;
  // The whose-voice pick's standing value and picked face, in the
  // mode pick's own pattern: an unset or unrecognized value reads
  // as the model's voice, and the picked face follows the value
  // unless the caller tracks the pick separately (ADR 0361).
  const sourceCurrent = voiceSource === "mine" ? "mine" : "model";
  const sourcePicked = voiceSourcePicked === undefined ? sourceCurrent : voiceSourcePicked;
  const showSource = hasSavedVoice && current === "talking" && Boolean(onVoiceSourceChange);
  return (
    // Layout reset: the group starts at its area's inset like
    // everything else in the app — label and pick row on the
    // container's one line, nothing centered.
    <div className="space-y-2">
      <GroupLabel icon={Mic} className="pick-head">Voice</GroupLabel>
      {/* The pick wore the resolution treatment (ADR 0331) in its
          default form — a row of two buttons — and the groove
          slider (Kasra's order, Nov 27 2026) on the hosts that
          passed asSlider: the same two choices, the knob resting
          on the mode that will render while no pick stands
          (ADR 0361's unpicked state, restValue), a click or drag
          earning the pick exactly as a pill click does
          (ADR 0373's repair rides the same onChange). Since
          Dec 11 2026 (the unified selection design) the slider
          seat wears the one drop-down button instead: the same
          two choices behind one button showing the standing
          mode, the resting
          mode named on the button while no pick stands, the
          same onChange earning the pick. */}
      {/* The toggle sweep (Kasra's order, Dec 11 2026, built
          Dec 12 2026): the pill row this control's default form
          wore is gone — every host wears the one drop-down
          button, and `asSlider` no longer names a different
          face. The resting face is ADR 0361's exactly: while
          no pick stands, the button names the standing mode
          and no option reads as chosen. */}
      <PickDropDown
        options={OPTIONS}
        current={pickedCurrent}
        restValue={current}
        onChange={onChange}
        disabled={disabled}
        testId={testId}
        ariaLabel="Presenter voice"
      />
      {showSource && (
        <div className="space-y-2">
          <GroupLabel icon={AudioLines} className="pick-head">Whose voice</GroupLabel>
          <PickDropDown
            options={SOURCE_OPTIONS}
            current={sourcePicked}
            restValue={sourceCurrent}
            onChange={onVoiceSourceChange}
            disabled={disabled}
            testId="voice-source"
            ariaLabel="Whose voice speaks"
          />
        </div>
      )}
    </div>
  );
}
