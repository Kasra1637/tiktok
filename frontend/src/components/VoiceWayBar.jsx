import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Check } from "lucide-react";
import {
  buildQuestions,
  heardSpeechText,
  isRefreshRequest,
  listenVoiceOnce,
  matchOptionIndex,
  missVerdict,
  pauseVoiceSpeech,
  questionSpeechText,
  requestVoiceMicrophone,
  resumeVoiceSpeech,
  setVoiceSpeechProvider,
  speakVoiceLines,
  stopVoiceSpeech,
  voiceRecognitionSupported,
  voiceSpeechSupported,
} from "../lib/voiceWay";
import { api } from "../lib/api";

/**
 * The Voice way's walk (Dec 4 2026, Kasra's order; the reading
 * bar removed Dec 14 2026, Kasra's order).
 *
 * No top bar stands over the step any more: the founder never
 * sees a section the voice reads from. While the walk stands
 * on a question, that question's own section on the page wears
 * the indigo outline, and the walk's faces — the no-hear note,
 * the opening and listening pills, the working line, the heard
 * line, the missed strip — stand in a small strip inside that
 * section. The page feeds the walk the step's questions as
 * descriptors — live options, the standing pick, the section
 * each question lives in — and the walk applies every answer
 * through the page's own handlers (`onApply`), so a spoken pick
 * and a tapped pick are the same pick as far as the draft, the
 * autosave and the green check know. The walk itself owns only
 * the conversation: asking, hearing, saying the pick back, the
 * one retry, and the missed-twice hand-off to the founder's tap
 * on the standing control, whose landing it watches for in the
 * question's own value. Tapping the strip takes control of the
 * turn the same way: the speaking and hearing stop, and the
 * pick goes to the founder's tap.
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

/**
 * The plain words for a hearing that cannot happen, by the
 * failure's own name (Dec 13 2026): a browser with no hearing at
 * all, a refused microphone, no microphone to open, a microphone
 * that never opened. Each names the tap as the way through, and
 * the walk keeps asking while the founder taps — a failure to
 * hear is never left standing as a Listening face over silence.
 */
const NO_HEAR_NOTES = {
  unsupported: "This browser cannot hear answers — tap your picks and I will keep asking.",
  refused: "This browser cannot hear answers — tap your picks and I will keep asking.",
  "audio-capture": "No microphone could be found — tap your picks and I will keep asking.",
  "not-open": "The microphone did not open — tap your picks and I will keep asking.",
};

function VoiceWalk({ questions, onApply, onExhausted, onStop, paused, onPauseChange }) {
  const queue = buildQuestions(questions);
  const [activeId, setActiveId] = useState(null);
  const [consumed, setConsumed] = useState([]);
  const [phase, setPhase] = useState("idle");
  // The hearing's two honest states: `hearing` while a listen is
  // in flight (started, not yet proven), `micLive` only once the
  // microphone's own start event has proved capture began. The
  // Listening face and the ears stand on micLive alone — never
  // on the walk's intention to listen (Dec 13 2026, Kasra's live
  // report: a standing Listening pill over a mic that never
  // opened, with nothing heard and nothing said about it).
  const [hearing, setHearing] = useState(false);
  const [micLive, setMicLive] = useState(false);
  const [misses, setMisses] = useState(0);
  const [heardLabel, setHeardLabel] = useState("");
  const [noHearKind, setNoHearKind] = useState(() =>
    voiceRecognitionSupported() ? "" : "unsupported"
  );
  const [refreshCount, setRefreshCount] = useState(0);
  const [reaskId, setReaskId] = useState(null);
  const sessionRef = useRef({ key: "" });
  const stopListenRef = useRef(null);
  const cycleBaseRef = useRef({ value: "", satisfied: false });
  const exhaustedRef = useRef(false);
  const refreshingRef = useRef(false);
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
    if (paused) pauseVoiceSpeech();
    else resumeVoiceSpeech();
  }, [paused]);

  const clearPause = () => {
    if (typeof onPauseChange === "function") onPauseChange(false);
  };

  // The microphone ask (Dec 14 2026, Kasra's live report): the
  // walk asks the browser for microphone access the moment it
  // stands — the browser's own prompt, answered knowingly —
  // instead of leaving the first hearing to discover a refusal
  // the founder never saw asked. The answer is kept on this ref
  // for the ask cycle below: a refusal or a missing microphone
  // names itself in the no-hear note the moment it is known,
  // and no question's hearing ever opens over it. A browser
  // that cannot hear at all is never asked — it already carries
  // its own plain statement.
  const micAskRef = useRef(null);
  useEffect(() => {
    if (!voiceRecognitionSupported()) return;
    let live = true;
    const ask = requestVoiceMicrophone();
    micAskRef.current = ask;
    ask.then((kind) => {
      if (!live) return;
      if (kind === "refused" || kind === "audio-capture") setNoHearKind(kind);
    });
    return () => {
      live = false;
    };
  }, []);

  const active = queue.find((q) => q.id === activeId) || null;
  const reask = reaskId ? queue.find((q) => q.id === reaskId) : null;
  const current =
    active ||
    reask ||
    queue.find((q) => !q.satisfied && !consumed.includes(q.id)) ||
    null;

  const stopListening = () => {
    if (stopListenRef.current) {
      stopListenRef.current();
      stopListenRef.current = null;
    }
    setHearing(false);
    setMicLive(false);
  };

  const advance = (question) => {
    clearPause();
    sessionRef.current.key = "";
    setConsumed((prev) => (prev.includes(question.id) ? prev : [...prev, question.id]));
    setMisses(0);
    setHeardLabel("");
    setActiveId(null);
    setPhase("idle");
  };

  const applyPick = (question, option, alreadyApplied) => {
    stopListening();
    // A landed pick ends the asking turn: the pause hold was
    // that turn's, and the say-back below is the walk's next
    // breath — it speaks unpaused, and the toggle agrees.
    clearPause();
    if (!alreadyApplied) handlersRef.current.onApply(question, option);
    setNoHearKind("");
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

  const handleMiss = (question, cycleKey, cycleMisses, kind) => {
    if (sessionRef.current.key !== cycleKey) return;
    stopListening();
    if (
      kind === "not-allowed" ||
      kind === "service-not-allowed" ||
      kind === "audio-capture" ||
      kind === "not-open"
    ) {
      // The microphone could not open: a refusal, no microphone
      // at all, or a start that never landed. Nothing was heard,
      // so this is not a miss to count and not the founder's
      // answer failing. The no-hear note says why in plain
      // words, at once, and the walk keeps asking while the
      // founder taps — the same hand-off a browser that cannot
      // hear gets from the start. If the failure is lifted, the
      // next question hears again on its own and a landed pick
      // clears the note.
      setNoHearKind(
        kind === "not-allowed" || kind === "service-not-allowed" ? "refused" : kind
      );
      setPhase("tapwait");
      return;
    }
    const next = cycleMisses + 1;
    if (missVerdict(next) === "retry") {
      setMisses(next);
      return;
    }
    setMisses(next);
    cycleBaseRef.current = { value: question.currentValue, satisfied: question.satisfied };
    setPhase("missed");
    // The missed line is a new breath, like the say-back: a
    // hold tapped in during the hearing does not carry into it.
    clearPause();
    speakVoiceLines(["I did not catch that — tap your pick."], () => {});
  };

  // A refresh asked for out loud (Dec 5 2026, Kasra's order): the
  // walk fires the very refresh the on-screen New options link
  // fires, waits on the bar's working face while it lands, then
  // asks the same question again with the fresh choices. The
  // refresh itself may move the pick (the standing takeover seats
  // the first fresh choice); the re-ask is the founder's real
  // answer, and its cycle base is recorded fresh, so the takeover
  // is never mistaken for a tap.
  const handleRefresh = (question, cycleKey) => {
    if (sessionRef.current.key !== cycleKey) return;
    stopListening();
    sessionRef.current.key = "";
    refreshingRef.current = true;
    setPhase("waiting");
    let attempt = null;
    try {
      attempt = typeof question.onRefresh === "function" ? question.onRefresh() : null;
    } catch {
      attempt = null;
    }
    Promise.resolve(attempt)
      .catch(() => {})
      .finally(() => {
        refreshingRef.current = false;
        setMisses(0);
        setRefreshCount((count) => count + 1);
        setReaskId(question.id);
        setPhase("idle");
      });
  };

  const handleAnswer = (question, cycleKey, cycleMisses, transcripts) => {
    if (sessionRef.current.key !== cycleKey) return;
    if (
      question.refreshable &&
      typeof question.onRefresh === "function" &&
      isRefreshRequest(transcripts)
    ) {
      handleRefresh(question, cycleKey);
      return;
    }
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
    if (refreshingRef.current) return;
    if (!current.ready) {
      if (phase !== "waiting") setPhase("waiting");
      return;
    }
    if (phase === "heard" || phase === "missed" || phase === "tapwait") return;
    // The pause hold freezes the walk between turns too: no
    // new cycle — no speaking, no hearing — starts while it
    // stands. The session key is still unset, so clearing the
    // hold re-runs this cycle and the question is asked then.
    if (paused) return;
    const key = `${current.id}|${misses}|${refreshCount}`;
    if (sessionRef.current.key === key) return;
    sessionRef.current.key = key;
    setActiveId(current.id);
    if (reaskId === current.id) setReaskId(null);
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
      const beginHearing = () => {
        if (sessionRef.current.key !== key) return;
        stopListening();
        setHearing(true);
        stopListenRef.current = listenVoiceOnce({
          // The ears and the Listening pill stand only from here:
          // the microphone's own start event, not the request.
          onOpen: () => {
            if (sessionRef.current.key === key) setMicLive(true);
          },
          onResult: (transcripts) => handleAnswer(current, key, misses, transcripts),
          onMiss: (kind) => handleMiss(current, key, misses, kind),
        });
      };
      // The microphone ask made when the walk mounted is read
      // before any hearing opens (Dec 14 2026): a microphone the
      // founder already refused — or one that is not there — is
      // not discovered again by a dead hearing. The note names
      // it, the pick goes to the tap, and no Listening face
      // stands over it. A grant (or a browser with no ask to
      // make) hears exactly as the walk always has.
      const ask = micAskRef.current;
      if (!ask) {
        beginHearing();
        return;
      }
      ask.then((kind) => {
        if (sessionRef.current.key !== key) return;
        if (kind === "refused" || kind === "audio-capture") {
          setNoHearKind(kind);
          setPhase("tapwait");
          return;
        }
        beginHearing();
      });
    });
    // The cycle's inputs are the question's identity, its readiness,
    // the miss count and the refresh count; the phase gate and the
    // session key keep every other render out of the conversation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id, current?.ready, misses, refreshCount, phase, paused]);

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

  // The current question's light (Dec 14 2026, Kasra's order):
  // while the walk stands on a question — reading it, hearing
  // its answer, saying the pick back, waiting on the tap — the
  // question's own section wears the same indigo outline, so
  // the founder sees where the voice is without any bar over
  // the step. One section is lit at a time: the light is the
  // current question's, and the cleanup takes it off the old
  // section the moment the walk moves on. The effect re-runs
  // on every render because a section's node can be replaced
  // while its question stands (the Review panels re-render as
  // the plan lands): the light belongs on the node now in the
  // page, not the one that stood when the question opened. In
  // the missed state both classes stand on the one outline;
  // the missed effect above still adds and removes its own,
  // untouched.
  useEffect(() => {
    if (!current?.sectionTarget) return undefined;
    const el = document.querySelector(current.sectionTarget);
    if (!el) return undefined;
    el.classList.add("voice-now");
    return () => {
      el.classList.remove("voice-now");
    };
  });

  // The strip's host: the current question's own section. The
  // walk's faces render into it through the portal below — a
  // small strip standing inside the section the voice is
  // reading, never a bar over the step. The host is re-read on
  // every render for the same reason the light is: a replaced
  // section node takes the strip with it, and the strip must
  // stand in the node now in the page. A question whose
  // section is not on the page (a step the wizard has not
  // mounted) simply has no strip until it stands.
  const [stripHost, setStripHost] = useState(null);
  // No dependency list, deliberately: the re-read must happen
  // on every render, and the guard inside keeps it from
  // looping — the state only moves when the node does.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => {
    const el = current?.sectionTarget
      ? document.querySelector(current.sectionTarget)
      : null;
    if (el !== stripHost) setStripHost(el);
  });

  // Taking control of the turn (Dec 14 2026, Kasra's order):
  // a tap on the strip stops the turn where it stands — the
  // speaking is cut, the hearing closes — and the pick goes
  // to the founder's tap on the standing control, which the
  // tap watch below already reads as the walk's answer. Only
  // the asking half of a turn can be taken over: the heard
  // say-back finishes on its own, and the missed state is
  // already waiting on the tap.
  const takeControl = () => {
    if (phase !== "asking") return;
    stopListening();
    stopVoiceSpeech();
    setPhase("tapwait");
  };

  // The step's questions are all answered: hand the walk back to
  // the page, which owns moving to the next step.
  useEffect(() => {
    if (current || queue.length === 0 || exhaustedRef.current) return;
    // A refresh in flight is not the end of the step: its question
    // is about to stand again with fresh choices, even when the
    // refresh's own takeover made it read as answered.
    if (refreshingRef.current) return;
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
  if (!stripHost) return null;

  // The walk's faces, standing in the current question's own
  // section (Dec 14 2026, Kasra's order): the no-hear note, the
  // opening and listening pills, the working line, the heard
  // line and the missed strip — every word the old top bar
  // carried, in the section the voice is reading, under the
  // section's own heading and controls, which stay the
  // question's face. The strip is the tap seat for taking
  // control of the turn.
  return createPortal(
    <div
      className="mt-3 w-full basis-full space-y-3"
      data-testid="voice-way-strip"
      onClick={takeControl}
      title="Click to take control"
    >
      {noHearKind && (
        <p className="text-sm text-muted-foreground" data-testid="voice-way-no-hear">
          {NO_HEAR_NOTES[noHearKind] || NO_HEAR_NOTES.unsupported}
        </p>
      )}
      {hearing && !micLive && (
        <span
          className="inline-flex items-center gap-2 rounded-full border border-[color:var(--hairline)] px-3 py-1 text-xs text-muted-foreground"
          data-testid="voice-way-opening"
        >
          Opening the microphone
        </span>
      )}
      {micLive && (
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
          // The strip hugs its words (Dec 13 2026, Kasra's order):
          // the border surrounds the text it carries and never
          // stretches the section's full width around a short line.
          className="w-fit max-w-full rounded-xl border border-dashed border-[color:var(--brand-indigo)] px-3 py-2 text-sm"
          data-testid="voice-way-missed"
        >
          I did not catch that — tap your pick.
        </div>
      )}
    </div>,
    stripHost
  );
}
