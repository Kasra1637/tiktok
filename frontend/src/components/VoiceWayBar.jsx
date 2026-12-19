import { useEffect, useRef, useState } from "react";
import { Check } from "lucide-react";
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
import { api } from "../lib/api";

/**
 * The Voice way's walk (Dec 4 2026, Kasra's order; the reading
 * bar removed Dec 14 2026, Kasra's order; the click panel
 * Dec 17 2026, Kasra's order, approved from the mock; click-only
 * Dec 18 2026, Kasra's order, approved from the mock).
 *
 * The walk's face is the answer panel at the bar's own seat,
 * directly under the Voice way row: the current question at its
 * head, its choices as numbered buttons under it, and the walk's
 * working line inside the same panel. While the walk stands on a question, that question's
 * own section on the page still wears the indigo outline, so
 * the founder sees where the voice is. The page feeds the walk
 * the step's questions as descriptors — live options, the
 * standing pick, the section each question lives in — and the
 * walk applies every answer through the page's own handlers
 * (`onApply`), so a pick lands the same way as far as the draft,
 * the autosave and the green check know.
 *
 * The tap is the only answer (Dec 18 2026): the walk never asks
 * for the microphone and never listens — no hearing stands
 * anywhere in it. A numbered button calls the very `applyPick`
 * every answer lands in, after cutting the turn's speech; a pick
 * landed on the standing control the question belongs to is the
 * walk's answer too, watched for in the question's own value.
 * The guide's own voice stands whole: she reads each question
 * and each choice aloud, says the pick back, and Pause/Resume
 * holds her where she stands.
 *
 * The question is spoken in lines (the head, then one line per
 * choice) so the panel can light the choice being read while it
 * is read: the standing pick wears the picked face, the choice
 * sounding wears the reading face, and both can stand at once.
 *
 * Nothing is recorded: the walk keeps no transcript of anything,
 * because nothing is ever heard.
 */
export default function VoiceWayBar(props) {
  // The switch renders either way, but a browser that cannot speak
  // gets the plain statement instead of a walk that cannot start.
  if (!voiceSpeechSupported()) {
    return (
      <div className="surface rounded-2xl" data-testid="voice-way-unavailable">
        <p className="text-sm text-muted-foreground">
          This browser cannot speak, so the Voice way cannot run here.
        </p>
      </div>
    );
  }
  return <VoiceWalk {...props} />;
}

function VoiceWalk({ questions, onApply, onExhausted, onStop, paused, onPauseChange }) {
  const queue = buildQuestions(questions);
  const [activeId, setActiveId] = useState(null);
  const [consumed, setConsumed] = useState([]);
  const [phase, setPhase] = useState("idle");
  // The choice being read aloud (Dec 17 2026): the index of the
  // option whose spoken line is sounding, or -1 while the head
  // line sounds, or nothing does. The panel's reading face stands
  // on this alone.
  const [readingIndex, setReadingIndex] = useState(-1);
  const sessionRef = useRef({ key: "" });
  // The spoken-line chain's guard: asking speaks its lines one
  // at a time, and anything that ends the turn — a landed pick,
  // a panel tap, the walk moving on — bumps the chain, so a
  // retired line's end can never speak the next line over the
  // say-back. A segment that came due while the pause hold
  // stood waits in `pendingSegmentRef` for the resume.
  const chainRef = useRef(0);
  const pendingSegmentRef = useRef(null);
  const pausedRef = useRef(paused);
  const cycleBaseRef = useRef({ value: "", satisfied: false });
  const exhaustedRef = useRef(false);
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
    setReadingIndex(-1);
  };

  const advance = (question) => {
    retireChain();
    clearPause();
    sessionRef.current.key = "";
    setConsumed((prev) => (prev.includes(question.id) ? prev : [...prev, question.id]));
    setActiveId(null);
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
    cycleBaseRef.current = { value: current.currentValue, satisfied: current.satisfied };
    if (current.single) {
      // One possible choice: state it as the pick and move on.
      applyPick(current, current.options[0], false);
      return;
    }
    setPhase("asking");
    // The asking speaks in lines (Dec 17 2026): the head, then
    // one line per choice, so the panel lights the choice being
    // read while it sounds. The lines speak one at a time —
    // each line's end speaks the next — and when the last line
    // has sounded the walk simply stands on the question: the
    // founder's tap is the only answer there is (Dec 18 2026).
    const lines = questionSpeechLines(current);
    const chain = chainRef.current;
    const finishAsk = () => {
      if (sessionRef.current.key !== key) return;
      setReadingIndex(-1);
    };
    const speakSegment = (index) => {
      if (chainRef.current !== chain) return;
      if (sessionRef.current.key !== key) return;
      if (index >= lines.length) {
        finishAsk();
        return;
      }
      if (pausedRef.current) {
        // The hold landed between lines: this line waits for
        // the resume instead of sounding over it.
        pendingSegmentRef.current = () => speakSegment(index);
        return;
      }
      // The head line lights nothing; a choice's line lights
      // that choice.
      setReadingIndex(
        index >= 1 && index <= current.options.length ? index - 1 : -1
      );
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
  useEffect(() => {
    if (!current?.sectionTarget) return undefined;
    const el = document.querySelector(current.sectionTarget);
    if (!el) return undefined;
    el.classList.add("voice-now");
    return () => {
      el.classList.remove("voice-now");
    };
  });

  // A tap on a numbered panel button (Dec 17 2026, Kasra's
  // order): the walk's one answer path. The tap takes the turn
  // over first — the speaking is cut — then the pick lands
  // through the very `applyPick` every answer lands in, so the
  // draft, the autosave and the green check see the one pick.
  // Only a standing question can be answered: while a pick's
  // say-back sounds (the heard phase) the turn is already the
  // founder's answer, and a question whose choices are still
  // being made (the waiting phase) shows its working face
  // instead of buttons.
  const handlePanelPick = (question, option) => {
    if (phase !== "asking") return;
    stopVoiceSpeech();
    applyPick(question, option, false);
  };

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

  // The answer panel (Dec 17 2026, Kasra's order, approved from
  // the mock; click-only Dec 18 2026): the walk's one face,
  // standing at the bar's own seat under the Voice way row in
  // the inset panel's face. The question stands at its head —
  // no pill beside it, because nothing opens a microphone any
  // more — and the choices stand under it as numbered buttons:
  // a 44px digit disc, the choice's name in the angle cards'
  // title face, its basis line muted under the name. The walk's
  // working line stands in the same panel, over the foot line
  // that teaches the tap. The
  // standing pick wears the picked face (the drop-down menu's
  // indigo fill, border and check); the choice being read wears
  // the reading face (the indigo wash, the ring drawn inside the
  // button, the filled digit, the reading dots); both can stand
  // at once, as drawn. A long choice list scrolls inside the
  // panel — every choice stays reachable and numbered — a
  // question with exactly three choices shows all three in one
  // row (Dec 18 2026, Kasra's order; four stay two over two),
  // and a question whose choices are not ready yet shows the
  // working face in the buttons' place.
  const waiting = phase === "waiting" || !current.ready;
  const threeAcross = current.options.length === 3;
  return (
    <div className="inset-panel space-y-4" data-testid="voice-way-panel">
      <p className="font-display text-base font-semibold tracking-tight">
        {current.question}
      </p>
      {waiting ? (
        <p className="text-sm text-muted-foreground" data-testid="voice-way-working">
          Working on it
        </p>
      ) : (
        <div
          className={`grid max-h-96 gap-3 overflow-y-auto pr-1 ${
            threeAcross ? "sm:grid-cols-3" : "sm:grid-cols-2"
          }`}
          data-testid="voice-way-options"
        >
          {current.options.map((option, index) => {
            const picked = option.value === current.currentValue;
            const reading = readingIndex === index && phase === "asking";
            return (
              <button
                key={`${index}-${option.value}`}
                type="button"
                data-testid={`voice-way-option-${index + 1}`}
                data-picked={picked ? "true" : undefined}
                data-reading={reading ? "true" : undefined}
                aria-pressed={picked}
                className={`flex min-h-[4.5rem] w-full items-center gap-3.5 rounded-xl border px-4 py-3.5 text-left sm:min-h-[4.875rem] ${
                  reading ? "voice-way-reading" : ""
                } ${
                  reading || picked
                    ? "border-[color:var(--indigo-35)]"
                    : "border-[color:var(--hairline)]"
                } ${
                  reading
                    ? ""
                    : picked
                      ? "bg-[color:var(--indigo-15)]"
                      : "bg-[hsl(var(--secondary)/0.3)]"
                }`}
                onClick={() => handlePanelPick(current, option)}
              >
                <span
                  className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full border font-display text-base font-semibold ${
                    reading
                      ? "border-transparent bg-[color:var(--brand-indigo)] text-white"
                      : picked
                        ? "border-[color:var(--indigo-35)]"
                        : "border-[color:var(--hairline-strong)]"
                  }`}
                  aria-hidden="true"
                >
                  {index + 1}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-display text-base font-semibold tracking-tight">
                    {option.label}
                  </span>
                  {option.detail ? (
                    <span className="mt-0.5 block text-sm leading-relaxed text-muted-foreground">
                      {option.detail}
                    </span>
                  ) : null}
                </span>
                {picked && (
                  <Check
                    className="h-[18px] w-[18px] shrink-0 text-[color:var(--brand-indigo)]"
                    aria-hidden="true"
                  />
                )}
                {reading && (
                  <span className="flex shrink-0 items-center gap-1" aria-hidden="true">
                    <span className="voice-listen-dot" />
                    <span className="voice-listen-dot" />
                    <span className="voice-listen-dot" />
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}
      <p className="text-xs leading-relaxed text-muted-foreground">
        Tap the choice, or tap its number. The guide reads each step aloud as it stands.
      </p>
    </div>
  );
}
