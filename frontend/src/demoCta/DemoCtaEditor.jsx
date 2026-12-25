import { useCallback, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Clapperboard,
  Crop,
  Download,
  Film,
  Hand,
  Heart,
  Image as ImageIcon,
  Images,
  Megaphone,
  Move,
  MoveVertical,
  Palette,
  Pause,
  Play,
  Plus,
  Repeat,
  RotateCcw,
  Undo2,
  Redo2,
  SlidersHorizontal,
  Smartphone,
  Sparkles,
  Type,
  Upload,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Badge } from "../components/ui/badge";
import { Alert, AlertDescription } from "../components/ui/alert";
import { Progress } from "../components/ui/progress";
import { Slider } from "../components/ui/slider";
import { Checkbox } from "../components/ui/checkbox";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "../components/ui/tooltip";
import { useReducedMotionPreference } from "../lib/reducedMotion";
import { useTourEligibility } from "../components/onboarding/OnboardingProvider";
import TourStartLink from "../components/onboarding/TourStartLink";
import { SectionCard, GroupLabel } from "../components/SectionCard";
import { PostKitSection } from "../components/PostKitSection";
import { PhoneMockup } from "../components/PhoneMockup";
import { CONTROL_CLASS } from "../components/formControls";
import { AppSelect } from "../components/AppSelect";
import { Chip } from "../components/Chip";
import { PickDropDown } from "../components/studio/PickSelect";
import { Disclosure } from "../components/Disclosure";
import {
  ANIMATIONS,
  BACKGROUNDS,
  BASE_PHONE_H,
  COLOR_PALETTES,
  DEFAULT_SCREEN,
  DEFAULTS,
  DEVICES,
  ENVIRONMENTS,
  PRESETS,
  RANGES,
  ACCENT_SWATCHES,
  OVERLAY_FONTS,
  OVERLAY_ANIMS,
  TEXT_STYLES,
  CTA_TIMING_PRESETS,
  clipWindow,
  formatTime,
  resolveCtaWindow,
  resolveStoryWindow,
} from "./constants";
import { checkOverlaySafety, coverAccentContrastIssue, drawEndCard, drawHookOverlay, drawStoryOverlay, getEndCardBounds, getHookBounds } from "./overlays";
import { COVER_HEIGHT, COVER_MAX_LINES, COVER_POSITION_STEP, COVER_WIDTH, buildCoverBlob, buildCoverFrameBlob, buildCoverFilename, clampCoverSteps, coverOffsetYForSteps, coverStepsRange, pickCoverFrameTime } from "./coverImage";
import { useOverlayTaste } from "./useOverlayTaste";
import { fitVideoToScreen } from "./fit";
import { preloadHandViewImages } from "./handView";
import { describeFraming, getEffectiveZoom, tickInterval } from "./zoom";
import { useZoomKeyframes } from "./useZoomKeyframes";
import { usePreviewLoop } from "./usePreviewLoop";
import { useExportFlow } from "./exportFlow";
import { ExportFailureNote } from "./ExportFailureNote";
import { sourceErrorMessage, useHistorySource } from "./useHistorySource";
import { useOpeningMessages } from "./useOpeningMessages";
import { TRANSITIONS } from "./transitions";
import { useEditSession } from "./editSession";
import { readDraftRecord, readDraftRev } from "./draftStorage";
import { uploadEntryToLibrary } from "./libraryUpload";
import { IMAGE_MOTIONS, IMAGE_SECONDS, DEFAULT_IMAGE_MOTION, clampImageSeconds, composeImageFrame, imageSequenceDuration, normalizeImageMotion } from "./imageSequence";
import { createImageSequencePlayer } from "./imagePlayer";
import {
  appendItemAt,
  appendSequenceDuration,
  appendShapeOf,
  composeAppendFrame,
  makeImageEntry,
  makeVideoEntry,
  migrateAppendEdit,
} from "./appendSequence";
import { createSequencePlayer } from "./sequencePlayer";
import { LibraryPicker, isVideoAsset as isLibraryVideoAsset } from "./LibraryPicker";
import { api, getErrorMessage, mediaUrl } from "../lib/api";
import { resolveActiveProfileId } from "../lib/profileSelection";
import { readCurrentAppId } from "../lib/currentApp";
import { TrimTimeline } from "./TrimTimeline";

const SECTIONS_KEY = "hookforge.demoCta.openSections.v4";

// Render order, which is also the order that decides which group wins when a
// stored value somehow has more than one of the four collapsible groups open
// (older versions allowed it).
// "second" owns the appended clip so Base clip & look stays about the base.
const SECTION_ORDER = ["source", "second", "hook", "story", "cta"];

/** The open shape (Kasra's order, Dec 24 2026): Base clip & look
 * stands open always, and at most one of the other four groups is
 * open beside it. Every key present. */
function baseAlwaysOpen(openKey) {
  return SECTION_ORDER.reduce((acc, key) => {
    acc[key] = key === "source" || key === openKey;
    return acc;
  }, {});
}

// Heights, radii, borders and focus rings copied from ui/input.jsx so the
// editor's selects and fields are indistinguishable from the app's own inputs.
// The earlier hand-rolled `rounded-[10px]` and a `/40` focus ring were both
// deviations: design_guidelines.md:124 fixes control radii at rounded-xl, and
// ui/input.jsx uses --indigo-35 border with a --indigo-15 ring. The page had
// three more `rounded-[10px]` callers (transport buttons, the view-mode
// segmented control, the platform preset); all four are now rounded-xl.
// What each crop mode does to the clip, in words, because the three names look
// interchangeable and are not. Cover crops, Contain pads, Fill stretches — and
// only Fill exists to guarantee no uncovered strip, which is what it now does.
// Copy says the trade-off rather than promising a result, so nobody picks a
// mode expecting behaviour it does not have.
const VIDEO_FIT_HINTS = {
  cover: "Fills the screen and crops the overflow. Nothing blank is left.",
  contain: "Shows the whole clip and pads the difference.",
  fill: "Stretches the clip to the screen. No bars, but the shape can distort.",
};

const INPUT_CLASS =
  "h-10 w-full rounded-xl border border-[color:var(--hairline)] bg-secondary/40 px-3.5 py-1 text-base shadow-[var(--shadow-xs)] transition-colors placeholder:text-muted-foreground hover:border-[color:var(--hairline-strong)] focus-visible:border-[color:var(--indigo-35)] focus-visible:bg-secondary/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--indigo-15)]";

const TEXTAREA_CLASS =
  "w-full resize-none rounded-xl border border-[color:var(--hairline)] bg-secondary/40 px-3.5 py-2 text-base leading-snug shadow-[var(--shadow-xs)] transition-colors placeholder:text-muted-foreground hover:border-[color:var(--hairline-strong)] focus-visible:border-[color:var(--indigo-35)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--indigo-15)]";

// The frame cover edit's limits (Kasra's order, Dec 17 2026): the
// kit cover endpoint's own bounds (ai_service.COVER_TEXT_MAX_CHARS
// / COVER_TEXT_MAX_WORDS), held on this side too. In the saved
// state the endpoint refuses past them itself; in the unsaved
// state the project write is held to the same numbers here, so
// the two states can never disagree about what a cover may be.
const FRAME_COVER_MAX_CHARS = 35;
const FRAME_COVER_MAX_WORDS = 6;

// A press on the painted cover words is a click only while it
// stays within this travel: past it the press was the cover drag
// (one drag step is 2% of the phone's shown height, near 11px),
// and the click it ends in must not open the frame editor.
const COVER_PRESS_SLOP_PX = 6;

/**
 * Overlay font id → canvas font stack. Unknown ids fall back to the first
 * catalog entry (Anton) rather than a bare generic: a missing file must never
 * render tofu, and the default must match what shipped before the picker.
 */
function fontStack(id) {
  const found = OVERLAY_FONTS.find((f) => f.id === id);
  return (found || OVERLAY_FONTS[0]).stack;
}

/**
 * One collapsible control group.
 *
 * The card is `flush`: `.surface` is un-layered CSS with its own 28px padding,
 * and every group carrying it put 24px of dead space around a 32px header,
 * which is most of what made the old panel feel bloated. `.surface-flush`
 * zeroes the gutter in the stylesheet, where it beats the utility layer, so
 * this component no longer reaches for `!p-0`. Header and body share the
 * 16px row rhythm (`.row-pad` on the header, the same 16px on the body),
 * so a group's title and its content start on one line — the editor's one
 * gutter, named with the other row seats in index.css. (An earlier draft
 * of this comment claimed 20px; the seat has worn 16px since the panel
 * skeleton landed, Dec 10 2026.)
 *
 * `open`/`onToggle` are lifted so the parent can persist which groups are open.
 *
 * `pinned` stands for a section that never closes (Base clip &
 * look, Kasra's order, Dec 24 2026): its header carries no
 * toggle and no chevron, and the parent holds it open always.
 *
 * `bare` stands for a section with no container — heading row
 * and body on the page itself. Base clip & look wore it for a
 * day (Kasra's order, Nov 28 2026) until he reversed the ruling
 * (Nov 29 2026): all five editor sections carry the same
 * container now, so no usage passes `bare` — the prop stands
 * for any future bare section, and the toggle, the testid and
 * the content's own insets are unchanged either way.
 *
 * `className` lands on the section's card. No usage passes it
 * today: its one seat was the End Card section's mt-auto foot
 * anchor, removed with the anchor itself when the settings
 * column went back to a natural stack (Kasra's order, Dec 1
 * 2026). The prop stands for any future section that needs a
 * class of its own.
 */
function EditorSection({ title, icon, open, onToggle, testId, bare = false, className, summary, headerControl, pinned = false, lead = false, children }) {
  const panelId = useId();
  return (
    <SectionCard flush={!bare} bare={bare} className={["demo-cta-panel", bare ? "space-y-0" : "", lead ? "demo-cta-section-lead" : "", className].filter(Boolean).join(" ") || undefined} data-testid={testId}>
      {/* One shared header row for every panel (Kasra's approved
          simplification, Dec 10 2026): the title toggle at the left,
          then — while the panel is closed — a short state summary,
          and the panel's own on/off switch where it has one. The
          summary stands outside the toggle button so the button's
          text stays the title alone. A pinned panel wears no
          toggle at all: the title stands plain, with no chevron,
          because the panel never closes. The build-order numbers
          that stood at the row's left (Kasra's order, Dec 12 2026)
          came off on his order, Dec 24 2026 — the titles carry
          the order on their own — and the first card still
          carries a touch more weight (the lead face in
          index.css). */}
      <div className="row-pad flex items-center gap-2">
        {pinned ? (
          <div className="flex min-w-0 items-center gap-2 text-left">
            <GroupLabel as="h2" icon={icon}>{title}</GroupLabel>
          </div>
        ) : (
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={open}
            aria-controls={open ? panelId : undefined}
            className="focus-ring flex min-w-0 items-center gap-2 text-left transition duration-150 hover:bg-[color:var(--indigo-6)]"
          >
            <GroupLabel as="h2" icon={icon}>{title}</GroupLabel>
            <ChevronDown
              className={`h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-200 ${open ? "rotate-180" : ""}`}
            />
          </button>
        )}
        <div className="ml-auto flex min-w-0 items-center gap-3">
          {!open && summary ? (
            <span className="min-w-0 truncate text-sm text-muted-foreground" data-testid="section-state-summary">{summary}</span>
          ) : null}
          {headerControl}
        </div>
      </div>
      {open && <div id={panelId} className="demo-cta-panel-body space-y-3 px-4 pb-3">{children}</div>}
    </SectionCard>
  );
}

/**
 * A section's on/off pick in the unified selection face (the
 * toggle sweep, Kasra's order, Dec 11 2026, built Dec 12 2026):
 * the switch the section headers wore gives way to the one
 * drop-down button, its two options the two states in plain
 * words. The header keeps its standing label beside it, and the
 * change path — the setter and the preview kick on enabling —
 * is exactly the switch's.
 */
function OnOffDropDown({ value, onChange, testId, ariaLabel, label }) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-sm text-muted-foreground">{label}</span>
      <div className="w-24 shrink-0">
        <PickDropDown
          options={[
            { value: "on", label: "On" },
            { value: "off", label: "Off" },
          ]}
          current={value ? "on" : "off"}
          onChange={(next) => onChange(next === "on")}
          testId={testId}
          ariaLabel={ariaLabel}
        />
      </div>
    </div>
  );
}

/** Small caps sub-label for blocks nested inside a group card.
 *
 *  Uses `.eyebrow` rather than re-stating it. A hand-rolled
 *  `text-[11px] uppercase` copy was both a duplicate of an existing primitive
 *  and below the 12px floor design_guidelines.md:94 sets with no exceptions.
 *
 *  ADR 0370: a caller with a natural icon for its block passes it,
 *  and the label renders through the shared GroupLabel — the one
 *  eyebrow face with the icon at its left — so the editor's
 *  sub-labels match the group headings everywhere else. A label
 *  with no natural icon keeps the plain eyebrow.
 */
function SubLabel({ icon, children }) {
  if (icon) return <GroupLabel icon={icon}>{children}</GroupLabel>;
  return <span className="eyebrow block">{children}</span>;
}

function FieldLabel({ children }) {
  return <span className="text-sm text-muted-foreground">{children}</span>;
}

/**
 * The plan's recording note, read back where the footage is added.
 *
 * Review asks "What you record for the demo" and stores the plan's answer as
 * `demo_brief` — a note to the founder, never part of the generated clip. The
 * Demo + CTA editor is the screen where that recording is actually added, so
 * the same sentence rides here as a read-only aside: styling a clip is no time
 * to leave for the Review step to remember what to show. The words match the
 * Review block on purpose, so it is recognisably the same instruction rather
 * than a second, subtly different one.
 *
 * Not editable here: the plan owns this sentence, and Review is where it gets
 * corrected (an editable copy in two places is two sources of truth). Rendered
 * only when the plan actually wrote one — a standalone upload has no plan
 * behind it, and an empty box would read as a missing instruction. Hidden
 * once the second clip is attached: the job it names is done.
 */
function RecordBriefNote({ brief }) {
  return (
    <div className="inset-panel" data-testid="demo-cta-record-brief">
      <GroupLabel icon={Clapperboard}>What the demo should show</GroupLabel>
      <p className="mt-3 text-base leading-relaxed">{brief}</p>
    </div>
  );
}

/**
 * Four-way presentation picker. It once served both clips; since
 * ADR 0374 the base always stands as Real Video, so the picker lives
 * on the added clip alone (`append-mode-*` testids). It wore the
 * one unified slider (Kasra's order, Nov 27 2026) until the toggle
 * sweep (Kasra's order, Dec 11 2026, built Dec 12 2026) converted
 * it to the one drop-down button, like every pick in the app. Its
 * four fixed choices stand whole in the menu — a fixed vocabulary
 * is never dealt down, so every choice stays reachable. The fourth stop (Nov 27
 * 2026, the four-stop rule) is Propped: the phone rests propped on
 * a surface inside the room scene — no hand, not floating — painted
 * by the same painter the preview and the export share.
 */
function StylePicker({ label, hint, value, onChange, prefix }) {
  return (
    <>
      <SubLabel icon={Smartphone}>{label}</SubLabel>
      {hint && <p className="text-sm text-muted-foreground">{hint}</p>}
      <PickDropDown
        options={[
          { value: "floating", label: "Floating Phone" },
          { value: "hand", label: "Hand Holding" },
          { value: "realistic", label: "Real Video" },
          { value: "propped", label: "Propped" },
        ]}
        current={value}
        onChange={onChange}
        testId={prefix.replace(/-$/, "")}
        ariaLabel={label}
      />
    </>
  );
}

/**
 * The joint transition between the base and added clips. One picker, read
 * by the shared painter, so the preview and the export move identically.
 * Four motion trends on the one pick (the unified slider from
 * Nov 27 2026, a drop-down button since the toggle sweep, Dec 12
 * 2026); the saved pick survives reduced motion (when everything
 * parks as cuts), so the motion returns if the setting changes.
 */
function TransitionPicker({ value, onChange }) {
  // The control's title reads "Transition" (Kasra's order,
  // Dec 10 2026) — the shorter name he asked for, on the label
  // and the accessible name alike; the pick itself is unchanged.
  return (
    <>
      <SubLabel icon={Repeat}>Transition</SubLabel>
      <PickDropDown
        options={TRANSITIONS.map((t) => ({ value: t.id, label: t.label }))}
        current={value}
        onChange={onChange}
        testId="transition"
        ariaLabel="Transition"
      />
    </>
  );
}

/** Hand-scene environment pick, one per clip (`prefix` namespaces
 * testids). The one pick (the unified slider from Nov 27 2026, a
 * drop-down button since the toggle sweep, Dec 12 2026): the
 * environments are its options and the button names the picked
 * room; the scene itself still shows in the preview. */
function EnvGrid({ value, onChange, prefix }) {
  return (
    <PickDropDown
      options={ENVIRONMENTS.map((env) => ({ value: env.id, label: env.label }))}
      current={value}
      onChange={onChange}
      testId={`${prefix}env`}
      ariaLabel="Environment"
    />
  );
}

/** Floating-phone backdrop pick, one set per clip — the one unified
 * pick (Kasra's order, Nov 27 2026), the backdrops as its options —
 * a drop-down button since the toggle sweep (Dec 12 2026), its menu
 * carrying the whole fixed set so every backdrop stays reachable. */
function BackgroundPicker({ value, onChange, prefix }) {
  return (
    <div className="space-y-2">
      <SubLabel icon={ImageIcon}>Background</SubLabel>
      <PickDropDown
        options={BACKGROUNDS.map((b) => ({ value: b.id, label: b.label }))}
        current={value}
        onChange={onChange}
        testId={`${prefix}background`}
        ariaLabel="Background"
      />
    </div>
  );
}

/** Floating-phone motion picker — the one unified slider (Kasra's
 * order, Nov 27 2026), the motions as its options — a drop-down
 * button since the toggle sweep (Dec 12 2026), its menu carrying
 * the whole fixed set — writing the same animation ids the chip
 * grid wrote. */
function AnimationPicker({ value, onChange, prefix }) {
  return (
    <div className="space-y-2">
      <SubLabel icon={Sparkles}>Animation</SubLabel>
      <div data-testid={`${prefix}animation-group`}>
        <PickDropDown
          options={ANIMATIONS.map((a) => ({ value: a.id, label: a.label }))}
          current={value}
          onChange={onChange}
          testId={`${prefix}animation`}
          ariaLabel="Animation"
        />
      </div>
    </div>
  );
}



/**
 * A labelled slider with its current value right-aligned in the label row, so
 * the number sits where the eye already is rather than needing a second pass.
 */
function ControlSlider({ label, value, min, max, step, onChange, testId, format }) {
  const display = format ? format(value) : value;
  return (
    // One line: label, slider, value (Kasra's approved simplification,
    // Dec 10 2026) — the slider row of the shared panel skeleton.
    <div className="flex items-center gap-3">
      <span className="w-24 shrink-0">
        <FieldLabel>{label}</FieldLabel>
      </span>
      <Slider
        className="min-w-0 flex-1"
        data-testid={testId}
        value={[value]}
        min={min}
        max={max}
        step={step}
        onValueChange={([next]) => onChange(next)}
      />
      <span className="w-14 shrink-0 text-right font-mono text-xs tabular-nums text-foreground">{display}</span>
    </div>
  );
}

/**
 * One-tap text-size presets beside the fine slider. S/M/L map onto the same
 * 70–130% scale the slider drives, so the preview, the export and the
 * remembered prefs all follow without a second path. A preset reads pressed
 * only when the slider sits exactly on it — a dragged value in between
 * presses nothing, which is the truth.
 */
const SCALE_PRESETS = [
  { id: "s", label: "S", value: 0.85 },
  { id: "m", label: "M", value: 1 },
  { id: "l", label: "L", value: 1.15 },
];

function ScalePresets({ value, onChange, testPrefix, ariaLabel }) {
  return (
    <div className="flex items-center gap-2" role="group" aria-label={ariaLabel}>
      {SCALE_PRESETS.map((p) => {
        const active = Math.abs(value - p.value) < 1e-9;
        return (
          <button
            key={p.id}
            type="button"
            data-testid={`${testPrefix}-${p.id}`}
            onClick={() => onChange(p.value)}
            aria-pressed={active}
            className={`focus-ring flex-1 rounded-xl border px-3 py-2 text-sm transition-colors ${
              active
                ? "border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)] text-foreground"
                : "border-[color:var(--hairline)] text-muted-foreground hover:border-[color:var(--hairline-strong)]"
            }`}
          >
            {p.label}
          </button>
        );
      })}
    </div>
  );
}

function ResetButton({ onClick, children, testId }) {
  return (
    <button
      type="button"
      data-testid={testId}
      onClick={onClick}
      className="focus-ring rounded text-sm text-muted-foreground underline-offset-2 transition duration-150 hover:text-foreground hover:underline"
    >
      {children || "Reset"}
    </button>
  );
}

/**
 * Up/down stepper for overlay copy. Hook and end-card text travel vertically
 * only, so this is the keyboard- and touch-accessible path beside vertical
 * drag: one tap moves 1% of canvas height, Shift+tap jumps 5%.
 */
function VerticalNudge({ label, onNudge, upTestId, downTestId }) {
  const btn =
    "rounded-lg border border-[color:var(--hairline)] p-1.5 text-muted-foreground transition hover:border-[color:var(--hairline-strong)] hover:text-foreground focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--brand-indigo)]/40";
  return (
    <div className="flex shrink-0 items-center gap-1" role="group" aria-label={label}>
      <button
        type="button"
        data-testid={upTestId}
        title="Move up (Shift: larger step)"
        aria-label={`${label}: move up`}
        onClick={(e) => onNudge(-(e.shiftKey ? 0.05 : 0.01))}
        className={btn}
      >
        <ChevronUp className="h-4 w-4" />
      </button>
      <button
        type="button"
        data-testid={downTestId}
        title="Move down (Shift: larger step)"
        aria-label={`${label}: move down`}
        onClick={(e) => onNudge(e.shiftKey ? 0.05 : 0.01)}
        className={btn}
      >
        <ChevronDown className="h-4 w-4" />
      </button>
    </div>
  );
}

/**
 * A transport control: a real 44px target with a tooltip.
 *
 * These were 28px text buttons, which is below the 44px touch guideline and
 * hard to hit while watching the preview. The size is on the button rather than
 * an icon so the whole square is the hit area.
 */
function TransportButton({ label, onClick, disabled, children, testId, variant = "default" }) {
  const button = (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      data-testid={testId}
      aria-label={label}
      className={`flex h-11 w-11 shrink-0 items-center justify-center border transition duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--brand-indigo)]/40 disabled:pointer-events-none disabled:opacity-40 ${
        variant === "accent"
          ? "rounded-full border-transparent bg-[color:var(--brand-indigo)] text-white shadow-md hover:brightness-110"
          : "rounded-xl border-[color:var(--hairline)] bg-secondary/40 text-foreground hover:border-[color:var(--hairline-strong)] hover:bg-secondary/60"
      }`}
    >
      {children}
    </button>
  );
  return (
    <Tooltip>
      <TooltipTrigger asChild>{button}</TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}

/**
 * One entrance grid for both overlays: hook text and end card render the
 * same shared OVERLAY_ANIMS catalog through this component, parameterized
 * by selected value, setter, testid namespace and group label — so a change
 * to entrance layout lands once, not twice.
 *
 * Three columns with no narrow-width guard: the text-sm labels were measured
 * live fitting without wrap or overflow at phone width, unlike the
 * background chips. No Classic/Bold grouping either: with twenty entrances
 * the headers would add back the rows the third column saves.
 */
function EntranceGrid({ value, onChange, testPrefix, ariaLabel }) {
  return (
    <div className="grid grid-cols-3 gap-2" role="group" aria-label={ariaLabel}>
      {OVERLAY_ANIMS.map((a) => (
        <button
          key={a.id}
          type="button"
          data-testid={`${testPrefix}-${a.id}`}
          onClick={() => onChange(a.id)}
          aria-pressed={value === a.id}
          className={`focus-ring rounded-xl border px-3 py-2 text-left text-sm transition-colors ${
            value === a.id
              ? "border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)] text-foreground"
              : "border-[color:var(--hairline)] text-muted-foreground hover:border-[color:var(--hairline-strong)]"
          }`}
        >
          {a.label}
        </button>
      ))}
    </div>
  );
}

/**
 * Collapsible wrapper for everything from the entrance picker down: the
 * twenty entrances plus text size, accent where it lives, and the rest of
 * the section. Collapsed by default; laid out flat it all pushes the section
 * tall, which is why it collapses. Collapsed, the summary still names the
 * current entrance so the choice stays visible. Controlled <details> keeps
 * every control in the DOM, with the parent owning the single open disclosure.
 * The "Customize" label names the group: it stands at the
 * LEFT above the whole select row the disclosure sits in
 * (Kasra's order, Dec 11 2026 — every section head stands at
 * the left, in both the Opening text row and the End Card
 * row), and the summary below it names the current entrance.
 */
/**
 * The disclosure triggers below are native <summary> elements, which some
 * accessibility trees expose as disclosure triangles without a clickable
 * reference. The button role (plus expanded state) fixes the exposure; state
 * stays with the parent-owned disclosure, so this changes operability, not
 * behavior. Keyboard activation is Enter, which fires click natively and
 * reaches onToggle through the existing handler. Space is deliberately left
 * alone: the global playback shortcut owns Space everywhere outside text
 * entry, and swallowing it here would break preview transport (enforced by
 * the "Font & Animation close each other" smoke check).
 */
function AnimDisclosure({ testId, currentLabel, open, onToggle, children }) {
  const panelId = useId();
  return (
    <div className="space-y-2">
      <details open={open} data-testid={testId} className="group rounded-xl border border-[color:var(--hairline)] bg-secondary/40 px-3 py-1.5">
        <summary onClick={(event) => { event.preventDefault(); onToggle(); }} role="button" tabIndex={0} aria-expanded={open} aria-controls={panelId} className="focus-ring flex cursor-pointer list-none items-center justify-between gap-2 py-1 text-sm text-muted-foreground [&::-webkit-details-marker]:hidden">
          <span>Animation · <span className="text-foreground">{currentLabel}</span></span>
          <ChevronDown className="h-4 w-4 shrink-0 transition-transform duration-200 group-open:rotate-180" />
        </summary>
        <div id={panelId} className="space-y-5 pb-1 pt-3">
          {children}
        </div>
      </details>
    </div>
  );
}

/**
 * Collapsible wrapper for the font tile grid, mirroring AnimDisclosure:
 * collapsed by default, summary names the current face, and opening this
 * closes Animation through the same parent-owned disclosure state.
 */
function FontDisclosure({ testId, groupLabel, currentLabel, open, onToggle, children }) {
  const panelId = useId();
  return (
    <div className="space-y-2">
      <details open={open} data-testid={testId} className="group rounded-xl border border-[color:var(--hairline)] bg-secondary/40 px-3 py-1.5">
        <summary onClick={(event) => { event.preventDefault(); onToggle(); }} role="button" tabIndex={0} aria-expanded={open} aria-controls={panelId} className="focus-ring flex cursor-pointer list-none items-center justify-between gap-2 py-1 text-sm text-muted-foreground [&::-webkit-details-marker]:hidden">
          <span>Font · <span className="text-foreground">{currentLabel}</span></span>
          <ChevronDown className="h-4 w-4 shrink-0 transition-transform duration-200 group-open:rotate-180" />
        </summary>
        <div id={panelId} className="pb-1 pt-3" role="group" aria-label={groupLabel}>
          {children}
        </div>
      </details>
    </div>
  );
}

/**  * Accent swatch picker, shared by Opening text and End Card. One global
 * accent colors both the hook text line and the end-card handle chip, so
 * both sections offer the same control rather than one hiding it from the
 * other. `testPrefix` keeps the two instances' testids distinct.
 */
/**
 * The one fixed-size swatch row both colour pickers render: the
 * seven ACCENT_SWATCHES at 40px, fixed — never a stretchy grid.
 * One definition stands in the source for every seat, which is
 * what the smoke suite's swatch pin counts.
 */
function SwatchRow({ testPrefix, label, selected, onPick }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {ACCENT_SWATCHES.map((c) => (
        <button
          key={c}
          type="button"
          data-testid={`${testPrefix}-${c.replace("#", "")}`}
          onClick={() => onPick(c)}
          style={{ background: c }}
          aria-label={`${label} ${c}`}
          aria-pressed={selected === c}
          className={`focus-ring h-10 w-10 shrink-0 rounded-full border-2 transition duration-150 ${
            selected === c
              ? "border-[color:var(--brand-indigo)] ring-2 ring-[color:var(--indigo-45)]"
              : "border-[color:var(--hairline)] hover:border-[color:var(--hairline-strong)]"
          }`}
        />
      ))}
    </div>
  );
}

function AccentPicker({ testPrefix, accent, onAccentChange }) {
  return (
    <div className="space-y-2">
      <SubLabel icon={Palette}>Accent</SubLabel>
      <SwatchRow testPrefix={testPrefix} label="Accent" selected={accent} onPick={onAccentChange} />
    </div>
  );
}

/**
 * Font colour swatch picker, standing directly under the accent
 * picker at every seat the accent stands (Kasra's order, Dec 15
 * 2026, approved from the mockup): the same seven swatches, but
 * this pick paints the letters only — the underline and the
 * handle chip stay the accent's. Unlike the accent it may stand
 * unset (""), which is where every look saved before the pick
 * existed stands: unset paints exactly what the accent recipe
 * painted before. Tapping the standing swatch again returns the
 * pick to unset.
 */
function FontColourPicker({ testPrefix, fontColor, onFontColorChange }) {
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <SubLabel icon={Type}>Font colour</SubLabel>
        <span
          aria-hidden="true"
          className="rounded-full border px-1.5 py-0.5 text-xs font-semibold uppercase tracking-[0.08em]"
          style={{ color: "#c8ff2e", borderColor: "#3d4a1e" }}
        >
          New
        </span>
      </div>
      <SwatchRow
        testPrefix={testPrefix}
        label="Font colour"
        selected={fontColor}
        onPick={(c) => onFontColorChange(fontColor === c ? "" : c)}
      />
    </div>
  );
}

/**
 * The native Product Demo + CTA editor.
 *
 * Behavior is a faithful port of the standalone app: same defaults, ranges,
 * keyframe semantics, canvas math, overlay timing and export pipeline. What
 * changed is the shell around it:
 *
 * - The input is the finished HookForge generation, fetched and pinned as a
 *   Blob on mount. No download, no upload, no second app.
 * - The export is saved straight into History as a child of that generation.
 *   That save is the path: the Export ready card's own video Download
 *   button was removed (Kasra's order, Dec 9 2026), and the finished
 *   video is taken from History. The button returned a day later
 *   (Kasra's order, Dec 10 2026) under its full-video name, beside
 *   the cover button, delivering the export blob this card holds.
 * - The file picker is the original import path, preserved. Entered from a
 *   Hook + Story it is a fallback that swaps the source for this edit; entered
 *   from the sidebar with no generation it is the whole input, and the export
 *   is saved standalone. Either way it never creates a Hook + Story.
 */
export function DemoCtaEditor({ generation = null, sourceUrl = null, onSaved, draftOwner = "anonymous" }) {
  // A programmatic scroll cannot be switched off by a Tailwind motion-reduce
  // variant, so the preference is read here and honoured in JS.
  const reduceMotion = useReducedMotionPreference();
  // Base clip & look stands open always (Kasra's order, Dec 24
  // 2026): it is the panel's input, and a collapsed input only hid
  // the clip everything else describes. Among the other four
  // groups at most ONE is open at a time — eleven groups open at
  // once made the settings column taller than the video they were
  // describing, and the preview shrank to fit a wall of controls.
  //
  // Which of the four is still remembered across visits: this is a
  // workspace, not a form, and re-opening a different group over
  // whatever someone was tuning is the same friction as before,
  // just inverted. A stored value can never close Base clip &
  // look: the read forces it open whatever the store carries, so
  // a state saved before this ruling cannot resurrect a collapsed
  // base group.
  const [openSections, setOpenSections] = useState(() => {
    const raw = (() => {
      try {
        return window.localStorage.getItem(SECTIONS_KEY);
      } catch {
        return null;
      }
    })();
    if (!raw) return baseAlwaysOpen(null);
    try {
      const saved = JSON.parse(raw);
      if (!saved || typeof saved !== "object") return baseAlwaysOpen(null);
      return baseAlwaysOpen(SECTION_ORDER.slice(1).find((k) => saved[k]) || null);
    } catch {
      // Private mode, quota, or malformed JSON. The default is a fine answer.
      return baseAlwaysOpen(null);
    }
  });
  const [openDisclosure, setOpenDisclosure] = useState(null);
  const toggleDisclosure = (key) => setOpenDisclosure((current) => current === key ? null : key);
  const historyPanelId = useId();
  const toggleSection = useCallback((key) => {
    // Base clip & look has no toggle: it stands open always (Dec 24
    // 2026) and its header is not a button, so this guard only keeps
    // the state honest if a caller ever asks.
    if (key === "source") return;
    setOpenSections((prev) => {
      // Clicking the open group closes it. None of the four open is
      // a valid state, the same as Radix's `type="single"` +
      // `collapsible`; Base clip & look stands open either way.
      const next = baseAlwaysOpen(prev[key] ? null : key);
      try {
        window.localStorage.setItem(SECTIONS_KEY, JSON.stringify(next));
      } catch {
        // Nothing to do: persistence is a convenience, not the feature.
      }
      return next;
    });
  }, []);

  const [videoUrl, setVideoUrl] = useState(null);
  const [baseMedia, setBaseMedia] = useState(null);
  const [draftReady, setDraftReady] = useState(false);
  const [draftLoadError, setDraftLoadError] = useState(null);
  const restoredDraftRef = useRef(false);
  const draftKey = `${draftOwner}:${generation?.id || "standalone"}`;
  // Name of a founder-supplied file, so the upload control can show what is
  // actually loaded rather than an anonymous "replace" affordance.
  const [sourceFileName, setSourceFileName] = useState("");
  const [sourceReplaced, setSourceReplaced] = useState(false);
  const [loadingSource, setLoadingSource] = useState(true);
  const [videoMeta, setVideoMeta] = useState(null);
  // Where each clip's used run begins. One number per clip, read through
  // clipWindow everywhere so the preview, the overlay windows and the export
  // can never disagree about which frame the clip opens on.
  const [editFraming, setEditFraming] = useState({ scale: DEFAULTS.videoScale, offX: DEFAULTS.videoOffsetX, offY: DEFAULTS.videoOffsetY, handZoom: DEFAULTS.handZoom, handPanX: DEFAULTS.handPanX, handPanY: DEFAULTS.handPanY, phoneScale: DEFAULTS.scale });
  const [baseStart, setBaseStart] = useState(0);
  const [appendStart, setAppendStart] = useState(0);
  const baseStartRef = useRef(baseStart);
  baseStartRef.current = baseStart;
  const [baseEnd, setBaseEnd] = useState(null);
  const [appendEnd, setAppendEnd] = useState(null);
  const baseWindow = clipWindow(videoMeta?.d, baseStart, undefined, baseEnd);
  const baseDuration = baseWindow.duration;
  // Selectable device frame (Option 3: Phones, Portrait Browser Card, and
  // Landscape Desktop Browser / Desktop Monitor). Defaults to S24 Ultra.
  const [device, setDevice] = useState(DEFAULTS.device);
  const preset = "tiktok";
  const [bg, setBg] = useState(DEFAULTS.bg);
  const [anim, setAnim] = useState(DEFAULTS.anim);
  const [scale, setScale] = useState(DEFAULTS.scale);
  const [mockupStretchY, setMockupStretchY] = useState(DEFAULTS.mockupStretchY);
  const [videoFit, setVideoFit] = useState(DEFAULTS.videoFit);
  const [videoScale, setVideoScale] = useState(DEFAULTS.videoScale);
  const [videoOffsetX, setVideoOffsetX] = useState(DEFAULTS.videoOffsetX);
  const [videoOffsetY, setVideoOffsetY] = useState(DEFAULTS.videoOffsetY);
  const [recording, setRecording] = useState(false);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(null);
  const [saveError, setSaveError] = useState(null);
  const [projectCoverText, setProjectCoverText] = useState("");
  const [coverBusy, setCoverBusy] = useState(false);
  const [coverError, setCoverError] = useState(null);
  // The frame cover edit (Kasra's order, Dec 17 2026): clicking
  // the painted cover words on the Export phone opens an editor
  // over the frame; its draft starts from the standing line, and
  // a save writes the one resolved cover value (see
  // saveFrameCover below), so the frame, the card's cover line
  // and the cover download can never hold different words.
  const [frameCoverEditing, setFrameCoverEditing] = useState(false);
  const [frameCoverDraft, setFrameCoverDraft] = useState("");
  const [frameCoverBusy, setFrameCoverBusy] = useState(false);
  const [frameCoverError, setFrameCoverError] = useState(null);
  // The press record the frame edit's click reads (see
  // handleFrameCoverWordsClick below): the cover drag's handlers
  // record every press on the phone seat, and a press that
  // travels past the slop marks itself a drag — recorded apart
  // from the drag state itself, so the click/drag separation
  // holds even where the drag's own measure cannot run.
  const coverPressRef = useRef(null);
  // The Export ready cover still (Kasra's order, Dec 10 2026): the
  // card's preview is the cover itself — one still frame of the
  // finished video with the cover text painted on it, never a
  // playing video. coverTime is the frame's seat in the video:
  // the auto-pick names it first, and the founder can move it with
  // the frame slider. coverStill is the built image at that seat
  // ({ url, blob, key }): the preview shows its url and the cover
  // download delivers its blob, so the image taken is the image
  // shown. The key names every input the still was built from —
  // a changed input rebuilds instead of delivering a stale still.
  const [coverTime, setCoverTime] = useState(null);
  const [coverStill, setCoverStill] = useState(null);
  const [error, setError] = useState(null);
  const [viewMode, setViewMode] = useState(DEFAULTS.viewMode);
  const [envBg, setEnvBg] = useState(DEFAULTS.envBg);
  const [screenX, setScreenX] = useState(DEFAULT_SCREEN.x);
  const [screenY, setScreenY] = useState(DEFAULT_SCREEN.y);
  const [screenW, setScreenW] = useState(DEFAULT_SCREEN.w);
  const [screenH, setScreenH] = useState(DEFAULT_SCREEN.h);
  const [handZoom, setHandZoom] = useState(DEFAULTS.handZoom);
  const [handPanX, setHandPanX] = useState(DEFAULTS.handPanX);
  const [handPanY, setHandPanY] = useState(DEFAULTS.handPanY);
  const [hookEnabled, setHookEnabled] = useState(DEFAULTS.hookEnabled);
  const [hookText, setHookText] = useState(DEFAULTS.hookText);
  const [openingProfileId, setOpeningProfileId] = useState(generation?.brand_profile_id || null);
  const openingMessages = useOpeningMessages({ profileId: openingProfileId, text: hookText, onText: setHookText });
  // The library pop-up's app when no app is attached. Uploads live
  // under their app, so a session that pins no render — the sidebar's
  // Add Demo route, a blank standalone editor — left openingProfileId
  // null and the pop-up dead-ended on "no app is attached", with the
  // founder's own uploads standing in the library unreachable. The
  // Assets page opened the same bare way answers "which app" with
  // the standing resolution (lib/profileSelection): the remembered
  // app, else the newest approved, else the newest. The pop-up reads
  // through that same answer, and only the pop-up: a pick fetches
  // the asset's own bytes and lands like any device add, while the
  // opening messages and the ADR 0274 filing keep reading
  // openingProfileId itself, so a standalone session still suggests
  // nothing per-app and files nothing. With no app on file at all
  // the resolution is empty and the pop-up keeps its honest face.
  const [standaloneLibraryProfileId, setStandaloneLibraryProfileId] = useState(null);
  useEffect(() => {
    if (openingProfileId) return undefined;
    let cancelled = false;
    api
      .getAppProfiles()
      .then((data) => {
        if (cancelled) return;
        const resolved = resolveActiveProfileId({
          rememberedId: readCurrentAppId(),
          profiles: data?.profiles || [],
        });
        if (resolved) setStandaloneLibraryProfileId(resolved);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [openingProfileId]);
  const libraryProfileId = openingProfileId || standaloneLibraryProfileId;
  const [hookDuration, setHookDuration] = useState(DEFAULTS.hookDuration);
  const [hookOffsetX, setHookOffsetX] = useState(DEFAULTS.hookOffsetX);
  const [hookOffsetY, setHookOffsetY] = useState(DEFAULTS.hookOffsetY);
  const [ctaEnabled, setCtaEnabled] = useState(DEFAULTS.ctaEnabled);
  const [ctaHeadline, setCtaHeadline] = useState(DEFAULTS.ctaHeadline);
  const [ctaHandle, setCtaHandle] = useState(DEFAULTS.ctaHandle);
  const [ctaDuration, setCtaDuration] = useState(DEFAULTS.ctaDuration);
  const [ctaOffsetX, setCtaOffsetX] = useState(DEFAULTS.ctaOffsetX);
  const [ctaOffsetY, setCtaOffsetY] = useState(DEFAULTS.ctaOffsetY);
  // Scope for remembered overlay taste. Resolved once at mount: the editor
  // remounts per route, and reseeding mid-edit would clobber live changes.
  const overlayScope = generation?.brand_profile_id || "global";
  // Overlay taste lives in useOverlayTaste: same values, setters and
  // helpers as the inline state it replaces, so everything below reads
  // unchanged. Copy text stays here; variant picks report back through
  // the callbacks.
  const {
    overlayAccent, setOverlayAccent,
    captionFont, setCaptionFont,
    ctaFont, setCtaFont,
    captionAnim, setCaptionAnim,
    ctaAnim, setCtaAnim,
    captionScale, setCaptionScale,
    ctaScale, setCtaScale,
    textStyle, setTextStyle,
    overlayFontColor, setOverlayFontColor,
    coverFont, setCoverFont,
    coverAccent, setCoverAccent,
    coverFontColor, setCoverFontColor,
    coverScale, setCoverScale,
    coverOffsetSteps, setCoverOffsetSteps,
    ctaVariants, setCtaVariants, activeCtaVariant, setActiveCtaVariant,
    updateCtaHeadline, surpriseCtaVariant,
    customLookPresets,
    allLookPresets,
    newLookName, setNewLookName,
    reviewedLookKey, setReviewedLookKey,
    savedLookNotice,
    lookReviewKey, canReviewLook, lookReviewed, canSaveLook,
    isLookPresetActive, applyLookPreset,
    handleSaveLookPreset, handleDeleteLookPreset,
  } = useOverlayTaste({
    overlayScope,
    videoUrl,
    clipDuration: baseDuration,
    recording,
    onCtaHeadline: setCtaHeadline,
  });
  const [ctaTimingMode, setCtaTimingMode] = useState("custom");
  const [storyEnabled, setStoryEnabled] = useState(false);
  const [storyText, setStoryText] = useState("");
  const [storyTiming, setStoryTiming] = useState({ start: 0, end: null });
  const [storyOffsetY, setStoryOffsetY] = useState(0);
  const storyWindow = resolveStoryWindow({
    clipDuration: baseDuration,
    hookEnabled, hookDuration, ctaEnabled, ctaDuration, ctaTimingMode,
    ...storyTiming,
  });
  const { start: storyStart, end: storyEnd, available: storyAvailable } = storyWindow;
  // Resolve against the current trim without rewriting the user's timing;
  // undoing a trim must restore the earlier story window too.
  const selectCtaTimingPreset = (presetId) => {
    setCtaTimingMode(presetId);
    // "Full" fills the clip the card paints over: the appended clip when a
    // second clip exists, otherwise the base.
    const dur = appendMeta ? appendDuration : baseDuration;
    if (presetId === "last2") {
      setCtaDuration(2);
    } else if (presetId === "last3") {
      setCtaDuration(3);
    } else if (presetId === "full") {
      setCtaDuration(dur > 0 ? Math.min(RANGES.ctaDuration.max, Math.max(RANGES.ctaDuration.min, Number(dur.toFixed(1)))) : RANGES.ctaDuration.max);
    }
  };


  const {
    zoomKeyframes,
    setZoomKeyframes,
    zoomKeyframesRef,
    sortedKeyframes,
    clearZoomKeyframes,
  } = useZoomKeyframes();

  // Optional second segment. The preview hook owns sequence transport;
  // export decodes both sources on the same joined timeline.
  const [appendUrl, setAppendUrl] = useState(null);
  const [appendMeta, setAppendMeta] = useState(null);
  const appendWindow = clipWindow(appendMeta?.d, appendStart, undefined, appendEnd);
  const appendDuration = appendWindow.duration;
  const [appendMode, setAppendMode] = useState("realistic");
  // The added clip keeps its own look: background, motion and hand scene
  // start from the same defaults as the base but diverge independently.
  // The zoom locks stay the base's — one lock timeline across the cut —
  // but the framing the locks resolve is no longer shared: each clip
  // carries its own fine-tune framing (ADR 0266) as well as its own
  // video crop — fit, zoom and offsets (ADR 0164), the added clip's
  // blocks in its group below.
  const [appendBg, setAppendBg] = useState(DEFAULTS.bg);
  const [appendAnim, setAppendAnim] = useState(DEFAULTS.anim);
  const [appendEnv, setAppendEnv] = useState(DEFAULTS.envBg);
  const [appendOverlays, setAppendOverlays] = useState(false);
  // The joint transition: whip pan until the founder picks a trend. Read by
  // the shared painter, so preview and export can never disagree about it.
  // The pick is kept even under reduced motion (when strobes park as cuts),
  // so the motion returns if the setting changes.
  const [transition, setTransition] = useState(DEFAULTS.transition);
  // Per-clip audio: each segment mutes independently in preview and
  // export. Export keeps the segment's video length and writes silence
  // for a muted clip, so the join never shifts.
  const [baseMuted, setBaseMuted] = useState(false);
  const [appendMuted, setAppendMuted] = useState(false);
  // The added clip's own Video crop (ADR 0164): fit, zoom and offsets with
  // the same defaults as the base's block, held apart from it. The base's
  // zoom rides its lock timeline; this is a fixed treatment for the added
  // segment, and the painter resolves the two per segment.
  const [appendVideoFit, setAppendVideoFit] = useState(DEFAULTS.videoFit);
  const [appendVideoScale, setAppendVideoScale] = useState(DEFAULTS.videoScale);
  const [appendVideoOffsetX, setAppendVideoOffsetX] = useState(DEFAULTS.videoOffsetX);
  const [appendVideoOffsetY, setAppendVideoOffsetY] = useState(DEFAULTS.videoOffsetY);
  // The added clip's own Fine-tune framing (ADR 0266): phone size, hand
  // size & position, mockup height and screen position, mirroring the
  // base's disclosure group for group with the same defaults. The
  // base's framing rides its zoom-lock timeline; this is a fixed
  // treatment in plain state, the way the added clip's crop is held,
  // and the painter resolves the two per segment. The screen rect is
  // the added clip's own — the base's rect governs the base hand shot
  // alone, and a draft saved before these fields existed restores them
  // to the defaults below.
  const [appendScale, setAppendScale] = useState(DEFAULTS.scale);
  const [appendHandZoom, setAppendHandZoom] = useState(DEFAULTS.handZoom);
  const [appendHandPanX, setAppendHandPanX] = useState(DEFAULTS.handPanX);
  const [appendHandPanY, setAppendHandPanY] = useState(DEFAULTS.handPanY);
  const [appendMockupStretchY, setAppendMockupStretchY] = useState(DEFAULTS.mockupStretchY);
  const [appendScreenX, setAppendScreenX] = useState(DEFAULT_SCREEN.x);
  const [appendScreenY, setAppendScreenY] = useState(DEFAULT_SCREEN.y);
  const [appendScreenW, setAppendScreenW] = useState(DEFAULT_SCREEN.w);
  const [appendScreenH, setAppendScreenH] = useState(DEFAULT_SCREEN.h);
  const [appendName, setAppendName] = useState("");
  const [appendError, setAppendError] = useState(null);
  const appendVideoRef = useRef(null);
  const appendObjectUrlRef = useRef(null);
  const appendInputRef = useRef(null);
  // The second slot's media: one ordered sequence of entries, clips and
  // stills mixed (see appendSequence.js). The draft stores the entries
  // (their blobs ride the same IndexedDB draft as the base clip's
  // bytes); everything playback-shaped is derived from them and never
  // stored — a lone clip's object URL and mounted element, a stills
  // run's decoded images and its virtual player (ADR 0237), a mixed
  // sequence's probed clips and its sequence player. The order of the
  // entries is the order the preview plays and the export encodes.
  const [appendItems, setAppendItems] = useState([]);
  const appendItemsRef = useRef([]);
  appendItemsRef.current = appendItems;
  const appendShape = appendShapeOf(appendItems);
  const singleAppendVideo = appendShape === "single" ? appendItems[0] : null;
  const appendImageEntries = appendShape === "images" ? appendItems : null;
  const appendMixedEntries = appendShape === "mixed" ? appendItems : null;
  const appendDrawablesRef = useRef([]);
  const appendDrawableCacheRef = useRef(new Map());
  const appendMixedDrawablesRef = useRef([]);
  const appendMixedCacheRef = useRef(new Map());
  const appendProbedRef = useRef(new Map());
  const appendPlayerRef = useRef(null);
  const appendPlayerKindRef = useRef(null);
  const appendScratchRef = useRef(null);
  const appendImagesInputRef = useRef(null);
  const appendSingleIdRef = useRef(null);
  // Probed dimensions of the mixed sequence's clips, by entry id — the
  // sequence list reads each clip's length from here once its probe
  // lands; before that the row simply carries no length yet.
  const [appendVideoMeta, setAppendVideoMeta] = useState({});
  // Which slot the library pop-up is serving, or null while it is shut.
  const [pickerSlot, setPickerSlot] = useState(null);
  // ADR 0274: the draft entries already filed into the Assets library, by
  // entry id. A ref, not draft state — filing is a side effect of adding,
  // not part of the edit — so undo, redo, and draft restore never re-file
  // an entry, and the draft snapshot (and its parity check) is untouched.
  const librarySentRef = useRef(new Set());
  const reduceMotionRef = useRef(reduceMotion);
  reduceMotionRef.current = reduceMotion;

  // Preview transport + scoped replay + frame painting live in
  // usePreviewLoop; the editor only reads the playhead and calls the
  // transport helpers. Zoom editing stays here and works through the
  // refs/helpers the hook owns.
  const {
    videoRef, previewCanvasRef,
    isPlaying, setIsPlaying,
    previewMuted, setPreviewMuted, togglePreviewMuted,
    currentTime, setCurrentTime,
    isSeeking, setIsSeeking,
    startScopedPreview, ensureScopedPreview, startTransitionPreview,
    togglePlayPause, handleSeek,
    cancelScopedReplay, dirtyRef,
    showZoomValues, zoomValuesAt,
    editingZoomRef, liveZoomRef,
    paintFrameRef, kickPreviewRef, isExportingRef, activeVideoRef,
  } = usePreviewLoop({
    device, preset, mockupStretchY, scale, videoMeta, bg, anim,
    baseStart, appendStart, baseEnd, appendEnd,
    videoFit, videoScale, videoOffsetX, videoOffsetY,
    appendVideoFit, appendVideoScale, appendVideoOffsetX, appendVideoOffsetY,
    appendScale, appendHandZoom, appendHandPanX, appendHandPanY, appendMockupStretchY,
    appendScreenX, appendScreenY, appendScreenW, appendScreenH,
    viewMode, envBg, screenX, screenY, screenW, screenH,
    handZoom, handPanX, handPanY,
    appendUrl, appendMeta, appendMode, appendBg, appendAnim, appendEnv, appendVideoRef, appendOverlays,
    transition, reduceMotion,
    baseMuted, appendMuted,
    hookEnabled, hookText, hookDuration, hookOffsetX, hookOffsetY,
    storyEnabled, storyAvailable, storyText, storyStart, storyEnd, storyOffsetY,
    ctaEnabled, ctaHeadline, ctaHandle, ctaDuration, ctaTimingMode, ctaOffsetX, ctaOffsetY,
    overlayAccent, overlayFontColor, captionFont, ctaFont, captionAnim, ctaAnim,
    captionScale, ctaScale, textStyle,
    fontStack,
    zoomKeyframes, zoomKeyframesRef,
    setVideoScale, setVideoOffsetX, setVideoOffsetY,
    setHandZoom, setHandPanX, setHandPanY, setScale,
  });


  // The one file input, referenced so the empty frame's upload button can
  // drive it. Two inputs would mean two sources of truth and a duplicate
  // `data-testid` for the same control.
  const fileInputRef = useRef(null);
  const sourceObjectUrlRef = useRef(null);
  const resultObjectUrlRef = useRef(null);

  // Export recording, MP4 validation and History save live in
  // useExportFlow (with failure history via useExportErrors); the editor
  // only calls the two actions and reads the outcome states it owns.
  const { saveExport, exportVideo, exportErrors, clearExportErrors } = useExportFlow({
    generation, onSaved, owner: draftOwner,
    videoUrl, videoMeta, device, preset, viewMode, appendMode, envBg, appendEnv,
    appendUrl, appendMeta, appendVideoRef, baseMuted, appendMuted,
    appendItems, reduceMotion,
    baseStart, appendStart, baseEnd, appendEnd,
    captionFont, ctaFont, fontStack,
    videoRef, activeVideoRef, paintFrameRef, isExportingRef, dirtyRef, kickPreviewRef,
    resultObjectUrlRef,
    setIsPlaying,
    setRecording, setProgress, setResult,
    setSaving, setSaved, setSaveError, setError,
  });
  const latestExportError = exportErrors[exportErrors.length - 1] || null;

  // Retire the second slot's derived playback state: whichever virtual
  // player stands (the stills player or the mixed sequence player), its
  // decoded drawables and their object URLs, and the mixed sequence's
  // probed clip elements. The append element ref only ever holds a
  // player when a sequence owns the slot, so a mounted clip element is
  // never mistaken for it (a player alone answers frameCanvas).
  const retireAppendPlayback = () => {
    if (appendPlayerRef.current) {
      appendPlayerRef.current.dispose();
      appendPlayerRef.current = null;
    }
    appendPlayerKindRef.current = null;
    if (appendVideoRef.current && typeof appendVideoRef.current.frameCanvas === "function") {
      appendVideoRef.current = null;
    }
    appendDrawableCacheRef.current.forEach((rec) => URL.revokeObjectURL(rec.url));
    appendDrawableCacheRef.current.clear();
    appendDrawablesRef.current = [];
    appendMixedCacheRef.current.forEach((rec) => {
      URL.revokeObjectURL(rec.url);
      rec.video?.pause?.();
    });
    appendMixedCacheRef.current.clear();
    appendMixedDrawablesRef.current = [];
    appendProbedRef.current.clear();
  };

  // Keep a mixed sequence's clip elements in step with the sequence
  // player's clock: the element under the playhead plays (or rests,
  // parked on the exact frame, while the player is paused), a drifted
  // element is re-seeked, and every other element stays paused. Reads
  // refs only, so the player created once in the effect below can call
  // the first copy of this closure forever.
  const syncMixedVideo = (time, playing) => {
    const at = appendItemAt(appendItemsRef.current, appendProbedRef.current, time);
    appendMixedCacheRef.current.forEach((rec, id) => {
      if (!rec.video) return;
      const active = Boolean(at) && at.item?.id === id && at.item?.kind === "video";
      if (!active) {
        if (!rec.video.paused) rec.video.pause();
        return;
      }
      if (Math.abs((rec.video.currentTime || 0) - at.local) > 0.3) {
        try {
          rec.video.currentTime = at.local;
        } catch {
          // A not-yet-seekable element corrects itself on the next tick.
        }
      }
      if (playing && rec.video.paused) rec.video.play().catch(() => {});
      if (!playing && !rec.video.paused) rec.video.pause();
    });
  };

  // A sequence that shrinks back to one clip — or to nothing — hands
  // the slot back to the real element (or to nobody): the virtual
  // player and its derived state retire, whatever path shrank it.
  useEffect(() => {
    if (appendShape === "empty" || appendShape === "single") retireAppendPlayback();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [appendShape]);

  // A lone clip in the sequence plays through the real element, exactly
  // as the second clip always did: its object URL stands in appendUrl,
  // the mounted element probes itself, and the transport owns it. The
  // URL follows the entry's identity, so a library stamp landing on the
  // entry (a new object, the same id) never remounts the element.
  useEffect(() => {
    const entry = singleAppendVideo;
    if (!entry) {
      if (appendSingleIdRef.current !== null) {
        appendSingleIdRef.current = null;
        if (appendObjectUrlRef.current) URL.revokeObjectURL(appendObjectUrlRef.current);
        appendObjectUrlRef.current = null;
        setAppendUrl(null);
        setAppendMeta(null);
      }
      return undefined;
    }
    if (appendSingleIdRef.current === entry.id) return undefined;
    appendSingleIdRef.current = entry.id;
    if (appendObjectUrlRef.current) URL.revokeObjectURL(appendObjectUrlRef.current);
    const url = URL.createObjectURL(entry.blob);
    appendObjectUrlRef.current = url;
    setAppendUrl(url);
    setAppendName(entry.name || "Added clip");
    setAppendMeta(null);
    return undefined;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [singleAppendVideo]);

  // A stills-only sequence: decode the stored entries, stand the
  // sequence's virtual player in the append element's place, and report
  // the sequence to the timeline as a clip of the summed holds
  // (appendMeta), exactly as a loaded clip reports itself — so trims, the
  // joint transition and the end card's window all read it unchanged.
  // The player composes each frame from the decoded stills at paint time,
  // and the export composes the same way from the same entries, so the
  // two cannot disagree (ADR 0007's contract, ADR 0237).
  useEffect(() => {
    if (!appendImageEntries || appendImageEntries.length === 0) return undefined;
    let cancelled = false;
    if (appendPlayerKindRef.current === "mixed") retireAppendPlayback();
    // Stills that left the sequence release their URLs; the ones that
    // stay keep their decode.
    const live = new Set(appendImageEntries.map((entry) => entry.id));
    appendDrawableCacheRef.current.forEach((rec, id) => {
      if (!live.has(id)) {
        URL.revokeObjectURL(rec.url);
        appendDrawableCacheRef.current.delete(id);
      }
    });
    (async () => {
      const drawables = [];
      for (const entry of appendImageEntries) {
        let rec = appendDrawableCacheRef.current.get(entry.id);
        if (!rec) {
          const url = URL.createObjectURL(entry.blob);
          const img = new Image();
          rec = { url, img };
          appendDrawableCacheRef.current.set(entry.id, rec);
          await new Promise((resolve, reject) => {
            img.onload = () => resolve();
            img.onerror = () => reject(new Error(`"${entry.name || "An image"}" couldn't be read as an image. Choose a PNG or JPEG screenshot, or remove it.`));
            img.src = url;
          });
        }
        drawables.push(rec.img);
      }
      if (cancelled) return;
      appendDrawablesRef.current = drawables;
      const total = imageSequenceDuration(appendImageEntries);
      if (!appendPlayerRef.current) {
        if (!appendScratchRef.current) appendScratchRef.current = document.createElement("canvas");
        const player = createImageSequencePlayer({
          duration: total,
          frameAt: (t) => composeImageFrame(appendScratchRef.current, appendDrawablesRef.current, appendItemsRef.current, t, { reduceMotion: reduceMotionRef.current }),
        });
        appendPlayerRef.current = player;
        appendPlayerKindRef.current = "images";
        appendVideoRef.current = player;
      } else {
        appendPlayerRef.current.setDuration(total);
      }
      const first = drawables[0];
      const w = first?.naturalWidth || first?.width || 0;
      const h = first?.naturalHeight || first?.height || 0;
      setAppendMeta((prev) => (prev && prev.w === w && prev.h === h && prev.d === total ? prev : { w, h, d: total }));
      setAppendName(`${appendImageEntries.length} image${appendImageEntries.length === 1 ? "" : "s"}`);
      setAppendError(null);
      dirtyRef.current = true;
      kickPreviewRef.current?.();
    })().catch((err) => {
      if (cancelled) return;
      // No half-known sequence: without its stills decoded there is no
      // duration to trim or export against, so the slot reads not-ready
      // (Export stays disabled) until the bad still is removed.
      setAppendMeta(null);
      setAppendError(err?.message || "An added image couldn't be read.");
    });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [appendImageEntries]);

  // A mixed sequence — several clips, or clips and stills together:
  // probe each clip (its length is part of the sequence's run), decode
  // each still, and stand the sequence player in the append element's
  // place, reporting the summed run as appendMeta the way the stills
  // player reports its holds. The player composes each frame from the
  // same entries the export decodes in the same order, so preview and
  // export cannot disagree about what plays when.
  useEffect(() => {
    if (!appendMixedEntries || appendMixedEntries.length === 0) return undefined;
    let cancelled = false;
    if (appendPlayerKindRef.current === "images") retireAppendPlayback();
    // Entries that left the sequence release their URLs and elements;
    // the ones that stay keep their probe and decode.
    const live = new Set(appendMixedEntries.map((entry) => entry.id));
    appendMixedCacheRef.current.forEach((rec, id) => {
      if (!live.has(id)) {
        URL.revokeObjectURL(rec.url);
        rec.video?.pause?.();
        appendMixedCacheRef.current.delete(id);
        appendProbedRef.current.delete(id);
      }
    });
    (async () => {
      const drawables = [];
      const probed = new Map();
      for (const entry of appendMixedEntries) {
        let rec = appendMixedCacheRef.current.get(entry.id);
        if (!rec) {
          const url = URL.createObjectURL(entry.blob);
          rec = { url, drawable: null, video: null, meta: null };
          appendMixedCacheRef.current.set(entry.id, rec);
          if (entry.kind === "video") {
            const video = document.createElement("video");
            video.muted = true;
            video.playsInline = true;
            video.preload = "auto";
            rec.drawable = video;
            rec.video = video;
            rec.meta = await new Promise((resolve, reject) => {
              video.onloadedmetadata = () => resolve({ w: video.videoWidth, h: video.videoHeight, d: video.duration });
              video.onerror = () => reject(new Error(`"${entry.name || "An added clip"}" couldn't be played. Remove it, or choose another clip.`));
              video.src = url;
            });
          } else {
            const img = new Image();
            rec.drawable = img;
            await new Promise((resolve, reject) => {
              img.onload = () => resolve();
              img.onerror = () => reject(new Error(`"${entry.name || "An image"}" couldn't be read as an image. Choose a PNG or JPEG screenshot, or remove it.`));
              img.src = url;
            });
          }
        }
        if (entry.kind === "video" && rec.meta) probed.set(entry.id, rec.meta);
        drawables.push(rec.drawable);
      }
      if (cancelled) return;
      appendMixedDrawablesRef.current = drawables;
      appendProbedRef.current = probed;
      const total = appendSequenceDuration(appendMixedEntries, probed);
      if (!appendPlayerRef.current) {
        if (!appendScratchRef.current) appendScratchRef.current = document.createElement("canvas");
        const player = createSequencePlayer({
          duration: total,
          frameAt: (t) => composeAppendFrame(appendScratchRef.current, appendMixedDrawablesRef.current, appendItemsRef.current, appendProbedRef.current, t, { reduceMotion: reduceMotionRef.current }),
          syncAt: (t, playing) => syncMixedVideo(t, playing),
        });
        appendPlayerRef.current = player;
        appendPlayerKindRef.current = "mixed";
        appendVideoRef.current = player;
      } else {
        appendPlayerRef.current.setDuration(total);
      }
      const firstEntry = appendMixedEntries[0];
      const firstMeta = firstEntry.kind === "video"
        ? probed.get(firstEntry.id)
        : { w: drawables[0]?.naturalWidth || drawables[0]?.width || 0, h: drawables[0]?.naturalHeight || drawables[0]?.height || 0 };
      const w = firstMeta?.w || 0;
      const h = firstMeta?.h || 0;
      setAppendMeta((prev) => (prev && prev.w === w && prev.h === h && prev.d === total ? prev : { w, h, d: total }));
      setAppendName(`${appendMixedEntries.length} items`);
      setAppendVideoMeta(() => {
        const next = {};
        probed.forEach((meta, id) => { next[id] = meta; });
        return next;
      });
      setAppendError(null);
      dirtyRef.current = true;
      kickPreviewRef.current?.();
    })().catch((err) => {
      if (cancelled) return;
      // No half-known sequence: an entry that cannot be measured leaves
      // no duration to trim or export against, so the slot reads
      // not-ready (Export stays disabled) until it is removed.
      setAppendMeta(null);
      setAppendError(err?.message || "An added item couldn't be read.");
    });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [appendMixedEntries]);
  // The "Export ready" card, so a finished export can put itself in front of
  // the founder. A ref rather than a scrollIntoView on mount because the card
  // renders below the editor's two columns (Dec 3 2026; it stood at the
  // preview column's foot before), and scrollIntoView resolves whichever
  // ancestor actually scrolls — the page.
  const resultCardRef = useRef(null);

  // First-run help (ADR 0118): the tour may auto-open only while the editor
  // is in its blank standalone state (ADR 0082) — no source clip loaded and
  // nothing in flight. A pinned render, a chosen clip, or a running export
  // is work in progress, not a first run.
  useTourEligibility(
    "demo-cta",
    !loadingSource && !videoUrl && !baseMedia && !recording && !saving
  );

  useEffect(() => {
    preloadHandViewImages();
  }, []);

  useEffect(() => {
    // Every selectable overlay face must be ready before the first paint:
    // canvas falls back silently to a wrong face, and the export would then
    // bake in a typeface the founder never picked. Fire-and-forget on purpose
    // — a slow face resolves into later frames, never an error state.
    if (document.fonts?.load) {
      for (const face of OVERLAY_FONTS) {
        document.fonts.load(`100px ${face.stack}`).catch(() => {});
      }
    }
  }, []);

  // The project's own cover text (the ADR 0145 seat): the kit the
  // export save returned carries one when it stands; otherwise the
  // project's drafted or approved cover is what the cover button
  // paints. A failed read leaves this seat empty — the generation
  // read's own copy of the stored cover (the coverText resolution
  // below) still stands behind the kit's, so the button delivers
  // the plain sharp frame only when no cover stands anywhere.
  useEffect(() => {
    let cancelled = false;
    const projectId = generation?.studio_project_id;
    if (!projectId) {
      setProjectCoverText("");
      return undefined;
    }
    api.getStudioProject(projectId)
      .then((project) => {
        if (!cancelled) setProjectCoverText(String(project?.cover_text || "").trim());
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [generation?.studio_project_id]);

  /**
   * Put a finished export in front of the founder.
   *
   * Tapping Export is a commitment of several seconds, and when it lands the
   * result — the video, the cover download, and the History confirmation — is
   * below the fold, under the editor's columns. Without this the export appears
   * to have done nothing, and the natural next action is to press Export again.
   *
   * Two triggers, because the card fills in over time: once when the recording
   * lands (so the video and its card are visible immediately) and again when
   * the save reaches History (so the "In History" badge and View in History
   * are visible too). Keyed on those two values rather than run on every
   * render, so a founder who scrolls away to look at something else is not
   * yanked back on an unrelated state change.
   *
   * `block: "nearest"` scrolls the minimum distance that reveals the card, so
   * "center" cannot move the editor's stage out of view to satisfy it.
   */
  useEffect(() => {
    if (!result) return;
    const card = resultCardRef.current;
    if (!card) return;
    const behavior = reduceMotion ? "auto" : "smooth";
    // rAF so the card has been laid out before we measure and scroll to it.
    const raf = requestAnimationFrame(() => {
      card.scrollIntoView({ behavior, block: "nearest", inline: "nearest" });
    });
    return () => cancelAnimationFrame(raf);
    // `result` rather than `result?.url`: it is set once per export, so its
    // identity changes exactly when a recording lands and when one is cleared,
    // which is the behaviour being asked for here.
  }, [result, saved?.id, reduceMotion]);

  // Pin the generation's bytes on mount so a signed URL expiring mid-edit
  // cannot pull the source out from under the canvas or the recorder. With no
  // generation there is nothing to fetch: the editor opens empty and waits for a
  // file, which is how someone uses it without generating a hook first.
  useEffect(() => {
    let cancelled = false;
    if (!draftReady) return undefined;
    if (!sourceUrl || restoredDraftRef.current) {
      setLoadingSource(false);
      return undefined;
    }
    setLoadingSource(true);
    setError(null);
    (async () => {
      try {
        const res = await fetch(sourceUrl);
        if (!res.ok) {
          const auth = res.status === 401 || res.status === 403;
          throw new Error(
            auth
              ? "This render's link requires a credential the browser can't send. " +
                  "Refresh for a fresh link, or choose a different render."
              : "The finished render returned an error. Refresh for a fresh link."
          );
        }
        const blob = await res.blob();
        if (cancelled) return;
        const url = URL.createObjectURL(blob);
        sourceObjectUrlRef.current = url;
        setVideoUrl(url);
        setBaseMedia({ id: `generation-${generation?.id}`, blob, name: "" });
        setSourceReplaced(false);
      } catch (e) {
        if (!cancelled) {
          clearExportErrors();
          setError(sourceErrorMessage(e, "The finished render could not be loaded."));
        }
      } finally {
        if (!cancelled) setLoadingSource(false);
      }
    })();
    return () => {
      cancelled = true;
      if (sourceObjectUrlRef.current) {
        URL.revokeObjectURL(sourceObjectUrlRef.current);
        sourceObjectUrlRef.current = null;
      }
    };
  }, [sourceUrl, draftReady, generation?.id, clearExportErrors]);

  // ADR 0274: file one library copy of a media entry the founder just
  // added. A side effect only — the helper swallows failures, sends
  // nothing without an app profile, and never files an entry twice — so
  // editing, preview, draft save, and export keep working from the local
  // blob exactly as they did before the library grew.
  //
  // When the filing lands, the created row's id is stamped back onto
  // the entry (whichever slot still holds it): the entry now names its
  // library copy, so the library pop-up can show this exact pick as
  // selected and take it back out. The stamp changes nothing the entry
  // plays — same id, same blob — only what it points at.
  const fileEntryToLibrary = (entry, kind) => {
    uploadEntryToLibrary({
      profileId: openingProfileId,
      entryId: entry.id,
      file: entry.blob,
      kind,
      sent: librarySentRef.current,
    }).then((created) => {
      if (!created?.id) return;
      setBaseMedia((current) => (
        current && current.id === entry.id && !current.assetId
          ? { ...current, assetId: created.id }
          : current
      ));
      setAppendItems((current) => current.map((item) => (
        item.id === entry.id && !item.assetId ? { ...item, assetId: created.id } : item
      )));
    });
  };

  const handleFile = (file, { saveToLibrary = false, assetId = null } = {}) => {
    if (!file) return;
    setError(null);
    setSaveError(null);
    setSaved(null);
    clearExportErrors();
    // The new clip has no metadata until the probe below reads it. Clearing
    // here (not just on load) keeps a stale duration from the previous clip
    // from holding Export enabled for a file that may never play.
    setVideoMeta(null);
    setBaseStart(0);
    setBaseEnd(null);
    setResult(null);
    editingZoomRef.current = false;
    clearZoomKeyframes();
    if (resultObjectUrlRef.current) {
      URL.revokeObjectURL(resultObjectUrlRef.current);
      resultObjectUrlRef.current = null;
    }
    if (sourceObjectUrlRef.current) URL.revokeObjectURL(sourceObjectUrlRef.current);
    const url = URL.createObjectURL(file);
    sourceObjectUrlRef.current = url;
    setVideoUrl(url);
    const entry = { id: `${Date.now()}-${Math.random()}`, blob: file, name: file.name || "video", ...(assetId ? { assetId } : {}) };
    setBaseMedia(entry);
    // Only the founder's own pick files a library copy: the History
    // attach path reuses this handler, and a finished render is already
    // stored on the server as a generation — filing it again would hold
    // the same bytes twice, against the store-once rule (ADR 0274).
    if (saveToLibrary) fileEntryToLibrary(entry, "screen_recording");
    setSourceFileName(file.name || "video");
    setSourceReplaced(true);
  };

  /**
   * Drop a founder-supplied clip and go back to the render that was here before.
   * Restoring the pinned bytes rather than clearing the source is what makes
   * "Remove" reversible: without it the panel would sit empty with no way back
   * short of a reload.
   *
   * From the standalone route there is no pinned render, so Remove clears to
   * the empty state instead of doing nothing: a visible button that cannot act
   * is the silent failure this panel refuses everywhere else.
   *
   * Either way the old export goes with the old source. The result card
   * describes a recording of the removed clip, and keeping it mounted let one
   * export be saved to History over and over as duplicate rows.
   */
  const clearSource = () => {
    // Wipe failure history even on a no-op Remove so a stale
    // "Failed during save" note can never outlive its source.
    clearExportErrors();
    // State, not the prop: from the standalone route there is no pinned
    // sourceUrl, only a founder-supplied object URL in videoUrl.
    if (!videoUrl && !sourceUrl) return;
    setOpeningProfileId(generation?.brand_profile_id || null);
    if (resultObjectUrlRef.current) {
      URL.revokeObjectURL(resultObjectUrlRef.current);
      resultObjectUrlRef.current = null;
    }
    setVideoMeta(null);
    setBaseStart(0);
    setBaseEnd(null);
    setResult(null);
    editingZoomRef.current = false;
    clearZoomKeyframes();
    setSaved(null);
    setSaveError(null);
    if (!generation) {
      if (sourceObjectUrlRef.current) URL.revokeObjectURL(sourceObjectUrlRef.current);
      sourceObjectUrlRef.current = null;
      setVideoUrl(null);
      setBaseMedia(null);
      setSourceFileName("");
      setSourceReplaced(false);
      setError(null);
      setLoadingSource(false);
      return;
    }
    setSourceFileName("");
    setSourceReplaced(false);
    setError(null);
    setLoadingSource(true);
    (async () => {
      try {
        const res = await fetch(sourceUrl);
        if (!res.ok) {
          const auth = res.status === 401 || res.status === 403;
          throw new Error(
            auth
              ? "This render's link requires a credential the browser can't send. " +
                  "Refresh for a fresh link, or choose a different render."
              : "The finished render returned an error. Refresh for a fresh link."
          );
        }
        const blob = await res.blob();
        if (sourceObjectUrlRef.current) URL.revokeObjectURL(sourceObjectUrlRef.current);
        const url = URL.createObjectURL(blob);
        sourceObjectUrlRef.current = url;
        setVideoUrl(url);
        setBaseMedia({ id: `generation-${generation?.id}`, blob, name: "" });
      } catch (e) {
        setError(sourceErrorMessage(e, "The finished render could not be reloaded."));
      } finally {
        setLoadingSource(false);
      }
    })();
  };

  // History-as-source lives in useHistorySource: same open/rows/error/
  // attaching state and the same attach behavior as the inline code it
  // replaces, so everything below reads unchanged.
  const {
    historyOpen,
    setHistoryOpen,
    historyRows,
    historyError,
    attachingId,
    attachHistoryVideo,
  } = useHistorySource({
    onAttachFile: (file, row) => {
      handleFile(file);
      setOpeningProfileId(row?.brand_profile_id || null);
    },
  });

  // A clip load closes the History panel: the toggle lives only in the empty
  // frame, so a panel left open across an upload would strand with no toggle
  // to dismiss it. Attach already closes via the hook; this covers the file
  // input path.
  useEffect(() => {
    if (videoUrl) setHistoryOpen(false);
  }, [videoUrl, setHistoryOpen]);

  const invalidateSequence = useCallback(() => {
    if (resultObjectUrlRef.current) URL.revokeObjectURL(resultObjectUrlRef.current);
    resultObjectUrlRef.current = null;
    setResult(null);
    setSaved(null);
    setSaveError(null);
    clearExportErrors();
  }, [clearExportErrors]);

  // A download describes one exact edit, not the live preview after another
  // change. Centralize invalidation so sliders, text, presets and canvas edits
  // cannot leave an earlier file marked ready. With locks, transport updates
  // the slider readbacks but not the exported framing, so use the locks alone.
  const exportEditKey = JSON.stringify([
    videoUrl, appendUrl, appendItems.map((entry) => `${entry.id}:${entry.kind}:${entry.seconds || ""}:${entry.motion ? normalizeImageMotion(entry.motion) : ""}`).join("|"), baseStart, appendStart, baseEnd, appendEnd,
    device, preset, viewMode, appendMode, bg, anim, envBg,
    appendBg, appendAnim, appendEnv, mockupStretchY, appendMockupStretchY, videoFit,
    appendVideoFit, appendVideoScale, appendVideoOffsetX, appendVideoOffsetY,
    appendScale, appendHandZoom, appendHandPanX, appendHandPanY,
    appendScreenX, appendScreenY, appendScreenW, appendScreenH,
    screenX, screenY, screenW, screenH, baseMuted, appendMuted,
    appendOverlays, transition, reduceMotion,
    hookEnabled, hookText, hookDuration, hookOffsetX, hookOffsetY,
    storyEnabled, storyText, storyStart, storyEnd, storyOffsetY,
    ctaEnabled, ctaHeadline, ctaHandle, ctaDuration, ctaTimingMode, ctaOffsetX, ctaOffsetY,
    overlayAccent, overlayFontColor, captionFont, ctaFont, captionAnim, ctaAnim,
    captionScale, ctaScale, textStyle, zoomKeyframes,
    zoomKeyframes.length ? null : [scale, videoScale, videoOffsetX, videoOffsetY, handZoom, handPanX, handPanY],
  ]);
  const previousExportEditRef = useRef(exportEditKey);
  useEffect(() => {
    if (previousExportEditRef.current === exportEditKey) return;
    previousExportEditRef.current = exportEditKey;
    invalidateSequence();
  }, [exportEditKey, invalidateSequence]);

  const editSnapshot = {
    baseMedia, appendItems, baseStart, appendStart, baseEnd, appendEnd, sourceReplaced, openingProfileId,
    device, bg, anim, mockupStretchY, videoFit, viewMode, envBg, screenX, screenY, screenW, screenH,
    hookEnabled, hookText, hookDuration, hookOffsetX, hookOffsetY,
    storyEnabled, storyText, storyTiming, storyOffsetY,
    ctaEnabled, ctaHeadline, ctaHandle, ctaDuration, ctaOffsetX, ctaOffsetY, ctaTimingMode,
    ctaVariants, activeCtaVariant,
    overlayAccent, overlayFontColor, captionFont, ctaFont, captionAnim, ctaAnim, captionScale, ctaScale, textStyle,
    coverFont, coverAccent, coverScale, coverOffsetSteps, coverFontColor,
    appendMode, appendBg, appendAnim, appendEnv, appendOverlays, transition, baseMuted, appendMuted,
    appendVideoFit, appendVideoScale, appendVideoOffsetX, appendVideoOffsetY,
    appendScale, appendHandZoom, appendHandPanX, appendHandPanY, appendMockupStretchY,
    appendScreenX, appendScreenY, appendScreenW, appendScreenH,
    zoomKeyframes, framing: editFraming,
  };
  const restoreEdit = (storedEdit) => {
    // Drafts saved before the sequence existed carry their second clip
    // in the old fields; they migrate to entries here, at the one
    // funnel every restore passes through, so an old draft opens with
    // its second clip whole.
    const edit = migrateAppendEdit(storedEdit);
    cancelScopedReplay();
    videoRef.current?.pause();
    appendVideoRef.current?.pause();
    setIsPlaying(false);
    // The restored entries rebuild their own derived playback — a lone
    // clip's element, a sequence's player and decoded drawables — in
    // the effects that own them; a restore that leaves a player-shaped
    // sequence behind retires it through the shape effect instead.
    const setters = {
      baseStart: setBaseStart, appendStart: setAppendStart, baseEnd: setBaseEnd, appendEnd: setAppendEnd, sourceReplaced: setSourceReplaced, openingProfileId: setOpeningProfileId,
      device: setDevice, bg: setBg, anim: setAnim, mockupStretchY: setMockupStretchY, videoFit: setVideoFit,
      // ADR 0374: healed to Real Video at the loop below. The
      // device frame heals the same way (Nov 28 2026): the frame
      // selection is removed whole, so a stored pick heals to the
      // default at the same loop.
      viewMode: setViewMode,
      envBg: setEnvBg, screenX: setScreenX, screenY: setScreenY, screenW: setScreenW, screenH: setScreenH,
      hookEnabled: setHookEnabled, hookText: setHookText, hookDuration: setHookDuration, hookOffsetX: setHookOffsetX, hookOffsetY: setHookOffsetY,
      storyEnabled: setStoryEnabled, storyText: setStoryText, storyTiming: setStoryTiming, storyOffsetY: setStoryOffsetY,
      ctaEnabled: setCtaEnabled, ctaHeadline: setCtaHeadline, ctaHandle: setCtaHandle, ctaDuration: setCtaDuration,
      ctaOffsetX: setCtaOffsetX, ctaOffsetY: setCtaOffsetY, ctaTimingMode: setCtaTimingMode,
      // The variant pool and its active seat ride the snapshot too
      // (audit finding, Dec 10 2026): updateCtaHeadline writes the
      // headline through to the active variant, so a snapshot that
      // carried only the headline undid the words on screen while
      // the pool kept the undone text — "Surprise me" could cycle
      // straight back to the exact headline just undone.
      ctaVariants: setCtaVariants, activeCtaVariant: setActiveCtaVariant,
      overlayAccent: setOverlayAccent, overlayFontColor: setOverlayFontColor, captionFont: setCaptionFont, ctaFont: setCtaFont, captionAnim: setCaptionAnim, ctaAnim: setCtaAnim,
      captionScale: setCaptionScale, ctaScale: setCtaScale, textStyle: setTextStyle,
      coverFont: setCoverFont, coverAccent: setCoverAccent, coverScale: setCoverScale,
      coverOffsetSteps: setCoverOffsetSteps, coverFontColor: setCoverFontColor,
      appendMode: setAppendMode, appendBg: setAppendBg, appendAnim: setAppendAnim, appendEnv: setAppendEnv,
      appendOverlays: setAppendOverlays, transition: setTransition, baseMuted: setBaseMuted, appendMuted: setAppendMuted,
      appendVideoFit: setAppendVideoFit, appendVideoScale: setAppendVideoScale,
      appendVideoOffsetX: setAppendVideoOffsetX, appendVideoOffsetY: setAppendVideoOffsetY,
      appendScale: setAppendScale, appendHandZoom: setAppendHandZoom,
      appendHandPanX: setAppendHandPanX, appendHandPanY: setAppendHandPanY,
      appendMockupStretchY: setAppendMockupStretchY,
      appendScreenX: setAppendScreenX, appendScreenY: setAppendScreenY,
      appendScreenW: setAppendScreenW, appendScreenH: setAppendScreenH,
      appendItems: setAppendItems,
      zoomKeyframes: setZoomKeyframes,
    };
    // ADR 0374: the base always stands as Real Video — a stored
    // floating or hand edit heals here, at the one funnel every
    // restore passes through (draft load, undo, redo), so the
    // value a snapshot carries no longer drives the base's
    // presentation. The ADR 0351 pattern, applied at the mouth.
    // The device frame heals at the same mouth (Nov 28 2026,
    // Kasra's order): no frame selection stands anywhere in the
    // editor, so a draft saved while the picker existed restores
    // on the default frame and the next save carries the healed
    // value — preview and export resolve the default, never the
    // stored pick.
    Object.entries(setters).forEach(([key, setter]) => { if (key in edit) setter(key === "viewMode" ? "realistic" : key === "device" ? DEFAULTS.device : edit[key]); });
    // The snapshot carries the sequence's entries; everything
    // playback-shaped is derived from them and rebuilt by the
    // effects that own it — the reported run (appendMeta), the
    // summary name, a lone clip's object URL and element, a
    // sequence's player and probed lengths (appendVideoMeta).
    // Those effects only ever build FOR the entries standing, so
    // a restore whose entries differ from the ones standing must
    // drop the derived state it inherited, or the editor keeps
    // describing the sequence that stood before the restore
    // (audit finding, Dec 10 2026): undoing a second-clip
    // sequence away left its run standing — the duration, the
    // trim card, the preview loop and the cover range all read
    // the removed sequence, and the transport chased the retired
    // player at the base's end. When the restored entries are
    // the very entries standing, their derived state is already
    // theirs and stands untouched; when they differ — a sequence
    // undone away, another restored in its place — the derived
    // state clears here and the rebuild reports the restored run,
    // the same not-ready beat a fresh add starts from.
    const restoredItems = Array.isArray(edit?.appendItems) ? edit.appendItems : [];
    const restoredIds = restoredItems.map((entry) => entry?.id).join("|");
    const standingIds = appendItems.map((entry) => entry?.id).join("|");
    if (restoredIds !== standingIds) {
      retireAppendPlayback();
      if (appendObjectUrlRef.current) URL.revokeObjectURL(appendObjectUrlRef.current);
      appendObjectUrlRef.current = null;
      appendSingleIdRef.current = null;
      setAppendUrl(null);
      setAppendMeta(null);
      setAppendName("");
      setAppendVideoMeta({});
    }
    const restoreMedia = (next, current, ref, setUrl, setMedia, setName, setMeta) => {
      if (next?.id === current?.id) return;
      if (ref.current) URL.revokeObjectURL(ref.current);
      ref.current = next?.blob ? URL.createObjectURL(next.blob) : null;
      setUrl(ref.current);
      setMedia(next || null);
      setName(next?.name || "");
      setMeta(null);
    };
    restoreMedia(edit.baseMedia, baseMedia, sourceObjectUrlRef, setVideoUrl, setBaseMedia, setSourceFileName, setVideoMeta);
    if (edit.framing) {
      editingZoomRef.current = true;
      setEditFraming(edit.framing);
      showZoomValues(edit.framing);
    }
    // Restore one coherent transport state: a second clip left active would
    // overwrite the reset playhead on the next pause/timeupdate event.
    activeVideoRef.current = videoRef.current;
    setCurrentTime(0);
    if (videoRef.current) videoRef.current.currentTime = edit.baseStart || 0;
    setError(null);
    setAppendError(null);
    dirtyRef.current = true;
    kickPreviewRef.current?.();
    invalidateSequence();
  };
  const session = useEditSession({ draftKey, snapshot: editSnapshot, restore: restoreEdit, enabled: draftReady });
  const restoreEditRef = useRef(restoreEdit);
  restoreEditRef.current = restoreEdit;
  const resetSessionRef = useRef(session.reset);
  resetSessionRef.current = session.reset;
  const adoptBaseRevRef = useRef(session.adoptBaseRev);
  adoptBaseRevRef.current = session.adoptBaseRev;
  const [draftLoadAttempt, setDraftLoadAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false;
    // The standalone route (/demo-cta) always starts blank: no restored
    // footage, no restored overlay switches — it waits for the founder to
    // upload a clip, with every overlay off. Reopening onto a previous
    // session's video with text already painted is the surprise the overlay
    // defaults were fixed to prevent, and a stored draft is exactly how it
    // came back. The stored draft is left alone (never deleted): the first
    // edit of the new session overwrites it through the normal session save.
    // A pinned workspace (/demo-cta/:id) keeps restoring — that draft
    // belongs to the render on screen.
    if (!generation?.id && !sourceUrl) {
      // The document is not restored, but its revision still is: the
      // session's saves are measured against the draft that stands
      // here, so a first save can never silently overwrite a draft
      // another tab confirmed after this page loaded — it is refused
      // and named instead (draftStorage.js).
      readDraftRev(draftKey).then((rev) => {
        if (cancelled) return;
        adoptBaseRevRef.current(rev);
        setDraftLoadError(null);
        setDraftReady(true);
      }).catch(() => {
        if (cancelled) return;
        setDraftLoadError(null);
        setDraftReady(true);
      });
      return () => { cancelled = true; };
    }
    readDraftRecord(draftKey).then((record) => {
      if (cancelled) return;
      if (record) {
        restoredDraftRef.current = true;
        // Migrate before the session seeds from the stored edit, so
        // the history's present and the restored state agree on the
        // sequence shape from the first snapshot on.
        const migrated = migrateAppendEdit(record.edit);
        restoreEditRef.current(migrated);
        resetSessionRef.current(migrated, record.rev);
      }
      setDraftLoadError(null);
      setDraftReady(true);
    }).catch((err) => {
      if (!cancelled) setDraftLoadError(`Draft recovery failed: ${err.message} Retry before editing, or explicitly start without recovery.`);
    });
    return () => { cancelled = true; };
  }, [draftKey, draftLoadAttempt, generation?.id, sourceUrl]);

  useEffect(() => {
    const key = (event) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || recording || !draftReady) return;
      const target = event.target;
      if (target?.matches?.('textarea, select, input:not([type="range"]):not([type="checkbox"])') || target?.isContentEditable) return;
      if (event.key.toLowerCase() === "z" || event.key.toLowerCase() === "y") {
        event.preventDefault();
        if (event.shiftKey || event.key.toLowerCase() === "y") session.redo();
        else session.undo();
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [session, recording, draftReady]);

  // One add path for the second slot, whatever door the media came
  // through — the device inputs, the library pop-up, or a file dropped
  // on the sequence: the entry joins the sequence (at the end, or at
  // the position a drop targeted), and a device file files its library
  // copy exactly as it always has. A library pick carries its asset id
  // instead — it is already filed, and the id is what marks it selected
  // when the pop-up opens again.
  const addAppendVideoFile = (file, assetId = null) => {
    if (!file) return;
    invalidateSequence();
    setAppendError(null);
    const entry = makeVideoEntry(file, file.name || "Added clip", assetId);
    if (!assetId) fileEntryToLibrary(entry, "screen_recording");
    setAppendItems((current) => [...current, entry]);
  };

  const addAppendImageFiles = (files, assetId = null) => {
    const picked = [...(files || [])].filter(
      (f) => f && (f.type?.startsWith("image/") || /\.(png|jpe?g|webp|gif|avif|heic|heif|bmp|svg)$/i.test(f.name || ""))
    );
    if (!picked.length) {
      setAppendError("Choose image files — PNG or JPEG screenshots of your app.");
      return;
    }
    invalidateSequence();
    setAppendError(null);
    const entries = picked.map((file) => makeImageEntry(file, file.name || "Image", assetId));
    if (!assetId) entries.forEach((entry) => fileEntryToLibrary(entry, "screenshot"));
    setAppendItems((current) => [...current, ...entries]);
  };

  // Files dropped on the second clip: images and videos together, in
  // the order the drop carried them, inserted at the tile the drop
  // targeted (or appended when it landed on the area around the
  // tiles). A dropped file is a device upload like any other — it
  // files its library copy on the way in.
  const importDroppedAppendFiles = (files, atIndex = null) => {
    const entries = [];
    for (const file of [...(files || [])]) {
      if (!file) continue;
      if (file.type?.startsWith("video/") || /\.(mp4|webm|mov|m4v)$/i.test(file.name || "")) {
        entries.push(makeVideoEntry(file, file.name || "Added clip"));
      } else if (file.type?.startsWith("image/") || /\.(png|jpe?g|webp|gif|avif|heic|heif|bmp|svg)$/i.test(file.name || "")) {
        entries.push(makeImageEntry(file, file.name || "Image"));
      }
    }
    if (!entries.length) {
      setAppendError("Drop image or video files — those are the files the second clip can use.");
      return;
    }
    invalidateSequence();
    setAppendError(null);
    entries.forEach((entry) => fileEntryToLibrary(entry, entry.kind === "video" ? "screen_recording" : "screenshot"));
    setAppendItems((current) => {
      const at = atIndex == null ? current.length : Math.min(Math.max(0, atIndex), current.length);
      return [...current.slice(0, at), ...entries, ...current.slice(at)];
    });
  };

  // Removing one entry from a standing sequence (the row's remove,
  // the library pop-up's unpick): the entry leaves, the sequence
  // stays — and the removal takes the same transport discipline
  // removeAppend takes, scaled to what remains (audit finding,
  // Dec 10 2026). A bare setAppendItems left the playhead parked
  // past the new end while paused, the reported run describing the
  // removed entry until the rebuild happened to land, and a scoped
  // replay running on a segment that had moved. Here the added
  // segment pauses, the replay ends, the playhead clamps inside
  // the run that remains (handing the seat back to the base when
  // the clamp lands inside it), and the reported run and name are
  // recomputed from the remaining entries at once — the rebuild
  // that follows computes these same values from the same
  // entries, so the two can never disagree.
  const shrinkAppendSequence = (next) => {
    try { appendVideoRef.current?.pause?.(); } catch { /* already still */ }
    cancelScopedReplay();
    const shape = appendShapeOf(next);
    let remainingMeta = null;
    if (appendMeta && shape === "images") {
      const firstAt = appendItems.findIndex((entry) => entry.id === next[0].id);
      const firstImg = appendDrawablesRef.current[firstAt];
      remainingMeta = {
        w: firstImg?.naturalWidth || firstImg?.width || appendMeta.w,
        h: firstImg?.naturalHeight || firstImg?.height || appendMeta.h,
        d: imageSequenceDuration(next),
      };
      setAppendName(`${next.length} image${next.length === 1 ? "" : "s"}`);
    } else if (appendMeta && shape === "mixed") {
      const firstAt = appendItems.findIndex((entry) => entry.id === next[0].id);
      const firstDraw = appendMixedDrawablesRef.current[firstAt];
      const firstMeta = next[0].kind === "video" ? appendProbedRef.current.get(next[0].id) : null;
      remainingMeta = {
        w: firstMeta?.w || firstDraw?.videoWidth || firstDraw?.naturalWidth || firstDraw?.width || appendMeta.w,
        h: firstMeta?.h || firstDraw?.videoHeight || firstDraw?.naturalHeight || firstDraw?.height || appendMeta.h,
        d: appendSequenceDuration(next, appendProbedRef.current),
      };
      setAppendName(`${next.length} items`);
    } else if (shape === "single") {
      // The lone clip that remains reports itself through its
      // element, the way a fresh single add does.
      setAppendMeta(null);
    }
    if (remainingMeta) setAppendMeta(remainingMeta);
    setAppendVideoMeta((prev) => {
      const kept = {};
      let dropped = false;
      for (const [id, meta] of Object.entries(prev)) {
        if (next.some((entry) => entry.id === id)) kept[id] = meta;
        else dropped = true;
      }
      return dropped ? kept : prev;
    });
    const remainingDuration = remainingMeta ? clipWindow(remainingMeta.d, appendStart, undefined, appendEnd).duration : 0;
    const total = baseDuration + remainingDuration;
    if (currentTime > total) activeVideoRef.current = videoRef.current;
    setCurrentTime((time) => Math.min(time, total));
    dirtyRef.current = true;
    kickPreviewRef.current?.();
    setAppendItems(next);
  };

  const removeAppendItem = (id) => {
    if (!appendItems.some((entry) => entry.id === id)) return;
    invalidateSequence();
    const next = appendItems.filter((entry) => entry.id !== id);
    if (!next.length) {
      removeAppend();
      return;
    }
    shrinkAppendSequence(next);
  };

  const moveAppendItem = (id, direction) => {
    const index = appendItems.findIndex((entry) => entry.id === id);
    const swap = index + direction;
    if (index < 0 || swap < 0 || swap >= appendItems.length) return;
    invalidateSequence();
    const next = [...appendItems];
    [next[index], next[swap]] = [next[swap], next[index]];
    setAppendItems(next);
  };

  // The pop-up strip's drag: the dragged entry takes the target's
  // place, and everything between shifts one seat — the order the
  // strip shows afterwards is the order the sequence plays.
  const dropAppendItem = (dragId, targetId) => {
    const from = appendItems.findIndex((entry) => entry.id === dragId);
    const to = appendItems.findIndex((entry) => entry.id === targetId);
    if (from < 0 || to < 0 || from === to) return;
    invalidateSequence();
    const next = [...appendItems];
    const [moved] = next.splice(from, 1);
    next.splice(to, 0, moved);
    setAppendItems(next);
  };

  const setAppendImageSeconds = (id, seconds) => {
    // No invalidateSequence here: the export edit key carries the holds,
    // the same way the crop sliders invalidate — a drag fires dozens of
    // changes and the key catches every one.
    setAppendItems(appendItems.map((entry) => (entry.id === id ? { ...entry, seconds: clampImageSeconds(seconds) } : entry)));
  };

  const setAppendImageMotion = (id, motion) => {
    // Like the holds: the export edit key carries the pick, so a change
    // retires the previous export without an explicit invalidation.
    setAppendItems(appendItems.map((entry) => (entry.id === id ? { ...entry, motion: normalizeImageMotion(motion) } : entry)));
  };

  const removeAppend = () => {
    invalidateSequence();
    retireAppendPlayback();
    // The preview clears the removed clip at once (Kasra's fault
    // report, Dec 10 2026): the transport hands the stage back to
    // the base clip here, at the one funnel every full removal
    // passes through — the added element pauses, the active seat
    // returns to the base, any scoped replay on the added segment
    // ends, the playhead clamps back inside the base's own run,
    // and a repaint is owed, so no frame of the removed clip can
    // stand on the canvas pretending the clip is still there.
    try { appendVideoRef.current?.pause?.(); } catch { /* already still */ }
    activeVideoRef.current = videoRef.current;
    cancelScopedReplay();
    setCurrentTime((time) => Math.min(time, baseDuration));
    dirtyRef.current = true;
    kickPreviewRef.current?.();
    setAppendItems([]);
    if (appendObjectUrlRef.current) URL.revokeObjectURL(appendObjectUrlRef.current);
    appendObjectUrlRef.current = null;
    appendSingleIdRef.current = null;
    setAppendUrl(null);
    setAppendMeta(null);
    setAppendStart(0);
    setAppendEnd(null);
    setAppendName("");
    setAppendError(null);
    setAppendVideoFit(DEFAULTS.videoFit);
    setAppendVideoScale(DEFAULTS.videoScale);
    setAppendVideoOffsetX(DEFAULTS.videoOffsetX);
    setAppendVideoOffsetY(DEFAULTS.videoOffsetY);
    setAppendScale(DEFAULTS.scale);
    setAppendHandZoom(DEFAULTS.handZoom);
    setAppendHandPanX(DEFAULTS.handPanX);
    setAppendHandPanY(DEFAULTS.handPanY);
    setAppendMockupStretchY(DEFAULTS.mockupStretchY);
    setAppendScreenX(DEFAULT_SCREEN.x);
    setAppendScreenY(DEFAULT_SCREEN.y);
    setAppendScreenW(DEFAULT_SCREEN.w);
    setAppendScreenH(DEFAULT_SCREEN.h);
  };

  // The library pop-up's picks. The bytes come from the asset's own
  // signed link — the same link its thumbnail loads — and land in the
  // slot as an ordinary entry that names its asset, so nothing about
  // playback can tell a library pick from an upload.
  const fetchLibraryFile = async (asset) => {
    const response = await fetch(mediaUrl(asset.media_url));
    if (!response.ok) {
      throw new Error("That library file could not be loaded. Try again, or upload it from this device instead.");
    }
    const blob = await response.blob();
    const video = isLibraryVideoAsset(asset);
    return new File([blob], asset.label || asset.name || (video ? "Video clip" : "Image"), {
      type: blob.type || (video ? "video/mp4" : "image/png"),
    });
  };

  const toggleBaseAsset = async (asset) => {
    // The base holds one pick: tapping the standing pick takes it back
    // out (to the finished render, or to the empty frame), and tapping
    // another replaces it — the single-pick shape the slot has always
    // had, now served from the library as well as the device.
    if (baseMedia?.assetId && baseMedia.assetId === asset.id) {
      clearSource();
      return;
    }
    try {
      const file = await fetchLibraryFile(asset);
      handleFile(file, { assetId: asset.id });
    } catch (err) {
      setError(err?.message || "That library file could not be loaded.");
    }
  };

  const toggleAppendAsset = async (asset) => {
    if (appendItems.some((item) => item.assetId === asset.id)) {
      invalidateSequence();
      const next = appendItems.filter((item) => item.assetId !== asset.id);
      if (!next.length) {
        removeAppend();
        return;
      }
      shrinkAppendSequence(next);
      return;
    }
    try {
      const file = await fetchLibraryFile(asset);
      if (isLibraryVideoAsset(asset)) addAppendVideoFile(file, asset.id);
      else addAppendImageFiles([file], asset.id);
    } catch (err) {
      setAppendError(err?.message || "That library file could not be loaded.");
    }
  };

  useEffect(() => () => {
    if (sourceObjectUrlRef.current) URL.revokeObjectURL(sourceObjectUrlRef.current);
    if (appendObjectUrlRef.current) URL.revokeObjectURL(appendObjectUrlRef.current);
    retireAppendPlayback();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Probe metadata and park the preview on its first frame
  useEffect(() => {
    if (!videoUrl) return;
    let cancelled = false;
    const v = document.createElement("video");
    v.src = videoUrl;
    v.muted = true;
    v.onloadedmetadata = () => {
      if (cancelled) return;
      setVideoMeta({ w: v.videoWidth, h: v.videoHeight, d: v.duration });
      if (videoRef.current) videoRef.current.currentTime = baseStartRef.current;
    };
    // An unloadable file (wrong type, corrupt bytes) never fires
    // loadedmetadata, which used to leave the previous clip's metadata in
    // place: the filename looked loaded, Export stayed enabled, and clicking
    // it silently did nothing. Fail loudly instead, with the file named.
    v.onerror = () => {
      if (cancelled) return;
      setVideoMeta(null);
      setError(
        `"${sourceFileName || "That file"}" couldn't be played as video. ` +
          "Choose an MP4 or WebM clip, or try another file."
      );
    };
    const refVideo = videoRef.current;
    if (refVideo) {
      refVideo.src = videoUrl;
      refVideo.muted = true;
      setPreviewMuted(true);
      refVideo.playsInline = true;
      refVideo.load();
      // Parked, never playing: arriving at a clip is not a press of play.
      // Opening a pinned render used to start sound and motion on page
      // load; the preview stays still until the founder starts it.
      refVideo.pause();
      setIsPlaying(false);
      setCurrentTime(0);
    }
    return () => {
      cancelled = true;
      v.onloadedmetadata = null;
      v.onerror = null;
      v.removeAttribute("src");
    };
  }, [videoUrl, sourceFileName, videoRef, setPreviewMuted, setIsPlaying, setCurrentTime]);











  const updateZoomDraft = (patch) => {
    if (isExportingRef.current) return;
    const video = activeVideoRef.current || videoRef.current;
    const base = editingZoomRef.current ? liveZoomRef.current : zoomValuesAt(currentTime);
    cancelScopedReplay();
    video?.pause();
    setIsPlaying(false);
    editingZoomRef.current = true;
    const next = { ...base, ...(typeof patch === "function" ? patch(base) : patch) };
    setEditFraming(next);
    showZoomValues(next);
    dirtyRef.current = true;
    kickPreviewRef.current?.();
  };

  const isAppendTime = (time) => !!appendMeta && time >= baseDuration;
  const modeAt = (time) => (isAppendTime(time) ? appendMode : viewMode);
  // No lock controls stand in the editor anymore (Kasra's
  // order, Nov 28 2026 — he never uses Lock): the capture,
  // remove and clear handlers went with their buttons. The
  // keyframe state itself stays — a draft saved while the
  // controls existed still restores its locks, and preview and
  // export resolve them exactly as before; the timeline strip
  // in the scrubber is their only remaining readback.

  // Trimming pauses on the new first frame; Play reviews the kept run.
  const applyClipTrim = (clip, start, end) => {
    if (recording) return;
    const isBase = clip === "base";
    const run = clipWindow(isBase ? videoMeta?.d : appendMeta?.d, start, undefined, end);
    (isBase ? setBaseStart : setAppendStart)(run.start);
    (isBase ? setBaseEnd : setAppendEnd)(end == null ? null : run.end);
    cancelScopedReplay();
    videoRef.current?.pause();
    appendVideoRef.current?.pause();
    const video = isBase ? videoRef.current : appendVideoRef.current;
    activeVideoRef.current = video;
    if (video) video.currentTime = run.start;
    setIsPlaying(false);
    setCurrentTime(isBase ? 0 : baseDuration);
    dirtyRef.current = true;
    kickPreviewRef.current?.();
  };


  const handlePointerDown = (e) => {
    if (isExportingRef.current) return;
    const el = e.currentTarget;
    el.setPointerCapture(e.pointerId);
    const rect = el.getBoundingClientRect();
    const startX = e.clientX;
    const startY = e.clientY;

    const canvasW = el.width;
    const canvasH = el.height;
    const scaleX = canvasW / rect.width;
    const scaleY = canvasH / rect.height;
    const cx = (e.clientX - rect.left) * scaleX;
    const cy = (e.clientY - rect.top) * scaleY;

    const vt = currentTime;
    // currentTime is timeline time and the card closes the timeline: measure
    // its drag window from the timeline end, sized on the owning clip, so a
    // grab on the second clip finds the card instead of dead footage.
    const total = baseDuration + appendDuration;
    const ctaOwnerDur = appendMeta ? appendDuration : baseDuration;
    const hookWindow = hookDuration + 0.28;
    const ctaWindow = resolveCtaWindow(ctaDuration, ctaOwnerDur, ctaTimingMode) + 0.4;
    const hookVisible = hookEnabled && vt <= hookWindow;
    const ctaVisible = ctaEnabled && total > 0 && (total - vt) <= ctaWindow && (total - vt) >= 0;

    let dragTarget = "video";
    if (storyEnabled && storyAvailable && vt >= storyStart && vt < storyEnd) {
      const bounds = getHookBounds(canvasW, canvasH, storyText, 0, storyOffsetY, fontStack(captionFont), captionScale);
      if (bounds && cx >= bounds.x && cx <= bounds.x + bounds.w && cy >= bounds.y && cy <= bounds.y + bounds.h) {
        dragTarget = "story";
      }
    }
    if (hookVisible && dragTarget === "video") {
      const hb = getHookBounds(canvasW, canvasH, hookText, hookOffsetX, hookOffsetY, fontStack(captionFont), captionScale);
      if (hb && cx >= hb.x && cx <= hb.x + hb.w && cy >= hb.y && cy <= hb.y + hb.h) {
        dragTarget = "hook";
      }
    }
    if (ctaVisible && dragTarget === "video") {
      const cb = getEndCardBounds(canvasW, canvasH, ctaHeadline, ctaHandle, ctaOffsetX, ctaOffsetY, fontStack(ctaFont), ctaScale);
      if (cb && cx >= cb.x && cx <= cb.x + cb.w && cy >= cb.y && cy <= cb.y + cb.h) {
        dragTarget = "cta";
      }
    }

    const startStoryY = storyOffsetY;
    const startHookY = hookOffsetY;
    const startCtaY = ctaOffsetY;
    const isHand = modeAt(currentTime) === "hand";
    const framing = editingZoomRef.current ? liveZoomRef.current : zoomValuesAt(vt);
    const startOffX = isHand ? framing.handPanX : framing.offX;
    const startOffY = isHand ? framing.handPanY : framing.offY;

    const move = (ev) => {
      const dx = (ev.clientX - startX) / rect.width;
      const dy = (ev.clientY - startY) / rect.height;
      // Hook and end-card copy travel vertically only: sideways drift would
      // push text out of the centered safe column, so dx is ignored here and
      // X stays pinned at zero. Video/hand framing below keeps both axes.
      if (dragTarget === "hook") {
        setHookOffsetX(0);
        setHookOffsetY(startHookY + dy);
      } else if (dragTarget === "story") {
        setStoryOffsetY(startStoryY + dy);
      } else if (dragTarget === "cta") {
        setCtaOffsetX(0);
        setCtaOffsetY(startCtaY + dy);
      } else if (isHand) {
        updateZoomDraft({ handPanX: startOffX + dx, handPanY: startOffY + dy });
      } else {
        updateZoomDraft({
          offX: Math.max(-100, Math.min(100, Math.round(startOffX + dx * 200))),
          offY: Math.max(-100, Math.min(100, Math.round(startOffY + dy * 200))),
        });
      }
    };
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const handleWheel = (e) => {
    e.preventDefault();
    // In Real Video there is no phone to resize, so the wheel drives the
    // same video zoom the crop slider owns — otherwise scrolling would
    // silently do nothing in this mode.
    const wheelMode = modeAt(currentTime);
    if (isAppendTime(currentTime) && wheelMode === "realistic") return;
    updateZoomDraft((values) => wheelMode === "hand"
      ? { handZoom: Math.max(RANGES.handZoom.min, Math.min(RANGES.handZoom.max, +(values.handZoom - e.deltaY * 0.0015).toFixed(3))) }
      : wheelMode === "realistic"
      ? { scale: Math.max(RANGES.videoScale.min, Math.min(RANGES.videoScale.max, +(values.scale - e.deltaY * 0.0015).toFixed(3))) }
      : { phoneScale: Math.max(RANGES.scale.min, Math.min(RANGES.scale.max, +(values.phoneScale - e.deltaY * 0.0015).toFixed(3))) });
  };

  const duration = baseDuration + appendDuration;

  // The finished text cover (Kasra's order, Nov 30 2026): the cover
  // text as it stands — the saved kit's cover first (the project's
  // cover, shipped with the export; on HookSnap it is the
  // moment-built one when a Moment was picked), else the project's
  // own drafted or approved cover. The project's cover reaches this
  // seat twice over (Kasra's order, Dec 5 2026 — his export's card
  // read "No cover text" while the plan's cover stood on the
  // project): once from the live project read above, and once
  // riding the generation read itself, which joins the stored
  // cover beside the demo brief — so the fallback stands even when
  // the project read fails or lands empty, and the cover never
  // goes out blank while the project holds words. With none
  // standing, the cover is the plain sharp frame. The build walks the finished video
  // the Export ready card already holds — no re-export, no render,
  // no model call — and paints the words with this editor's own
  // hook painter, centred in the frame's lower portion, over the
  // sharpest frame past the hook window (whose frames already
  // carry the hook's own burned-in words). The painted look is the
  // cover's own standing picks (coverFont / coverAccent /
  // coverScale, Kasra's order, Dec 1 2026): until they are first
  // picked they stand on the hook's standing values, so an
  // untouched project downloads the identical cover it always
  // did; the shared textStyle treatment still applies, and the
  // video's on-screen overlays never read the cover picks.
  const kitCoverText = String(saved?.post_kit?.cover_text || "").trim();
  const generationCoverText = String(generation?.cover_text || "").trim();
  const coverText = kitCoverText || projectCoverText || generationCoverText;
  const coverHookWindowEnd = hookEnabled && hookText.trim()
    ? Math.min(hookDuration, baseDuration * 0.45)
    : 0;
  // The one text pass every cover build shares — the preview still
  // and the delivered file are painted by the same hand, so they
  // cannot drift apart.
  const paintCoverText = coverText
    ? (ctx, cw, ch) => {
        const bounds = getHookBounds(cw, ch, coverText, 0, 0, fontStack(coverFont), coverScale, COVER_MAX_LINES);
        drawHookOverlay(ctx, cw, ch, 2, {
          text: coverText,
          duration: 10,
          accent: coverAccent,
          fontColor: coverFontColor,
          offsetX: 0,
          offsetY: coverOffsetYForSteps(bounds, ch, coverOffsetSteps),
          font: fontStack(coverFont),
          anim: "punch",
          scale: coverScale,
          textStyle,
          maxLines: COVER_MAX_LINES,
        });
      }
    : null;
  // The position control's own measure of the same block at the
  // cover's true size: the step range the block leaves open, so
  // the seats can rest at the ends and each press can clamp
  // against the block as it will actually paint.
  const coverBounds = coverText
    ? getHookBounds(COVER_WIDTH, COVER_HEIGHT, coverText, 0, 0, fontStack(coverFont), coverScale, COVER_MAX_LINES)
    : null;
  // The near-black accent guard (Bundle E, audit finding 20):
  // the note stands only while the picked accent and the text
  // style together would seat the cover words unreadably; the
  // pick itself is never blocked or changed.
  const coverAccentIssue = coverAccentContrastIssue(coverAccent, textStyle, coverFontColor);
  const coverPositionRange = coverStepsRange(coverBounds, COVER_HEIGHT);
  // The painted block as it stands on the frame (Kasra's order,
  // Dec 17 2026): the same bounds the painter reads, at the
  // stepped position it paints — the frame edit's click seat
  // covers exactly this box on the phone, so the words the
  // founder sees are the words the click lands on, and the seat
  // follows the block when a drag moves it.
  const coverBlock = coverText && coverBounds
    ? getHookBounds(COVER_WIDTH, COVER_HEIGHT, coverText, 0, coverOffsetYForSteps(coverBounds, COVER_HEIGHT, coverOffsetSteps), fontStack(coverFont), coverScale, COVER_MAX_LINES)
    : null;
  // The frame edit's write follows the state, so the panel, the
  // frame and the download hold one value in every state. While
  // a kit stands it owns the cover (the resolution above reads
  // it first), so the edit writes the kit through the History
  // round's cover-text endpoint and commits the returned kit to
  // this card's own copy — the still rebuilds off the key, the
  // card's cover line follows the same value, and the caption
  // box below syncs off the same saved row. With no kit the
  // cover is the project row's, and the edit writes it through
  // the standing studio save — the write the Review step's
  // draft field makes — and the local project state, so the
  // resolution above lands on the new line ahead of the
  // generation read's older copy.
  const kitStands = !!saved?.post_kit;
  const canEditFrameCover = !!coverText && (kitStands || !!generation?.studio_project_id);
  const startFrameCoverEdit = () => {
    setFrameCoverDraft(coverText);
    setFrameCoverError(null);
    setFrameCoverEditing(true);
  };
  const cancelFrameCoverEdit = () => {
    setFrameCoverEditing(false);
    setFrameCoverError(null);
  };
  // A click on the painted words opens the editor; the click a
  // drag ends in does not. The drag's own handlers record the
  // press (coverPressRef, with the state above): a press that
  // travelled past the slop was a drag, and its click is read
  // and spent here instead of opening anything.
  const handleFrameCoverWordsClick = () => {
    const press = coverPressRef.current;
    coverPressRef.current = null;
    if (press?.moved) return;
    startFrameCoverEdit();
  };
  const saveFrameCover = async () => {
    if (frameCoverBusy) return;
    const next = frameCoverDraft.trim();
    if (!next) return;
    if (next === coverText) {
      setFrameCoverEditing(false);
      return;
    }
    if (next.length > FRAME_COVER_MAX_CHARS) {
      setFrameCoverError(`Cover text holds at most ${FRAME_COVER_MAX_CHARS} characters.`);
      return;
    }
    if (next.split(/\s+/).length > FRAME_COVER_MAX_WORDS) {
      setFrameCoverError(`Cover text holds at most ${FRAME_COVER_MAX_WORDS} words.`);
      return;
    }
    setFrameCoverBusy(true);
    setFrameCoverError(null);
    try {
      if (kitStands) {
        const res = await api.updatePostKitCoverText(saved.id, next);
        const nextKit = res && typeof res === "object" && res.post_kit ? res.post_kit : res;
        setSaved((current) => (current ? { ...current, post_kit: nextKit } : current));
      } else {
        await api.updateStudioProject(generation?.studio_project_id, { cover_text: next });
        setProjectCoverText(next);
      }
      setFrameCoverEditing(false);
    } catch (err) {
      // The stored value is untouched on a refusal, so the typed
      // words stay in the open editor with the error.
      setFrameCoverError(getErrorMessage(err));
    } finally {
      setFrameCoverBusy(false);
    }
  };
  // The cover text's drag (Kasra's order, Dec 12 2026): the
  // founder drags the cover on the phone itself, up and down —
  // the position stepper that stood beside the phone is gone.
  // A drag measures itself against the phone's own shown
  // height: one step is the standing 2% of the frame height,
  // so the drag lands on the same step counts the stepper
  // wrote, through the same clamp — the fence (the block
  // always inside its safe band) holds exactly as it did, the
  // dragged position saves with the project through the same
  // per-video draft path, and the cover download paints exactly
  // the dragged position, because the still, the download and
  // the drag all read the one coverOffsetSteps value. An
  // untouched project stands at zero — the standing centre —
  // and paints exactly as it always did. The seat is a slider
  // for the keyboard as well: arrows move one step (Shift
  // moves five), Home and End rest at the band's edges.
  const coverDragRef = useRef(null);
  const onCoverDragStart = (event) => {
    coverPressRef.current = { y: event.clientY, moved: false };
    if (!coverText || !coverBounds) return;
    const rect = event.currentTarget.getBoundingClientRect();
    if (!rect.height) return;
    coverDragRef.current = { y: event.clientY, steps: coverOffsetSteps, height: rect.height };
    event.currentTarget.setPointerCapture?.(event.pointerId);
  };
  const onCoverDragMove = (event) => {
    const press = coverPressRef.current;
    if (press && Math.abs(event.clientY - press.y) > COVER_PRESS_SLOP_PX) press.moved = true;
    const drag = coverDragRef.current;
    if (!drag || !coverBounds) return;
    const stepPx = drag.height * COVER_POSITION_STEP;
    if (!stepPx) return;
    const delta = Math.round((event.clientY - drag.y) / stepPx);
    if (delta !== 0) {
      setCoverOffsetSteps(clampCoverSteps(drag.steps + delta, coverBounds, COVER_HEIGHT));
    }
  };
  const onCoverDragEnd = () => { coverDragRef.current = null; };
  const onCoverPositionKeyDown = (event) => {
    // While the frame editor stands open over the phone, this
    // seat's keys are the editor's: an arrow or Home/End press
    // inside its field moves the text cursor, never the cover.
    if (frameCoverEditing) return;
    if (!coverText || !coverBounds) return;
    const jump = event.shiftKey ? 5 : 1;
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setCoverOffsetSteps(clampCoverSteps(coverOffsetSteps - jump, coverBounds, COVER_HEIGHT));
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setCoverOffsetSteps(clampCoverSteps(coverOffsetSteps + jump, coverBounds, COVER_HEIGHT));
    } else if (event.key === "Home") {
      event.preventDefault();
      setCoverOffsetSteps(coverPositionRange.min);
    } else if (event.key === "End") {
      event.preventDefault();
      setCoverOffsetSteps(coverPositionRange.max);
    }
  };
  const coverStillKey = result?.url
    ? JSON.stringify([result.url, coverTime, coverText, coverFont, coverAccent, coverFontColor, coverScale, textStyle, coverOffsetSteps])
    : null;

  // A new export retires the old still whole: no frame seat and no
  // built image from the previous video may stand under the new one.
  useEffect(() => {
    setCoverTime(null);
    setCoverStill(null);
  }, [result?.url]);

  // A new export or a new save retires an open frame editor with
  // the still: its draft was typed against the cover that stood
  // then, the History seat's close-on-a-fresh-kit rule carried to
  // this seat.
  useEffect(() => {
    setFrameCoverEditing(false);
    setFrameCoverError(null);
  }, [result?.url, saved?.id]);

  // The auto-pick names the first frame seat: the sharpest frame
  // past the hook window, the pick the cover build has always made
  // (Nov 30 2026) — now named as a seat the card holds, so the
  // founder sees it and can move it.
  useEffect(() => {
    if (!result?.url || coverTime !== null) return undefined;
    let cancelled = false;
    (async () => {
      try {
        if (document.fonts?.load) {
          await document.fonts.load(`100px ${fontStack(coverFont)}`).catch(() => {});
        }
        const picked = await pickCoverFrameTime({
          src: result.url,
          durationHint: duration,
          hookWindowEnd: coverHookWindowEnd,
        });
        if (!cancelled) setCoverTime(picked.time);
      } catch {
        // No pick could be read: the first frame stands as the seat
        // and the still build below still has a frame to show.
        if (!cancelled) setCoverTime(0);
      }
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [result?.url, coverTime]);

  // The still itself: built at the standing seat with the standing
  // picks, rebuilt whenever any of them moves. A short settle
  // keeps a slider drag from building on every tick; a build that
  // lands after its inputs moved again is dropped by the key.
  useEffect(() => {
    if (!result?.url || coverTime === null || !coverStillKey) return undefined;
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        if (document.fonts?.load) {
          await document.fonts.load(`100px ${fontStack(coverFont)}`).catch(() => {});
        }
        const blob = await buildCoverFrameBlob({
          src: result.url,
          time: coverTime,
          paintText: paintCoverText,
        });
        if (cancelled) return;
        const url = URL.createObjectURL(blob);
        setCoverStill((previous) => {
          if (previous?.url) {
            try { URL.revokeObjectURL(previous.url); } catch { /* already gone */ }
          }
          return { url, blob, key: coverStillKey };
        });
        setCoverError(null);
      } catch (e) {
        if (!cancelled) setCoverError(e?.message || "The cover image could not be built. Try again.");
      }
    }, 150);
    return () => { cancelled = true; clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [coverStillKey]);

  const deliverCoverBlob = (blob) => {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = buildCoverFilename(result.name);
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => {
      try { URL.revokeObjectURL(url); } catch { /* already gone */ }
    }, 4000);
  };

  const downloadCover = async () => {
    if (!result?.url || coverBusy) return;
    // The shown still is the file: when it stands current, the
    // download delivers its exact blob — never a re-picked frame.
    if (coverStill && coverStill.key === coverStillKey) {
      deliverCoverBlob(coverStill.blob);
      return;
    }
    setCoverBusy(true);
    setCoverError(null);
    try {
      if (document.fonts?.load) {
        await document.fonts.load(`100px ${fontStack(coverFont)}`).catch(() => {});
      }
      const blob = coverTime !== null
        ? await buildCoverFrameBlob({ src: result.url, time: coverTime, paintText: paintCoverText })
        : await buildCoverBlob({
            src: result.url,
            durationHint: duration,
            hookWindowEnd: coverHookWindowEnd,
            paintText: paintCoverText,
          });
      deliverCoverBlob(blob);
    } catch (e) {
      setCoverError(e?.message || "The cover image could not be built. Try again.");
    } finally {
      setCoverBusy(false);
    }
  };

  // The finished video itself, taken from this card (Kasra's
  // order, Dec 10 2026): the same export the founder previewed
  // and approved in the editor above, delivered as the file the
  // export produced — no re-export, no re-render.
  const downloadFullVideo = () => {
    if (!result?.blob) return;
    const url = URL.createObjectURL(result.blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = result.name;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => {
      try { URL.revokeObjectURL(url); } catch { /* already gone */ }
    }, 4000);
  };

  const interval = tickInterval(duration);
  const ticks = [];
  if (duration > 0) {
    for (let t = 0; t <= duration; t += interval) ticks.push(t);
    if (ticks[ticks.length - 1] < duration - interval * 0.3) ticks.push(duration);
  }

  const activeDevice = DEVICES.find((d) => d.id === device) || DEVICES[0];
  const activePreset = PRESETS.find((p) => p.id === preset) || PRESETS[0];
  const safetyCw = activePreset.id === "source" ? Math.round(BASE_PHONE_H * activeDevice.aspect) : activePreset.w;
  const safetyCh = activePreset.id === "source" ? Math.round(BASE_PHONE_H * (activeDevice.heightRatio || 1) * mockupStretchY) : activePreset.h;
  const hookSafety = hookEnabled
    ? checkOverlaySafety(
        getHookBounds(safetyCw, safetyCh, hookText, hookOffsetX, hookOffsetY, fontStack(captionFont), captionScale),
        safetyCw,
        safetyCh,
        captionScale,
        "hook",
        hookOffsetX,
        hookOffsetY
      )
    : { ok: true, issues: [], message: null };
  const ctaSafety = ctaEnabled
    ? checkOverlaySafety(
        getEndCardBounds(safetyCw, safetyCh, ctaHeadline, ctaHandle, ctaOffsetX, ctaOffsetY, fontStack(ctaFont), ctaScale),
        safetyCw,
        safetyCh,
        ctaScale,
        "cta",
        ctaOffsetX,
        ctaOffsetY
      )
    : { ok: true, issues: [], message: null };

  // Neither column scrolls inside itself (Kasra's order, Nov 28
  // 2026): the settings panel stands in the page's own flow and the
  // preview column is sticky beside it. Sticky has to be on the
  // COLUMN — a sticky card inside a column that also holds the
  // player and the export result has almost no travel, which is
  // the bug this layout replaced. The columns used to cap below
  // the header and scroll inside their own slim bars; the preview
  // column's bar stood beside the player no matter how carefully
  // its height was budgeted, so the caps and the inner scroll are
  // gone whole. The sticky seat itself left with the Nov 30 2026
  // shared height and returned on Dec 23 2026 (Kasra's order) in
  // natural-height form: no height budget and no inner scroll —
  // the column stands at its own height and sticks as one piece,
  // so the phone holds the top of the view while the settings
  // column scrolls past it.
  const settingsRef = useRef(null);
  const appendNotReady = appendItems.length > 0 && !appendMeta;
  // Drag-and-drop import: files dragged from the desktop over the base
  // frame or the second clip's area light the target up, and a drop
  // lands the files in that slot. The second clip's tiles also name
  // the position a drop is hovering, so the drop inserts there.
  const [baseDragOver, setBaseDragOver] = useState(false);
  const [appendDragOver, setAppendDragOver] = useState(false);
  const [appendDropIndex, setAppendDropIndex] = useState(null);
  const dragCarriesFiles = (event) => Array.from(event.dataTransfer?.types || []).includes("Files");
  const appendDropHandlers = {
    onDragOver: (event) => {
      if (!dragCarriesFiles(event)) return;
      event.preventDefault();
      setAppendDragOver(true);
      // The insertion seat belongs to the tile under the drag, and
      // only to it (audit finding, Dec 10 2026): a drag that moves
      // off the tiles onto the area around them — the add row, the
      // list's own background — gives the seat back, so the drop
      // appends at the end instead of landing at the last-hovered
      // tile's seat. A tile's own dragOver sets the seat first (it
      // stands nearer the target than these shared handlers), and
      // the closest() check keeps that seat standing.
      const overTile = event.target?.closest?.(
        '[data-testid^="append-item-row-"], [data-testid^="append-image-row-"]');
      if (!overTile) setAppendDropIndex(null);
    },
    onDragLeave: (event) => {
      if (event.currentTarget.contains(event.relatedTarget)) return;
      setAppendDragOver(false);
      setAppendDropIndex(null);
    },
    onDrop: (event) => {
      if (!dragCarriesFiles(event)) return;
      event.preventDefault();
      setAppendDragOver(false);
      const at = appendDropIndex;
      setAppendDropIndex(null);
      importDroppedAppendFiles(event.dataTransfer?.files, at);
    },
  };
  // The plan's recording note, when there is a plan behind this clip. Sits at
  // the top of the settings column rather than inside a group: only one group
  // is open at a time, and the instruction has to stay readable while the
  // founder works through Base clip & look or Second clip.
  const recordBrief = (generation?.demo_brief || "").trim();

  return (
    // Radix tooltips need a provider ancestor; the app has none, and the
    // transport buttons are the first tooltips on this page.
    <TooltipProvider delayDuration={200}>
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3" data-testid="edit-session-toolbar">
      <div className="flex items-center gap-2" role="group" aria-label="Edit history">
        <Button size="sm" variant="secondary" className="h-9 w-9 p-0" disabled={!draftReady || recording || !session.canUndo} onClick={session.undo} data-testid="demo-cta-undo" aria-label="Undo" title="Undo (Ctrl/Cmd+Z)"><Undo2 className="h-4 w-4" /></Button>
        <Button size="sm" variant="secondary" className="h-9 w-9 p-0" disabled={!draftReady || recording || !session.canRedo} onClick={session.redo} data-testid="demo-cta-redo" aria-label="Redo" title="Redo (Ctrl/Cmd+Shift+Z)"><Redo2 className="h-4 w-4" /></Button>
      </div>
      {/* No draft-save words stand here anymore (Nov 27 2026, Kasra's
          order): a completed draft write is the one green check in
          the top chrome. A draft that failed to LOAD still names
          itself in this seat — that is a failure with remedies
          beside it, not a save status. A failed draft WRITE keeps
          its Retry draft save button below, driven by the session's
          own state exactly as before. */}
      {draftLoadError && <p role="alert" className="text-sm text-destructive-text" data-testid="draft-save-status">{draftLoadError}</p>}
      {draftLoadError && <div className="flex gap-2"><Button size="sm" variant="secondary" onClick={() => setDraftLoadAttempt((n) => n + 1)}>Retry recovery</Button><Button size="sm" variant="secondary" onClick={() => { setDraftLoadError(null); setDraftReady(true); }}>Start without recovery</Button></div>}
      {session.saveStatus.startsWith("Draft not saved") && <Button size="sm" variant="secondary" onClick={session.saveNow}>Retry draft save</Button>}
    </div>
    {/* The two columns are independent (Kasra's order, Dec 12
        2026, superseding the shared height of Nov 30 2026): the
        grid aligns them at the start, each takes its own natural
        height, and the preview column takes a full half of the
        section's width on desktop. Expanding any settings card
        grows the settings column alone — the preview keeps its
        exact height, spacing and design in every state. */}
    <div inert={!draftReady ? true : undefined} className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div className="relative flex min-w-0 flex-col">
        {/* Plain page flow — no inner scroll container (Nov 28 2026):
            the groups scroll with the page like every other page's
            content. The grid stretches both columns to one shared
            height (Kasra's order, Nov 30 2026), but this column's
            stack takes its natural height (Kasra's order, Dec 1
            2026): the flex-1 that filled the shared height existed
            only to feed the End Card's foot anchor, and both are
            gone, so the sections stack from the top and any free
            height lands below the last one. */}
        <div
          ref={settingsRef}
          inert={recording ? true : undefined}
          className="flex flex-col gap-7"
        >
        {/* The file input lives outside the collapsible section content on
            purpose. The preview frame's Upload button drives it by ref from
            outside every group, and collapsed groups unmount their children —
            so an input nested in here becomes a null ref the moment another
            group opens, and the button silently stops working. `sr-only`
            keeps it out of sight; the aria-label keeps it named for
            assistive tech. */}
        <input
          ref={fileInputRef}
          type="file"
          accept="video/*"
          aria-label="Choose a video file"
          data-testid="demo-cta-file-input"
          className="sr-only"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) handleFile(file, { saveToLibrary: true });
          }}
        />
        {/* The added clip drives a separate input for the same reason: one input
            per source, so neither upload can clobber the other. Resetting the
            value lets the same file be picked twice in a row. It only exists
            once a base does — two upload doors with no clip loaded read as a
            broken choice, and the section button below covers the same input. */}
        {videoUrl && (
        <input
          ref={appendInputRef}
          type="file"
          accept="video/*"
          aria-label="Choose a clip to add after base"
          data-testid="append-upload-input"
          className="sr-only"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) addAppendVideoFile(file);
          }}
        />
        )}
        {/* The images input is its own door for the same reason: one input
            per source. Capture e.target.files into a plain Array BEFORE
            clearing e.target.value = "", because FileList is a live
            collection that is emptied in-place by value = "" in real
            browsers. */}
        {videoUrl && (
        <input
          ref={appendImagesInputRef}
          type="file"
          accept="image/*"
          multiple
          aria-label="Choose images to add after base"
          data-testid="append-images-input"
          className="sr-only"
          onChange={(e) => {
            const files = e.target.files ? Array.from(e.target.files) : [];
            e.target.value = "";
            if (files.length) addAppendImageFiles(files);
          }}
        />
        )}
        {/* The recording note reads until the demo exists: once the second
            clip is attached the founder has done what it asked, and a
            standing instruction for finished work reads as an unanswered
            debt. Removing the clip brings it back. */}
        {recordBrief && appendItems.length === 0 && <RecordBriefNote brief={recordBrief} />}
        {/* Base clip & look carries the same container as every
            other editor section (Kasra's order, Nov 29 2026,
            reversing the Nov 28 2026 bare ruling for this one
            section): all five section headers match. */}
        <EditorSection title="Base clip & look" icon={Film} lead pinned open={openSections.source} testId="demo-cta-source" summary={videoUrl ? `${{ cover: "Cover", contain: "Contain", fill: "Fill" }[videoFit] || "Cover"} · ${videoScale.toFixed(2)}x` : "No clip loaded"}>
          {generation ? (
            <>
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <Badge variant="secondary">Hook + Story</Badge>
                {videoMeta && <span className="text-muted-foreground">{videoMeta.w}x{videoMeta.h} • {baseDuration.toFixed(1)}s{baseStart > 0 ? " used" : ""}</span>}
              </div>
              {loadingSource && (
                <p className="flex items-center gap-2 text-sm text-muted-foreground">
                  Loading the finished render…
                </p>
              )}
            </>
          ) : null}
          <div className="flex flex-wrap items-center gap-2">
            {/* The frame carries the upload action in both routes, so no
                second upload button stands in this group. The library
                pop-up is a different door — it browses what is already
                filed — so it stands here as its own button. The input
                itself lives above the sections — the frame's button
                drives it by ref — since collapsed groups unmount their
                children. */}
            <Button
              variant="secondary"
              size="sm"
              className="h-10"
              onClick={() => setPickerSlot("base")}
              data-testid="base-library-button"
            >
              <Images className="h-3.5 w-3.5" />
              <span>Choose from your library</span>
            </Button>
            {sourceFileName && (
              <>
                {/* The row hugs its clip (Kasra's order, Nov 28
                    2026): the name stands at its natural width —
                    no flex-1 filler stretching a blank area
                    across the row to a far-edge Remove. */}
                <span className="min-w-0 truncate text-sm text-muted-foreground" title={sourceFileName}>
                  {sourceFileName}
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  className="h-10"
                  onClick={clearSource}
                  title={generation ? "Remove this upload and go back to the finished render" : "Remove this clip and choose another"}
                  data-testid="demo-cta-remove-source"
                >
                  <X className="h-3.5 w-3.5" />
                  <span>Remove</span>
                </Button>
              </>
            )}
          </div>
          {sourceReplaced && generation && (
            <p className="text-sm text-muted-foreground">
              Source replaced; export stays under this Hook + Story.
            </p>
          )}
          {/* No frame selection and no style pick stand in this
              section (ADRs 0374-0375): the base always applies Real
              Video, and the frame the composition resolves through
              is the shared device state at its default — no frame
              selection stands anywhere in the editor anymore
              (Nov 28 2026), and a stored pick heals to the default
              at restore. */}
          {videoUrl && (
            <label className="flex items-center gap-2 text-sm text-muted-foreground">
              <input type="checkbox" checked={baseMuted} data-testid="base-audio-mute"
                onChange={(event) => { invalidateSequence(); setBaseMuted(event.target.checked); }} />
              Mute base clip audio in preview and export
            </label>
          )}
          {/* Fine-tuning discloses inside Base clip & look rather than
              standing as its own group. Since ADR 0374 the crop is the
              only framing left here — the one framing a full-frame
              clip has — and the disclosure stands only once a clip is
              loaded, since the crop is all it holds. */}
          {videoUrl && (
          <details className="group rounded-xl border border-[color:var(--hairline)] bg-secondary/20 px-3 py-1.5" data-testid="fine-tune-framing">
            <GroupLabel as="summary" className="cursor-pointer list-none justify-between py-1 [&::-webkit-details-marker]:hidden">
              <span>Fine-tune framing</span>
              <ChevronDown className="h-4 w-4 shrink-0 transition-transform duration-200 group-open:rotate-180" />
            </GroupLabel>
            <div className="space-y-2 pb-2 pt-1">
            <div className="space-y-2">
              <SubLabel icon={Crop}>Video crop</SubLabel>
              <div className="flex items-center justify-between gap-2">
                <AppSelect value={videoFit} onChange={setVideoFit} className={CONTROL_CLASS} wrapClassName="min-w-0 flex-1" ariaLabel="Video fit"
                  options={[
                    { value: "cover", label: "Cover" },
                    { value: "contain", label: "Contain" },
                    { value: "fill", label: "Fill" },
                  ]}
                />
                <ResetButton onClick={() => { setVideoFit("cover"); updateZoomDraft({ scale: 1, offX: 0, offY: 0 }); }}>Reset</ResetButton>
              </div>
              {/* What each mode actually does, and the source size it is doing it
                  to. "Fill" reads as a synonym for "Cover" until you have seen
                  them side by side, and picking Fill to remove a blank strip
                  used to change nothing at all. Naming the consequence is the
                  difference between a control and a guess. */}
              <p className="text-sm text-muted-foreground">
                {VIDEO_FIT_HINTS[videoFit] || VIDEO_FIT_HINTS.cover}
                {videoMeta ? ` Source ${videoMeta.w}×${videoMeta.h}.` : ""}
              </p>
              <ControlSlider label="Zoom" value={videoScale} min={RANGES.videoScale.min} max={RANGES.videoScale.max} step={RANGES.videoScale.step} onChange={(scale) => updateZoomDraft({ scale })} format={(v) => `${v.toFixed(2)}x`} />
              <ControlSlider label="H offset" value={videoOffsetX} min={RANGES.videoOffset.min} max={RANGES.videoOffset.max} step={RANGES.videoOffset.step} onChange={(v) => updateZoomDraft({ offX: Math.round(v) })} format={(v) => `${Math.round(v)}%`} />
              <ControlSlider label="V offset" value={videoOffsetY} min={RANGES.videoOffset.min} max={RANGES.videoOffset.max} step={RANGES.videoOffset.step} onChange={(v) => updateZoomDraft({ offY: Math.round(v) })} format={(v) => `${Math.round(v)}%`} />
            </div>
            </div>
          </details>
          )}
        </EditorSection>

        {/* The appended clip lives in its own group so Base clip & look stays
            about the base: one clip per group, and the style picker lives
            in this group alone — the base always stands as Real Video
            (ADR 0374). Gated on a loaded base — offering an "after"
            before there is a "before" was the second upload button
            nobody could place. */}
        {/* While no second clip is in use the panel does not stand at
            all (Kasra's order, Dec 10 2026): one slim add row carries
            the slot's two doors and its drop target, and the full
            panel below takes its place the moment an item lands. */}
        {videoUrl && appendItems.length === 0 && (
          <SectionCard flush className="demo-cta-panel" data-testid="demo-cta-second-door">
            <div
              className={`row-pad flex flex-wrap items-center gap-2 rounded-xl ${appendDragOver ? "outline outline-2 outline-[color:var(--brand-indigo)]" : ""}`}
              data-testid="append-door-drop-zone"
              {...appendDropHandlers}
            >
              <Button
                variant="secondary"
                size="sm"
                className="h-10"
                onClick={() => setPickerSlot("append")}
                data-testid="append-upload-button"
              >
                <Upload className="h-3.5 w-3.5" />
                <span>Add second clip</span>
              </Button>
              <Button
                variant="secondary"
                size="sm"
                className="h-10"
                onClick={() => setPickerSlot("append")}
                data-testid="append-images-button"
              >
                <Images className="h-3.5 w-3.5" />
                <span>Add images</span>
              </Button>
            </div>
            {appendDragOver && (
              <p className="px-4 pb-3 text-sm text-muted-foreground" data-testid="append-drop-hint">
                {appendDropIndex != null ? `Release to place it as Item ${appendDropIndex + 1}` : "Release to add to the second clip"}
              </p>
            )}
            {appendError && <p role="alert" className="px-4 pb-3 text-sm text-destructive-text">{appendError}</p>}
          </SectionCard>
        )}
        {videoUrl && appendItems.length > 0 && (
        <EditorSection title="Second clip" icon={Smartphone} open={openSections.second} onToggle={() => toggleSection("second")} testId="demo-cta-second" summary={`${appendItems.length} ${appendItems.length === 1 ? "item" : "items"}`}>
          {/* Both add buttons open the library pop-up — the one browse
              surface for the slot. The device inputs stay one tap away
              inside the pop-up, so uploading something new still starts
              here. The row is also a drop target: files dropped on it
              join the end of the sequence. */}
          <div
            className={`flex flex-wrap items-center gap-2 rounded-xl ${appendDragOver ? "outline outline-2 outline-[color:var(--brand-indigo)]" : ""}`}
            data-testid="append-drop-zone"
            {...appendDropHandlers}
          >
            <Button
              variant="secondary"
              size="sm"
              className="h-10"
              onClick={() => setPickerSlot("append")}
              data-testid="append-upload-button"
            >
              <Upload className="h-3.5 w-3.5" />
              <span>{appendItems.length ? "Add another clip" : "Add second clip"}</span>
            </Button>
            <Button
              variant="secondary"
              size="sm"
              className="h-10"
              onClick={() => setPickerSlot("append")}
              data-testid="append-images-button"
            >
              <Images className="h-3.5 w-3.5" />
              <span>{appendItems.length ? "Add more images" : "Add images"}</span>
            </Button>
            {appendName && (
              <span className="min-w-0 flex-1 truncate text-sm text-muted-foreground" title={appendName} data-testid="append-file-name">
                {appendName}
                {appendMeta && Number.isFinite(appendMeta.d) ? ` • ${appendDuration.toFixed(1)}s${appendStart > 0 ? " used" : ""}` : ""}
              </span>
            )}
            {appendItems.length > 0 && (
              <Button
                variant="secondary"
                size="sm"
                className="h-10"
                onClick={removeAppend}
                title="Remove the second clip"
                data-testid="append-remove"
              >
                <X className="h-3.5 w-3.5" />
                <span>Remove</span>
              </Button>
            )}
          </div>
          {appendDragOver && (
            <p className="text-sm text-muted-foreground" data-testid="append-drop-hint">
              {appendDropIndex != null ? `Release to place it as Item ${appendDropIndex + 1}` : "Release to add to the second clip"}
            </p>
          )}
          {appendError && <p role="alert" className="text-sm text-destructive-text">{appendError}</p>}
          {!appendMeta && !appendError && appendItems.length > 0 && <p role="status" className="text-sm text-muted-foreground">{appendShape === "images" ? "Loading added images…" : appendShape === "mixed" ? "Loading the second clip sequence…" : "Loading added clip…"}</p>}
          {appendItems.length > 0 && (
            <div
              className={`space-y-2 rounded-xl ${appendDragOver ? "outline outline-2 outline-[color:var(--brand-indigo)]" : ""}`}
              data-testid="append-sequence-list"
              {...appendDropHandlers}
            >
              {appendShape === "images" ? (
                <SubLabel icon={Images}>Image sequence · {appendItems.length} {appendItems.length === 1 ? "item" : "items"} · in your order</SubLabel>
              ) : (
                <SubLabel icon={Images}>Second clip sequence · {appendItems.length} {appendItems.length === 1 ? "item" : "items"} · in your order</SubLabel>
              )}
              {/* The sequence stands as one row of short equal tiles in
                  the founder's order, inside this card (Kasra's approved
                  editor mockup v3, Nov 27 2026; build ordered Nov 28
                  2026): one short tile per item — kind carried by its
                  icon, never by its name — and the dashed add tile
                  stands last in the row, opening the same library pop-up
                  as the top row's doors. The top row stands as the one
                  other add door, for the empty sequence that has no tile
                  row yet. This supersedes the later Nov 27 2026 order
                  that took the add tile out of the row. A still's hold
                  and motion controls stand under the row, one line per
                  still, so the tiles themselves stay short. */}
              <div className="flex flex-wrap items-stretch gap-2">
              {appendItems.map((entry, index) => entry.kind === "image" ? (
                <div
                  key={entry.id}
                  className={`flex min-w-[10rem] flex-1 items-center gap-1 rounded-xl border bg-secondary/20 px-2.5 py-1.5 ${appendDropIndex === index ? "border-[color:var(--brand-indigo)]" : "border-[color:var(--hairline)]"}`}
                  data-testid={`append-image-row-${entry.id}`}
                  onDragOver={(event) => { if (dragCarriesFiles(event)) setAppendDropIndex(index); }}
                >
                  <ImageIcon className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="min-w-0 flex-1 truncate text-sm" title={entry.name}>Item {index + 1} · {entry.name}</span>
                  <Button variant="secondary" size="sm" className="h-8 w-8" disabled={index === 0} onClick={() => moveAppendItem(entry.id, -1)} data-testid={`append-image-up-${entry.id}`} title="Move earlier" aria-label={`Move ${entry.name} earlier`}>
                    <ChevronUp className="h-3.5 w-3.5" />
                  </Button>
                  <Button variant="secondary" size="sm" className="h-8 w-8" disabled={index === appendItems.length - 1} onClick={() => moveAppendItem(entry.id, 1)} data-testid={`append-image-down-${entry.id}`} title="Move later" aria-label={`Move ${entry.name} later`}>
                    <ChevronDown className="h-3.5 w-3.5" />
                  </Button>
                  <Button variant="secondary" size="sm" className="h-8 w-8" onClick={() => removeAppendItem(entry.id)} data-testid={`append-image-remove-${entry.id}`} title="Remove this image" aria-label={`Remove ${entry.name}`}>
                    <X className="h-3.5 w-3.5" />
                  </Button>
                </div>
              ) : (
                <div
                  key={entry.id}
                  className={`flex min-w-[10rem] flex-1 items-center gap-1 rounded-xl border bg-secondary/20 px-2.5 py-1.5 ${appendDropIndex === index ? "border-[color:var(--brand-indigo)]" : "border-[color:var(--hairline)]"}`}
                  data-testid={`append-item-row-${entry.id}`}
                  onDragOver={(event) => { if (dragCarriesFiles(event)) setAppendDropIndex(index); }}
                >
                  <Film className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="min-w-0 flex-1 truncate text-sm" title={entry.name}>Item {index + 1} · {entry.name}</span>
                  {(() => {
                    const rowDuration = appendShape === "single" ? appendMeta?.d : appendVideoMeta[entry.id]?.d;
                    return Number.isFinite(rowDuration) ? <span className="shrink-0 text-sm text-muted-foreground">{rowDuration.toFixed(1)}s</span> : null;
                  })()}
                  <Button variant="secondary" size="sm" className="h-8 w-8" disabled={index === 0} onClick={() => moveAppendItem(entry.id, -1)} data-testid={`append-item-up-${entry.id}`} title="Move earlier" aria-label={`Move ${entry.name} earlier`}>
                    <ChevronUp className="h-3.5 w-3.5" />
                  </Button>
                  <Button variant="secondary" size="sm" className="h-8 w-8" disabled={index === appendItems.length - 1} onClick={() => moveAppendItem(entry.id, 1)} data-testid={`append-item-down-${entry.id}`} title="Move later" aria-label={`Move ${entry.name} later`}>
                    <ChevronDown className="h-3.5 w-3.5" />
                  </Button>
                  <Button variant="secondary" size="sm" className="h-8 w-8" onClick={() => removeAppendItem(entry.id)} data-testid={`append-item-remove-${entry.id}`} title="Remove this clip" aria-label={`Remove ${entry.name}`}>
                    <X className="h-3.5 w-3.5" />
                  </Button>
                </div>
              ))}
                <button
                  type="button"
                  onClick={() => setPickerSlot("append")}
                  data-testid="append-add-tile"
                  title="Add to the second clip"
                  aria-label="Add to the second clip"
                  className="focus-ring flex min-w-[3.5rem] flex-1 items-center justify-center gap-1.5 rounded-xl border border-dashed border-[color:var(--hairline-strong)] px-2.5 py-1.5 text-sm text-[color:var(--brand-indigo)] transition-colors hover:border-[color:var(--brand-indigo)]"
                >
                  <Plus className="h-4 w-4" />
                  <span>Add</span>
                </button>
              </div>
              {appendItems.some((entry) => entry.kind === "image") && (
                <div className="space-y-2">
                  {appendItems.map((entry, index) => entry.kind === "image" ? (
                    <div key={entry.id} className="flex flex-wrap items-end gap-3" data-testid={`append-image-settings-${entry.id}`}>
                      <span className="pb-2 text-sm text-muted-foreground">Item {index + 1}</span>
                      <div className="min-w-[10rem] flex-1">
                        <ControlSlider label="Show for" value={entry.seconds ?? IMAGE_SECONDS.default} min={IMAGE_SECONDS.min} max={IMAGE_SECONDS.max} step={IMAGE_SECONDS.step} onChange={(v) => setAppendImageSeconds(entry.id, v)} testId={`append-image-seconds-${entry.id}`} format={(v) => `${Number(v).toFixed(1)}s`} />
                      </div>
                      <div className="min-w-[10rem] flex-1 space-y-2">
                        <FieldLabel>Motion</FieldLabel>
                        <AppSelect value={normalizeImageMotion(entry.motion)} onChange={(v) => { setAppendImageMotion(entry.id, v); startScopedPreview("append"); }} className={CONTROL_CLASS} wrapClassName="w-full" ariaLabel={`Motion for ${entry.name}`} testId={`append-image-motion-${entry.id}`}
                          options={IMAGE_MOTIONS.map((motion) => ({ value: motion.id, label: motion.label }))}
                        />
                      </div>
                    </div>
                  ) : null)}
                </div>
              )}
            </div>
          )}
          {(appendItems.length > 0 || appendMeta) && (
            <div className="inset-panel" data-testid="append-look-row">
              {/* The second clip's look controls stand in ONE aligned
                  row, in a card wearing the trim cards' face (Kasra's
                  approved editor mockup v3, Nov 27 2026; build ordered
                  Nov 28 2026): Style, Transition, and — for the floating
                  phone — Animation, side by side. The pickers, their
                  choices and the standing defaults are unchanged; only
                  their seats moved into the row. The Background stays
                  below with the floating block it belongs to, and the
                  environment pick stays with the hand and propped
                  styles. */}
              <div className="flex flex-wrap gap-x-5 gap-y-3">
                {appendItems.length > 0 && (
                  <div className="min-w-[10rem] flex-1">
                    <StylePicker
                      label="Second clip style"
                      value={appendMode}
                      onChange={(id) => { invalidateSequence(); setAppendMode(id); startScopedPreview("append"); }}
                      prefix="append-mode-"
                    />
                  </div>
                )}
                {appendMeta && (
                  <div className="min-w-[10rem] flex-1">
                    <TransitionPicker
                      value={transition}
                      onChange={(id) => { invalidateSequence(); setTransition(id); startTransitionPreview(); }}
                    />
                  </div>
                )}
                {appendMeta && appendMode === "floating" && (
                  <div className="min-w-[10rem] flex-1">
                    <AnimationPicker value={appendAnim} onChange={(id) => { setAppendAnim(id); startScopedPreview("append"); }} prefix="append-" />
                  </div>
                )}
              </div>
            </div>
          )}
          {appendMeta && reduceMotion && (
            <p className="text-sm text-muted-foreground" data-testid="transition-reduced-motion">
              Reduced motion is on — transitions play as cuts in preview and export.
            </p>
          )}
          {appendMeta && (appendMode === "hand" || appendMode === "propped") && (
            <EnvGrid value={appendEnv} onChange={(id) => { setAppendEnv(id); startScopedPreview("append"); }} prefix="append-" />
          )}
          {/* No device frame selection stands here anymore
              (Kasra's order, Nov 28 2026): in this setup there is
              no frame selection at all — the composition resolves
              the shared device state at its default, and a stored
              pick heals to it at restore. The Background pick that
              shared this block stays. */}
          {appendMeta && appendMode === "floating" && (
            <BackgroundPicker value={appendBg} onChange={(id) => { setAppendBg(id); startScopedPreview("append"); }} prefix="append-" />
          )}
          {appendItems.length > 0 && (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-[color:var(--hairline)] bg-secondary/20 px-3 py-2 text-sm text-muted-foreground transition-colors hover:border-[color:var(--hairline-strong)] hover:text-foreground has-[:checked]:border-[color:var(--indigo-35)] has-[:checked]:bg-[color:var(--indigo-6)] has-[:checked]:text-foreground">
                <input type="checkbox" checked={appendOverlays} data-testid="append-overlays"
                  onChange={(event) => { invalidateSequence(); setAppendOverlays(event.target.checked); }} />
                Overlays on both clips
              </label>
              {/* A still is silent: the mute belongs to clips only, so a
                  sequence of stills alone never offers it. */}
              {appendItems.some((item) => item.kind === "video") && (
              <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-[color:var(--hairline)] bg-secondary/20 px-3 py-2 text-sm text-muted-foreground transition-colors hover:border-[color:var(--hairline-strong)] hover:text-foreground has-[:checked]:border-[color:var(--indigo-35)] has-[:checked]:bg-[color:var(--indigo-6)] has-[:checked]:text-foreground">
                <input type="checkbox" checked={appendMuted} data-testid="append-audio-mute"
                  onChange={(event) => { invalidateSequence(); setAppendMuted(event.target.checked); }} />
                Mute second clip · preview + export
              </label>
              )}
            </div>
          )}
          {/* The added clip's own Fine-tune framing (ADR 0266): the
              base's disclosure mirrored group for group — Phone size,
              Hand size & position, Mockup height, Phone screen
              position — with the added clip's own state, standing with
              the style picker (second media present, clip or image
              sequence) while each group follows the added clip's own
              style the way the base's groups follow its view. The
              Video crop is not repeated inside it: the added clip's
              own crop block stands below (ADR 0164). The hand group
              carries no drag hint — canvas drag and scroll still drive
              the base's lock framing, so the added clip's hand framing
              is set by these sliders alone. */}
          {appendItems.length > 0 && (
          <details className="group rounded-xl border border-[color:var(--hairline)] bg-secondary/20 px-3 py-1.5" data-testid="append-fine-tune-framing">
            <GroupLabel as="summary" className="cursor-pointer list-none justify-between py-1 [&::-webkit-details-marker]:hidden">
              <span>Fine-tune framing</span>
              <ChevronDown className="h-4 w-4 shrink-0 transition-transform duration-200 group-open:rotate-180" />
            </GroupLabel>
            <div className="space-y-2 pb-2 pt-1">
          {(appendMode === "floating" || appendMode === "propped") && (
              <ControlSlider label="Phone size" value={appendScale} min={RANGES.scale.min} max={RANGES.scale.max} step={RANGES.scale.step} onChange={setAppendScale} testId="append-phone-size-slider" format={(v) => `${Math.round(v * 100)}%`} />
          )}
          {appendMode === "hand" && (
            <div className="space-y-2 divider-fade pt-3">
              <SubLabel icon={Hand}>Hand size &amp; position</SubLabel>
              <ControlSlider label="Zoom" value={appendHandZoom} min={RANGES.handZoom.min} max={RANGES.handZoom.max} step={RANGES.handZoom.step} onChange={setAppendHandZoom} testId="append-hand-zoom-slider" format={(v) => `${v.toFixed(2)}x`} />
              <ControlSlider label="H position" value={appendHandPanX} min={RANGES.handPan.min} max={RANGES.handPan.max} step={RANGES.handPan.step} onChange={setAppendHandPanX} testId="append-hand-panx-slider" format={(v) => `${Math.round(v * 100)}%`} />
              <ControlSlider label="V position" value={appendHandPanY} min={RANGES.handPan.min} max={RANGES.handPan.max} step={RANGES.handPan.step} onChange={setAppendHandPanY} testId="append-hand-pany-slider" format={(v) => `${Math.round(v * 100)}%`} />
              <ResetButton testId="append-hand-transform-reset-btn" onClick={() => { setAppendHandZoom(1); setAppendHandPanX(0); setAppendHandPanY(0); }}>
                Reset hand framing
              </ResetButton>
            </div>
          )}
          <div className="space-y-2 divider-fade pt-3">
            <SubLabel icon={MoveVertical}>Mockup height</SubLabel>
            <div className="flex items-center gap-2">
              <Slider
                data-testid="append-mockup-height-slider"
                value={[appendMockupStretchY]}
                min={RANGES.mockupStretchY.min}
                max={RANGES.mockupStretchY.max}
                step={RANGES.mockupStretchY.step}
                onValueChange={([next]) => setAppendMockupStretchY(next)}
                className="flex-1"
                aria-label="Second clip mockup height"
              />
              <span className="w-12 shrink-0 text-right font-mono text-xs tabular-nums text-foreground">
                {Math.round(appendMockupStretchY * 100)}%
              </span>
              <ResetButton onClick={() => setAppendMockupStretchY(1)}>Reset</ResetButton>
            </div>
          </div>
          {appendMode === "hand" && (
            <div className="space-y-2 divider-fade pt-3" data-testid="append-screen-position-controls">
              <SubLabel icon={Move}>Phone screen position</SubLabel>
              {[
                ["Left", appendScreenX, setAppendScreenX, "left"],
                ["Top", appendScreenY, setAppendScreenY, "top"],
                ["Width", appendScreenW, setAppendScreenW, "width"],
                ["Height", appendScreenH, setAppendScreenH, "height"],
              ].map(([label, val, setter, key]) => (
                <div key={key} className="space-y-2">
                  <div className="flex items-baseline justify-between gap-2">
                    <FieldLabel>{label}</FieldLabel>
                    <span className="font-mono text-xs tabular-nums text-foreground">{(val * 100).toFixed(1)}</span>
                  </div>
                  <Slider
                    data-testid={`append-screen-${key}-slider`}
                    value={[val]}
                    min={RANGES.screen.min}
                    max={RANGES.screen.max}
                    step={RANGES.screen.step}
                    onValueChange={([next]) => setter(next)}
                  />
                </div>
              ))}
              <ResetButton testId="append-screen-reset-btn" onClick={() => { setAppendScreenX(DEFAULT_SCREEN.x); setAppendScreenY(DEFAULT_SCREEN.y); setAppendScreenW(DEFAULT_SCREEN.w); setAppendScreenH(DEFAULT_SCREEN.h); }}>
                Reset to photo screen
              </ResetButton>
            </div>
          )}
            </div>
          </details>
          )}
          {/* The added clip's own Video crop (ADR 0164): the same block the
              base carries in Fine-tune framing — fit, consequence hint,
              zoom, offsets, reset — with its own state, so how this clip
              fills the frame is its own choice and never the base's. It
              stands with the controls that arrive once the clip has
              loaded (appendMeta), below the audio and overlay toggles. */}
          {appendMeta && (
            <div className="space-y-2 divider-fade pt-3" data-testid="append-video-crop">
              <SubLabel icon={Crop}>Video crop</SubLabel>
              <div className="flex items-center justify-between gap-2">
                <AppSelect value={appendVideoFit} onChange={setAppendVideoFit} className={CONTROL_CLASS} wrapClassName="min-w-0 flex-1" ariaLabel="Second clip video fit" testId="append-video-fit"
                  options={[
                    { value: "cover", label: "Cover" },
                    { value: "contain", label: "Contain" },
                    { value: "fill", label: "Fill" },
                  ]}
                />
                <ResetButton testId="append-crop-reset" onClick={() => { setAppendVideoFit("cover"); setAppendVideoScale(1); setAppendVideoOffsetX(0); setAppendVideoOffsetY(0); }}>Reset</ResetButton>
              </div>
              {/* The base's hint discipline, against the added clip's own
                  source size: the two clips rarely share an aspect, so
                  each block names the clip it describes. */}
              <p className="text-sm text-muted-foreground">
                {VIDEO_FIT_HINTS[appendVideoFit] || VIDEO_FIT_HINTS.cover}
                {appendMeta ? ` Source ${appendMeta.w}×${appendMeta.h}.` : ""}
              </p>
              <ControlSlider label="Zoom" value={appendVideoScale} min={RANGES.videoScale.min} max={RANGES.videoScale.max} step={RANGES.videoScale.step} onChange={setAppendVideoScale} testId="append-crop-zoom-slider" format={(v) => `${v.toFixed(2)}x`} />
              <ControlSlider label="H offset" value={appendVideoOffsetX} min={RANGES.videoOffset.min} max={RANGES.videoOffset.max} step={RANGES.videoOffset.step} onChange={(v) => setAppendVideoOffsetX(Math.round(v))} testId="append-crop-hoffset-slider" format={(v) => `${Math.round(v)}%`} />
              <ControlSlider label="V offset" value={appendVideoOffsetY} min={RANGES.videoOffset.min} max={RANGES.videoOffset.max} step={RANGES.videoOffset.step} onChange={(v) => setAppendVideoOffsetY(Math.round(v))} testId="append-crop-voffset-slider" format={(v) => `${Math.round(v)}%`} />
            </div>
          )}
        </EditorSection>
        )}

        <EditorSection title="Opening text" icon={Type} open={openSections.hook} onToggle={() => toggleSection("hook")} testId="hook-controls" summary={hookEnabled ? `On · ${hookDuration.toFixed(1)}s` : "Off"} headerControl={(
            <OnOffDropDown label="Show hook text" testId="hook-toggle" ariaLabel="Show hook text" value={hookEnabled} onChange={(next) => { setHookEnabled(next); if (next) startScopedPreview("hook", true); }} />
          )}>
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm text-muted-foreground">Text to show at the opening</span>
              <div className="flex items-center gap-1.5" role="group" aria-label="Hook copy variants">
                <Chip
                  onClick={async () => {
                    if (await openingMessages.surprise()) startScopedPreview("hook");
                  }}
                  disabled={openingMessages.generating || recording}
                  testId="hook-variant-surprise"
                  ariaLabel="Generate a fresh hook message"
                >
                  {openingMessages.generating ? "Writing openings" : "Surprise me"}
                </Chip>
              </div>
            </div>
            <textarea
              data-testid="hook-text-input"
              aria-label="Text to show at the opening"
              value={hookText}
              onChange={(e) => openingMessages.updateText(e.target.value)}
              rows={3}
              placeholder="I built this so I'd stop journaling in Notes app"
              className={TEXTAREA_CLASS}
            />
          </div>
          {openingMessages.error && (
            <p role="alert" className="text-sm text-destructive-text" data-testid="hook-message-error">
              {openingMessages.error} <Link to="/brand">Review App Profile</Link>
            </p>
          )}
          <ControlSlider label="Visible for" value={hookDuration} min={RANGES.hookDuration.min} max={RANGES.hookDuration.max} step={RANGES.hookDuration.step} onChange={(val) => { setHookDuration(val); ensureScopedPreview("hook"); }} testId="hook-duration-slider" format={(v) => `${v.toFixed(1)}s`} />
          {/* The three look picks stand in ONE row of small selects
              (Kasra's approved simplification, Dec 10 2026), not three
              full-width stacked rows. Each cell is one disclosure; the
              parent-owned single-open state still closes the others.
              The Customize head stands at the LEFT above the whole
              row (Kasra's order, Dec 11 2026), like every other
              section head — it used to sit inside the Animation
              cell, with the other cells carrying its height as top
              padding; with the head over the row, the cells align
              on their own and the padding is gone. */}
          <div className="space-y-2">
          <SubLabel icon={SlidersHorizontal}>Customize</SubLabel>
          <div className="demo-cta-select-row flex flex-wrap items-start gap-2">
          <div className="min-w-0 flex-1 basis-36">
          {/* Caption face: each tile set in its own face so the choice is
              visual, not a name to imagine. Selected state is the indigo
              ring, the same language as the accent swatches below. */}
          <FontDisclosure
            testId="caption-fonts-disclosure"
            open={openDisclosure === "caption-font"}
            onToggle={() => toggleDisclosure("caption-font")}
            groupLabel="Caption font"
            currentLabel={(OVERLAY_FONTS.find((f) => f.id === captionFont) || {}).label}
          >
            <div className="grid grid-cols-3 gap-2">
              {OVERLAY_FONTS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  data-testid={`caption-font-${f.id}`}
                  onClick={() => { setCaptionFont(f.id); startScopedPreview("hook"); }}
                  aria-pressed={captionFont === f.id}
                  className={`focus-ring flex items-center gap-2 rounded-xl border px-3 py-2 text-left transition-colors ${
                    captionFont === f.id
                      ? "border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)]"
                      : "border-[color:var(--hairline)] hover:border-[color:var(--hairline-strong)]"
                  }`}
                >
                  <span aria-hidden="true" style={{ fontFamily: f.stack }} className="text-sm">Aa</span>
                  <span className="text-sm text-muted-foreground">{f.label}</span>
                </button>
              ))}
            </div>
          </FontDisclosure>
          </div>
          <div className="min-w-0 flex-1 basis-36">
          {/* Shared text treatment for hook, story and end card: one picker
              here, one state, all three painters. Scoped replay resets to
              the hook so the change is visible without scrubbing. */}
          <Disclosure testId="hook-style-disclosure" summary="Text style & accent">
            <div className="space-y-2 pb-2 pt-1">
            <GroupLabel icon={Type}>Text style</GroupLabel>
            <div className="grid grid-cols-3 gap-2" role="group" aria-label="Text style">
              {TEXT_STYLES.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  data-testid={`text-style-${s.id}`}
                  onClick={() => { setTextStyle(s.id); startScopedPreview("hook"); }}
                  aria-pressed={textStyle === s.id}
                  className={`focus-ring rounded-xl border px-3 py-2 text-left text-sm transition-colors ${
                    textStyle === s.id
                      ? "border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)]"
                      : "border-[color:var(--hairline)] hover:border-[color:var(--hairline-strong)]"
                  }`}
                >{s.label}</button>
              ))}
            </div>
          </div>
          <AccentPicker testPrefix="hook-accent" accent={overlayAccent} onAccentChange={(c) => { setOverlayAccent(c); startScopedPreview("hook"); }} />
          <FontColourPicker testPrefix="hook-font-colour" fontColor={overlayFontColor} onFontColorChange={(c) => { setOverlayFontColor(c); startScopedPreview("hook"); }} />
          </Disclosure>
          </div>
          <div className="min-w-0 flex-1 basis-36">
          <AnimDisclosure
            testId="caption-anim-disclosure"
            open={openDisclosure === "caption-animation"}
            onToggle={() => toggleDisclosure("caption-animation")}
            currentLabel={(OVERLAY_ANIMS.find((a) => a.id === captionAnim) || {}).label}
          >
            <EntranceGrid value={captionAnim} onChange={(id) => { setCaptionAnim(id); startScopedPreview("hook"); }} testPrefix="caption-anim" ariaLabel="Caption animation" />
            <div className="space-y-2">
              <ControlSlider label="Text size" value={captionScale} min={RANGES.overlayScale.min} max={RANGES.overlayScale.max} step={RANGES.overlayScale.step} onChange={(val) => { setCaptionScale(val); ensureScopedPreview("hook"); }} testId="caption-size-slider" format={(v) => `${Math.round(v * 100)}%`} />
              <ScalePresets value={captionScale} onChange={(val) => { setCaptionScale(val); startScopedPreview("hook"); }} testPrefix="caption-size-preset" ariaLabel="Caption size presets" />
            </div>
            <div className="flex items-center justify-end gap-2">
              <VerticalNudge label="Hook text position" upTestId="hook-nudge-up" downTestId="hook-nudge-down" onNudge={(dy) => setHookOffsetY((y) => y + dy)} />
            </div>
            {(hookOffsetX !== 0 || hookOffsetY !== 0) && (
              <ResetButton onClick={() => { setHookOffsetX(0); setHookOffsetY(0); }}>Reset position</ResetButton>
            )}
          </AnimDisclosure>
          </div>
          </div>
          </div>
        </EditorSection>

        <EditorSection title="Story Text" icon={Type} open={openSections.story} onToggle={() => toggleSection("story")} testId="story-controls" summary={storyEnabled ? "On" : "Off"} headerControl={(
            <OnOffDropDown label="Show story text" testId="story-toggle" ariaLabel="Show story text" value={storyEnabled} onChange={(next) => { setStoryEnabled(next); if (next) startScopedPreview("story", true); }} />
          )}>
          <label className="block space-y-2">
            <span className="text-sm text-muted-foreground">Text to show in the story</span>
            <textarea
              data-testid="story-text-input"
              value={storyText}
              onChange={(e) => setStoryText(e.target.value)}
              rows={3}
              placeholder="Add a detail, tip, or moment to your story"
              className={TEXTAREA_CLASS}
            />
          </label>
          {storyAvailable ? (
            <>
              <p className="text-sm text-muted-foreground" data-testid="story-timing-hint">
                Available: {storyWindow.min.toFixed(1)}–{storyWindow.max.toFixed(1)}s. Auto-keeps clear of hook & end card.
              </p>
              <ControlSlider label="Starts at" value={storyStart} min={storyWindow.min} max={Math.max(storyWindow.min, storyEnd - 0.1)} step={0.1} onChange={(start) => setStoryTiming({ start, end: storyEnd })} testId="story-start-slider" format={(v) => `${v.toFixed(1)}s`} />
              <ControlSlider label="Ends at" value={storyEnd} min={Math.min(storyWindow.max, storyStart + 0.1)} max={storyWindow.max} step={0.1} onChange={(end) => setStoryTiming({ start: storyStart, end })} testId="story-end-slider" format={(v) => `${v.toFixed(1)}s`} />
              <Button variant="secondary" size="sm" disabled={!storyEnabled || !storyText.trim()} onClick={() => startScopedPreview("story")} data-testid="story-preview-button">Preview Story text</Button>
            </>
          ) : (
            <p role="status" className="text-sm text-muted-foreground" data-testid="story-no-room">
              {videoMeta ? "No room for story text. Shorten hook or end card to free time." : "Upload a clip to time story text."}
            </p>
          )}
          <div className="flex items-center justify-end gap-2">
            <VerticalNudge label="Story text position" upTestId="story-nudge-up" downTestId="story-nudge-down" onNudge={(dy) => setStoryOffsetY((y) => y + dy)} />
          </div>
          {storyOffsetY !== 0 && <ResetButton onClick={() => setStoryOffsetY(0)}>Reset position</ResetButton>}
        </EditorSection>

        {/* This last section stacks in plain flow directly under
            Story Text (Kasra's order, Dec 1 2026). It carried an
            mt-auto foot anchor under the Nov 30 2026 shared-height
            round; in the exported editor the preview column runs
            far longer — the Export ready card and the post kit
            stand in it — so the anchor left a long dead stretch
            in the middle of this column. The anchor is gone: any
            free height lands below this section, outside the
            section flow. */}
        <EditorSection title="End Card" icon={Megaphone} open={openSections.cta} onToggle={() => toggleSection("cta")} testId="cta-controls" summary={ctaEnabled ? `On · ${ctaHeadline || "No text"} · ${ctaTimingMode === "full" ? "Full" : `${ctaDuration.toFixed(1)}s`}` : "Off"} headerControl={(
            <OnOffDropDown label="Show end card" testId="cta-toggle" ariaLabel="Show end card" value={ctaEnabled} onChange={(next) => { setCtaEnabled(next); if (next) startScopedPreview("cta", true); }} />
          )}>
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm text-muted-foreground">Call-to-action text</span>
              <div className="flex items-center gap-1.5" role="group" aria-label="CTA copy variants">
                <Chip
                  onClick={() => { surpriseCtaVariant(); startScopedPreview("cta"); }}
                  testId="cta-variant-surprise"
                  ariaLabel="Generate a fresh call-to-action"
                >
                  Surprise me
                </Chip>
              </div>
            </div>
            <input
              data-testid="cta-headline-input"
              aria-label="Call-to-action text"
              value={ctaHeadline}
              onChange={(e) => updateCtaHeadline(e.target.value)}
              placeholder="Try it free — link in bio"
              className={INPUT_CLASS}
            />
          </div>
          <label className="space-y-2">
            <span className="text-sm text-muted-foreground">Social handle (optional)</span>
            <input
              data-testid="cta-handle-input"
              value={ctaHandle}
              onChange={(e) => setCtaHandle(e.target.value)}
              placeholder="@yourhandle"
              className={INPUT_CLASS}
            />
          </label>
          <div className="space-y-2">
            <ControlSlider
              label="Visible for"
              value={ctaDuration}
              min={RANGES.ctaDuration.min}
              max={RANGES.ctaDuration.max}
              step={RANGES.ctaDuration.step}
              onChange={(val) => {
                setCtaTimingMode("custom");
                setCtaDuration(val);
                ensureScopedPreview("cta");
              }}
              testId="cta-duration-slider"
              format={(v) => (ctaTimingMode === "full" ? (duration > 0 ? `${duration.toFixed(1)}s` : "Full") : `${v.toFixed(1)}s`)}
            />
            <div className="flex items-center gap-2" role="group" aria-label="End-card timing presets">
              {CTA_TIMING_PRESETS.map((p) => {
                const active =
                  ctaTimingMode === p.id ||
                  (ctaTimingMode === "custom" && p.seconds !== null && Math.abs(ctaDuration - p.seconds) < 1e-6);
                return (
                  <button
                    key={p.id}
                    type="button"
                    data-testid={`cta-timing-${p.id}`}
                    onClick={() => { selectCtaTimingPreset(p.id); startScopedPreview("cta"); }}
                    aria-pressed={active}
                    className={`focus-ring flex-1 rounded-xl border px-3 py-2 text-sm transition-colors ${
                      active
                        ? "border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)] text-foreground"
                        : "border-[color:var(--hairline)] text-muted-foreground hover:border-[color:var(--hairline-strong)]"
                    }`}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>
          </div>
          {/* The End Card's look picks take the same select row as
              Opening text's (Dec 10 2026): Font and Animation side by
              side, the open one spanning the row. The Customize head
              stands at the LEFT above the whole row here too
              (Kasra's order, Dec 11 2026 — both rows adjusted). */}
          <div className="space-y-2">
          <SubLabel icon={SlidersHorizontal}>Customize</SubLabel>
          <div className="demo-cta-select-row flex flex-wrap items-start gap-2">
          <div className="min-w-0 flex-1 basis-36">
          <FontDisclosure
            testId="cta-fonts-disclosure"
            open={openDisclosure === "cta-font"}
            onToggle={() => toggleDisclosure("cta-font")}
            groupLabel="CTA font"
            currentLabel={(OVERLAY_FONTS.find((f) => f.id === ctaFont) || {}).label}
          >
            <div className="grid grid-cols-3 gap-2">
              {OVERLAY_FONTS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  data-testid={`cta-font-${f.id}`}
                  onClick={() => { setCtaFont(f.id); startScopedPreview("cta"); }}
                  aria-pressed={ctaFont === f.id}
                  className={`focus-ring flex items-center gap-2 rounded-xl border px-3 py-2 text-left transition-colors ${
                    ctaFont === f.id
                      ? "border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)]"
                      : "border-[color:var(--hairline)] hover:border-[color:var(--hairline-strong)]"
                  }`}
                >
                  <span aria-hidden="true" style={{ fontFamily: f.stack }} className="text-sm">Aa</span>
                  <span className="text-sm text-muted-foreground">{f.label}</span>
                </button>
              ))}
            </div>
          </FontDisclosure>
          </div>
          <div className="min-w-0 flex-1 basis-36">
          <AnimDisclosure
            testId="cta-anim-disclosure"
            open={openDisclosure === "cta-animation"}
            onToggle={() => toggleDisclosure("cta-animation")}
            currentLabel={(OVERLAY_ANIMS.find((a) => a.id === ctaAnim) || {}).label}
          >
            <EntranceGrid value={ctaAnim} onChange={(id) => { setCtaAnim(id); startScopedPreview("cta"); }} testPrefix="cta-anim" ariaLabel="CTA animation" />
            <div className="space-y-2">
              <ControlSlider label="Text size" value={ctaScale} min={RANGES.overlayScale.min} max={RANGES.overlayScale.max} step={RANGES.overlayScale.step} onChange={(val) => { setCtaScale(val); ensureScopedPreview("cta"); }} testId="cta-size-slider" format={(v) => `${Math.round(v * 100)}%`} />
              <ScalePresets value={ctaScale} onChange={(val) => { setCtaScale(val); startScopedPreview("cta"); }} testPrefix="cta-size-preset" ariaLabel="CTA size presets" />
            </div>
            <div className="flex items-center justify-end gap-2">
              <VerticalNudge label="End card position" upTestId="cta-nudge-up" downTestId="cta-nudge-down" onNudge={(dy) => setCtaOffsetY((y) => y + dy)} />
            </div>
            {(ctaOffsetX !== 0 || ctaOffsetY !== 0) && (
              <ResetButton onClick={() => { setCtaOffsetX(0); setCtaOffsetY(0); }}>Reset position</ResetButton>
            )}
          <AccentPicker testPrefix="overlay-accent" accent={overlayAccent} onAccentChange={(c) => { setOverlayAccent(c); startScopedPreview("cta"); }} />
          <FontColourPicker testPrefix="overlay-font-colour" fontColor={overlayFontColor} onFontColorChange={(c) => { setOverlayFontColor(c); startScopedPreview("cta"); }} />
          </AnimDisclosure>
          </div>
          </div>
          </div>
          <div className="space-y-3 divider-fade pt-3" data-testid="look-save-review">
            <SubLabel icon={Heart}>Happy with your look?</SubLabel>
            <div className="space-y-2" data-testid="look-presets-block">
              <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Look presets">
                {allLookPresets.map((look) => {
                  const active = isLookPresetActive(look);
                  return (
                    <div key={look.id} className="inline-flex items-center gap-1">
                      <Chip
                        active={active}
                        onClick={() => { applyLookPreset(look); startScopedPreview(hookEnabled ? "hook" : "cta"); }}
                        testId={`look-preset-${look.id}`}
                        ariaLabel={look.name}
                      >
                        {/* The look's two colours ride its chip
                            (Kasra's order, Dec 15 2026): the accent
                            dot, then the font colour dot overlapping
                            it — a look with no font colour stored
                            shows its accent in both seats, the
                            unset pick the look stands for. */}
                        <span aria-hidden="true" className="inline-flex shrink-0 items-center">
                          <span data-color={look.overlayAccent} className="h-3 w-3 rounded-full border border-[color:var(--hairline-strong)]" style={{ background: look.overlayAccent }} />
                          <span data-color={look.overlayFontColor || look.overlayAccent} className="-ml-1 h-3 w-3 rounded-full border border-[color:var(--hairline-strong)]" style={{ background: look.overlayFontColor || look.overlayAccent }} />
                        </span>
                        {look.name}
                      </Chip>
                      {!look.builtin && (
                        <button
                          type="button"
                          data-testid={`delete-look-preset-${look.id}`}
                          aria-label={`Remove ${look.name}`}
                          onClick={() => handleDeleteLookPreset(look.id)}
                          className="focus-ring rounded-full p-1.5 text-muted-foreground transition-colors hover:text-foreground"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
            {!canReviewLook && (
              <p className="text-sm text-muted-foreground" data-testid="look-review-hint">
                {recording ? "Wait for export to finish." : "Upload a clip to review before saving."}
              </p>
            )}
            <label className="flex items-start gap-2 text-sm text-muted-foreground">
              <Checkbox
                data-testid="look-reviewed-checkbox"
                checked={lookReviewed}
                disabled={!canReviewLook}
                onCheckedChange={(checked) => setReviewedLookKey(checked === true ? lookReviewKey : null)}
              />
              I&apos;ve reviewed it in the preview.
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="text"
                data-testid="look-preset-name-input"
                aria-label="Name your finished look"
                value={newLookName}
                onChange={(e) => setNewLookName(e.target.value)}
                placeholder="Name this look"
                disabled={!canReviewLook}
                className={`${INPUT_CLASS} min-w-0 flex-1 basis-40 disabled:opacity-50`}
              />
              <Button
                type="button"
                variant="secondary"
                size="sm"
                data-testid="look-preset-save-btn"
                disabled={!canSaveLook}
                onClick={handleSaveLookPreset}
                className="shrink-0"
              >
                Save look
              </Button>
            </div>
            <p role="status" className="text-sm text-muted-foreground" data-testid="look-save-status">
              {savedLookNotice?.key === lookReviewKey ? `“${savedLookNotice.name}” saved above.` : ""}
            </p>
          </div>
        </EditorSection>

        </div>
      </div>

      {/* This column stands at its own height (Kasra's order,
          Dec 12 2026): the shared height of Nov 30 2026 is
          superseded — the grid starts both columns at the top,
          the stage below takes only the height its content
          stands at, and nothing in this column stretches or
          re-centres when a settings card opens or closes. The
          column never scrolls inside itself — the page scrolls,
          as it did. On desktop the column is sticky (Kasra's
          order, Dec 23 2026): it holds its spot at the top of
          the view while the settings column scrolls past it, so
          the phone stays beside the section being edited and
          every pick lands in it at once. The sticky seat is the
          Nov 28 2026 seat's heir, in natural-height form: no
          viewport height budget and no inner scroll — the
          column stands at its own height and sticks as one
          piece. Below lg it stands in the page's flow, as it
          did. */}
      {/* `demo-cta-column` carries the one width token the stacked
          frame resolves below the two-column breakpoint, so the
          frame and the column cannot drift apart there. */}
      <div
        className="demo-cta-column demo-cta-panel flex min-w-0 flex-col space-y-3 px-2 lg:sticky lg:top-6"
      >
        {/* Text-placement warnings live here and only here: right above the
            preview they describe, so the alert stays in view while copy is
            dragged on the video. The Hook and End Card groups no longer
            repeat them. */}
        {(!hookSafety.ok || !ctaSafety.ok) && (
          <div className="space-y-2" role="group" aria-label="Text placement warnings">
            {!hookSafety.ok && (
              <div
                role="status"
                data-testid="hook-safety-warning"
                className="mx-auto flex w-fit max-w-full flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-4 py-2 text-sm text-foreground"
              >
                <span className="flex items-center gap-1.5">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-400" />
                  <span>{hookSafety.message}</span>
                </span>
                <ResetButton
                  testId="hook-safety-fix"
                  onClick={() => {
                    setHookOffsetX(0);
                    setHookOffsetY(0);
                    if (captionScale < 0.8) setCaptionScale(1);
                  }}
                >
                  Fit safe area
                </ResetButton>
              </div>
            )}
            {!ctaSafety.ok && (
              <div
                role="status"
                data-testid="cta-safety-warning"
                className="mx-auto flex w-fit max-w-full flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-4 py-2 text-sm text-foreground"
              >
                <span className="flex items-center gap-1.5">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-400" />
                  <span>{ctaSafety.message}</span>
                </span>
                <ResetButton
                  testId="cta-safety-fix"
                  onClick={() => {
                    setCtaOffsetX(0);
                    setCtaOffsetY(0);
                    if (ctaScale < 0.8) setCtaScale(1);
                  }}
                >
                  Fit safe area
                </ResetButton>
              </div>
            )}
          </div>
        )}
        
        {/* The stage takes only the height its content stands
            at (Kasra's order, Dec 12 2026): the Nov 30 2026
            growing child is gone — the column stands at its
            natural height and sticks at the top of the view on
            desktop (Dec 23 2026), so the player below stands
            directly under the stage, not at a stretched column's
            foot. The stage centres the frame and nothing more —
            since the preview lock (Kasra's order, Dec 9 2026)
            the frame's box is its own, so a taller or shorter
            stage moves the frame's seat, never its size. */}
        <div className="demo-cta-stage flex items-center justify-center" data-testid="demo-cta-stage">
        {/* A fixed 9:16 frame rather than a box that grows to the canvas.
            Portrait output filled the width of a flexible card and left black
            bars either side; a real aspect frame makes the preview the shape
            the export will be, and the empty state can share it. Its width is
            the one locked token in index.css (`--demo-cta-frame-w`, a fixed
            240px cap under the column's width — 380px until the
            combined round later on Dec 9 2026 shrank it, on
            Kasra's order, so the phone stands a bit smaller
            than the settings column beside it and the controls
            under it land in the first view) — the same box with every
            settings card open or closed, so the cards can never resize
            the preview. Since the phone round (Kasra's order,
            Dec 9 2026) the frame stands inside the landing
            header's phone — the shared PhoneMockup — which
            wraps the locked frame without touching its box:
            the seat spends the locked token plus the bezel,
            and the frame's own rule stands as it stood. */}
        <PhoneMockup className="demo-cta-phone" testId="demo-cta-phone" notch={false}>
        {/* The frame wears black only once the clip's metadata has
            landed and there are frames to paint (Kasra's order,
            Dec 16 2026): a clip whose bytes arrived but whose
            metadata never did — or never can, when the browser
            cannot decode it — used to stand here as a solid black
            panel with an empty canvas and no word on it, sitting
            over the page beside the script and hook sections while
            its transport never mounted. Until the metadata lands
            the frame keeps the neutral face below (the loading
            pulse while the clip is on its way, the empty face when
            the probe has named it unplayable), and the moment it
            lands the black frame and canvas stand exactly as they
            stood. */}
        <div
          className={`demo-cta-frame relative mx-auto flex items-center justify-center overflow-hidden rounded-xl border ${
            videoUrl && videoMeta ? "border-[color:var(--hairline)] bg-black" : "border-dashed border-[color:var(--hairline-strong)] bg-secondary/20"
          } ${baseDragOver ? "outline outline-2 outline-[color:var(--brand-indigo)]" : ""}`}
          onDragOver={(event) => {
            if (!dragCarriesFiles(event)) return;
            event.preventDefault();
            setBaseDragOver(true);
          }}
          onDragLeave={(event) => {
            if (event.currentTarget.contains(event.relatedTarget)) return;
            setBaseDragOver(false);
          }}
          onDrop={(event) => {
            if (!dragCarriesFiles(event)) return;
            event.preventDefault();
            setBaseDragOver(false);
            // The base is one video, so a drop takes the first video
            // file it carries — the same single pick an upload makes.
            // A drop of images alone names where they belong instead
            // of failing silently.
            const files = [...(event.dataTransfer?.files || [])];
            const video = files.find((file) => file.type?.startsWith("video/") || /\.(mp4|webm|mov|m4v)$/i.test(file.name || ""));
            if (video) {
              handleFile(video, { saveToLibrary: true });
            } else if (files.length) {
              setError("The base clip takes a video file. Images can be dropped on the second clip instead.");
            }
          }}
        >
          {videoUrl && videoMeta ? (
            <>
              <canvas
                ref={previewCanvasRef}
                role="img"
                aria-label="Styled video preview. Drag to adjust the framing, or use the zoom and position sliders."
                className="block h-full w-full cursor-grab touch-none active:cursor-grabbing"
                onPointerDown={handlePointerDown}
                onWheel={handleWheel}
              />
              {/* One branded play button on the clip itself. The transport sits
                  below the frame in a column that scrolls, so starting the clip
                  used to mean scrolling away from it. It calls the same
                  togglePlayPause the transport does — never a second playback
                  path — and it leaves the frame as soon as playback starts, so
                  it cannot cover the footage or claim a state the row below
                  disagrees with. While the clip plays a small quiet pause
                  control tucks into the frame's corner instead: the same
                  toggle, never covering the footage. Recording hides both:
                  the export owns the timeline then.

                  The wrapper is the positioned element, not the button:
                  `.btn-studio` sets `position: relative` after Tailwind's
                  utilities, so `absolute` on a <Button> is dropped and the
                  overlay lands in flow inside this overflow-hidden frame.
                  pointer-events-none on the wrapper keeps the canvas
                  draggable right up to the button's own 56px. */}
              {videoMeta && !isPlaying && !recording && (
                <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center">
                  <Button
                    type="button"
                    variant="accent"
                    size="icon"
                    onClick={togglePlayPause}
                    aria-label="Play the clip"
                    title="Play the clip"
                    data-testid="demo-cta-preview-play"
                    className="pointer-events-auto h-14 w-14 rounded-full [&_svg]:size-6"
                  >
                    <Play aria-hidden="true" />
                  </Button>
                </div>
              )}
              {videoMeta && isPlaying && !recording && (
                <div className="pointer-events-none absolute inset-0 z-10 flex items-end justify-end p-3">
                  <Button
                    type="button"
                    variant="secondary"
                    size="icon"
                    onClick={togglePlayPause}
                    aria-label="Pause the clip"
                    title="Pause the clip"
                    data-testid="demo-cta-preview-pause"
                    className="pointer-events-auto h-9 w-9 rounded-full opacity-60 shadow-none transition-opacity hover:opacity-100 focus-visible:opacity-100 [&_svg]:size-4"
                  >
                    <Pause aria-hidden="true" />
                  </Button>
                </div>
              )}
            </>
          ) : loadingSource || (videoUrl && !error) ? (
            <div className="h-full w-full motion-safe:animate-pulse bg-secondary/40" role="status" aria-label="Loading the finished render">
              <span className="sr-only">Loading the finished render…</span>
            </div>
) : (
              // The whole empty box opens the picker: only the button did,
              // so clicks on the copy and padding fell on dead space. Button
              // clicks are excluded below so they drive the file input
              // instead — except the library shortcut, which opens the
              // History panel. Keyboard users keep the real buttons.
              <div
                className="cursor-pointer px-6 text-center"
                title="Upload a clip to style it"
                data-testid="demo-cta-frame-empty"
                onClick={(event) => {
                  if (event.target.closest("a, button")) return;
                  fileInputRef.current?.click();
                }}
              >
                <Button
                  type="button"
                  variant="accent"
                  size="sm"
                  onClick={() => fileInputRef.current?.click()}
                  data-testid="demo-cta-frame-upload"
                >
                  <Upload className="h-3.5 w-3.5" />
                  Upload a clip
                </Button>
                <p className="my-2 text-sm text-muted-foreground">or</p>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setHistoryOpen((v) => !v)}
                  aria-expanded={historyOpen}
                  aria-controls={historyOpen ? historyPanelId : undefined}
                  data-testid="history-source-toggle"
                >
                  {historyOpen ? "Hide History" : "Choose from History"}
                </Button>

                <p className="mt-3">
                  <TourStartLink tourId="demo-cta" />
                </p>
              </div>
            )}
        </div>
        </PhoneMockup>
        </div>

        {/* The History door lives only in the empty frame: upload or History,
            one choice where the clip lands. Once a clip is loaded the button
            is gone — a loaded base is swapped via Remove, which returns to
            the empty frame and its History door. The panel stays mounted so
            the in-frame toggle has somewhere to open; a clip load closes it
            (see the effect below) so it can never strand open with no toggle
            to dismiss it. */}
        <div className="space-y-2" data-testid="demo-cta-history-source">
          {historyOpen && (
            <div id={historyPanelId} className="space-y-1.5" role="group" aria-label="History renders">
              {historyError && <p className="text-sm text-destructive-text">{historyError}</p>}
              {historyRows === null && !historyError && (
                <p className="flex items-center gap-2 text-sm text-muted-foreground">
                  Loading finished renders…
                </p>
              )}
              {historyRows !== null && historyRows.length === 0 && !historyError && (
                <p className="text-sm text-muted-foreground">No completed renders with a playable copy yet.</p>
              )}
              {historyRows !== null && historyRows.map((row) => (
                <button
                  key={row.id}
                  type="button"
                  onClick={() => attachHistoryVideo(row)}
                  disabled={attachingId !== null}
                  data-testid={`history-source-attach-${row.id}`}
                  className="focus-ring flex w-full items-center justify-between gap-2 rounded-xl border border-[color:var(--hairline)] px-3 py-2 text-left text-sm transition-colors hover:border-[color:var(--hairline-strong)] disabled:opacity-50"
                >
                  <span className="min-w-0 flex-1 truncate text-foreground">
                    {row.brand_name || "Untitled render"}{row.duration ? ` • ${Math.round(row.duration)}s` : ""}
                  </span>
                  <span className="shrink-0 text-muted-foreground">
                    {attachingId === row.id ? "Attaching…" : "Use as source"}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        {videoUrl && videoMeta && (
          /* A plain bar, not a card: the preview is chromeless, so a boxed
             player under a boxed preview was one box too many. It stays
             full-column — deliberately wider than the frame and the export
             button, which share a width with each other. The scrubber's
             ticks and seek knob are centred on their percentage, so at
             0%/100% half of each (8px) reaches past the strip's own edge:
             the strip carries an 8px inset of its own (px-2 below), so
             that reach lands inside the player instead of being sliced
             off at its edge — the half-cut knob Kasra screenshotted on
             Nov 27 2026. overflow-x-clip stays as the guard behind it:
             without it any future bleed grows a horizontal bar under a
             player that otherwise fits. Tooltips are portalled, so
             clipping here cuts nothing interactive. */
          <div className="space-y-3 overflow-x-clip" data-testid="demo-cta-player" inert={recording ? true : undefined}>
              {/* Order follows Kasra's approved editor mockup v3 (Nov 27
                  2026; build ordered Nov 28 2026): the transport row stands
                  directly under the frame, the scrubber rides in that same
                  playback cluster, and the two trim cards close the player.
                  The mute stays in the row — the mockup's row has no seat
                  for it, but it is a working control and no function is
                  dropped. The locked-segments disclosure that rode here
                  is gone with the Lock controls (Nov 28 2026). */}
                {/* Single control row: transport group on the left, the
                    Export button on the right, on its own since the Lock
                    controls were removed (Nov 28 2026). The time readout
                    moved up here from below the scrubber so nothing reads
                    twice. Gaps are gap-x-3/gap-y-3 — the header-action-row
                    token — so the 44px targets stop reading as one dense
                    block; the buttons keep their measured size. Wrap below
                    xl so the row never overflows narrow columns; nowrap at
                    xl where the 650px column is measured to hold it. */}
                <div className="flex flex-wrap items-center gap-x-3 gap-y-3 xl:flex-nowrap">
                  <div className="flex items-center gap-2" role="group" aria-label="Playback controls">
                    <TransportButton
                      label={isPlaying ? "Pause" : "Play"}
                      onClick={togglePlayPause}
                      testId="transport-play"
                      variant="accent"
                    >
                      {isPlaying ? <Pause className="h-5 w-5" /> : <Play className="h-5 w-5" />}
                    </TransportButton>
                    <TransportButton
                      label="Back 1 second"
                      onClick={() => handleSeek(Math.max(0, currentTime - 1))}
                      testId="transport-back-1s"
                    >
                      <span className="font-mono text-xs">−1s</span>
                    </TransportButton>
                    <TransportButton
                      label="Back 1 frame (1/30s)"
                      onClick={() => handleSeek(Math.max(0, currentTime - 1 / 30))}
                      testId="transport-back-frame"
                    >
                      <ChevronLeft className="h-4 w-4" />
                    </TransportButton>
                    <TransportButton
                      label="Forward 1 frame (1/30s)"
                      onClick={() => handleSeek(Math.min(duration, currentTime + 1 / 30))}
                      testId="transport-forward-frame"
                    >
                      <ChevronRight className="h-4 w-4" />
                    </TransportButton>
                    <TransportButton
                      label="Forward 1 second"
                      onClick={() => handleSeek(Math.min(duration, currentTime + 1))}
                      testId="transport-forward-1s"
                    >
                      <span className="font-mono text-xs">+1s</span>
                    </TransportButton>
                    <TransportButton
                      label={previewMuted ? "Unmute preview audio" : "Mute preview audio"}
                      onClick={togglePreviewMuted}
                      testId="transport-mute"
                    >
                      {previewMuted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
                    </TransportButton>
                  </div>
                  <div className="flex flex-col leading-tight">
                    <span className="font-mono text-base font-semibold tabular-nums tracking-tight text-foreground">
                      {formatTime(currentTime)}
                    </span>
                    <span className="font-mono text-xs tabular-nums text-muted-foreground">
                      {formatTime(duration)}
                    </span>
                  </div>
                  {/* Export stands alone on the right (Nov 28 2026):
                      the + Lock and Clear buttons that shared this
                      cluster are removed whole — Kasra never uses
                      Lock. w-full drops the cluster onto its own line
                      below xl; xl:w-auto rejoins the single row where
                      the 650px column holds it. */}
                  <div className="ml-auto flex min-w-0 flex-wrap w-full items-center justify-end gap-x-2 gap-y-2 xl:w-auto">
                    {/* Export lives here, not in a bar of its own — a
                        separate bottom bar meant the column spent 44px
                        plus a gap on a button that could just as well
                        sit in the row it belongs to. */}
                    <Button
                      type="button"
                      variant="accent"
                      size="sm"
                      onClick={exportVideo}
                      data-testid="demo-cta-export"
                      className="shrink-0"
                      busy={recording}
                      progress={recording ? progress : null}
                      disabled={!videoUrl || !videoMeta || recording || saving || appendNotReady}
                      title="Export TikTok MP4 · 1080×1920 · 30 fps"
                    >
                      {recording ? (
                        <>{Math.round(progress * 100)}%</>
                      ) : (
                        <><Smartphone className="h-3.5 w-3.5" /> Export</>
                      )}
                    </Button>
                  </div>
                </div>

              {/* The scrubber rides in the one playback cluster under the
                  transport row: tick marks and zoom zones stay clickable but
                  lose their text labels — the readout lives once, beside the
                  play button — so the whole block is a compact strip in that
                  cluster instead of a tall timeline. */}
              <div className="space-y-1 px-2" data-testid="demo-cta-scrubber">
                <div className="relative h-3 select-none" role="group" aria-label="Seek to a time">
                  {ticks.map((t) => (
                    <button
                      key={t}
                      type="button"
                      onClick={() => handleSeek(t)}
                      title={formatTime(t)}
                      aria-label={`Seek to ${formatTime(t)}`}
                      className="focus-ring group absolute top-0 flex h-3 w-4 -translate-x-1/2 cursor-pointer items-start justify-center rounded"
                      style={{ left: `${(t / duration) * 100}%` }}
                    >
                      <span className="h-2 w-px bg-muted-foreground/30 transition group-hover:bg-muted-foreground/60" />
                    </button>
                  ))}
                </div>

                {/* Always rendered, even with no locks: the strip is
                    part of the scrubber's measured height in the
                    frame budget, so a strip that appeared with a
                    restored draft's first lock would resize the
                    video. Empty, it is an 8px gap between two rules.
                    Since the Lock controls were removed (Nov 28
                    2026) it is also the only readback a stored lock
                    gets — a restored draft's zones stand here, and
                    preview and export still resolve them. */}
                <div
                  className="relative h-2 overflow-hidden rounded-full bg-secondary/60"
                  role="img"
                  aria-label={zoomKeyframes.length > 0 ? `${zoomKeyframes.length} zoom ${zoomKeyframes.length === 1 ? "lock" : "locks"}` : "No zoom locks yet"}
                >
                  {zoomKeyframes.length === 0 && <span className="sr-only">No zoom locks yet</span>}
                  {sortedKeyframes.map((seg, i, sorted) => {
                    const end = sorted[i + 1]?.time ?? duration;
                    return (
                      <div
                        key={seg.id}
                        className="absolute inset-y-0 border-l border-amber-400/40 bg-amber-400/20"
                        style={{
                          left: `${(seg.time / duration) * 100}%`,
                          width: `${((end - seg.time) / duration) * 100}%`,
                        }}
                        title={`${formatTime(seg.time)} → ${formatTime(end)}: ${describeFraming(viewMode, seg)} · ${seg.scale.toFixed(2)}x video`}
                      />
                    );
                  })}
                </div>

                {/* The strip is a real slider, not just a pointer surface:
                    ticks and transport buttons already seek, but a keyboard or
                    screen-reader user lands here for continuous scrubbing.
                    Arrows move a second (matching the −1s/+1s buttons), Home
                    and End jump to the clip ends. Space is left alone: the
                    global transport shortcut owns it and toggles playback. */}
                <div
                  className="group relative h-6 cursor-pointer"
                  role="slider"
                  tabIndex={0}
                  aria-label="Seek"
                  aria-valuemin={0}
                  aria-valuemax={duration > 0 ? duration : 0}
                  aria-valuenow={duration > 0 ? currentTime : 0}
                  aria-valuetext={`${formatTime(currentTime)} of ${formatTime(duration)}`}
                  onKeyDown={(e) => {
                    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight" && e.key !== "Home" && e.key !== "End") return;
                    e.preventDefault();
                    if (e.key === "ArrowLeft") handleSeek(Math.max(0, currentTime - 1));
                    else if (e.key === "ArrowRight") handleSeek(Math.min(duration, currentTime + 1));
                    else if (e.key === "Home") handleSeek(0);
                    else handleSeek(duration);
                  }}
                  onPointerDown={(e) => {
                    const rect = e.currentTarget.getBoundingClientRect();
                    const pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                    handleSeek(pct * duration);
                    setIsSeeking(true);

                    const onMove = (ev) => {
                      const p = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
                      handleSeek(p * duration);
                    };
                    const onUp = () => {
                      setIsSeeking(false);
                      window.removeEventListener("pointermove", onMove);
                      window.removeEventListener("pointerup", onUp);
                    };
                    window.addEventListener("pointermove", onMove);
                    window.addEventListener("pointerup", onUp);
                  }}
                >
                  <div className="absolute left-0 right-0 top-1/2 h-2.5 -translate-y-1/2 rounded-full border border-[color:var(--hairline)] bg-secondary/60" />
                  <div
                    className="absolute left-0 top-1/2 h-2.5 -translate-y-1/2 rounded-full bg-[color:var(--brand-indigo)]"
                    style={{ width: `${duration > 0 ? (currentTime / duration) * 100 : 0}%` }}
                  />
                  {duration > 0 && zoomKeyframes.map((kf) => (
                    <div
                      key={kf.id}
                      className="pointer-events-none absolute top-1/2 z-10 h-3 w-3 -translate-y-1/2 rotate-45 rounded-sm border border-amber-500 bg-amber-400"
                      style={{ left: `calc(${(kf.time / duration) * 100}% - 6px)` }}
                    />
                  ))}
                  <div
                    className="pointer-events-none absolute top-1/2 z-20 h-4 w-4 -translate-y-1/2 rounded-full border-2 border-[color:var(--brand-indigo)] bg-background"
                    style={{ left: `calc(${duration > 0 ? (currentTime / duration) * 100 : 0}% - 8px)` }}
                  />
                </div>
              </div>

                {/* No locked-segments list stands here anymore
                    (Nov 28 2026): the disclosure was the Lock
                    controls' other half — its per-segment remove
                    buttons were lock editing by another name. A
                    restored draft's locks still resolve in preview
                    and export, and the scrubber's strip above is
                    their readback. */}
              <TrimTimeline disabled={recording} onTrim={applyClipTrim} clips={[
                { id: "base", label: "Base clip", duration: videoMeta.d, start: baseStart, end: baseEnd, active: !isAppendTime(currentTime), playhead: baseStart + currentTime },
                { id: "append", label: "Second clip", duration: appendMeta?.d, start: appendStart, end: appendEnd, active: isAppendTime(currentTime), playhead: appendStart + currentTime - baseDuration },
              ]} />
          </div>
        )}

        {/* Export moved into the player row. What is left here is the progress
            and status that outlive the click — the button itself is gone, so
            this block is empty unless a recording is running or a save is in
            flight. It stays outside the row so a progress bar cannot reflow the
            nowrap transport row. */}
        <div className="space-y-2">
          {recording && <Progress value={Math.round(progress * 100)} />}
          {saving && (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              Saving to History…
            </p>
          )}
          {error && (
            <Alert variant="destructive">
              <AlertTriangle className="h-4 w-4" />
              <AlertDescription>{error}<ExportFailureNote entry={latestExportError} /></AlertDescription>
            </Alert>
          )}
        </div>
        {/* Preview playback only. Export decodes the pinned source bytes directly,
            so this element's mute, volume and playback scheduler cannot alter the file. */}
        <video
          ref={videoRef}
          className="pointer-events-none absolute h-px w-px opacity-0"
          playsInline
          muted={previewMuted}
          loop={appendItems.length === 0}
        />
        {/* Second-segment playback; export decodes the original bytes. */}
        {appendUrl && (
          <video
            key={appendUrl}
            ref={appendVideoRef}
            src={appendUrl}
            onLoadedData={(event) => {
              const v = event.currentTarget;
              if (!(v.videoWidth > 0 && v.videoHeight > 0 && Number.isFinite(v.duration) && v.duration > 0)) {
                setAppendError("This added clip has no playable duration. Upload another MP4 or WebM.");
                return;
              }
              setAppendMeta((previous) => previous?.w === v.videoWidth && previous?.h === v.videoHeight && previous?.d === v.duration
                ? previous : { w: v.videoWidth, h: v.videoHeight, d: v.duration });
              if (v.currentTime < appendStart) v.currentTime = appendStart;
              setAppendError(null);
              dirtyRef.current = true;
              kickPreviewRef.current?.();
            }}
            onError={() => {
              setAppendMeta(null);
              setAppendError(`"${appendName}" couldn't be played. Upload a playable MP4 or WebM, or remove the added clip.`);
            }}
            data-testid="append-video"
            className="pointer-events-none absolute h-px w-px opacity-0"
            playsInline
            muted={previewMuted}
            preload="auto"
          />
        )}

      </div>
    </div>
    {/* The Export ready container stands below the editor's two
        columns (Kasra's order, Dec 3 2026, approved from a mockup):
        it stood at the preview column's foot, where the card and
        everything stacked under it ran that column far longer than
        the sections column. Below the grid it spans the content
        width as one container — the finished video at its left at
        the standing capped size, and beside it, in their standing
        order, the meta line, the download row, the cover text and
        style blocks. The caption box's seat beside them is
        superseded (Kasra's order, Dec 8 2026, with his photo of
        the live card): the box stands below that row across the
        container's full width, so the space under the video no
        longer stands blank. The editing state above
        is untouched: the columns keep their shared height, and
        the preview column keeps the preview, the transport and
        the trim timelines. Below the lg breakpoint the container
        stacks — the controls under the video, never squeezed
        beside it — the page's standing responsive pattern. The
        card's inside order is superseded in part (Kasra's order,
        Dec 11 2026): the meta line, the hook readback and the
        download row stand above, and the phone and every cover
        control stand together in one panel below them. */}
    {result && (
      /* A plain wrapper because SectionCard is a function component and
         cannot receive a ref, and this card is the scroll target for the
         auto-scroll above. */
      <div ref={resultCardRef} className="mt-6">
        <SectionCard title="Export ready" icon={Download}>
          <div className="space-y-5">
            {/* The card's top stands alone (Kasra's order,
                Dec 11 2026, approved from the exact mock): the
                file line, the hook readback and the download
                row stand above the cover's panel, unchanged and
                in their standing order. Below them one panel
                holds the cover itself — the position stepper,
                the phone and every cover control together — so
                the frame, the words and the style are judged
                against the still in one look. Grouping only:
                every word, control and behaviour is the standing
                one, and the kit below the panel is untouched. */}
            <div className="space-y-5">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>MP4 · 1080×1920 · 30 fps • {(result.size / 1024 / 1024).toFixed(2)} MB</span>
                {saved ? (
                  <span className="flex items-center gap-2">
                    <Badge variant="secondary"><Check className="mr-1 h-2.5 w-2.5" /> In History</Badge>
                    {/* View in History stands as a small link
                        beside the badge in this top line (Kasra's
                        order, Dec 12 2026) — it left the download
                        row below, which now carries the two
                        downloads alone. */}
                    <Link
                      to={`/history#generation-${saved.id}`}
                      data-testid="export-view-history"
                      className="text-xs text-muted-foreground underline-offset-2 transition hover:text-foreground hover:underline"
                    >
                      View in History
                    </Link>
                  </span>
                ) : saving ? (
                  <span className="flex items-center gap-1">Saving…</span>
                ) : null}
              </div>
              {/* One honest readback, not a verdict: the hook window is the
                  one measurable on this card that decides the opening, so the
                  founder leaves knowing what it carries. An aim, never a
                  promise — the page cannot know what performs. */}
              <p className="text-sm text-muted-foreground" data-testid="export-hook-signal">
                {hookEnabled
                  ? `Hook holds the first ${(duration > 0 ? Math.min(hookDuration, duration * 0.45) : hookDuration).toFixed(1)}s — aim the payoff inside 2s.`
                  : "No hook text — the opening frame carries no on-screen line."}
              </p>
              {/* The downloads row carries TWO buttons only
                  (Kasra's order, Dec 12 2026, superseding the
                  Dec 10 2026 order on their order and faces):
                  The full-video download first and strongest — the
                  finished export the founder already previewed
                  and approved above — and the cover download beside
                  it, the exact still shown in the phone. View in
                  History left the row for the top line above.
                  The Save to History button is not a download:
                  it stands only while no save stands yet, in its
                  standing seat after the downloads. */}
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  onClick={downloadFullVideo}
                  data-testid="download-full-video"
                >
                  <Download className="h-3.5 w-3.5" /> Download full video
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  busy={coverBusy}
                  disabled={coverBusy}
                  onClick={downloadCover}
                  data-testid="download-cover"
                >
                  <Download className="h-3.5 w-3.5" /> Download cover
                </Button>
                {!saved && (
                  <Button variant="secondary" size="sm" disabled={saving} busy={saving} onClick={() => result.blob && saveExport(result.blob, result.name)}>
                    <RotateCcw className="h-3.5 w-3.5" /> {saving ? "Saving" : saveError ? "Retry save" : "Save to History"}
                  </Button>
                )}
              </div>
            </div>
            <div className="inset-panel" data-testid="export-cover-panel">
              <div className="relative flex flex-col gap-5 lg:flex-row lg:items-start">
                {/* Capped (Kasra's order, Nov 29 2026): at the column's
                    full width this 9:16 player towered over the card.
                    300px wide stands 533px tall — large enough to judge
                    the export, small enough to sit in the container —
                    and w-full under the cap lets it shrink with the
                    container on tablet and phone. The cap is this
                    player's alone; the preview stage above keeps its
                    own size. The centering that order carried is
                    superseded (Kasra's order, Dec 3 2026): the player
                    stands at the container's left, the controls
                    beside it. The row is the live cover overlay's
                    anchor (Kasra's order, Dec 9 2026): the overlay
                    stands over the player's own box at the row's
                    left, so the player keeps its direct seat in the
                    row and the cover rides it at either direction.
                    The direct seat is superseded (Kasra's order,
                    Dec 9 2026, the phone round): the player stands
                    inside the landing header's phone — the shared
                    PhoneMockup — at the row's left, and the live
                    cover overlay stands in the same screen over the
                    player's own box, so the screen is its anchor
                    now. The player's own cap and the overlay's own
                    seat values are untouched, and the controls
                    still stand beside the phone. The player and
                    its overlay are superseded in turn (Kasra's
                    order, Dec 10 2026): the phone now holds the
                    cover itself — the one still frame at the
                    standing frame seat, with the cover text
                    painted on it exactly as the finished cover
                    looks — and no playing video stands in this
                    card at all, because the full video already
                    stands previewed in the editor above. The
                    phone, its seat and the still's own cap are
                    untouched; until the first still lands, the
                    same box stands empty in its place. The cover
                    text's position control (Kasra's order,
                    Dec 12 2026, superseding the Dec 10 2026
                    stepper that stood to the phone's left): there
                    is no stepper — the founder drags the cover
                    itself on the phone, up and down, mouse or
                    touch, and the painted text follows inside its
                    safe band; Reset position stands as a small
                    link under the phone, and only while the text
                    stands off its standing centre. */}
                <div className="flex shrink-0 flex-col items-center gap-2">
                  <div
                    data-testid="export-cover-position"
                    role="slider"
                    tabIndex={coverText ? 0 : -1}
                    aria-label="Cover text position — drag the cover up or down"
                    aria-valuemin={coverPositionRange.min}
                    aria-valuemax={coverPositionRange.max}
                    aria-valuenow={coverOffsetSteps}
                    aria-valuetext={coverOffsetSteps === 0 ? "Standing centre" : `${Math.abs(coverOffsetSteps)} steps ${coverOffsetSteps < 0 ? "up" : "down"} from the standing centre`}
                    title={coverText ? "Drag the cover text up or down" : undefined}
                    onPointerDown={onCoverDragStart}
                    onPointerMove={onCoverDragMove}
                    onPointerUp={onCoverDragEnd}
                    onPointerCancel={onCoverDragEnd}
                    onKeyDown={onCoverPositionKeyDown}
                    className={coverText ? "cursor-grab touch-none rounded-[28px] focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--brand-indigo)]/40 active:cursor-grabbing" : undefined}
                  >
                    <PhoneMockup className="export-ready-phone shrink-0" testId="export-ready-phone" notch={false}>
                      {coverStill ? (
                        <img
                          src={coverStill.url}
                          alt="The cover for this export — the frame the cover button delivers, with its cover text on it"
                          data-testid="export-cover-still"
                          draggable={false}
                          className="block aspect-[9/16] w-full max-w-[300px] shrink-0 rounded-xl border border-[color:var(--hairline)] bg-black object-cover"
                        />
                      ) : (
                        <div
                          data-testid="export-cover-still-pending"
                          className="block aspect-[9/16] w-full max-w-[300px] shrink-0 rounded-xl border border-[color:var(--hairline)] bg-black"
                        />
                      )}
                      {/* The frame edit's click seat (Kasra's
                          order, Dec 17 2026): the words on the
                          still are painted into the picture, so
                          the seat is an invisible button standing
                          exactly over the painted block — its box
                          is the block's own bounds as a share of
                          the frame, so it follows the words when
                          a drag moves them. A plain click opens
                          the editor below; a press that travelled
                          was the cover drag, and its click is
                          spent by the drag's own record (see
                          handleFrameCoverWordsClick). The seat
                          stands only while the still stands and
                          a write path does (the kit's endpoint,
                          or the project behind the render). */}
                      {coverStill && canEditFrameCover && coverBlock && !frameCoverEditing && (
                        <button
                          type="button"
                          data-testid="export-cover-frame-edit"
                          aria-label="Edit the cover text on the frame"
                          title="Click to edit the cover text"
                          onClick={handleFrameCoverWordsClick}
                          className="absolute z-[5] rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--brand-indigo)]/60 hover:ring-2 hover:ring-[color:var(--brand-indigo)]/40"
                          style={{
                            left: `${(coverBlock.x / COVER_WIDTH) * 100}%`,
                            top: `${(coverBlock.y / COVER_HEIGHT) * 100}%`,
                            width: `${(coverBlock.w / COVER_WIDTH) * 100}%`,
                            height: `${(coverBlock.h / COVER_HEIGHT) * 100}%`,
                          }}
                        />
                      )}
                      {/* The frame editor itself: it stands over
                          the phone's screen in the screen's own
                          tone while it is open, wearing the
                          History seat's editor faces — the shared
                          Input, the secondary Save/Cancel pair,
                          the plain error line. Its pointer
                          presses stop at its own edge: the drag
                          seat around the phone never reads a
                          press made inside the editor. */}
                      {frameCoverEditing && (
                        <div
                          data-testid="export-cover-frame-editor"
                          className="absolute inset-0 z-[6] flex flex-col justify-center gap-2 p-4"
                          style={{ background: "hsl(228 14% 11% / 0.97)" }}
                          onPointerDown={(e) => e.stopPropagation()}
                          onPointerMove={(e) => e.stopPropagation()}
                          onPointerUp={(e) => e.stopPropagation()}
                        >
                          <div className="eyebrow">Cover text</div>
                          <Input
                            value={frameCoverDraft}
                            onChange={(e) => setFrameCoverDraft(e.target.value)}
                            aria-label="Cover text on the frame"
                            data-testid="export-cover-frame-input"
                            disabled={frameCoverBusy}
                            className="h-9"
                          />
                          <div className="flex flex-wrap items-center gap-2">
                            <Button
                              variant="secondary"
                              size="sm"
                              disabled={frameCoverBusy || !frameCoverDraft.trim()}
                              busy={frameCoverBusy}
                              onClick={saveFrameCover}
                              data-testid="export-cover-frame-save"
                            >
                              {frameCoverBusy ? "Saving cover text" : "Save cover text"}
                            </Button>
                            <Button
                              variant="secondary"
                              size="sm"
                              disabled={frameCoverBusy}
                              onClick={cancelFrameCoverEdit}
                              data-testid="export-cover-frame-cancel"
                            >
                              Cancel
                            </Button>
                          </div>
                          {frameCoverError && (
                            <p className="text-sm text-destructive-text" role="alert" data-testid="export-cover-frame-error">
                              {frameCoverError}
                            </p>
                          )}
                        </div>
                      )}
                    </PhoneMockup>
                  </div>
                  {coverText && coverOffsetSteps !== 0 ? (
                    <button
                      type="button"
                      data-testid="export-cover-position-reset"
                      title="Return the cover text to its standing position"
                      onClick={() => setCoverOffsetSteps(0)}
                      className="text-xs text-muted-foreground underline-offset-2 transition hover:text-foreground hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--brand-indigo)]/40"
                    >
                      Reset position
                    </button>
                  ) : null}
                </div>
                <div className="min-w-0 flex-1 space-y-5">
                  {/* The frame seat (Kasra's order, Dec 10 2026):
                      the cover's frame is the founder's to move —
                      the slider walks the finished video, and the
                      still in the phone and the cover download both
                      follow the frame it lands on. It stands with
                      the cover's own controls, in their style, under
                      the download row it serves. */}
                  <div data-testid="export-cover-frame">
                    <ControlSlider
                      label="Cover frame"
                      value={coverTime ?? 0}
                      min={0}
                      max={duration > 0 ? duration : 0}
                      step={0.1}
                      onChange={(v) => setCoverTime(v)}
                      testId="export-cover-frame-slider"
                      format={(v) => `${Number(v).toFixed(1)}s`}
                    />
                  </div>
                  {/* The cover words stand in the card (Kasra's fault
                      report, Nov 30 2026): the cover button paints the
                      project's cover text, but the words themselves
                      stood nowhere at this seat — he looked for them
                      and could not find them. This line names what the
                      button will paint, resolved exactly as the cover
                      build resolves it (the coverText above: the kit's
                      cover first, else the project's own). With none
                      standing it says so plainly, because the cover
                      then downloads as the plain sharp frame. Display
                      only — and since Dec 12 2026 (Kasra's order)
                      this is the cover text's ONE seat in the card:
                      the kit section below no longer repeats it, so
                      the words stand exactly once, over the same
                      underlying value the kit still writes. */}
                  <div data-testid="export-cover-text">
                    <div className="eyebrow">Cover text</div>
                    {coverText ? (
                      <p key={coverText} className="generated-highlight text-base font-semibold">{coverText}</p>
                    ) : (
                      <p className="text-sm text-muted-foreground">No cover text — the cover downloads as the plain frame.</p>
                    )}
                  </div>
                  {/* The cover's own look (Kasra's order, Dec 1 2026):
                      the same selection controls the text sections
                      offer — the font tiles, the accent swatches, the
                      size slider (its presets removed Dec 12 2026) —
                      standing with the
                      cover text line. They write the cover's standing
                      picks alone, and the video's own on-screen
                      overlays never read them. Since Dec 9 2026 they
                      also repaint the card's live cover overlay as
                      they change — the cover drawn on the preview
                      frame beside them, in this same look — so the
                      download's face is judged before it is taken. */}
                  <div data-testid="export-cover-style" className="space-y-4">
                    <div className="eyebrow">Cover style</div>
                    <FontDisclosure
                      testId="cover-fonts-disclosure"
                      open={openDisclosure === "cover-font"}
                      onToggle={() => toggleDisclosure("cover-font")}
                      groupLabel="Cover font"
                      currentLabel={(OVERLAY_FONTS.find((f) => f.id === coverFont) || {}).label}
                    >
                      <div className="grid grid-cols-3 gap-2">
                        {OVERLAY_FONTS.map((f) => (
                          <button
                            key={f.id}
                            type="button"
                            data-testid={`cover-font-${f.id}`}
                            onClick={() => setCoverFont(f.id)}
                            aria-pressed={coverFont === f.id}
                            className={`focus-ring flex items-center gap-2 rounded-xl border px-3 py-2 text-left transition-colors ${
                              coverFont === f.id
                                ? "border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)]"
                                : "border-[color:var(--hairline)] hover:border-[color:var(--hairline-strong)]"
                            }`}
                          >
                            <span aria-hidden="true" style={{ fontFamily: f.stack }} className="text-sm">Aa</span>
                            <span className="text-sm text-muted-foreground">{f.label}</span>
                          </button>
                        ))}
                      </div>
                    </FontDisclosure>
                    <AccentPicker testPrefix="cover-accent" accent={coverAccent} onAccentChange={setCoverAccent} />
                    <FontColourPicker testPrefix="cover-font-colour" fontColor={coverFontColor} onFontColorChange={setCoverFontColor} />
                    {/* The accent row is colour chips only
                        (Kasra's order, Dec 12 2026): no hex code
                        stands under any chip — the one hex code
                        that shows names the picked colour alone. */}
                    <p className="text-xs text-muted-foreground" data-testid="export-cover-accent-hex">
                      {coverAccent}
                    </p>
                    {coverAccentIssue && (
                      <p data-testid="export-cover-accent-warning" className="text-xs text-muted-foreground">
                        {coverAccentIssue}
                      </p>
                    )}
                    {/* Text size is ONE control (Kasra's order,
                        Dec 12 2026): the slider with its percent —
                        the S/M/L presets that stood under it are
                        removed. */}
                    <div className="space-y-2">
                      <ControlSlider label="Text size" value={coverScale} min={RANGES.overlayScale.min} max={RANGES.overlayScale.max} step={RANGES.overlayScale.step} onChange={setCoverScale} testId="cover-size-slider" format={(v) => `${Math.round(v * 100)}%`} />
                    </div>
                  </div>
                  {coverError && (
                    <Alert variant="destructive">
                      <AlertTriangle className="h-4 w-4" />
                      <AlertDescription>{coverError}</AlertDescription>
                    </Alert>
                  )}
                  {saveError && (
                    <Alert variant="destructive">
                      <AlertTriangle className="h-4 w-4" />
                      <AlertDescription>{saveError}<ExportFailureNote entry={latestExportError} /></AlertDescription>
                    </Alert>
                  )}
                </div>
              </div>
            </div>
            {/* Inherited kit from the save response; regenerate rewrites
                this export's own copy. It stands below the video's row
                across the container's full width (Kasra's order,
                Dec 8 2026): in the right-hand column the space under
                the video stood blank while the box ran down the right. */}
            {saved?.post_kit && (
              <PostKitSection postKit={saved.post_kit} generationId={saved.id} pairHashtagsCover hideCoverText />
            )}
          </div>
        </SectionCard>
      </div>
    )}
    {/* The library pop-up both slots open. It portals onto the body, so
        its seat in the tree is only about which slot is asking: the
        base takes one pick, the second clip takes a sequence. Its
        upload buttons close it first, then drive the same hidden
        inputs the frame and the sections have always driven. */}
    <LibraryPicker
      open={pickerSlot !== null}
      slot={pickerSlot === "append" ? "second" : "base"}
      profileId={libraryProfileId}
      selectedAssetIds={pickerSlot === "base"
        ? (baseMedia?.assetId ? [baseMedia.assetId] : [])
        : appendItems.map((item) => item.assetId || null)}
      sequence={pickerSlot === "append" ? appendItems.map((item) => ({ entryId: item.id, assetId: item.assetId || null, name: item.name, kind: item.kind })) : []}
      onClose={() => setPickerSlot(null)}
      onToggleAsset={(asset) => { if (pickerSlot === "base") toggleBaseAsset(asset); else toggleAppendAsset(asset); }}
      onRemoveEntry={removeAppendItem}
      onMoveEntry={moveAppendItem}
      onDropEntry={dropAppendItem}
      onUploadVideo={() => { setPickerSlot(null); if (pickerSlot === "base") fileInputRef.current?.click(); else appendInputRef.current?.click(); }}
      onUploadImages={() => { setPickerSlot(null); appendImagesInputRef.current?.click(); }}
    />
    </TooltipProvider>
  );
}

// Local drawPhone port lives with the other canvas math so the preview loop
// reads one module, not a second app.
// Frame color was removed as a control: every mockup renders the black frame.
// The "white" branches below used to exist and are deliberately gone rather
// than defaulted, so no future reader hunts for a control that sets them.
function drawPhone(ctx, x, y, w, h, dev, video, videoFit, videoScale, videoOffsetX, videoOffsetY, screenBase = "#000") {
  const radius = w * dev.radiusRatio;
  const bezel = w * dev.bezelRatio;

  const bodyColor = dev.body;
  const railColor = dev.rail;

  ctx.save();

  ctx.save();
  roundRect(ctx, x, y, w, h, radius);
  ctx.shadowColor = "rgba(0,0,0,0.55)";
  ctx.shadowBlur = w * 0.10;
  ctx.shadowOffsetY = w * 0.04;
  ctx.fillStyle = "#000";
  ctx.fill();
  ctx.restore();

  const railGrad = ctx.createLinearGradient(x, y, x + w, y);
  railGrad.addColorStop(0, shade(railColor, -25));
  railGrad.addColorStop(0.15, railColor);
  railGrad.addColorStop(0.5, shade(railColor, 20));
  railGrad.addColorStop(0.85, railColor);
  railGrad.addColorStop(1, shade(railColor, -25));
  roundRect(ctx, x, y, w, h, radius);
  ctx.fillStyle = railGrad;
  ctx.fill();

  const bx = x + w * 0.012;
  const by = y + w * 0.012;
  const bw = w - w * 0.024;
  const bh = h - w * 0.024;
  const br = Math.max(0, radius - w * 0.012);
  roundRect(ctx, bx, by, bw, bh, br);
  ctx.fillStyle = bodyColor;
  ctx.fill();

  ctx.save();
  roundRect(ctx, bx, by, bw, bh, br);
  ctx.clip();
  const hi = ctx.createLinearGradient(0, by, 0, by + bh * 0.25);
  hi.addColorStop(0, "rgba(255,255,255,0.10)");
  hi.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = hi;
  ctx.fillRect(bx, by, bw, bh * 0.25);
  ctx.restore();

  if (dev.camera !== "window-bar" && dev.camera !== "monitor-stand") {
    ctx.fillStyle = shade(railColor, -10);
    ctx.fillRect(x + w - w * 0.008, y + h * 0.18, w * 0.012, h * 0.06);
    ctx.fillRect(x - w * 0.004, y + h * 0.16, w * 0.012, h * 0.05);
    ctx.fillRect(x - w * 0.004, y + h * 0.235, w * 0.012, h * 0.06);
  }
  if (dev.camera === "monitor-stand") {
    const neckW = w * 0.13;
    const neckH = h * 0.11;
    const neckX = x + (w - neckW) / 2;
    const neckY = y + h - h * 0.006;
    const standGrad = ctx.createLinearGradient(neckX, neckY, neckX + neckW, neckY);
    standGrad.addColorStop(0, shade(railColor, -20));
    standGrad.addColorStop(0.5, shade(railColor, 22));
    standGrad.addColorStop(1, shade(railColor, -20));
    ctx.fillStyle = standGrad;
    ctx.fillRect(neckX, neckY, neckW, neckH);
    const baseW = w * 0.34;
    const baseH = Math.max(4, h * 0.028);
    const baseX = x + (w - baseW) / 2;
    const baseY = neckY + neckH - 1;
    roundRect(ctx, baseX, baseY, baseW, baseH, baseH * 0.45);
    ctx.fillStyle = standGrad;
    ctx.fill();
  }

  const sx = bx + bezel;
  const sy = by + bezel;
  const sw = bw - bezel * 2;
  const sh = bh - bezel * 2;
  const sr = Math.max(0, br - bezel * 0.85);
  ctx.save();
  roundRect(ctx, sx, sy, sw, sh, sr);
  ctx.clip();
  // The screen behind the footage is the phone's wallpaper, not a void. It was
  // hard-coded to #000, so any strip the clip did not cover — Contain, a Zoom
  // below 1, an offset, or a source taller than this screen — rendered as a
  // black band that read as a broken picture rather than as deliberate. The
  // palette is what the founder chose for the surrounding canvas, so the screen
  // agreeing with it looks like one image instead of a video pasted on black.
  ctx.fillStyle = screenBase || "#000";
  ctx.fillRect(sx, sy, sw, sh);

  if (video instanceof HTMLCanvasElement || video.readyState >= 2) {
    // One shared fit implementation — see demoCta/fit.js. This used to be a
    // local `contain ? min : max`, which meant "fill" fell through to cover and
    // did nothing, while the hand-held phone's copy of the same arithmetic did
    // implement it. Same control, two behaviours.
    const box = fitVideoToScreen({
      fit: videoFit,
      videoW: video.videoWidth || video.width,
      videoH: video.videoHeight || video.height,
      screenW: sw,
      screenH: sh,
      scale: videoScale,
    });
    // No early return on a null box: the notch and the screen sheen below still
    // belong on a screen with nothing playing in it. Skipping the drawImage is
    // the whole of the degenerate case.
    if (box) {
      const { dw, dh } = box;
      const maxOffX = Math.max(0, (dw - sw) / 2);
      const maxOffY = Math.max(0, (dh - sh) / 2);
      const offX = (videoOffsetX / 100) * maxOffX;
      const offY = (videoOffsetY / 100) * maxOffY;
      const dx = sx + (sw - dw) / 2 + offX;
      const dy = sy + (sh - dh) / 2 + offY;
      ctx.drawImage(video, dx, dy, dw, dh);
    }
  }

  ctx.fillStyle = "#000";
  if (dev.camera === "punch-center") {
    const r = sw * 0.022;
    ctx.beginPath(); ctx.arc(sx + sw / 2, sy + r * 1.7, r, 0, Math.PI * 2); ctx.fill();
  } else if (dev.camera === "punch-left") {
    const r = sw * 0.022;
    ctx.beginPath(); ctx.arc(sx + sw * 0.12, sy + r * 1.7, r, 0, Math.PI * 2); ctx.fill();
  } else if (dev.camera === "notch-drop") {
    const r = sw * 0.028;
    roundRect(ctx, sx + sw / 2 - r, sy, r * 2, r * 1.6, r); ctx.fill();
  } else if (dev.camera === "notch-wide") {
    const nw = sw * 0.34; const nh = sh * 0.028;
    roundRect(ctx, sx + (sw - nw) / 2, sy, nw, nh, nh * 0.6); ctx.fill();
  } else if (dev.camera === "dynamic-island") {
    const iw = sw * 0.28; const ih = sh * 0.026;
    roundRect(ctx, sx + (sw - iw) / 2, sy + ih * 0.45, iw, ih, ih / 2); ctx.fill();
  } else if (dev.camera === "window-bar") {
    const barH = Math.max(12, Math.min(sh, sw) * 0.036);
    ctx.fillStyle = "rgba(16, 18, 24, 0.86)";
    ctx.fillRect(sx, sy, sw, barH);
    const dotR = barH * 0.18;
    const dotY = sy + barH / 2;
    const dotColors = ["rgba(255,255,255,0.42)", "rgba(255,255,255,0.28)", "rgba(255,255,255,0.18)"];
    dotColors.forEach((color, idx) => {
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(sx + barH * 0.7 + idx * (dotR * 3.2), dotY, dotR, 0, Math.PI * 2);
      ctx.fill();
    });
  } else if (dev.camera === "monitor-stand") {
    const camR = Math.max(2, bezel * 0.22);
    ctx.fillStyle = "rgba(255,255,255,0.22)";
    ctx.beginPath();
    ctx.arc(sx + sw / 2, by + bezel * 0.5, camR, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();

  ctx.save();
  roundRect(ctx, sx, sy, sw, sh, sr);
  ctx.clip();
  const sheen = ctx.createLinearGradient(sx, sy, sx + sw * 0.6, sy + sh * 0.6);
  sheen.addColorStop(0, "rgba(255,255,255,0.06)");
  sheen.addColorStop(0.4, "rgba(255,255,255,0)");
  ctx.fillStyle = sheen;
  ctx.fillRect(sx, sy, sw, sh);
  ctx.restore();

  ctx.restore();
}

function shade(hex, percent) {
  const h = String(hex).replace("#", "");
  const num = parseInt(h, 16);
  const r = Math.max(0, Math.min(255, (num >> 16) + percent));
  const g = Math.max(0, Math.min(255, ((num >> 8) & 0xff) + percent));
  const b = Math.max(0, Math.min(255, (num & 0xff) + percent));
  return `rgb(${r},${g},${b})`;
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

export default DemoCtaEditor;
