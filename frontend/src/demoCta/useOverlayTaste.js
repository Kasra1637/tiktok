import { useEffect, useState } from "react";
import {
  BUILTIN_LOOK_PRESETS,
  CTA_COPY_VARIANTS,
  DEFAULTS,
  OVERLAY_ANIMS,
  OVERLAY_FONTS,
  TEXT_STYLES,
} from "./constants";

// Remembered overlay taste: font, entrance and size for the hook + CTA
// overlays, plus the accent. Stored per app with a global fallback, so a
// founder's look survives reloads without one app imposing it on another.
// Empty storage yields DEFAULTS, which is what the smoke suite asserts.
const OVERLAY_PREFS_KEY = "hookforge.demoCta.overlayPrefs.v1";
function readOverlayPrefs() {
  try {
    const raw = window.localStorage.getItem(OVERLAY_PREFS_KEY);
    if (!raw) return {};
    const saved = JSON.parse(raw);
    return saved && typeof saved === "object" ? saved : {};
  } catch {
    return {};
  }
}
function prefFor(profileKey, field, fallback) {
  const all = readOverlayPrefs();
  const scoped = all?.byProfile?.[profileKey]?.[field];
  if (scoped !== undefined && scoped !== null && scoped !== "") return scoped;
  const global = all?.global?.[field];
  return global !== undefined && global !== null && global !== "" ? global : fallback;
}
function prefFont(profileKey, field, fallback) {
  const value = prefFor(profileKey, field, fallback);
  return OVERLAY_FONTS.some((f) => f.id === value) ? value : fallback;
}
function prefAnim(profileKey, field, fallback) {
  const value = prefFor(profileKey, field, fallback);
  return OVERLAY_ANIMS.some((a) => a.id === value) ? value : fallback;
}
function prefTextStyle(profileKey, field, fallback) {
  const value = prefFor(profileKey, field, fallback);
  return TEXT_STYLES.some((s) => s.id === value) ? value : fallback;
}
function prefScale(profileKey, field, fallback) {
  const value = Number(prefFor(profileKey, field, fallback));
  return Number.isFinite(value) ? value : fallback;
}
function prefVariants(profileKey, field, fallbackList) {
  const value = prefFor(profileKey, field, null);
  // CTA presets remain user-editable and remembered independently of openings.
  if (Array.isArray(value) && value.length > 0 && value.every((v) => typeof v === "string")) {
    return value;
  }
  return [...fallbackList];
}
function prefLookPresets(profileKey) {
  const all = readOverlayPrefs();
  const scoped = all?.byProfile?.[profileKey]?.lookPresets;
  if (Array.isArray(scoped)) return scoped;
  const global = all?.global?.lookPresets;
  return Array.isArray(global) ? global : [];
}

/**
 * Overlay taste, one owner. Fonts, entrances, sizes, accent, font colour,
 * text style, CTA variants, clip review approval and named looks all live
 * here; the editor only reads the values and calls the setters/helpers.
 *
 * Copy text itself stays editor-owned: CTA selection reports through
 * onCtaHeadline, and review approval reads videoUrl plus the
 * loaded clip duration passed in as clipDuration.
 */
export function useOverlayTaste({ overlayScope, videoUrl, clipDuration, recording, onCtaHeadline }) {
  const [overlayAccent, setOverlayAccent] = useState(() => prefFor(overlayScope, "overlayAccent", DEFAULTS.overlayAccent));
  // The letters' own colour (Kasra's order, Dec 15 2026): one shared
  // pick beside the accent, painting the glyphs only — the underline
  // and the handle chip stay the accent's. Empty is unset: prefFor
  // reads a stored empty as no pick at all, and unset paints exactly
  // what the accent recipe painted before the pick existed.
  const [overlayFontColor, setOverlayFontColor] = useState(() => prefFor(overlayScope, "overlayFontColor", DEFAULTS.overlayFontColor));
  const [captionFont, setCaptionFont] = useState(() => prefFont(overlayScope, "captionFont", DEFAULTS.captionFont));
  const [ctaFont, setCtaFont] = useState(() => prefFont(overlayScope, "ctaFont", DEFAULTS.ctaFont));
  const [captionAnim, setCaptionAnim] = useState(() => prefAnim(overlayScope, "captionAnim", DEFAULTS.captionAnim));
  const [ctaAnim, setCtaAnim] = useState(() => prefAnim(overlayScope, "ctaAnim", DEFAULTS.ctaAnim));
  const [captionScale, setCaptionScale] = useState(() => prefScale(overlayScope, "captionScale", DEFAULTS.captionScale));
  const [ctaScale, setCtaScale] = useState(() => prefScale(overlayScope, "ctaScale", DEFAULTS.ctaScale));
  // One shared text treatment for hook, story and end card: a single state
  // feeds all three painters, so the picker lives once (Opening text) and the
  // story inherits it through the hook painter it already reuses.
  const [textStyle, setTextStyle] = useState(() => prefTextStyle(overlayScope, "textStyle", DEFAULTS.textStyle));
  // The downloaded cover's own look (Kasra's order, Dec 1 2026): the cover
  // download used to paint its words with whatever the hook overlay stood
  // on — automatic, with no say of its own. These three states are the
  // cover's standing picks, read by the cover build alone; the video's
  // on-screen overlays never read them. Until a cover pick is stored, each
  // one starts from the hook's standing value, so an untouched project
  // downloads the identical cover it did before the picks existed.
  const [coverFont, setCoverFont] = useState(() => prefFont(overlayScope, "coverFont", captionFont));
  const [coverAccent, setCoverAccent] = useState(() => prefFor(overlayScope, "coverAccent", overlayAccent));
  // The cover's own font colour, seeded from the overlay's standing
  // pick exactly as coverAccent seeds from overlayAccent: until a
  // cover pick is stored, the cover's letters take the video's
  // font colour, and unset on both seats paints today's cover.
  const [coverFontColor, setCoverFontColor] = useState(() => prefFor(overlayScope, "coverFontColor", overlayFontColor));
  const [coverScale, setCoverScale] = useState(() => prefScale(overlayScope, "coverScale", captionScale));
  // The cover text's position (Kasra's order, Dec 10 2026): the
  // founder's up/down steps from the standing centre. Unlike the
  // cover's other picks this is NOT taste — a step count belongs to
  // one video's frame, not to a brand profile (audit finding,
  // Dec 10 2026): seeding it from the shared prefs landed one
  // video's position on every other video under the profile, and
  // on any standalone session through the global bucket. It starts
  // at zero — the standing centre — and its only remembered home
  // is the editor's per-video draft snapshot, which restores it
  // through restoreEdit like every other edit. An untouched project
  // builds the identical cover.
  const [coverOffsetSteps, setCoverOffsetSteps] = useState(0);
  const [ctaVariants, setCtaVariants] = useState(() => prefVariants(overlayScope, "ctaVariants", CTA_COPY_VARIANTS));
  const [activeCtaVariant, setActiveCtaVariant] = useState(0);
  const [customLookPresets, setCustomLookPresets] = useState(() => prefLookPresets(overlayScope));
  const [newLookName, setNewLookName] = useState("");
  const [reviewedLookKey, setReviewedLookKey] = useState(null);
  const [savedLookNotice, setSavedLookNotice] = useState(null);
  // Approval belongs to this clip and this exact reusable styling, not to
  // whichever choices happen to be selected after the next edit.
  const lookReviewKey = JSON.stringify([
    videoUrl, captionFont, ctaFont, captionAnim, ctaAnim,
    captionScale, ctaScale, overlayAccent, overlayFontColor, textStyle,
  ]);
  const canReviewLook = !!videoUrl && Number.isFinite(clipDuration) && clipDuration > 0 && !recording;
  const lookReviewed = reviewedLookKey === lookReviewKey;
  const canSaveLook = canReviewLook && lookReviewed && !!newLookName.trim();

  // Persist taste on change, per app with a global fallback. Convenience
  // only: private mode or quota failures must never break the editor.
  useEffect(() => {
    try {
      const all = readOverlayPrefs();
      const prefs = {
        overlayAccent,
        overlayFontColor,
        captionFont,
        ctaFont,
        captionAnim,
        ctaAnim,
        captionScale,
        ctaScale,
        textStyle,
        coverFont,
        coverAccent,
        coverFontColor,
        coverScale,
        ctaVariants,
        lookPresets: customLookPresets,
      };
      const next = {
        ...all,
        global: { ...(all.global || {}), ...prefs },
        byProfile: { ...(all.byProfile || {}), [overlayScope]: { ...((all.byProfile || {})[overlayScope] || {}), ...prefs } },
      };
      // The cover position steps are per-video state, never taste
      // (see their declaration): a value an older build leaked into
      // this store is dropped from the buckets this write owns, so
      // it cannot seed another video. Other profiles' buckets are
      // not this session's to rewrite; a value left there is inert
      // now that nothing reads the field from prefs.
      delete next.global.coverOffsetSteps;
      if (next.byProfile[overlayScope]) delete next.byProfile[overlayScope].coverOffsetSteps;
      window.localStorage.setItem(OVERLAY_PREFS_KEY, JSON.stringify(next));
    } catch {
      // Nothing to do: persistence is a convenience, not the feature.
    }
  }, [overlayAccent, overlayFontColor, captionFont, ctaFont, captionAnim, ctaAnim, captionScale, ctaScale, textStyle, coverFont, coverAccent, coverFontColor, coverScale, ctaVariants, customLookPresets, overlayScope]);

  const surpriseCtaVariant = () => {
    if (ctaVariants.length === 0) return;
    let next = activeCtaVariant;
    if (ctaVariants.length > 1) {
      do {
        next = Math.floor(Math.random() * ctaVariants.length);
      } while (next === activeCtaVariant);
    }
    setActiveCtaVariant(next);
    onCtaHeadline(ctaVariants[next] ?? "");
  };

  const updateCtaHeadline = (val) => {
    onCtaHeadline(val);
    setCtaVariants((prev) => prev.map((v, i) => (i === activeCtaVariant ? val : v)));
  };

  const allLookPresets = [...BUILTIN_LOOK_PRESETS, ...customLookPresets];

  const isLookPresetActive = (look) =>
    captionFont === look.captionFont &&
    ctaFont === look.ctaFont &&
    captionAnim === look.captionAnim &&
    ctaAnim === look.ctaAnim &&
    Math.abs(captionScale - look.captionScale) < 1e-6 &&
    Math.abs(ctaScale - look.ctaScale) < 1e-6 &&
    textStyle === (look.textStyle || "signature") &&
    overlayAccent.toLowerCase() === String(look.overlayAccent || "").toLowerCase() &&
    // A look saved before the font colour pick existed carries no
    // field: it stands for the unset pick, so it reads active only
    // while the letters stand unset too.
    overlayFontColor.toLowerCase() === String(look.overlayFontColor || "").toLowerCase();

  const applyLookPreset = (look) => {
    if (!look) return;
    setCaptionFont(look.captionFont);
    setCtaFont(look.ctaFont);
    setCaptionAnim(look.captionAnim);
    setCtaAnim(look.ctaAnim);
    setCaptionScale(look.captionScale);
    setCtaScale(look.ctaScale);
    setOverlayAccent(look.overlayAccent);
    // The look's font colour rides with its accent; a look with no
    // field stored restores the unset pick, never a leftover.
    setOverlayFontColor(look.overlayFontColor || "");
    setTextStyle(look.textStyle || "signature");
  };

  const handleSaveLookPreset = () => {
    const trimmed = newLookName.trim();
    if (!canSaveLook) return;
    const slug = trimmed.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || `look-${Date.now()}`;
    const entry = {
      id: `custom-${slug}`,
      name: trimmed,
      builtin: false,
      captionFont,
      ctaFont,
      captionAnim,
      ctaAnim,
      captionScale,
      ctaScale,
      overlayAccent,
      overlayFontColor,
      textStyle,
    };
    setCustomLookPresets((prev) => {
      const filtered = prev.filter((p) => p.name.toLowerCase() !== trimmed.toLowerCase());
      return [...filtered, entry];
    });
    setNewLookName("");
    setReviewedLookKey(null);
    setSavedLookNotice({ name: trimmed, key: lookReviewKey });
  };

  const handleDeleteLookPreset = (id) => {
    setCustomLookPresets((prev) => prev.filter((p) => p.id !== id));
  };

  return {
    overlayAccent, setOverlayAccent,
    overlayFontColor, setOverlayFontColor,
    captionFont, setCaptionFont,
    ctaFont, setCtaFont,
    captionAnim, setCaptionAnim,
    ctaAnim, setCtaAnim,
    captionScale, setCaptionScale,
    ctaScale, setCtaScale,
    textStyle, setTextStyle,
    coverFont, setCoverFont,
    coverAccent, setCoverAccent,
    coverFontColor, setCoverFontColor,
    coverScale, setCoverScale,
    coverOffsetSteps, setCoverOffsetSteps,
    ctaVariants, setCtaVariants, activeCtaVariant, setActiveCtaVariant,
    updateCtaHeadline, surpriseCtaVariant,
    customLookPresets,
    allLookPresets,
    newLookName, setNewLookName,
    reviewedLookKey, setReviewedLookKey,
    savedLookNotice,
    lookReviewKey, canReviewLook, lookReviewed, canSaveLook,
    isLookPresetActive, applyLookPreset,
    handleSaveLookPreset, handleDeleteLookPreset,
  };
}
