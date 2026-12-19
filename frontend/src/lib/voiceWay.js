/**
 * The Voice way's engine room (Dec 4 2026, Kasra's order).
 *
 * One switch on the Create page walks the whole flow with a guide
 * who speaks: the app asks each question out loud with the same
 * choices the screen shows, the founder answers by tapping — the
 * panel's numbered buttons, or the standing control the question
 * belongs to — the app says the pick back and applies it through
 * the standing handlers, and the walk moves to the next question.
 * This module is everything that walk needs that is not React: the
 * pure queue and spoken-line helpers (pinned in
 * check-frontend-logic.cjs) and the thin browser-speech layer under
 * them.
 *
 * The walk never hears (Dec 18 2026, Kasra's order): it asks for
 * no microphone and runs no speech recognition — the tap is the
 * only way an answer lands. Speaking prefers the made voice: when
 * the page has registered a speech provider, each turn's text goes
 * to the app's own server, which makes the turn's audio with a
 * speech model and hands back sound to play. Any failure in that
 * path — no provider, a refusal, a silence — falls back to the
 * device's own `speechSynthesis` voice for that turn, so the walk
 * can never be left without a voice. The helpers read `window`
 * lazily, at call time, so importing this module can never crash a
 * surface the walk never runs on.
 */

const SPOKEN_NUMBERS = [
  "One", "Two", "Three", "Four", "Five", "Six",
  "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
];

/**
 * The queue the walk asks, from the page's step descriptors.
 *
 * Pure. A descriptor is `{ id, question, options, currentValue,
 * satisfied, pending, applicable, reading, final, sectionTarget }`.
 * A question whose section does not apply in the project's current
 * state (the Location pick while the demo backdrop stands) is
 * never queued. Order is the descriptors' own — the page lists
 * them in the order it presents them.
 */
export function buildQuestions(descriptors) {
  return (Array.isArray(descriptors) ? descriptors : [])
    .filter((d) => d && d.id && d.applicable !== false)
    .map((d) => {
      const options = Array.isArray(d.options) ? d.options : [];
      return {
        ...d,
        options,
        currentValue: d.currentValue ?? "",
        satisfied: Boolean(d.satisfied),
        ready: !d.pending && options.length > 0,
        single: options.length === 1,
      };
    });
}

/** One spoken line, always a finished sentence. */
function spokenSentence(text) {
  const clean = String(text ?? "").replace(/\s+/g, " ").trim();
  if (!clean) return "";
  return /[.!?]$/.test(clean) ? clean : `${clean}.`;
}

/**
 * What the founder hears for one question: its reading first (the
 * Review step reads the hook and the script before it asks), then
 * the question, then the choices numbered in the bar's own order.
 *
 * The lines come back split (Dec 17 2026, Kasra's order): the head
 * (reading + question) as one line, then one line per choice —
 * because the click panel lights the choice being read while it
 * is read, and the walk speaks the lines in order to know which
 * one is sounding. `questionSpeechText` is the same words joined,
 * for any seat that wants the whole turn as one line; the two can
 * never drift apart.
 */
export function questionSpeechLines(question) {
  const lines = [];
  const head = [];
  for (const line of question?.reading || []) {
    const sentence = spokenSentence(line);
    if (sentence) head.push(sentence);
  }
  const asked = spokenSentence(question?.question || "");
  if (asked) head.push(asked);
  if (head.length) lines.push(head.join(" "));
  (question?.options || []).forEach((option, index) => {
    const label = spokenSentence(option?.label || "");
    if (!label) return;
    // An option may carry the subtitle its card stands under the
    // title (the Audience angle's basis line): the founder hears
    // the card read whole — title, then subtitle — never the
    // title alone with the subtitle left on the screen.
    const detail = spokenSentence(option?.detail || "");
    lines.push(
      detail
        ? `${SPOKEN_NUMBERS[index] || index + 1}: ${label} ${detail}`
        : `${SPOKEN_NUMBERS[index] || index + 1}: ${label}`
    );
  });
  return lines;
}

export function questionSpeechText(question) {
  return questionSpeechLines(question).join(" ");
}

/** The say-back after a pick lands. No save wording, ever: the green check is the only save signal. */
export function heardSpeechText(label) {
  return `You picked: ${spokenSentence(label)}`;
}

// ---------------------------------------------------------------------------
// The browser speech layer. Guarded everywhere: a browser without a
// surface simply reports so, and the walk's bar says what that means.
// ---------------------------------------------------------------------------

/** True when this browser can speak at all; checked before the walk starts. */
export function voiceSpeechSupported() {
  return (
    typeof window !== "undefined" &&
    "speechSynthesis" in window &&
    typeof window.SpeechSynthesisUtterance === "function"
  );
}

/**
 * The guide speaks with the app's own voice (Dec 14 2026,
 * Kasra's order): the woman's voice that already plays in the
 * app's other parts — the Listen playback (lib/listen.js),
 * which reads the app's words aloud in the platform-default
 * English voice. The guide's old pick read the names' markers
 * alone and took the first marked woman's voice on the machine
 * — a woman, but not necessarily HER: on a machine where a
 * local woman's voice stands beside the default the app plays,
 * the guide and the Listen playback spoke in two different
 * women's voices, and the founder heard a stranger reading his
 * questions. And before that pick, the first local English
 * voice, re-picked fresh on every turn, could be a man's.
 *
 * The pick now takes the app's own voice first: the
 * platform-default English voice, the very pick the Listen
 * playback makes — with one guard the Listen pick does not
 * need and the guide does: a default marked as a man's is
 * never taken (the platform default on the founder's own
 * machine once stood a man's name first among the locals, and
 * a marked man's voice is never the guide's). Where the
 * default is a man's — or none stands — the marked woman's
 * voice stands in (her own ladder is the Dec 15 paragraph
 * below); behind her, an English voice with no male marker
 * at all. When
 * nothing else stands, the utterance keeps the platform
 * default rather than a voice known to be a man's. And the
 * pick, once made, is kept while that voice still stands in
 * the browser's list, so every turn of the walk speaks in the
 * same voice — the list growing around it changes nothing.
 *
 * One rung of the stand-in ladder moved on Dec 15 2026
 * (Kasra's order — the guide must sound much more human):
 * where the default cannot serve, the woman who stands in
 * is a natural-class one first — a voice whose name carries
 * the providers' own human-grade class word ("Natural",
 * "Neural") — ahead of the standard local woman, who spoke
 * in the robotic standard voice even while a natural voice
 * stood on the machine, because the ladder preferred local
 * over remote with the class unseen. The app's own voice
 * still stands first of all: this rung only chooses among
 * the stand-ins, so the guide and the Listen playback keep
 * the one voice wherever the default can serve.
 */
const FEMALE_VOICE_MARKERS = [
  "female", "zira", "samantha", "aria", "jenny", "michelle",
  "karen", "moira", "tessa", "fiona", "veena", "victoria",
  "allison", "ava", "susan", "catherine", "serena", "nova",
  "paula", "sheila", "delia", "google us english",
];

const MALE_VOICE_MARKERS = [
  "male", "david", "mark", "alex", "daniel", "guy",
  "christopher", "eric", "roger", "steffan", "george",
  "james", "fred", "albert", "reed", "bruce", "thomas",
];

/**
 * The natural class (Dec 15 2026, Kasra's order): the voice
 * providers name their human-grade engines apart from their
 * standard ones — Microsoft's neural voices carry "Natural"
 * in the name itself ("Microsoft Aria Online (Natural)"),
 * where the standard desktop voices (Zira, David) carry no
 * class word at all. When the app's own voice cannot serve
 * (a man's default, or none), the woman who stands in is a
 * natural-class one ahead of a standard one: the standard
 * local voice is the robotic sound the founder reported,
 * and she stood ahead of the natural voices only because
 * the old stand-in rung preferred a local voice over a
 * remote one, class unseen.
 */
const NATURAL_VOICE_MARKERS = [
  "natural", "neural",
];

function voiceNameTokens(voice) {
  return String(voice?.name || "")
    .toLowerCase()
    .split(/[^a-z]+/)
    .filter(Boolean);
}

function voiceMarked(voice, markers) {
  const tokens = voiceNameTokens(voice);
  const joined = tokens.join(" ");
  return markers.some((marker) =>
    marker.includes(" ") ? joined.includes(marker) : tokens.includes(marker)
  );
}

let pinnedSpeechVoice = null;

function pickSpeechVoice() {
  try {
    const voices = window.speechSynthesis.getVoices() || [];
    // The kept pick stands while its voice still stands in the
    // list (by name and tongue — the browser may hand back
    // fresh objects for the same voices as the list grows).
    if (
      pinnedSpeechVoice &&
      voices.some(
        (voice) =>
          voice.name === pinnedSpeechVoice.name &&
          voice.lang === pinnedSpeechVoice.lang
      )
    ) {
      return pinnedSpeechVoice;
    }
    const english = voices.filter((voice) => /^en/i.test(voice.lang || ""));
    const firstOf = (list) =>
      list.find((voice) => voice.localService) ||
      list.find((voice) => voice.default) ||
      list[0] ||
      null;
    // The app's own playback voice first: the platform-default
    // English voice, the Listen playback's pick — unless her
    // name marks her a man's, in which case she is never taken
    // and the marked woman below stands in her place.
    const appVoice = english.find((voice) => voice.default) || null;
    if (appVoice && !voiceMarked(appVoice, MALE_VOICE_MARKERS)) {
      pinnedSpeechVoice = appVoice;
      return pinnedSpeechVoice;
    }
    // "female" is read before "male" is ever consulted: the
    // word carries the other inside it, and a woman's voice
    // must never be sorted as a man's.
    const female = english.filter((voice) => voiceMarked(voice, FEMALE_VOICE_MARKERS));
    // The natural class stands ahead of the standard class
    // among the women (Dec 15 2026, Kasra's order): a woman
    // whose name carries the providers' human-grade class
    // word is the stand-in before a standard local voice,
    // who is only ever reached when no natural woman stands.
    const natural = female.filter((voice) => voiceMarked(voice, NATURAL_VOICE_MARKERS));
    const unmarked = english.filter(
      (voice) =>
        !voiceMarked(voice, FEMALE_VOICE_MARKERS) &&
        !voiceMarked(voice, MALE_VOICE_MARKERS)
    );
    pinnedSpeechVoice = firstOf(natural) || firstOf(female) || firstOf(unmarked) || null;
    return pinnedSpeechVoice;
  } catch {
    return null;
  }
}

let speakRun = 0;

// ---------------------------------------------------------------------------
// The made voice (Dec 5 2026, Kasra's order).
//
// The page may register a speech provider: a function that takes
// one turn's whole text and returns its audio (a Blob, or a promise
// of one) made by the app's own server. speakVoiceLines prefers it
// — one call per turn, never line by line — and falls back to the
// device voice for the turn on ANY failure: no provider, a refusal,
// a timeout, an empty or unplayable answer. The walk's contract is
// unchanged either way: the turn is spoken, then `onDone` fires.
// ---------------------------------------------------------------------------

let speechProvider = null;

/** Register (or clear, with null) the made-voice speech provider. */
export function setVoiceSpeechProvider(provider) {
  speechProvider = typeof provider === "function" ? provider : null;
}

const MADE_VOICE_TIMEOUT_MS = 6000;

let turnAudio = null;

// The pause hold (Dec 14 2026, Kasra's order): while it stands,
// the live turn's playback holds where it is — the made voice's
// audio paused, the device voice's queue paused — and a turn
// still being made when the hold lands stands loaded and
// silent, so the resume speaks it from its first sound. The
// hold binds one turn only: a new turn (speakVoiceLines) and a
// stop both clear it, so no later sound can inherit a pause
// the founder tapped during an earlier question.
let speechPaused = false;

function stopTurnAudio() {
  if (!turnAudio) return;
  const { audio, url } = turnAudio;
  turnAudio = null;
  try {
    audio.pause();
  } catch {
    // A pause failure cannot matter: the run guard retires its events.
  }
  try {
    URL.revokeObjectURL(url);
  } catch {
    // Revoking is housekeeping; the browser reclaims the URL regardless.
  }
}

/**
 * Start a loaded turn's audio. A failed start answers through
 * the record's own failure path — the speak call's fallback —
 * whether the start was tried when the turn landed or later,
 * when a resume starts a turn the hold kept silent.
 */
function startTurnAudio(record) {
  record.started = true;
  let played;
  try {
    played = record.audio.play();
  } catch {
    if (typeof record.onPlayError === "function") record.onPlayError();
    return;
  }
  if (played && typeof played.catch === "function") {
    played.catch(() => {
      if (typeof record.onPlayError === "function") record.onPlayError();
    });
  }
}

/** The device voice speaks the turn, line by line in order. */
function speakBuiltinLines(texts, run, done) {
  try {
    window.speechSynthesis.cancel();
  } catch {
    // A cancel failure cannot matter: the fresh utterances queue behind it.
  }
  const voice = pickSpeechVoice();
  texts.forEach((text, index) => {
    const utterance = new window.SpeechSynthesisUtterance(text);
    utterance.lang = "en-US";
    if (voice) utterance.voice = voice;
    const last = index === texts.length - 1;
    utterance.onend = () => {
      if (run === speakRun && last) done();
    };
    utterance.onerror = () => {
      if (run === speakRun && last) done();
    };
    try {
      window.speechSynthesis.speak(utterance);
    } catch {
      if (run === speakRun && last) done();
    }
  });
  // A pause tapped while this turn was still on its way — the
  // made voice being fetched, most often — holds the queue
  // before its first sound: the hold is the founder's, and it
  // lands on whichever path ended up speaking the turn.
  if (speechPaused) {
    try {
      if (typeof window.speechSynthesis.pause === "function") {
        window.speechSynthesis.pause();
      }
    } catch {
      // A pause failure cannot matter: the resume clears the hold regardless.
    }
  }
}

/**
 * Speak lines in order, then call `onDone`. A newer speak or a stop
 * retires the run: late end events from a cancelled line can never
 * advance a walk that has already moved on.
 */
export function speakVoiceLines(lines, onDone) {
  const done = typeof onDone === "function" ? onDone : () => {};
  if (!voiceSpeechSupported()) {
    done();
    return;
  }
  const texts = (Array.isArray(lines) ? lines : [lines])
    .map((line) => String(line ?? "").trim())
    .filter(Boolean);
  if (texts.length === 0) {
    done();
    return;
  }
  const run = ++speakRun;
  // A new turn starts unpaused: the hold bound the turn it was
  // tapped in, never the walk (Dec 14 2026, Kasra's order).
  speechPaused = false;
  stopTurnAudio();
  if (!speechProvider) {
    speakBuiltinLines(texts, run, done);
    return;
  }
  let settled = false;
  let timer = null;
  const clearTimer = () => {
    if (timer === null) return;
    try {
      clearTimeout(timer);
    } catch {
      // No timer surface: the run guard still retires late events.
    }
    timer = null;
  };
  const fallBack = () => {
    if (settled || run !== speakRun) return;
    settled = true;
    clearTimer();
    stopTurnAudio();
    speakBuiltinLines(texts, run, done);
  };
  const playBlob = (blob) => {
    if (settled || run !== speakRun) return;
    if (
      !blob ||
      typeof blob.size !== "number" ||
      blob.size < 64 ||
      typeof URL === "undefined" ||
      typeof URL.createObjectURL !== "function" ||
      typeof Audio === "undefined"
    ) {
      fallBack();
      return;
    }
    let url;
    let audio;
    try {
      url = URL.createObjectURL(blob);
      audio = new Audio(url);
    } catch {
      fallBack();
      return;
    }
    turnAudio = { audio, url, started: false, onPlayError: fallBack };
    audio.onended = () => {
      if (turnAudio && turnAudio.audio === audio) stopTurnAudio();
      if (settled || run !== speakRun) return;
      settled = true;
      clearTimer();
      done();
    };
    audio.onerror = () => {
      fallBack();
    };
    // The wait is over: the timeout guards only the provider's
    // answer, never the playback — a long turn may play past it.
    clearTimer();
    if (speechPaused) {
      // The founder paused while this turn was still being
      // made: it stands loaded and silent, and the resume
      // starts it from its first sound (resumeVoiceSpeech).
      return;
    }
    startTurnAudio(turnAudio);
  };
  try {
    timer = setTimeout(fallBack, MADE_VOICE_TIMEOUT_MS);
  } catch {
    timer = null;
  }
  let attempt;
  try {
    attempt = speechProvider(texts.join(" "));
  } catch {
    fallBack();
    return;
  }
  if (attempt && typeof attempt.then === "function") {
    attempt.then(playBlob, fallBack);
  } else {
    playBlob(attempt);
  }
}

/** Stop whatever the walk is saying, at once. */
export function stopVoiceSpeech() {
  speakRun += 1;
  speechPaused = false;
  stopTurnAudio();
  if (!voiceSpeechSupported()) return;
  try {
    window.speechSynthesis.cancel();
  } catch {
    // Cancel on an idle engine is a no-op on every browser we target.
  }
}

/**
 * Pause the guide's playback where it stands (Dec 14 2026,
 * Kasra's order): the made voice's audio pauses, the device
 * voice's queue pauses, and a turn still being made when the
 * pause lands stands loaded and silent instead of sounding
 * when it arrives. The walk freezes on the hold — nothing new
 * is spoken — because the turn's end, which every next step of
 * the walk waits on, cannot arrive while its sound is held.
 */
export function pauseVoiceSpeech() {
  speechPaused = true;
  if (turnAudio) {
    try {
      turnAudio.audio.pause();
    } catch {
      // A pause failure cannot matter: the hold stands on the flag.
    }
  }
  if (!voiceSpeechSupported()) return;
  try {
    if (typeof window.speechSynthesis.pause === "function") {
      window.speechSynthesis.pause();
    }
  } catch {
    // Same as above: the flag carries the hold.
  }
}

/**
 * Resume what pauseVoiceSpeech held: a loaded turn that never
 * started starts from its first sound, a paused one plays on
 * from where it held, and the device voice's queue resumes.
 * With no hold standing this is a no-op, so a resume can never
 * restart a sound that was never paused.
 */
export function resumeVoiceSpeech() {
  if (!speechPaused) return;
  speechPaused = false;
  if (turnAudio) {
    if (turnAudio.started) {
      try {
        const played = turnAudio.audio.play();
        if (played && typeof played.catch === "function") {
          played.catch(() => {});
        }
      } catch {
        // A resume that fails leaves the turn where it held;
        // its own end events still guard the walk.
      }
    } else {
      startTurnAudio(turnAudio);
    }
  }
  if (!voiceSpeechSupported()) return;
  try {
    if (typeof window.speechSynthesis.resume === "function") {
      window.speechSynthesis.resume();
    }
  } catch {
    // Housekeeping only: the hold is already cleared.
  }
}
