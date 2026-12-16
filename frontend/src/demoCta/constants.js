/**
 * Native Product Demo + CTA engine constants.
 *
 * Ported faithfully from the standalone Product Demo + CTA app: every device
 * spec, preset, background, palette, environment, default, range, step and
 * export candidate below matches that app's behavior exactly. Only the visual
 * skin changed — the math, defaults and capabilities did not.
 *
 * Photographic plates (the hand photo and the five environments) and the Anton
 * face are vendored under `public/demo-cta` and `public/fonts` rather than
 * linked from a third party. They are required inputs: the hand plate is keyed
 * per pixel, and the hook text is painted onto a canvas, so a blocked or slow
 * remote fetch degrades the export instead of just the page.
 */

const ASSET_BASE = `${process.env.PUBLIC_URL || ""}/demo-cta/`;

export const DEVICES = [
  { id: "s24", kind: "phone", label: "Samsung Galaxy S24", body: "#0d0d10", rail: "#3a3a3f", aspect: 0.462, radiusRatio: 0.085, bezelRatio: 0.022, camera: "punch-center" },
  { id: "s24_ultra", kind: "phone", label: "Samsung Galaxy S24 Ultra", body: "#15161a", rail: "#46474c", aspect: 0.470, radiusRatio: 0.055, bezelRatio: 0.020, camera: "punch-center" },
  { id: "note20", kind: "phone", label: "Samsung Galaxy Note 20", body: "#111114", rail: "#2f3035", aspect: 0.455, radiusRatio: 0.060, bezelRatio: 0.024, camera: "punch-center" },
  { id: "zflip", kind: "phone", label: "Samsung Galaxy Z Flip5", body: "#1a1a1f", rail: "#3d3d44", aspect: 0.438, radiusRatio: 0.110, bezelRatio: 0.026, camera: "punch-center" },
  { id: "lg_v60", kind: "phone", label: "LG V60 ThinQ", body: "#0b0c10", rail: "#34353a", aspect: 0.460, radiusRatio: 0.070, bezelRatio: 0.030, camera: "notch-drop" },
  { id: "lg_velvet", kind: "phone", label: "LG Velvet", body: "#101218", rail: "#3a3c44", aspect: 0.448, radiusRatio: 0.090, bezelRatio: 0.028, camera: "notch-drop" },
  { id: "lg_g8", kind: "phone", label: "LG G8 ThinQ", body: "#0e0e12", rail: "#33343a", aspect: 0.472, radiusRatio: 0.075, bezelRatio: 0.034, camera: "notch-wide" },
  { id: "iphone_16_pro", kind: "phone", label: "iPhone 16 Pro", body: "#141418", rail: "#44454a", aspect: 0.461, radiusRatio: 0.115, bezelRatio: 0.020, camera: "dynamic-island" },
  { id: "browser_window", kind: "browser", label: "Browser / Web Card", body: "#101218", rail: "#323540", aspect: 0.520, radiusRatio: 0.045, bezelRatio: 0.016, camera: "window-bar" },
  { id: "desktop_browser", kind: "desktop", label: "Desktop Browser (16:9)", body: "#101218", rail: "#323540", aspect: 0.880, heightRatio: 0.520, radiusRatio: 0.028, bezelRatio: 0.012, camera: "window-bar" },
  { id: "desktop_monitor", kind: "desktop", label: "Desktop Monitor", body: "#111319", rail: "#3f424e", aspect: 0.880, heightRatio: 0.520, radiusRatio: 0.024, bezelRatio: 0.014, camera: "monitor-stand" },
];

// The frame-type tag each catalog frame wears wherever it is named
// (ADR 0260): the eight handsets are Phone, the portrait browser card is
// Web / Browser, and the landscape widescreen frames are Desktop / Monitor.
export const DEVICE_KIND_LABELS = {
  phone: "Phone",
  browser: "Web / Browser",
  desktop: "Desktop / Monitor",
};

export function deviceKindTag(device) {
  return DEVICE_KIND_LABELS[device?.kind] || DEVICE_KIND_LABELS.phone;
}

export const PRESETS = [
  { id: "tiktok", label: "TikTok", w: 1080, h: 1920, note: "9:16" },
];

export const BACKGROUNDS = [
  { id: "lavender", label: "Lavender", preview: "linear-gradient(135deg,#0c0814,#14101e)" },
  { id: "sage", label: "Sage", preview: "linear-gradient(135deg,#080e0a,#0e1810)" },
  { id: "cloud", label: "Cloud", preview: "linear-gradient(135deg,#080a10,#0e1218)" },
  { id: "mist", label: "Mist", preview: "linear-gradient(135deg,#08090e,#0e1016)" },
  { id: "pink", label: "Pink", preview: "linear-gradient(135deg,#14080e,#1e0e16)" },
  { id: "purple", label: "Purple", preview: "linear-gradient(135deg,#0e0814,#180e20)" },
  { id: "blue", label: "Blue", preview: "linear-gradient(135deg,#06081a,#0a1028)" },
];

export const ANIMATIONS = [
  { id: "breathe", label: "Deep Breathe" },
  { id: "embers", label: "Rising Embers" },
  { id: "vortex", label: "Neon Vortex" },
  { id: "grid", label: "Retro Grid" },
  { id: "comet", label: "Comet Pass" },
  { id: "tide", label: "Neon Tide" },
  { id: "prism", label: "Prism Beams" },
  { id: "bloom", label: "Slow Bloom" },
  { id: "meteor", label: "Meteor Rain" },
];

export const COLOR_PALETTES = {
  lavender: { bg1: "#0c0814", bg2: "#14101e", glow: "rgba(150, 100, 220, 0.25)", accent: "rgba(120, 80, 200, 0.12)" },
  sage: { bg1: "#080e0a", bg2: "#0e1810", glow: "rgba(80, 180, 120, 0.22)", accent: "rgba(60, 160, 100, 0.10)" },
  cloud: { bg1: "#080a10", bg2: "#0e1218", glow: "rgba(100, 150, 220, 0.22)", accent: "rgba(80, 130, 200, 0.10)" },
  mist: { bg1: "#08090e", bg2: "#0e1016", glow: "rgba(80, 140, 200, 0.22)", accent: "rgba(60, 120, 180, 0.10)" },
  pink: { bg1: "#14080e", bg2: "#1e0e16", glow: "rgba(240, 80, 160, 0.25)", accent: "rgba(220, 60, 140, 0.12)" },
  purple: { bg1: "#0e0814", bg2: "#180e20", glow: "rgba(160, 60, 240, 0.25)", accent: "rgba(140, 40, 220, 0.12)" },
  blue: { bg1: "#06081a", bg2: "#0a1028", glow: "rgba(60, 120, 255, 0.25)", accent: "rgba(40, 100, 240, 0.12)" },
};

export const ENVIRONMENTS = [
  { id: "living_room", label: "Living Room", url: `${ASSET_BASE}env-living-room.jpg` },
  { id: "bedroom", label: "Bedroom", url: `${ASSET_BASE}env-bedroom.jpg` },
  { id: "bedroom_light", label: "Bright Bedroom", url: `${ASSET_BASE}env-bedroom-light.jpg` },
  { id: "bedroom_warm", label: "Sunlit Bedroom", url: `${ASSET_BASE}env-bedroom-warm.jpg` },
  { id: "loft", label: "Soft Loft", url: `${ASSET_BASE}env-loft.jpg` },
];

export const HAND_IMAGE_URL = `${ASSET_BASE}hand.jpg`;

export const DEFAULT_SCREEN = { x: 0.3275, y: 0.09, w: 0.3608, h: 0.7708 };

// The accent row (Kasra's order, Dec 10 2026): the standing five —
// lime, hot pink, sky, white, purple — plus two more he asked for
// beside them: amber, which reads on bright and dark covers alike,
// and a near-black, the dark colour he named. The order is the
// row's order in every picker; the defaults never read this list,
// so an untouched project paints exactly the accent it always did.
export const ACCENT_SWATCHES = ["#c8ff2e", "#ff4d8d", "#4dd8ff", "#ffffff", "#8b5cf6", "#ffb02e", "#17181c"];

/**
 * Caption/CTA overlay faces. Anton first: it is the long-standing default,
 * so existing renders are byte-identical until the founder picks otherwise.
 * Every other face is a high x-height, open-aperture text face chosen for
 * on-video legibility at small sizes — display faces are deliberately absent.
 * `stack` is what the canvas painter requests; the generic fallback keeps a
 * missing file from ever rendering tofu.
 */
export const OVERLAY_FONTS = [
  { id: "anton", label: "Anton", stack: '"Anton", "Arial Black", sans-serif' },
  { id: "inter", label: "Inter", stack: '"Inter", system-ui, sans-serif' },
  { id: "manrope", label: "Manrope", stack: '"Manrope", system-ui, sans-serif' },
  { id: "archivo", label: "Archivo", stack: '"Archivo", system-ui, sans-serif' },
  { id: "dm-sans", label: "DM Sans", stack: '"DM Sans", system-ui, sans-serif' },
  { id: "space-grotesk", label: "Space Grotesk", stack: '"Space Grotesk", system-ui, sans-serif' },
  { id: "poppins", label: "Poppins", stack: '"Poppins", system-ui, sans-serif' },
  { id: "montserrat", label: "Montserrat", stack: '"Montserrat", system-ui, sans-serif' },
  { id: "nunito", label: "Nunito", stack: '"Nunito", system-ui, sans-serif' },
];

/**
 * Caption/CTA entrance styles. One catalog, picked independently per overlay:
 * the caption and the end card each name one of these eighteen, so the hook
 * and the in-card text always offer the same motion. Every style is a
 * pure function of video time (see overlayIntro in overlays.js) — never
 * wall-clock — so the exported recording matches the preview frame for
 * frame. New styles only use the motion channels both painters read
 * (alpha, dxEm, dyEm, rise01, reveal01, glow01): scale and wobble are
 * hook-only, so an entrance built on those would not look the same on the
 * end card. `punch` and `rise` are the two behaviours that shipped before
 * this catalog existed, kept as the defaults so nothing already made changes.
 */
/**
 * Caption text treatments. One shared style for hook, story and end card:
 * the story reuses the hook painter and the end card reads the same value,
 * so one catalog change lands on all three. Every style is a pure function
 * of video time in the painters — never wall-clock — so the export matches
 * the preview frame for frame. `signature` is the long-standing look (dark
 * pill, accent text, underline bar), kept as the default so nothing already
 * made moves.
 */
export const TEXT_STYLES = [
  { id: "signature", label: "Signature" },
  { id: "highlight", label: "Highlight" },
  { id: "glow", label: "Glow" },
];

export const OVERLAY_ANIMS = [
  { id: "punch", label: "Punch in" },
  { id: "fade", label: "Fade" },
  { id: "rise", label: "Rise" },
  { id: "slide", label: "Slide in" },
  { id: "pop", label: "Pop" },
  { id: "typewriter", label: "Typewriter" },
  { id: "glow", label: "Glow in" },
  { id: "drop", label: "Drop in" },
  { id: "steady", label: "Steady" },
  { id: "whip", label: "Whip in" },
  { id: "backslide", label: "Backslide" },
  { id: "slam", label: "Slam" },
  { id: "bounce", label: "Bounce" },
  { id: "flicker", label: "Flicker" },
  { id: "glitch", label: "Glitch" },
  { id: "wipe", label: "Wipe reveal" },
  { id: "sway", label: "Sway" },
  { id: "thud", label: "Thud" },
];

export const CTA_COPY_VARIANTS = [
  "Try it free — link in bio",
  "Start free in your browser — link in bio",
  "Download free on the App Store",
  "Start your first entry — link in bio",
];

export const CTA_TIMING_PRESETS = [
  { id: "last2", label: "Last 2s", seconds: 2 },
  { id: "last3", label: "Last 3s", seconds: 3 },
  { id: "full", label: "Full clip", seconds: null },
];

export const BUILTIN_LOOK_PRESETS = [
  {
    id: "launch",
    name: "Launch style",
    builtin: true,
    captionFont: "anton",
    ctaFont: "anton",
    captionAnim: "punch",
    ctaAnim: "rise",
    captionScale: 1,
    ctaScale: 1,
    overlayAccent: "#c8ff2e",
    textStyle: "signature",
  },
  {
    id: "ugc",
    name: "UGC style",
    builtin: true,
    captionFont: "nunito",
    ctaFont: "nunito",
    captionAnim: "pop",
    ctaAnim: "fade",
    captionScale: 1,
    ctaScale: 1,
    overlayAccent: "#ff4d8d",
    textStyle: "signature",
  },
  {
    id: "editorial",
    name: "Editorial clean",
    builtin: true,
    captionFont: "space-grotesk",
    ctaFont: "inter",
    captionAnim: "rise",
    ctaAnim: "steady",
    captionScale: 0.85,
    ctaScale: 0.85,
    overlayAccent: "#4dd8ff",
    textStyle: "signature",
  },
];

export function resolveCtaWindow(ctaDuration, clipDuration, ctaTimingMode = "custom") {
  const dur = Number(clipDuration) || 0;
  if (ctaTimingMode === "full") {
    return dur > 0 ? dur : Number(ctaDuration) || DEFAULTS.ctaDuration;
  }
  if (ctaTimingMode === "last2") {
    return dur > 0 ? Math.min(2, dur) : 2;
  }
  if (ctaTimingMode === "last3") {
    return dur > 0 ? Math.min(3, dur) : 3;
  }
  const d = Number(ctaDuration) || DEFAULTS.ctaDuration;
  return dur > 0 ? Math.min(d, dur * 0.45) : d;
}

/** Clamp one Story message to the unreserved middle of the loaded clip. */
export function resolveStoryWindow({ clipDuration, hookEnabled, hookDuration, ctaEnabled, ctaDuration, ctaTimingMode, start = 0, end = null }) {
  const duration = Number.isFinite(clipDuration) ? Math.max(0, clipDuration) : 0;
  const min = hookEnabled ? Math.min(hookDuration, duration * 0.45) : 0;
  const max = Math.max(min, duration - (ctaEnabled ? resolveCtaWindow(ctaDuration, duration, ctaTimingMode) : 0));
  const available = duration > 0 && max > min;
  const gap = Math.min(0.1, max - min);
  const safeStart = Math.max(min, Math.min(Number(start) || 0, max - gap));
  const safeEnd = Math.max(safeStart + gap, Math.min(end === null ? max : Number(end) || 0, max));
  return { min, max, start: safeStart, end: safeEnd, available };
}

export const DEFAULTS = {
  device: "s24_ultra",
  preset: "tiktok",
  bg: "lavender",
  anim: "bloom",
  scale: 0.82,
  mockupStretchY: 1,
  videoFit: "cover",
  videoScale: 1,
  videoOffsetX: 0,
  videoOffsetY: 0,
  // ADR 0374: the base clip has no look pick — it always applies
  // Real Video. The field stays in the snapshot (the painter and the
  // export still resolve the base segment through it), pinned here
  // and healed on restore in the editor.
  viewMode: "realistic",
  transition: "whip",
  envBg: "living_room",
  handZoom: 1,
  handPanX: 0,
  handPanY: 0,
  // Off until the founder turns it on. Hook copy is the loudest thing on the
  // preview, and it used to open on every new clip whether or not the founder
  // chose it — a base clip usually carries its own opening beat. Turning it on
  // previews it immediately (see the toggle) and the export then carries it;
  // drafts the founder already saved keep the value they stored. The default
  // copy below stays so enabling it has something to show.
  hookEnabled: false,
  hookText: "I built this so I'd stop journaling in Notes app",
  hookDuration: 1.8,
  hookOffsetX: 0,
  hookOffsetY: 0,
  // Off until the founder asks: a base clip usually carries its own closing
  // beat, so an end card the founder did not write should never paint over
  // it. Turning it on previews it immediately (see the toggle) and the
  // export then carries it; drafts the founder already saved keep the value
  // they stored.
  ctaEnabled: false,
  ctaHeadline: "Try it free — link in bio",
  ctaHandle: "@yourhandle",
  ctaDuration: 2,
  ctaOffsetX: 0,
  ctaOffsetY: 0,
  overlayAccent: "#c8ff2e",
  // The letters' own colour (Kasra's order, Dec 15 2026): empty is
  // unset, and unset is every look saved before the pick existed —
  // the painters then read the accent recipe exactly as they did,
  // so an untouched project paints byte-identical.
  overlayFontColor: "",
  captionFont: "anton",
  ctaFont: "anton",
  textStyle: "signature",
  captionAnim: "punch",
  ctaAnim: "rise",
  captionScale: 1,
  ctaScale: 1,
};

export const RANGES = {
  scale: { min: 0.3, max: 1, step: 0.01 },
  mockupStretchY: { min: 0.5, max: 2, step: 0.01 },
  videoScale: { min: 0.5, max: 3, step: 0.01 },
  videoOffset: { min: -100, max: 100, step: 1 },
  handZoom: { min: 0.4, max: 3, step: 0.01 },
  handPan: { min: -1, max: 1, step: 0.005 },
  screen: { min: 0, max: 1, step: 0.001 },
  hookDuration: { min: 0.8, max: 4, step: 0.1 },
  ctaDuration: { min: 1, max: 5, step: 0.1 },
  // Overlay size multiplier. 1 is the long-standing cw-derived size; the
  // painters wrap inside maxWidth, so 1.3x reflows lines rather than leaving
  // the TikTok safe area.
  overlayScale: { min: 0.7, max: 1.3, step: 0.01 },
};

export const BASE_PHONE_H = 1800;

// Shortest run a clip may keep between its trim points. Hook, story and end card
// all need a window, and a clip trimmed to nothing exports a broken file.
export const MIN_CLIP_SECONDS = 0.5;

/**
 * One source-space [start, end] window shared by preview, overlays and export.
 * A null out-point follows the source end. Clamp both edges to preserve the
 * minimum usable run; short original clips retain their complete duration.
 * The third argument stays compatible with callers supplying a minimum run.
 */
export function clipWindow(duration, start = 0, minRemaining = MIN_CLIP_SECONDS, end = null) {
  const source = Number.isFinite(duration) && duration > 0 ? duration : 0;
  const minimum = Math.min(source, Math.max(0, minRemaining));
  const out = end == null || !Number.isFinite(Number(end)) ? source : Math.min(source, Math.max(minimum, Number(end)));
  const maxStart = Math.max(0, out - minimum);
  const offset = Math.min(Math.max(0, Number(start) || 0), maxStart);
  return { start: offset, end: out, duration: Math.max(0, out - offset), maxStart };
}

/**
 * Identify a recorded container from its first bytes, so a corrupt or
 * truncated file is caught before it becomes a download link.
 *
 * MP4 is a box structure: the file opens with a 4-byte big-endian box size
 * followed by the box type, and the first box of a recording is always `ftyp`.
 * WebM is EBML: the stream opens with the fixed 4-byte element ID 0x1A45DFA3.
 * Anything else — a zeroed buffer, an HTML error page saved as .mp4, a file
 * cut mid-header — is not a recording. Returns "mp4", "webm", or null.
 *
 * `bytes` is the first 8+ bytes as a Uint8Array (or any indexable of numbers).
 */
export function sniffRecordingContainer(bytes) {
  if (!bytes || bytes.length < 8) return null;
  const b = (i) => bytes[i] & 0xff;
  if (b(4) === 0x66 && b(5) === 0x74 && b(6) === 0x79 && b(7) === 0x70) return "mp4";
  if (b(0) === 0x1a && b(1) === 0x45 && b(2) === 0xdf && b(3) === 0xa3) return "webm";
  return null;
}

function sanitizePart(part, fallback) {
  const clean = String(part || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return clean || fallback;
}

/**
 * Export filename.
 *
 * Deliberately neutral: it names the artifact and the render facts behind it,
 * with no product prefix. A downloaded file should describe what it is rather
 * than which app produced it, and it must not carry the branding of a tool this
 * flow replaced.
 */
export function buildExportFilename({ device, preset, width, height, ext }) {
  return `demo-cta-${sanitizePart(device, "device")}-${sanitizePart(preset, "preset")}-${Math.round(width)}x${Math.round(height)}.${ext}`;
}

export function formatTime(seconds) {
  const s = Number(seconds) || 0;
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  const ms = Math.floor((s % 1) * 10);
  return `${m}:${String(sec).padStart(2, "0")}.${ms}`;
}
