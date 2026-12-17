import { useEffect, useRef, useState } from "react";
import { Check } from "lucide-react";
import {
  buildQuestions,
  heardSpeechText,
  isRefreshRequest,
  listenVoiceOnce,
  matchOptionIndex,
  missVerdict,
  pauseVoiceSpeech,
  questionSpeechLines,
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
 * bar removed Dec 14 2026, Kasra's order; the click panel
 * Dec 17 2026, Kasra's order, approved from the mock).
 *
 * The walk's face is the answer panel at the bar's own seat,
 * directly under the Voice way row: the current question at its
 * head, its choices as numbered buttons under it, and the walk's
 * faces — the no-hear note, the opening and listening pills, the
 * working line, the heard line, the missed line — inside the
 * same panel. While the walk stands on a question, that
 * question's own section on the page still wears the indigo
 * outline, so the founder sees where the voice is. The page
 * feeds the walk the step's questions as descriptors — live
 * options, the standing pick, the section each question lives
 * in — and the walk applies every answer through the page's own
 * handlers (`onApply`), so a spoken pick and a tapped pick are
 * the same pick as far as the draft, the autosave and the green
 * check know: a numbered button calls the very `applyPick` a
 * spoken answer lands in, after cutting the turn's speech and
 * hearing the way the old strip's tap did. The walk itself owns
 * only the conversation: asking, hearing, saying the pick back,
 * the one retry, and the missed-twice hand-off to the founder's
 * tap, whose landing it watches for in the question's own
 * value — on the standing control or on the panel's buttons
 * alike.
 *
 * The question is spoken in lines (the head, then one line per
 * choice) so the panel can light the choice being read while it
 * is read: the standing pick wears the picked face, the choice
 * sounding wears the reading face, and both can stand at once.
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
  // The choice being read aloud (Dec 17 2026): the index of the
  // option whose spoken line is sounding, or -1 while the head
  // line (or the refresh hint) sounds, or nothing does. The
  // panel's reading face stands on this alone.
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
    setMisses(0);
    setHeardLabel("");
    setActiveId(null);
    setPhase("idle");
  };

  const applyPick = (question, option, alreadyApplied) => {
    retireChain();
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
    // The asking speaks in lines (Dec 17 2026): the head, then
    // one line per choice, so the panel lights the choice being
    // read while it sounds. A retry carries its "I did not
    // catch that." on the front of the head line, so the founder
    // hears it as one breath with the question, not a fragment
    // queued ahead of it. The lines speak one at a time — each
    // line's end speaks the next — and the hearing opens only
    // when the last line has sounded, exactly where the single
    // joined line used to end.
    const lines = questionSpeechLines(current);
    if (misses > 0 && lines.length) {
      lines[0] = `I did not catch that. ${lines[0]}`;
    }
    const chain = chainRef.current;
    const finishAsk = () => {
      if (sessionRef.current.key !== key) return;
      setReadingIndex(-1);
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
      // that choice; the refresh hint lights nothing again.
      setReadingIndex(
        index >= 1 && index <= current.options.length ? index - 1 : -1
      );
      speakVoiceLines([lines[index]], () => speakSegment(index + 1));
    };
    speakSegment(0);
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

  // A tap on a numbered panel button (Dec 17 2026, Kasra's
  // order): the answer the founder would have said, landed by
  // hand — the whole point of the panel is that the pick no
  // longer depends on the app hearing it. The tap takes the
  // turn over first, in the old strip tap's order: the speaking
  // is cut and the hearing closes, then the pick lands through
  // the very `applyPick` a spoken answer lands in, so the
  // draft, the autosave and the green check cannot tell a tap
  // from a spoken answer. Only a standing question can be
  // answered: while a pick's say-back sounds (the heard phase)
  // the turn is already the founder's answer, and a question
  // whose choices are still being made (the waiting phase)
  // shows its working face instead of buttons.
  const handlePanelPick = (question, option) => {
    if (phase !== "asking" && phase !== "missed" && phase !== "tapwait") return;
    stopListening();
    stopVoiceSpeech();
    applyPick(question, option, false);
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

  // The answer panel (Dec 17 2026, Kasra's order, approved from
  // the mock): the walk's one face, standing at the bar's own
  // seat under the Voice way row in the inset panel's face. The
  // question stands at its head with the hearing's pill beside
  // it; the choices stand under it as numbered buttons — a
  // 44px digit disc, the choice's name in the angle cards'
  // title face, its basis line muted under the name — and the
  // walk's other faces (the no-hear note, the working line, the
  // heard line, the missed line) stand in the same panel, over
  // the foot line that teaches the tap. The standing pick wears
  // the picked face (the drop-down menu's indigo fill, border
  // and check); the choice being read wears the reading face
  // (the walk's own indigo outline, the wash, the filled digit,
  // the listening dots); both can stand at once, as drawn. A
  // long choice list scrolls inside the panel — every choice
  // stays reachable and numbered — and a question whose choices
  // are not ready yet shows the working face in the buttons'
  // place.
  const waiting = phase === "waiting" || !current.ready;
  return (
    <div className="inset-panel space-y-4" data-testid="voice-way-panel">
      {noHearKind && (
        <p className="text-sm text-muted-foreground" data-testid="voice-way-no-hear">
          {NO_HEAR_NOTES[noHearKind] || NO_HEAR_NOTES.unsupported}
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="font-display text-base font-semibold tracking-tight">
          {current.question}
        </p>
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
            Listening — say your pick, or tap one
          </span>
        )}
      </div>
      {waiting ? (
        <p className="text-sm text-muted-foreground" data-testid="voice-way-working">
          Working on it
        </p>
      ) : (
        <div
          className="grid max-h-96 gap-3 overflow-y-auto pr-1 sm:grid-cols-2"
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
                  picked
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
          // The missed line hugs its words (Dec 13 2026, Kasra's
          // order): the border surrounds the text it carries and
          // never stretches the panel's full width around a short
          // line.
          className="w-fit max-w-full rounded-xl border border-dashed border-[color:var(--brand-indigo)] px-3 py-2 text-sm"
          data-testid="voice-way-missed"
        >
          I did not catch that — tap your pick.
        </div>
      )}
      <p className="text-xs leading-relaxed text-muted-foreground">
        Tap a number, or say it out loud — the pick lands the same either way.
      </p>
    </div>
  );
}
