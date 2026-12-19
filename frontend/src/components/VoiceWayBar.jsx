import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Pause, Play } from "lucide-react";
import {
  buildQuestions,
  heardSpeechText,
  pauseVoiceSpeech,
  questionSpeechLines,
  resumeVoiceSpeech,
  setVoiceSpeechProvider,
  speakVoiceLines,
  stopVoiceSpeech,
  voiceSpeechSupported,
} from "../lib/voiceWay";
import { useReducedMotionPreference } from "../lib/reducedMotion";
import { api } from "../lib/api";

/**
 * The Voice Guide's walk (Dec 4 2026, Kasra's order; the reading
 * bar removed Dec 14 2026, Kasra's order; the click panel
 * Dec 17 2026, Kasra's order, approved from the mock; click-only
 * Dec 18 2026, Kasra's order, approved from the mock; the guide
 * container Dec 18 2026, Kasra's order, approved from the mock).
 *
 * The walk's face is the guide container the page parks at the
 * top of the step: the container itself — its solid surface, its
 * head row with the guide's name and the On switch — is the
 * page's (CreateVideo renders it, and this bar renders inside
 * it). Inside the container the walk shows only the current
 * question's line, a hint pointing at the question's own section
 * below, and one pill control bar carrying Back, Pause/Resume
 * and Forward. The choices stand ONCE, in their real sections:
 * the panel copies of the choices are removed whole (Dec 18
 * 2026, Kasra's order), so as the walk moves from question to
 * question the page scrolls on its own to the section the
 * question belongs to — the section wears the `voice-now`
 * outline, and the founder sees the real choices (the presenter
 * photo's images included) and picks there. Her voice still
 * carries the choices: she reads each question and each choice
 * aloud exactly as before, and says the pick back.
 *
 * The tap is the only answer (Dec 18 2026): the walk never asks
 * for the microphone and never listens — no hearing stands
 * anywhere in it. A pick landed on the standing control the
 * question belongs to is the walk's answer, watched for in the
 * question's own value, and lands through the very `applyPick`
 * every answer lands in, so the draft, the autosave and the
 * green check see the one pick. The page feeds the walk the
 * step's questions as descriptors — live options, the standing
 * pick, the section each question lives in — and the walk
 * applies every answer through the page's own handlers
 * (`onApply`).
 *
 * Back and Forward (Dec 18 2026, Kasra's order) move the walk
 * between the questions it has already stood on: moving re-reads
 * the question it lands on and scrolls to its section, exactly
 * like arriving there in the flow, and moving alone never
 * answers anything — picking again on a revisited question
 * writes that step's field through the same pick path,
 * overwriting the earlier pick. A question with a single
 * possible choice answers itself the moment the walk reaches
 * it, so the arrows step over those: there is never a choice to
 * revisit on them.
 *
 * The guide's own voice stands whole: she reads each question
 * and each choice aloud, says the pick back, and Pause/Resume
 * holds her where she stands.
 *
 * Nothing is recorded: the walk keeps no transcript of anything,
 * because nothing is ever heard.
 */
export default function VoiceWayBar(props) {
  // The switch renders either way, but a browser that cannot speak
  // gets the plain statement instead of a walk that cannot start.
  // The statement stands inside the page's guide container, under
  // its head row, like the walk itself.
  if (!voiceSpeechSupported()) {
    return (
      <div data-testid="voice-way-unavailable">
        <p className="text-sm text-muted-foreground">
          This browser cannot speak, so the Voice Guide cannot run here.
        </p>
      </div>
    );
  }
  return <VoiceWalk {...props} />;
}

function VoiceWalk({ questions, onApply, onExhausted, onStop, paused, onPauseChange }) {
  const queue = buildQuestions(questions);
  const reduceMotion = useReducedMotionPreference();
  const [activeId, setActiveId] = useState(null);
  const [consumed, setConsumed] = useState([]);
  const [phase, setPhase] = useState("idle");
  // The questions the walk has stood on, in the order it first
  // stood on them (Dec 18 2026): the arrows' whole map. Back and
  // Forward travel this trail inside the queue's current order,
  // so a re-pick that changes what follows re-shapes the reach
  // on its own.
  const [trail, setTrail] = useState([]);
  const sessionRef = useRef({ key: "" });
  // The spoken-line chain's guard: asking speaks its lines one
  // at a time, and anything that ends the turn — a landed pick,
  // a step taken by the arrows, the walk moving on — bumps the
  // chain, so a retired line's end can never speak the next line
  // over the say-back. A segment that came due while the pause
  // hold stood waits in `pendingSegmentRef` for the resume.
  const chainRef = useRef(0);
  const pendingSegmentRef = useRef(null);
  const pausedRef = useRef(paused);
  const cycleBaseRef = useRef({ value: "", satisfied: false });
  const exhaustedRef = useRef(false);
  const trailRef = useRef([]);
  // The last question the auto-scroll moved the page for: the
  // scroll fires on a true step change alone, never on a
  // re-render over the same question, so a founder who scrolls
  // away by hand mid-question is not dragged back.
  const lastScrollRef = useRef(null);
  const handlersRef = useRef({ onApply, onExhausted, onStop });
  handlersRef.current = { onApply, onExhausted, onStop };

  // The made voice (Dec 5 2026, Kasra's order): while the walk
  // stands, the app's own speech route is the voice the turns are
  // made in; the engine falls back to the device voice on any
  // failure, so registering the provider can only improve the
  // voice, never lose it. Cleared on unmount, like every sound
  // the walk makes.
  useEffect(() => {
    if (typeof api.voiceWaySpeech === "function") {
      setVoiceSpeechProvider((text) => api.voiceWaySpeech(text).catch(() => null));
    }
    return () => setVoiceSpeechProvider(null);
  }, []);

  // The pause hold (Dec 14 2026, Kasra's order): the page's
  // toggle beside the switch speaks through the `paused` prop.
  // While it stands, the engine holds the turn's sound where
  // it is — on whichever path is playing — and the ask cycle
  // below starts nothing new, because the turn's end, which
  // the whole walk waits on, cannot land while its sound is
  // held. Clearing it resumes the very sound that was playing.
  // The hold belongs to the turn it was tapped in: a landed
  // pick and a finished turn clear it through `clearPause`, so
  // the next question never inherits a pause from the last.
  useEffect(() => {
    pausedRef.current = paused;
    if (paused) {
      pauseVoiceSpeech();
      return;
    }
    resumeVoiceSpeech();
    // A spoken line that came due while the hold stood speaks
    // now, from the resume — the chain it belongs to re-checks
    // its own guards before it sounds.
    const pending = pendingSegmentRef.current;
    pendingSegmentRef.current = null;
    if (typeof pending === "function") pending();
  }, [paused]);

  const clearPause = () => {
    if (typeof onPauseChange === "function") onPauseChange(false);
  };

  const active = queue.find((q) => q.id === activeId) || null;
  const current =
    active ||
    queue.find((q) => !q.satisfied && !consumed.includes(q.id)) ||
    null;

  const retireChain = () => {
    chainRef.current += 1;
    pendingSegmentRef.current = null;
  };

  const advance = (question) => {
    retireChain();
    clearPause();
    sessionRef.current.key = "";
    setConsumed((prev) => (prev.includes(question.id) ? prev : [...prev, question.id]));
    // Where the walk goes next (Dec 18 2026): if the founder
    // came back to this question from a later one, the walk
    // resumes at the next question it had already stood on —
    // the trail ahead of this question in the queue's current
    // order. Otherwise the turn simply ends and the walk's own
    // derivation finds the first unanswered question, as it
    // always has.
    const fromIndex = queue.findIndex((q) => q.id === question.id);
    const ahead = trailRef.current
      .map((id) => queue.findIndex((q) => q.id === id))
      .filter((idx) => idx > fromIndex)
      .sort((a, b) => a - b);
    setActiveId(ahead.length > 0 ? queue[ahead[0]].id : null);
    setPhase("idle");
  };

  const applyPick = (question, option, alreadyApplied) => {
    retireChain();
    // A landed pick ends the asking turn: the pause hold was
    // that turn's, and the say-back below is the walk's next
    // breath — it speaks unpaused, and the toggle agrees.
    clearPause();
    if (!alreadyApplied) handlersRef.current.onApply(question, option);
    if (question.final) {
      // The Review question ends the walk either way: "Make it" has
      // fired the render through the page's handler, and "Change
      // it" hands the page back — the panel owns what happens next.
      sessionRef.current.key = "";
      handlersRef.current.onStop();
      return;
    }
    setPhase("heard");
    speakVoiceLines([heardSpeechText(option.label)], () => advance(question));
  };

  // The ask cycle. One cycle per question: the session key is
  // the guard, so a re-render over an unchanged question can
  // never re-ask it, and a late speech event from a retired
  // cycle can never act.
  useEffect(() => {
    if (!current) return;
    if (!current.ready) {
      if (phase !== "waiting") setPhase("waiting");
      return;
    }
    if (phase === "heard") return;
    // The pause hold freezes the walk between turns too: no
    // new cycle starts while it stands. The session key is
    // still unset, so clearing the hold re-runs this cycle and
    // the question is asked then.
    if (paused) return;
    const key = `${current.id}`;
    if (sessionRef.current.key === key) return;
    sessionRef.current.key = key;
    setActiveId(current.id);
    // The stand joins the trail the first time it happens: the
    // arrows can only travel where the walk has stood.
    if (!trailRef.current.includes(current.id)) {
      trailRef.current = [...trailRef.current, current.id];
      setTrail(trailRef.current);
    }
    cycleBaseRef.current = { value: current.currentValue, satisfied: current.satisfied };
    if (current.single) {
      // One possible choice: state it as the pick and move on.
      applyPick(current, current.options[0], false);
      return;
    }
    setPhase("asking");
    // The asking speaks in lines (Dec 17 2026): the head, then
    // one line per choice, so the founder hears the choices in
    // the order they stand in the section below. The lines speak
    // one at a time — each line's end speaks the next — and when
    // the last line has sounded the walk simply stands on the
    // question: the founder's tap in the section is the only
    // answer there is (Dec 18 2026).
    const lines = questionSpeechLines(current);
    const chain = chainRef.current;
    const speakSegment = (index) => {
      if (chainRef.current !== chain) return;
      if (sessionRef.current.key !== key) return;
      if (index >= lines.length) {
        return;
      }
      if (pausedRef.current) {
        // The hold landed between lines: this line waits for
        // the resume instead of sounding over it.
        pendingSegmentRef.current = () => speakSegment(index);
        return;
      }
      speakVoiceLines([lines[index]], () => speakSegment(index + 1));
    };
    speakSegment(0);
    // The cycle's inputs are the question's identity and its
    // readiness; the phase gate and the session key keep every
    // other render out of the conversation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id, current?.ready, phase, paused]);

  // The tap watch: while a question is being asked, a pick
  // landing on the standing control is the walk's answer. The
  // question's own value (or its satisfied flag, for a pick equal
  // to a standing default) is what reports it.
  useEffect(() => {
    if (!current || !active) return;
    if (phase !== "asking") return;
    const base = cycleBaseRef.current;
    if (current.currentValue !== base.value) {
      const option = current.options.find((o) => o.value === current.currentValue);
      if (option) {
        applyPick(current, option, true);
      } else {
        advance(current);
      }
      return;
    }
    if (current.satisfied && !base.satisfied) {
      const option = current.options.find((o) => o.value === current.currentValue);
      if (option && !current.final) {
        applyPick(current, option, true);
      } else {
        advance(current);
      }
    }
    // The watch reads the live question each render; the phase and
    // the recorded cycle base are its only stable inputs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase, current?.currentValue, current?.satisfied, active?.id]);

  // The current question's light (Dec 14 2026, Kasra's order):
  // while the walk stands on a question — reading it, waiting
  // on the tap, saying the pick back — the question's own
  // section wears the same indigo outline, so the founder sees
  // where the voice is without any bar over the step. One
  // section is lit at a time: the light is the current
  // question's, and the cleanup takes it off the old section
  // the moment the walk moves on. The effect re-runs on every
  // render because a section's node can be replaced while its
  // question stands (the Review panels re-render as the plan
  // lands): the light belongs on the node now in the page, not
  // the one that stood when the question opened.
  // The rounded fit (Dec 19 2026, Kasra's order): the outline's
  // corners follow the marked box's own border radius, and not
  // every target is a card — the photo's target is its section
  // card (1rem), so its light hugs rounded, while the bare
  // wrappers, the template grid and the pick groups carry no
  // radius and wore the same outline square. A marked box that
  // carries no radius of its own is lent the section card's
  // (.voice-now-round in index.css), so every light reads as
  // the photo's rounded border; a box carrying its own radius
  // (the photo card, the profile's inset panel, the demo pick's
  // pill button) is left exactly as it stands, its outline
  // following its own corners. The loan is read from the box's
  // computed style and taken back with the light, so an
  // unmarked box is byte-identical to before.
  useEffect(() => {
    if (!current?.sectionTarget) return undefined;
    const el = document.querySelector(current.sectionTarget);
    if (!el) return undefined;
    el.classList.add("voice-now");
    let lent = false;
    try {
      const radius =
        typeof window !== "undefined" && typeof window.getComputedStyle === "function"
          ? window.getComputedStyle(el).borderTopLeftRadius
          : "";
      if (radius === "0px") {
        el.classList.add("voice-now-round");
        lent = true;
      }
    } catch {
      // A surface with no computed styles (tests, previews)
      // simply keeps the plain light; the loan is a fit, not a
      // requirement.
    }
    return () => {
      el.classList.remove("voice-now");
      if (lent) el.classList.remove("voice-now-round");
    };
  });

  // The auto-scroll (Dec 18 2026, Kasra's order): when the walk's
  // question changes — a fresh stand, a pick landing, an arrow
  // step — the page moves on its own so the question's section
  // stands in view under the parked guide container, its head
  // clear of the container's real bottom edge (measured, never
  // guessed). The scroll rides the same section mapping the
  // light above uses. It fires on a true step change alone: the
  // guard remembers the last question scrolled to, so a
  // re-render, a re-read of the same question or a pause/resume
  // never scrolls, and a founder who scrolled away by hand
  // mid-question is not dragged back until the step changes.
  // Reduced motion gets the instant jump, on the app's standing
  // pattern. When the walk ends there is no current question and
  // nothing scrolls.
  useEffect(() => {
    if (!current) {
      lastScrollRef.current = null;
      return;
    }
    if (lastScrollRef.current === current.id) return;
    if (!current.sectionTarget) return;
    const el = document.querySelector(current.sectionTarget);
    if (!el || typeof el.getBoundingClientRect !== "function") return;
    // The stand is recorded only once the section is actually
    // on the page: a question whose section mounts a beat after
    // the question does (the template grid waits on the
    // recommendations) is scrolled to when the section lands,
    // on the next render — the effect re-runs on every render
    // for exactly that reason, like the light above.
    lastScrollRef.current = current.id;
    const panel = document.querySelector('[data-testid="voice-way-panel"]');
    const panelBottom =
      panel && typeof panel.getBoundingClientRect === "function"
        ? panel.getBoundingClientRect().bottom
        : 0;
    const delta = el.getBoundingClientRect().top - Math.max(0, panelBottom) - 12;
    if (Math.abs(delta) <= 1) return;
    if (typeof window === "undefined" || typeof window.scrollTo !== "function") return;
    const top = Math.max(0, (window.scrollY || 0) + delta);
    try {
      window.scrollTo({ top, behavior: reduceMotion ? "auto" : "smooth" });
    } catch {
      // A surface with no window scroll (tests, previews) simply
      // stays where it stands; the light still marks the section.
    }
  });

  // The step's questions are all answered: hand the walk back to
  // the page, which owns moving to the next step.
  useEffect(() => {
    if (current || queue.length === 0 || exhaustedRef.current) return;
    exhaustedRef.current = true;
    handlersRef.current.onExhausted();
  }, [current, queue.length]);

  // Leaving the walk — a step change remounts this bar, the switch
  // unmounts it — stops the speaking at once.
  useEffect(
    () => () => {
      stopVoiceSpeech();
    },
    []
  );

  if (!current) return null;

  // The arrows' reach (Dec 18 2026): the trail questions standing
  // before and after the current one in the queue's current
  // order. Single-choice questions are stepped over — the walk
  // answers those itself the moment it reaches them, so there is
  // never a choice to revisit on one. An end with no target wears
  // the app's standing disabled face on its button.
  const currentIndex = queue.findIndex((q) => q.id === current.id);
  const trailIndexes = trail
    .map((id) => queue.findIndex((q) => q.id === id))
    .filter((idx) => idx >= 0 && !queue[idx].single);
  const backIndex = trailIndexes
    .filter((idx) => idx < currentIndex)
    .sort((a, b) => b - a)[0];
  const forwardIndex = trailIndexes
    .filter((idx) => idx > currentIndex)
    .sort((a, b) => a - b)[0];
  const backTarget = backIndex !== undefined ? queue[backIndex] : null;
  const forwardTarget = forwardIndex !== undefined ? queue[forwardIndex] : null;

  // Moving (Dec 18 2026): the turn's speech is cut and its chain
  // retired, the pause hold — that turn's, like a landed pick —
  // is cleared, and the target question becomes the walk's stand
  // with its session unset, so arriving there re-reads it and the
  // auto-scroll fires, exactly as arriving in the flow does.
  // Moving writes no field and erases no pick.
  const goToQuestion = (target) => {
    if (!target || target.id === current.id) return;
    stopVoiceSpeech();
    retireChain();
    clearPause();
    sessionRef.current.key = "";
    setActiveId(target.id);
    setPhase("idle");
  };

  const waiting = phase === "waiting" || !current.ready;
  const stepPosition = currentIndex + 1;

  // The walk's face inside the guide container (Dec 18 2026,
  // Kasra's order, approved from the mock): the question line,
  // the hint that points at the question's own section below —
  // the choices stand there, once — then one pill control bar
  // with Back, Pause/Resume and Forward standing together, and
  // the foot row: the guidance line at the left, the walk's step
  // count at the right. The working line takes the hint's place
  // while a question's choices are still being made. No choice
  // cards stand here any more.
  return (
    <div className="space-y-3">
      <p
        className="font-display text-base font-semibold tracking-tight"
        data-testid="voice-way-question"
      >
        {current.question}
      </p>
      {waiting ? (
        <p className="text-sm text-muted-foreground" data-testid="voice-way-working">
          Working on it — the choices for this step land in the section below in a moment.
        </p>
      ) : (
        <p className="text-sm text-muted-foreground" data-testid="voice-way-hint">
          She reads the choices aloud. The page has moved to the section below — pick there.
        </p>
      )}
      <div
        className="flex items-center justify-between gap-2 rounded-full border border-[color:var(--hairline)] bg-[hsl(var(--background))] p-1.5"
        data-testid="voice-way-control-bar"
      >
        <button
          type="button"
          className="pick-select-button focus-ring voice-pause-button"
          data-testid="voice-way-back"
          aria-label="Back to the previous question"
          disabled={!backTarget}
          onClick={() => goToQuestion(backTarget)}
        >
          <ChevronLeft className="h-4 w-4 shrink-0" aria-hidden="true" />
          Back
        </button>
        <button
          type="button"
          className="focus-ring flex items-center gap-2 rounded-full bg-[color:var(--brand-indigo)] px-4 py-2 text-sm font-semibold text-white transition-opacity disabled:opacity-50"
          data-testid="voice-way-pause"
          aria-pressed={paused}
          aria-label={paused ? "Resume the voice guide" : "Pause the voice guide"}
          onClick={() => {
            if (typeof onPauseChange === "function") onPauseChange(!paused);
          }}
        >
          {paused ? (
            <Play className="h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <Pause className="h-4 w-4 shrink-0" aria-hidden="true" />
          )}
          {paused ? "Resume" : "Pause"}
        </button>
        <button
          type="button"
          className="pick-select-button focus-ring voice-pause-button"
          data-testid="voice-way-forward"
          aria-label="Forward to the next question you have reached"
          disabled={!forwardTarget}
          onClick={() => goToQuestion(forwardTarget)}
        >
          Forward
          <ChevronRight className="h-4 w-4 shrink-0" aria-hidden="true" />
        </button>
      </div>
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-xs leading-relaxed text-muted-foreground">
          Tap a card in the section, or use the arrows to move between steps.
        </p>
        <p
          className="shrink-0 text-xs font-semibold text-[color:var(--brand-indigo)]"
          data-testid="voice-way-step-count"
        >
          Step {stepPosition} of {queue.length}
        </p>
      </div>
    </div>
  );
}
