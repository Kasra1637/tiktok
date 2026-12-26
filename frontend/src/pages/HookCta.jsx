import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  Briefcase,
  Check,
  Clock,
  Compass,
  Film,
  Shirt,
  Sparkles,
  Zap,
} from "lucide-react";
import PageFrame from "../components/PageFrame";
import PageHeader from "../components/PageHeader";
import SectionCard, { GroupLabel, SectionRevealBody, useUnlockReveal } from "../components/SectionCard";
import EmptyState from "../components/EmptyState";
import { Button } from "../components/ui/button";
import { Skeleton } from "../components/ui/skeleton";
import { DirectionSelect, MomentSelect, momentNamedPlace, profileMomentOptions, qualifyLocationLabel } from "../components/studio/ReviewPanels";
import { PresenterPhotoControl } from "../components/studio/SelectionPanels";
import HookLineEditor from "../components/studio/HookLineEditor";
import WorkspaceRecoveryNotice from "../components/WorkspaceRecoveryNotice";
import { useAccountOwner } from "../components/auth/AccountOwner";
import { useWorkspaceRecovery } from "../hooks/useWorkspaceRecovery";
import HookRenderPanel from "../components/studio/HookRenderPanel";
import VoiceModeControl from "../components/studio/VoiceModeControl";
import WardrobeWearerControl from "../components/studio/WardrobeWearerControl";
import EnergyControl from "../components/studio/EnergyControl";
import RefreshIconButton from "../components/studio/RefreshIconButton";
import HookPicksControl, { profileOutcomeLines, profileOutcomeMenuStale } from "../components/studio/HookPicksControl";
import OpeningToolsControl from "../components/studio/OpeningToolsControl";
import { DemoCtaGenerationEditor } from "./DemoCtaStudio";
import { useWizardDirections } from "./useWizardDirections";
import { useTourEligibility } from "../components/onboarding/OnboardingProvider";
import { api, getErrorMessage } from "../lib/api";
import { BUSY_ETA_SECONDS, formatBusyElapsed } from "../lib/busyEta";
import { activeAppFrom, rememberCurrentAppId } from "../lib/currentApp";
import { signalSaved } from "../lib/saveSignal";
import { useWorkspaceNavigation } from "../hooks/useWorkspaceNavigation";
import WorkspaceLeaveDialog from "../components/WorkspaceLeaveDialog";
import {
  describeEmptySelection,
  describeUnapprovedCount,
  partitionProfiles,
} from "../lib/profileSelection";
import { createHookCtaDraft, hookCtaDraftReducer } from "./hookCtaDraft";
import { hookPicksMatchStamp } from "../lib/hookBirthPicks";
import { PickRow } from "../components/studio/PickSelect";

/**
 * The Hook + CTA page (ADR 0244), built where the Stories page stood
 * before ADR 0243 removed it.
 *
 * One job: the founder picks an app and gets ONE feed-ready video —
 * a 4–5 second presenter hook flowing straight into their demo and
 * call to action — plus its post kit. A short hook + demo + CTA
 * posted as a regular TikTok/Reel beats standalone stories for views,
 * clicks and installs, so the page is shaped for that outcome and
 * nothing else: no script, no screen text, no sticker plan.
 *
 * One stacked canvas of section cards, NOT the Create Video wizard:
 * the founder picks an app, the page holds the saved draft that pick
 * makes, and the direction, the hook, the render, the demo finish and
 * the post kit stack below as further cards on the same canvas. A
 * plain visit starts fresh on a blank draft (ADR 0262): earlier
 * drafts stay in the database and their renders in History, and a
 * draft opens only through its own link — the drafts list that used
 * to stand at the foot of the page is removed (ADR 0287, Kasra's
 * order, superseding ADR 0262's list half).
 *
 * The draft is a VIDEO project carrying the hook_cta surface marker
 * (ADR 0244): its renders are ordinary video generations, so History,
 * post kits and analytics treat them as video renders. Saving follows
 * the wizard's pattern, unchanged in shape: a draft reducer owns the
 * picks and every field edit, the draft row is created in the
 * background once an app is picked (a draft calls no model — ADR
 * 0122's click-to-generate rule is about generation, and nothing here
 * generates), and later changes ride the ~1-second debounced,
 * validated server PATCH, each completion signalled by the one
 * green check in the top chrome (Nov 27 2026). No
 * mark-ready call follows it: the hook has no ready gate — its
 * readiness is its line, and the render panel below says so.
 */

// The hook's length pick (ADR 0244): the backend's SHORT_HOOK_SECONDS,
// mirrored — the pick is the whole set, there is no third length.

function isHookCtaProject(project) {
  return (project?.kind || "video") === "video" && (project?.surface || "") === "hook_cta";
}

// A draft nothing has touched since the create endpoint wrote it
// (ADR 0262): no hook and no script, no strategy, no photo attached,
// and every pick the page offers still at its create-time value —
// the voice on talking (Kasra's order, Nov 27 2026: the left stop
// is the default; ADR 0248's silent start superseded), the tone on
// catchy, the opening an action (the first
// stop since the App's choice removal, Nov 28 2026 — a draft that
// stands on it, whether it was created onto it or picked back
// to it, is untouched in every way this page can tell), the
// length at the create's 5 seconds, no place, wardrobe or focus
// chosen. A render cannot
// hide behind these fields either: a render needs a hook, and a
// hook writes the line, the strategy and the script version. Such a
// row is indistinguishable from a brand-new draft, so it is the one
// row a fresh visit may stand on as its blank canvas; anything with
// a mark on it is the founder's work and opens only on its own
// click. The test reads only what this page itself can move — the
// create's audience copy from the profile is the profile's, not a
// pick.
function isUntouchedHookCtaDraft(project) {
  if (!isHookCtaProject(project)) return false;
  const strategy = project.strategy;
  return (
    !String(project.hook_line || "").trim() &&
    !String(project.script || "").trim() &&
    (!strategy || (typeof strategy === "object" && Object.keys(strategy).length === 0)) &&
    (project.script_version || 0) === 0 &&
    !(project.assets || []).length &&
    !String(project.location || "").trim() &&
    !String(project.visual_direction || "").trim() &&
    (project.tone || "catchy") === "catchy" &&
    !String(project.hook_focus || "").trim() &&
    !String(project.hook_moment || "").trim() &&
    !String(project.hook_location_pick || "").trim() &&
    (project.hook_opening || "action") === "action" &&
    (project.voice_mode || "") === "talking" &&
    Number(project.duration_seconds || 5) === 5
  );
}

/* The declared wait and live timer on the hook flight's face
   (Dec 13 2026, the wizard's PlanFlightWait pattern carried to
   this page): a hook write that sat on "Writing the hook" for
   five minutes with no word is the failure this answers — the
   face names the wait the busyEta table declares for a hook
   ("in 50s", read from BUSY_ETA_SECONDS.hook, never a second
   copy of the number) and tracks the flight beside it as
   elapsed m:ss, counting up and keeping count past the
   declared wait. The clock is anchored on the flight's own
   start (hookFlightStartedAt), and its interval dies with the
   face: when the flight lands — a line, a recovered line, or
   an error — the busy state clears and this leaves with it. */
function HookFlightWait({ startedAt }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const started = Number(startedAt);
  const elapsedMs = Number.isFinite(started) ? now - started : 0;
  return (
    <span data-testid="hook-flight-wait" className="self-center text-sm font-normal tabular-nums text-muted-foreground">
      {` in ${BUSY_ETA_SECONDS.hook}s · ${formatBusyElapsed(elapsedMs)}`}
    </span>
  );
}

export default function HookCta() {
  const [params, setParams] = useSearchParams();
  const owner = useAccountOwner();
  const requestedProjectId = params.get("project")?.trim() || "";
  const updateParams = useRef(setParams);
  updateParams.current = setParams;
  const acceptedRoute = useRef("");
  const restoringRoute = useRef(null);
  const requestedProfile = useRef("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const loadPage = () => setLoadAttempt((attempt) => attempt + 1);

  const [profiles, setProfiles] = useState([]);
  const [loadState, setLoadState] = useState("loading");
  const [loadError, setLoadError] = useState(null);
  const [projectUnavailable, setProjectUnavailable] = useState(false);
  const [error, setError] = useState(null);
  const [drafts, setDrafts] = useState([]);
  // Whether the drafts read for the current app has settled. The tour
  // eligibility below reads the drafts list as its "nothing made yet"
  // signal, and an unsettled read also reports an empty list — the
  // settled flag is what separates "no drafts" from "not known yet",
  // the same loading guard the other tour pages register behind.
  const [draftsSettled, setDraftsSettled] = useState(false);
  // Which app the settled drafts belong to. A pick change leaves the
  // previous app's list on screen until the new read lands, and the
  // create effect below must not mistake that stale list (or its
  // settled flag) for the new app's answer.
  const [draftsFor, setDraftsFor] = useState("");
  const [saveStatus, setSaveStatus] = useState("");
  const [autosaving, setAutosaving] = useState(false);
  const [hookBusy, setHookBusy] = useState(false);
  const [hookError, setHookError] = useState(null);
  // When the standing hook flight began (the click, not the
  // model call — the save flush below is part of what the
  // founder sits through), anchoring the flight face's elapsed
  // count; null at rest.
  const [hookFlightStartedAt, setHookFlightStartedAt] = useState(null);
  const [draft, setDraft] = useState(() => createHookCtaDraft());
  const draftRef = useRef(draft);
  const scopeRef = useRef(0);
  const saveFlight = useRef(null);
  const hookFlight = useRef(null);
  const failedEdits = useRef(null);
  const dispatch = useCallback((action) => {
    if (action.type === "profile-selected" || action.type === "draft-opened") {
      scopeRef.current += 1;
      hookFlight.current = null;
      setHookBusy(false);
      setHookFlightStartedAt(null);
      setHookError(null);
      setSaveStatus("");
    }
    const pending = saveFlight.current;
    if (action.type === "edit-field" && pending?.scope === scopeRef.current) {
      action = { ...action, saving: pending.edits };
    }
    // Async saves and the Generate click must see the same draft immediately,
    // even before React commits the render which follows an acknowledgment.
    draftRef.current = hookCtaDraftReducer(draftRef.current, action);
    setDraft(draftRef.current);
  }, []);
  useEffect(() => () => {
    // Leaving the page inside the debounce still owes the save (ADR 0390): the
    // autosave timer is cleared on unmount, so the write it would have made is
    // made here instead. A save or a generation already in the air covers its
    // own snapshot. The scope then moves on, so a late answer cannot adopt
    // itself into a page that is gone.
    const current = draftRef.current;
    if (current.project && Object.keys(current.edits).length && !saveFlight.current && !hookFlight.current) {
      savePicksRef.current?.(scopeRef.current, current).catch(() => {});
    }
    scopeRef.current += 1;
  }, []);
  const { profileId, project, edits, picks } = draft;
  useEffect(() => {
    if (profileId) rememberCurrentAppId(profileId);
  }, [profileId]);
  const recovery = useWorkspaceRecovery({
    owner, kind: "quick-hook", recordId: project?.id, revision: project?.edit_revision,
    buffer: edits, confirmed: project || {},
  });

  const adoptOpenedDraft = useCallback((opened) => {
    if (!isHookCtaProject(opened)) {
      setError(
        (opened?.kind || "video") === "story"
          ? "That project is a story draft from the retired Stories page — its renders stay in History."
          : "That project is a hook video, not a Hook + CTA draft — it opens in Create Video instead."
      );
      return false;
    }
    dispatch({ type: "draft-opened", project: opened });
    signalSaved();
    return true;
  }, [dispatch]);

  // The picked app's Hook + CTA drafts, newest first (the list
  // endpoint's own order). Refetched when the app changes and when a
  // draft is created or opened, so the list the founder sees is the
  // server's.
  const openProjectId = project?.id || "";
  const projectRef = useRef(null);
  projectRef.current = project;
  useEffect(() => {
    if (!profileId) {
      setDrafts([]);
      setDraftsFor("");
      setDraftsSettled(true);
      return undefined;
    }
    setDraftsSettled(false);
    let cancelled = false;
    api
      .getHookCtaProjects(profileId)
      .then((data) => {
        if (!cancelled) {
          const rows = data.projects || [];
          setDrafts(rows);
          setDraftsFor(profileId);
          setDraftsSettled(true);
          // A plain visit opens FRESH (ADR 0262, superseding the
          // reopen ADR 0246 added): Kasra's page kept landing on his
          // last draft — its hook in the editor, its picks set, its
          // finished render standing in the frame — "the fucking
          // shit is still fucking showing here from before. It
          // didn't clear out." So no worked draft is ever adopted
          // here: the only row a visit may stand on is a completely
          // untouched one, which reads exactly like the new draft
          // it is, and when none exists the create effect below
          // mints the canvas instead. Worked drafts open only on
          // their own click in the list below, or by a ?project=
          // link, which names its draft and wins. A draft already
          // open is never swapped under the founder.
          if (!requestedProjectId && !projectRef.current) {
            const fresh = rows.find(isUntouchedHookCtaDraft);
            if (fresh) adoptOpenedDraft(fresh);
          }
        }
      })
      .catch(() => {
        // The list is a convenience beside the pickers, not the
        // page's load: a failed read empties it quietly rather than
        // failing the page over a sidebar.
        if (!cancelled) {
          setDrafts([]);
          setDraftsFor(profileId);
          setDraftsSettled(true);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [profileId, openProjectId, requestedProjectId, adoptOpenedDraft]);

  // Make sure a draft exists without the founder having to ask, the
  // wizard's ensureProject rule: as soon as an app is chosen, the
  // draft is created in the background. A draft calls no model, so
  // doing this eagerly costs nothing. It waits for the drafts read
  // above to settle for THIS app, and it stands down when that read
  // found a completely untouched draft: the read adopts that row as
  // the visit's blank canvas (ADR 0262), and creating anyway would
  // mint a duplicate empty beside it — creating first and asking
  // later is how every visit used to mint one (ADR 0246). Worked
  // drafts in the list do NOT stand it down: a fresh visit beside
  // them mints its one canvas, and the next visit reuses that row.
  const creatingKeyRef = useRef("");
  useEffect(() => {
    if (loadState !== "ready" || requestedProjectId || !profileId || project) return undefined;
    if (!draftsSettled || draftsFor !== profileId || drafts.some(isUntouchedHookCtaDraft)) {
      return undefined;
    }
    const key = profileId;
    if (creatingKeyRef.current === key) return undefined;
    creatingKeyRef.current = key;
    let cancelled = false;
    (async () => {
      try {
        const created = await api.createHookCtaProject({
          brand_profile_id: profileId,
        });
        if (cancelled) return;
        dispatch({ type: "project-received", project: created });
        signalSaved();
      } catch (err) {
        if (!cancelled) setError(getErrorMessage(err));
      }
    })();
    return () => {
      cancelled = true;
      // Unlatch this flight's key: if the pick changed mid-flight and
      // changes back, the page must be able to create again rather
      // than sit on a key whose draft it never adopted.
      if (creatingKeyRef.current === key) creatingKeyRef.current = "";
    };
  }, [loadState, requestedProjectId, profileId, project, draftsSettled, draftsFor, drafts, dispatch]);

  // Autosave: save ~1s after the last pick change, through the same
  // validated PATCH every draft edit rides. Silent saves never block
  // the pickers — the chrome's green check signals each
  // completed save instead, and a failure names itself beside
  // the app picker.
  const savePicks = useCallback((scope, current) => {
    const active = saveFlight.current;
    if (active?.scope === scope) return active.promise;
    const flight = { scope, edits: current.edits };
    saveFlight.current = flight;
    setAutosaving(true);
    const write = async () => {
      try {
        const updated = await api.updateStudioProject(current.project.id, flight.edits, current.project.edit_revision);
        // Only the draft session that started this write may adopt its answer.
        if (scopeRef.current === scope) {
          dispatch({ type: "picks-saved", project: updated, savedEdits: flight.edits });
          failedEdits.current = null;
          setSaveStatus("");
          signalSaved();
        }
      } catch (err) {
        if (scopeRef.current === scope) {
          failedEdits.current = flight.edits;
          setSaveStatus(`Could not autosave: ${getErrorMessage(err)}`);
        }
        throw err;
      }
    };
    // One write at a time, including across a draft switch: the new draft's
    // settings wait for the previous draft's write to settle.
    flight.promise = (active ? active.promise.catch(() => {}) : Promise.resolve())
      .then(write)
      .finally(() => {
        if (saveFlight.current === flight) {
          saveFlight.current = null;
          setAutosaving(false);
        }
      });
    return flight.promise;
  }, [dispatch]);
  const savePicksRef = useRef(null);
  savePicksRef.current = savePicks;
  // The moment refresh below moves its pick through changePick,
  // which is defined further down the page; it calls through
  // this ref.
  const changePickRef = useRef(null);
  const hasEdits = Object.keys(edits).length > 0;
  const autosaveProjectId = project?.id || "";
  useEffect(() => {
    if (!hasEdits || !autosaveProjectId || autosaving || hookBusy || failedEdits.current === edits) return undefined;
    const scope = scopeRef.current;
    const timer = setTimeout(() => {
      const current = draftRef.current;
      if (scopeRef.current !== scope || hookFlight.current || current.edits !== edits) return;
      savePicks(scope, current).catch(() => {}); // The autosave warning is set at the write.
    }, 1000);
    return () => clearTimeout(timer);
  }, [autosaveProjectId, autosaving, edits, hasEdits, hookBusy, savePicks]);

  const profileSwitch = useRef(false);
  const flushPicks = useCallback(async (scope) => {
    while (scopeRef.current === scope) {
      const pending = saveFlight.current;
      if (pending) {
        if (pending.scope === scope) await pending.promise;
        else await pending.promise.catch(() => {});
      } else if (Object.keys(draftRef.current.edits).length) {
        await savePicks(scope, draftRef.current);
      } else break;
    }
  }, [savePicks]);

  const navigation = useWorkspaceNavigation({
    dirty: hasEdits,
    isDirty: () => Object.keys(draftRef.current.edits).length > 0,
    queryKeys: ["project"],
    flush: () => hookFlight.current ? false : flushPicks(scopeRef.current),
    discard: () => {
      recovery.discardCurrent();
      dispatch({ type: "discard-edits" });
      failedEdits.current = null;
      setSaveStatus("");
    },
  });

  // AuthTokenBridge remounts this workspace when the account changes. The
  // controller belongs to a single route read within that account, even when
  // navigating back to the same ID before an earlier response arrives.
  useLayoutEffect(() => {
    if (restoringRoute.current === requestedProjectId) {
      restoringRoute.current = null;
      return undefined;
    }
    restoringRoute.current = null;
    const controller = new AbortController();
    const active = () => !controller.signal.aborted;
    const scope = scopeRef.current;
    const targetProfile = requestedProfile.current;
    requestedProfile.current = "";
    setLoadState("loading");
    setLoadError(null);
    setProjectUnavailable(false);
    setError(null);

    const loadRoute = async () => {
      try {
        // A route change can arrive while the debounce or a prior PATCH is
        // pending. Drain both that snapshot and any edits made after it.
        await flushPicks(scope);
      } catch (err) {
        if (!active() || scopeRef.current !== scope) return;
        setError(`Could not switch drafts. Your changes are still open. ${getErrorMessage(err)}`);
        setLoadState("ready");
        if (acceptedRoute.current !== requestedProjectId) {
          const previous = acceptedRoute.current;
          restoringRoute.current = previous;
          updateParams.current((query) => {
            const next = new URLSearchParams(query);
            if (previous) next.set("project", previous);
            else next.delete("project");
            return next;
          }, { replace: true });
        }
        return;
      }
      if (!active() || scopeRef.current !== scope) return;
      try {
        const [data, opened] = await Promise.all([
          api.getAppProfiles(controller.signal),
          requestedProjectId ? api.getStudioProject(requestedProjectId, controller.signal) : null,
        ]);
        if (!active() || scopeRef.current !== scope) return;
        const list = data.profiles || [];
        const { approved } = partitionProfiles(list);
        setProfiles(list);
        if (requestedProjectId) {
          if (opened?.id !== requestedProjectId || !isHookCtaProject(opened)) {
            setProjectUnavailable(true);
            setLoadError("This Quick Hook draft is no longer available. It may have been deleted or belong to another workflow.");
            setLoadState("failed");
            return;
          }
          adoptOpenedDraft(opened);
        } else {
          const selected = approved.find((item) => item.id === targetProfile) || activeAppFrom(approved);
          dispatch({ type: "profile-selected", id: selected?.id || "" });
        }
        acceptedRoute.current = requestedProjectId;
        setLoadState("ready");
      } catch (err) {
        if (!active() || scopeRef.current !== scope) return;
        const unavailable = Boolean(requestedProjectId && [403, 404].includes(err.response?.status));
        setProjectUnavailable(unavailable);
        setLoadError(unavailable
          ? "This Quick Hook draft is no longer available. It may have been deleted or you may have lost access."
          : getErrorMessage(err));
        setLoadState("failed");
      }
    };
    loadRoute();
    return () => controller.abort();
  }, [requestedProjectId, loadAttempt, adoptOpenedDraft, dispatch, flushPicks]);

  const selectProfile = async (id) => {
    if (!id || id === profileId || profileSwitch.current) return;
    profileSwitch.current = true;
    const scope = scopeRef.current;
    try {
      await flushPicks(scope);
      if (scopeRef.current !== scope) return;
      setError(null);
      if (requestedProjectId) {
        requestedProfile.current = id;
        setParams((query) => {
          const next = new URLSearchParams(query);
          next.delete("project");
          return next;
        });
      } else {
        dispatch({ type: "profile-selected", id });
      }
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      profileSwitch.current = false;
    }
  };

  // The effective value of any draft field: a pending edit wins,
  // then the saved row, then the caller's fallback. Every control
  // below reads through this, so what the founder sees is always
  // what the autosave is about to write.
  const editValue = (field, fallback = "") =>
    edits[field] !== undefined ? edits[field] : project?.[field] ?? fallback;
  // Create's editPick read (ADR 0361), the same shape on this
  // page (ADR 0364): the value a pick control may show as picked —
  // the field's effective value only when it stands OFF its
  // standing default, else nothing picked. Generation keeps
  // reading editValue untouched, so what renders is identical;
  // only the buttons' lit faces change.
  //
  // ADR 0373 completes the rule as on Create: a recorded pick
  // (the reducer's pick record, written by the same tap) wins
  // over the value test, so a clicked Character stays silent
  // stands picked even though silent is the standing default —
  // the value test alone made that pill read as unclickable.
  const editPick = (field, standingDefault) => {
    if (picks[field] !== undefined) return picks[field];
    const value = editValue(field, standingDefault);
    return value === standingDefault ? "" : value;
  };
  const editField = useCallback(
    (field, value, options = {}) =>
      dispatch({ type: "edit-field", field, value, ...options }),
    [dispatch]
  );

  // The page's copy of the newest generation for the open draft —
  // the render panel writes it, the finish step and the post kit
  // read it, the same shape Create Video keeps.
  const [generation, setGeneration] = useState(null);
  useEffect(() => {
    setGeneration(null);
  }, [openProjectId]);

  // The picked app's full profile, read for its outcome lines: the
  // profiles list is a trimmed picker projection without them, so
  // the focus pick's options (ADR 0247) come from this detail read.
  // A failed read leaves the focus without options — the control
  // then renders no Focus slider at all, and the
  // opening pick does not depend on it — rather than failing the page over
  // one control's options (the drafts read's rule).
  const [profileDetail, setProfileDetail] = useState(null);
  useEffect(() => {
    setProfileDetail(null);
    if (!profileId) return undefined;
    let cancelled = false;
    (async () => {
      try {
        const detail = await api.getAppProfile(profileId);
        if (!cancelled) setProfileDetail(detail);
      } catch {
        if (!cancelled) setProfileDetail(null);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [profileId]);
  const focusOptions = profileOutcomeLines(profileDetail);
  const focusMenuStale = profileOutcomeMenuStale(profileDetail);

  // Every outcome line shown this session (the variety round,
  // Nov 30 2026): the detail read's lines as they land and every
  // refreshed layer's lines after them, accumulated in shown
  // order. A Focus refresh sends the whole history as its avoid
  // list, so a line from two refreshes ago — replaced since and
  // gone from the profile — still never comes back. The record
  // resets with the app; it is a session memory, not a stored
  // one.
  const shownOutcomeLinesRef = useRef([]);
  useEffect(() => {
    shownOutcomeLinesRef.current = [];
  }, [profileId]);
  useEffect(() => {
    if (!profileDetail) return;
    const seen = shownOutcomeLinesRef.current;
    for (const line of profileOutcomeLines(profileDetail)) {
      if (line && !seen.includes(line)) seen.push(line);
    }
  }, [profileDetail]);

  // The Moment pick (Kasra's own idea, Nov 30 2026): the exact
  // situation the hook is built on, picked from the same detail
  // read's recorded usage moments. The display value heals like
  // the Focus pick's: a stored line the profile no longer carries
  // — or none stored yet — reads as the first standing moment,
  // which is also the moment generation resolves to, so the page
  // and the prompt always name the same situation. The pick is
  // its own: it combines freely with any location, wardrobe and
  // hook. (Create carries the pick too since Dec 4 2026, with the
  // opposite display rule — its page shows the raw stored pick,
  // because plan generation reads the raw value; see CreateVideo.)
  // The resolution stands above the Focus refresh because the
  // refresh now carries it (Dec 13 2026, below).
  const profileMoments = profileMomentOptions(profileDetail);
  const [momentOptionsOverride, setMomentOptionsOverride] = useState(null);
  useEffect(() => {
    setMomentOptionsOverride(null);
  }, [profileId]);
  const momentOptions = momentOptionsOverride ?? profileMoments;
  const storedMoment = editValue("hook_moment", "");
  const momentValue = momentOptions.includes(storedMoment)
    ? storedMoment
    : (momentOptions[0] || "");

  // The Focus refresh (ADR 0288): one click writes a fresh outcome
  // layer onto the profile from its stored facts and the returned
  // profile becomes the detail read, so the pick's options are the
  // fresh lines at once. A pick the new layer no longer carries
  // reads as the first standing line, the same as any line a
  // profile stops carrying (ADR 0247). The failure is the
  // refresh's own line, beside the control that asked. The
  // refresh also carries the resolved Moment pick (Kasra's
  // order, Dec 13 2026): the Result comes after the Moment, so
  // the fresh lines are written and judged as outcomes of that
  // exact situation, and the options the pick then offers tie
  // to the Moment the hook is built on. Flipping the Moment
  // pick afterwards re-deals nothing and spends nothing — the
  // standing options stay until the next refresh, which matches
  // the Moment standing then.
  const [focusRefreshing, setFocusRefreshing] = useState(false);
  const [focusRefreshError, setFocusRefreshError] = useState("");
  const refreshFocusOutcomes = async () => {
    if (!profileId || focusRefreshing) return;
    setFocusRefreshing(true);
    setFocusRefreshError("");
    try {
      const updated = await api.refreshProfileOutcomes(profileId, {
        avoid: [...shownOutcomeLinesRef.current],
        moment: momentValue,
      });
      setProfileDetail(updated);
    } catch (err) {
      setFocusRefreshError(getErrorMessage(err));
    } finally {
      setFocusRefreshing(false);
    }
  };
  // The Moment refresh rides the direction picks' own endpoint
  // with field "moment": three fresh situation lines for the
  // profile (Kasra's universal three cap, Dec 11 2026). The endpoint writes the fresh set onto the profile
  // as the recorded usage moments (the Focus refresh's shape)
  // and returns the standing set — the fresh moments in their
  // order, with the pick this refresh was sent holding the last
  // seat when the set does not carry it — so the returned list
  // IS the slider's new stops, no merge stands here any more.
  // The write is what makes a refreshed pick save at all
  // (Kasra's bug, Nov 30 2026): page-local moments were never
  // the profile's, the studio PATCH stored every refreshed pick
  // as cleared, and the toggle fell back to the first standing
  // moment — anything selected undid itself. The takeover
  // completes it: the pick moves to the first fresh moment
  // through changePick, the pick's own autosave path, so the
  // moment standing after a refresh is a recorded one the save
  // accepts. The failure is the refresh's own line, under the
  // card.
  const [momentRefreshing, setMomentRefreshing] = useState(false);
  const [momentRefreshError, setMomentRefreshError] = useState("");
  const refreshMomentOptions = async () => {
    if (!profileId || momentRefreshing) return;
    setMomentRefreshing(true);
    setMomentRefreshError("");
    try {
      const data = await api.refreshDirectionOptions(profileId, {
        field: "moment",
        avoid: momentOptions,
        currentPick: momentValue,
      });
      const fresh = Array.isArray(data?.options) ? data.options : [];
      if (fresh.length) {
        setMomentOptionsOverride([...fresh]);
        if (fresh[0] && fresh[0] !== momentValue) {
          changePickRef.current?.("hook_moment", fresh[0], { omitDefault: true, fallback: "" });
        }
      }
    } catch (err) {
      setMomentRefreshError(getErrorMessage(err));
    } finally {
      setMomentRefreshing(false);
    }
  };

  // A steering pick changed while a hook is on file (ADR 0247): the
  // line predates the picks until the founder regenerates it
  // themselves — a pick never regenerates on its own.
  const [picksStale, setPicksStale] = useState(false);
  useEffect(() => {
    setPicksStale(false);
  }, [openProjectId]);

  // Direction, through the wizard's own hook: the same option reads,
  // the same dispatch shape — the hook only ever dispatches on a
  // pick, never on load, so opening a draft cannot rewrite its
  // direction. The camera is not a pick on this page (ADR 0252):
  // every hook here shoots handheld selfie, so the hook is handed
  // the literal and the fixed-camera indoor rule (ADRs 0219/0233)
  // never engages — the location list is the full handheld set, a
  // stored "fixed" value on an older draft changes nothing here,
  // and the submit forces handheld again on the server side.
  const dispatchDraft = dispatch;
  // The Wardrobe refresh's grounding (Nov 30 2026): wardrobe
  // reads the location the render will show — the Moment-driven
  // place, computed below once dirSel stands, and read through
  // the ref at refresh time.
  const wardrobeLocationRef = useRef("");
  // The Wardrobe refresh's Moment grounding (Dec 14 2026):
  // wardrobe reads the resolved Moment too — the situation the
  // video happens in, assigned beside the location below once
  // momentValue stands, and read through the ref at refresh time.
  const wardrobeMomentRef = useRef("");
  const {
    directionOptions,
    dirSel,
    pickScenePart,
    refreshError: directionRefreshError,
    refreshProps: directionRefreshProps,
  } = useWizardDirections({
    profileId,
    project,
    angle: null,
    dispatchDraft,
    cameraSetup: "handheld",
    wardrobeLocationRef,
    wardrobeMomentRef,
    // The wearer pick (Dec 8 2026): the standing lists re-deal
    // to the pick, and a wardrobe refresh is grounded in it.
    wearer: editValue("wardrobe_wearer", ""),
  });

  // The Moment drives the location (Kasra's order, Dec 8 2026,
  // evening): HookSnap has no Location pick any more — the
  // toggle is removed from the row below, the backend resolves
  // the scene's place from the picked Moment alone (its named
  // place, else the app's choice), a stored hook_location_pick
  // is ignored there, and this page no longer writes it. The
  // Wardrobe refresh grounds on the same effective place the
  // render will show: the Moment's named place, qualified,
  // when the Moment names one (the standing Dec 8 2026 rule);
  // else the place standing on the row — the resolved place
  // the last hook generation stored — exactly the grounding
  // the app's choice always read here.
  const momentPlace = momentNamedPlace(momentValue);
  wardrobeLocationRef.current = momentPlace
    ? qualifyLocationLabel(momentPlace, momentValue)
    : dirSel.location || "";
  // The Wardrobe refresh reads the same resolved Moment (Dec 14
  // 2026): the situation itself, not only the place it names —
  // the outfits are written and judged for the moment whole.
  wardrobeMomentRef.current = momentValue;

  const refreshProject = useCallback(async () => {
    if (!project?.id) return;
    const scope = scopeRef.current;
    try {
      const fresh = await api.getStudioProject(project.id);
      if (scopeRef.current === scope && draftRef.current.project?.id === project.id) {
        dispatch({ type: "project-received", project: fresh });
      }
    } catch {
      /* the photo control narrates its own failures; a stale row is
         better than a failed page */
    }
  }, [dispatch, project?.id]);

  // The hook, on its click only (ADR 0122): pending edits are
  // flushed first so the hook is written from the saved direction
  // and length, then the returned row is adopted whole — it carries
  // the line and the strategy the render reads.
  //
  // birthSelection (Dec 11 2026) is the regeneration icon's one
  // job: the fresh line is written under the selection the
  // standing line was born under — the endpoint applies the
  // row's stamp to its working copy, so the flush above saves
  // the founder's current picks without the generation adopting
  // them. Every other caller writes under the current picks,
  // and the generation re-stamps the row with the picks it
  // consumed.
  const generateHook = async (birthSelection = false) => {
    if (!project || draftRef.current.project?.id !== project.id || hookFlight.current || profileSwitch.current) return;
    const id = project.id;
    const scope = scopeRef.current;
    // The draft session, not the row's id: only opening another draft or app
    // abandons this generation.
    const stillOpen = () => scopeRef.current === scope;
    hookFlight.current = true;
    setHookBusy(true);
    setHookError(null);
    setHookFlightStartedAt(Date.now());
    let savingSettings = true;
    // The row as it stood when the model call was made, captured
    // for the catch below (declared outside the try: the catch
    // reads them, and a const inside the try would not reach it).
    // The endpoint saves the finished hook (bumping the row's
    // script version) before it answers, so these two are how a
    // lost answer is told from a failed one.
    let versionBefore = 0;
    let lineBefore = "";
    try {
      // Join any active autosave, then drain edits made while it was in flight.
      // Never let a model request race a draft PATCH or use a click-time snapshot.
      await flushPicks(scope);
      if (!stillOpen()) return;
      savingSettings = false;
      const saved = draftRef.current.project;
      versionBefore = Number(saved?.script_version || 0);
      lineBefore = String(saved?.hook_line || "").trim();
      const hooked = await api.generateHookLine(id, {
        frame_seconds: Number(saved.duration_seconds) || undefined,
        expected_revision: saved.edit_revision,
        ...(birthSelection ? { use_birth_selection: true } : {}),
      });
      if (!stillOpen()) return;
      dispatch({ type: "project-received", project: hooked });
      setPicksStale(Object.keys(draftRef.current.edits).length > 0);
      signalSaved();
    } catch (err) {
      if (!stillOpen()) return;
      if (savingSettings) {
        setHookError(`Couldn't save your settings. Try generating again. ${getErrorMessage(err)}`);
        return;
      }
      // A failure the server answered with its own words (a
      // detail) is a generation that died before it saved —
      // its words stand. A failure with no answer in it — the
      // browser gave up waiting, the connection dropped, the
      // edge answered in the app's place — may be a hook that
      // LANDED: the endpoint saves before it answers, so the
      // row is re-read before the failure is believed. A row
      // whose version has moved past the click's, carrying a
      // line this tap did not start with, is the finished hook
      // arriving by the side door, and it is adopted whole,
      // exactly as the answer would have been. The read is
      // tried twice, a breath apart, for a save still landing;
      // then the original failure is shown and the button
      // frees, as it always has.
      let landed = null;
      if (!err?.response?.data?.detail) {
        for (let attempt = 0; attempt < 2 && !landed; attempt += 1) {
          if (attempt > 0) {
            await new Promise((resolve) => setTimeout(resolve, 3000));
            if (!stillOpen()) return;
          }
          try {
            const fresh = await api.getStudioProject(id);
            const freshLine = String(fresh?.hook_line || "").trim();
            if (
              Number(fresh?.script_version || 0) > versionBefore &&
              freshLine && freshLine !== lineBefore
            ) {
              landed = fresh;
            }
          } catch {
            /* the re-read failed too; the original error stands */
          }
        }
      }
      if (!stillOpen()) return;
      if (landed) {
        dispatch({ type: "project-received", project: landed });
        setPicksStale(Object.keys(draftRef.current.edits).length > 0);
        signalSaved();
      } else {
        setHookError(getErrorMessage(err));
      }
    } finally {
      if (stillOpen()) {
        hookFlight.current = null;
        setHookBusy(false);
        setHookFlightStartedAt(null);
      }
    }
  };

  // The caption preview (ADR 0353) lived in the Post kit card;
  // the card and the preview left the page together when Kasra
  // removed the Post kit section entirely (Nov 28 2026). The
  // preview endpoint itself is backend behavior and stands —
  // this page simply has no caller for it anymore.

  const { approved, unapproved } = partitionProfiles(profiles);
  // The Hook + CTA tour's first-run state (ADR 0244, on ADR 0118's
  // fork-page rule): the page has loaded, an approved app is picked,
  // no draft is open or created yet, and the app's draft list has
  // settled empty — the founder has not made a hook. A page with
  // drafts, an open draft, or a read still in flight never offers it.
  useTourEligibility(
    "hook-cta",
    loadState === "ready" && approved.length > 0 && !project && draftsSettled && drafts.length === 0
  );
  const hasHook = Boolean(String(editValue("hook_line")).trim());
  // ADR 0329: the spoken line area shows no field before a hook
  // exists — only the generated line shows there. Once a line
  // exists the editor stands for the rest of the visit, so
  // clearing the line while editing never unmounts it mid-edit.
  const [lineRevealed, setLineRevealed] = useState(false);
  useEffect(() => {
    if (hasHook) setLineRevealed(true);
  }, [hasHook]);
  const hookFinished = generation?.status === "completed";
  // The section cascade (ADR 0356, Kasra's order): every section
  // stands at its headline alone until the work above it is done,
  // then opens with everything it shows today — no toggle, no new
  // chrome, and the signals are this page's existing state only.
  // Choose an app stands open when the page is ready, and Place
  // and wardrobe opens with the draft it rides on. The hook opens
  // when place and wardrobe stand SELECTED (ADR 0357, Kasra's
  // correction to 0356 at his live review): the direction read
  // settling on its own opened it too early — the founder makes
  // the two picks first, then The hook reveals. The picks the
  // read matched in from the saved draft count, so a returning
  // project opens from its own state, and a hook already on file
  // proves the step was passed either way.
  // The render opens when a presenter photo is attached; Demo
  // + CTA opens when the render has finished. A section whose
  // own content already exists (a finished render) stands open
  // on that alone, so a returning project resolves open in
  // sequence from state. The presenter photo no longer follows
  // the collapse rule at all — see the last note below.
  //
  // Nov 28 2026 (Kasra's order, superseding the rule above for
  // this section): Demo + CTA does not stand at all until the
  // render has finished — no card, no heading, no placeholder,
  // no blank space; it renders only on hookFinished. When the
  // finish lands in the flow of work the section appears with
  // the unlock reveal (revealOnAppear below, armed by this
  // page's first interaction); a project that loads already
  // finished shows it standing from the start, unanimated, as
  // every section does at first paint. The Post kit section
  // that shared this gate left the page entirely under Kasra's
  // later same-day order — it renders in no state now, and its
  // caption preview (ADR 0353) went with it.
  //
  // Nov 28 2026 (Kasra's later order the same day, superseding
  // the cascade rule for this section): the presenter photo
  // does not stand at all until the hook line exists — no card,
  // no headline, no collapsed shell, no placeholder; it renders
  // only on hasHook. The gate is the line alone: a photo
  // already attached does not stand it early. The photo is not
  // stranded by that — it stays on the project, the render
  // still opens on it, and the section returns with the photo
  // shown the moment a line exists. When the line lands in the
  // flow of work the section appears with the unlock reveal
  // (revealOnAppear, armed by this page's first interaction —
  // the finish section's pattern); a project that loads with
  // its line on file shows it standing from the start,
  // unanimated, as every section does at first paint.
  const photoAttached = (project?.assets || []).some(
    (asset) => Boolean(asset) && asset.kind === "character_reference"
  );
  // The direction step's completion (ADR 0357): the Wardrobe
  // pick alone — the Location term the gate used to carry was
  // always satisfied (the pick rested on "App chooses"), and
  // since the Dec 8 2026 evening order removed the Location
  // toggle the gate reads as it always behaved.
  const directionPicked =
    Boolean(String(dirSel.wardrobe || "").trim());
  const hookSectionOpen = directionPicked || hasHook;
  const renderSectionOpen = photoAttached || hookFinished;
  const finishSectionOpen = hookFinished;
  // The appear arm for the finish-gated section: the
  // page's first interaction (a pick, a tap on Generate or
  // Render) is what makes its later appearance an in-flow
  // unlock worth animating. A page that loads with the video
  // already on file never arms before it mounts, so it stands
  // at first paint exactly as it does today.
  const [pageArmed, setPageArmed] = useState(false);
  useEffect(() => {
    const arm = () => setPageArmed(true);
    window.addEventListener("pointerdown", arm);
    window.addEventListener("keydown", arm);
    window.addEventListener("click", arm);
    return () => {
      window.removeEventListener("pointerdown", arm);
      window.removeEventListener("keydown", arm);
      window.removeEventListener("click", arm);
    };
  }, []);
  // The spoken-line area stands bare below The hook's card
  // (Kasra's order, Nov 28 2026 — the card covers the picks
  // only), and it opens under this same gate with the same
  // unlock reveal, so the step still reads as one opening.
  const hookEditorsReveal = useUnlockReveal(!hookSectionOpen);
  // The steering picks (ADR 0247) ride the same draft edits as every
  // other pick on the page; changing one over a written hook marks
  // the line as predating them — the note in the picks control says
  // so, and nothing rewrites the line until the founder presses
  // the freshness Generate button beside the line — the fresh
  // generate from the current picks (ADR 0265; the clearer-hook
  // suggestion left this page with ADR 0313).
  const changePick = (field, value, options = {}) => {
    if (hasHook) setPicksStale(true);
    editField(field, value, options);
  };
  changePickRef.current = changePick;
  // The Opening Tools (Kasra's order, Dec 10 2026): the row's
  // four on/off picks read through editValue like every pick
  // above, and a flip writes each changed tool's field through
  // the same changePick autosave — the control applies the
  // belief/cost link, so a flip can change two fields at once.
  // Charges stands in the set (Create's seat) but this page
  // renders no toggle for it and never writes it.
  const openingTools = {
    belief: editValue("opening_tool_belief", "") === "on",
    cost: editValue("opening_tool_cost", "") === "on",
    charges: editValue("opening_tool_charges", "") === "on",
    frame: editValue("opening_tool_frame", "") === "on",
  };
  const changeOpeningTools = (next) => {
    for (const key of ["belief", "cost", "charges", "frame"]) {
      if (Boolean(next[key]) !== openingTools[key]) {
        changePick(`opening_tool_${key}`, next[key] ? "on" : "", { omitDefault: true, fallback: "" });
      }
    }
  };
  // The line's birth selection (Kasra's order, Dec 11 2026): the
  // stamp the last generation wrote on the row, compared against
  // the live picks above. While they differ, the standing line
  // predates the current selection: the stale note stands in the
  // picks control and the freshness Generate button stands
  // beside the regeneration icon — the icon itself now writes
  // under the stamp, so the two never fight over which
  // selection a regeneration uses. A line with no stamp (one
  // written before the stamp existed) falls back to the session
  // flag the pick changes have always raised, until its first
  // generation under this build stamps it.
  const birthStamp = project?.hook_birth_picks || null;
  const hookStale = hasHook && (birthStamp
    ? !hookPicksMatchStamp({
        hook_focus: editValue("hook_focus", ""),
        hook_opening: editValue("hook_opening", "action"),
        hook_moment: editValue("hook_moment", ""),
        tools: openingTools,
      }, birthStamp, "hook")
    : picksStale);

  return (
    <PageFrame className="space-y-7">
      {/* The page carries its chooser card's name (Kasra's order,
          Dec 13 2026): the Quick Hook card opens this page, so the
          page is titled Quick Hook — superseding the chooser round's
          card-only rename. Route, test ids and behaviour unchanged. */}
      <PageHeader
        icon={Zap}
        title="Quick Hook"
        description="A short hook that flows straight into your demo and call to action."
        data-testid="hook-cta-header"
      />

      {error && (
        <p role="alert" className="text-sm text-destructive-text" data-testid="hook-cta-error">
          {error}
        </p>
      )}

      {loadState === "loading" && (
        <div className="surface" role="status" aria-label="Loading Quick Hook" data-testid="hook-cta-loading">
          <div className="space-y-3">
            <Skeleton className="h-4 w-1/3" />
            <Skeleton className="h-10 w-full rounded-xl" />
            <Skeleton className="h-24 w-full rounded-xl" />
          </div>
          <span className="sr-only">Loading…</span>
        </div>
      )}

      {loadState === "failed" && (
        <div className="surface space-y-4" data-testid="hook-cta-load-failed">
          <p role="alert" className="text-sm text-destructive-text">
            {loadError || "Quick Hook could not load."}
          </p>
          {projectUnavailable ? (
            <Button variant="secondary" asChild>
              <Link to="/hook-cta">Start a new Quick Hook</Link>
            </Button>
          ) : (
            <Button variant="secondary" onClick={loadPage}>Try again</Button>
          )}
        </div>
      )}

      {loadState === "ready" && approved.length === 0 && (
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
      )}

      {loadState === "ready" && approved.length > 0 && (
        <>
          <WorkspaceRecoveryNotice
            recovery={recovery}
            revision={project?.edit_revision}
            onRestore={(text) => {
              for (const [field, value] of Object.entries(text)) editField(field, value);
            }}
          />
          <SectionCard bare title="Choose an app" icon={Briefcase} data-testid="hook-cta-setup-card">
            {/* Nov 27 2026 (Kasra's order): this section stands
                bare — no card around it. One small control inside
                a full-width card read as mostly empty space, and
                the eye noticed the space because the box drew it;
                with no box there is no empty width to notice. The
                heading, the subtitle and the pick row stand on
                the page exactly as they stood in the card. The
                unapproved panel below keeps its own inset chrome:
                it is an aside, not the section's container. */}
            <div className="space-y-4">
              <p className="text-sm text-muted-foreground" data-subtitle="">
                Pick an approved app to start a fresh hook.
              </p>
              {/* The pick wears the studio's tile element now (Dec 24
                  2026, Kasra's order): the same tiles the Full Video
                  step's head carries, one switch design on both pages,
                  in place of the drop-down pill that stood here alone
                  in its row (Nov 27 2026). Picking a tile is the pick
                  the drop-down made — selectProfile, unchanged. The
                  autosave's saved signal is still the one green check
                  in the top chrome, and no save words stand on the
                  page. A failed autosave still names itself here —
                  a failure is not a status whisper, and a silent one
                  would read as saved work that never landed. */}
              <div className="grid max-w-[760px] grid-cols-1 gap-2 md:grid-cols-2" data-testid="hook-cta-app-picker">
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
              {saveStatus && (
                <p
                  role="alert"
                  data-testid="hook-cta-autosave-status"
                  className="text-sm text-destructive-text"
                >
                  {saveStatus}
                </p>
              )}
              {unapproved.length > 0 && (
                <div className="inset-panel" data-testid="hook-cta-unapproved-panel">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
                    <div className="min-w-0 flex-1">
                      <GroupLabel>
                        {describeUnapprovedCount(unapproved.length)}
                      </GroupLabel>
                      <p className="mt-1 text-sm text-muted-foreground" data-subtitle="">
                        Approve draft profiles first so they can generate hooks.
                      </p>
                      <Button variant="secondary" size="sm" asChild className="mt-3">
                        <Link to="/brand">Review in App Profile</Link>
                      </Button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </SectionCard>

          {project && (
            <SectionCard title="Place and wardrobe" icon={Compass} data-testid="hook-cta-direction-card">
              {/* Layout reset: the body's groups start at the
                  card's inset on the one line; the trio keeps the
                  body's full width, so its dividers stand exactly
                  between their groups (ADR 0364's rule). */}
              {/* The shared pick-body height (Kasra's order,
                  Nov 28 2026): this body and The hook's body
                  carry .hook-snap-pick-body, so the two cards
                  stand at one height — see index.css. */}
              <div className="hook-snap-pick-body space-y-4">
                {/* Nov 27 2026 (Kasra's order, from his mockup):
                    Voice, Location and Wardrobe stand on ONE line
                    in .section-trio — the pair mechanism carried to
                    three areas, dividers between them. Nov 30 2026
                    (Kasra's own idea): the Moment pick joins the
                    row beside Location, as its OWN pick — the row
                    stood on the trio's four-column variant
                    (.section-quad), the same divider mechanism at
                    four areas. Dec 8 2026 (Kasra's evening order):
                    the Location pick leaves the row whole — its
                    slider and its New options link are gone, the
                    Moment alone drives the scene's place, and the
                    row stands on the trio's three areas again:
                    Voice, Moment and Wardrobe. Dec 9 2026
                    (Kasra's order): the Energy pick joins as the
                    fourth area and the row stands on the quad
                    variant once more — Voice, Moment, Wardrobe,
                    Energy. Later the same day (Kasra's order,
                    the combined round): the Clothing for block
                    leaves the wardrobe column it was stacked in
                    and stands as its own area beside it, so the
                    whole section lands in one row of five areas
                    on the quint — Voice, Moment, Clothing for,
                    Wardrobe, Energy — at the unified smaller
                    toggle size the same round sets, with no
                    overlap at the row's widths. The voice pick
                    itself is unchanged
                    (ADR 0246): the character talks, or stays silent
                    and TikTok's text-to-speech carries the line
                    instead; it reads pickedValue the way Create
                    does (ADR 0361) — a create-fresh project stands
                    silent at the render, so no voice button stands
                    lit before a click; the silent note stays,
                    inside the Voice area. Each DirectionSelect
                    heading wears the one GroupLabel eyebrow face
                    with its own icon (ADR 0364), the four standing
                    picks stand as slider stops, and stay slider
                    stops through New options — the fresh set
                    becomes the stops, the face never swaps to
                    pills (Nov 27 2026, superseding ADR 0365's
                    two; the slider form, Nov 27 2026; the face
                    held, Nov 28 2026). (The plan-default line
                    that stood under the row is removed whole,
                    Kasra's order, Dec 12 2026 — it sat outside
                    every toggle, like the shared info line the
                    same order removes.) Below
                    1024px the trio stacks and the stylesheet's
                    rhythm puts a hairline between each two groups. */}
                {/* The unified selection design (Dec 11 2026):
                    the row stands inside PickRow, whose polished
                    fading dividers separate the five columns.
                    No line stands under the row (Kasra's order,
                    Dec 12 2026): a pick's value lives only
                    inside its own drop-down. */}
                <PickRow rowClassName="section-trio section-quint">
                  <div className="space-y-2">
                    <VoiceModeControl
                      value={editValue("voice_mode", "talking")}
                      pickedValue={editPick("voice_mode", "talking")}
                      onChange={(value) => editField("voice_mode", value, { omitDefault: true, fallback: "talking" })}
                      asSlider
                      voiceSource={editValue("voice_source", "model")}
                      voiceSourcePicked={editPick("voice_source", "model")}
                      onVoiceSourceChange={(value) => editField("voice_source", value, { omitDefault: true, fallback: "model" })}
                      hasSavedVoice={Boolean(profileDetail?.voice_id)}
                    />
                  </div>
                  <div className="space-y-2">
                    {/* The Moment pick (Kasra's own idea, Nov 30
                        2026): the profile's own usage moments as
                        full situation lines on the same slider —
                        no explainer under it, like every pick.
                        It rides the draft as hook_moment through
                        the same changePick autosave as the hook
                        picks, so a change over a written hook
                        marks the line stale the same way. */}
                    <MomentSelect
                      id="hook-cta-moment"
                      testId="hook-cta-moment"
                      label="Moment"
                      labelIcon={Clock}
                      value={momentValue}
                      onPick={(value) => changePick("hook_moment", value, { omitDefault: true, fallback: "" })}
                      options={profileDetail ? momentOptions : undefined}
                      refresh={{
                        onRefresh: refreshMomentOptions,
                        refreshing: momentRefreshing,
                        refreshTestId: "hook-cta-moment-refresh",
                      }}
                    />
                  </div>
                  <div className="space-y-2">
                    {/* The wearer pick stands above the clothing
                        options in the wardrobe section itself
                        (Kasra's order, Dec 8 2026): it steers
                        which outfits are offered and nothing
                        else, and changing it clears the wardrobe
                        pick in the same save (the server's
                        re-deal), so the options beside it re-deal
                        to the new setting on the spot. Since the
                        combined round (Kasra's order, Dec 9 2026)
                        the pick stands as its OWN area in the
                        row, beside the Wardrobe area — no longer
                        stacked over the clothing options in the
                        wardrobe column — one line, same height,
                        no text changed. */}
                    <WardrobeWearerControl
                      testId="hook-cta-wardrobe-wearer"
                      value={editValue("wardrobe_wearer", "")}
                      onChange={(value) => editField("wardrobe_wearer", value, { omitDefault: true, fallback: "" })}
                    />
                  </div>
                  <div className="space-y-2">
                    <DirectionSelect
                      id="hook-cta-wardrobe"
                      testId="hook-cta-wardrobe"
                      label="Wardrobe"
                      labelIcon={Shirt}
                      value={dirSel.wardrobe}
                      onPick={pickScenePart("wardrobe")}
                      options={directionOptions?.wardrobe}
                      placeholder="Choose wardrobe…"
                      refresh={directionRefreshProps("wardrobe", "hook-cta-wardrobe-refresh")}
                      asSlider
                      info="What the presenter wears — the options follow the moment's place."
                    />
                  </div>
                  <div className="space-y-2">
                    {/* The Energy pick (Kasra's order, Dec 9
                        2026) joins the row as its fourth area —
                        the row stands on the quad variant again:
                        how alive she is on screen, resting on
                        Lively, steering the whole performance at
                        render time and nothing else here. It
                        rides the draft like the voice pick:
                        picking the resting Lively over a stored
                        level writes, and over an unset project
                        writes nothing, the server resolving
                        unset to Lively on read. */}
                    <EnergyControl
                      testId="hook-cta-energy"
                      value={editValue("energy", "lively")}
                      onChange={(value) => editField("energy", value, { omitDefault: true, fallback: "lively" })}
                    />
                  </div>
                </PickRow>
                {directionRefreshError && (
                  <p role="alert" data-testid="hook-cta-direction-refresh-error" className="text-sm text-destructive-text">
                    {directionRefreshError}
                  </p>
                )}
                {momentRefreshError && (
                  <p role="alert" data-testid="hook-cta-moment-refresh-error" className="text-sm text-destructive-text">
                    {momentRefreshError}
                  </p>
                )}
              </div>
            </SectionCard>
          )}

          {project && (
            <>
            <SectionCard title="The hook" icon={Zap} data-testid="hook-cta-hook-card" collapsed={!hookSectionOpen}>
              {/* The shared pick-body height (Kasra's order,
                  Nov 28 2026): this body and Place and
                  wardrobe's body carry .hook-snap-pick-body, so
                  the two cards stand at one height — see
                  index.css. While the card stands collapsed the
                  body is hidden and the height rests with it. */}
              <div className="hook-snap-pick-body space-y-4">
                {/* ADR 0351: no hook length pick — a HookSnap video is
                    always five seconds, so there is nothing to choose
                    and no 4/5 buttons to show. The server pins the
                    length the same way. */}
                {/* The steering picks (ADR 0247) stand above the
                    generate action they steer: the focus, tone
                    and opening the hook is written with, each
                    standing on its first pick (the App's choice
                    stop was removed Nov 28 2026). On this page
                    the tone and opening stand as drop-downs
                    (Kasra's order, Nov 27 2026; the unified
                    face, Dec 11 2026).
                    (The shape pick stood here too until Dec 16
                    2026, when the app took the hook's form over:
                    no shape control stands on this page now, and
                    generation resolves the form from these picks.)
                    The Opening Tools (Kasra's order, Dec 10
                    2026) stand as a column of the picks row
                    (Kasra's order, Dec 11 2026, from his live
                    screenshots — the tools' own full-width row
                    above the picks is gone, so this card's row
                    reads as one even row, unified with
                    Place and Wardrobe's row): the control is
                    handed into the picks control below. Three of
                    the four tools stand here — Charged middle
                    beats has no seat on this page, because
                    HookSnap has no script middle to charge.
                    Every tool rests off; a flip rides the same
                    draft autosave as the picks. */}
                <HookPicksControl
                  focusOptions={focusOptions}
                  focus={editValue("hook_focus", "")}
                  onFocusChange={(value) => changePick("hook_focus", value, { omitDefault: true, fallback: "" })}
                  onRefreshFocus={refreshFocusOutcomes}
                  focusRefreshAsLink
                  focusRefreshing={focusRefreshing}
                  focusRefreshError={focusRefreshError}
                  tone={editValue("tone", "catchy")}
                  onToneChange={(value) => changePick("tone", value, { omitDefault: true, fallback: "catchy" })}
                  opening={editValue("hook_opening", "action")}
                  onOpeningChange={(value) => changePick("hook_opening", value, { omitDefault: true, fallback: "action" })}
                  openingTools={(
                    <OpeningToolsControl
                      inRow
                      testId="hook-cta-opening-tools"
                      showCharges={false}
                      tools={openingTools}
                      onChange={changeOpeningTools}
                    />
                  )}
                  picksAsSliders
                  hasHook={hasHook}
                  focusStale={focusMenuStale}
                  stale={hookStale}
                />
              </div>
            </SectionCard>

            {/* The container covers the four pick groups only
                (Kasra's order, Nov 28 2026, approved from the
                Now/Proposed mockup): the spoken-line area below
                stands bare, with no card around it — the tall
                container's dead space beside the button is gone,
                the same dead-space doctrine as the page's other
                bare sections. It opens under the card's own gate
                and grows open with the same Expand reveal, so
                the step still reads as one opening. */}
            <SectionRevealBody
              collapsed={!hookSectionOpen}
              revealing={hookEditorsReveal.revealing}
              inFlow={hookEditorsReveal.inFlow}
            >
              {/* The spoken line area (ADR 0254): the line
                  itself and the page's one hook button at the area's
                  foot, in that order in BOTH states — Generate the
                  hook before a line exists, Generate a new hook once
                  one does (ADR 0313: the one button is a generate in
                  both states; the clearer-hook suggestion that shared
                  the foot under ADRs 0249/0287 is gone from this
                  page). Kasra ruled the
                  button acts on the line, so it stands inside this
                  area under the editor — it used to render ahead of
                  the area, above the line it refines. The area
                  stands before a line exists too: the editor renders
                  gracefully empty (a labelled field, no checks or
                  warnings of its own), so the order — line first,
                  button under it — holds from the first visit and
                  the control never changes home. ADR 0329
                  supersedes the empty-editor half of that standing
                  on this page: the editor now renders only once a
                  hook line exists, so no blank field stands in the
                  area before the first generate. Dec 13 2026
                  (Kasra's order) supersedes the foot seat for the
                  re-roll: once a line exists, the Generate a new
                  hook icon stands on the editor's HOOK LINE title
                  row, to the title's right (the editor's
                  titleAction seat); the first generation's button
                  keeps the foot, as does the freshness Generate
                  while it stands. */}
              {/* Layout reset: the spoken-line area's editor and
                  its button row start at the one inset line —
                  nothing centered. The area's label and subtitle
                  are deleted whole (Kasra's order, Nov 28 2026):
                  no heading stands over the editor now. The area
                  carries the cards' inline inset through
                  .hook-editors-area (Kasra's order, Nov 29 2026)
                  — bare, it stood flush at the page's edge
                  before, proud of the presenter photo row. */}
              <div className="hook-editors-area space-y-7" data-testid="hook-editors">

                {lineRevealed && (
                  <HookLineEditor
                    projectId={project.id}
                    value={editValue("hook_line")}
                    onChange={(next) => editField("hook_line", next)}
                    clipLabel="short hook clip"
                    suggestClearerHook={false}
                    titleAction={hasHook ? (
                      <RefreshIconButton
                        label="Generate a new hook"
                        testId="hook-generate-new"
                        refreshing={hookBusy}
                        onClick={() => generateHook(true)}
                      />
                    ) : null}
                  />
                )}

                {/* The generation's runner-up hooks (Kasra's order,
                    Nov 29 2026): the bake-off wrote more lines than
                    the one that shipped, and its top two gate-passing
                    runners-up stand here as plain tappable rows — a
                    tap swaps the line in through the same autosave
                    edit as typing it, and the server exchanges the
                    two lines, so the replaced hook takes the seat
                    and can be tapped back. No group stands when the
                    generation left no runner-ups, and none stands
                    while the founder's own edit of the line is
                    unsaved. The generated highlight stays on the
                    main hook line alone; these stand as plain text. */}
                {lineRevealed && edits.hook_line === undefined
                  && (project?.hook_alternates || []).length > 0 && (
                  <div className="space-y-2" data-testid="hook-alternates">
                    {/* Dec 14 2026 (Kasra's order): the group's heading
                        takes the app's title face step like the card
                        titles — at the old face it shared size and
                        colour with the alternate lines under it and
                        differed only in weight. The alternates keep
                        their exact face and words. */}
                    <p className="font-display text-base font-semibold tracking-tight">More from this generation</p>
                    {(project.hook_alternates || []).map((alternate) => (
                      <button
                        key={alternate}
                        type="button"
                        className="block w-full text-left text-sm text-muted-foreground underline-offset-4 hover:underline"
                        onClick={() => editField("hook_line", alternate)}
                        data-testid="hook-alternate"
                      >
                        {alternate}
                      </button>
                    ))}
                  </div>
                )}

                {/* No Craft check UI stands on this page (Kasra's
                    removal order, Nov 28 2026, superseding his
                    Nov 27 2026 order that placed the card here):
                    the hook's quality_report still rides the
                    generation payload and Create keeps its Craft
                    check — only HookSnap's rendering of the card
                    is gone, so the editors block holds the line
                    editor and the generate row alone. */}

                {/* The card's ONE hook button (ADR 0313,
                    superseding the Hook + CTA half of ADR 0249's
                    stateful button and ADR 0287's side-by-side row):
                    before a line exists it is Generate the hook,
                    driving the generation flow from the picks above;
                    once a line exists the only button in the row is
                    Generate a new hook (ADR 0265's fresh generate,
                    now standing alone) — it runs the first generation
                    again from the current picks, the same generateHook
                    handler flushing the picks as they stand now, and
                    its result is the line on file directly, never a
                    suggestion. Suggest a clearer hook is gone from
                    this page: Kasra ruled the two hook buttons were
                    too much — "Just keep generate a new hook" — and
                    the editor above mounts without its own rewrite,
                    so no suggestion stands anywhere in the area.
                    Create Video's Review keeps its own clearer-hook
                    button (ADR 0205 untouched). The generate busy
                    state is plain: no countdown rides this wait
                    (Kasra's order) — the plan and angle countdowns
                    elsewhere keep theirs. ADR 0382: once a line
                    exists, the re-roll is a third-tier control, so
                    Generate a new hook stands as an icon + text
                    link in this row; the first generation below
                    keeps its accent button, because a first
                    generation is a step action, not a regenerate.
                    Dec 9 2026 (Kasra's order, superseding the face):
                    the re-roll stands as the shared refresh icon
                    button — the cycling icon alone, named "Generate
                    a new hook" in its label, its arrows spinning
                    while the hook is written.
                    Dec 11 2026 (Kasra's order): the icon's job is
                    now the birth selection alone — it writes the
                    fresh line under the selection the standing
                    line was born under, never silently adopting a
                    changed pick. While the live picks differ from
                    that stamp, the freshness Generate button
                    stands beside it in the first generation's
                    accent face: its tap is the current-picks
                    generation, which re-stamps the line and hides
                    the button; changing the picks back to the
                    stamp hides it too. No pick change ever fires
                    a generation on its own.
                    Dec 13 2026 (Kasra's order, superseding the
                    icon's seat below): the Generate a new hook
                    icon no longer stands in this row — it sits
                    to the RIGHT of the HOOK LINE title, on the
                    title's own line, handed into the editor above
                    as its titleAction. Same icon, same label,
                    same click, same spinning face. This row now
                    holds only the first generation's accent
                    button (before a line exists) and, while the
                    picks differ from the stamp, the freshness
                    Generate; with neither standing, the row
                    renders nothing. The error line below is
                    unchanged. */}
                <div className="space-y-2">
                  {(!hasHook || hookStale) && (
                  <div className="flex flex-wrap items-start gap-2">
                  {hasHook ? (
                    <Button
                      variant="accent"
                      onClick={() => generateHook(false)}
                      disabled={hookBusy}
                      busy={hookBusy}
                      data-testid="hook-generate-stale"
                    >
                      Generate
                    </Button>
                  ) : (
                    <Button
                      variant="accent"
                      onClick={() => generateHook(false)}
                      disabled={hookBusy}
                      busy={hookBusy}
                      data-testid="hook-generate"
                    >
                      <Sparkles className="h-4 w-4" />
                      {hookBusy ? "Writing the hook" : "Generate the hook"}
                    </Button>
                  )}
                  {hookBusy && <HookFlightWait startedAt={hookFlightStartedAt} />}
                  </div>
                  )}
                  {hookError && (
                    <p role="alert" className="text-sm text-destructive-text" data-testid="hook-generate-error">
                      {hookError}
                    </p>
                  )}
                </div>
              </div>
            </SectionRevealBody>
            </>
          )}

          {/* ADR 0355: the presenter photo section stands above the
              Render the hook card — Kasra's reorder, superseding ADR
              0326's bottom placement — and Demo + CTA closes the
              page. Its list is faces only: the embedded library
              keeps character_reference assets (see AssetLibrary,
              ADR 0326). The control keeps its own panel and label,
              as in the wizard.
              Nov 28 2026 (Kasra's later order): the section renders
              only once the hook line exists — before that it is
              absent from the page entirely, not collapsed — and
              when the line lands in the flow of work it appears
              with the unlock reveal (revealOnAppear, armed by the
              page's first interaction, like the finish section). */}
          {project && hasHook && (
            <PresenterPhotoControl
              project={project}
              profileId={profileId}
              busy={false}
              card
              flat
              revealOnAppear={pageArmed}
              onEnsureProject={async () => project}
              onProjectChanged={(updated) => dispatch({ type: "project-received", project: updated || project })}
              onRefreshProject={refreshProject}
              onProjectAssetsChanged={(assets, confirmed) => {
                if (draftRef.current.project?.id !== project.id) return;
                dispatch({ type: "project-received", project: { ...project, ...confirmed, assets } });
              }}
            />
          )}

          {/* No headline stands over the render (Kasra's order,
              Nov 28 2026): only the all-caps title and its icon
              came off — the section, its collapse and everything
              inside it stand exactly as before. */}
          {project && (
            <SectionCard bare data-testid="hook-cta-render-card" aria-label="Render the hook" collapsed={!renderSectionOpen}>
              <div className="space-y-4">
                <HookRenderPanel
                  project={{
                    ...project,
                    duration_seconds: editValue("duration_seconds", project.duration_seconds),
                    voice_mode: editValue("voice_mode", project.voice_mode || "talking"),
                  }}
                  generation={generation}
                  onGenerationChange={setGeneration}
                  hasUnsavedEdits={hasEdits}
                  autosaving={autosaving}
                />
              </div>
            </SectionCard>
          )}

          {project && hookFinished && (
            <SectionCard title="Demo + CTA" icon={Film} data-testid="hook-cta-finish-card" collapsed={!finishSectionOpen} revealOnAppear={pageArmed}>
              <div className="space-y-4">
                <DemoCtaGenerationEditor key={generation.id} generationId={generation.id} />
              </div>
            </SectionCard>
          )}

        </>
      )}
      <WorkspaceLeaveDialog navigation={navigation} />
    </PageFrame>
  );
}
