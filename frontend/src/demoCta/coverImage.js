// The finished text cover (Kasra's order, Nov 30 2026): Export Ready
// builds the cover in the browser from the finished video the card
// already holds — no re-export, no re-render, no model call.
// Candidate frames are sampled just past the burned-in hook window
// (the cover text must never stack on the hook's own words), scored
// by a canvas sharpness heuristic, and the sharpest is painted at
// full size; the caller lays the cover text over it with the
// editor's own hook painter, so the cover wears the exact branded
// treatment the app already draws.
//
// The honest limit of the sharpness seat: the heuristic reads luma
// edge energy on a small scratch canvas. It reliably ranks a crisp
// frame above a blurred or flat one among the candidates sampled —
// it says nothing about frames never sampled.

export const COVER_WIDTH = 1080;
export const COVER_HEIGHT = 1920;

const SAMPLE_WIDTH = 270;
const SAMPLE_HEIGHT = 480;

// Where the candidates stand: just past the hook window, across the
// next stretch of the clip — the opening seconds, where the
// presenter stands framed the way a cover needs. A clip too short
// for the window falls back to its middle; an unknown duration to
// the first frame.
export function coverCandidateTimes({ duration, hookWindowEnd = 0, count = 5, span = 1.8 } = {}) {
  const total = Number(duration);
  if (!Number.isFinite(total) || total <= 0) return [0];
  const end = Math.max(0, total - 0.05);
  const start = Math.min(Math.max(0, Number(hookWindowEnd) || 0) + 0.05, end);
  if (start >= end) return [Math.max(0, total / 2)];
  const last = Math.min(start + span, end);
  if (count <= 1 || last <= start) return [start];
  const times = [];
  for (let i = 0; i < count; i += 1) {
    times.push(start + ((last - start) * i) / (count - 1));
  }
  return times;
}

// Mean Laplacian energy of the luma channel: a sharp frame carries
// strong second-derivative edges, a blurred or flat frame almost
// none. Anything unreadable — no pixels, a frame too small to have
// an interior — scores 0, so it can only win when every candidate
// is unreadable, in which case the first candidate stands.
export function frameSharpness(data, width, height) {
  if (!data || !width || !height || width < 3 || height < 3) return 0;
  if (data.length < width * height * 4) return 0;
  const luma = (x, y) => {
    const i = (y * width + x) * 4;
    return 0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2];
  };
  let energy = 0;
  let n = 0;
  for (let y = 1; y < height - 1; y += 1) {
    for (let x = 1; x < width - 1; x += 1) {
      const lap = 4 * luma(x, y) - luma(x - 1, y) - luma(x + 1, y) - luma(x, y - 1) - luma(x, y + 1);
      energy += lap * lap;
      n += 1;
    }
  }
  return n ? energy / n : 0;
}

// The cover rides the video's own export name (the stem
// buildExportFilename gives the MP4 in exportFlow): the same stem,
// "-cover" and the PNG extension.
export function buildCoverFilename(videoName) {
  const stem = String(videoName || "").replace(/\.[a-z0-9]+$/i, "");
  return stem ? `${stem}-cover.png` : "demo-cta-cover.png";
}

// The hook painter seats its block from the top of the frame; the
// cover wants the same block centred in the frame's lower portion.
// Given the block's bounds painted at offset 0, the offsetY — in
// frame-height units, the painter's own — that lands its centre on
// centreRatio of the height.
export function coverOffsetYForCentre(bounds, canvasHeight, centreRatio = 0.7) {
  if (!bounds || !canvasHeight) return 0;
  const centre = bounds.y + bounds.h / 2;
  return (centreRatio * canvasHeight - centre) / canvasHeight;
}

// The cover text's position control (Kasra's order, Dec 10 2026):
// the founder moves the painted block up and down from its
// standing centre in small steps — one step is 2% of the frame
// height (about 38px on the 1920 cover: a visible nudge, fine
// enough to seat the words against the frame in a handful of
// presses). The stored value is the step count alone; zero is
// the standing centre, and the offset it paints is the standing
// coverOffsetYForCentre value exactly, so an untouched project
// builds the identical cover it always did. The travel clamps
// against the block's own bounds: the whole block always stays
// inside the frame with a safe band of 5% of the height at each
// edge — clear of the frame's rims and the platform furniture
// that crowds them — and past the ends the painted centre simply
// stops moving.
export const COVER_CENTRE_RATIO = 0.7;

// The most lines a cover text may stand in (Bundle E, audit
// finding 15). At the largest size pick a line stands 152 px
// of the 1920 frame, so eight lines (1216 px) always fit the
// safe band the position steps travel (1728 px) with room to
// move — the cap is what guarantees the clamped offset below
// can always seat the block inside the band. The painter and
// the bounds both read the cap, so the shown still, the
// download, and the position control all describe one block.
export const COVER_MAX_LINES = 8;
export const COVER_POSITION_STEP = 0.02;
export const COVER_SAFE_MARGIN = 0.05;

export function coverCentreRatioForSteps(steps) {
  const n = Number(steps);
  return COVER_CENTRE_RATIO + (Number.isFinite(n) ? Math.trunc(n) : 0) * COVER_POSITION_STEP;
}

// The step range the block's own size leaves open: the counts at
// which the requested centre reaches the safe band's edges. A
// block too tall for the band leaves no travel at all.
export function coverStepsRange(bounds, canvasHeight) {
  if (!bounds || !canvasHeight) return { min: 0, max: 0 };
  const half = bounds.h / 2 / canvasHeight;
  const lo = COVER_SAFE_MARGIN + half;
  const hi = 1 - COVER_SAFE_MARGIN - half;
  if (lo > hi) return { min: 0, max: 0 };
  return {
    min: Math.ceil((lo - COVER_CENTRE_RATIO) / COVER_POSITION_STEP - 1e-9),
    max: Math.floor((hi - COVER_CENTRE_RATIO) / COVER_POSITION_STEP + 1e-9),
  };
}

export function clampCoverSteps(steps, bounds, canvasHeight) {
  const n = Number(steps);
  const s = Number.isFinite(n) ? Math.trunc(n) : 0;
  const { min, max } = coverStepsRange(bounds, canvasHeight);
  return Math.min(max, Math.max(min, s));
}

// The painter's offsetY for a stepped position: the requested
// centre, clamped into the safe band for the block as measured,
// then the standing centre arithmetic. At zero steps the clamp
// leaves the standing centre untouched for any block the band
// can hold, so the default path is the old value byte for byte.
export function coverOffsetYForSteps(bounds, canvasHeight, steps) {
  if (!bounds || !canvasHeight) return 0;
  const half = bounds.h / 2 / canvasHeight;
  const lo = COVER_SAFE_MARGIN + half;
  const hi = 1 - COVER_SAFE_MARGIN - half;
  const wanted = coverCentreRatioForSteps(steps);
  // A block too tall for the band (lo past hi) has no travel:
  // its centre clamps to the band's own middle — the seat
  // nearest the standing centre the band can hold — never the
  // raw standing centre, which seated the block low and spilled
  // it past the band's bottom edge (Bundle E, audit finding
  // 15). With the cover's line cap the painted block always
  // fits the band, so this guards any bound that still arrives
  // too tall.
  const centreRatio = lo <= hi ? Math.min(hi, Math.max(lo, wanted)) : (lo + hi) / 2;
  return coverOffsetYForCentre(bounds, canvasHeight, centreRatio);
}

function waitForEvent(target, event, timeoutMs) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (hit) => {
      if (settled) return;
      settled = true;
      try { target.removeEventListener(event, onEvent); } catch { /* the seat is gone */ }
      resolve(hit);
    };
    const onEvent = () => finish(true);
    try {
      target.addEventListener(event, onEvent);
    } catch {
      resolve(false);
      return;
    }
    setTimeout(() => finish(false), timeoutMs);
  });
}

// The one signal that a seek has landed: the "seeked" event.
// Between waits, a seek that landed in the gap — its event fired
// while no wait stood — still reads as landed: no seek in
// flight, data at hand, and the element's clock on the named
// time. Anything else is a frame the video merely sits on.
function seekLanded(video, time) {
  if (!video || video.seeking) return false;
  if (Number(video.readyState) < 2) return false;
  const now = Number(video.currentTime);
  return Number.isFinite(now) && Math.abs(now - time) < 0.001;
}

// Walk one seek to its landing (Bundle E, audit finding 11).
// The wait each caller passes (300 ms standing) is one attempt's
// patience, not the seek's budget: a slow seek — a large export,
// a cold cache, a slow device — is waited out across retries,
// re-aimed at the same time. A seek that never lands returns
// false, and the caller refuses: the pick never scores, and the
// paint never shows, a frame the slider did not name. This used
// to discard the wait's result and proceed on whatever frame
// the video happened to sit on.
const SEEK_ATTEMPTS = 3;

async function seekTo(video, time, timeoutMs) {
  for (let attempt = 0; attempt < SEEK_ATTEMPTS; attempt += 1) {
    if (attempt > 0 && seekLanded(video, time)) return true;
    try {
      video.currentTime = time;
    } catch {
      return false;
    }
    if (await waitForEvent(video, "seeked", timeoutMs)) return true;
    if (seekLanded(video, time)) return true;
  }
  return false;
}

const COVER_FRAME_UNREADABLE =
  "The cover frame could not be read from the finished video. Try again.";

function canvasToBlob(canvas) {
  const viaDataUrl = () => {
    try {
      return fetch(canvas.toDataURL("image/png")).then((r) => r.blob());
    } catch {
      return Promise.resolve(null);
    }
  };
  return new Promise((resolve) => {
    let settled = false;
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      viaDataUrl().then(resolve);
    }, 2000);
    try {
      canvas.toBlob((blob) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        if (blob) resolve(blob);
        else viaDataUrl().then(resolve);
      }, "image/png");
    } catch {
      clearTimeout(timer);
      viaDataUrl().then(resolve);
    }
  });
}

function loadCoverVideo(src) {
  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  video.preload = "auto";
  video.src = src;
  try { video.load(); } catch { /* the metadata wait covers it */ }
  return video;
}

function retireCoverVideo(video) {
  try { video.pause(); } catch { /* already still */ }
  try { video.removeAttribute("src"); } catch { /* throwaway element */ }
}

async function coverVideoDuration(video, durationHint, metadataTimeoutMs) {
  let duration = Number(video.duration);
  if (!Number.isFinite(duration) || duration <= 0) {
    await waitForEvent(video, "loadedmetadata", metadataTimeoutMs);
    duration = Number(video.duration);
  }
  if (!Number.isFinite(duration) || duration <= 0) duration = Number(durationHint) || 0;
  return duration;
}

// The cover's auto-pick, standing alone (Kasra's order, Dec 10
// 2026): the Export ready preview IS the cover, so the pick has to
// be a value the card can hold, show and let the founder move —
// not a step buried inside the download. Walk the finished video
// at the candidate times and name the sharpest frame's time; the
// card then builds its still at that time (and rebuilds at any
// time the founder picks instead). Returns the time and the
// video's own duration, so the card's frame control runs on the
// same length the pick read.
export async function pickCoverFrameTime({
  src,
  durationHint = 0,
  hookWindowEnd = 0,
  seekTimeoutMs = 300,
  metadataTimeoutMs = 1200,
} = {}) {
  if (!src) throw new Error("The finished video is not ready yet.");
  const video = loadCoverVideo(src);
  try {
    const duration = await coverVideoDuration(video, durationHint, metadataTimeoutMs);
    const times = coverCandidateTimes({ duration, hookWindowEnd });
    const scratch = document.createElement("canvas");
    scratch.width = SAMPLE_WIDTH;
    scratch.height = SAMPLE_HEIGHT;
    const sctx = scratch.getContext("2d");
    let bestTime = times[0];
    let bestScore = -1;
    for (const t of times) {
      // A candidate whose seek never lands is not scored: its
      // frame would be the previous candidate's, read as this
      // one's — the silent mis-pick finding 11 names. When no
      // candidate lands at all the pick refuses, and the card's
      // standing fallback (the first frame, itself then held to
      // the same landing rule by the build) takes the seat.
      const landed = await seekTo(video, t, seekTimeoutMs);
      if (!landed) continue;
      let score = 0;
      try {
        sctx.drawImage(video, 0, 0, SAMPLE_WIDTH, SAMPLE_HEIGHT);
        const img = sctx.getImageData(0, 0, SAMPLE_WIDTH, SAMPLE_HEIGHT);
        score = img && img.data ? frameSharpness(img.data, SAMPLE_WIDTH, SAMPLE_HEIGHT) : 0;
      } catch {
        score = 0;
      }
      if (score > bestScore) {
        bestScore = score;
        bestTime = t;
      }
    }
    if (bestScore < 0) throw new Error(COVER_FRAME_UNREADABLE);
    return { time: bestTime, duration };
  } finally {
    retireCoverVideo(video);
  }
}

// One frame of the finished video, painted at 1080x1920 with the
// caller's text pass over it, as a PNG blob — the cover at one
// named time. The Export ready preview shows exactly this blob
// and the cover download delivers the same one, so what the
// founder sees is what they take.
export async function buildCoverFrameBlob({
  src,
  time = 0,
  paintText = null,
  seekTimeoutMs = 300,
  metadataTimeoutMs = 1200,
} = {}) {
  if (!src) throw new Error("The finished video is not ready yet.");
  const video = loadCoverVideo(src);
  try {
    await coverVideoDuration(video, 0, metadataTimeoutMs);
    // The named frame or nothing: a build whose seek never
    // lands refuses, so the shown still and the download can
    // never be a different frame than the seat names.
    const landed = await seekTo(video, Math.max(0, Number(time) || 0), seekTimeoutMs);
    if (!landed) throw new Error(COVER_FRAME_UNREADABLE);
    const canvas = document.createElement("canvas");
    canvas.width = COVER_WIDTH;
    canvas.height = COVER_HEIGHT;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(video, 0, 0, COVER_WIDTH, COVER_HEIGHT);
    if (paintText) paintText(ctx, COVER_WIDTH, COVER_HEIGHT);
    const blob = await canvasToBlob(canvas);
    if (!blob) throw new Error("The cover image could not be built. Try again.");
    return blob;
  } finally {
    retireCoverVideo(video);
  }
}

// Walk the finished video at the candidate times, keep the sharpest
// frame, paint it at 1080x1920 and hand back the PNG blob.
// paintText(ctx, width, height) — the caller's text pass — runs on
// the winning frame before the blob is taken; with no paintText the
// plain sharp frame is the cover.
export async function buildCoverBlob({
  src,
  durationHint = 0,
  hookWindowEnd = 0,
  paintText = null,
  seekTimeoutMs = 300,
  metadataTimeoutMs = 1200,
} = {}) {
  const { time } = await pickCoverFrameTime({ src, durationHint, hookWindowEnd, seekTimeoutMs, metadataTimeoutMs });
  return buildCoverFrameBlob({ src, time, paintText, seekTimeoutMs, metadataTimeoutMs });
}
