import { RecommendationCard, AngleSelector, AngleGoalPicker, PresenterPhotoControl, MissingRequirements, TEMPLATE_PHOTO_ID } from "../components/studio/SelectionPanels";
import { DirectionSelect, PlanPhaseLine } from "../components/studio/ReviewPanels";
import HookLineEditor from "../components/studio/HookLineEditor";
import VoiceModeControl from "../components/studio/VoiceModeControl";
import WardrobeWearerControl from "../components/studio/WardrobeWearerControl";
import EnergyControl from "../components/studio/EnergyControl";
import OpeningToolsControl from "../components/studio/OpeningToolsControl";
import RefreshIconButton from "../components/studio/RefreshIconButton";
import { PickDropDown, PickRow } from "../components/studio/PickSelect";
import VoiceWayBar from "../components/VoiceWayBar";
import { IconTile } from "../components/IconTile";
import { BackdropDemoPicker } from "../components/studio/BackdropDemoPicker";
import CoverTextEditor from "../components/studio/CoverTextEditor";
import ScriptRewrite from "../components/studio/ScriptRewrite";
import AngleRegenConfirmDialog from "../components/studio/AngleRegenConfirmDialog";
import PlanRegenConfirmDialog from "../components/studio/PlanRegenConfirmDialog";
import { useCallback, useEffect, useRef, useState } from "react";
import { createWizardDraft, wizardDraftReducer } from "./wizardDraft";
import { useWizardTemplates } from "../hooks/useWizardTemplates";
import { useWizardAngleStep } from "../hooks/useWizardAngleStep";
import { useWizardDirections } from "./useWizardDirections";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "../components/ui/button";
import { CONTROL_CLASS } from "../components/formControls";
import { AppSelect } from "../components/AppSelect";
import { Textarea } from "../components/ui/textarea";
import { Badge } from "../components/ui/badge";
import { Alert, AlertTitle, AlertDescription } from "../components/ui/alert";
import PageHeader from "../components/PageHeader";
import PageFrame from "../components/PageFrame";
import EmptyState from "../components/EmptyState";
import { GroupLabel } from "../components/SectionCard";
import { Disclosure } from "../components/Disclosure";
import { Skeleton } from "../components/ui/skeleton";
import { HeaderMirror } from "../components/PageSkeletons";
import { useTourEligibility } from "../components/onboarding/OnboardingProvider";

import HookContinuityPanel from "../components/HookContinuityPanel";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "../components/ui/tooltip";
import GenerationPanel from "../components/GenerationPanel";
import { CraftCheckCard } from "../components/CraftCheckCard";
import { DemoCtaGenerationEditor } from "./DemoCtaStudio";
import { api, getErrorMessage } from "../lib/api";
import { signalSaved } from "../lib/saveSignal";
import { useWorkspaceNavigation } from "../hooks/useWorkspaceNavigation";
import WorkspaceLeaveDialog from "../components/WorkspaceLeaveDialog";
import { templateComparison } from "../lib/templateComparison";
import { BUSY_ETA_SECONDS, formatBusyElapsed } from "../lib/busyEta";
import { directionDrifted } from "../lib/strategyStaleness";
import { hookPicksMatchStamp } from "../lib/hookBirthPicks";
import { recordSignal, recordBehavior, classifyScriptEdit } from "../lib/feedback";
import { readyRefusalMessage } from "../lib/readyRefusal";
import { rememberDraft } from "../lib/recentDraft";
import { activeAppFrom, rememberCurrentAppId } from "../lib/currentApp";
import WorkspaceRecoveryNotice from "../components/WorkspaceRecoveryNotice";
import { useAccountOwner } from "../components/auth/AccountOwner";
import { useWorkspaceRecovery } from "../hooks/useWorkspaceRecovery";
import {
  partitionProfiles,
  profileLabel,
  describeUnapprovedCount,
  describeEmptySelection,
} from "../lib/profileSelection";
// requiredAssetStatus left with the per-requirement checklist it fed. The photo
// section now reports the one requirement directly, next to the photograph, so
// the template card only has to say whether anything is still owed.
import {
  blockingRequirements,
  isCharacterReferenceNeed,
} from "../lib/templateRequirements";
import { sentenceCase } from "../lib/copyCase";
import { angleFitScore, formatVerdicts } from "../lib/angleSubtitle";
import { useReducedMotionPreference } from "../lib/reducedMotion";
import { useDesktopWidth } from "../lib/desktopWidth";

import { readPieceSeconds } from "../lib/videoLength";
// FileText was the "Creative plan" step's icon. That step held nothing but a
// button and is now the top of Review, so the icon went with it.
import { Clapperboard, TriangleAlert as AlertTriangle, Briefcase, Target, Check, Sparkles, RefreshCw, Save, CircleCheck as CheckCircle2, ChevronDown, ChevronLeft, ChevronRight, FileText, AudioLines, ListChecks, ShieldCheck, Smartphone, X, Lock, Play, Camera, MapPin, Shirt, PenLine, Ruler, Layers } from "lucide-react";
// toast left with AttachedPhoto, the only place on this page that raised one.
// Detaching now happens inside the photo section, which reports its own
// outcome.

// The order is the product, and it is deliberate.
//
//   profile+angle+goal+template+photo -> review+submit (plan above, render below)
//     -> finish (Demo + CTA, opening on the render the step above made)
//
// The script is written and read by the founder
// BEFORE any video is rendered. The last step then renders the piece that
// script describes: the strategy is built from the approved plan, so the words
// the founder read are the words that get rendered.
//
// This was the other way round. The hook came first, so a founder approved a
// strategy on trust, rendered, and only then read a script describing a
// different video — with the craft check running against
// text nobody had looked at before the render.
/**
 * The steps, in order.
 *
 * Was seven, then five. "Assets" and "Creative plan" were steps that existed
 * only to hold a button, and both are now part of the step they belonged to;
 * then angle, goal, template and photo merged into one screen (choosing
 * precedes seeing what the choice ranks, with no step change between), and
 * the plan and the render merged into Review & submit (reading precedes the
 * model call, top to bottom of one screen):
 *
 *   - Assets was a photo upload. The template step already says what a template
 *     needs from you and already links to it, so the upload moved there and the
 *     step went from "pick a template, then leave to attach a photo, then come
 *     back" to one continuous decision.
 *   - Creative plan was a "Generate plan" button whose result you immediately had
 *     to go to the next screen to read. It is now the top of Review, which is
 *     where the plan is actually read and edited.
 *
 * The step count is not a vanity metric; every extra step is a place a founder
 * can stall with nothing to do, and nothing is generated until the last one.
 *
 * Last, because this is the only step that calls the model. The plan is text
 * only, and it is what that step renders.
 *
 * Named for what it produces rather than for the old hook-first workflow: one
 * render containing a hook and a middle. The demo and the close are the
 * founder's own footage, added afterwards in their editor.
 */
/* Three steps, not five: angle and goal share a screen with the templates
   they rank and the photo that attaches to them, and the script plan shares
   a screen with the render it approves. Nothing was cut — choosing still
   precedes seeing what the choice ranks, and reading still precedes the
   model call — there are just no steps whose only job was walking to the
   next one. */
/* The fourth step is not a walking step either, which is why it earns its
   place under the rule above: it holds the Demo + CTA editor itself, with
   the finished render already loaded. The flow used to end at the render —
   download it, then go and find the editor as a separate surface that
   started blank and made the founder pick the clip they had just made.
   Now the render's own step is the finish: continue, and the clip is open
   in the editor, ready for the founder's demo and closing message. The
   standalone /demo-cta route stays for re-edits and the founder's own
   footage; inside a flow, the finish is a step, not a detour. */
/* The profile step merged into Audience & template (Dec 24 2026, Kasra's
   order, from his approved mock): the pick is made once and stands across
   videos, so a whole step spent re-confirming it taxed every new video
   for nothing. The pick now stands at the head of the step it gates —
   the tiles at the top, the draft approval under them — and that step
   completes only when an approved profile stands picked AND the angle,
   goal, template and photo are set: the two verdicts the two steps used
   to give in sequence, folded into the one step that remains. */
const LEGACY_STEP_KEYS = { template: "angle", hook: "review", profile: "angle" };
const STEPS = [
  { key: "angle", label: "Audience & template", shortLabel: "Audience", icon: Target },
  { key: "review", label: "Review & submit", shortLabel: "Review", icon: CheckCircle2 },
  { key: "finish", label: "Demo + CTA", shortLabel: "Demo", icon: Smartphone },
];

function humanize(value) {
  return String(value || "").replace(/[-_]/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/**
 * The facts an approval actually judges, as review rows for the profile
 * step's inline approval. The four rows mirror the server's approval gaps
 * (_approval_gaps in the brands router) one for one — description, core
 * features, a use, a linked outcome — so what the founder reads here is
 * exactly what the approve endpoint will refuse or accept on, and a blank
 * row names itself instead of hiding the way a rendered-only-if-present
 * field list would.
 */
function profileApprovalFacts(p) {
  const list = (v) => (Array.isArray(v) ? v.map((x) => String(x || "").trim()).filter(Boolean) : []);
  const uses = [p?.usage_moments, p?.primary_use_cases, p?.problems_solved]
    .map(list)
    .find((items) => items.length > 0) || [];
  const outcomes = (Array.isArray(p?.outcome_statements) ? p.outcome_statements : [])
    .map((o) => (typeof o === "string" ? o : String(o?.outcome || "")).trim())
    .filter(Boolean);
  return [
    { label: "What it does", value: String(p?.brand_description || "").trim() },
    { label: "Core features", value: list(p?.core_features).join(", ") },
    { label: "People use it for", value: uses.join(", ") },
    { label: "Outcomes it promises", value: outcomes.join(", ") },
  ];
}

/**
 * The live count for one spoken line.
 *
 * The browser counts the field as it is typed; the server's own targets and
 * ceiling (project.spoken_check, measured on the saved plan a render
 * validates) say what fits. The old "Script fit details" disclosure reported
 * the saved plan behind a click — the budget belongs beside the words it
 * measures, moving on every keystroke.
 */
function spokenCountNote(text, spec) {
  const chars = String(text || "").trim().length;
  const target = Number(spec?.target) || 0;
  const ceiling = Number(spec?.ceiling) || 0;
  if (ceiling && chars > ceiling) {
    return `${chars} characters \u2014 past the ${ceiling} these seconds can speak.`;
  }
  if (target) {
    return chars > target
      ? `${chars} characters, aiming for about ${target} \u2014 longer is a choice, not a fault.`
      : `${chars} characters, aiming for about ${target}.`;
  }
  return `${chars} characters.`;
}

/** What each progress state means, in words. Used for the pill tooltip and
 *  the aria-label, because both a tick and a dashed border are shape-only. */
const STEP_STATE_COPY = {
  done: "Done",
  todo: "Not started",
  blocked: "Needs something from you",
  locked: "Locked",
};

/**
 * A template id the library no longer carries.
 *
 * The wizard treats an id that names no row as "not a pick" (see
 * effectiveTemplateId): the step stays blocked, the inline notice names the
 * gap, and the red button walks back to it. A 404 carrying this detail from
 * any write path is that same state arriving late — the row vanished between
 * picking and saving — so it must resolve to the same gap, never to banner
 * text no button on the page can fix, and never to a retry that 404s again.
 */
function isTemplateGoneError(err) {
  return (
    err?.response?.status === 404 &&
    String(err?.response?.data?.detail || "").includes("Template not found")
  );
}

// The banner copy for a vanished template. Identical to template-gone-notice
// so the banner and the step agree on what happened and what to do next.
const TEMPLATE_GONE_MESSAGE = "That template is no longer available — pick another below.";

/**
 * Whether each step is satisfied, in the wizard's own terms.
 *
 * Returns one entry per STEPS item in order. `blocked` is not an error state —
 * it is the only step that can be waiting on the founder, and it is
 * distinguished from `todo` because the remedy is different: a todo is
 * downstream of work not yet done, a blocked step is the next thing they must
 * do.
 *
 * Review counts as satisfied once a plan exists. It does NOT require the
 * plan to be marked ready: that is a deliberate final gate the founder sets
 * themselves after reading, and ticking the step for it would claim the
 * workflow is finished when the last read is still ahead of them.
 */
// A plan version whose spoken words are both blank (ADR 0290): the
// row exists — a direction change can leave one behind — but nothing
// is written, so nothing about it may read as done or ready.
function planWordsMissing(project) {
  return (
    Boolean(project?.script_version) &&
    !String(project?.hook_line || "").trim() &&
    !String(project?.script || "").trim()
  );
}

function stepCompletion({ profileId, objective, angleId, templateId, project, missingIdentity, hasEdits, hasFinishedRender, rebuildOwed }) {
  const hasPhoto = missingIdentity.length === 0;
  return STEPS.map((step) => {
    let state = "done";
    // The profile pick stands at the head of this step now, so it folds
    // into the same verdict: angle, goal, template and photo are one step,
    // and the angle is still required (the strategy and the render are
    // built around it), but the step is only done when an approved profile
    // stands picked and the template and its photo are set too. Anything
    // less reports what is still missing.
    if (step.key === "angle") {
      state = profileId && angleId && objective && templateId && hasPhoto ? "done" : "blocked";
    } else if (step.key === "review") {
      // A plan with unsaved edits is not reviewed. The step says so itself, and
      // a tick here would tell the founder they had finished reading a script
      // they had changed and not stored. And the render below needs the photo,
      // so a plan without one leaves this step reporting what is owed.
      if (!project?.script_version) state = "todo";
      // An empty plan is not a reviewed plan (ADR 0290): the version
      // exists but holds no words, so the step stays unwritten until
      // a regeneration lands real words — Ready and Go to render
      // stay off with it.
      else if (planWordsMissing(project)) state = "todo";
      // A plan whose strategy rebuild is owed is not reviewed either:
      // the sticky bar names the rebuild as the one next step, so a
      // tick here would claim the plan stands while it does not.
      else if (hasEdits || rebuildOwed || (templateId && !hasPhoto)) state = "blocked";
    } else if (step.key === "finish") {
      // The finishing step is satisfied by the render itself. The demo and
      // closing message are the founder's optional craft on top of a
      // finished clip — the render panel already says "use it as is, or
      // open it in Demo + CTA" — so the step ticks when there is a finished
      // render for it to open on, and waits as a plain todo until then.
      // Requiring an export here would gate the journey on an edit the
      // product itself calls optional.
      state = hasFinishedRender ? "done" : "todo";
    }
    return { step, state };
  });
}

/* The declared wait and live timer on the bar's Regenerating plan face
   (Kasra's order, Dec 7 2026, given with his photo of the bar
   mid-flight): the face names the wait the busyEta table declares for
   a plan ("in 50s", read from BUSY_ETA_SECONDS.plan — never a second
   copy of the number) and tracks the flight beside it as elapsed
   m:ss. The clock is anchored on the flight's own start
   (planFlightStartedAt, the anchor the plan flight already keeps), so
   stepping away and back resumes it where the wait actually is; it
   counts up and keeps counting past the declared wait — it tracks,
   it never counts down and never holds at a floor. It ticks once a
   second while it stands and its interval dies with the face: when
   the flight lands, the bar's action changes and this leaves with it.

   Dec 14 2026 (Kasra's one-minute order): the declared wait is now
   the pass's cap — the table's plan entry declares the sixty
   seconds the server gives the whole plan+strategy pass — and the
   elapsed reading caps at that same minute. The pass answers by
   its cap with its best settled work, so a face counting past
   1:00 would be timing a wait the server no longer runs; the
   reading holds at the cap for the flight's last moments instead
   of climbing past it the way it did in Kasra's 5:38 screenshot. */
function PlanFlightWait({ startedAt }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const started = Number(startedAt);
  const elapsedMs = Number.isFinite(started) ? now - started : 0;
  const shownMs = Math.min(elapsedMs, BUSY_ETA_SECONDS.plan * 1000);
  return (
    <span data-testid="plan-flight-wait" className="font-normal tabular-nums opacity-80">
      {` in ${BUSY_ETA_SECONDS.plan}s · ${formatBusyElapsed(shownMs)}`}
    </span>
  );
}

export default function CreateVideo() {
  const [params, setSearchParams] = useSearchParams();
  const owner = useAccountOwner();

  // The server's updated_at for each project this wizard has adopted from a
  // server response, so a row that is already current is never re-read or
  // re-adopted. Declared here, above every effect that reads or writes it: a
  // dep array is evaluated during render, and the deep-link load below uses it
  // long before the Review step that first needed it was in view.
  const syncedProjectsRef = useRef({});

  // The step mirrors into ?step= so "the Review step with this draft" is a
  // shareable link, the same mirror History keeps for its filters. State stays
  // the source of truth: the URL is read once here on load and follows state
  // after that, so a ?step= pointing past the founder's progress still lands
  // on a step whose guards say what is missing.
  const [step, setStep] = useState(() => {
    // Retired keys still land somewhere honest: a ?step=template link means
    // the merged angle step now, ?step=hook means the merged review step,
    // and ?step=profile means the angle step the profile pick merged into.
    const raw = params.get("step");
    const key = LEGACY_STEP_KEYS[raw] || raw;
    const at = STEPS.findIndex((s) => s.key === key);
    return at >= 0 ? at : 0;
  });
  useEffect(() => {
    // No write when the URL already says where we are: without this the
    // mount-time write would change params, re-fire the deep-link load below
    // (it depends on the params it reads), and loop the load on every step.
    if (params.get("step") === STEPS[step].key) return;
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.set("step", STEPS[step].key);
        return next;
      },
      { replace: true }
    );
  }, [step, setSearchParams, params]);
  // The step's presentation, not its state: at desktop widths the wizard
  // stands one step at a time, the step in view as its own page (ADR 0141);
  // below lg the canvas stacks every step (ADR 0099). The step machine,
  // the ?step= mirror and every gate read `step` alone, so the two shapes
  // can never disagree about where the founder is — only about how much of
  // the workflow stands around the step in view.
  const desktopPages = useDesktopWidth();
  // The unlock glow (Kasra's order, Nov 28 2026): when a step's
  // body opens in the flow of work — the step changes after the
  // load has settled — its section wears the reveal glow for the
  // animation's length, the same ~900ms indigo pulse HookSnap's
  // cards wear at an unlock, and its body grows open in the
  // reveal wrapper (openedStep below). Both are keyed on the step
  // so autosaves and pick changes never re-fire them, and the
  // primed effect beside the loading state keeps both off the
  // load landing (Nov 30 2026).
  const [glowingStep, setGlowingStep] = useState("");
  // The step whose body currently rides the unlock reveal's grow
  // wrapper, driven by the primed effect beside the loading state
  // below (the prime has to read `loading`, which is declared
  // there): a step that opens in the flow of work grows open; the
  // step the load lands on stands at first paint, unanimated.
  const [openedStep, setOpenedStep] = useState("");
  const [profiles, setProfiles] = useState([]);
  // Inline approval on the merged first step: which draft is mid-approval, and
  // the refusal each draft last earned, keyed by profile id so one app's
  // gaps are never read under another app's name.
  const [approvingProfileId, setApprovingProfileId] = useState(null);
  const [approveErrors, setApproveErrors] = useState({});
  const [facets, setFacets] = useState(null);
  const [templates, setTemplates] = useState([]);
  const [draft, setDraft] = useState(() => createWizardDraft({
    profile: params.get("profile") || "",
    angle: params.get("angle") || "",
    template: params.get("template") || "",
  }));
  const liveDraftRef = useRef(draft);
  const dispatchDraft = useCallback((action) => {
    liveDraftRef.current = wizardDraftReducer(liveDraftRef.current, action);
    setDraft(liveDraftRef.current);
  }, []);
  const { selectedProfileId, angleId, templateId, objective, tone, project, edits, picks } = draft;
  const routeKey = JSON.stringify([params.get("project"), params.get("profile"), selectedProfileId]);
  const sessionRef = useRef({ routeKey, projectId: project?.id });
  if (sessionRef.current.routeKey !== routeKey ||
    (sessionRef.current.projectId && sessionRef.current.projectId !== project?.id)) {
    sessionRef.current = { routeKey, projectId: project?.id };
  } else {
    sessionRef.current.projectId = project?.id;
  }

  const recovery = useWorkspaceRecovery({
    owner, kind: "full-video", recordId: project?.id, revision: project?.edit_revision,
    buffer: edits, confirmed: project || {},
  });
  useEffect(() => {
    if (selectedProfileId) rememberCurrentAppId(selectedProfileId);
  }, [selectedProfileId]);
  const receiveProject = useCallback((fresh) => {
    const current = liveDraftRef.current.project;
    if (!current || !fresh?.id || current.id !== fresh.id || fresh.edit_revision < current.edit_revision) return;
    dispatchDraft({ type: "project-received", project: fresh });
  }, [dispatchDraft]);
  // The newest finished render for this project, and whether the lookup has
  // answered at all. The finishing step opens on this row and its pill ticks
  // from it, so it is resolved at the page level rather than inside the
  // step: a founder who jumps straight to ?step=finish gets the same answer
  // as one who watched the render complete. `undefined` is "not looked up
  // yet", `null` is "looked, and there is none" — the step shows a loading
  // line for the first and the honest missing-render panel for the second,
  // and never confuses the two. The render panel reports completions into
  // the same state as they land, so a render that finishes while the
  // founder sits on Review ticks the finishing step without a reload.
  const [finishedGeneration, setFinishedGeneration] = useState(undefined);
  useEffect(() => {
    setFinishedGeneration(undefined);
    if (!project?.id) return undefined;
    let cancelled = false;
    api
      .getGenerations({
        studio_project_id: project.id,
        status: "completed",
        exclude_segment_role: "demo_cta",
        limit: 1,
      })
      .then((data) => {
        if (cancelled) return;
        setFinishedGeneration((data.generations || [])[0] || null);
      })
      .catch(() => {
        if (!cancelled) setFinishedGeneration(null);
      });
    return () => {
      cancelled = true;
    };
  }, [project?.id]);
  const [loading, setLoading] = useState(true);
  // The reveal prime (Nov 30 2026): the first step the settled load
  // lands on — the URL's step, or the one the draft load advances
  // to — is page load, not an unlock, so it primes this pair
  // without firing either the glow or the body grow; HookSnap's
  // sections settled the same question by arming on interaction.
  // Only a step change after that prime reveals, exactly as the
  // unlock reveal always has in the flow of work.
  const stepPrimedRef = useRef(false);
  useEffect(() => {
    if (loading) return undefined;
    if (!stepPrimedRef.current) {
      stepPrimedRef.current = true;
      return undefined;
    }
    const key = STEPS[step]?.key || "";
    setGlowingStep(key);
    setOpenedStep(key);
    const timer = setTimeout(() => {
      setGlowingStep("");
      setOpenedStep("");
    }, 950);
    return () => clearTimeout(timer);
  }, [step, loading]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  // A plan attempt ran and failed (or draft creation refused). While true,
  // Review shows the retry path instead of the generating spinner: without
  // this the failure state is indistinguishable from an attempt in flight,
  // and nothing re-fires on its own (ADR 0122), so the failure would read
  // as a step still deciding rather than a click that did not land. Cleared
  // whenever a new attempt starts.
  const [planFailed, setPlanFailed] = useState(false);
  // When the in-flight plan pass began (ms epoch), or null when none is
  // running. Kept here, at page level, because the Review section unmounts
  // when the founder steps away mid-generation: the generating button
  // derives its countdown from this start (busyStartedAt), so leaving and
  // returning shows the wait where it actually is instead of a restarted
  // 80s, and the flight itself — latched by planInFlightRef — lands on
  // return exactly as if the founder never left.
  const [planFlightStartedAt, setPlanFlightStartedAt] = useState(null);
  // The strategy panel's action, registered while Review is the step in
  // view so the sticky bar can carry it (ADR 0133). The panel owns the
  // handler and its busy anchor; the bar only renders what it is given.
  const [strategyBarAction, setStrategyBarAction] = useState(null);
  const registerStrategyBarAction = useCallback((action) => {
    setStrategyBarAction(action);
  }, []);
  // The render panel's bar registrations, while Review is the step in
  // view (ADR 0144, scoped by ADR 0147, the ready click re-scoped by
  // ADR 0169): in the ready state the panel registers its own Generate
  // — same words, play icon and invitation — and the bar wears that
  // face while its click only scrolls to the panel (ADR 0169); during
  // a render the panel registers its busy presentation instead,
  // marked `flight`, so the bar narrates the wait. The panel owns the
  // handler, the model and the resolution; the bar only renders what
  // it is given, and decides by the half in view and the render's
  // state which registration — if any — it carries, exactly like the
  // strategy action above.
  const [renderBarAction, setRenderBarAction] = useState(null);
  const registerRenderBarAction = useCallback((action) => {
    setRenderBarAction(action);
  }, []);
  // Confirm-on-arrival: a ?project= link that lands with an intact plan
  // (script_version > 0) says so once, so the founder knows the Review step
  // below is their render's plan and not a blank draft. Dismissible, and
  // re-armed only by a new project link — editing within the wizard never
  // brings it back.
  const [planBannerDismissed, setPlanBannerDismissed] = useState(false);

  // There is no length state and no intent state any more, and that is the
  // whole point of this step's current shape. Duration is computed: a template
  // declares the length its mechanic suits, the project seeds from it, and the
  // render is that long in one pass. `extendIntent` ("hook only" versus "extend
  // into a full video") asked a question about a chain that no longer exists —
  // there is no hook-only render to choose between.
  /* Review's two halves as sub-screens: "Read the plan" then "Render &
     result". One screen in view at a time so the plan's dozen fields stop
     competing with the render below. Not a new step — STEPS, ?step= and the
     pills are untouched — just focus within step two. Both halves stay
     mounted and switch with `hidden`, so nothing unmounts mid-poll and every
     existing query keeps working; this is a focus split, never a new gate. */
  const [reviewTab, setReviewTab] = useState("plan");
  const scriptVersion = Number(project?.script_version) || 0;
  const effectiveReviewTab = scriptVersion ? reviewTab : "plan";
  const [reviewFocus, setReviewFocus] = useState(null);
  useEffect(() => {
    if (step !== 1 || effectiveReviewTab !== "plan" || !reviewFocus) return;
    document.getElementById(reviewFocus)?.focus();
    setReviewFocus(null);
  }, [effectiveReviewTab, reviewFocus, step]);
  // A fresh plan needs reading before it renders: whenever a new version
  // arrives (first generate or a regenerate), land back on
  // the plan half even if the founder was looking at the render.
  useEffect(() => {
    if (scriptVersion) setReviewTab("plan");
  }, [scriptVersion]);
  // (The step-change scroll that stood here is removed, Dec 18
  // 2026: it looked sections up by an element id they never
  // carried — the sections stand under `data-testid`, not `id` —
  // so it never fired in the app's whole life, and the Voice
  // Guide's own auto-scroll in VoiceWayBar.jsx, riding the
  // questions' section mapping, is the scroll that reaches the
  // sections now. The wizard's step navigation keeps its own
  // standing scrolls elsewhere in this page.)
  const profileId = project?.brand_profile_id || selectedProfileId;
  // The saved camera setup, read the way editValue reads it below — the
  // draft edit over the project row. It shapes two displays: the staging
  // line each template card prints (ADR 0224) and the angle list itself,
  // whose outdoor places restate indoors for a fixed camera (ADR 0233).
  const savedCameraSetup = edits.camera_setup !== undefined ? edits.camera_setup : project?.camera_setup ?? "handheld";
  // Whether the standing angle pick is a parked one — seated by
  // the flow itself (a set appearing parks on its first angle,
  // Dec 6 2026) rather than picked by the founder. The park is
  // right for the screen, but the Voice way must not mistake it
  // for an answer: a parked pick leaves the Audience angle
  // question standing for the walk (Dec 13 2026, Kasra's order),
  // and only a pick through handleAnglePick — a tap on a card or
  // the walk's own apply, which lands there too — clears this.
  const angleParkedRef = useRef(false);
  const markAngleParked = useCallback(() => { angleParkedRef.current = true; }, []);
  // The profile pick's own park (Dec 15 2026, Kasra's order):
  // the load seats an app on its own — the first approved
  // profile, when the link names none — so a profile can stand
  // picked before the founder has chosen anything, exactly the
  // angle park's shape above. The park is right for the screen,
  // but the Voice way must not mistake it for an answer either:
  // a parked profile leaves the profile question standing for
  // the walk, and only a pick through selectProfile — a tap on
  // a card or the walk's own apply, which lands there too —
  // clears this. A profile the link names is not parked (the
  // founder's own entry named it), and neither is a resumed
  // draft's stored profile (a pick an earlier session made and
  // stored — the same standing the resumed angle keeps).
  const profileParkedRef = useRef(false);
  // Angle + goals lifecycle (angles/evidence state, click-to-view gates,
  // live billed goals, regenerate handlers) lives in its own hook; the
  // page keeps the draft, picks, step and plan, and clears through the
  // returned setters.
  const {
    angles, setAngles, objectiveEvidence, setObjectiveEvidence, pairEvidence,
    verdictObjectiveEvidence, setVerdictObjectiveEvidence,
    adoptAngles, generatingAngles, angleError, setAngleError,
    anglesRevealed, setAnglesRevealed, revealAngles, anglesSessionFresh,
    cyclingGoals, liveGoals, liveGoalsLoading, liveGoalsError,
    goalsRevealed, setGoalsRevealed, revealGoals, angleRegenNotice,
    clearAngleRegenNotice, angleRegenConfirm, confirmAngleRegen,
    cancelAngleRegen,
    handleGenerateAngles, handleRegenerateAngles,
    handleGenerateGoals, handleRegenerateGoals,
  } = useWizardAngleStep({ profileId, angleId, objective, project, dispatchDraft, cameraSetup: savedCameraSetup, onAngleParked: markAngleParked });

  const {
    recommendations, sharedFit, recError, recKey, recRequestKey, clearRecommendations,
    runTailoring, tailoring, tailorError,
    tailoredReady, recommendationsVisible, visibleRecommendations,
  } = useWizardTemplates({
    profileId, angleId, objective,
    // The approved spoken words shape each card's display when a plan
    // already exists, so cards never promise words nobody speaks (ADR 0108).
    hookLine: project?.hook_line || "",
    middle: project?.script || project?.spoken_middle || "",
    cameraSetup: savedCameraSetup,
  });
  // The regen receipt lives on the angle step alone (ADR 0198): leaving
  // that step consumes it. Only the transition AWAY counts — a receipt
  // set by a regen run from Review's gate must survive until the founder
  // next visits the angle step and leaves it again.
  const angleStepIndex = STEPS.findIndex((s) => s.key === "angle");
  const prevStepRef = useRef(step);
  useEffect(() => {
    const prev = prevStepRef.current;
    prevStepRef.current = step;
    if (prev === angleStepIndex && step !== angleStepIndex) {
      clearAngleRegenNotice();
    }
  }, [step, angleStepIndex, clearAngleRegenNotice]);
  // The shared limits the templates header may read: every shared limit
  // except the character-reference need. That one line repeats what the
  // step already handles — each card states the character's look comes
  // from the uploaded photo, the photo section below owns attaching it,
  // and generation is blocked until it is attached — so the header drops
  // it and keeps the limits that still ask the founder for something.
  const headerLimitations = sharedFit.limitations.filter(
    (limitation) => !isCharacterReferenceNeed(limitation)
  );
  const comparisonText = templateComparison(visibleRecommendations.slice(0, 3));
  // The reveal state survives for the Review recovery copies only: the
  // angle step itself renders its lists on open now (Part 3), but Review's
  // pickers stay gated, so what counts as "viewed" there is still tracked —
  // and switching apps re-arms it, so a set viewed for one app never counts
  // as viewed for another app's recovery panel.
  const angle = angles.find((a) => a.id === angleId) || null;
  const showGoals = goalsRevealed || Boolean(objective);
  // The reveal lasts for the visit, not the mount. Entering the angle step
  // without a resolved pick re-arms both gates, so a list viewed earlier
  // never counts as viewed for a founder who navigated away and back
  // unpicked when Review later asks. A resolved angle still bypasses the
  // angle gate — a reopened draft shows its own angle, never an empty
  // gate — while a dangling pick re-gates like any other visit with
  // nothing to show. The goal gate follows the same rule: a resolved
  // objective bypasses it, otherwise the step re-arms it.
  useEffect(() => {
    if (STEPS[step]?.key === "angle" && !angle) setAnglesRevealed(false);
    if (STEPS[step]?.key === "angle" && !objective) setGoalsRevealed(false);
    // angle is an object derived from angles[]: depending on it re-arms the
    // gates on every angles refresh (e.g. shuffle), collapsing a revealed
    // list to the CTA. Depend on the resolved id instead; a dangling pick
    // (id set, row gone) still reads as no angle.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, angle?.id, objective]);
  // The detail card prefers the full library, but a failed library fetch must
  // not blank a chosen template the recommendation rows already carry.
  const template = templates.find((t) => t.id === templateId)
    || recommendations.map((r) => r?.template).find((t) => t?.id === templateId) || null;
  const objectiveOptions = facets?.objectives || [];
  const recommendedObjectives = angle
    ? facets?.angle_goal_recommendations?.[angle.kind] || []
    : [];
  const objectiveOutcomes = facets?.objective_outcomes || {};
  const objectiveFitReasons = angle
    ? facets?.angle_goal_fit_reasons?.[angle.kind] || {}
    : {};
  // Live goals replace the persisted facet order only after the founder's
  // Generate click: the angle step opens on the facet list itself, and the
  // click swaps in the live three with their fit scores.

  // The deep-link inputs as plain strings, so the load below depends on what
  // it reads rather than on the params object: the ?step= mirror rewriting
  // the URL must not re-fire this (it would re-pick the profile and drag the
  // founder back to the first step mid-flow).
  const projectParam = params.get("project") || "";
  useTourEligibility("create", !loading && !projectParam && !project && step === 0 && !profileId);
  const profileParam = params.get("profile") || "";
  useEffect(() => {
    setPlanBannerDismissed(false);
  }, [projectParam]);

  // Goal options come from the template facets, not the angle: a failure
  // here empties a required picker with no reason, so it names itself and
  // retries on its own button instead of borrowing the plan error.
  const [facetsError, setFacetsError] = useState(null);
  const loadFacets = useCallback(() => {
    setFacetsError(null);
    api.getTemplateFacets()
      .then((f) => setFacets(f))
      .catch((err) => {
        setFacets(null);
        setFacetsError(getErrorMessage(err));
      });
  }, []);
  useEffect(() => {
    loadFacets();
  }, [loadFacets]);
  const profileAnglesRequest = useRef(0);
  useEffect(() => {
    let cancelled = false;
    // The deep link's project read names its project outright, so it
    // fires beside the profile list instead of queueing behind it
    // (Nov 30 2026); only the validation below waits for both. The
    // angles read still waits for the project — it reads the draft's
    // profile and camera setup. The guard catch keeps a project
    // failure from surfacing as an unhandled rejection when the list
    // read is the one that fails first; the await below still
    // reports a project failure exactly as the sequential load did.
    const requestedProjectId = projectParam;
    const draftPromise = requestedProjectId ? api.getStudioProject(requestedProjectId) : null;
    if (draftPromise) draftPromise.catch(() => {});
    api
      .getAppProfiles()
      .then(async (data) => {
        const list = data.profiles || [];
        if (cancelled) return;
        setProfiles(list);
        // Only approved profiles may enter the studio. The `?profile=` deep
        // link is a different path: it preselects a specific app and is
        // handled further down. Both must agree on what counts as approved, so
        // both go through the same partition rather than repeating the filter.
        const approved = partitionProfiles(list).approved;
        if (requestedProjectId) {
          try {
            const draft = await draftPromise;
            const draftProfile = approved.find((p) => p.id === draft.brand_profile_id);
            if (!draftProfile) {
              throw new Error("That draft project is unavailable or its App Profile is not approved.");
            }
            const angleData = await api
              .getContentAngles(draftProfile.id, draft.camera_setup || "")
              .catch((err) => {
                // The deep link still lands: the gate offers Generate, and the
                // error says why the list is empty.
                if (!cancelled) setAngleError(getErrorMessage(err));
                return { angles: [] };
              });
            if (cancelled) return;
            dispatchDraft({ type: "draft-resumed", project: draft });
            // This row came from the server, so it is already current: recording
            // it means the Review re-read has nothing to reconcile and does not
            // fire. Without that, every deep link issued a second identical
            // request whose late resolution updated state after the check (or
            // the founder) had moved on.
            syncedProjectsRef.current[draft.id] = draft.updated_at || "";
            adoptAngles(angleData);
            clearRecommendations();
            // A duplicate always arrives with its plan intact, so it opens on
            // Review; an unplanned draft still needs a photo before a plan can
            // be written. Both indices are looked up by KEY rather than written
            // as numbers: the wizard was seven steps and is now five, and a
            // hardcoded index is exactly what silently sent a deep link past
            // the end of the wizard.
            // A ?step= link names the step explicitly, so it survives this
            // load the way it survives the profiles load below (ADR 0376):
            // the auto-landing above is only for links that name no step.
            // A step named past the draft's progress lands anyway, and its
            // own guards say what is missing.
            if (!params.get("step")) {
              setStep(
                draft.script_version > 0
                  ? STEPS.findIndex((s) => s.key === "review")
                  : STEPS.findIndex((s) => s.key === "angle")
              );
            }
          } catch (err) {
            if (cancelled) return;
            setError(getErrorMessage(err));
          }
          return;
        }
        const preselected = profileParam;
        const named = approved.find((p) => p.id === preselected) || null;
        const chosen = named || activeAppFrom(approved);
        if (chosen) {
          // A profile the link names stands as named; the
          // fallback's first approved profile is the flow
          // seating an app on its own, so it parks (see
          // profileParkedRef above).
          profileParkedRef.current = !named;
          // The pick must live in state: profileId drives recommendations,
          // canGenerate, and draft creation, and selectProfile is the only
          // other writer. Reading it from URL params alone left it empty.
          dispatchDraft({ type: "profile-loaded", id: chosen.id });
          // A ?step= link names the step explicitly; only land on the
          // merged angle step when none was asked for, so the link survives
          // the profiles load instead of being overridden by it.
          if (!params.get("step")) setStep(STEPS.findIndex((s) => s.key === "angle"));
          const request = ++profileAnglesRequest.current;
          api.getContentAngles(chosen.id).then((d) => {
            if (cancelled || request !== profileAnglesRequest.current) return;
            adoptAngles(d);
            // A set appearing with no pick standing parks on its
            // first angle (Dec 6 2026, Kasra's order): the pick is
            // real — the same stored selection every later step
            // reads — so the cards read as selectable from the
            // first moment. A pick the link itself names stands
            // untouched, even one this set no longer carries: the
            // dangling pick shows the list unpicked and a click
            // recovers, as it always has. (angleId here is the
            // draft's seeded value: this load runs once, on mount.)
            const loaded = d?.angles || [];
            if (!angleId && loaded.length > 0) {
              angleParkedRef.current = true;
              dispatchDraft({ type: "angle-selected", id: loaded[0].id });
            }
          }).catch((err) => {
            if (!cancelled && request === profileAnglesRequest.current) {
              setAngles([]);
              setObjectiveEvidence({});
              setVerdictObjectiveEvidence({});
              setAngleError(getErrorMessage(err));
            }
          });
        }
      })
      .catch((err) => {
        if (!cancelled) setError(getErrorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
      profileAnglesRequest.current += 1;
    };
    // projectParam / profileParam only: a ?step= mirror write changes the
    // params object but neither input this load reads.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectParam, profileParam]);

  // The library answers once per mount. Until it has, a templateId names
  // nothing verifiable: the eager draft sync below must wait for it rather
  // than send an id the lists have not confirmed (see effectiveTemplateId).
  const [templatesLoaded, setTemplatesLoaded] = useState(false);
  useEffect(() => {
    api
      .getTemplates()
      .then((d) => {
        setTemplates((d.templates || []).filter((t) => t.is_usable));
        setTemplatesLoaded(true);
      })
      .catch(() => {
        setTemplates([]);
        setTemplatesLoaded(true);
      });
  }, []);

  // Set once the founder picks a template themselves, and never cleared.
  //
  // This is what makes the default selection safe. The recommender reorders on
  // this app's own recorded feedback (feedback.template_feedback_adjustment
  // shifts a score by up to 4 points either way), so its top pick is
  // meaningful — and reordering it on every reload meant a founder's deliberate
  // choice could be silently replaced by whatever ranked first that time, which
  // discarded the adjustment the click was overriding.
  const templateChosenByHand = useRef(false);
  const reduceMotion = useReducedMotionPreference();
  const scrollToSubstep = useCallback((id) => {
    document
      .getElementById(id)
      ?.scrollIntoView?.({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
  }, [reduceMotion]);
  // Auto-scroll to the section a pick just unlocked, in the order the
  // Audience & template screen finishes: angle unlocks the video goals,
  // a finished tailoring run unlocks the templates, and a hand-picked
  // template unlocks the presenter photo. Each effect only fires on a
  // change, never on mount or a reload with a pick already in the draft,
  // and only while this step is in view — the step-change scroll above
  // already brings the founder to the top of this screen.
  const prevAngleIdRef = useRef(angleId);
  useEffect(() => {
    const prevAngleId = prevAngleIdRef.current;
    prevAngleIdRef.current = angleId;
    if (!angleId || angleId === prevAngleId) return;
    if (step !== 0) return;
    requestAnimationFrame(() => scrollToSubstep("substep-goal"));
  }, [angleId, step, scrollToSubstep]);
  const prevRecommendationsVisibleRef = useRef(false);
  useEffect(() => {
    const wasVisible = prevRecommendationsVisibleRef.current;
    const visible = recommendationsVisible && visibleRecommendations.length > 0;
    prevRecommendationsVisibleRef.current = visible;
    if (!visible || wasVisible) return;
    if (step !== 0) return;
    requestAnimationFrame(() => scrollToSubstep("substep-template"));
  }, [recommendationsVisible, visibleRecommendations, step, scrollToSubstep]);
  // Set only by a hand pick below, and consumed by the effect that follows,
  // so the automatic preselect of the top template never jumps past the
  // template cards to the photo section the founder has not chosen yet.
  const handPickedTemplateRef = useRef(false);
  const prevTemplateIdRef = useRef(templateId);
  useEffect(() => {
    const prevTemplateId = prevTemplateIdRef.current;
    prevTemplateIdRef.current = templateId;
    if (!templateId || templateId === prevTemplateId) return;
    if (!handPickedTemplateRef.current) return;
    handPickedTemplateRef.current = false;
    if (step !== 0) return;
    requestAnimationFrame(() => scrollToSubstep(TEMPLATE_PHOTO_ID));
  }, [templateId, step, scrollToSubstep]);






  // Preselect the top pick only once its key is displayable. Deliberately not
  // "on every reload": a reload must never move a selection the founder made,
  // so the only conditions are that nothing is selected and nothing has ever
  // been hand-picked.
  useEffect(() => {
    if (!recommendationsVisible) return;
    if (templateId || templateChosenByHand.current) return;
    if (visibleRecommendations.length === 0) return;
    dispatchDraft({ type: "template-selected", id: visibleRecommendations[0].template.id });
  }, [visibleRecommendations, recommendationsVisible, templateId, dispatchDraft]);

  // Implicit behavior: what was shown but not picked. Adoption and
  // abandonment are recorded server-side — the plan, strategy and submit
  // seams know exactly what moved forward and what was dropped without
  // proceeding — but only the UI knows what else was on screen when a
  // choice was made. Each shown-but-not-picked item is a soft negative; the
  // server dedupes it to one row per item per project, so a re-rendered
  // list does not spam the loop. Programmatic sets (presets, resets,
  // profile switches) bypass these wrappers and record nothing.
  const behaviorRefs = () => ({
    brand_profile_id: profileId || "",
    studio_project_id: project?.id || "",
  });
  const handleAnglePick = (id) => {
    // A pick through here — the founder's tap, or the Voice way's
    // apply, which lands through this same handler — is a real
    // answer: the standing pick is no longer a parked one.
    angleParkedRef.current = false;
    // Picking a NEW angle answers the regen receipt (ADR 0198): its news
    // was that a new angle needed picking and the strategy rebuilding,
    // and the pick is the founder acting on it — the receipt does not
    // linger. Re-clicking the already-picked angle is not a new pick
    // (a regen parks the pick on the fresh set's first row itself), so
    // the receipt survives that click and is read first.
    if (id && id !== angleId) clearAngleRegenNotice();
    if (id && id !== angleId && Array.isArray(angles)) {
      const refs = behaviorRefs();
      angles.forEach((a) => {
        if (!a || !a.id || a.id === id) return;
        recordBehavior("generated", "goal", {
          ...refs,
          detail: `angle_id=${a.id};kind=${(a.kind || "").trim()}`,
        });
      });
    }
    dispatchDraft({ type: "angle-selected", id });
  };
  const handleGoalPick = (value) => {
    if (value && value !== objective) {
      // The three the picker actually shows (ADR 0131): ranked suggestions
      // first, then the facet list — the same order AngleGoalPicker renders.
      const knownGoals = Array.isArray(objectiveOptions) ? objectiveOptions : [];
      const suggestions = Array.isArray(angle?.goal_suggestions) ? angle.goal_suggestions : [];
      const ordered = suggestions.length > 0
        ? suggestions.filter((goal) => knownGoals.includes(goal))
        : (recommendedObjectives || []).filter((goal) => knownGoals.includes(goal));
      const featured = [...new Set([...ordered, ...knownGoals])].slice(0, 3);
      const refs = behaviorRefs();
      const kind = (angle?.kind || "").trim();
      featured.forEach((goal) => {
        if (!goal || goal === value) return;
        recordBehavior("generated", "goal", {
          ...refs,
          detail: `objective=${goal};kind=${kind}`,
        });
      });
    }
    dispatchDraft({ type: "goal-selected", value });
  };
  const handleTemplatePick = (id) => {
    if (id && id !== templateId && Array.isArray(visibleRecommendations)) {
      const refs = behaviorRefs();
      visibleRecommendations.forEach((r) => {
        const tid = r?.template?.id;
        if (!tid || tid === id) return;
        recordBehavior("generated", "template", { ...refs, template_id: tid });
      });
    }
    // Latched, so a later reload cannot move this pick.
    templateChosenByHand.current = true;
    handPickedTemplateRef.current = true;
    dispatchDraft({ type: "template-selected", id });
  };

  const selectProfile = async (id) => {
    if (!await flushReviewEdits()) return;
    // A pick through here — the founder's tap, or the Voice
    // way's apply, which lands through this same handler — is
    // a real answer: the standing profile is no longer a
    // parked one.
    const request = ++profileAnglesRequest.current;
    profileParkedRef.current = false;
    dispatchDraft({ type: "profile-selected", id });
    setAngles([]);
    setObjectiveEvidence({});
    setVerdictObjectiveEvidence({});
    setAngleError(null);
    clearRecommendations();
    // A deliberate template choice is per app, not per session.
    templateChosenByHand.current = false;
    try {
      const data = await api.getContentAngles(id);
      if (request !== profileAnglesRequest.current) return;
      adoptAngles(data);
      // The switch just reset the draft, so this app's set appears
      // with no pick standing: it parks on its first angle, the
      // same rule the first load keeps (Dec 6 2026, Kasra's order).
      const loaded = data?.angles || [];
      if (loaded.length > 0) {
        angleParkedRef.current = true;
        dispatchDraft({ type: "angle-selected", id: loaded[0].id });
      }
    } catch (err) {
      if (request !== profileAnglesRequest.current) return;
      setAngles([]);
      setObjectiveEvidence({});
      setVerdictObjectiveEvidence({});
      setAngleError(getErrorMessage(err));
    }
    setStep(STEPS.findIndex((s) => s.key === "angle"));
  };

  /* Approve a draft profile where the flow starts, instead of sending the
     founder to the App Profile page and back. The approval itself is
     untouched — the same endpoint App Profile's own button calls, with the
     same gaps refusal and the same angles generated on the server — only
     its location moved: the facts are reviewed on this step (the panel
     below renders exactly what approval judges), and approving picks the
     profile and unlocks the rest of this step, so a first-run founder
     goes from draft to choosing an angle without leaving the flow. A
     refusal stays on the step and names the gaps beside the profile that
     earned them; filling
     them is still an edit, and editing still lives on App Profile. */
  const handleInlineApprove = async (profile) => {
    if (approvingProfileId) return;
    setApprovingProfileId(profile.id);
    setApproveErrors((prev) => ({ ...prev, [profile.id]: null }));
    try {
      const approved = await api.approveAppProfile(profile.id, true, profile.edit_revision);
      setProfiles((list) =>
        list.map((p) => (p.id === approved.id ? { ...p, ...approved } : p))
      );
      await selectProfile(approved.id);
    } catch (err) {
      setApproveErrors((prev) => ({ ...prev, [profile.id]: getErrorMessage(err) }));
    } finally {
      setApprovingProfileId(null);
    }
  };

  const createProject = async (overrides = {}) => {
    const session = sessionRef.current;
    setBusy(true);
    setError(null);
    try {
      // Neither duration_seconds nor extend_intent is sent, on either path.
      //
      // The length is the template's: create_studio_project reads
      // `default_duration` off the template the founder just picked and seeds
      // the project from it, so sending a number here could only be a stale
      // copy of a decision the founder is not making. The two columns this used
      // to write are still in the SQLite schema and are still accepted on the
      // request model, so an old payload would be accepted and silently
      // discarded — which is exactly the kind of write that looks like it did
      // something and did nothing.
      const created = project?.id
        ? await api.updateStudioProject(project.id, {
            content_angle_id: angleId || "",
            template_id: template?.id || "",
            objective,
            tone,
            ...overrides,
          }, project.edit_revision)
        : await api.createStudioProject({
            brand_profile_id: profileId,
            content_angle_id: angleId || "",
            template_id: template?.id || "",
            objective,
            tone,
          });
      if (sessionRef.current !== session) return null;
      dispatchDraft({ type: "project-received", project: created });
      return created;
    } catch (err) {
      if (sessionRef.current !== session) return null;
      if (isTemplateGoneError(err)) {
        // The pick names a row the server no longer has: drop it so every
        // gate, pill and sync reads the same "no template" state the library
        // already shows, and latch the choice so the preselect below does not
        // resurrect the disproven pick on the next render. The caller turns
        // the outcome into the gap panel.
        templateGoneRef.current = true;
        templateChosenByHand.current = true;
        dispatchDraft({ type: "template-selected", id: "" });
        setError(TEMPLATE_GONE_MESSAGE);
        return null;
      }
      setError(getErrorMessage(err));
      return null;
    } finally {
      setBusy(false);
    }
  };

  /**
   * Make sure a draft exists without the founder having to ask.
   *
   * The render step writes to a studio project, and the plan is meant to be
   * validated BEFORE anything is rendered. Previously the project was only   * created by the plan step, which forced the Assets step to carry a manual
   * "Create draft" button purely to get out of the way.
   *
   * So: as soon as an App Profile and a hook template are both chosen, the
   * draft is created or updated in the background. A draft calls no model —
   * only a marked-ready generation renders — so doing this eagerly costs
   * nothing. Returns the project, or null when it cannot be created.
   */
  const ensureProject = useCallback(async () => {
    const session = sessionRef.current;
    // The resolved row, never the raw string: an id the lists cannot confirm
    // (a stale ?template= link, a draft adopted from a deleted row) must not
    // reach the server — see effectiveTemplateId and the smoke check that pins
    // it. Without a resolved row there is nothing verifiable to sync.
    const resolvedTemplateId = template?.id || "";
    if (!profileId || !resolvedTemplateId) return null;
    try {
      if (project?.id) {
        // Keep the draft's selections in step with the wizard without
        // disturbing a plan that already exists.
        if (
          project.template_id === resolvedTemplateId &&
          // Both sides normalize to "": the writes below send angleId || "",
          // so comparing against (angleId || null) never matched an empty
          // angle and every call fell through to a wasted update write -- which
          // the eager-create effect above turned into an infinite
          // update -> setProject -> re-fire loop.
          (project.content_angle_id || "") === (angleId || "") &&
          project.objective === (objective || "")
        ) {
          return project;
        }
        // duration_seconds is deliberately NOT sent here, and neither is
        // anything else that would move the length. The project already carries
        // the length it was seeded with, and once a plan exists the server
        // refuses a change to it outright — the beats in the shot timeline were
        // clamped to that number, so a separate write could only produce a
        // timeline that no longer adds up.
        const updated = await api.updateStudioProject(project.id, {
          content_angle_id: angleId || "",
          template_id: resolvedTemplateId || "",
          objective,
          tone,
        }, project.edit_revision);
        if (sessionRef.current !== session) return null;
        dispatchDraft({ type: "project-received", project: updated });
        return updated;
      }
      const created = await api.createStudioProject({
        brand_profile_id: profileId,
        content_angle_id: angleId || "",
        template_id: templateId || "",
        objective,
        tone,
      });
      if (sessionRef.current !== session) return null;
      dispatchDraft({ type: "project-received", project: created });
      return created;
    } catch (err) {
      if (sessionRef.current !== session) return null;
      // A failure here is not fatal: the plan step still creates the draft and
      // surfaces the error properly. Swallowing it here would just show an
      // empty render step with no explanation. A vanished template stays
      // silent here for the same reason — the plan step translates it into
      // the gap — and the stale pick is dropped so nothing re-sends it.
      if (isTemplateGoneError(err)) {
        templateChosenByHand.current = true;
        dispatchDraft({ type: "template-selected", id: "" });
        setError(null);
        return null;
      }
      setError(getErrorMessage(err));
      return null;
    }
  }, [profileId, templateId, template, angleId, objective, tone, project, dispatchDraft]);

  // Wire up the eager creation the ensureProject docstring promises: as soon
  // as a profile and template are both chosen, the draft is created (or kept
  // in step) in the background. Without this the render step shows "Create the
  // draft" instead of the Generate button whenever a founder reaches it by the
  // step pills rather than through the Review step, which is exactly when the
  // button "sometimes" vanishes. A ref guards against concurrent calls because
  // ensureProject is async and the effect re-fires on every project write.
  const ensureProjectInFlight = useRef(false);
  const lastSyncedKey = useRef("");
  useEffect(() => {
    if (!profileId || !templateId || ensureProjectInFlight.current) return;
    // The pick is not verified until the library has answered. Syncing an id
    // the lists have not confirmed is exactly how a stale ?template= link or
    // a draft adopted from a deleted row 404ed "Template not found" into the
    // page banner above a step the pills called done. An unverified id waits
    // here; a disproven one never syncs, and the choosing step owns telling
    // the founder (see template-gone-notice).
    if (!templatesLoaded || !template) return;
    // One sync per selection-set. Without this, any server echo that differs
    // from what was sent (a dropped angle, a normalized field, or a stub that
    // answers a create with a canned project) would ping-pong
    // update -> setProject -> re-fire forever, because this effect re-runs on
    // every project write. The manual buttons bypass the guard and call
    // ensureProject directly.
    const key = `${profileId}:${templateId}:${angleId || ""}:${objective || ""}`;
    if (lastSyncedKey.current === key) return;
    lastSyncedKey.current = key;
    ensureProjectInFlight.current = true;
    ensureProject().finally(() => {
      ensureProjectInFlight.current = false;
    });
  }, [profileId, templateId, angleId, objective, template, templatesLoaded, ensureProject]);

  /* The shell remembers the draft the founder is inside; the sidebar reads it
     and offers one line back into it, so three steps deep stops looking like a
     cold start. Only a real project is written: a wizard with no project has
     nothing to continue, and a link into one would look like a destination and
     open as an empty step. */
  const draftAppName = profiles.find((p) => p.id === profileId)?.brand_name || "";
  useEffect(() => {
    if (!project?.id) return;
    rememberDraft({
      projectId: project.id,
      appName: draftAppName || project.brand_name || "",
      step: STEPS[step].key,
    });
  }, [project?.id, project?.brand_name, draftAppName, step]);

  const handleGeneratePlan = async () => {
    const session = sessionRef.current;
    if (!angle || !objective) {
      setError("Choose an audience angle and a video goal before generating the plan.");
      setPlanFailed(true);
      return;
    }
    // Single flight. Concurrent triggers — a double-tapped Regenerate
    // racing a manual one — must not stack minute-long model
    // calls: each holds `busy`, so stacked flights read as a frozen page
    // with every control disabled. A call already in flight owns the
    // outcome; the extra tap is dropped. The buttons it could come from are
    // `busy`-disabled anyway, so this only ever bites on same-tick races.
    if (planInFlightRef.current) return;
    planInFlightRef.current = true;
    // The wait starts at the click, not at the model call: the draft write
    // below is part of what the founder sits through, and the countdown
    // the generating button shows covers the whole of it.
    setPlanFlightStartedAt(Date.now());
    const ready = await createProject();
    if (!ready) {
      // createProject already reported the error above. A vanished template is
      // a gap, not a failure: Review names the missing pick instead of
      // offering a retry that would 404 again.
      const gone = templateGoneRef.current;
      templateGoneRef.current = false;
      planInFlightRef.current = false;
      setPlanFlightStartedAt(null);
      setPlanFailed(!gone);
      return;
    }
    setPlanFailed(false);
    setBusy(true);
    setError(null);
    // Adopting a landed plan, shared by the answer's own arrival
    // and the lost-answer recovery in the catch below: the two
    // paths must land the founder in exactly the same place, so
    // the tail stands once, here — defined before the flight so
    // the catch can take it too.
    const adoptPlan = async (updated) => {
      if (sessionRef.current !== session) return;
      // A freshly generated plan is exactly the text the founder is about to
      // read on Review, so the project is marked ready as part of generating
      // it. There is no manual mark-ready control anywhere: a click that could
      // only confirm what the studio already knew was a button with no meaning,
      // and its absence was read as the render button being broken. The server
      // re-checks readiness on this call and refuses when a requirement is
      // missing, so the gate is unchanged -- it just happens without
      // the founder having to say "I saw it".
      //
      // A refusal is kept as the plan's own state rather than surfaced as a
      // thrown error, because the plan landed and is readable; the render
      // button then states the real reason (a missing
      // photograph) instead of the screen looking broken.
      let settled = updated;
      let readyError = null;
      try {
        settled = await api.markProjectReady(updated.id, updated.edit_revision);
      } catch (err) {
        // The plan landed and is readable, so this is not a failure of the step.
        // The render button below names the real reason (a photograph
        // still owed); swallowing this without comment is what made
        // a refused project look broken rather than gated.
        settled = updated;
        readyError = err;
      }
      // Record what the server now holds, so the Review re-read knows this state is
      // already current and cannot resolve an older row over it. Taken from
      // `settled`, not `updated`: marking ready is itself a write, so its row is
      // the fresher of the two.
      if (sessionRef.current !== session) return;
      if (settled?.id) {
        syncedProjectsRef.current[settled.id] = settled.updated_at || "";
      }
      // A refusal is stated rather than swallowed, so a founder who lands on a
      // disabled render button can read why instead of assuming the app broke.
      setError(readyError ? getErrorMessage(readyError) : null);
      dispatchDraft({ type: "plan-accepted", project: settled });
      // Straight to the top of Review & submit, where the fresh plan reads: the
      // plan is the thing to read first, and the render section below it is the
      // first one that calls the model. Looked up by key, not written as a
      // number — a hardcoded index is exactly what silently sent this jump past
      // the end of the wizard when the steps merged.
      setStep(STEPS.findIndex((s) => s.key === "review"));
    };
    try {
      // Switching template after a plan already exists is a rejection of the
      // template the first plan was built from. Recorded here rather than at
      // selection time, because selecting a template is a normal part of the
      // flow and only the replacement is a signal.
      if (ready.script_version > 0 && ready.template_id && ready.template_id !== templateId) {
        recordSignal("template_rejected", "template_changed", {
          brand_profile_id: profileId,
          studio_project_id: ready.id,
          template_id: ready.template_id,
        });
      }
      // One pass, one wait: the server writes the plan and builds the
      // strategy from it before answering, so the project that lands here
      // already carries both. The two-stage shape this replaces made the
      // founder wait for the plan, then wait again while the strategy panel
      // auto-built — two waits and two failure surfaces for a pair where
      // the second is a function of the first. The strategy panel's own
      // build stays as the recovery path for a project that reaches ready
      // without a strategy (a strategy-stage failure retried from the
      // panel, or a draft from before the pass existed).
      const updated = await api.generatePlanAndStrategy(ready.id, {
        objective, tone, expected_revision: ready.edit_revision,
      });
      await adoptPlan(updated);
    } catch (err) {
      if (sessionRef.current !== session) return;
      if (isTemplateGoneError(err)) {
        // The row vanished between picking and saving: same resolution as a
        // gone id at pick time — drop the pick, name the gap, no retry. The
        // latch keeps the preselect from re-picking the disproven row.
        templateChosenByHand.current = true;
        dispatchDraft({ type: "template-selected", id: "" });
        setError(TEMPLATE_GONE_MESSAGE);
        setPlanFailed(false);
      } else if (!err?.response?.data?.detail) {
        // A failure with no server words in it — the browser gave
        // up waiting, the connection dropped, the edge answered
        // in the app's place — may be a plan that LANDED: the
        // pass writes the plan (bumping the row's script version)
        // before it builds the strategy, and both before it
        // answers, so the row is re-read before the failure is
        // believed. A version past the click's row is the
        // finished plan arriving by the side door; it is adopted
        // through the same tail the answer takes (a strategy
        // that never landed is the strategy panel's own standing
        // recovery, exactly as after a strategy-stage refusal).
        // A failure the server DID answer with its own detail is
        // a stage's honest refusal and skips this read entirely.
        let landed = null;
        try {
          const fresh = await api.getStudioProject(ready.id);
          if (Number(fresh?.script_version || 0) > Number(ready.script_version || 0)) {
            landed = fresh;
          }
        } catch {
          /* the re-read failed too; the original error stands */
        }
        if (sessionRef.current !== session) return;
        if (landed) {
          await adoptPlan(landed);
        } else {
          setError(getErrorMessage(err));
          setPlanFailed(true);
        }
      } else {
        setError(getErrorMessage(err));
        setPlanFailed(true);
      }
    } finally {
      planInFlightRef.current = false;
      setPlanFlightStartedAt(null);
      setBusy(false);
    }
  };

  /* Takes the founder to the photo upload, wherever they currently are.
     It lives on the angle & template step now, so this both jumps to that
     step and scrolls to the field — otherwise "Add your photo" would land
     them on a step with nothing obviously about photographs in view. */
  /* Thumbs-up on the review loop used to walk to the render step; the render
     panel lives on this step now, so approval scrolls to the submit panel
     instead. Same destination, no step change. */
  const scrollToSubmit = () => {
    requestAnimationFrame(() => {
      // Optional call, not just optional element: environments without a
      // scrolling view (tests, previews) expose no scrollIntoView, and a
      // reducing jump must never throw there. Same convention as History.
      document
        .getElementById("review-submit")
        ?.scrollIntoView?.({ behavior: "smooth", block: "center" });
    });
  };
  const openSuggestedEdit = () => {
    const target = project?.quality_report?.pre_render_note?.target;
    const fieldId = target === "hook_line" ? "review-hook_line"
      : target === "script" ? "review-script"
      : target === "demo_brief" ? "review-demo-brief" : null;
    if (!fieldId) return;
    setReviewFocus(fieldId);
    setReviewTab("plan");
  };
  // Autosave mirrors the Demo + CTA editor's draft rhythm (save shortly
  // after every change), but through the server path, not browser storage:
  // Review edits are plan text the render speaks, so only a real save counts.
  // Silent saves never touch `busy` — disabling the step on every debounced
  // keystroke would interrupt the typing they follow — and the manual Save
  // button stays for an immediate, explicit save.
  // The branded plan-regeneration confirmation (ADR 0212): while the
  // discard waits on the founder's answer, this holds what the dialog
  // says — whether unsaved edits are on the plan, and the plan's
  // version — and the ref holds the waiting click's resolver. Opening
  // the dialog generates nothing; cancelling, closing or unmounting
  // resolves the wait as a refusal, and a second click while the
  // dialog is open is dropped rather than stacking a second wait.
  const [planConfirm, setPlanConfirm] = useState(null);
  const planConfirmResolveRef = useRef(null);
  const settlePlanConfirm = (answer) => {
    const resolve = planConfirmResolveRef.current;
    planConfirmResolveRef.current = null;
    setPlanConfirm(null);
    resolve?.(answer);
  };
  useEffect(() => () => {
    planConfirmResolveRef.current?.(false);
    planConfirmResolveRef.current = null;
  }, []);

  const confirmRegeneratePlan = async () => {
    if (planConfirmResolveRef.current) return;
    const confirmed = await new Promise((resolve) => {
      planConfirmResolveRef.current = resolve;
      setPlanConfirm({
        hasEdits,
        version: project?.script_version || 0,
      });
    });
    if (!confirmed) return;
    handleGeneratePlan();
  };

  const [autosaving, setAutosaving] = useState(false);
  const [saveStatus, setSaveStatus] = useState("");
  const writeEdits = async ({ silent = false } = {}) => {
    const { project, edits } = liveDraftRef.current;
    if (!project) return false;
    const session = sessionRef.current;
    // Snapshot what this flight is saving: keystrokes that land while the
    // two writes are in the air are newer than this object and must survive
    // the adoption below (see wizardDraft plan-accepted).
    if (silent) {
      setAutosaving(true);
    } else {
      setBusy(true);
    }
    setError(null);
    try {
      // Measured against the saved script, not the textarea, so a save that
      // changes nothing records nothing.
      const savedEdits = { ...edits };
      // Measured against the saved script, not the textarea, so a save that
      // changes nothing records nothing.
      const editSignal = Object.prototype.hasOwnProperty.call(savedEdits, "script")
        ? classifyScriptEdit(project.script, savedEdits.script)
        : "";
      const updated = await api.updateStudioProject(project.id, savedEdits, project.edit_revision);
      if (sessionRef.current !== session) return false;
      if (editSignal) {
        recordSignal("script_edited", editSignal, {
          brand_profile_id: project.brand_profile_id,
          studio_project_id: project.id,
          template_id: project.template_id,
        });
      }
      // A content save un-readies the project server-side (ready_for_generation
      // -> draft), because the strategy and the approval both describe the text
      // as it was before this edit. Re-marked here for the same reason plan
      // generation marks it: the founder just reviewed the exact words they
      // saved, so the approval still describes what they read, and there is no
      // manual mark-ready control for them to reach for instead.
      //
      // The readiness rule this encodes: an edit the founder saved after reading
      // it keeps the project approved, and a server refusal (a photograph
      // detached) is reported rather than hidden -- so
      // the render button is disabled with a stated reason instead of the screen
      // looking broken.
      //
      // One refusal is not reported: this handler also autosaves the picks
      // made before any plan exists (the direction section sits on the
      // Audience & template step), and a project with no script yet is
      // refused for exactly that — it is not ready, quietly, and flashing
      // "Generate or write a script before marking this ready." over an
      // ordinary pick reads as the app breaking when nothing is wrong.
      // readyRefusalMessage keys that on the saved row's script, the
      // server's own first check, so a refusal on a scripted project
      // still lands here in full.
      let settled = updated;
      let readyError = null;
      try {
        settled = await api.markProjectReady(updated.id, updated.edit_revision);
      } catch (err) {
        settled = updated;
        readyError = err;
      }
      if (sessionRef.current !== session) return false;
      if (settled?.id) {
        syncedProjectsRef.current[settled.id] = settled.updated_at || "";
      }
      setError(readyRefusalMessage(updated, readyError));
      dispatchDraft({ type: "plan-accepted", project: settled, savedEdits });
      if (silent) { setSaveStatus(""); signalSaved(); }
      return true;
    } catch (err) {
      if (sessionRef.current !== session) return false;
      const message = getErrorMessage(err);
      setError(message);
      if (silent) setSaveStatus(`Could not autosave: ${message}`);
      return false;
    } finally {
      if (silent) {
        setAutosaving(false);
      } else {
        setBusy(false);
        setSaveStatus("");
      }
    }
  };
  const pendingEditSave = useRef(null);
  const handleSaveEdits = (options) => {
    const pending = pendingEditSave.current;
    const session = sessionRef.current;
    if (pending?.session === session) return pending.promise;
    const promise = writeEdits(options).finally(() => {
      if (pendingEditSave.current?.promise === promise) pendingEditSave.current = null;
    });
    pendingEditSave.current = { session, promise };
    return promise;
  };
  const saveEditsRef = useRef(null);
  saveEditsRef.current = (options) => handleSaveEdits(options);
  // Save ~1s after the last change, never during a plan flight: the same
  // button the founder would press, without being asked. Skipped while a
  // manual save or plan generation holds `busy`, and while a plan flight
  // owns the outcome — stacked writes read as a frozen page.
  const hasEdits = Object.keys(edits).length > 0;
  const editsSignature = JSON.stringify(edits);
  const autosaveProjectId = project?.id;
  useEffect(() => {
    if (!hasEdits || busy || !autosaveProjectId) return undefined;
    if (planInFlightRef.current) return undefined;
    setSaveStatus("");
    const timer = setTimeout(() => {
      saveEditsRef.current?.({ silent: true });
    }, 1000);
    return () => clearTimeout(timer);
  }, [editsSignature, busy, autosaveProjectId, hasEdits]);

  // Leaving the page inside the debounce still owes the save (ADR 0390): the
  // timer above is cleared on unmount, so the write it would have made is made
  // here instead. A save already in the air covers its own snapshot; a plan
  // flight owns the words and must not be raced.
  const flushReviewEdits = async () => {
    const session = sessionRef.current;
    if (planInFlightRef.current) return false;
    while (sessionRef.current === session && Object.keys(liveDraftRef.current.edits).length) {
      if (!await saveEditsRef.current({ silent: true })) return false;
    }
    return sessionRef.current === session;
  };
  const navigation = useWorkspaceNavigation({
    dirty: hasEdits,
    isDirty: () => Object.keys(liveDraftRef.current.edits).length > 0,
    queryKeys: ["project", "profile"],
    flush: flushReviewEdits,
    discard: () => {
      recovery.discardCurrent();
      dispatchDraft({ type: "discard-edits" });
      setSaveStatus("");
    },
  });
  const flushOnLeave = useRef(null);
  flushOnLeave.current = () => {
    if (!Object.keys(edits).length || !project?.id || busy || planInFlightRef.current) return;
    saveEditsRef.current?.({ silent: true });
  };
  useEffect(() => () => { flushOnLeave.current?.(); }, []);

  // The selection is the resolved row, never the raw id. A templateId that
  // names nothing the founder can see — a stale ?template= link, a draft
  // adopted from a row whose template is gone — is not a pick: it used to
  // tick the step done, hide the recovery button, and 404 "Template not
  // found" out of the eager draft sync with no way back. The project fallback
  // is gone for the same reason: a row id the lists cannot confirm must not
  // drive gates or writes. The draft load re-seeds state from its row, so a
  // live template still flows through here through state.
  const effectiveTemplateId = template?.id || "";
  const canGenerate = Boolean(profileId && effectiveTemplateId);

  // First missing choice in flow order, for the one red button on panels that
  // refuse to generate until the plan's inputs exist: profile, then angle,
  // then goal, then template — all four live on the merged first step now.
  // Exactly one naming ever renders — it names whichever prerequisite is
  // actually missing, in words (ADR 0229: the panels carry no jump of their
  // own; the rail segments and the sticky bar do the walking) — so two gaps
  // can never show two competing "first" asks. The label carries "first"
  // because the gap gates everything after it.
  const firstGap = !profileId
    ? { step: 0, label: "Choose an App Profile first" }
    : !angle
      ? { step: 0, label: "Pick an audience angle first" }
      : !objective
        ? { step: 0, label: "Set the video goal first" }
        : !effectiveTemplateId
          ? { step: 0, label: "Pick a template first" }
          : null;

  // Face-only product: every template requires exactly the character
  // reference, and the backend refuses a generation without one (see
  // _studio_identity_references) as well as any project still holding
  // retired uploads. The requirement used to be decoration: it was listed
  // on the template but nothing stopped the click, so a render could
  // go out with no identity input and the model free to invent a presenter.
  //
  // Kept separate from canGenerate on purpose — "you have not chosen a template
  // yet" and "you still owe this template a photograph" are different problems
  // and the founder needs to be told which one they have. The split lives in
  // a tested helper rather than inline here.
  // The resolved row only: a project id the lists cannot confirm must not
  // resurrect a dangling pick for the photo gate, exactly as it must not for
  // the pills, the gates, or the writes above.
  const effectiveTemplate = template || null;
  const missingIdentity = effectiveTemplate
    ? blockingRequirements(effectiveTemplate.required_assets, project?.assets)
    : [];
  // Server-side refusal is the guarantee; this is the early warning. Not folded
  // into canGenerate, because "you have not chosen a template yet" and "you
  // still owe this template a photograph" are different problems.
  const blockedOnAssets = Boolean(effectiveTemplate) && missingIdentity.length > 0;
  // What the generated piece is and how long it will be — a statement, not a
  // control. Once a project exists its own number is the authority, because
  // that is the length the plan's beat timeline was written to and the length
  // the render is asked for. Before that, the selected template's declared
  // length is what the project will be seeded from, so showing it predicts the
  // same value rather than offering a second one.
  //
  // The hook/middle breakdown is not shown here any more. It lived in a "What
  // you get" card on this step, which was a block of prose between the two
  // choices the step is actually for; the same numbers are on Review, where the
  // length is a read-only field, and the picked angle's own panel.
  const pieceSeconds = readPieceSeconds(project, template);

  const editValue = (key, fallback) =>
    edits[key] !== undefined ? edits[key] : project?.[key] ?? fallback;

  // The pick a defaulted direction group may show as chosen (ADR
  // 0361): the effective value counts as a pick only when it stands
  // off the field's standing default. The write side already ruled
  // this — picking the default stores nothing (omitDefault in the
  // draft reducer) — so a fresh project, whose camera reads
  // handheld and whose voice was written talking at its creation
  // (Kasra's order, Nov 27 2026; ADR 0248's silent start
  // superseded), shows NO button picked, while a stored value off
  // the default (fixed, silent) is a pick the founder made and
  // stands picked on return. editValue itself is untouched: the
  // plan, the direction lists and the render keep reading the
  // effective value exactly as before.
  //
  // ADR 0373 completes the rule: a recorded pick wins over the
  // value test. Deriving the face from the value alone made the
  // default's own button unclickable — on a fresh project the
  // Character stays silent tap restated the saved value, stored
  // no edit, and the face derived here still read "no pick", so
  // the tap changed nothing anywhere. The draft now remembers
  // pick-shaped clicks in its pick record (wizardDraft), and a
  // field with a recorded pick shows THAT as its pick — silent
  // included — while a field nobody clicked keeps 0361's rule
  // exactly: the default reads as no pick, an off-default stored
  // value reads as the pick it is.
  const editPick = (key, standingDefault) => {
    if (picks[key] !== undefined) return picks[key];
    const value = editValue(key, standingDefault);
    return value === standingDefault ? "" : value;
  };

  // The direction picks' own write paths, named once so the controls
  // below and the Voice way's walk apply a pick through the very same
  // dispatch — a spoken pick and a tapped pick are one pick.
  const applyCameraSetup = (value) => {
    dispatchDraft({ type: "edit-field", field: "camera_setup", value, omitDefault: true, fallback: "handheld" });
  };
  const applyVoiceMode = (value) => {
    dispatchDraft({ type: "edit-field", field: "voice_mode", value, omitDefault: true, fallback: "talking" });
  };
  // Whose voice speaks (Dec 21 2026): the same draft edit as the
  // voice mode above it — a render-time pick, resting on the
  // model's own voice, so picking that over a stored "mine" writes
  // and over an untouched project stores nothing.
  const applyVoiceSource = (value) => {
    dispatchDraft({ type: "edit-field", field: "voice_source", value, omitDefault: true, fallback: "model" });
  };
  // The Energy pick's write (Kasra's order, Dec 9 2026): the
  // same omitDefault shape as the voice pick's — the read path
  // resolves an unset energy to "lively", so picking the
  // resting Lively over a stored level writes, and over an
  // unset project writes nothing.
  const applyEnergy = (value) => {
    dispatchDraft({ type: "edit-field", field: "energy", value, omitDefault: true, fallback: "lively" });
  };
  // The Opening Tools (Kasra's order, Dec 10 2026): the row's
  // four on/off picks read through editValue like every pick,
  // and a flip writes each changed tool's field through the
  // same draft edit applyEnergy uses — the control applies
  // the belief/cost link, so a flip can change two fields.
  const openingTools = {
    belief: editValue("opening_tool_belief", "") === "on",
    cost: editValue("opening_tool_cost", "") === "on",
    charges: editValue("opening_tool_charges", "") === "on",
    frame: editValue("opening_tool_frame", "") === "on",
  };
  const applyOpeningTools = (next) => {
    for (const key of ["belief", "cost", "charges", "frame"]) {
      if (Boolean(next[key]) !== openingTools[key]) {
        dispatchDraft({ type: "edit-field", field: `opening_tool_${key}`, value: next[key] ? "on" : "", omitDefault: true, fallback: "" });
      }
    }
  };
  // The hook line's birth selection (Kasra's order, Dec 11 2026):
  // the plan stamps the picks it consumed — the Shape pick and
  // the Opening Tools — on the row as it writes the line. While
  // the live picks differ from the stamp, the standing hook line
  // predates them and the freshness Generate button stands
  // beside the line on Review; its tap is the plan regeneration
  // under the current picks (handleGeneratePlan itself, the
  // direct generation — not the plan panel's confirm dialog,
  // which exists to guard the panel's own Regenerate), and the
  // regenerated plan re-stamps the line and hides the button.
  // Changing the picks back to the stamp hides it too, and no
  // pick change ever fires a generation on its own. A plan
  // written before the stamp existed carries none, and raises
  // nothing — the standing Regenerate plan keeps its job.
  const planBirthStamp = project?.hook_birth_picks || null;
  const planHookStale = Boolean(
    String(editValue("hook_line", "")).trim()
    && planBirthStamp
    && !hookPicksMatchStamp({
        tools: openingTools,
      }, planBirthStamp, "plan"),
  );
  const applyBackdropMode = (value) => {
    dispatchDraft({ type: "edit-field", field: "backdrop_mode", value, omitDefault: true, fallback: "place" });
  };
  // No Shape pick stands on this page any more (Dec 16 2026):
  // the plan resolves the hook's form itself from the standing
  // picks, the angle and the template, so there is no shape
  // write, no page record of one, and no walk question for it
  // — the seats the Dec 4 2026 pick carried here are gone
  // whole.

  // The live script budget: the count that follows the field, and whether it
  // has outgrown what the middle's seconds can speak. The ceiling is the
  // server's own (spoken_check.script), so the warning agrees with the clamp
  // the render applies.
  const scriptChars = String(editValue("script", "") || "").trim().length;
  const scriptCeiling = Number(project?.spoken_check?.script?.ceiling) || 0;
  const scriptOverBudget = scriptCeiling > 0 && scriptChars > scriptCeiling;

  // Tone is deliberately NOT editable on this step any more: the video-level
  // Tone dropdown duplicated the App Profile's "Tone / voice" and the voice
  // direction, both collapsing into one downstream delivery field. Delivery is
  // written per video from its own plan now — no control owns it (ADR 0102,
  // superseding 0091); a tone a project already carries still seeds the plan.
  // Length has no editor on this step at all: it is the template's number, and
  // the plan's beat timeline is built to it.

  // Direction dropdowns live in their own lifecycle owner (profile-keyed
  // options, per-app picks, saved-plan matching, per-field refresh). See
  // useWizardDirections: request ids ignore stale loads, picks reset on app
  // switch, and a refresh never destroys the founder's current pick. The
  // lists are keyed on the camera setup too (ADR 0220): a fixed camera is
  // offered indoor locations only (ADR 0219).
  const {
    directionOptions,
    dirSel,
    pickScenePart,
    refreshingField,
    refreshError,
    refreshProps,
  } = useWizardDirections({
    profileId,
    project,
    angle,
    dispatchDraft,
    cameraSetup: editValue("camera_setup", "handheld"),
    backdropMode: editValue("backdrop_mode", "place"),
    // The wearer pick (Dec 8 2026): the standing lists re-deal
    // to the pick, and a wardrobe refresh is grounded in it.
    wearer: editValue("wardrobe_wearer", ""),
  });

  // The demo backdrop's demo pick (Dec 2 2026, Kasra's order): the
  // pop-up's open state, and the picked clip's name for the row that
  // stands in the direction section. The pick itself rides the
  // draft like every direction pick; the name is display only,
  // resolved from the library when the page did not just pick it.
  const [backdropPickerOpen, setBackdropPickerOpen] = useState(false);
  const [backdropDemoLabel, setBackdropDemoLabel] = useState("");
  const backdropModeValue = editValue("backdrop_mode", "place");
  const backdropDemoAssetId = String(editValue("backdrop_demo_asset_id", "") || "").trim();
  // The demo pick's own write path, named once so the picker below
  // and the Voice way's walk store a spoken pick exactly as a tap.
  const applyBackdropDemoPick = (asset) => {
    if (!asset?.id) return;
    setBackdropDemoLabel(asset.label || asset.name || "Screen recording");
    dispatchDraft({ type: "edit-field", field: "backdrop_demo_asset_id", value: asset.id, omitDefault: true, fallback: "" });
  };
  useEffect(() => {
    if (backdropModeValue !== "demo" || !backdropDemoAssetId || !profileId) {
      return undefined;
    }
    let cancelled = false;
    api.getAssets(profileId)
      .then((data) => {
        if (cancelled) return;
        const asset = (data.assets || []).find((entry) => entry.id === backdropDemoAssetId);
        if (asset) setBackdropDemoLabel(asset.label || asset.name || "Screen recording");
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [backdropModeValue, backdropDemoAssetId, profileId]);

  // A saved place the offered list cannot show (ADRs 0220/0257): the
  // lists are loaded, a place is saved, and no offered location matches
  // it — so the pick reads empty and the section names the place in
  // force, instead of the value being rewritten behind the founder's
  // back or the section pretending no place exists at all. Under a
  // fixed camera the note says only that the place is not offered for
  // that camera: it never claims the place is not indoor, which is
  // false for a saved indoor place that simply is not in the fitted
  // list (a refreshed option, the plan's own words). The codebase's
  // ineligible-value pattern (the gone template reads the same way);
  // ADR 0219's plan rule guards generation in the meantime.
  const savedLocationUnlisted =
    Boolean(directionOptions) &&
    !dirSel.location &&
    Boolean(String(editValue("location", "") || "").trim());
  const directionLocationIneligible =
    editValue("camera_setup", "handheld") === "fixed" && savedLocationUnlisted;

  // The goal the plan is written toward: the wizard's own choice wins, and the
  // draft's stored goal is the fallback, so a complete draft landing on
  // Review reads as ready to generate even when this session's state lost
  // the choice (pill-jump, reload) while the server row kept it. Without the
  // fallback the step shows the goal picker and waits, although everything
  // the plan needs is already decided.
  const effectiveObjective = objective || project?.objective || "";

  // Entering Review generates NOTHING (ADR 0122): going through the steps
  // is display-only, so a draft with no plan shows this step's Generate
  // button and the click is the generation — the same discipline as the
  // angle step's empty set and ADR 0107's goals. (This step used to write
  // the plan on arrival; the founder's rule retired that.) The one effect
  // left here is state sync, not generation: when the server row holds a
  // goal this session lost, adopt it so the gates and the Generate click
  // read one consistent choice.
  useEffect(() => {
    if (step !== 1) return;
    if (!objective && project?.objective) {
      dispatchDraft({ type: "goal-selected", value: project.objective });
    }
  }, [step, objective, project?.objective, dispatchDraft]);
  // Single-flight latch for plan generation, owned by handleGeneratePlan.
  // `busy` state cannot do this job: two taps in the same tick both read the
  // still-false state, so both would start a model call. A ref flips
  // synchronously, collapsing the race before the first await.
  const planInFlightRef = useRef(false);
  // Set when a draft write learns the picked template is gone server-side.
  // Read once by the plan handler below to offer the gap instead of a retry.
  const templateGoneRef = useRef(false);

  // Review reads the project's words, so it must read them from the server
  // rather than trust whatever the wizard last held. An eager draft update
  // issued while the plan was still being written can resolve after it, which
  // leaves the editors showing a copy of the row from before the plan landed:
  // an empty Hook line and Script above a plan that the render step can count
  // characters in. Re-fetching on entry makes this step authoritative.
  //
  // Guarded three ways, because a read that fights a write is worse than no
  // read at all:
  //   - Keyed on the row's own version stamps, so it re-syncs only when the
  //     server has something new, and a refetch cannot loop against itself.
  //   - Unsaved edits always win; the founder's words are never overwritten.
  //   - Readiness is one-way. The plan handler marks the project ready right
  //     after generating, and this read was able to resolve with the row from
  //     just before that and quietly downgrade an approved project to a draft
  //     -- which left the render button disabled on the next step with nothing
  //     on screen to explain it. A read may move a project forward; it may
  //     never move one back.
  const reviewSynced = useRef("");
  const editsRef = useRef(edits);
  useEffect(() => {
    editsRef.current = edits;
  }, [edits]);
  useEffect(() => {
    if (step !== 1 || !project?.id || busy) return;
    // A row the wizard already adopted from a server response needs no read,
    // and cannot be improved on by another one. That covers the deep-link load
    // and the plan handler's own settled row.
    //
    // The second case is not just a wasted request. Marking ready is itself a
    // write, and a read issued around it could resolve with the row from before
    // it -- quietly downgrading an approved project to a draft and leaving the
    // render button disabled on the next step with nothing on screen to explain
    // it. Skipping the read is the fix; a one-way adoption below is the backstop
    // for any read that still happens.
    if (syncedProjectsRef.current[project.id] !== undefined) {
      return;
    }
    const key = `${project.id}:${project.updated_at || ""}:${project.script_version || 0}`;
    if (reviewSynced.current === key) return;
    reviewSynced.current = key;
    let cancelled = false;
    // A background re-read: the current project stays valid when it fails,
    // so the failure stays silent rather than erroring a healthy step.
    api
      .getStudioProject(project.id)
      .then((fresh) => {
        if (cancelled || !fresh) return;
        if (Object.keys(editsRef.current).length > 0) return;
        if (project.status === "ready_for_generation" && fresh.status !== "ready_for_generation") {
          return;
        }
        syncedProjectsRef.current[project.id] = fresh.updated_at || "";
        dispatchDraft({ type: "project-received", project: fresh });
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [step, project?.id, project?.updated_at, project?.script_version, project?.status, busy, dispatchDraft]);

  /* Progress state, derived rather than tracked. A founder can reach any step
     from any other, so nothing here can be a counter that advances — the pills
     have to be recomputed from what actually exists, or they go stale the moment
     they change something on an earlier step. */
  // The step counts a template only when the id names a row the founder can
  // see. Counting the raw string ticked this step done for a deleted template
  // while the sync underneath 404ed — see effectiveTemplateId above.
  /* Whether a strategy rebuild is owed, measured here from the
     project itself on the panels' own three measures (ADR 0142):
     the server's currency flag, the strategy's angle stamp against
     the project's angle, and the direction snapshot's drift. The
     strategy panel registers its rebuild with the bar while it is
     mounted, but the bar's seat cannot rest on that registration
     alone — Kasra met the stale-strategy refusal at the render
     with no rebuild on the bar (Dec 4 2026) — so the chains below
     derive the seat from this state and only borrow the panel's
     registered action, handler and all, when it stands. The bar's
     hint line reads the same measure, so the derivation stands
     above both — and above the step states too: Review's verdict
     reads it, so the rail, the pill and the bar can never name
     different next steps for the same plan. */
  const strategyStale =
    Boolean(project?.strategy) && project?.strategy_is_current === false;
  const strategyAngleStale =
    Boolean(project?.strategy?.hook_line) &&
    (project?.strategy?.content_angle_id || "") !==
      (project?.content_angle_id || "");
  const strategyDirectionStale =
    Boolean(project?.strategy?.hook_line) && directionDrifted(project);
  const rebuildOwed =
    strategyStale || strategyAngleStale || strategyDirectionStale;
  const stepStates = stepCompletion({
    profileId,
    objective,
    angleId,
    templateId: template?.id || "",
    project,
    missingIdentity,
    hasEdits,
    hasFinishedRender: Boolean(finishedGeneration),
    rebuildOwed,
  });

  /* The empty-plan state (ADR 0290): the plan on file holds no words
     and the founder holds no unsaved spoken words either, so there
     is nothing to read, check or save — Read the plan shows only the
     notice, and the sticky bar's Regenerate plan button breathes
     its slow glow for the click (Kasra's order, Dec 6 2026). The
     glow is the invitation, so it stands down while a regeneration
     runs: the bar's busy face narrates that wait instead, calm,
     with no flashing. A pending spoken edit stands the state down:
     the form stays so the words can be saved. Defined here, above
     renderStep(), because the step JSX reads it. */
  const planEmpty =
    planWordsMissing(project) &&
    edits.hook_line === undefined &&
    edits.script === undefined;

  // Sequential unlock: a step is sealed until every previous step is done.
  // The rail and canvas headers wear the padlock (dimming + "locked" chip)
  // and the body opens on a lock banner naming the predecessor, so the
  // founder sees they must finish it first. Continue is the hard gate:
  // disabled with a padlock until this step is done. Back stays free.
  const unlocked = STEPS.map((_, i) => {
    if (i === 0) return true;
    return stepStates.slice(0, i).every((s) => s.state === "done");
  });

  /* What a satisfied pill names beside its tick. Derived like the states, so
     a changed pick renames its pill on the next render instead of going
     stale. Only done pills carry one: anything earlier has nothing picked
     yet, and the render step never completes. Angle, template and plan
     keep their picks — those are choices made here that nothing else on
     the page restates. */
  function pillValue(key) {
    // The merged step names its most concrete pick: the template once chosen,
    // else the angle that ranks the list. Goal alone names nothing — it is a
    // filter on the angle, not a choice of its own.
    if (key === "angle") {
      // The template name is sentence-cased where it is written
      // (normalize_brand_template, the angle labels' own seat);
      // its trailing full stop is stripped here at render, the
      // exact treatment the angle cards give their titles, so the
      // rail and header never carry the stop the walk saw
      // (Dec 6 2026).
      return (template?.name || "").replace(/\.\s*$/, "") || angles.find((a) => a.id === angleId)?.label || null;
    }
    if (key === "review") {
      return project?.script_version ? "Plan saved" : null;
    }
    return null;
  }

  const stepContent = renderStep();

  /* Only state the task line cannot know — that is the footer's whole job
     now. It used to restate the step's own task a second time, once above the
     card and once in the middle of the arrows: step two read "pick the angle,
     goal, template, then add your photo" over "Angle, goal, template and
     photo — each one ranks the next". That ranking sentence lives in the task
     line now, so nothing here repeats it. Plain body copy, deliberately NOT a
     data-subtitle: the subtitle budget (text-sm, 55-60 chars) covers
     label-attached helpers only. A step stays locked until every previous
     step is done: the arrows, the rail segments and the canvas headers all
     refuse to advance past an unfinished step, and the locked visual (padlock
     + dimming + "locked" chip) names what must finish first. */
  const activeStepState = stepStates.find((s) => s.step.key === STEPS[step].key);
  /* The action bar's one line: what the step in view is waiting on, derived
     from the same states the pills and the rail read. It never restates the
     task line under the title, names only a blocker that is actually true —
     a photo already attached is never asked for again — and says the click
     where a click is the gate (ADR 0098). */
  let footerHint;
  if (STEPS[step].key === "angle") {
    // The profile pick stands at the head of this step now, so its line
    // comes before every substep line: no app picked, nothing else on the
    // screen can start yet.
    if (!profileId) {
      footerHint = "Pick the app this video is for.";
    } else if (!angleId) {
      footerHint = "Pick an angle \u2014 templates wait for your click.";
    } else if (!objective) {
      footerHint = "Pick a goal \u2014 the templates rank for it.";
    } else if (!template?.id) {
      footerHint = "Generate and pick a template when ready.";
    } else if (missingIdentity.length > 0) {
      footerHint = "Attach the presenter photo this template needs.";
    } else {
      footerHint = "Ready \u2014 continue to Review & submit.";
    }
  } else if (STEPS[step].key === "finish") {
    // The last step's line names its one missing input: the finished
    // render. Without it, the render is the work, and the line sends the
    // founder back to the step that makes it. With it, the bar carries
    // no line at all — the editor is the work, and its buttons stand alone.
    footerHint = finishedGeneration
      ? null
      : "Render the piece first \u2014 the finished clip opens here.";
  } else if (STEPS[step].key === "review" && renderBarAction?.flight) {
    // One state everywhere (Dec 5 2026): while a render is in
    // flight the hint follows the panel's registered state \u2014 the
    // bar never says "Ready" while no video stands to review.
    footerHint = renderBarAction.renderState === "saving"
      ? "Your render is finished \u2014 saving it now."
      : renderBarAction.renderState === "stuck"
        ? "The save looks stuck \u2014 check again from the render panel."
        : "Rendering your video \u2014 it lands here.";
  } else if (planEmpty) {
    // The empty plan's own line (ADR 0290): not "generate a plan" —
    // one exists; it holds no words, and regenerating is the click.
    // The bar itself carries that click (its own button below), so
    // the line no longer sends the founder above for it.
    footerHint = "The plan is empty — regenerate it to write it.";
  } else if (activeStepState?.state === "todo") {
    footerHint = "Generate a plan above, read it, then render.";
  } else if (activeStepState?.state === "blocked") {
    // Name only what is owed: the lumped copy asked for a save and a photo
    // even when one of them was already done, and a save in flight says so
    // instead of demanding one the autosave is already writing.
    const needsPhoto = missingIdentity.length > 0;
    if (hasEdits && needsPhoto) {
      footerHint = "Save your edits and attach a photo before rendering.";
    } else if (hasEdits) {
      footerHint = autosaving
        ? "Saving your edits \u2014 one moment before rendering."
        : "Save your edits before rendering.";
    } else if (needsPhoto) {
      footerHint = "Attach a photo before rendering.";
    } else if (rebuildOwed) {
      // Review reads blocked while a rebuild is owed now, so the
      // blocked branch reaches this state too: the line names the
      // rebuild in the same words the done-state chain below uses,
      // never the generic finish line — one next step, named once.
      footerHint = "The plan changed — rebuild the strategy to match it, then render.";
    } else {
      footerHint = "Finish this step before rendering.";
    }
  } else if (rebuildOwed) {
    // A rebuild is owed (Kasra's live case, Dec 7 2026): the bar's
    // button says Rebuild strategy, so its line names the same fact
    // in the panel's own words' family — the plan changed, rebuild
    // to match it, then render. The line never calls this state
    // Ready; the owed states above (a save, a photo) still name
    // themselves first, exactly as the bar's own chain orders them.
    footerHint = "The plan changed — rebuild the strategy to match it, then render.";
  } else {
    // The review is done: nothing left to ask, so the bar states readiness
    // and the button beside it opens the render half.
    footerHint = "Ready \u2014 review the render below.";
  }
  /* The sticky bar's primary slot (ADR 0133): the ONE action that unblocks
     the step in view, carried by the bar itself — the section's own button,
     same handler, same busy/countdown behavior — and the forward arrow
     shows only when the step can proceed as-is. This generalizes the
     review step's "Go to render" state, which already worked this way:
     a blocked step's bar offers the unblocking action, never a disabled
     arrow beside it. Picks (an angle card, a goal, a template, a photo)
     are clicks on content, not buttons, so those states keep the locked
     arrow and the hint line names the pick. In-flight generations mirror
     their progress here too, anchored where the flight began. */
  let barAction = null;
  // The merged step offers no generation action until an app stands
  // picked: the profile pick at its head is the first unblock, and it is
  // a click on content, not a button — the locked arrow and the hint
  // line carry that state, exactly as the old profile step's bar did.
  if (STEPS[step].key === "angle" && profileId && activeStepState?.state !== "done") {
    if (generatingAngles) {
      barAction = {
        label: "Generating angles", busy: true, disabled: true,
        etaSeconds: BUSY_ETA_SECONDS.angles,
      };
    } else if (!angles?.length) {
      barAction = {
        label: "Generate angles", onClick: handleGenerateAngles,
        etaSeconds: BUSY_ETA_SECONDS.angles,
      };
    } else if (
      angle && objective && profileId &&
      !(recommendationsVisible && visibleRecommendations.length > 0)
    ) {
      barAction = tailoring
        ? {
            label: "Tailoring your template", busy: true, disabled: true,
            etaSeconds: BUSY_ETA_SECONDS.templates,
            testId: "templates-generate",
          }
        : {
            label: "Generate tailored templates",
            onClick: () => runTailoring(false),
            etaSeconds: BUSY_ETA_SECONDS.templates,
            testId: "templates-generate",
          };
    }
  } else if (STEPS[step].key === "review") {
    if (!project?.script_version) {
      if (busy || loading) {
        barAction = {
          label: loading && !busy ? "Loading your draft" : "Generating your plan",
          busy: true, disabled: true,
          etaSeconds: busy ? BUSY_ETA_SECONDS.planStrategy : null,
          busyStartedAt: planFlightStartedAt,
        };
      } else if (planFailed && !firstGap) {
        barAction = {
          label: "Try again", onClick: handleGeneratePlan,
          disabled: !canGenerate || !objective || !angle,
          etaSeconds: BUSY_ETA_SECONDS.planStrategy,
          busyStartedAt: planFlightStartedAt,
        };
      } else if (!planFailed && canGenerate && effectiveObjective && angle) {
        barAction = {
          label: "Generate your plan", onClick: handleGeneratePlan,
          etaSeconds: BUSY_ETA_SECONDS.planStrategy,
          busyStartedAt: planFlightStartedAt,
        };
      }
      // The missing-input states carry no bar action: the panel names
      // the gap in words (ADR 0229), and exactly one 'first' naming ever
      // renders — the bar mirroring it would print the competing
      // duplicate that rule exists to prevent. The locked arrow and the
      // hint line carry those states, as today.
    } else if (busy && planFlightStartedAt) {
      // The bar's own Regenerating plan face (Kasra's order, Dec 6
      // 2026): the bar owns the action now that the section's text
      // link is gone — the same words, the same refresh face. It
      // stands calm while the flight runs: no pulse, no flash —
      // the shared Button's busy treatment is the only motion.
      // The wait it carries is a tracker, never the countdown
      // (Kasra's order, Dec 7 2026): beside the words stand the
      // declared plan wait and a live elapsed m:ss, rendered by
      // PlanFlightWait in the bar below off this action's
      // planFlight mark and the flight's start. The Button's own
      // countdown stays off this face — it counts down and holds
      // at 0s, and one face never carries two counts.
      barAction = {
        label: "Regenerating plan", busy: true, disabled: true,
        icon: "refresh",
        planFlight: true,
        busyStartedAt: planFlightStartedAt,
      };
    } else if (planEmpty && !busy) {
      // The bar's own Regenerate plan at rest (Kasra's order, Dec 6
      // 2026): over an empty plan this is the one door — the
      // section's text link is gone, so the click lives here alone,
      // with the slow breathing glow (the regenerate-breathe class)
      // while the plan waits empty, and the same confirm-first
      // click. The stored plan is untouched until the click runs.
      barAction = {
        label: "Regenerate plan", icon: "refresh", breathe: true,
        onClick: confirmRegeneratePlan,
      };
    } else if (hasEdits) {
      barAction = {
        label: busy ? "Saving edits" : "Save edits",
        onClick: () => handleSaveEdits(),
        busy, disabled: busy,
      };
    } else if (rebuildOwed) {
      // The rebuild seat (Kasra's order, Dec 4 2026): while a
      // rebuild is owed, the bar's primary action is Rebuild
      // strategy — the sparkle face, as the panel's button wears
      // it — ahead of the forward arrow and of every settled-state
      // face below. The panel's registered action stands when it
      // is there (its own handler, busy anchor and confirm flow);
      // when the registration never landed, the seat is derived
      // from the project state and its click presses the panel's
      // own button, so the rebuild that runs is the panel's path
      // either way — suggestion check, stale-discard confirm and
      // all — never a bare build of the bar's own.
      barAction = strategyBarAction || {
        label: "Rebuild strategy",
        onClick: () => {
          document
            .querySelector('[data-testid="strategy-build-button"]')
            ?.click();
        },
      };
    } else if (strategyBarAction) {
      barAction = strategyBarAction;
    } else if (activeStepState?.state === "done") {
      // The settled half of Review, in Kasra's order (ADR 0147): a
      // render in flight narrates itself and offers nothing else; a
      // finished render leaves the bar to the forward arrow alone;
      // only with neither does the bar carry an action of its own, and
      // which one depends on the half in view. None of these is an
      // unblocker — the states above this branch own those.
      if (renderBarAction?.flight) {
        // In flight: the panel's registered busy presentation. It
        // carries no blocks:false, so the forward arrow stands down
        // beside it like beside every blocking action — the way
        // forward opens only when the render lands.
        barAction = renderBarAction;
      } else if (finishedGeneration) {
        // Finished: Generate retires from the bar. The forward arrow
        // (rendered below, and on Review only in this state) is the
        // way onward to Demo + CTA; the panel keeps its own Generate
        // for a founder who wants another render.
        barAction = null;
      } else if (renderBarAction && effectiveReviewTab === "render") {
        // Ready on the render half (ADR 0169, reversing 0144/0147):
        // the bar wears the registered Generate's face — same words,
        // play icon and invitation — but its click is navigation
        // only: it scrolls to the render section, where the model
        // and the resolution stand beside the one button that
        // submits. A render never fires from the bar; the panel's
        // registered handler stays the panel's alone (ADR 0122,
        // strengthened).
        barAction = { ...renderBarAction, onClick: () => scrollToSubmit() };
      } else if (effectiveReviewTab === "render") {
        // The fallback for a render half whose panel cannot
        // register (its gates refuse the render): the
        // navigation-only shortcut. It never generates (ADR 0122);
        // it only switches the half in view, and the panel's gates
        // still decide. This render-half face stands exactly as
        // ADR 0147 settled it — the idle change below is the plan
        // half's alone.
        barAction = {
          label: "Go to render", testId: "wizard-goto-render", icon: "render",
          blocks: false,
          onClick: () => {
            setReviewTab("render");
            scrollToSubmit();
          },
        };
      } else {
        // Idle on the plan half (Kasra's order, Dec 7 2026,
        // superseding the Dec 6 2026 order for this branch alone):
        // with the plan read, the step done and nothing owed, the
        // bar's action is Render your video — the way forward, not
        // a redo. Kasra clicked the old Regenerate plan face here
        // expecting the video step; a finished plan's bar no longer
        // offers regeneration — that door stands only while a plan
        // is empty or unfinished, in the branches above. The face
        // is calm (no breathing glow — the glow is the empty plan's
        // invitation) and its click is navigation only, in the ADR
        // 0169 pattern: it switches to the render half and scrolls
        // to the render panel, where the panel's own button submits.
        // A render never fires from the bar (ADR 0122). Every owed
        // and rendering face above stands untouched, and the busy
        // face during a plan flight is the calm Regenerating plan
        // the chain already carries.
        barAction = {
          label: "Render your video", icon: "render",
          onClick: () => {
            setReviewTab("render");
            scrollToSubmit();
          },
        };
      }
    }
  } else if (
    STEPS[step].key === "finish" &&
    !finishedGeneration &&
    finishedGeneration !== undefined
  ) {
    barAction = {
      label: "Go to the render", icon: "render", blocks: false,
      onClick: () => {
        setStep(STEPS.findIndex((s) => s.key === "review"));
        setReviewTab("render");
        scrollToSubmit();
      },
    };
  }
  // Kasra's arrow rule (ADR 0147): on Review the round forward arrow is
  // the finished render's way forward and nothing else's. It renders
  // only once a finished render exists for the project and no render is
  // in flight — every earlier Review state leaves the bar to its one
  // action or its hint line, so the arrow never walks a founder past
  // the Generate this step exists to offer. Other steps keep the
  // standing rule: the arrow shows beside a non-blocking bar action,
  // or where there is no bar action at all.
  const showContinueArrow =
    (!barAction || barAction.blocks === false) &&
    step < STEPS.length - 1 &&
    (STEPS[step].key !== "review" ||
      (Boolean(finishedGeneration) && !renderBarAction?.flight));
  // The finish step has no Back arrow (ADR 0217, reversing the every-step
  // rule for the last step alone): Demo + CTA is the end of the flow, and
  // Kasra's order takes the way back off it. Every earlier step keeps the
  // arrow exactly as it stands, disabled on the first step.
  const isLastStep = step === STEPS.length - 1;
  // What the bar would carry once its Back arrow is gone from the last
  // step. With a finished render that is nothing at all — no hint, no bar
  // action, no forward arrow — so the bar itself stands down instead of
  // floating an empty pill; every other state keeps the bar and whatever
  // it still carries.
  const barStandsDown =
    isLastStep && !footerHint && !barAction && !showContinueArrow;
  /* The Voice way (Dec 4 2026, Kasra's order): one switch walks this
     whole flow with a guide who speaks — the app asks each question
     out loud with the same choices the screen shows, the founder
     answers by tapping, and the pick lands through the standing
     handlers below, so the draft, the autosave and the green check
     behave exactly as they do for a tap. The bar
     (components/VoiceWayBar.jsx) owns the conversation; this page
     owns the questions: descriptors built from live state, in the
     order the page presents them, each carrying the section it
     lives in for the question's own light. A question whose
     section does not apply in the current state is never asked
     — the Location pick while the demo
     backdrop stands, whose place in the flow the demo pick takes.
     The Moment pick is the mirror case: its section stands in
     both backdrop modes, so its question is asked in both. (On
     Review a Shape question stood ahead of the plan trigger
     until Dec 16 2026, when the app took the hook's form over
     and the question left the walk whole.) */
  const [voiceWayOn, setVoiceWayOn] = useState(false);
  const voiceStepKey = STEPS[step].key;

  // The Voice way's pause hold (Dec 14 2026, Kasra's order):
  // the toggle beside the switch holds the guide's playback
  // where it stands, and Resume plays it on. The page owns the
  // hold because the toggle stands here, in the switch's row;
  // the walk owns what the hold does to the sound. The hold
  // belongs to the walk it was tapped in — a new step starts
  // unpaused, and switching the way off clears it — so no
  // later walk can inherit a pause from an earlier one.
  const [voicePaused, setVoicePaused] = useState(false);
  useEffect(() => {
    setVoicePaused(false);
  }, [voiceStepKey]);
  useEffect(() => {
    if (!voiceWayOn) setVoicePaused(false);
  }, [voiceWayOn]);

  // The photo and demo lists the walk names as choices. Both are
  // the reads their sections already make — the library's faces for
  // the photo, the picker's screen recordings for the demo — read
  // here only while the way is on and the question stands.
  const [voicePhotos, setVoicePhotos] = useState(null);
  useEffect(() => {
    if (!voiceWayOn || voiceStepKey !== "angle" || !profileId || !templateId || missingIdentity.length === 0) {
      setVoicePhotos(null);
      return undefined;
    }
    let cancelled = false;
    api
      .getAssets(profileId)
      .then((data) => {
        if (!cancelled) {
          setVoicePhotos((data.assets || []).filter((a) => a && a.kind === "character_reference"));
        }
      })
      .catch(() => {
        if (!cancelled) setVoicePhotos([]);
      });
    return () => {
      cancelled = true;
    };
  }, [voiceWayOn, voiceStepKey, profileId, templateId, missingIdentity.length]);

  const [voiceDemoAssets, setVoiceDemoAssets] = useState(null);
  useEffect(() => {
    if (!voiceWayOn || backdropModeValue !== "demo" || !profileId) {
      setVoiceDemoAssets(null);
      return undefined;
    }
    let cancelled = false;
    api
      .getAssets(profileId)
      .then((data) => {
        if (!cancelled) {
          setVoiceDemoAssets(
            (data.assets || []).filter((a) => a && a.status === "active" && a.kind === "screen_recording")
          );
        }
      })
      .catch(() => {
        if (!cancelled) setVoiceDemoAssets([]);
      });
    return () => {
      cancelled = true;
    };
  }, [voiceWayOn, backdropModeValue, profileId]);

  // The photo pick through the library's own attach path: the same
  // endpoint the section's Attach calls, its answer adopted the
  // same way the section's host adopts it, then the standing
  // re-read as the backstop — the section shows the result exactly
  // as it does for a tap.
  const applyVoicePhotoPick = async (asset) => {
    if (!asset?.id) return;
    const ready = project?.id ? project : await ensureProject();
    if (!ready?.id) return;
    try {
      const result = await api.attachAsset(ready.id, { asset_id: asset.id, expected_revision: ready.edit_revision });
      if (Array.isArray(result?.assets)) {
        dispatchDraft({ type: "project-received", project: { ...ready, ...result, assets: result.assets } });
      }
      api.getStudioProject(ready.id).then(receiveProject).catch(() => {});
    } catch {
      // The photo section names its own attach errors; the walk
      // leaves the question standing for the founder's tap.
    }
  };

  // The goal cards the picker shows, in its own order (the live
  // three when they exist, else the angle's suggestions, else the
  // facet ranking — the featured computation AngleGoalPicker and
  // handleGoalPick both read), so the walk names exactly the cards
  // on screen.
  const voiceGoalOptions = (() => {
    const knownGoals = objectiveOptions;
    const liveOrdered =
      Array.isArray(liveGoals) && liveGoals.length > 0
        ? liveGoals.map((g) => g?.name).filter((goal) => goal && knownGoals.includes(goal))
        : [];
    const rankedGoals =
      liveOrdered.length > 0
        ? liveOrdered
        : Array.isArray(angle?.goal_suggestions) && angle.goal_suggestions.length > 0
          ? angle.goal_suggestions.filter((goal) => knownGoals.includes(goal))
          : (recommendedObjectives || []).filter((goal) => knownGoals.includes(goal));
    return [...new Set([...rankedGoals, ...knownGoals])].slice(0, 3);
  })();

  const voiceDemoMode = backdropModeValue === "demo";
  let voiceQuestions = [];
  if (voiceStepKey === "angle") {
    const { approved } = partitionProfiles(profiles);
    voiceQuestions = [
      {
        // The profile question (Dec 15 2026, Kasra's order):
        // the walk reads this section the way it reads the
        // Audience angle — a profile the load seated on its
        // own (profileParkedRef) is not an answer: the
        // question stands until the founder picks, by voice
        // or by tap, even though a card already reads picked
        // on screen. The pick stands at the head of this step
        // now, so the walk asks it first here.
        id: "profile",
        question: "Which app is this video for?",
        options: approved.map((p) => ({ value: p.id, label: profileLabel(p) })),
        currentValue: profileId || "",
        satisfied: Boolean(profileId) && !profileParkedRef.current,
        pending: loading || profiles.length === 0,
        sectionTarget: '[data-testid="app-profile-picker"]',
      },
      {
        // The Audience angle question (Dec 13 2026, Kasra's
        // order): the walk reads this section first on the step,
        // and reads it whole — each angle's title AND the basis
        // line its card stands under it, the same words the card
        // shows (SelectionPanels' row, computed here from the
        // same helper so the two can never drift). A parked pick
        // (angleParkedRef) is not an answer: the question stands
        // until the founder picks — by voice or by tap — even
        // though a card already reads picked on screen.
        id: "angle",
        question: "Which angle should lead?",
        options: angles.map((a, i) => {
          const verdicts =
            Math.max(0, Number(a.evidence?.wins) || 0) +
            Math.max(0, Number(a.evidence?.flops) || 0);
          const fit = angleFitScore({
            index: i,
            total: angles.length,
            evidence: a.evidence,
            contentFit: a.content_fit,
          });
          return {
            value: a.id,
            label: sentenceCase(a.label || "").replace(/\.\s*$/, ""),
            detail: verdicts ? `${fit.basis} · at this angle kind` : fit.basis,
          };
        }),
        currentValue: angleId || "",
        satisfied: Boolean(angleId) && !angleParkedRef.current,
        pending: generatingAngles,
        sectionTarget: "#substep-angle",
      },
      {
        id: "goal",
        question: "Which goal should lead?",
        options: voiceGoalOptions.map((goal) => ({ value: goal, label: humanize(goal) })),
        currentValue: objective || "",
        satisfied: Boolean(objective),
        pending: !angle || !facets,
        sectionTarget: "#substep-goal",
      },
      {
        id: "template",
        question: "Which template should carry it?",
        options: visibleRecommendations
          .slice(0, 3)
          .map((r) => ({ value: r.template.id, label: (r.template.name || "").replace(/\.\s*$/, "") })),
        currentValue: templateId || "",
        satisfied: templateChosenByHand.current,
        pending: !objective || tailoring || !recommendationsVisible,
        sectionTarget: "#substep-template",
      },
      {
        id: "photo",
        question: "Which photo should present?",
        options: (voicePhotos || []).map((a) => ({
          value: a.id,
          label: a.label || a.name || "Presenter photo",
          asset: a,
        })),
        currentValue:
          (project?.assets || []).find((a) => a?.kind === "character_reference")?.asset_id || "",
        satisfied: Boolean(templateId) && missingIdentity.length === 0,
        pending: !templateId || (missingIdentity.length > 0 && voicePhotos === null),
        sectionTarget: "#template-photo",
      },
      {
        id: "camera",
        question: "Which camera setup?",
        options: [
          { value: "handheld", label: "Handheld selfie" },
          { value: "fixed", label: "Fixed camera" },
        ],
        currentValue: editValue("camera_setup", "handheld"),
        satisfied: Boolean(editPick("camera_setup", "handheld")),
        sectionTarget: '[data-testid="camera-setup"]',
      },
      {
        id: "voice",
        question: "Which voice should the character use?",
        options: [
          { value: "talking", label: "Character talks" },
          { value: "silent", label: "Character stays silent" },
        ],
        currentValue: editValue("voice_mode", "talking"),
        satisfied: Boolean(editPick("voice_mode", "talking")),
        sectionTarget: '[data-testid="voice-mode"]',
      },
      {
        // The Energy pick rides the walk beside the voice pick
        // (Kasra's order, Dec 9 2026), asked and set the same
        // way: the walk's answer lands through applyEnergy, the
        // very dispatch the on-screen slider's change makes.
        id: "energy",
        question: "How alive should the character be?",
        options: [
          { value: "steady", label: "Steady" },
          { value: "lively", label: "Lively" },
          { value: "bold", label: "Bold" },
        ],
        currentValue: editValue("energy", "lively"),
        satisfied: Boolean(editPick("energy", "lively")),
        sectionTarget: '[data-testid="energy"]',
      },
      {
        id: "backdrop",
        question: "What stands behind the character?",
        options: [
          { value: "place", label: "Real place behind the character" },
          { value: "demo", label: "App demo behind the character" },
        ],
        currentValue: backdropModeValue,
        satisfied: Boolean(editPick("backdrop_mode", "place")),
        sectionTarget: '[data-testid="backdrop-mode"]',
      },
      {
        id: "demo",
        applicable: voiceDemoMode,
        question: "Which demo clip should play behind the character?",
        options: (voiceDemoAssets || []).map((a) => ({
          value: a.id,
          label: a.label || a.name || "Screen recording",
          asset: a,
        })),
        currentValue: backdropDemoAssetId || "",
        satisfied: Boolean(backdropDemoAssetId),
        pending: voiceDemoAssets === null,
        sectionTarget: '[data-testid="backdrop-demo-pick"]',
      },
      {
        id: "location",
        applicable: !voiceDemoMode,
        question: "Which location fits?",
        options: (directionOptions?.location || []).map((label) => ({ value: label, label })),
        currentValue: dirSel.location || "",
        satisfied: Boolean(dirSel.location),
        pending: !directionOptions,
        sectionTarget: '[data-testid="review-location-direction"]',
      },
      {
        id: "wardrobe",
        question: "Which wardrobe fits?",
        options: (directionOptions?.wardrobe || []).map((label) => ({ value: label, label })),
        currentValue: dirSel.wardrobe || "",
        satisfied: Boolean(dirSel.wardrobe),
        pending: !directionOptions,
        sectionTarget: '[data-testid="review-wardrobe"]',
      },
    ];
  } else if (voiceStepKey === "review") {
    voiceQuestions = [
      {
        id: "review",
        final: true,
        question: "Make it, or change it?",
        reading: [project?.hook_line, project?.script].filter((line) => String(line || "").trim()),
        options: [
          { value: "make", label: "Make it" },
          { value: "change", label: "Change it" },
        ],
        currentValue: "",
        satisfied: Boolean(finishedGeneration) || Boolean(renderBarAction?.flight),
        pending: !project?.script_version,
        sectionTarget: "#review-submit",
      },
    ];
  }

  // Every answer lands through the pick's own handler — the same
  // functions the controls call, with the same arguments a tap
  // passes. The walk adds no write path of its own.
  const handleVoiceApply = (question, option) => {
    if (question.id === "profile") selectProfile(option.value);
    else if (question.id === "angle") handleAnglePick(option.value);
    else if (question.id === "goal") handleGoalPick(option.value);
    else if (question.id === "template") handleTemplatePick(option.value);
    else if (question.id === "photo") applyVoicePhotoPick(option.asset);
    else if (question.id === "camera") applyCameraSetup(option.value);
    else if (question.id === "voice") applyVoiceMode(option.value);
    else if (question.id === "energy") applyEnergy(option.value);
    else if (question.id === "backdrop") applyBackdropMode(option.value);
    else if (question.id === "demo") applyBackdropDemoPick(option.asset);
    else if (question.id === "location") pickScenePart("location")(option.value);
    else if (question.id === "wardrobe") pickScenePart("wardrobe")(option.value);
    else if (question.id === "review") {
      if (option.value === "make") handleVoiceMakeIt();
      else setVoiceWayOn(false);
    }
  };

  // "Make it" is the render panel's own Generate — the same button
  // the founder clicks, found where the panel stands and clicked
  // once the render half is in view. The walk fires nothing of its
  // own: the panel's gates decide, exactly as they do for a tap.
  const handleVoiceMakeIt = () => {
    setReviewTab("render");
    requestAnimationFrame(() => {
      document.querySelector('[data-testid="render-generate-button"]')?.click();
    });
  };

  // A step's questions all answered: the walk hands back to the
  // wizard, which moves the way its own states allow.
  const handleVoiceExhausted = () => {
    if (voiceStepKey === "angle") {
      setStep(STEPS.findIndex((s) => s.key === "review"));
    }
  };

  // The two generations the walk waits on, fired by voice: the
  // tailored templates when the template question stands empty
  // (the sticky bar's own action, run once per standing), and the
  // plan when Review stands without one (the bar's Generate your
  // plan, under its own gates). Each fires through the standing
  // handler, once, and the bar's waiting face carries the wait.
  const voiceTailorTriggerRef = useRef(false);
  useEffect(() => {
    if (!voiceWayOn || voiceStepKey !== "angle") return;
    if (recommendationsVisible) {
      voiceTailorTriggerRef.current = false;
      return;
    }
    if (angle && objective && profileId && !tailoring && !voiceTailorTriggerRef.current) {
      voiceTailorTriggerRef.current = true;
      runTailoring(false);
    }
    // The trigger reads the standing flight state; its deps are
    // the conditions that arm it, named once each.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [voiceWayOn, voiceStepKey, angle?.id, objective, profileId, tailoring, recommendationsVisible]);

  const voicePlanTriggerRef = useRef(false);
  useEffect(() => {
    if (!voiceWayOn || voiceStepKey !== "review") return;
    if (project?.script_version) {
      voicePlanTriggerRef.current = false;
      return;
    }
    // No shape answer stands before this trigger any more
    // (Dec 16 2026): the walk asked the Shape question here
    // until the app took the form over — the plan the trigger
    // fires resolves the shape itself, so nothing is owed
    // before it and no pending shape save can be outrun.
    if (
      canGenerate &&
      effectiveObjective &&
      angle &&
      !busy &&
      !planFailed &&
      !voicePlanTriggerRef.current
    ) {
      voicePlanTriggerRef.current = true;
      handleGeneratePlan();
    }
    // Same arming pattern as the tailoring trigger above.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [voiceWayOn, voiceStepKey, project?.script_version, canGenerate, effectiveObjective, angle?.id, busy, planFailed]);

  function renderStep() {
    // The profile seat: the old first step's whole body, standing now at
    // the head of the merged step — the picker tiles with the inline
    // draft approval under them, exactly as that step rendered them.
    const renderProfileSeat = () => {
      // The gate and the explanation come from one place, so the picker can
      // never become permissive while still claiming it excludes the rest.
      const { approved, unapproved } = partitionProfiles(profiles);
      return (
        /* Titled like every other step. Title only, no description: the
           rail's own sentence names the one thing to do here, and a second
           sentence restating it is the duplication step 3's title-only shell
           already avoids. */
        <div className="space-y-7">
          {approved.length === 0 ? (
            <EmptyState
              icon={Briefcase}
              title="No approved App Profile"
              description={describeEmptySelection(profiles)}
              action={
                <Button variant="accent" asChild>
                  <Link to="/brand">Create an App Profile</Link>
                </Button>
              }
            />
          ) : (
            /* The nested box is the Review step's inset panel, not a capped
               tile: one eyebrow, one line of helper copy, then the choice.
               A 20rem tile inside a full-width card read as a different kind
               of control from the "Still missing" panel two steps later, so
               the same shell now carries both. The rows stay full width
               because the app list is the panel's content, not a gallery. */
            <div className="inset-panel space-y-4" data-testid="app-profile-picker">
              <GroupLabel icon={ListChecks}>Choose an app</GroupLabel>
              <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                {approved.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    aria-pressed={profileId === p.id}
                    onClick={() => selectProfile(p.id)}
                    className={`card-pickable row-pad w-full rounded-xl border text-left ${
                      profileId === p.id
                        ? "border-[color:var(--indigo-35)] bg-[color:var(--indigo-6)]"
                        : "border-[color:var(--hairline)]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-display text-sm font-semibold">{p.brand_name}</span>
                      {profileId === p.id && <Check className="h-4 w-4 text-[color:var(--brand-indigo)]" />}
                    </div>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {p.app_category || p.niche || "Category not set"}
                    </p>
                  </button>
                ))}
              </div>
            </div>
          )}

          {unapproved.length > 0 && (
            <div className="inset-panel" data-testid="unapproved-profiles-panel">
              <div className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
                <div className="min-w-0 flex-1">
                  <GroupLabel>
                    {describeUnapprovedCount(unapproved.length)}
                  </GroupLabel>
                  <p className="mt-1 text-sm text-muted-foreground" data-subtitle="">
                    Draft profiles need review before a video can use them.
                  </p>
                  {/* The review happens here now: each draft shows the facts
                      its approval will be judged on, and the approve button
                      sits under them. Nothing about the approval weakened —
                      the same endpoint refuses a half-filled profile and
                      names the gaps, which land under that profile below. */}
                  <div className="mt-4 space-y-3">
                    {unapproved.map((p) => (
                      <div
                        key={p.id}
                        className="row-pad space-y-3 rounded-xl border border-[color:var(--hairline)]"
                        data-testid={`unapproved-profile-${p.id}`}
                      >
                        <div className="flex flex-wrap items-baseline justify-between gap-2">
                          <span className="font-display text-sm font-semibold">{profileLabel(p)}</span>
                          <span className="text-xs text-muted-foreground">
                            {p.app_category || p.niche || "Category not set"}
                          </span>
                        </div>
                        <dl className="space-y-1.5">
                          {profileApprovalFacts(p).map((fact) => (
                            <div key={fact.label} className="flex flex-wrap gap-x-2 text-sm">
                              <dt className="font-semibold text-muted-foreground">{fact.label}:</dt>
                              <dd className={fact.value ? "" : "text-muted-foreground"}>
                                {fact.value || "Not filled in yet"}
                              </dd>
                            </div>
                          ))}
                        </dl>
                        {approveErrors[p.id] && (
                          <div className="space-y-2">
                            <p role="alert" className="text-sm text-destructive-text" data-testid={`inline-approve-error-${p.id}`}>
                              {approveErrors[p.id]}
                            </p>
                            <Button variant="secondary" size="sm" asChild>
                              <Link to="/brand">Fill the gaps in App Profile</Link>
                            </Button>
                          </div>
                        )}
                        <Button
                          variant="accent"
                          size="sm"
                          disabled={Boolean(approvingProfileId)}
                          busy={approvingProfileId === p.id}
                          onClick={() => handleInlineApprove(p)}
                          data-testid={`inline-approve-profile-${p.id}`}
                        >
                          <ShieldCheck className="h-3.5 w-3.5" />
                          {approvingProfileId === p.id ? "Approving" : "Approve for video"}
                        </Button>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      );
    };

    // The audience body: the old second step's whole body, standing now
    // under the profile seat inside the merged step.
    const renderAngleBody = () => {
      /* The four picks that finish this screen, in the order they appear. All
         panels stay mounted — these guide and jump, they never hide a required
         pick, so the founder can always scroll and see everything.

         This is a caption row, not a second progress bar. The wizard nav above
         is the only row wearing pill chrome now, because the two rows shared
         it: a dashed ring meant "not started" in both, an indigo ring meant
         "done" in both, and four finished picks read as four more step pills
         stacked under the three real ones. The ticks, the order and the
         click-to-scroll targets all stay; only the pill frame goes, so the nav
         owns that language and this row reads as what it is — the four things
         that finish the screen in view. */
      // Template and photo read the resolved row, never the raw id: a stale
      // ?template= link counted here once ticked the screen "4 of 4 done"
      // while the step below it read blocked — see effectiveTemplateId.
      const substeps = [
        { key: "angle", label: "Angle", done: Boolean(angleId), target: "substep-angle" },
        { key: "goal", label: "Goal", done: Boolean(objective), target: "substep-goal" },
        { key: "template", label: "Template", done: Boolean(template?.id), target: "substep-template" },
        { key: "photo", label: "Photo", done: Boolean(template?.id) && missingIdentity.length === 0, target: TEMPLATE_PHOTO_ID },
      ];
      const substepsDone = substeps.filter((s) => s.done).length;

      return (
        /* The step's blocks stand at the ladder's 28px like every
           other step's stack (Dec 15 2026, Kasra's order — the
           spacing scale's second pass; this stack alone still
           stood at the inside-one-block 12px). */
        <div className="space-y-7">
          <div className="space-y-7" data-testid="audience-goal-step">
            {/* The caption names the scope the nav cannot: these four are one
                screen, not four more steps. No eyebrow — the section heading
                directly above is already an uppercase kicker, and two stacked
                kickers would read as two headings for one row. */}
            <div className="space-y-2">
              <p className="text-xs text-muted-foreground" data-testid="audience-substeps-caption">
                On this screen · {substepsDone} of {substeps.length} done
              </p>
              <div className="flex flex-wrap items-center gap-1" data-testid="audience-substeps" aria-label="What finishes this screen">
                {substeps.map((s, i, all) => {
                  const current = !s.done && all.slice(0, i).every((p) => p.done);
                  return (
                    <button
                      key={s.key}
                      type="button"
                      onClick={() => scrollToSubstep(s.target)}
                      aria-label={s.done ? `${s.label}: done` : current ? `${s.label}: up next` : `${s.label}: not started`}
                      aria-current={current ? "step" : undefined}
                      data-testid={`audience-substep-${s.key}`}
                      data-state={s.done ? "done" : "todo"}
                      className={`tap-chip inline-flex items-center gap-1.5 rounded-full px-2 py-1 text-xs font-semibold transition-colors hover:bg-[color:var(--indigo-8)] ${
                        s.done
                          ? "text-foreground"
                          : "text-muted-foreground hover:text-foreground"
                      }`}
                    >
                      {s.done ? (
                        <Check className="h-3 w-3 text-[color:var(--brand-indigo)]" aria-hidden="true" />
                      ) : (
                        <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full border border-current opacity-60" />
                      )}
                      {s.label}
                    </button>
                  );
                })}
              </div>
            </div>
            {/* No description on this shell. It carried one three times over:
                the progress rail's own sentence above it, and the angle's hint
                below it, both named the same instruction. The rail's sentence is
                gone now too, and what remains here is text specific to what is
                on screen — the angle you picked, and the goals ranked for it.

                The angle is required: the strategy and the render are built
                around it, so a video without one is the generic framing this
                step exists to prevent. Each block on this step is its own
                bordered card so the picker and the goal list
                read as separate organized units. */}
            <div id="substep-angle" className="scroll-mt-4">
            <AngleSelector
              angles={angles}
              angleId={angleId}
              onSelect={handleAnglePick}
              generating={generatingAngles}
              error={angleError}
              onGenerate={handleGenerateAngles}
              onRegenerate={handleRegenerateAngles}
              objective={objective}
              sessionFresh={anglesSessionFresh}
              hookLine={project?.hook_line || ""}
              notice={angleRegenNotice}
              onDismissNotice={angleRegenNotice ? clearAngleRegenNotice : null}
              cameraSetup={savedCameraSetup}
            />
            </div>

            {/* Visual & audio direction lives on this step (ADR 0220)
                and leads its decision flow (Kasra's order, Nov 28
                2026, approved from a mock): the goal and the
                direction picks feed the tailored template, so they
                are decided before it is generated — the section
                opens with the goal and stands the direction picks
                under it. The Generate tailored templates button
                stood last inside the section until Kasra ordered
                it out (Dec 2 2026); the wizard's sticky bar
                carries the tailoring click on this step now.
                Placement only: the picks, their wiring and the
                template payload are exactly as before, and
                direction is still chosen before the plan exists,
                so the plan is written already respecting it. The
                goal stays downstream of the angle: before an angle
                exists the picker renders just its waits marker and
                the goal block stays hidden, rather than wrapping
                an empty marker in a panel (the stray empty box the
                old standalone goal panel once made). */}
            <Disclosure
              testId="visual-audio-direction"
              detailsClassName="group inset-panel space-y-7"
              summaryClassName="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2 [&::-webkit-details-marker]:hidden"
              summary={
                <GroupLabel icon={AudioLines}>Visual &amp; audio direction</GroupLabel>
              }
            >
              <div id="substep-goal" className={angle ? "scroll-mt-4 space-y-4" : "hidden"}>
              {angle && facetsError && (
                <p className="text-sm text-destructive-text" role="alert">
                  {facetsError}{" "}
                  <button type="button" className="underline" onClick={loadFacets} data-testid="goal-options-retry">
                    Try again
                  </button>
                </p>
              )}
<AngleGoalPicker
              angle={angle}
              value={objective}
              onPick={handleGoalPick}
              options={objectiveOptions}
              recommendations={recommendedObjectives}
              outcomes={objectiveOutcomes}
              fitReasons={objectiveFitReasons}
              objectiveEvidence={objectiveEvidence}
              pairEvidence={pairEvidence}
              verdictObjectiveEvidence={verdictObjectiveEvidence}
              suggestions={angle?.goal_suggestions}
              liveGoals={liveGoals}
              onGenerate={handleGenerateGoals}
              generating={liveGoalsLoading}
              generationError={liveGoalsError}
              onRegenerate={handleRegenerateGoals}
              regenerating={cyclingGoals}
            />
              {/* No goal rating (ADR 0124): per-element thumbs stopped
                  teaching generation — the whole-video verdict in
                  History is the one feedback that steers now. */}
              </div>
              {/* All six direction groups stand on one row
                  (Dec 2 2026, Kasra's order): Camera setup, Voice,
                  Backdrop, Location, Moment and Wardrobe — the
                  reusable .section-trio.section-sext lays the
                  section's six areas in six equal columns with a
                  hairline between them on wide widths and stacks
                  them on narrow ones. The section card itself is
                  untouched and the row adds no container around
                  them — it is a layout, not a section. The groups
                  stood as two .section-pairs before (ADR 0360,
                  ADR 0362); their picks, their wiring and their
                  order are exactly as the pairs held them. The
                  Moment group that joined last (Dec 4 2026) left
                  the row again on Kasra's order (Dec 5 2026): its
                  pool came from the whole app profile and visibly
                  clashed with the picked angle, so Create carries
                  no Moment pick — the angle's own moment leads the
                  plan, and HookSnap's Moment pick stands untouched.
                  ADR 0362: the direction groups carry no
                  descriptive lines at all — no subtitle under the
                  title, no copy under the picks — and every group
                  heading wears the one GroupLabel face, Voice's
                  own, icon at the left.
                  ADR 0363: the title's Optional chip is gone too —
                  the section explains itself, and the chip only
                  repeated what the empty picks already say.
                  While the demo stands behind the character the
                  row carries four groups, not five (Dec 4 2026,
                  Kasra's order): the Location group leaves the
                  row whole (its pick is unused in that mode —
                  see the group's own note below), and the row
                  re-spells itself with the quad's four equal
                  columns on the same mechanism, so no empty
                  cell stands where Location stood. Dec 9 2026
                  (Kasra's order): the Energy group joins the
                  row beside Voice in both modes, so the counts
                  stand at five groups with the demo (the quint)
                  and six with the place (the sext). Later the
                  same day (Kasra's order, the combined round):
                  the Clothing for block leaves the wardrobe
                  column it was stacked in and stands as its own
                  group beside Wardrobe — one more group in both
                  modes — and the Camera setup group leaves the
                  row whole while the demo stands (the backdrop
                  forces the fixed camera then; see the group's
                  own note below), so the counts stand at seven
                  groups with the place (the sept) and five with
                  the demo (the quint), at the unified smaller
                  toggle size the same round sets, with no
                  overlap at the row's widths.
                  The two-row split (Dec 15 2026, Kasra's order,
                  approved from a mock): the one row crowded —
                  seven groups on the sept left five of the seven
                  values cut off on his screen and the Clothing
                  for heading wrapped to two lines — so the
                  groups now stand on TWO rows of the quad, the
                  section's own space-y-7 ladder rung between
                  them: Camera setup, Voice, Energy and Backdrop
                  on the first row; Location, Clothing for and
                  Wardrobe on the second, its fourth seat open,
                  so both rows share the one column width and
                  every value stands whole. No row wears a name —
                  the section's one heading stands over both
                  (Kasra's ruling on the mock). In the demo mode
                  the same two rows stand with the groups that
                  mode carries: Voice, Energy and Backdrop above,
                  Clothing for and Wardrobe below. The sept and
                  quint spellings stand in the stylesheet for the
                  record, like the sext; no row here wears them
                  now. The picks, their wiring and their order
                  are exactly as the one row held them. */}
              {/* The unified selection design (Dec 11 2026):
                  the row stands inside PickRow, whose polished
                  fading dividers separate the columns. No line
                  stands under the row (Kasra's order, Dec 12
                  2026): a pick's value lives only inside its
                  own drop-down. */}
              <PickRow rowClassName="section-trio section-quad">
              {backdropModeValue !== "demo" && (
              <div className="space-y-2">
                <GroupLabel icon={Camera} className="pick-head">Camera setup</GroupLabel>
                {/* The unified slider (Kasra's order, Nov 27 2026):
                    the setups are the slider's stops — handheld
                    selfie, fixed camera. A fourth stop, the app's
                    choice (resolved per angle at generation), stood
                    first until Kasra ordered the App's choice stop
                    removed from every toggle (Nov 28 2026), and a
                    third, Walking, stood between them until he
                    ordered it removed too (Dec 2 2026); a project
                    still stored with either reads as handheld, its
                    old fallback. The knob rests on the setup that
                    will render while no pick stands (the same
                    unpicked face the voice slider keeps), a tap or
                    drag earning the pick through the same draft
                    edit the buttons used.
                    The group stands only while the place stands
                    (Kasra's order, Dec 9 2026): with the demo
                    behind the character the backdrop forces the
                    fixed camera — the app behind her is the proof
                    and must stay readable and steady — so a live
                    camera pick would promise a choice the render
                    overrides. The group is not rendered at all
                    in that mode, hidden, not greyed, on the
                    Location group's own pattern below; hiding is
                    render-only, the stored pick is never cleared
                    or rewritten, and flipping the backdrop off
                    brings the group back with its pick intact,
                    the renders following the setup again. */}
                <PickDropDown
                  options={[
                    { value: "handheld", label: "Handheld selfie" },
                    { value: "fixed", label: "Fixed camera" },
                  ]}
                  current={editPick("camera_setup", "handheld")}
                  restValue={editValue("camera_setup", "handheld")}
                  dataValue={editValue("camera_setup", "handheld")}
                  onChange={applyCameraSetup}
                  disabled={busy}
                  testId="camera-setup"
                  ariaLabel="Camera setup"
                  note="How the shot is held — in her hand as a selfie, or on a fixed camera."
                />
              </div>
              )}
              {/* The voice pick (ADR 0246) sits with the movement and
                  direction controls: the character talks, or stays
                  silent and TikTok's text-to-speech carries the
                  lines. It is a render-time pick — the plan's words
                  never move — so it saves through the same draft
                  edit as the camera setup above it. Inside the pair
                  the divider is the pair's own, so this block no
                  longer carries the stacked border. ADR 0362: this
                  section carries no descriptive lines. The
                  control's text-to-speech handover note is
                  removed whole on every surface (Kasra's order,
                  Nov 27 2026) — it duplicated the silent pick. */}
              <div className="space-y-2">
                <VoiceModeControl
                  value={editValue("voice_mode", "talking")}
                  pickedValue={editPick("voice_mode", "talking")}
                  asSlider
                  onChange={applyVoiceMode}
                  disabled={busy}
                  voiceSource={editValue("voice_source", "model")}
                  voiceSourcePicked={editPick("voice_source", "model")}
                  onVoiceSourceChange={applyVoiceSource}
                  hasSavedVoice={Boolean(profiles.find((p) => p.id === profileId)?.voice_id)}
                />
              </div>
              {/* The Energy pick (Kasra's order, Dec 9 2026)
                  stands beside the Voice pick it belongs with:
                  how alive she is on screen, in her voice, face,
                  hands and body. A render-time pick like the
                  voice — the plan's words never move — saving
                  through the same draft edit and resting on
                  Lively, the middle stop. */}
              <div className="space-y-2">
                <EnergyControl
                  value={editValue("energy", "lively")}
                  onChange={applyEnergy}
                  disabled={busy}
                />
              </div>
              {/* The backdrop pick (Dec 2 2026, Kasra's order): what
                  stands behind the presenter — the scene's place, as
                  always, or the founder's own demo clip playing
                  behind her. It stands beside the Voice pick, in the
                  direction row, because it is a render-time
                  pick like the voice: the plan's words never move,
                  and it saves through the same draft edit. Its face
                  is one on/off toggle (Kasra's order, later the same
                  day — it stood as a two-stop slider first): off is
                  "Real place behind the character", on is "App demo
                  behind the character" (both wordings settled by
                  Kasra, Dec 2–3 2026 — the name says "character",
                  never a pronoun), and the pick's name beside the
                  switch says which stands; the switch's accessible
                  name carries the same wording as the state shown. With the demo on, the demo picker stands
                  under the row at the section's full width — which
                  demo (picked BEFORE the render, from this app's
                  screen recordings) — because the render is made
                  against a flat magenta screen and the demo is
                  composited behind her when it lands. Her size, her
                  position and the demo's fit stood as picks beside
                  the picker until Kasra removed them the same day:
                  the founder cannot preview what a pick would look
                  like, so the composite carries one built-in
                  default. Wardrobe options are read under the pick
                  too: magenta-family outfits leave the list while
                  the demo stands. */}
              <div className="space-y-2">
                <GroupLabel icon={Layers} className="pick-head">Backdrop</GroupLabel>
                {/* The unified selection design (Dec 11 2026):
                    the on/off switch this pick wore since Dec 2
                    2026 gives way to the one drop-down button —
                    the button shows the standing wording, its
                    menu the two states in the same words, and
                    the pick itself (place/demo through
                    applyBackdropMode) is untouched. */}
                <PickDropDown
                  options={[
                    { value: "place", label: "Real place behind the character" },
                    { value: "demo", label: "App demo behind the character" },
                  ]}
                  current={editValue("backdrop_mode", "place")}
                  onChange={applyBackdropMode}
                  disabled={busy}
                  testId="backdrop-mode"
                  ariaLabel="Backdrop"
                  note="What stands behind the presenter — the place itself, or your app demo playing behind her."
                />
              </div>
              </PickRow>
              {/* The second row of the split (Dec 15 2026,
                  Kasra's order): Location, Clothing for and
                  Wardrobe stand here on the same quad, the
                  fourth seat open, under the section's one
                  heading — the row wears no name of its own. */}
              <PickRow rowClassName="section-trio section-quad">
              {/* Location stands fourth in the row and Wardrobe
                  closes it (Moment between them since Dec 4
                  2026): each group wears the
                  unified GroupLabel heading through
                  DirectionSelect's labelIcon, the umbrella
                  "Location & wardrobe" heading and the block's two
                  descriptive sentences are gone (ADR 0362). The
                  conditional notes stay with the pick they
                  belong to — the saved-place warnings under
                  Location — and
                  a refresh error still names itself below the
                  row. (The plan-default line that stood under
                  Wardrobe is removed whole, Kasra's order,
                  Dec 12 2026: it carried the plan's whole
                  direction sentence, not the toggle's own
                  value, so it sat outside its designated UI
                  like the shared info line the same order
                  removes.)
                  The Location group stands only while the place
                  stands (Dec 4 2026, Kasra's order): with the
                  demo behind the character, the render is made
                  against the flat magenta screen and the place
                  never enters it, so a live pick would promise
                  a choice the render ignores. The group is not
                  rendered at all in that mode — hidden, not
                  greyed — and hiding is render-only: the stored
                  place is never cleared or rewritten here, and
                  flipping the toggle off brings the group back
                  with its pick intact. */}
              {backdropModeValue !== "demo" && (
              <div className="space-y-2">
                <DirectionSelect
                  id="review-location-direction"
                  testId="review-location-direction"
                  label="Location"
                  labelIcon={MapPin}
                  value={dirSel.location}
                  onPick={pickScenePart("location")}
                  options={directionOptions?.location}
                  placeholder="Choose a Location…"
                  disabled={busy}
                  refresh={refreshProps("location", "review-location-refresh")}
                  asSlider
                  info="Where the presenter is filmed — the scene is built around the place you pick."
                />
                {directionLocationIneligible && (
                  <p className="text-sm text-muted-foreground" data-testid="direction-location-ineligible">
                    Your saved place, &lsquo;{String(editValue("location", "")).trim()}&rsquo;, is
                    not offered for a fixed camera. Pick an indoor location from the
                    list — the plan is written from the pick saved here.
                  </p>
                )}
              </div>
              )}
              <div className="space-y-2">
                {/* The wearer pick stands above the clothing
                    options in the wardrobe section itself
                    (Kasra's order, Dec 8 2026): it steers which
                    outfits are offered and nothing else, and
                    changing it clears the wardrobe pick in the
                    same save (the server's re-deal), so the
                    options beside it re-deal to the new setting
                    on the spot. Since the combined round
                    (Kasra's order, Dec 9 2026) the pick stands
                    as its OWN group in the row, beside the
                    Wardrobe group — no longer stacked over the
                    clothing options in the wardrobe column —
                    one line, same height, no text changed. */}
                <WardrobeWearerControl
                  testId="review-wardrobe-wearer"
                  value={editValue("wardrobe_wearer", "")}
                  disabled={busy}
                  onChange={(value) => dispatchDraft({ type: "edit-field", field: "wardrobe_wearer", value, omitDefault: true, fallback: "" })}
                />
              </div>
              <div className="space-y-2">
                <DirectionSelect
                  id="review-wardrobe"
                  testId="review-wardrobe"
                  label="Wardrobe"
                  labelIcon={Shirt}
                  value={dirSel.wardrobe}
                  onPick={pickScenePart("wardrobe")}
                  options={directionOptions?.wardrobe}
                  placeholder="Choose wardrobe…"
                  disabled={busy}
                  refresh={refreshProps("wardrobe", "review-wardrobe-refresh")}
                  asSlider
                  info="What the presenter wears — the options are offered against the place you picked."
                />
              </div>
              </PickRow>
              {/* The demo picker keeps the section's full
                  width under the row: it stood at full width
                  under the Backdrop pick while the pick sat in
                  its own block, and the one-row layout does not
                  squeeze it into the pick's column — the same
                  picker, the same wiring, the block's own top
                  hairline against the row above it. The size,
                  position and fit picks that stood beside it
                  are removed (Dec 2 2026, Kasra's reversal):
                  the composite carries one built-in default. */}
              {editValue("backdrop_mode", "place") === "demo" && (
                <div className="space-y-3 divider-fade pt-3">
                  <div className="space-y-2">
                    <GroupLabel icon={Clapperboard}>Demo clip</GroupLabel>
                    <Button
                      variant="secondary"
                      className="w-full gap-1.5"
                      onClick={() => setBackdropPickerOpen(true)}
                      disabled={busy}
                      data-testid="backdrop-demo-pick"
                    >
                      <Clapperboard className="h-3.5 w-3.5" />
                      {backdropDemoAssetId
                        ? (backdropDemoLabel || "Demo picked — tap to change")
                        : "Pick the demo clip"}
                    </Button>
                  </div>
                  <BackdropDemoPicker
                    open={backdropPickerOpen}
                    profileId={profileId}
                    selectedAssetId={backdropDemoAssetId}
                    onPick={applyBackdropDemoPick}
                    onClose={() => setBackdropPickerOpen(false)}
                  />
                </div>
              )}
              {refreshError && (
                <p role="alert" data-testid="direction-refresh-error" className="text-sm text-red-600">
                  {refreshError}
                </p>
              )}
              {/* The "What will render" preview that stood here is
                  removed whole (ADR 0367, Kasra's order folding into
                  this build): heading, Scene and Voice readouts and
                  subtitle alike. It was display only — a readout of
                  the draft's saved direction — so nothing about the
                  save, the plan or the render changes with it gone. */}
              {/* Nothing starts on the goal pick — no powered generation and
                  no ranked read: every template request waits for a click
                  (ADR 0098). One reflexive tap on a neighbouring goal must
                  cost exactly nothing. The click is the wizard's sticky
                  bar button now (Kasra's order, Dec 2 2026): the large
                  Generate tailored templates button that stood last
                  inside this section is removed, and the bar carries
                  the tailoring on this step under the same testid —
                  the same runTailoring call, the same busy face
                  (Tailoring your template, with its looping sweep),
                  so tailoring still runs solely from that click, and
                  switching goals still never starts it. */}
            </Disclosure>

            {/* Angle, goal, template and photo share one step now: the angle
                picker above, the goal it ranks, then the templates filtered
                below it. No step change between choosing and seeing what the
                choice ranks. */}
            {/* No guidance line stands here (Dec 16 2026, Kasra's
                order): a "Pick a goal — tailored templates are one
                click away." line stood at this seat and repeated
                the sticky bar's own pill ("Pick a goal — the
                templates rank for it."), two near-same lines telling
                the founder to pick a goal at the bottom of one step.
                The bar's pill is the one voice for the next step;
                nothing stands above it saying it again. */}
            {/* The flight owns the screen: the sticky bar's button is the
                only narrator while tailoring runs (its looping sweep
                carries the wait), and the cards wait for it to settle — a
                half-set is not a ranked set. No count line, no second
                spinner. */}
            {tailorError && !tailoring && (
              <p className="text-sm text-muted-foreground">{tailorError}</p>
            )}
            {templateId && !template && templatesLoaded && recKey === recRequestKey && (
              // The pick names nothing the lists carry — a stale ?template=
              // link or a draft adopted from a deleted row. The step stays
              // blocked, the sync above never sends it, and the red button on
              // Review names the way back, so this only has to say what
              // happened rather than leave a step that cannot proceed and
              // will not say why.
              <p className="text-sm text-muted-foreground" data-testid="template-gone-notice">
                That template is no longer available — pick another below.
              </p>
            )}
            {/* The flight owns the screen: the status below is the only
                narrator while tailoring runs, and the cards (or their
                empty-state) wait for it to settle — a half-set is not a
                ranked set. */}
            {objective && !tailoring && recommendationsVisible && visibleRecommendations.length === 0 && (
              <div className="inset-panel">
                <p className="text-base">No templates recommended for this app yet.</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  {recError
                    ? `Ranking failed (${recError}).`
                    : "Nothing ranked for this profile and goal."}
                </p>
              </div>
            )}
            {objective && !tailoring && recommendationsVisible && visibleRecommendations.length > 0 && (
              // Layout reset: the template area's heading and its
              // regenerate link start at the step's inset like
              // everything else in the app; the template grid
              // below keeps the step's full width, as before.
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-2">
                  <GroupLabel icon={Target}>
                    {tailoredReady ? "Tailored template for this app" : "Recommended templates"}
                  </GroupLabel>
                  {/* ADR 0382: the templates Regenerate stands as an
                      icon + text link beside its heading, not as a
                      pill on its own row under it. Dec 9 2026
                      (Kasra's order, superseding the face): the
                      shared refresh icon button stands here now —
                      the icon alone, its name in its label, the
                      fresh-set explanation kept as its title. */}
                  {profileId && objective && (
                    <RefreshIconButton
                      label="Regenerate templates"
                      testId="regenerate-templates-button"
                      refreshing={tailoring}
                      onClick={() => runTailoring(true)}
                      title="Replace this goal's tailored templates with a fresh set"
                    />
                  )}
                </div>
                {/* Shared fit notes, read once: the scorer reasons per factor
                    (goal, category, angle kind), so every card in this set can
                    earn identical bullets. Repeating those on each card turned
                    evidence into wallpaper, so the server hoists notes every
                    visible card shares and each card keeps only what
                    differentiates it. Renders only when the server sent shared
                    notes — older stubbed responses without the keys read as
                    before, per card.

                    The section reads ONE of them: the strongest, which is
                    first because the server sorts reasons by weight. That
                    single note answers why this set ranks at all, which is the
                    section's whole job. The rest are echoes of input the
                    founder just gave (their app's category, an "open to anyone"
                    tiebreak) and cost a line each above a grid they came to
                    pick from — this block used to run six sentences and ~90
                    words, longer and louder than the cards it summarised.
                    The other limits stay, as their own lines: each one changes
                    what the founder has to do (a draft that is not approved
                    yet). The character-reference need is not among them —
                    the photo section below owns that ask, each card already
                    states the look comes from the uploaded photo, and
                    generation blocks without it, so a header line only
                    repeated the step back to the founder (headerLimitations
                    does the dropping). "Bounded by" is not among them
                    any more — those claims bound the ANGLE, and the picked
                    angle's panel states them directly above this list. */}
                {(sharedFit.reasons.length > 0 || headerLimitations.length > 0) && (
                  <div className="space-y-1 text-sm text-muted-foreground" data-testid="templates-shared-fit">
                    {sharedFit.reasons.length > 0 && (
                      <p data-testid="templates-shared-reason">{sentenceCase(sharedFit.reasons[0])}</p>
                    )}
                    {headerLimitations.length > 0 && (
                      <ul className="space-y-1">
                        {headerLimitations.map((limitation, i) => (
                          <li
                            key={`sl-${i + 1}`}
                            className="flex items-start gap-1.5 leading-relaxed"
                          >
                            <span aria-hidden="true" className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-current opacity-60" />
                            <span>{sentenceCase(limitation)}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
                {comparisonText && (
                  <p className="text-sm text-muted-foreground" data-testid="template-comparison">{comparisonText}</p>
                )}
                {/* Exactly three template cards (ADR 0096): one row, no "show
                    more", and the grid matches the count. */}
                <div id="substep-template" className="grid scroll-mt-4 grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3" data-testid="templates-grid">
                {visibleRecommendations.slice(0, 3).map((r, i) => (
                  <div key={r.template.id} className="min-w-0">
                    <RecommendationCard
                      r={r}
                      index={i}
                      selected={templateId === r.template.id}
                      onSelect={() => handleTemplatePick(r.template.id)}
                    />
                  </div>
                ))}
                </div>
              </div>
            )}

            {/* No picked-template detail panel (ADR 0296): the box that
                restated the picked card — its name, category, Suggested
                badge, piece length and middle, plus the photo jump — is
                removed at Kasra's order. The selected card in the grid
                above is the pick's whole statement, and the photo section
                stands immediately below. */}

            {/* No template rating (ADR 0124): per-element thumbs stopped
                teaching generation — the whole-video verdict in History
                is the one feedback that steers now. */}

            {/* Presentational: the photo section only renders once a template
                is picked, so the studio never shows a blank section waiting
                for a template that was never selected. The empty-text state
                ("Pick a template above first") was removed — with no template
                there is nothing to attach a photo to, so the section is hidden
                entirely rather than showing a blank label. The control itself
                is PresenterPhotoControl in SelectionPanels (Part 3): the page
                keeps the template-picked condition and the project writes,
                the panel owns the markup and the anchor id. */}
            {templateId && (
              <PresenterPhotoControl
                key={project?.id || profileId}
                project={project}
                profileId={profileId}
                busy={busy}
                flat
                onEnsureProject={ensureProject}
                onProjectChanged={(fresh) => receiveProject(fresh || project)}
                onRefreshProject={() => {
                  // Re-read the project's attached assets so the picker updates.
                  // Silent on failure: the pre-change project is still valid.
                  api.getStudioProject(project.id).then(receiveProject).catch(() => {});
                }}
                onProjectAssetsChanged={(assets, confirmed) => receiveProject({ ...project, ...confirmed, assets })}
              />
            )}
          </div>
        </div>
      );
    };

    if (step === 0) {
      // The merged step: the profile seat at the head, then the audience
      // body under it. Until an approved profile stands picked the body
      // stands dimmed and inert under the lock line (Kasra's approved
      // mock, Case B) — the pick is the gate, and nothing below it can be
      // touched before it. Once a profile stands picked the body stands
      // live exactly as the old second step stood (Case A).
      return (
        <div className="space-y-7">
          {renderProfileSeat()}
          {!profileId && (
            <div
              className="inset-panel flex items-center gap-2 text-sm text-muted-foreground"
              data-testid="audience-profile-locked"
            >
              <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Locked — approve an app profile above to unlock{" "}
                <strong className="font-semibold">Audience & template</strong>.
              </span>
            </div>
          )}
          <div className={profileId ? undefined : "pointer-events-none opacity-45"}>
            {renderAngleBody()}
          </div>
        </div>
      );
    }

    if (step === 1) {
      return (
        <div className="space-y-7">
        {/* The two halves of this step, once a plan exists to read. Before
            that the plan states below (failed / generating / missing) are the
            whole step and there is nothing to render yet, so no tabs. */}
        {scriptVersion > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <div
              className="inline-flex items-center gap-1 self-start rounded-xl border border-[color:var(--hairline)] bg-[color:var(--indigo-6)] p-1"
              role="tablist"
              aria-label="Review sections"
            >
              {[
                { key: "plan", label: "Read the plan" },
                { key: "render", label: "Render & result" },
              ].map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  role="tab"
                  aria-selected={effectiveReviewTab === tab.key}
                  onClick={() => setReviewTab(tab.key)}
                  data-testid={`review-tab-${tab.key}`}
                  className={`rounded-lg px-3 py-1.5 text-sm font-semibold transition-colors ${
                    effectiveReviewTab === tab.key
                      ? "bg-[color:var(--indigo-15)] text-foreground shadow-[var(--shadow-xs)]"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>
        )}
        {/* The Opening Tools stand in the plan area's pick row
            (Kasra's order, Dec 11 2026, from his live
            screenshots): Create's hook picks area is this seat,
            so the tools stand here ahead of every plan state
            below, all four of them, in the row form, and no
            line stands under the row (Kasra's order, Dec 12
            2026). The row stands only on the plan tab: the
            render tab is not its home. (The Shape pick stood
            beside the tools here from Dec 4 2026 until Dec 16
            2026, when the app took the hook's form over — the
            tools carry the row alone now, on the pair spelling
            the row has always worn.) */}
        <div className={effectiveReviewTab === "plan" ? "" : "hidden"}>
          <PickRow rowClassName="section-pair">
            <OpeningToolsControl
              inRow
              testId="create-opening-tools"
              tools={openingTools}
              onChange={applyOpeningTools}
              disabled={busy}
            />
          </PickRow>
        </div>
        {!project?.script_version && planFailed && !busy ? (
          /* A plan attempt ran and failed. The page-level error above says why;
             this offers the retry. Manual and enabled: nothing fires on its
             own (ADR 0122), so the retry is the only way forward from here.
             The photo is not listed: it is required to render, never to plan. */
          <div className="inset-panel space-y-7">
            {/* The named gap leads and the retry follows it: one line
                naming the single gap (ADR 0229: in words — the panel
                carries no jump of its own), then the goal list (which
                shows its waits marker until the angle is picked). The
                naming and the subtitle sit in one panel so the ask never
                splits in two. */}
            {firstGap && (
              <p className="text-base font-semibold" data-testid="first-gap-name">
                {firstGap.label}
              </p>
            )}
            {angle && !objective && (
              /* Angle and goal are chosen on step 1, not here: this panel used
                 to carry the shared selector, but a second full copy beside
                 the retry split the flow in two. The line above
                 names whichever choice is missing first, and the goal list
                 below stays absent until an angle exists — only an angle can
                 rank it. */
              <AngleGoalPicker
                angle={angle}
                value={objective}
                onPick={handleGoalPick}
                options={objectiveOptions}
                recommendations={recommendedObjectives}
                outcomes={objectiveOutcomes}
                  fitReasons={objectiveFitReasons}
                  suggestions={angle?.goal_suggestions}
                  showGoals={showGoals}
                  landingGate
                  liveGoals={liveGoals}
                  onGenerate={handleGenerateGoals}
                  generating={liveGoalsLoading}
                  generationError={liveGoalsError}
                  onRegenerate={handleRegenerateGoals}
                  regenerating={cyclingGoals}
                />
              )}
            <Button
              variant="accent"
              onClick={handleGeneratePlan}
              disabled={busy || !canGenerate || !objective || !angle}
              busy={busy}
              etaSeconds={BUSY_ETA_SECONDS.planStrategy}
              busyStartedAt={planFlightStartedAt}
              data-testid="plan-retry-button"
            >
              <Sparkles className="h-4 w-4" />
              {busy ? "Generating your plan" : "Try again"}
            </Button>
            {!busy && (
              <>
                <p className="text-base text-muted-foreground">
                  The plan didn't generate. Fix what's missing below, then try again — still free.
                </p>
              </>
            )}
          </div>
        ) : !project?.script_version && (busy || loading) ? (
          /* No plan yet, and work is genuinely in flight: a click-fired
             generation is writing, or the draft is still loading. This panel
             is the only narrator while the plan writes: one concise button
             label with a looping sweep, no count line below it. */
          <div className="inset-panel space-y-4">
            <Button
              variant="accent"
              disabled={busy}
              busy={busy || loading}
              etaSeconds={busy ? BUSY_ETA_SECONDS.planStrategy : null}
              busyStartedAt={planFlightStartedAt}
              data-testid="plan-progress-button"
            >
              {loading && !busy ? "Loading your draft" : "Generating your plan"}
            </Button>
          </div>
        ) : !project?.script_version && canGenerate && effectiveObjective && angle ? (
          /* Every input is set and no plan exists yet: the step waits for
             the founder's click (ADR 0122). Arriving here — or going back
             and returning — writes nothing on its own; this button is the
             generation, carrying the same countdown the retry does. The
             stored goal counts (effectiveObjective), so a draft that
             already holds one offers the button instead of the picker. */
          <div className="inset-panel space-y-4">
            <Button
              variant="accent"
              onClick={handleGeneratePlan}
              disabled={busy}
              etaSeconds={BUSY_ETA_SECONDS.planStrategy}
              data-testid="plan-generate-button"
            >
              <Sparkles className="h-4 w-4" />
              Generate your plan
            </Button>
          </div>
        ) : !project?.script_version ? (
          /* No plan and a profile, a template or the goal is missing. Name
             it and fix it here — picking the goal below readies this step's
             Generate button; the plan still waits for that click. */
          <div className="inset-panel space-y-7">
            {/* One line naming the first missing choice, in flow order
                (ADR 0229: in words — the panel carries no jump of its
                own; the rail segments and the sticky bar do the
                walking). The two black navigation buttons this panel
                once carried named their destinations but sat beside two
                different subtitles, so the panel read as three separate
                asks. The single subtitle below stays constant. Angle and
                goal stay fixable in place just beneath the naming. */}
            <GroupLabel icon={ListChecks}>Still missing</GroupLabel>
            {firstGap && (
              <p className="text-base font-semibold" data-testid="first-gap-name">
                {firstGap.label}
              </p>
            )}
            <p className="text-sm text-muted-foreground" data-subtitle="">
              Set the choices above, then generate your free plan here.
            </p>
            {/* Angle and goal are chosen on step 1, not here. The line
                above names the first missing choice, and the goal list below
                stays absent until an angle exists; angle selection itself
                lives in exactly one place. */}
            {angle && !objective && (
              <AngleGoalPicker
                angle={angle}
                value={objective}
                onPick={handleGoalPick}
                options={objectiveOptions}
                recommendations={recommendedObjectives}
                outcomes={objectiveOutcomes}
                fitReasons={objectiveFitReasons}
                suggestions={angle?.goal_suggestions}
                showGoals={showGoals}
                landingGate
                liveGoals={liveGoals}
                onGenerate={handleGenerateGoals}
                generating={liveGoalsLoading}
                generationError={liveGoalsError}
                onRegenerate={handleRegenerateGoals}
                regenerating={cyclingGoals}
              />
            )}
          </div>
        ) : (
          <div className={effectiveReviewTab === "plan" ? "space-y-7" : "hidden"}>
            {/* Layout reset: the plan stack's groups start at the
                step's inset like everything else in the app — the
                regenerate row, the section labels, the paragraphs
                and the editors on the one line, nothing centered. */}
            {/* Regenerating replaces a plan that may have been edited and
                approved, so it asks first — the same rule as the strategy
                rebuild, and for the same reason. The status beside it names
                the current version and whether it holds words: a version with
                nothing written is a blank row, never a plan, and says so
                rather than wearing a check it did not earn. */}
            {project?.script_version > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                {/* Kasra's order (Dec 6 2026): the section's Regenerate
                    plan text link is gone — the sticky bar's button is
                    the only door to a fresh plan now. The version
                    status stands alone on the plan stack's first line:
                    the stack has no heading line of its own, so its
                    first line is its heading line. */}
                {!busy && (
                  <p className="text-sm text-muted-foreground" data-testid="plan-version-status">
                    Plan
                    {(project.hook_line || project.script)
                      ? " · generated ✓"
                      : " · empty — regenerate to write it"}
                  </p>
                )}
              </div>
            )}
            {/* The empty plan (ADR 0290): the whole form stands down —
                no hook, script or cover fields, no checks, no dead
                Save button — and nothing stands in their place (the
                notice panel that once stood here is removed, Dec 17
                2026, Kasra's order: the version line above already
                names the state, and the sticky bar's Regenerate plan
                button is the one action). The full page returns the
                moment a regeneration lands words; a plan holding
                words is never hidden. */}
            {planEmpty ? null : (
              <>
            {/* No plan thumbs here any more (ADR 0124): a thumbs-down used
                to order a fresh plan, and a thumbs-up recorded a verdict
                on the words alone. Neither could say whether the finished
                video worked, so both are gone — the founder edits by hand
                or regenerates from the bar's button, and the one verdict
                that teaches generation waits for the finished video in
                History, judged whole. */}
            {/* What the verdicts say so far, in the same evidence-line
                style as the pickers (ADR 0127): the plan above was
                steered by these whole-video calls, so Review shows the
                tally it leaned on. Display only, and nothing at all
                before the first verdict exists. */}
            {Number(project?.verdict_summary?.total) > 0 && (
              <p
                className="text-sm leading-relaxed text-muted-foreground"
                data-testid="review-verdict-evidence"
              >
                {formatVerdicts({
                  wins: project.verdict_summary.up,
                  flops: project.verdict_summary.down,
                })}{" "}
                on finished videos for this app — this plan leans on what worked.
              </p>
            )}
            <GroupLabel icon={FileText}>Script</GroupLabel>
            {/* No aim panel here any more (Kasra's order, Dec 16 2026):
                the aim panel — the template's outcome line and its
                honesty guardrail — stood
                above the hook in this spot, in the settled form and
                through every regeneration flight alike. It is removed
                whole: nothing stands in this spot before, during, or
                after plan generation. The template's outcome still
                feeds generation itself (the plan is written toward
                it); only this presentation is gone. */}
            {/* The arrival clamp, reported. A generated script is measured against the
                middle's seconds and cut to fit before it is stored, so a plan
                arrives renderable rather than needing a repair. When that
                happened the founder is told, with the size of the cut: their
                script is shorter than the model wrote it, and silence about
                that reads as the studio losing words. */}
            {project?.plan_trim?.dropped_chars > 0 && (
              <div className="rounded-xl border border-[color:var(--indigo-15)] bg-[color:var(--indigo-8)] p-4" data-testid="plan-trimmed-note">
                <p className="text-base">
                  I shortened your script by {project.plan_trim.dropped_chars} characters so it
                  fits the {project.plan_trim.middle_seconds}-second middle
                  {project.plan_trim.budget
                    ? ` (${project.plan_trim.budget} characters is what that many seconds holds)`
                    : ""}
                  . Everything above is spoken exactly as written.
                </p>
              </div>
            )}
            {project?.angle_scene_note && (
              <div className="rounded-xl border border-[color:var(--indigo-15)] bg-[color:var(--indigo-8)] p-4" data-testid="angle-scene-note">
                <p className="text-base">{project.angle_scene_note}</p>
              </div>
            )}
            <HookLineEditor
              projectId={project?.id}
              value={editValue("hook_line", "")}
              onChange={(next) => dispatchDraft({ type: "edit-field", field: "hook_line", value: next })}
              disabled={busy}
            />
            {/* Real-time, not a saved-plan readout: the count follows the field
                as it is typed, against the same targets and ceilings the render
                validates. */}
            <p className="text-sm text-muted-foreground" data-testid="hook-live-count">
              {spokenCountNote(editValue("hook_line", ""), project?.spoken_check?.hook)}
            </p>
            {/* The freshness Generate (Dec 11 2026): stands only
                while the live Shape pick or Opening Tools differ
                from the selection this hook line was born under —
                see planHookStale above. Its face is the
                first-generation button's accent face, and its
                tap regenerates the plan under the current picks. */}
            {planHookStale && (
              <div>
                <Button
                  variant="accent"
                  onClick={handleGeneratePlan}
                  disabled={busy}
                  busy={busy}
                  data-testid="review-hook-generate-stale"
                >
                  Generate
                </Button>
              </div>
            )}
            <div className="space-y-4">
              <GroupLabel as="label" htmlFor="review-script" icon={PenLine}>Script</GroupLabel>
              {/* The script stands in the generated-text highlight too
                  (ADR 0258), the hook's treatment: the same textarea
                  inside, still growing with its words, still counted
                  live below. No quotation marks (ADR 0191), and no
                  fixed tall height: the textarea's own auto-grow fits
                  the highlight to the words, so a short script holds
                  no empty space beneath it. */}
              {/* The seat is worn only while the script exists
                  (ADR 0264): an unwritten plan's field is a plain
                  field, never an empty indigo bar. A written script
                  wraps at the column, so its text block's natural
                  width is the field's own — the wash fits it as
                  before, height and all. */}
              <div className={String(editValue("script", "")).trim() ? "generated-highlight-field" : undefined}>
                <Textarea
                  id="review-script"
                  value={editValue("script", "")}
                  onChange={(e) => dispatchDraft({ type: "edit-field", field: "script", value: e.target.value })}
                />
              </div>
              <p className="text-sm text-muted-foreground" data-testid="script-live-count">
                {spokenCountNote(editValue("script", ""), project?.spoken_check?.script)}
              </p>
              {scriptOverBudget && (
                <p className="text-sm text-muted-foreground" data-testid="script-over-budget">
                  The extra words are not spoken. Regenerate the plan to have them rewritten to fit,
                  or shorten the script above.
                </p>
              )}
              {/* The script carries one rewrite assist, not one per
                  sentence (ADR 0205): a single remake of the whole
                  script, its accepted suggestion replacing the entire
                  script through the same draft edit as the textarea. */}
              <ScriptRewrite
                projectId={project?.id}
                hookLine={editValue("hook_line", "")}
                script={editValue("script", "")}
                onChange={(next) => dispatchDraft({ type: "edit-field", field: "script", value: next })}
                disabled={busy}
              />
              {/* The Opening Tools stood in this panel under
                  the remake button until Dec 11 2026, when
                  Kasra's unification order moved them into the
                  plan tab's hook picks row beside the Shape
                  pick (above) — all four tools, Charged middle
                  beats included, because Create's plan writes
                  the script middle the tool charges. Their
                  words, toggles and steering are unchanged;
                  only the seat moved. */}
            </div>
            {/* The cover text, beside the spoken pair it is scored with
                (ADR 0145): previewed as it will sit on the opening
                frame, and regenerable from its own button as a
                suggestion the founder accepts or leaves — never
                auto-saved. The area states no score (ADR 0200); the
                Craft check below carries them. */}
            <CoverTextEditor
              projectId={project?.id}
              value={editValue("cover_text", "")}
              onChange={(next) => dispatchDraft({ type: "edit-field", field: "cover_text", value: next })}
              hookLine={editValue("hook_line", "")}
              script={editValue("script", "")}
              disabled={busy}
            />
            <GroupLabel icon={ShieldCheck}>Checks</GroupLabel>
            {/* The craft score is advisory: it names the weakest part of the
                saved pair and the next rewrite, but no band refuses a render.
                The hard gates are the readiness checks and the spoken counts above. */}
            {project?.quality_report && (
              <CraftCheckCard report={project.quality_report} />
            )}
            {/* What the middle can actually speak, and what it cannot. The middle's
                seconds hold a fixed number of characters; anything past that is
                dropped from the words reaching the video model, usually the
                payoff sentence. The kept line below is the server's own bound
                text rather than a second implementation of the rule, so what is
                named here is exactly what a render speaks.

                There is no trim control. A generated script is sized to fit
                before it is ever stored (the arrival clamp), so the founder is
                never handed a broken plan to repair by hand — and if they write
                their own over-length words, regenerating the plan is the fix,
                not a second button beside their own editor. */}
            {/* The "Script fit details" disclosure is gone: the two counts and
                the over-budget fix ride beside the fields they measure, live.
                The saved-plan measurement still reaches the page as
                `project.spoken_check` (it sizes those live counts) and as the
                arrival-trim note above. */}
            {/* `cta` and `feature_emphasis` used to sit here as two editable
                fields. Neither is writable any more and neither is returned, so
                leaving the inputs would have looked like editing something and
                silently thrown it away — the exact class of write that let
                `extend_intent` appear to be toggled while the server ignored it.
                A call to action is the founder's own, added in their editor after
                the demo they record, and an editable feature instruction is a
                product demo being planned, which is footage this product does not
                generate. `demo_brief` replaced the second: the plan works out what
                the founder should record, and it is deliberately never passed to
                the render, so correcting it here cannot smuggle a feature
                instruction back into the video. */}
            <div className="inset-panel space-y-4">
              <GroupLabel as="label" htmlFor="review-demo-brief" icon={Clapperboard}>
                What the demo should show
              </GroupLabel>
              {/* The demo brief joins the spoken lines' highlight
                  family (ADR 0191, treatment by ADR 0258): the same
                  light wash, fitted to its content by the textarea's
                  auto-grow, no quotation marks, nothing shown on
                  click. It is a note about the founder's own recording,
                  never a spoken line. */}
              {/* Same existence rule (ADR 0264): the brief's
                  placeholder is guidance, not generated text, so
                  the empty brief stands as a plain field and the
                  wash arrives only with actual words. */}
              <div className={String(editValue("demo_brief", "")).trim() ? "generated-highlight-field" : undefined}>
                <Textarea
                  id="review-demo-brief"
                  value={editValue("demo_brief", "")}
                  onChange={(e) => dispatchDraft({ type: "edit-field", field: "demo_brief", value: e.target.value })}
                  placeholder="For example: A spoken recap of one call, then the weekly mood reports screen"
                />
              </div>
            </div>
            {/* No direction editing here (ADR 0220): the Visual & audio
                direction section lives on the Audience & template step,
                below the angle and goal picks, so the plan is written
                already respecting the camera setup and location saved
                there. There is no standalone Location field here either
                (ADR 0136): the place is edited in exactly one place,
                that section's Location pick. */}

            {/* Read-only, and labelled as such, because it sits among seven
                editable fields in the same visual style and founders will
                otherwise try to type in it. It is also the one block that goes
                STALE the moment the script above is edited — the beats describe
                the plan as generated — so the edits warning is repeated here
                where the damage is visible. */}
            {editValue("beat_timeline", []).length > 0 && (
              <details
                className="inset-panel"
                data-testid="shot-timeline"
              >
                <summary className="flex cursor-pointer flex-wrap items-center gap-2">
                  <GroupLabel icon={ListChecks}>Shot timeline</GroupLabel>
                  <Badge variant="secondary" className="text-xs">read-only</Badge>
                </summary>
                <div className="mt-2 space-y-2 text-base">
                  {editValue("beat_timeline", []).map((b, i) => (
                    <div key={i} className="flex gap-2">
                      <Badge variant="secondary" className="shrink-0 text-xs">
                        {b.start}&ndash;{b.end}s
                      </Badge>
                      <span className="text-muted-foreground">{b.label}: {sentenceCase(b.text)}</span>
                    </div>
                  ))}
                </div>
                <p className="mt-2 text-sm text-muted-foreground">
                  {hasEdits
                    ? "This still describes the plan as generated. Edit the script above and regenerate to bring it back in line."
                    : "Written by the plan to fit this length. Regenerate the plan to rewrite it."}
                </p>
              </details>
            )}

            {/* Length is shown, not edited, and it is not a founder choice at
                all. The template declares it, the project seeds from it, and the
                shot timeline above is written to it. The server refuses a
                duration change once a plan exists precisely because the beats
                were clamped to that number, so the only way to a different
                length is a different template and a regenerated plan. */}
            <div className="inset-panel space-y-1" data-testid="piece-length">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <GroupLabel icon={Ruler}>Length of the generated piece</GroupLabel>
                <span className="text-base">{pieceSeconds} seconds</span>
              </div>
              <p className="text-sm text-muted-foreground">
                {project?.script_version
                  ? "The timeline is written to this length. Pick a different template to change it."
                  : "Set by the hook template you pick."}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button variant="accent" onClick={() => handleSaveEdits()} disabled={busy || !hasEdits} busy={busy} data-testid="plan-save-button">
                <Save className="h-4 w-4" />
                {busy ? "Saving edits" : "Save edits"}
              </Button>
              {/* No "Mark ready" button. Approval is not a decision the founder
                  makes by hand here: the plan handler marks the project ready
                  as part of generating, because it has just written the words
                  the founder is about to read. A second button said the same
                  thing twice, and a click that could only ever confirm what the
                  studio already knew was a control with no meaning.

                  Saving an edit re-marks, for the same reason: the founder
                  reviewed the exact text they saved, so the approval still
                  describes it. If the server refuses (a
                  missing photograph), the render button below states that real
                  reason instead of sitting disabled behind this control. */}
              {project?.status === "ready_for_generation" && !rebuildOwed && (
                <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Ready for generation.
                </p>
              )}
              {/* No autosave words stand here anymore (Nov 27 2026,
                  Kasra's order): the background save's completion is
                  the one green check in the top chrome. What still
                  renders in this seat is a failed autosave naming
                  itself — a failure is not a status whisper, and a
                  silent one would read as saved work that never
                  landed. Manual saves clear it — the button is the
                  feedback then. */}
              {saveStatus && (
                <p role="alert" data-testid="review-autosave-status" className="text-sm text-destructive-text">
                  {saveStatus}
                </p>
              )}
            </div>
            {hasEdits && (
              <p className="text-sm text-muted-foreground" data-subtitle="">
                Save your edits before rendering — the render speaks them.
              </p>
            )}
            <MissingRequirements
              identity={missingIdentity}
            />
              </>
            )}

            {/* The render panel closes this step below, so the plan above
                has been read before any render runs. */}
          </div>
        )}
            {/* Plan above, render below: the plan in Review has been read
                before any render down here runs. This is the render half of the
                review sub-tabs: hidden while the plan half is in view (and never
                hidden before a plan exists, so the no-plan states above keep
                their exact behavior). */}
            <div className={scriptVersion && effectiveReviewTab !== "render" ? "hidden" : undefined}>
            {(project?.script_version || !firstGap) && (!angle && project?.script_version ? (
              /* The render is built around the audience angle, so its
                 absence is the first thing named here. This step never
                 generates, and since ADR 0229 it no longer jumps either:
                 the gap is named in words and the founder walks back by
                 the rail segments or the sticky bar — the angle pick
                 itself lives on Audience & template, where selection
                 lives. Only once a plan exists: before that the missing
                 panel above already names the gap, and a second identical
                 ask below would split one decision in two. */
              <div className="inset-panel space-y-7">
                <p className="text-base text-muted-foreground" data-testid="first-gap-name">
                  Pick an audience angle on the Audience & template step to continue.
                </p>
              </div>
            ) : !canGenerate && project?.script_version ? (
              <div className="inset-panel space-y-7">
                {/* Names what is actually missing, read from the same two
                    values that gated this panel. It used to spell out the
                    whole chain ("choose an App Profile, goal, and template,
                    then review the free plan") — a fourth copy of an
                    instruction the pills and each step already carry. The
                    named gap leads and the explanation follows it: a gate
                    that cannot act names the step that fixes it instead of
                    stating the problem and stopping — in words, since ADR
                    0229, never a jump of its own. Only once a plan exists,
                    for the same reason as the angle gate above: one gap,
                    one naming. */}
                {firstGap && (
                  <p className="text-base font-semibold" data-testid="first-gap-name">
                    {firstGap.label}
                  </p>
                )}
                <p className="text-base text-muted-foreground">
                  {!profileId
                    ? "Pick an approved App Profile on the first step to continue."
                    : "Pick a template on the Audience & template step to continue."}
                </p>
              </div>
            ) : blockedOnAssets ? (
              <MissingRequirements
                identity={missingIdentity}
              />
            ) : !project ? (
              <div className="inset-panel">
                {!busy && (
                  <p className="text-base text-muted-foreground">
                    Preparing the video draft for your photo…
                  </p>
                )}
                <Button
                  variant="accent"
                  className="mt-4"
                  disabled={busy}
                  busy={busy}
                  onClick={ensureProject}
                  data-testid="create-draft-button"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {busy ? "Creating draft" : "Create the draft"}
                </Button>
              </div>
            ) : (
              <>
                {!project?.script_version ? null : (
                  <>
                    <HookContinuityPanel
                      key={project.id}
                      project={project}
                      onProjectChange={receiveProject}
                      onActionChange={registerStrategyBarAction}
                      onStrategyBuilt={clearAngleRegenNotice}
                    />
                    {/* No script rating (ADR 0124): per-element thumbs
                        stopped teaching generation — the whole-video
                        verdict in History is the one feedback that
                        steers now. */}
                    <div id="review-submit" className="scroll-mt-4 mt-4">
                      <GenerationPanel
                        key={project.id}
                        project={project}
                        onReviewNote={openSuggestedEdit}
                        onRenderActionChange={registerRenderBarAction}
                        onGenerationChange={(fresh) => {
                          // Adopt the row into project-level state so the
                          // result area never holds a stale pre-poll snapshot
                          // after the backend terminalized it in History.
                          if (fresh && (fresh.status === "completed" || fresh.status === "failed")) {
                            receiveProject({ ...project, last_generation: fresh });
                          }
                          // A completion also arms the finishing step: its
                          // pill ticks and its editor opens on this row,
                          // without waiting for the page-level lookup.
                          if (fresh && fresh.status === "completed") {
                            setFinishedGeneration(fresh);
                          }
                        }}
                        onProjectChange={receiveProject}
                        hasUnsavedEdits={hasEdits}
                        onNavigate={(action) => {
                          if (action === "goto-finish") {
                            setStep(STEPS.findIndex((s) => s.key === "finish"));
                          } else if (action === "save-edits") {
                            document
                              .getElementById("review-submit")
                              ?.scrollIntoView?.({ behavior: "smooth", block: "start" });
                          } else if (action === "rebuild-strategy") {
                            // The panel's button carries a
                            // data-testid, not an id — the same
                            // lookup the bar's derived rebuild seat
                            // uses above. An id lookup finds nothing
                            // and the remedy click lands nowhere.
                            document
                              .querySelector('[data-testid="strategy-build-button"]')
                              ?.scrollIntoView?.({ behavior: "smooth", block: "center" });
                          } else if (action === "goto-review") {
                            setReviewTab("plan");
                            scrollToSubmit();
                          } else if (action === "goto-render-section") {
                            // The bar's Generate just started the render
                            // in the panel (ADR 0144): bring the render
                            // half into view so the founder watches the
                            // progress where it happens.
                            setReviewTab("render");
                            scrollToSubmit();
                          }
                        }}
                      />
                    </div>
                  </>
                )}
              </>
            ))}
            </div>
        </div>
      );
    }

    if (step === 2) {
      /* The finishing step. With a finished render it IS the Demo + CTA
         editor, opened on that render — the very loader the standalone
         route renders, so the flow's last step and /demo-cta/:id can never
         disagree about what opening a render means. Without one it says
         so in words: the way back to the render it is waiting on is the
         sticky bar's own action (ADR 0229), not a button inside the
         panel — a step that cannot act yet names what is missing and
         lets the bar do the walking, never sits blank. */
      if (finishedGeneration) {
        return (
          <DemoCtaGenerationEditor
            key={finishedGeneration.id}
            generationId={finishedGeneration.id}
          />
        );
      }
      return (
        <div className="inset-panel space-y-4" data-testid="finish-needs-render">
          <GroupLabel icon={Smartphone}>Demo + CTA</GroupLabel>
          {finishedGeneration === undefined ? (
            <p role="status" className="text-sm text-muted-foreground">
              Looking for this project&rsquo;s finished render&hellip;
            </p>
          ) : (
            <p className="text-sm text-muted-foreground">
              Nothing to finish yet. This step opens with your finished render
              loaded in the editor — render the piece first, then continue
              here to add your demo and closing message.
            </p>
          )}
        </div>
      );
    }

    // Unreachable: every index in STEPS has a branch above. This is a guard
    // against an index out of range rendering an empty page, so it must not
    // read as a step the founder could have ended up in deliberately.
    return null;
  }

  if (loading) {
    return (
      <PageFrame className="space-y-7">
        {/* The loading face mirrors the loaded page's head (skeleton
            alignment round, Dec 23 2026): the masthead and the step
            task line the page opens with, then the rail's
            full-width segments with their number badges — the
            small pills it used to draw matched neither the rail's
            width nor its height — over one step card wearing the
            step card's own surface-step gutter. */}
        <HeaderMirror description={false} />
        <Skeleton className="h-5 w-72" aria-hidden="true" />
        <div className="flex min-w-0 items-stretch gap-1 sm:gap-1.5" aria-hidden="true">
          {STEPS.map((s) => (
            <div
              key={s.key}
              className="flex min-w-0 flex-1 flex-col items-center gap-1 px-1 py-2 sm:flex-row sm:gap-2 sm:px-2.5"
            >
              <Skeleton className="h-5 w-5 shrink-0 rounded-full" />
              <div className="flex min-w-0 flex-1 flex-col items-center sm:items-stretch">
                <Skeleton className="h-4 w-16" />
                <Skeleton className="hidden h-4 w-24 sm:block" />
              </div>
            </div>
          ))}
        </div>
        <div className="surface surface-step rounded-2xl">
          <div className="w-full space-y-4" aria-label="Loading studio" data-testid="studio-loading">
            <div className="flex items-start gap-3">
              <Skeleton className="h-8 w-8 shrink-0 rounded-lg" />
              <div className="flex-1 space-y-2">
                <Skeleton className="h-4 w-40" />
                <Skeleton className="h-3 w-full" />
              </div>
            </div>
            <Skeleton className="h-24 rounded-2xl" />
            <Skeleton className="h-24 rounded-2xl" />
          </div>
        </div>
        <WorkspaceLeaveDialog navigation={navigation} />
      </PageFrame>
    );
  }

  return (
    <PageFrame className="space-y-7">
      {/* The page carries its chooser card's name (Kasra's order,
          Dec 13 2026): the Full Video card opens this page, so the
          page is titled Full Video. Route, steps and behaviour
          unchanged. */}
      <PageHeader
        icon={Clapperboard}
        title="Full Video"
      />
      <WorkspaceRecoveryNotice
        recovery={recovery}
        revision={project?.edit_revision}
        onRestore={(text) => {
          for (const [field, value] of Object.entries(text)) {
            dispatchDraft({ type: "edit-field", field, value });
          }
        }}
      />
      {/* The step task, directly under the title: the pills below show state
          per step, and this names the one thing to do on the screen in view.
          One guidance line stands here, and it is the only one: the sticky
          footer no longer repeats the step's own sentence. Plain body copy,
          not a data-subtitle, so the subtitle budget (text-sm, 55-60 chars)
          stays for label-attached helpers. */}
      <p className="text-sm text-muted-foreground" data-testid="wizard-step-task">
        {step === 0
          ? "Step 1 of 3: Angle, goal, template and photo \u2014 each one ranks the next."
          : step === 1
            ? finishedGeneration
              ? "Step 2 of 3: your Hook + Story is made \u2014 watch it below, or render another."
              : "Step 2 of 3: read the plan, then render the Hook + Story."
            : "Step 3 of 3: add your demo and closing message in Demo + CTA."}
      </p>
      {/* Progress that tracks state rather than position.
          The tick used to mean "this step is to the left of the one you are on",
          which is not the same thing at all: jump straight to the last step and
          all five showed a tick while nothing had been done. A founder reading
          that has been told they finished the workflow before they started it.

          Each step now declares what makes it satisfied, and the tick means that.
          Ticks are the only color story here: done steps tick, everything else
          shows the same hollow ring. A step that is waiting on the founder
          used to amber its icon, but the amber read as an error and clashed
          with the rest of the row — and the distinction never needed color,
          because the sentence underneath already names what is waiting and the
          pills already announce it. */}
      {/* Progress rail: one navigable bar — the pills were a second nav with
          the same labels, so the bar owns step navigation now. Each segment
          states its state in words beside its label (its percentage
          figure is removed whole, Dec 17 2026, Kasra's order), and
          nothing stands after the last segment: the rail's total readout is
          removed whole (Dec 13 2026, Kasra's order — no digit to the
          right of Demo + CTA), so the segments take the bar's whole
          width in equal shares, divided by the app's fading hairline.
          It scrolls with the page — a pinned bar over the plan form
          read as a second, floating layer.
          On phones the rail sheds what the screen cannot carry (ADR 0285):
          below sm each segment is badge and label only — its state
          line steps aside for the section header's chip below, which
          says the same words; the aria-label keeps the state at every
          width. Below sm the segment also stacks —
          badge over label, centered — and the label is one word
          (Profile / Audience / Review / Demo), because the full names
          truncated to stubs in a quarter of a phone's width (ADR 0319);
          the full names return at sm. The segments wear no button
          chrome (ADR 0298): no border, no card, no resting fill — flat
          tabs, so the page's filled shapes belong to its actions only.
          The rail still carries no progress fill (ADR 0322 stands on
          that half), but the active segment now wears a thin accent
          underline under its indigo label (Dec 13 2026, Kasra's order
          on his approved mock, superseding ADR 0322's no-line half). */}
      <div data-testid="studio-progress-rail" className="space-y-2">
        <nav aria-label="Progress" className="flex min-w-0 items-stretch gap-1 sm:gap-1.5">
        {stepStates.map((s, i) => {
          const active = i === step;
          // No percentage stands on a segment (Dec 17 2026,
          // Kasra's order): the share figure that stood beside the
          // label and in the aria line (Dec 5 2026: a done step
          // claimed 100, the step in view 50, the rest 0) is
          // removed whole — it could disagree with the section's
          // own count, as it did on his live page ("50% complete"
          // beside "1 of 4 done"). The state words alone speak,
          // seen and announced alike.
          // Resolved once per segment: the tick, the label, and the pick below
          // must all agree on the same selection.
          const value = s.state === "done" ? pillValue(s.step.key) : null;
          const isLocked = !unlocked[i];
          const lockedBy = i > 0 ? STEPS[i - 1].label : null;
          const lockTitle = isLocked ? `Locked — finish ${lockedBy} to unlock` : STEP_STATE_COPY[s.state];
          return (
            <button
              key={s.step.key}
              type="button"
              // A locked segment is seen, not clicked (ADR 0328): it
              // names what unlocks it and does nothing on a click, so
              // a locked step cannot be opened from the bar at all.
              disabled={isLocked}
              onClick={() => setStep(i)}
              aria-current={active ? "step" : undefined}
              // Announced rather than shown only: the tick is a shape-only cue, and
              // this is the one place the founder looks to answer "what is left".
              aria-label={
                isLocked
                  ? `${s.step.label}: Locked — finish ${lockedBy} to unlock`
                  : value
                    ? `${s.step.label}: ${value}, done`
                    : `${s.step.label}: ${STEP_STATE_COPY[s.state]}`
              }
              title={lockTitle}
              data-state={isLocked ? "locked" : s.state}
              data-locked={isLocked ? "true" : "false"}
              data-testid={`studio-progress-segment-${s.step.key}`}
              className={`tap-chip rail-segment flex min-w-0 flex-1 flex-col items-center gap-1 px-1 py-2 text-center transition-colors duration-300 sm:flex-row sm:items-center sm:gap-2 sm:px-2.5 sm:text-left ${
                active ? "rail-active-line" : ""
              } ${isLocked ? "opacity-70" : ""}`}
            >
              <span
                aria-hidden="true"
                className={`inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-semibold transition-all duration-300 ${
                  s.state === "done"
                    ? "bg-[color:var(--brand-indigo)] text-white rail-done-badge"
                    : "border border-current text-muted-foreground"
                }`}
              >
                {isLocked ? <Lock className="h-3 w-3" /> : s.state === "done" ? <Check className="h-3 w-3" /> : i + 1}
              </span>
              <span className="flex min-w-0 flex-1 flex-col items-center sm:items-stretch">
                <span
                  className={`truncate text-xs font-semibold ${
                    active
                      ? "text-[color:var(--brand-indigo)]"
                      : s.state === "done"
                        ? "text-foreground/85"
                        : "text-muted-foreground"
                  }`}
                >
                  <span className="sm:hidden">{s.step.shortLabel}</span>
                  <span className="hidden sm:inline">{s.step.label}</span>
                </span>
                {/* The pick, or the state in words — never both: a done step
                    names what was chosen, the rest say what is owed. The
                    line wraps in full (Kasra's order, Dec 16 2026): an
                    angle label can be a sentence and was cut mid-word
                    ("See Emotion Intensity In The Mom…"); the full text
                    also lives in the aria-label above. */}
                <span className="hidden text-xs text-muted-foreground sm:block" aria-hidden="true">
                  {isLocked ? `Locked — finish ${lockedBy} to unlock` : value || STEP_STATE_COPY[s.state]}
                </span>
              </span>
            </button>
          );
        })}
        </nav>
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Something went wrong</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {projectParam && (project?.script_version || 0) > 0 && !planBannerDismissed && (
        <Alert variant="warning" data-testid="create-plan-banner">
          <CheckCircle2 className="h-4 w-4" />
          <AlertDescription className="flex w-full flex-wrap items-center justify-between gap-2">
            <span>Plan loaded — change one thing, or generate again.</span>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setPlanBannerDismissed(true)}
              aria-label="Dismiss plan notice"
            >
              <X className="h-3.5 w-3.5" />
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {/* The Voice Guide's container, parked over the steps it
          walks (Dec 18 2026, Kasra's order, approved from the
          mock): one solid container wearing the page containers'
          own surface (.surface-solid — the sections' surface
          color at full strength, so nothing of the page shows
          through the parked block at any scroll position),
          carrying its head row inside it — the guide's icon in
          the page's standing icon seat, the Voice Guide name,
          and the On switch at the right — with the walk standing
          under the row while the guide is on. The Pause control
          stands in the walk's own control bar inside the
          container now, beside its Back and Forward arrows; the
          row keeps the name and the switch alone. The
          container's seat is sticky (Dec 16 2026, Kasra's live
          report): the row stood in the plain flow above the
          canvas with no top-edge protection of its own, so in
          the step's working scroll position it ended cut off at
          the viewport's top edge — under the shell's sticky
          mobile strip on phones, off the edge entirely further
          down. The seat parks at the top of the scroll: below
          the mobile strip's own height on phones (top-14, the
          strip is h-14), at the very top where no strip stands
          (lg:top-0) — the whole container sits fully visible at
          any width, in its flow seat at rest exactly where it
          always stood. */}
      <div className="sticky top-14 z-20 lg:top-0">
        <div className="surface-solid space-y-4" data-testid="voice-way-panel">
          <div className="flex items-center gap-2.5" data-testid="voice-way-row">
            <IconTile icon={AudioLines} size="section" />
            <span
              className="text-sm font-semibold"
              title="The app asks each step's questions out loud and saves the answers you say"
            >
              Voice Guide
            </span>
            {/* The toggle sweep (Kasra's order, Dec 11 2026,
                built Dec 12 2026): the switch gives way to the
                one drop-down button — On and Off as its two
                options, in the unified selection face. The way
                itself, its bar and its stop are untouched. */}
            <div className="ml-auto w-32">
              <PickDropDown
                options={[
                  { value: "on", label: "On" },
                  { value: "off", label: "Off" },
                ]}
                current={voiceWayOn ? "on" : "off"}
                onChange={(next) => setVoiceWayOn(next === "on")}
                testId="voice-way-toggle"
                ariaLabel="Voice Guide — the app asks each step's questions out loud and saves the answers you say"
              />
            </div>
          </div>
          {voiceWayOn && voiceStepKey !== "finish" && (
            <VoiceWayBar
              key={voiceStepKey}
              questions={voiceQuestions}
              onApply={handleVoiceApply}
              onExhausted={handleVoiceExhausted}
              onStop={() => setVoiceWayOn(false)}
              paused={voicePaused}
              onPauseChange={setVoicePaused}
            />
          )}
        </div>
      </div>

      {/* The canvas, in its two shapes. Below lg every step stands on the
          page as a section, the one in view expanded and the rest collapsed
          to a header and a state chip (ADR 0099). At lg and up only the
          step in view stands, as its own page: the other steps' sections
          are not rendered, so navigation — a segment, a header, the bar's
          arrows — swaps the page instead of expanding a section in one
          long scroll (ADR 0141). A locked header cannot open until its
          predecessor is done; the padlock, dimming and "locked — finish
          <prev> first" banner name the seal. Opening an unlocked header
          walks there exactly like its segment — one state machine, one
          gate set, at either width. Disclosure queues no request of any
          kind (ADR 0098), and paging queues none either (ADR 0122). */}
      {/* The canvas keeps its own bottom clearance (Dec 14 2026,
          Kasra's live report): the sticky bar below overlays the
          page's foot, and a step's last block — the presenter
          photo section's lower photo rows are the named seat —
          must always be able to scroll fully above the bar, so
          the canvas ends with a full bar's worth of room under
          its last section, on top of the frame's own clearance. */}
      <div
        className="page-content-enter space-y-2 pb-24 lg:space-y-3"
        data-testid="wizard-canvas"
        data-layout={desktopPages ? "pages" : "canvas"}
      >
        {STEPS.map((s, i) => {
          const active = i === step;
          // Paged at desktop: a step that is not in view has no section on
          // the page at all — its header is not a collapsed rung of a
          // scroll, it is simply another page, reached by the same nav.
          if (desktopPages && !active) return null;
          const state = stepStates.find((x) => x.step.key === s.key)?.state || "todo";
          const value = state === "done" ? pillValue(s.key) : null;
          const isLocked = !unlocked[i];
          const lockedBy = i > 0 ? STEPS[i - 1].label : null;
          const chipText = isLocked ? `Locked — finish ${lockedBy} to unlock` : value || STEP_STATE_COPY[state];
          return (
            <section
              key={s.key}
              data-testid={`wizard-section-${s.key}`}
              data-active={active ? "true" : "false"}
              data-locked={isLocked ? "true" : "false"}
              className={`surface surface-step scroll-mt-24 rounded-2xl ${
                active ? "ring-1 ring-[color:var(--indigo-35)]" : ""
              } ${glowingStep === s.key ? "section-reveal-glow" : ""} ${isLocked ? "opacity-60" : ""} ${
                // One tightened step (ADR 0328): Audience & template's
                // inside padding is trimmed so its cards sit flush.
                s.key === "angle" ? "surface-step-tight" : ""
              }`}
            >
              {/* ADR 0376: the header is the step's standing heading,
                  not a control — it names the step and carries its
                  state chip, and clicking it walks nowhere. Moving
                  between steps belongs to the rail segments and the
                  sticky bar alone, so the canvas offers no second
                  navigation model inside its sections. */}
              <div
                data-testid={`wizard-section-toggle-${s.key}`}
                className="flex w-full items-center gap-2.5 pb-3 text-left"
              >
                <span
                  aria-hidden="true"
                  className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-[color:var(--hairline)] text-xs font-semibold text-muted-foreground"
                >
                  {isLocked ? <Lock className="h-3 w-3" /> : i + 1}
                </span>
                <span className="font-display text-sm font-semibold">{s.label}</span>
                <span
                  data-testid={`wizard-section-chip-${s.key}`}
                  title={isLocked ? `Locked — finish ${lockedBy} first` : value || STEP_STATE_COPY[state]}
                  className={`ml-auto rounded-full border px-2 py-0.5 text-xs ${
                    state === "done" && !isLocked
                      ? "border-[color:var(--indigo-35)] text-foreground"
                      : "border-dashed border-[color:var(--hairline)] text-muted-foreground"
                  }`}
                >
                  {chipText}
                </span>
                {isLocked ? (
                  <Lock
                    aria-hidden="true"
                    className="h-4 w-4 shrink-0 text-muted-foreground"
                  />
                ) : (
                  <ChevronDown
                    aria-hidden="true"
                    className={`h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-200 motion-reduce:transition-none ${
                      active ? "rotate-180" : ""
                    }`}
                  />
                )}
              </div>
              {active && (
                <div
                  id={`wizard-section-body-${s.key}`}
                  data-testid={`wizard-section-body-${s.key}`}
                  className={openedStep === s.key ? "section-reveal section-reveal-revealing" : undefined}
                >
                  {/* The unlock reveal (Kasra's order, Nov 28
                      2026) replaces the plain wizard-section-enter
                      rise here: a step that opens in the flow of
                      work rides the grow wrapper — the wrapper
                      grows the container open while this inner
                      cell fades and rises, one reveal per open,
                      never both motions. The step the load lands
                      on renders bare instead (Nov 30 2026: the
                      reveal stays off the loading path), exactly
                      as HookSnap's sections stand at first paint.
                      The divider and the step's inset ride the
                      inner cell either way, so at rest the body
                      stands exactly as before. */}
                  <div className={`${openedStep === s.key ? "section-reveal-inner " : ""}divider-fade pt-4`}>
                    {isLocked && (
                      <div
                        data-testid={`wizard-section-locked-${s.key}`}
                        className="inset-panel mb-4 flex items-center gap-2 text-sm text-muted-foreground"
                      >
                        <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
                        <span>
                          Locked — finish <strong className="font-semibold">{lockedBy}</strong> to unlock{" "}
                          <strong className="font-semibold">{s.label}</strong>.
                        </span>
                      </div>
                    )}
                    {stepContent}
                  </div>
                </div>
              )}
            </section>
          );
        })}
      </div>

      <AngleRegenConfirmDialog
        confirm={angleRegenConfirm}
        onCancel={cancelAngleRegen}
        onConfirm={confirmAngleRegen}
      />

      <PlanRegenConfirmDialog
        confirm={planConfirm}
        onCancel={() => settlePlanConfirm(false)}
        onConfirm={() => settlePlanConfirm(true)}
      />

      {/* Sticky action bar: the arrow-only pair and the one line naming what
          the step in view is waiting on, in one glass cluster that stays
          within reach however long the canvas runs. Arrow-only — the
          destination lives in the aria-label, never words on the button.
          Continue is locked until the step in view is done: a locked arrow
          shows a padlock and cannot move. The Back arrow rides on every
          step but the last (ADR 0217): Demo + CTA is the end of the flow
          and carries no way back, and when that step has nothing else to
          carry the bar itself stands down rather than floating empty.
          Leaving the studio stays the sidebar's job.
          The bar's spacing polish (Kasra's order, Dec 9 2026):
          layout only — the cluster carries more padding and is
          capped at its row's width, and below the sm width the
          line takes its own full row inside the cluster instead
          of squeezing against the buttons, so at every device
          width the line is never clipped, never pressed against
          a button and never runs under anything, and the bar's
          action keeps a full tap height with clear room around
          it. The bar's words, its buttons, what they do and
          when they change are untouched — and the text font is
          untouched with them: the line and the button text keep
          their standing family, size, weight and letter
          spacing exactly. */}
      {!barStandsDown && (
      <div className="sticky bottom-4 z-30 flex justify-center px-3 sm:px-4" data-testid="wizard-arrows">
        <div className="flex max-w-full flex-wrap items-center justify-center gap-x-2 gap-y-1.5 rounded-full border border-[color:var(--hairline)] bg-background/90 px-3 py-2 shadow-lg backdrop-blur">
          {!isLastStep && (
          <Button
            variant="secondary"
            size="icon"
            onClick={() => setStep(Math.max(0, step - 1))}
            disabled={step === 0}
            aria-label={step === 0 ? "Back (already on the first step)" : `Back to ${STEPS[step - 1].label}`}
            data-testid="wizard-back-button"
            className="h-11 w-11 rounded-full border border-[color:var(--hairline)] bg-background/90 shadow-sm backdrop-blur"
          >
            <ChevronLeft className="h-5 w-5" />
          </Button>
          )}
          {/* The one line the task line does not duplicate: what this step is
              waiting on right now, beside the controls that move. A step
              with nothing to name (the last step, render in hand) renders
              no line at all. */}
          {footerHint && (
            <span
              data-testid="wizard-footer-hint"
              className="min-w-0 max-w-[46ch] basis-full px-1 text-center text-sm text-muted-foreground sm:basis-auto sm:text-left"
            >
              {footerHint}
            </span>
          )}
          {/* The bar's primary slot (ADR 0133): when the step in view is
              blocked, the slot carries the ONE action that unblocks it —
              the section's own button, same handler and busy behavior —
              and no forward arrow shows beside it. When the step can
              proceed as-is there is no bar action, and the arrow below is
              the way forward. A ready review's bar action is scoped by
              the half in view and the render's state (ADR 0147, refining
              0144; the render-half click re-scoped by ADR 0169): on the
              render half it wears the panel's registered Generate face —
              the same words and invitation as the panel's button — while
              its click only scrolls to the render section, the panel's
              own button being the only one that submits; on the plan
              half at idle it is Render your video, calm, its click
              the same navigation only (Kasra's order, Dec 7 2026 —
              Regenerate plan stands only over an empty or unfinished
              plan, and the navigation-only shortcut stands only as
              the render half's unregistered fallback); during a
              flight it is the panel's busy presentation; and once a
              render has finished it retires entirely, leaving the arrow
              as the only way onward. */}
          {barAction && (
            barAction.flight && !barAction.onClick ? (
              /* A flight face with no click is a status, not a
                 control (live-walk fix, Dec 6 2026): the saving
                 face stood in this slot as an accent button, and
                 Kasra clicked "Saving your video" reading it as a
                 new button. It now stands as plain words with the
                 same testid, so the bar narrates the wait without
                 offering a press that does nothing. */
              <span
                role="status"
                data-testid={barAction.testId || "wizard-bar-action"}
                className="inline-flex min-w-0 max-w-[46ch] basis-full items-center justify-center gap-1.5 px-1 text-center text-sm text-muted-foreground sm:basis-auto sm:justify-start sm:text-left"
              >
                {barAction.label}
              </span>
            ) : (
            <Button
              variant="accent"
              size="sm"
              className={`min-h-11 gap-1.5 px-4${barAction.breathe ? " regenerate-breathe" : barAction.invite ? " generate-invite" : ""}${barAction.pulse ? " text-link-busy" : ""}`}
              onClick={barAction.onClick}
              disabled={barAction.disabled}
              busy={barAction.busy}
              etaSeconds={barAction.etaSeconds ?? null}
              busyStartedAt={barAction.busyStartedAt ?? null}
              data-testid={barAction.testId || "wizard-bar-action"}
            >
              {barAction.icon === "render" ? (
                <Clapperboard className="h-3.5 w-3.5" />
              ) : barAction.icon === "play" ? (
                <Play className="h-3.5 w-3.5" />
              ) : barAction.icon === "refresh" ? (
                <RefreshCw className="h-3.5 w-3.5" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              {barAction.label}
              {barAction.planFlight ? (
                <PlanFlightWait startedAt={barAction.busyStartedAt} />
              ) : null}
            </Button>
            )
          )}
          {/* Earns prominence: a finished step turns Continue primary, so the
              way forward lights up the moment there is somewhere to go. An
              unfinished step locks Continue: the button is disabled and
              wears a padlock, so the founder sees they must finish this
              step before the next unlocks. The line beside it names what
              is still missing. While a blocking bar action is offered it
              replaces this arrow entirely — one working action at a time.
              On Review the arrow answers to Kasra's rule instead (ADR
              0147): it renders only once a finished render exists and no
              render is in flight, computed as showContinueArrow above. */}
          {showContinueArrow && (
            <Button
              variant={activeStepState?.state === "done" ? "accent" : "secondary"}
              size="icon"
              disabled={activeStepState?.state !== "done"}
              onClick={() => setStep(step + 1)}
              aria-label={
                activeStepState?.state === "done"
                  ? `Continue to ${STEPS[step + 1].label}`
                  : `Locked \u2014 finish ${STEPS[step].label} to continue to ${STEPS[step + 1].label}`
              }
              title={
                activeStepState?.state === "done"
                  ? undefined
                  : `Locked \u2014 finish ${STEPS[step].label} first`
              }
              data-testid="wizard-continue-button"
              className={`h-11 w-11 rounded-full shadow-sm ${
                activeStepState?.state === "done"
                  ? ""
                  : "cursor-not-allowed border border-dashed border-[color:var(--hairline)] opacity-60"
              }`}
            >
              {activeStepState?.state === "done" ? (
                <ChevronRight className="h-5 w-5" />
              ) : (
                <Lock className="h-5 w-5" />
              )}
            </Button>
          )}
        </div>
      </div>
      )}
      <WorkspaceLeaveDialog navigation={navigation} />
    </PageFrame>
  );
}
