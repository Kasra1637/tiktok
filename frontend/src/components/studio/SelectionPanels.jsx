import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { Button } from "../ui/button";

import { Badge } from "../ui/badge";
import { Alert, AlertDescription } from "../ui/alert";

import { GroupLabel, SectionHeading, SectionRevealBody, useUnlockReveal } from "../SectionCard";

import { FitBadge } from "../FitBadge";
import RefreshIconButton from "./RefreshIconButton";

import { sentenceCase } from "../../lib/copyCase";
import { angleDetails, angleFitScore, formatVerdicts, goalFitScore } from "../../lib/angleSubtitle";
import { angleSetAge } from "../../lib/angleFreshness";
import { BUSY_ETA_SECONDS } from "../../lib/busyEta";
import { TriangleAlert as AlertTriangle, Target, Check, Sparkles, Maximize2, X, Image as ImageIcon } from "lucide-react";

import AssetLibrary from "../../pages/AssetLibrary";
import CharacterVoiceControl from "./CharacterVoiceControl";
import VoiceReferenceControl from "./VoiceReferenceControl";

/* ADR 0367: the angle and goal pickers' shared CTA copy lines are
   removed — the gate buttons name their own action, and a standing
   line under each only restated it. The empty states now stand on
   their buttons alone. */

function formatTemplateUse(n) {
  if (!n) return "Never used";
  return n === 1 ? "Used once" : `Used ${n} times`;
}

/**
 * One recommended template.
 *
 * No fit copy stands on the card (Kasra's order, Dec 5 2026): the WHY IT
 * FITS block — heading, verdict, detail reasons, limitation bullets and
 * the verdict tally — is removed whole, superseding the Dec 4 2026 round
 * that stood it in plain view. The scorer still computes and sends the
 * reasons and limitations (the shared notes above the grid still read
 * from them, and the misfit warning below still draws its line from the
 * limitations); the card renders none of it. The score is the number
 * worth reading: already computed server-side, already what the list is
 * sorted by, shown here rather than left for the founder to infer from
 * ordering.
 *
 * One fixed skeleton on every card (ADR 0309, Kasra's order): the same slots
 * in the same order with the same styling from top to bottom — name, badges,
 * outcome, example, shape, develops, moment — whether or not a slot
 * carries text. A slot with nothing to say holds its line empty rather than
 * collapsing, so a missing field never reshapes the card; the name reserves
 * two lines and the outcome two, and every card in the row stands at the
 * row's height. Text itself is never cut to fit: a longer line simply takes
 * its lines, the way the house equal-height pattern (profileUi) already
 * rules.
 *
 * A div with button semantics rather than a <button> because the whole card is
 * the control. There is no longer a nested toggle — the previous one called
 * stopPropagation on click but not on keydown, so Enter and Space on the link
 * selected the template instead of expanding it.
 */
export function RecommendationCard({ r, selected, onSelect, index = 0 }) {
  // Where and when the selected angle opens (ADR 0084). A template whose own
  // staging contradicts it is ranked lower server-side and says so here, in
  // plain view on the card.
  const scene = r.angle_scene && typeof r.angle_scene === "object" ? r.angle_scene : {};
  const misfit = scene.fits === false
    ? (Array.isArray(r.limitations) ? r.limitations : []).find((l) => String(l).startsWith("Doesn't fit this angle")) || ""
    : "";
  const score = Number(r.score);
  const example =
    !scene.example_conflicts &&
    typeof r.template.example_preview === "string" && r.template.example_preview.trim()
      ? r.template.example_preview.trim()
      : "";
  // The viewer-facing outcome, when the row carries one. Curated rows always
  // do; tailored rows do once regenerated. Rendered as the card's lead line
  // in body weight so the first thing read is the result, not the mechanic.
  // Tailored rows are model-written, so this can open lowercase next to the
  // hand-written recommendation copy on the same card.
  const outcome =
    typeof r.template.outcome === "string" && r.template.outcome.trim()
      ? sentenceCase(r.template.outcome.trim())
      : "";
  // The opening the founder will see (ADR 0089). It is built from the angle's
  // First 3 Seconds Promise server-side, so the card describes ONE opening
  // rather than two. A response without the server-composed shape (an older
  // stub) falls back to the template's own opening structure, as before.
  const shapeLine =
    typeof scene.shape === "string" && scene.shape.trim()
      ? scene.shape.trim()
      : "";
  const opening = shapeLine || (
    typeof r.template.opening_structure === "string" && r.template.opening_structure.trim()
      ? sentenceCase(r.template.opening_structure.trim())
      : ""
  );
  // What THIS template does next, as its own line: the shape is the promise,
  // so the template's development can never read as a second opening.
  const development =
    typeof scene.development === "string" && scene.development.trim()
      ? scene.development.trim()
      : "";
  return (
    // Staggered arrival like the angle and goal rows: a fresh ranking is
    // watched arriving instead of blinking in at once. Keyed by template id
    // at the call site, so only genuinely new sets replay it.
    <div
      role="button"
      tabIndex={0}
      onClick={onSelect}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect();
        }
      }}
      aria-pressed={selected}
      style={{ animationDelay: `${Math.min(index, 8) * 70}ms` }}
      className={`card-pickable animate-fade-up flex h-full w-full flex-col rounded-xl border p-5 text-left ${
        selected
          ? "border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)]"
          : "border-[color:var(--hairline)]"
      }`}
    >
      <div>
        {/* Dec 14 2026 (Kasra's order): the template's name takes
            the app's title face step like the angle and goal cards —
            at the old face it stood at the outcome line's own size
            in the default font, separated from it by weight alone.
            Every slot under it keeps its exact face and words. */}
        <span className="block min-h-12 font-display text-base font-semibold tracking-tight" data-slot="name">
          {(r.template.name || "").replace(/\.\s*$/, "")}
        </span>
        <span className="mt-1 flex flex-wrap items-center gap-2" data-slot="badges">
          <Badge variant="secondary" className="text-xs">
            {r.suggested_duration}s
          </Badge>
          {Number.isFinite(score) && (
            // The sort key on a 0–10 scale: a weighted sum of matched
            // factors, clamped server-side, comparable only between these
            // cards. Shared FitBadge pill so the template score reads as the
            // same instrument as the angle and goal scores above it.
            <FitBadge
              score={score}
              basis="Fit score — a weighted sum of the factors this template matched, on a 0–10 scale. Only comparable against the other templates below."
              testId="template-fit-score"
            />
          )}
          <Badge variant="secondary" className="text-xs">
            {formatTemplateUse(r.template.times_used)}
          </Badge>
          {selected && <Check className="h-4 w-4 text-[color:var(--brand-indigo)]" />}
        </span>
      </div>
      {/* The fixed skeleton (ADR 0309): every slot renders on every card, in
          this order, with this styling. A slot whose field is empty holds its
          line blank — the testid rides only on a slot carrying text, so the
          checks keep reading "the line that says it" exactly as before. */}
      <p
        className="mt-1 min-h-12 text-base text-foreground/90"
        data-slot="outcome"
        {...(outcome ? { "data-testid": "template-outcome" } : {})}
      >
        {outcome}
      </p>
      <p className="mt-1 min-h-5 text-sm text-foreground/80" data-slot="example">
        {example && (
          <>
            <span className="text-muted-foreground">Sounds like: </span>
            &ldquo;{example}&rdquo;
          </>
        )}
      </p>
      <p
        className="mt-1 min-h-5 text-sm text-muted-foreground"
        data-slot="shape"
        {...(opening ? { "data-testid": "template-structure" } : {})}
      >
        {opening && (
          <>
            <span className="text-muted-foreground">Shape: </span>
            {opening}
          </>
        )}
      </p>
      <p
        className="mt-1 min-h-5 text-sm text-foreground/80"
        data-slot="develops"
        {...(development ? { "data-testid": "template-development" } : {})}
      >
        {development && (
          <>
            <span className="text-muted-foreground">Develops as: </span>
            {development}
          </>
        )}
      </p>
      {misfit ? (
        <p
          className="mt-1 min-h-5 text-sm font-semibold text-foreground"
          data-slot="moment"
          data-testid="template-angle-misfit"
        >
          {misfit}
        </p>
      ) : (
        // The "In your video" line stood here — the staging sentence
        // ("The character's look comes from the photo you upload.").
        // Removed whole (Kasra's order, Dec 2 2026): the slot holds
        // its line empty, and only the misfit warning above ever
        // prints in this slot now.
        <p
          className="mt-1 min-h-5 text-sm text-foreground/80"
          data-slot="moment"
        />
      )}
      {/* No block stands at the card's foot any more: the WHY IT FITS
          block that anchored here is removed whole (Kasra's order,
          Dec 5 2026), so the moment slot is the card's last line and
          no empty space is held where the block stood. */}
    </div>
  );
}

function humanize(value) {
  return String(value || "").replace(/[-_]/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/**
 * The studio's angle-selection control. It lives on Audience & template —
 * the one place selection happens. Review & submit never hosts a copy of
 * this list: since ADR 0229 it names a missing angle in words and the
 * founder walks back by the rail segments or the sticky bar.
 *
 * On Audience & template the list renders on open: a founder whose app
 * already has angles lands on the four themselves, not on a click-to-reveal
 * gate (Part 3 removed that click — it cost a press on every fresh project
 * and bought nothing the list does not say itself). The set's age still
 * rides beside Regenerate, so a stale set reads as stale in plain view
 * rather than being hidden behind a button. Only an empty set shows the
 * "Generate angles" action, where the click is the generation itself.
 *
 * "Regenerate angles" appears only beside a visible list, where it always
 * has a current generation to act on.
 */
export function AngleSelector({
  angles,
  angleId,
  onSelect,
  showAngles,
  generating = false,
  error = "",
  onGenerate,
  onRegenerate,
  notice = "",
  onDismissNotice = null,
  // The empty set's one action is the generation itself, on this step —
  // the only step that generates angles. Steps whose job is something
  // else never host this control at all (ADR 0229).
  generateLabel = "Generate angles",
  generatingLabel = "Generating angles",
  // The video's picked goal, when one is picked. Angle generation aims the
  // fresh set at it; with none picked the set comes back broad, so the
  // step says so beside Regenerate instead of silently spending the call.
  objective = "",
  // Whether the angles in state were generated in-session rather than
  // loaded as cached rows. Only a fresh set is ever revealed free — the
  // honesty rule must never label a stale-cache reveal as anything but what
  // it costs, and a stale cache is not revealed at all: the click
  // regenerates it instead.
  sessionFresh = false,
  // The gated landing form, kept only for the Review recovery copy (see
  // the docstring above): the list stays behind the red action there,
  // shown only when `showAngles` says the founder has viewed it. The
  // Audience & template step never passes this — its list renders on open.
  landingGate = false,
  // The approved hook line, when a plan already exists. The picked angle's
  // "First 3 seconds promise" row then quotes what the video actually opens
  // with, never the angle's paraphrase promising unspoken words (ADR 0108).
  hookLine = "",
  // The draft's saved camera setup. For a fixed camera the rows already
  // arrive restated indoors from the server (ADR 0233); this prop only
  // drives the note that says so, so the founder is never left guessing
  // why an angle they wrote outdoors now reads as a room — and never
  // has to re-pick an angle to satisfy the setup.
  cameraSetup = "",
}) {
  // Angle details open in a centered pop-up over the whole page
  // (ADR 0330, as corrected at Kasra's live review): the pop-out
  // button on a card opens its spec sheet in a fixed, centered
  // layer above every other element, so no card ever grows and
  // the two-up rows stay even. The pop-up is keyed by angle id —
  // another card's button moves it, the same card's button closes
  // it, and Escape, the backdrop, or the close button closes it
  // too. Picking a row only selects: it never opens or closes the
  // pop-up (Dec 6 2026, Kasra's order).
  const [popoverId, setPopoverId] = useState(null);
  useEffect(() => {
    if (!popoverId) return undefined;
    const onKey = (event) => {
      if (event.key === "Escape") setPopoverId(null);
    };
    const onDown = (event) => {
      if (!event.target.closest("[data-angle-popover-root]")) setPopoverId(null);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
    };
  }, [popoverId]);
  // Processing lives on the button itself: busy paints the looping sweep and
  // the label names the work concisely ("Generating angles"). The sweep loops
  // because the wait length is unknowable — a counted fill would freeze at
  // full long before the call settles, unlike every other CTA on the step.
  // The gate names what the click will do: generating fresh is a model call
  // with a wait, while revealing a set generated moments ago in-session is
  // instant and free. A cached set from an earlier approval is never offered
  // as a free reveal — the click regenerates it instead — so "Show" can only
  // ever name the fresh set the founder just made. A custom label (Review's
  // redirect off this step) always wins — the honesty rule must never rename
  // a button that leaves the step.
  const gateButtonLabel = generating
    ? generatingLabel
    : generateLabel !== "Generate angles"
      ? generateLabel
      : angles.length > 0 && sessionFresh
        ? "Show your angles"
        : "Generate angles";
  // One line beside the refresh decision, never a number on a row: the set
  // is scanned by name, and only its staleness informs Regenerate. Null
  // (no parseable dates) renders nothing — no claim off a guess. Plain
  // copy, deliberately NOT a data-subtitle: the 55–60 char budget covers
  // label-attached helpers, and a dynamic age cannot hold a fixed length.
  const angleSetFreshness = angleSetAge(angles);

  // An angle stands picked only when the standing pick names a
  // card in this set — the same test the cards read below
  // (angleId === a.id). A dangling pick (a link naming a set the
  // angle left) picks no card, so it counts as no pick here too.
  const anglePicked = angles.some((a) => a.id === angleId);
  const openAngle = angles.find((a) => a.id === popoverId) || null;
  const openDetails = openAngle ? angleDetails(openAngle, hookLine) : [];
  const body = angles.length === 0 || (landingGate && !showAngles) ? (
    // 12px, matching the Review step's "what's missing" panel: the red action
    // and the helper line under it are one gate section, and a tighter stack
    // here made the same ask read as a different control two steps later.
    // The action leads: the copy explains the button, so the button comes
    // first and the explanation follows it.
    <div className="space-y-7">
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      <Button
        variant="accent"
        className="gap-1.5"
        onClick={onGenerate}
        disabled={generating}
        busy={generating}
        etaSeconds={BUSY_ETA_SECONDS.angles}
        data-testid="generate-angles-button"
      >
        <Sparkles className="h-3.5 w-3.5" />
            {gateButtonLabel}
          </Button>
        </div>
      ) : (
    <div className="space-y-4" data-testid="audience-angle-list">
      {/* Regeneration for a populated app: the endpoint replaces only
          AI-derived angles and keeps hand-written ones server-side, so this
          cannot discard founder work. */}
      <div className="pt-1">
        {/* ADR 0372 (Kasra's order): the freshness-and-hint line
            stands at the head of the list, right under the
            "Audience angle (required)" heading. The stamp,
            the separator and the one-line shape (ADR 0291) are
            unchanged, and the fixed-camera indoor note still
            stands below the line. ADR 0382 moved the Regenerate
            control itself up beside the heading, as a link.
            Dec 4 2026 (Kasra's order): the hint's words were
            backwards — the flow is angle first, then the goal
            fitted to the picked angle — so the hint now says so
            (55 chars, inside the data-subtitle budget), and the
            stamp names what refreshed: the angles.
            Dec 16 2026 (Kasra's order): the hint's words match
            the state the founder stands in — with no angle
            picked it says to pick one first; once an angle
            stands picked (angleId naming a card in the set,
            the same test the cards read) it names the goal
            pick as the next step instead (55 chars, same
            budget); a picked goal still retires the line
            whole. */}
        {(angleSetFreshness || !objective) && !generating && (
          <div className="flex flex-wrap items-baseline gap-x-2">
            {angleSetFreshness && (
              <p className="text-sm text-muted-foreground" data-testid="angle-set-freshness">
                Angles refreshed {angleSetFreshness}
              </p>
            )}
            {angleSetFreshness && !objective && (
              <span aria-hidden="true" className="text-sm text-muted-foreground">·</span>
            )}
            {!objective && !anglePicked && (
              <p className="text-sm text-muted-foreground" data-testid="angles-aim-hint" data-subtitle="">
                Pick an angle first — the goal is fitted to your angle.
              </p>
            )}
            {!objective && anglePicked && (
              <p className="text-sm text-muted-foreground" data-testid="angles-aim-hint" data-subtitle="">
                Angle picked — pick the goal fitted to your angle next.
              </p>
            )}
          </div>
        )}
        {cameraSetup === "fixed" && !generating && (
          <p className="text-sm text-muted-foreground" data-testid="angles-fixed-indoor-note">
            With the fixed camera, these angles are staged indoors — an outdoor place shows as its indoor version.
          </p>
        )}
      </div>
      {notice && (
        <Alert variant="warning" data-testid="angle-regen-notice">
          <AlertTriangle className="h-4 w-4 text-[color:var(--brand-indigo)]" />
          <AlertDescription>
            {notice}
            {onDismissNotice && (
              <span className="mt-2 flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={onDismissNotice}
                  data-testid="angle-regen-notice-dismiss"
                >
                  Dismiss
                </Button>
              </span>
            )}
          </AlertDescription>
        </Alert>
      )}
      {/* The angle's details open in a centered pop-up (ADR 0330),
          from the card's pop-out button alone (Dec 6 2026, Kasra's
          order): a tap on the card itself only selects the angle.
          A closed row is its sentence-case title plus its
          basis line, so the set compares without opening: the list is
          scanned by name and read by the scorer's stated basis, and
          the pop-out icon at the row's right edge says the details
          open as a pop-up — audience, problem, promise, feature, the
          emotion it aims at, and any claim bounding it — never as an
          inline expansion, so no card grows and no row-mate is left
          with a dead stretch beneath it. The pop-up itself renders
          after the grid, below. */}
      {/* Two-up from lg (ADR 0328): a full-width row left a dead stretch
          between the title and its meta stranded at its far right.
          The cards stand in the same two-up grid rule as the step's
          template cards, each keeping its own height. Below lg the
          stack stands. The grid's gap is the ladder's card-grid 20px
          like those template cards (Dec 15 2026, Kasra's order — the
          spacing scale's second pass: the 16px grids round one left
          standing rise to the one ladder). */}
      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-2" data-testid="angle-card-grid">
      {angles.map((a, i) => {
        const picked = angleId === a.id;
        const angleVerdicts =
          Math.max(0, Number(a.evidence?.wins) || 0) + Math.max(0, Number(a.evidence?.flops) || 0);
        const angleFit = angleFitScore({
          index: i,
          total: angles.length,
          evidence: a.evidence,
          contentFit: a.content_fit,
        });
        const angleFitBasis = angleVerdicts
          ? `${angleFit.basis} · at this angle kind`
          : angleFit.basis;
        return (
          // Staggered arrival: each row fades up ~70ms after the previous, so
          // a fresh set is watched arriving instead of blinking in at once.
          // Keyed by row id, so the cascade plays on mount and on genuinely
          // new sets — never on a re-render of the same rows. Collapses to
          // instant under prefers-reduced-motion via .animate-fade-up.
          <div
            key={a.id}
            style={{ animationDelay: `${Math.min(i, 8) * 70}ms` }}
            className="animate-fade-up relative"
            data-angle-popover-root=""
          >
            <div
              className={`overflow-hidden rounded-xl border bg-card/70 ${
                picked
                  ? "border-[color:var(--indigo-35)]"
                  : "border-[color:var(--hairline)]"
              }`}
            >
            <button
              type="button"
              aria-pressed={picked}
              onClick={() => onSelect(a.id)}
              data-testid={`angle-option-${a.id}`}
              className={`flex w-full min-w-0 items-start gap-3 row-pad angle-option-row text-left transition-colors ${
                picked ? "bg-[color:var(--indigo-6)]" : ""
              }`}
            >
              {/* Dec 4 2026 (Kasra's order): the fit pill is gone
                  from the angle cards — no Fit number stands on a
                  card, so the set is scanned by name and read by its
                  basis. The scorer still scores in the code
                  (angle_content_fit grounds the generation), and
                  the basis line the pill used to hide in its
                  tooltip stands visible under the title instead,
                  in plain words, shown once. The picked row still
                  reads by its indigo wash and border; the pop-out
                  control stands at the right, over the seat the
                  row's widened right padding reserves. */}
              <span className="min-w-0 flex-1">
                {/* Dec 14 2026 (Kasra's order, approved from a mock):
                    the title takes the app's standing title face —
                    the chooser cards' step (Space Grotesk, one size
                    up, tighter tracking, air beneath it) — because at
                    the old face the title and the basis line shared
                    size and colour and differed only in weight, so
                    the two lines blended into one block. The basis
                    line keeps its exact face and words. */}
                <span className="block truncate font-display text-base font-semibold tracking-tight">
                  {sentenceCase(a.label).replace(/\.\s*$/, "")}
                </span>
                <span
                  className="mt-1 block text-sm leading-relaxed text-muted-foreground"
                  data-testid={`angle-row-basis-${a.id}`}
                >
                  {angleFitBasis}
                </span>
              </span>
            </button>
            </div>
            {/* The pop-out control (Dec 6 2026, Kasra's order): its
                own button, standing over the seat the row's widened
                right padding reserves, and the ONLY seat that opens
                the details — a tap anywhere else on the card selects
                the angle and nothing more, so a founder who only
                meant to pick never gets the expanded view unasked.
                The 24px button centres the 16px glyph on the old
                in-flow seat: the glyph lands 12px from the card's
                top and right edges, the row padding's own offsets. */}
            <button
              type="button"
              aria-haspopup="dialog"
              aria-expanded={popoverId === a.id}
              aria-controls={popoverId === a.id ? `angle-popover-${a.id}` : undefined}
              aria-label={`Show details for ${sentenceCase(a.label).replace(/\.\s*$/, "")}`}
              data-testid={`angle-expand-${a.id}`}
              onClick={() => setPopoverId((current) => (current === a.id ? null : a.id))}
              className="absolute right-2 top-2 flex h-6 w-6 items-center justify-center text-muted-foreground"
            >
              <Maximize2
                aria-hidden="true"
                data-testid="angle-row-popover-icon"
                className="h-4 w-4 shrink-0"
              />
            </button>
            {/* The picked angle's fields stand in the pop-up alone.
                A second score row below the fields once made one
                number look like two findings and added a whole block
                to the tallest card; the card's basis line is the one
                statement of it now. */}
          </div>
        );
      })}
      </div>
      {openAngle && openDetails.length > 0 && createPortal(
        /* The spec sheet as a centered pop-up (ADR 0330, as corrected
           at Kasra's live review): a fixed layer over the whole page,
           the sheet wide and centered, standing above every other
           element. The anchored popover it replaces sat inside the
           card's own stacking layer — every card in the step arrives
           with a fade-up transform — so the goal cards and badges
           after the angles painted straight over it. A backdrop
           click puts it away, with the close button and Escape.
           ADR 0341: the layer renders through a portal on the
           document body, like the tour overlay — a fixed layer
           alone stays trapped inside whichever ancestor carries
           a transform, and dims only that section of the screen. */
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center p-4"
          data-angle-popover-root=""
        >
          <div
            aria-hidden="true"
            className="absolute inset-0 pop-scrim"
            onClick={() => setPopoverId(null)}
          />
          <div
            id={`angle-popover-${openAngle.id}`}
            data-testid={`angle-popover-${openAngle.id}`}
            role="dialog"
            aria-modal="true"
            aria-label={`${sentenceCase(openAngle.label).replace(/\.\s*$/, "")} details`}
            className="relative max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-[color:var(--hairline)] bg-card shadow-lg"
          >
            <div className="flex items-center justify-between gap-2 divider-fade-b row-pad">
              <span className="min-w-0 truncate text-sm font-semibold">
                {sentenceCase(openAngle.label).replace(/\.\s*$/, "")}
              </span>
              <button
                type="button"
                aria-label="Close angle details"
                data-testid={`angle-popover-close-${openAngle.id}`}
                onClick={() => setPopoverId(null)}
                className="shrink-0 text-muted-foreground"
              >
                <X aria-hidden="true" className="h-4 w-4" />
              </button>
            </div>
            <dl
              data-testid={`angle-details-${openAngle.id}`}
              className="divide-fade row-pad"
            >
              {openDetails.map((row) => (
                <div key={row.label} className="post-kit-row">
                  <dt className="eyebrow sm:pt-1">{row.label}</dt>
                  <dd className="min-w-0 break-words text-base leading-relaxed text-foreground/90">
                    {row.value}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        </div>,
        document.body
      )}
    </div>
  );

  return (
    // Layout reset: the panel's groups start at the panel's
    // inset like everything else in the app — the gate's action
    // under the heading, the angle list at the panel's full
    // width, nothing centered.
    <div className="inset-panel space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <GroupLabel as="label" icon={Target}>
          Audience angle <span className="text-muted-foreground">(required)</span>
        </GroupLabel>
        {/* ADR 0382 (Kasra's order): a regenerate is a third-tier
            control, so it stands as an icon + text link beside its
            section heading — the "New options" treatment — never
            as a pill. It stands only while a list stands (the same
            condition that picks the list face below); the gate
            face's first generation keeps its button. The busy
            wording stays on the link, disabled while it runs.
            Dec 9 2026 (Kasra's order, superseding the face): the
            link is now the shared refresh icon button — the icon
            alone, its name in the label, its arrows spinning
            while the regeneration runs. */}
        {angles.length > 0 && !(landingGate && !showAngles) && (
          <RefreshIconButton
            label="Regenerate angles"
            testId="regenerate-angles-button"
            refreshing={generating}
            onClick={onRegenerate}
          />
        )}
      </div>
      {body}
    </div>
  );
}

/**
 * Goal picker shared by the Audience & template step and Review recovery. Its
 * angle-conditioned suggestions use the same state, so
 * selecting a goal still triggers the existing template/plan synchronization.
 *
 * Only the top 3 suggestions for the selected angle are shown (ADR 0131):
 * the ranked order — the server's live-goal selection when live goals
 * exist, the persisted facet order otherwise — is the relevance order,
 * and the cards stop at three. A goal already picked from outside the
 * three stays selected and is named by the outside note below.
 *
 * On Audience & template the three render on angle pick (Part 3 removed the
 * click-to-reveal gate here too): the persisted, facet-ordered suggestions
 * are the list — no duplicate Generate action rides beside it, only
 * "Shuffle" to reshuffle that same ranked set. The billed live generation lives
 * on live goals only where the gate still gates. The Review recovery copies
 * pass `landingGate` and keep the gated landing: one "Generate goals"
 * action, never a finished list — the facet-ordered `suggestions` fallback
 * is never rendered there as the initial list, so a founder fixing a plan
 * never lands on auto-populated goals. "Shuffle" appears only beside a
 * visible list, where it always has a current generation to act on.
 *
 * Each card shows the goal's general outcome plus an optional angle-specific
 * fit line explaining why that goal suits the selected angle. The fit line is
 * explanatory text only: it never changes selection, ranking, or saving.
 *
 * It picks a GOAL, never an angle. It used to fall back to its own plain list
 * of angle names when none was picked, which is the second implementation
 * `AngleSelector` above replaced — that fallback now renders only the waits
 * marker, and the step above it owns choosing the angle.
 */
export function AngleGoalPicker({
  angle,
  value,
  onPick,
  options,
  recommendations,
  outcomes,
  fitReasons,
  objectiveEvidence = {},
  pairEvidence = {},
  // Whole-video verdicts per goal (ADR 0124/0126): up/down calls on
  // finished videos, tallied server-side by the goal each video was made
  // for. Same map shape as objectiveEvidence; an objective with no
  // verdicts renders no line, exactly like the axes above.
  verdictObjectiveEvidence = {},
  // The six suggestions in the angle's profile-tailored PERSISTED variant
  // order, from the server (angle.goal_suggestions). Falls back to the
  // static facet list when the angle row carries none. On Audience &
  // template this IS the initial list; behind the gate (the Review
  // recovery call sites) it is kept for the pre-generate fallback copy
  // inspection and never rendered as the initial list — the gate owns
  // first view there.
  suggestions,
  // Live goals generated on the founder's click, each
  // {name, description, why_it_fits, fit_score}. Null until generated:
  // behind the gate the panel shows the gate in the meantime; ungated it
  // shows the persisted list — and on failure keeps whichever it showed.
  liveGoals = null,
  showGoals = false,
  onGenerate,
  generating = false,
  generationError = null,
  onRegenerate,
  regenerating = false,
  // The gated landing form, kept only for the Review recovery copies (see
  // the docstring above): the six stay behind the Generate action there.
  // The Audience & template step never passes this — its six render on
  // angle pick, with no Generate action beside them (Shuffle only).
  landingGate = false,
}) {
  const knownGoals = Array.isArray(options) ? options : [];
  const liveByName = {};
  if (Array.isArray(liveGoals)) {
    liveGoals.forEach((g) => {
      if (g && g.name) liveByName[g.name] = g;
    });
  }
  const liveOrdered =
    Array.isArray(liveGoals) && liveGoals.length > 0
      ? liveGoals.map((g) => g.name).filter((goal) => knownGoals.includes(goal))
      : [];
  const orderedGoals =
    liveOrdered.length > 0
      ? liveOrdered
      : Array.isArray(suggestions) && suggestions.length > 0
        ? suggestions.filter((goal) => knownGoals.includes(goal))
        : [];
  const rankedGoals = orderedGoals.length > 0
    ? orderedGoals
    : (recommendations || []).filter((goal) => knownGoals.includes(goal));
  // Visibility of the suggestions. On Audience & template they render on angle
  // pick — `landingGate` is false and the list is simply there. Behind the
  // gate (the Review recovery copies) the list is visible only when the
  // founder clicked Generate (showGoals / liveGoals) or when a goal is
  // already picked (a draft or deep link that already names one has been
  // viewed by definition): the facet-ordered `suggestions` /
  // `recommendations` lists are never shown there on first view — they are
  // the auto-populated output that gate exists to withhold. A draft whose
  // only goals come from the facet list still renders them once a goal is
  // picked, so resuming never strands the founder on an empty required
  // control.
  const revealed = !landingGate || showGoals || Boolean(value) || (Array.isArray(liveGoals) && liveGoals.length > 0);
  // Top 3 only (ADR 0131): rankedGoals is already in relevance order for
  // this angle — the live selection when live goals exist, the persisted
  // suggestion order otherwise — so the cards are its first three. The
  // vocabulary padding behind them only ever filled the old six-card
  // grid; with the cap at three it can never surface.
  const featured = revealed
    ? [...new Set([...rankedGoals, ...knownGoals])].slice(0, 3)
    : [];
  const outsideRecommendation = Boolean(value && !featured.includes(value));
  const liveOutcomes = {};
  const liveFitReasons = {};
  const liveScores = {};
  if (Array.isArray(liveGoals)) {
    liveGoals.forEach((g) => {
      if (!g || !g.name) return;
      if (g.description) liveOutcomes[g.name] = g.description;
      if (g.why_it_fits) liveFitReasons[g.name] = g.why_it_fits;
      if (Number.isFinite(Number(g.fit_score))) liveScores[g.name] = g.fit_score;
    });
  }
  const shownOutcomes = { ...(outcomes || {}), ...liveOutcomes };
  const shownFitReasons = { ...(fitReasons || {}), ...liveFitReasons };
  // Fit badge: when a live fit_score exists for this goal/angle, use it —
  // that's the model's per-angle, per-goal measurement of alignment. When no
  // score exists, render NO badge rather than summing thumbs across all goals
  // of that kind (satisfaction arithmetic is not alignment).
  const _fitFor = (goal, index) => {
    const liveScore = liveScores?.[goal];
    if (Number.isFinite(Number(liveScore))) {
      const score = Math.min(10, Math.max(0, Math.floor(Number(liveScore))));
      return { score, basis: `fit ${score} of 10 for this angle` };
    }
    return null;
  };

  // Shuffling is a free reshuffle of the same six — the button's busy label
  // and looping sweep carry the wait, like every other CTA on this step. A
  // counted fill would freeze at full long before the reshuffle settles.

  if (!angle) {
    /* The waits marker, and nothing to read in it: no goal button may render
       before an angle exists, and this is what the smoke suite asserts in
       their place. The red jump back lives in the owning panel, never here —
       one gap, one button, or two missing prerequisites render two competing
       "first" actions. */
    return <div data-testid="goal-waits-for-angle" />;
  }

  // The gate names what the click will do: generating fresh is a model call
  // with a wait. The label is intentionally neutral — "Get your six video
  // goals" covers generating fresh goals and revealing an in-session set, so
  // the line never disagrees with its button. A custom label (Review's
  // redirect off this step) is not used by the goal picker call sites, but
  // the honesty rule would always win.
  const gateButtonLabel = generating ? "Generating goals" : "Generate goals";

  const body = !revealed ? (
    <div className="space-y-4">
      {generationError && (
        <Alert variant="destructive" data-testid="goals-generation-error">
          <AlertDescription>{generationError}</AlertDescription>
        </Alert>
      )}
      <Button
        variant="accent"
        className="gap-1.5"
        onClick={onGenerate}
        disabled={generating}
        busy={generating}
        data-testid="generate-goals-button"
      >
        <Sparkles className="h-3.5 w-3.5" />
        {gateButtonLabel}
      </Button>
    </div>
  ) : (
  <div className="space-y-4">
    {generationError && (
      <p className="text-sm text-destructive-text" role="alert" data-testid="goals-generation-error">
        {generationError} The suggested goals below are unchanged.
      </p>
    )}
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3" role="group" aria-label={`Recommended video goals for ${angle.label}`} data-testid="goals-grid">
        {featured.map((goal, index) => {
          const selected = value === goal;
          // 0–10 fit for this goal under the selected angle: annotates the
          // card, never reorders the three. Rank is this angle's persisted
          // suggestion order, tally is the goal's own win share. A live-goal
          // fit_score replaces the computed score; when no score exists, no
          // badge renders rather than summing thumbs.
          const fit = _fitFor(goal, index);
          return (
            // Staggered arrival, same language as the angle rows: a fresh
            // order is watched arriving instead of blinking in at once. Keyed
            // by goal, so only genuinely new sets replay it.
            <button
              key={goal}
              type="button"
              aria-pressed={selected}
              data-testid={`recommended-goal-${goal}`}
              onClick={() => onPick(goal)}
              style={{ animationDelay: `${Math.min(index, 8) * 70}ms` }}
              className={`card-pickable animate-fade-up w-full rounded-xl border p-5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--indigo-35)] ${
                selected
                  ? "border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)]"
                  : "border-[color:var(--hairline)]"
              }`}
            >
              {/* Dec 14 2026 (Kasra's order): the goal card's name
                  takes the same title face step as the angle cards
                  above it — at the old face it shared size and
                  colour with the outcome line under it and differed
                  only in weight. The outcome and evidence lines keep
                  their exact faces and words. */}
              <span className="flex items-center justify-between gap-2 font-display text-base font-semibold tracking-tight">
                {humanize(goal)}
                <span className="flex shrink-0 items-center gap-1.5">
                  {fit && <FitBadge score={fit.score} basis={fit.basis} testId={`goal-fit-score-${goal}`} />}
                  {selected && <Check aria-hidden="true" className="h-4 w-4 shrink-0 text-[color:var(--brand-indigo)]" />}
                </span>
              </span>
              {shownOutcomes?.[goal] && (
                <span className="mt-1 block text-sm leading-relaxed text-muted-foreground">
                  {sentenceCase(shownOutcomes[goal])}
                </span>
              )}
              {/* One descriptive line stays visible: the outcome when there is
                  one, otherwise the fit reason. The fit reason behind an
                  outcome, plus every verdict count, stands open under it —
                  no disclosure, no toggle (Dec 2 2026, Kasra's order): the
                  card's whole case is on the card, nothing waits on a click. */}
              {!shownOutcomes?.[goal] && shownFitReasons?.[goal] && (
                <span
                  data-testid={`goal-fit-${goal}`}
                  className="mt-1 block text-sm leading-relaxed text-muted-foreground"
                >
                  {sentenceCase(shownFitReasons[goal])}
                </span>
              )}
              {(Boolean(shownOutcomes?.[goal] && shownFitReasons?.[goal]) ||
                formatVerdicts(angle?.evidence) ||
                formatVerdicts(objectiveEvidence?.[goal]) ||
                formatVerdicts(pairEvidence?.[`${angle?.kind}‖${goal}`]) ||
                formatVerdicts(verdictObjectiveEvidence?.[goal])) && (
                <div className="mt-1 space-y-1">
                  {shownOutcomes?.[goal] && shownFitReasons?.[goal] && (
                    <span
                      data-testid={`goal-fit-${goal}`}
                      className="block text-sm leading-relaxed text-muted-foreground"
                    >
                      {sentenceCase(shownFitReasons[goal])}
                    </span>
                  )}
                  {/* Founder verdicts for the selected angle's KIND, carried on the
                      angle row too. Shown only as counts so one verdict never reads
                      as a verdict on the goal itself; the six stay in fetched order. */}
                  {formatVerdicts(angle?.evidence) && (
                    <span
                      data-testid={`goal-angle-evidence-${goal}`}
                      className="block text-sm leading-relaxed text-muted-foreground"
                    >
                      {formatVerdicts(angle.evidence)} at this angle kind
                    </span>
                  )}
                  {/* Objective-level tally: wins/flops per GOAL, shared across kinds.
                      Same counts, same styling, different axis — the goal picker is
                      the surface where the objective axis answers "what wins here". */}
                  {formatVerdicts(objectiveEvidence?.[goal]) && (
                    <span
                      data-testid={`goal-objective-evidence-${goal}`}
                      className="block text-sm leading-relaxed text-muted-foreground"
                    >
                      {formatVerdicts(objectiveEvidence[goal])} for this goal
                    </span>
                  )}
                  {/* Intersection tally: this KIND for this GOAL. The most
                      specific evidence on the card — a proven pairing names
                      what neither axis alone can. Same counts, same styling. */}
                  {formatVerdicts(pairEvidence?.[`${angle?.kind}‖${goal}`]) && (
                    <span
                      data-testid={`goal-pair-evidence-${goal}`}
                      className="block text-sm leading-relaxed text-muted-foreground"
                    >
                      {formatVerdicts(pairEvidence[`${angle.kind}‖${goal}`])} for this pairing
                    </span>
                  )}
                  {/* Whole-video verdicts for this GOAL (ADR 0124): the founder's
                      up/down calls on finished videos, tallied by the goal each
                      video was made for. Same counts, same styling — the live
                      signal beside the record axes above. */}
                  {formatVerdicts(verdictObjectiveEvidence?.[goal]) && (
                    <span
                      data-testid={`goal-verdict-evidence-${goal}`}
                      className="block text-sm leading-relaxed text-muted-foreground"
                    >
                      {formatVerdicts(verdictObjectiveEvidence[goal])} at this goal
                    </span>
                  )}
                </div>
              )}
              {index === 0 && <span className="sr-only">Best fit suggestion. </span>}
            </button>
          );
        })}
      </div>
      {outsideRecommendation && (
        <p className="text-sm text-muted-foreground" data-testid="goal-outside-recommendations">
          Your current goal, {humanize(value)}, is outside these suggestions. It stays selected unless you choose a suggested goal.
        </p>
      )}
  </div>
  );

  return (
    <section className="space-y-4" aria-labelledby="video-goal-label" data-testid="angle-goal-picker">
      <div className="space-y-1">
        <div className="flex items-start justify-between gap-2">
          <GroupLabel as="h3" icon={Target} id="video-goal-label">
            Video goal <span className="text-muted-foreground">(required)</span>
          </GroupLabel>
          {(onRegenerate && revealed && featured.length > 0) && (
            <div className="flex shrink-0 items-center gap-1.5">
              {/* Only Shuffle rides beside the revealed list now: the
                  small duplicate Generate action is gone (the six
                  suggestions are already here). The gated Review copies
                  keep their Generate action as the gate button below.
                  ADR 0382: Shuffle stands here as an icon + text link,
                  not a pill — it already sat beside its heading.
                  Dec 9 2026 (Kasra's order, superseding the face):
                  the shared refresh icon button stands here now —
                  the icon alone, named "Shuffle goals" in its
                  label, the long explanation kept as its title. */}
              {onRegenerate && revealed && featured.length > 0 && (
                <RefreshIconButton
                  label="Shuffle goals"
                  testId="regenerate-goals-button"
                  refreshing={regenerating}
                  onClick={onRegenerate}
                  title="Same suggestions, a different ranking — which three sit on top changes. Shuffling never changes the set itself — regenerate angles for genuinely new direction. Your selection is kept."
                />
              )}
            </div>
          )}
        </div>
        <p className="text-sm text-muted-foreground">
          {revealed && featured.length > 0
            ? `${featured.length === 3 ? "Three" : featured.length} suggestions for “${angle.label}”.`
            : `Goal suggestions for “${angle.label}” are ready when you click.`}
        </p>
      </div>
      {body}
    </section>
  );
}

/* The presenter photo's anchor, owned here with the control itself: the
   page's scroll helpers, the substep caption and the onboarding tour all
   aim at this id, so the string lives exactly once, beside the element
   that carries it. */
export const TEMPLATE_PHOTO_ID = "template-photo";

/**
 * The presenter photo control — the fourth creation control, owned by the
 * selection structure like the angle, goal and template pickers above
 * (Part 3 moved it here from CreateVideo.jsx, where it was the one control
 * the page rendered inline). Presentational in the same way the panel
 * always was: it renders only once a template is picked (the page keeps
 * that condition), because with no template there is nothing to attach a
 * photo to — the section is hidden entirely rather than showing a blank
 * label. The project writes stay with the page: the control receives the
 * draft-preparation action and the project-adoption callbacks, and the
 * library's own attach/upload endpoints are unchanged.
 */
export function PresenterPhotoControl({
  project,
  profileId,
  busy = false,
  collapsed = false,
  card = false,
  flat = false,
  revealOnAppear = false,
  onEnsureProject,
  onProjectChanged,
  onRefreshProject,
  onProjectAssetsChanged,
}) {
  // ADR 0356 (HookSnap only): `collapsed` stands the panel at its
  // headline alone — the GroupLabel renders exactly as it does open
  // and everything under it stands in a hidden wrapper, mounted and
  // unchanged, simply not shown. No toggle, no new chrome; callers
  // that never pass it (the Create wizard) render as before.
  // ADR 0358 (HookSnap only): `card` stands the panel as a section
  // card in its own right — the same `.surface` size and shape,
  // the same spacing rhythm and the same section heading (16px
  // glyph) its sibling sections wear — because on that page it IS
  // one of the sections, and the inset aside it wears inside the
  // Create wizard's step card read thinner and smaller beside
  // them. The wizard never passes it: inside a step card the
  // inset panel is the matching level, and it renders as before.
  // The unlock reveal (Kasra's order, Nov 28 2026) rides the same
  // hook SectionCard uses: an unlock grows this panel's body open
  // and the panel wears the glow for the moment.
  // `flat` (Kasra's order, Nov 28 2026, both pages): this card
  // is the section's only box — the library inside adds no card
  // of its own and the photo stands as one row under a hairline.
  // `onProjectAssetsChanged` carries the attach/detach answers
  // (the project's resulting assets) to the page for adoption on
  // the click, so the section shows each action's result at once.
  // `revealOnAppear` (HookSnap only, Kasra's order, Nov 28 2026):
  // on that page this section does not stand at all until the
  // hook line exists, so it has no collapsed state to unlock
  // from — the host arms its appearance instead, the same opt-in
  // SectionCard's finish section uses, and the mount plays the
  // one reveal. Callers that never pass it (the Create wizard)
  // render as before.
  const { revealing, inFlow } = useUnlockReveal(collapsed, revealOnAppear);
  const body = (
    <>
      <p className="text-sm text-muted-foreground" data-subtitle="">
        Upload one clear photo of the person you want on camera.
      </p>
      {!project ? (
        <>
          {!busy && (
            <p className="text-base text-muted-foreground">
              Preparing the video draft for your photo…
            </p>
          )}
          <Button variant="secondary" size="sm" disabled={busy} busy={busy} onClick={onEnsureProject} data-testid="prepare-draft-button">
            <ImageIcon className="h-3.5 w-3.5" />
            {busy ? "Preparing draft" : "Try preparing the draft again"}
          </Button>
        </>
      ) : (
        <>
          <AssetLibrary
            embedded
            flat={flat}
            profileId={profileId}
            projectId={project.id}
            projectAssets={project.assets}
            projectRevision={project.edit_revision}
            onProjectChanged={onProjectChanged}
            onChanged={onRefreshProject}
            onProjectAssetsChanged={onProjectAssetsChanged}
          />
          {/* No wearer seat stands here (Dec 9 2026, Kasra's
              re-scope of his Dec 8 order): the Clothing for
              pick stands in the wardrobe section alone. */}
          {/* The character's voice seat (Dec 21 2026, Kasra's
              order) stands under the photo: the voice is a
              property of the character like the photo is —
              given once in this setup, then standing behind
              every video — so it is set here, not per video. */}
          <div className="divider-fade pt-4">
            <CharacterVoiceControl profileId={profileId} busy={busy} />
          </div>
          {/* The voice reference seat (Dec 22 2026, Kasra's
              order) stands under the cloned voice: the direct
              route's clip is a property of the character the
              same way — given once in this setup, then carried
              by every talking render to the video model itself. */}
          <div className="divider-fade pt-4">
            <VoiceReferenceControl profileId={profileId} busy={busy} />
          </div>
        </>
      )}
    </>
  );
  return (
    <div
      id={TEMPLATE_PHOTO_ID}
      data-testid="template-photo"
      className={`${card ? "surface rounded-2xl scroll-mt-4 space-y-5" : "inset-panel scroll-mt-4 space-y-4"}${revealing ? " section-reveal-glow" : ""}`}
    >
      {card ? (
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 space-y-1">
            <SectionHeading as="h2" icon={ImageIcon}>Presenter photo</SectionHeading>
          </div>
        </div>
      ) : (
        <GroupLabel icon={ImageIcon}>Presenter photo</GroupLabel>
      )}
      <SectionRevealBody
        collapsed={collapsed}
        revealing={revealing}
        inFlow={inFlow}
        innerClassName={card ? "space-y-5" : "space-y-4"}
      >
        {body}
      </SectionRevealBody>
    </div>
  );
}

/**
 * What the selected template is still waiting on.
 *
 * Face-only product: the character reference is the single permitted asset
 * and every template requires exactly it. Without a photograph of the
 * person the model would invent one, and the founder would pay for a video
 * of somebody who looks nothing like them. The server refuses that case
 * before rendering, so this is the early warning rather than the guarantee.
 * It lives with the photo control it points at. It names the requirement
 * and carries no jump of its own (ADR 0229): the upload is reached by the
 * rail segments and the sticky bar, like every other step change.
 */
export function MissingRequirements({ identity }) {
  if (!identity || identity.length === 0) return null;

  return (
    <div className="inset-panel space-y-4">
      {/* The requirement leads and the explanation follows it: the panel
          names what is missing, in words — the upload itself is on the
          Audience & template step, reached by the segments and the bar.
          It used to point at a step called "Assets" whose only content
          was this same upload. */}
      {/* Dec 14 2026 (Kasra's order): the lead line takes the app's
          title face step like the card titles — at the old face it
          blended with the explanation line under it. The line under
          it keeps its exact face and words. */}
      <p className="font-display text-base font-semibold tracking-tight">
        This template needs a character reference before it can generate
      </p>
      <p className="text-sm text-muted-foreground" data-subtitle="">
        Your photograph is what the generated video is built from.
      </p>
    </div>
  );
}
