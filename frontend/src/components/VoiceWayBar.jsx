import { useEffect, useRef, useState } from "react";
import { Check, Volume2 } from "lucide-react";
import {
  buildQuestions,
  heardSpeechText,
  listenVoiceOnce,
  matchOptionIndex,
  missVerdict,
  questionSpeechText,
  speakVoiceLines,
  stopVoiceSpeech,
  voiceRecognitionSupported,
  voiceSpeechSupported,
} from "../lib/voiceWay";

/**
 * The Voice way's speaking bar (Dec 4 2026, Kasra's order, approved
 * from the tightened mock).
 *
 * It stands at the top of the step in view while the way is on. The
 * page feeds it the step's questions as descriptors — live options,
 * the standing pick, the section each question lives in — and the
 * walk applies every answer through the page's own handlers
 * (`onApply`), so a spoken pick and a tapped pick are the same pick
 * as far as the draft, the autosave and the green check know. The
 * bar itself owns only the conversation: asking, hearing, saying
 * the pick back, the one retry, and the missed-twice hand-off to
 * the founder's tap on the standing control, whose landing it
 * watches for in the question's own value.
 *
 * Nothing is recorded: a recognition result drives one pick and is
 * gone, and no transcript is kept anywhere.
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

function VoiceWalk({ questions, onApply, onExhausted, onStop }) {
  const queue = buildQuestions(questions);
  const [activeId, setActiveId] = useState(null);
  const [consumed, setConsumed] = useState([]);
  const [phase, setPhase] = useState("idle");
  const [listening, setListening] = useState(false);
  const [misses, setMisses] = useState(0);
  const [heardLabel, setHeardLabel] = useState("");
  const [noHearNote, setNoHearNote] = useState(() => !voiceRecognitionSupported());
  const sessionRef = useRef({ key: "" });
  const stopListenRef = useRef(null);
  const cycleBaseRef = useRef({ value: "", satisfied: false });
  const exhaustedRef = useRef(false);
  const handlersRef = useRef({ onApply, onExhausted, onStop });
  handlersRef.current = { onApply, onExhausted, onStop };

  const active = queue.find((q) => q.id === activeId) || null;
  const current =
    active || queue.find((q) => !q.satisfied && !consumed.includes(q.id)) || null;

  const stopListening = () => {
    if (stopListenRef.current) {
      stopListenRef.current();
      stopListenRef.current = null;
    }
    setListening(false);
  };

  const advance = (question) => {
    sessionRef.current.key = "";
    setConsumed((prev) => (prev.includes(question.id) ? prev : [...prev, question.id]));
    setMisses(0);
    setHeardLabel("");
    setActiveId(null);
    setPhase("idle");
  };

  const applyPick = (question, option, alreadyApplied) => {
    stopListening();
    if (!alreadyApplied) handlersRef.current.onApply(question, option);
    setNoHearNote(false);
    if (question.final) {
      // The Review question ends the walk either way: "Make it" has
      // fired the render through the page's handler, and "Change
      // it" hands the page back — the panel owns what happens next.
      sessionRef.current.key = "";
      handlersRef.current.onStop();
      return;
    }
    setHeardLabel(option.label);
    setPhase("heard");
    speakVoiceLines([heardSpeechText(option.label)], () => advance(question));
  };

  const handleMiss = (question, cycleKey, cycleMisses) => {
    if (sessionRef.current.key !== cycleKey) return;
    stopListening();
    const next = cycleMisses + 1;
    if (missVerdict(next) === "retry") {
      setMisses(next);
      return;
    }
    setMisses(next);
    cycleBaseRef.current = { value: question.currentValue, satisfied: question.satisfied };
    setPhase("missed");
    speakVoiceLines(["I did not catch that — tap your pick."], () => {});
  };

  const handleAnswer = (question, cycleKey, cycleMisses, transcripts) => {
    if (sessionRef.current.key !== cycleKey) return;
    const index = matchOptionIndex(
      transcripts,
      question.options.map((option) => option.label)
    );
    if (index === -1) {
      handleMiss(question, cycleKey, cycleMisses);
      return;
    }
    applyPick(question, question.options[index], false);
  };

  // The ask cycle. One cycle per (question, miss count): the session
  // key is the guard, so a re-render over an unchanged question can
  // never re-ask it, and a late speech or hearing event from a
  // retired cycle can never act.
  useEffect(() => {
    if (!current) return;
    if (!current.ready) {
      if (phase !== "waiting") setPhase("waiting");
      return;
    }
    if (phase === "heard" || phase === "missed" || phase === "tapwait") return;
    const key = `${current.id}|${misses}`;
    if (sessionRef.current.key === key) return;
    sessionRef.current.key = key;
    setActiveId(current.id);
    cycleBaseRef.current = { value: current.currentValue, satisfied: current.satisfied };
    if (current.single && misses === 0) {
      // One possible choice: state it as the pick and move on.
      applyPick(current, current.options[0], false);
      return;
    }
    setPhase("asking");
    // One line per asking: a retry carries its "I did not catch
    // that." on the front of the question itself, so the founder
    // hears one breath, not two queued fragments.
    const asked = questionSpeechText(current);
    speakVoiceLines([misses > 0 ? `I did not catch that. ${asked}` : asked], () => {
      if (sessionRef.current.key !== key) return;
      if (!voiceRecognitionSupported()) {
        // This browser cannot hear answers: the founder taps the
        // standing controls and the walk keeps asking.
        setPhase("tapwait");
        return;
      }
      stopListening();
      setListening(true);
      stopListenRef.current = listenVoiceOnce({
        onResult: (transcripts) => handleAnswer(current, key, misses, transcripts),
        onMiss: () => handleMiss(current, key, misses),
      });
    });
    // The cycle's inputs are the question's identity, its readiness
    // and the miss count; the phase gate and the session key keep
    // every other render out of the conversation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id, current?.ready, misses, phase]);

  // The tap watch: in the missed and tap-wait states — and while a
  // question is being asked, if the founder simply taps — a pick
  // landing on the standing control is the walk's answer. The
  // question's own value (or its satisfied flag, for a pick equal
  // to a standing default) is what reports it.
  useEffect(() => {
    if (!current || !active) return;
    if (phase !== "missed" && phase !== "tapwait" && phase !== "asking") return;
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

  // The missed-twice light: the question's own section wears the
  // indigo outline while the walk waits for the tap, and only then.
  useEffect(() => {
    if (phase !== "missed" || !current?.sectionTarget) return undefined;
    const el = document.querySelector(current.sectionTarget);
    if (!el) return undefined;
    el.classList.add("voice-miss");
    return () => {
      el.classList.remove("voice-miss");
    };
  }, [phase, current?.id, current?.sectionTarget]);

  // The step's questions are all answered: hand the walk back to
  // the page, which owns moving to the next step.
  useEffect(() => {
    if (current || queue.length === 0 || exhaustedRef.current) return;
    exhaustedRef.current = true;
    handlersRef.current.onExhausted();
  }, [current, queue.length]);

  // Leaving the walk — a step change remounts this bar, the switch
  // unmounts it — stops the speaking and the hearing at once.
  useEffect(
    () => () => {
      if (stopListenRef.current) stopListenRef.current();
      stopVoiceSpeech();
    },
    []
  );

  if (!current) return null;

  return (
    <div className="surface rounded-2xl space-y-3" data-testid="voice-way-bar">
      <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <Volume2 className="h-3.5 w-3.5 text-[color:var(--brand-indigo)]" aria-hidden="true" />
        Now asking
      </div>
      {noHearNote && (
        <p className="text-sm text-muted-foreground" data-testid="voice-way-no-hear">
          This browser cannot hear answers — tap your picks and I will keep asking.
        </p>
      )}
      <p className="text-base font-semibold">{current.question}</p>
      {current.options.length > 0 && (
        <ol className="space-y-1">
          {current.options.map((option, index) => (
            <li key={String(option.value)} className="flex items-baseline gap-2 text-sm">
              <span className="text-muted-foreground">{index + 1}</span>
              <span className={option.value === current.currentValue ? "font-semibold" : ""}>
                {option.label}
              </span>
            </li>
          ))}
        </ol>
      )}
      {listening && (
        <span
          className="inline-flex items-center gap-2 rounded-full border border-[color:var(--hairline)] px-3 py-1 text-xs text-muted-foreground"
          data-testid="voice-way-listening"
        >
          <span className="flex items-center gap-1" aria-hidden="true">
            <span className="voice-listen-dot" />
            <span className="voice-listen-dot" />
            <span className="voice-listen-dot" />
          </span>
          Listening — say your pick
        </span>
      )}
      {phase === "waiting" && (
        <p className="text-sm text-muted-foreground" data-testid="voice-way-working">
          Working on it
        </p>
      )}
      {phase === "heard" && (
        <div className="flex items-center gap-2 text-sm" data-testid="voice-way-heard">
          <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-green-500">
            <Check className="h-3 w-3 text-white" aria-hidden="true" />
          </span>
          <span>You picked: {heardLabel}</span>
        </div>
      )}
      {phase === "missed" && (
        <div
          className="rounded-xl border border-dashed border-[color:var(--brand-indigo)] px-3 py-2 text-sm"
          data-testid="voice-way-missed"
        >
          I did not catch that — tap your pick.
        </div>
      )}
    </div>
  );
}
