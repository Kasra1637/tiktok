/**
 * Native Product Demo + CTA canvas overlays.
 *
 * Ported faithfully from the standalone app: opening hook punch-in and closing
 * lead-gen end card, both laid out inside TikTok's safe area (right icon rail
 * plus bottom caption strip), with vertical-only repositioning via offsets
 * (canvas drag locks to Y; steppers nudge it).
 * Drawing, drag bounds and safe-area checks use the same normalized offsets:
 * X scales with canvas width, Y with canvas height.
 */

export const SAFE_X = 0.09;
export const SAFE_RIGHT = 0.22;
export const SAFE_BOTTOM = 0.24;
export const SAFE_TOP = 0.07;
export const MIN_LEGIBLE_SCALE = 0.8;

export const HOOK_FONT = '"Anton", "Arial Black", sans-serif';

function clamp01(t) {
  return t < 0 ? 0 : t > 1 ? 1 : t;
}

/**
 * One entrance style as a pure function of overlay-local video time.
 *
 * `style` names one of OVERLAY_ANIMS; `time` counts from the overlay's first
 * visible frame and `duration` is its whole on-screen window, so the same
 * call with the same frame renders the same pixels in preview and in the
 * captured export. Wall-clock (`performance.now`, `Date.now`) must never
 * reach here — that is what would make the file differ from the preview.
 *
 * Returns motion in caller-scaled units: dxEm/dyEm multiply the overlay's own
 * font size, rise01 multiplies ch*0.05 (the end card's historical lift), and
 * reveal01/underline01 are 0..1 progress values. `punch` and `rise`
 * reproduce the two behaviours that shipped before this table existed,
 * formula for formula, so the defaults change nothing already made.
 */
export function overlayIntro(style, time, duration, inDur = 0.32, outDur = 0.28) {
  const s = String(style || "punch");
  const inT = clamp01(time / Math.max(0.01, inDur));
  const eased = easeOutCubic(inT);
  const outStart = Math.max(0.1, duration - outDur);
  const outT = time > outStart ? clamp01((time - outStart) / Math.max(0.01, outDur)) : 0;
  const fadeOut = 1 - outT;
  // The underline rides under globalAlpha, which already carries the out
  // fade — multiplying it here too would fade it twice as fast.
  const underline = Math.min(1, easeOutCubic(Math.min(1, time / 0.6)));
  const base = { alpha: 1, scale: 1, dxEm: 0, dyEm: 0, rise01: 0, reveal01: 1, underline, glow01: 0, wobble: 0 };

  switch (s) {
    case "fade":
      return { ...base, alpha: eased * fadeOut };
    case "rise":
      return { ...base, alpha: eased * fadeOut, rise01: 1 - eased };
    case "slide":
      return { ...base, alpha: Math.min(1, inT * 1.6) * fadeOut, dxEm: (1 - eased) * 2.5 };
    case "pop": {
      const p = 0.6 + 0.4 * easeOutBack(inT);
      return { ...base, alpha: Math.min(1, inT * 1.5) * fadeOut, scale: p - outT * 0.06 };
    }
    case "typewriter":
      return { ...base, alpha: fadeOut, reveal01: clamp01(time / Math.max(0.3, duration * 0.7)) };
    case "glow":
      return { ...base, alpha: Math.min(1, inT * 1.3) * fadeOut, glow01: (1 - eased) * fadeOut };
    case "underline":
      return { ...base, alpha: Math.min(1, inT * 2) * fadeOut, underline: easeOutCubic(clamp01(time / Math.max(0.3, duration * 0.8))) };
    case "drop": {
      const e = easeOutBack(inT);
      return { ...base, alpha: Math.min(1, inT * 1.5) * fadeOut, dyEm: (e - 1) * 1.5 };
    }
    case "steady":
      return { ...base, alpha: fadeOut };
    // Eye-catching entrances. Shared channels only (alpha, dxEm, dyEm,
    // rise01, reveal01, glow01) so the hook and the end card render them
    // identically — both painters read exactly these. Flicker and glitch
    // quantize overlay-local time instead of reading randomness, keeping the
    // pure-function-of-video-time contract the export depends on.
    case "whip":
      return { ...base, alpha: Math.min(1, inT * 2) * fadeOut, dxEm: (1 - easeOutBack(inT)) * 3 };
    case "backslide":
      return { ...base, alpha: eased * fadeOut, dxEm: -(1 - eased) * 2.5 };
    case "slam": {
      const flash = Math.max(0, 1 - time / 0.5);
      return { ...base, alpha: Math.min(1, 0.35 + inT * 1.3) * fadeOut, glow01: flash * fadeOut };
    }
    case "bounce":
      return { ...base, alpha: eased * fadeOut, dyEm: (1 - eased) * -1.4 + Math.sin(inT * Math.PI * 3) * (1 - inT) * 0.35 };
    case "flicker": {
      const step = Math.floor(time / 0.06);
      const level = step >= 6 ? 1 : [0.05, 0.65, 0.12, 0.85, 0.4, 1][step];
      return { ...base, alpha: level * fadeOut };
    }
    case "glitch": {
      const g = Math.floor(time / 0.05);
      const jitter = (Math.sin(g * 91.7) * 0.6 + Math.sin(g * 47.3 + 1.3) * 0.4) * Math.max(0, 1 - time / 0.5);
      return { ...base, alpha: Math.min(1, inT * 2) * fadeOut, dxEm: jitter * 0.6 };
    }
    case "spotlight":
      return { ...base, alpha: Math.min(1, inT * 1.2) * fadeOut, glow01: Math.max(0, 1.4 - time / 0.7) * fadeOut };
    case "wipe":
      return { ...base, alpha: fadeOut, dxEm: (1 - eased) * 0.8, reveal01: clamp01(time / Math.max(0.15, duration * 0.35)) };
    case "sway":
      return { ...base, alpha: eased * fadeOut, dxEm: Math.sin(inT * Math.PI * 2) * (1 - inT) * 1.2 };
    case "thud": {
      const impact = Math.max(0, 1 - Math.abs(time - inDur) / 0.3);
      return { ...base, alpha: Math.min(1, inT * 2.2) * fadeOut, dyEm: (1 - easeOutBack(inT)) * -2, glow01: impact * fadeOut };
    }
    case "punch":
    default: {
      const scale = 1.24 - 0.24 * easeOutBack(inT) - outT * 0.06;
      const alpha = Math.min(1, inT * 1.4) * (1 - outT);
      const wobble = inT >= 1 ? Math.sin((time - 0.32) * 9) * 0.004 * Math.max(0, 1 - (time - 0.32) * 1.6) : 0;
      return { ...base, alpha, scale, wobble };
    }
  }
}

/**
 * Progressive character reveal for the typewriter style. Walks wrapped lines
 * in order so word wrapping never changes mid-reveal: later lines simply have
 * nothing visible yet.
 */
export function revealLines(lines, reveal01) {
  if (reveal01 >= 1) return lines;
  const total = lines.reduce((n, ln) => n + ln.length, 0);
  if (total <= 0) return lines;
  let visible = Math.floor(reveal01 * total);
  return lines.map((ln) => {
    if (visible <= 0) return "";
    const take = Math.min(ln.length, visible);
    visible -= take;
    return ln.slice(0, take);
  });
}

function easeOutBack(t) {
  const c = 1.9;
  const p = t - 1;
  return 1 + (c + 1) * p * p * p + c * p * p;
}

function easeOutCubic(t) {
  return 1 - Math.pow(1 - t, 3);
}

/**
 * Break one word into the widest chunks that fit the measure.
 * A word that fits stands whole, so ordinary text wraps exactly
 * as it always has; only a word wider than the measure itself
 * is broken, and nothing of it is lost — the chunks rejoin to
 * the word exactly.
 */
function breakWordToFit(measure, word, maxWidth) {
  if (measure(word) <= maxWidth) return [word];
  const chunks = [];
  let rest = word;
  while (rest && measure(rest) > maxWidth) {
    let fit = 1;
    let lo = 1;
    let hi = rest.length;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (measure(rest.slice(0, mid)) <= maxWidth) {
        fit = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    chunks.push(rest.slice(0, fit));
    rest = rest.slice(fit);
  }
  if (rest) chunks.push(rest);
  return chunks;
}

function wrap(ctx, text, maxWidth, maxLines = 0) {
  const measure = (s) => ctx.measureText(s).width;
  const words = String(text || "").split(/\s+/).filter(Boolean);
  const lines = [];
  let line = "";
  // One measurement truth (Bundle E, audit finding 15): a word
  // wider than the measure used to stand as its own line anyway
  // — the painter measured it uncapped and painted its pill off
  // both frame edges, while the bounds capped their width at
  // the wrap width and reported that the block fits. The word
  // is broken inside the wrap now, so every line the painter
  // paints is a line the bounds measured, at a width both
  // agree on.
  const startLine = (word) => {
    const chunks = breakWordToFit(measure, word, maxWidth);
    for (let i = 0; i < chunks.length - 1; i += 1) lines.push(chunks[i]);
    return chunks[chunks.length - 1] || "";
  };
  for (const word of words) {
    const next = line ? `${line} ${word}` : word;
    if (measure(next) > maxWidth && line) {
      lines.push(line);
      line = startLine(word);
    } else if (!line) {
      line = startLine(word);
    } else {
      line = next;
    }
  }
  if (line) lines.push(line);
  // The line cap (the cover's seat passes it): the block the
  // painter paints and the block the bounds report are the
  // first maxLines lines — the words past the cap stand in
  // neither, and the shown cover still is the download, so the
  // founder sees the capped block before taking it.
  if (maxLines > 0 && lines.length > maxLines) return lines.slice(0, maxLines);
  return lines;
}

/**
 * Paint recipe for one TEXT_STYLES id. `signatureText` is the text color of
 * the default style only: the hook renders its headline in the accent, the
 * end card in white, and every other style is identical on both. Unknown
 * ids fall back to signature, the same rule overlayIntro uses for entrances.
 *
 * pill: fill for the backing pill, or null for none. stroke: outline color
 * drawn under the fill, with width strokeEm in font-size units. glow:
 * shadow color for the glow style (shadow stays black otherwise). shadow:
 * base shadow blur in font-size units; the motion's glow01 lifts it.
 * underline: draw the accent bar under the hook's last line.
 */
function relativeLuminance(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ""));
  if (!m) return null;
  const n = parseInt(m[1], 16);
  const channel = (v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  };
  return 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
}

function contrastRatio(hexA, hexB) {
  const la = relativeLuminance(hexA);
  const lb = relativeLuminance(hexB);
  if (la === null || lb === null) return null;
  const hi = Math.max(la, lb);
  const lo = Math.min(la, lb);
  return (hi + 0.05) / (lo + 0.05);
}

/**
 * The cover accent's readability guard (Bundle E, audit finding
 * 20): the near-black swatch reads as no colour at all in the
 * styles that seat the words on a pill — near-black words on
 * the signature style's near-black pill, and the highlight
 * style's near-black words on the near-black pill the accent
 * itself becomes. Returns the warning note for a pairing whose
 * words cannot be read, null for every pairing that can. The
 * check reads the painter's own recipe (textStylePaint with
 * the cover's call, accent as its own signature text), so it
 * can never drift from what paints. The signature pill is
 * translucent; it is read as its own colour, the darkest
 * ground the pairing can sit on. Glow seats no pill — the
 * words ride the frame itself — so it never warns here. The
 * guard only ever flags: the pick is never blocked or changed.
 */
export function coverAccentContrastIssue(accent, textStyle, fontColor = "") {
  const paint = textStylePaint(textStyle, accent, accent, fontColor);
  if (!paint.pill) return null;
  const pillHex = paint.pill.startsWith("#") ? paint.pill : "#09090c";
  const ratio = contrastRatio(paint.text, pillHex);
  if (ratio === null || ratio >= 2) return null;
  // The words are read in whichever colour paints them: with a
  // font colour picked, it is the colour the warning names.
  return fontColor
    ? "This font colour is too dark for this style — the cover words would be hard to read."
    : "This accent is too dark for this style — the cover words would be hard to read.";
}

/**
 * The one recipe every overlay painter reads. `fontColor` is the
 * letters' own colour (Kasra's order, Dec 15 2026): when it stands
 * picked (non-empty) it overrides only the recipe's text colour —
 * and the glow style's halo, which is the text's own colour worn
 * as light — while the pill, the underline and every other seat
 * stay the accent's. Empty is unset: the recipe returns exactly
 * what it returned before the pick existed.
 */
export function textStylePaint(style, accent, signatureText, fontColor = "") {
  const picked = fontColor ? String(fontColor) : "";
  switch (String(style || "signature")) {
    case "highlight":
      return { pill: accent, text: picked || "#0b0b0e", stroke: null, strokeEm: 0, glow: null, shadow: 0, underline: false };
    case "glow":
      return { pill: null, text: picked || accent, stroke: null, strokeEm: 0, glow: picked || accent, shadow: 0.9, underline: false };
    case "signature":
    default:
      return { pill: "rgba(9,9,12,0.86)", text: picked || signatureText, stroke: null, strokeEm: 0, glow: null, shadow: 0.28, underline: true };
  }
}

function pill(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

/**
 * Punch-in hook, on screen from frame 0. Scale overshoots then settles, then fades out.
 *
 * `font` is a canvas font stack from OVERLAY_FONTS, `anim` names an
 * OVERLAY_ANIMS style, and `scale` multiplies the cw-derived size. Defaults
 * reproduce the long-standing look exactly (see overlayIntro), except the
 * text itself paints in `accent`: the swatch recolors the whole text line
 * (text plus underline), not just the underline, so the line is never stuck
 * on one color. The pill behind the text stays dark.
 */
export function drawHookOverlay(ctx, cw, ch, time, { text, duration, accent, fontColor = "", offsetX = 0, offsetY = 0, font = HOOK_FONT, anim = "punch", scale = 1, textStyle = "signature", maxLines = 0 }) {
  if (!String(text || "").trim() || time > duration) return;

  const m = overlayIntro(anim, time, duration, 0.32, 0.28);

  const maxWidth = cw * (1 - SAFE_X * 2 - 0.02);
  const fontSize = Math.round(cw * 0.108 * scale);
  ctx.save();
  ctx.font = `${fontSize}px ${font}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";

  // Layout from the full wrap so later lines do not shift the block as a
  // typewriter reveal fills in; only revealed text is painted, in place.
  const fullLines = wrap(ctx, String(text).toUpperCase(), maxWidth, maxLines);
  const shown = revealLines(fullLines, m.reveal01);
  const lineH = fontSize * 1.0;
  const padX = fontSize * 0.3;
  const padY = fontSize * 0.04;
  const blockH = fullLines.length * lineH;
  const top = ch * 0.13 + offsetY * ch;

  ctx.globalAlpha = m.alpha;
  ctx.translate(cw / 2 + offsetX * cw + m.dxEm * fontSize, top + blockH / 2 + m.dyEm * fontSize);
  ctx.scale(m.scale + m.wobble, m.scale + m.wobble);
  ctx.translate(-(cw / 2 + offsetX * cw), -(top + blockH / 2));

  // One shared text treatment for hook, story and end card: signature is
  // the long-standing look (dark pill, accent text, underline bar on the
  // last line). The hook's headline takes the accent, not fixed white —
  // picking a swatch recolors the words themselves, the only way to get
  // the line in anything but one color. A picked font colour takes the
  // words over from the accent; the underline below stays the accent's.
  const paint = textStylePaint(textStyle, accent, accent, fontColor);

  fullLines.forEach((ln, i) => {
    const line = shown[i];
    if (!line) return;
    const cy = top + i * lineH + lineH / 2;
    const tw = ctx.measureText(line).width;
    const bx = cw / 2 - tw / 2 - padX;
    const by = cy - lineH / 2 - padY + lineH * 0.06;
    const bw = tw + padX * 2;
    const bh = lineH + padY * 2 - lineH * 0.12;

    if (paint.pill) {
      ctx.save();
      ctx.shadowColor = "rgba(0,0,0,0.45)";
      ctx.shadowBlur = fontSize * (0.28 + m.glow01 * 0.9);
      ctx.shadowOffsetY = fontSize * 0.06;
      ctx.fillStyle = paint.pill;
      pill(ctx, bx, by, bw, bh, bh * 0.24);
      ctx.fill();
      ctx.restore();
    }

    // Signature-only accent underline on the last line for a beat of motion.
    if (paint.underline && i === fullLines.length - 1) {
      ctx.fillStyle = accent;
      const uw = bw * m.underline;
      pill(ctx, bx, by + bh - fontSize * 0.09, uw, fontSize * 0.09, fontSize * 0.045);
      ctx.fill();
    }

    if (paint.stroke) {
      ctx.lineWidth = fontSize * paint.strokeEm;
      ctx.strokeStyle = paint.stroke;
      ctx.strokeText(line, cw / 2, cy);
    }
    // Pill-less styles carry their shadow on the glyphs so they stay
    // legible over footage; pill styles already shadowed the backing.
    if (!paint.pill) {
      ctx.save();
      ctx.shadowColor = paint.glow || "rgba(0,0,0,0.45)";
      ctx.shadowBlur = fontSize * (paint.shadow + m.glow01 * 0.9);
      ctx.fillStyle = paint.text;
      ctx.fillText(line, cw / 2, cy);
      ctx.restore();
    } else {
      ctx.fillStyle = paint.text;
      ctx.fillText(line, cw / 2, cy);
    }
  });

  ctx.restore();
}

/** Story reuses the hook painter, with motion local to its selected window. */
export function drawStoryOverlay(ctx, cw, ch, time, { start, end, ...style }) {
  if (time < start || time >= end || end <= start) return;
  drawHookOverlay(ctx, cw, ch, time - start, { ...style, duration: end - start });
}

/**
 * Segment ownership for the closing end card: it closes the timeline, so
 * with a second clip it paints on the appended segment's end and never on
 * the base — a card on the base would flash the CTA mid-video, ahead of
 * the second clip. Without a second clip the base is the whole timeline,
 * so it keeps the card.
 */
export function paintsEndCard({ segment, hasSecondClip }) {
  return segment === (hasSecondClip ? 1 : 0);
}

/**
 * Hook and story open the video on the base; the "overlays on both clips"
 * toggle mirrors them onto the appended segment too. The end card is not
 * part of this rule — see paintsEndCard above.
 */
export function paintsHookStory({ segment, mirrorOverlays }) {
  if (segment === 0) return true;
  return !!mirrorOverlays;
}

/**
 * Lead-gen end card: sits above TikTok's caption strip, clear of the icon rail,
 * with an arrow that pumps toward the bio link.
 *
 * Same font/anim/scale contract as the hook above. The default style here is
 * `rise` — the fade-plus-lift this card always had — and the arrow pump is
 * untouched: it is driven by elapsed video time, so it records exactly as it
 * previews. There is no out fade on this card by design; it persists to the
 * end of its window, and the caller guards the window itself.
 */
export function drawEndCard(ctx, cw, ch, timeLeft, { headline, handle, duration, accent, fontColor = "", offsetX = 0, offsetY = 0, font = HOOK_FONT, anim = "rise", scale = 1, textStyle = "signature" }) {
  if (timeLeft > duration || timeLeft < 0) return;
  const elapsed = duration - timeLeft;
  const m = overlayIntro(anim, elapsed, duration, 0.4, 0);

  const boxW = cw * (1 - SAFE_X - SAFE_RIGHT);
  const headFont = Math.round(cw * 0.082 * scale);
  const subFont = Math.round(cw * 0.046 * scale);

  ctx.save();
  ctx.globalAlpha = m.alpha;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";

  ctx.font = `${headFont}px ${font}`;
  const fullLines = wrap(ctx, String(headline || "").toUpperCase(), boxW - headFont * 0.6);
  const shown = revealLines(fullLines, m.reveal01);
  const lineH = headFont * 1.14;
  const handleText = String(handle || "").trim();
  const blockH = fullLines.length * lineH + (handleText ? subFont * 2.6 : 0);
  const x = cw * SAFE_X + offsetX * cw + m.dxEm * headFont;
  const bottom = ch * (1 - SAFE_BOTTOM) + offsetY * ch;
  const top = bottom - blockH + m.rise01 * ch * 0.05 + m.dyEm * headFont;

  // Same shared treatment as the hook; only the signature text color
  // differs (white here, accent there), so the default card is untouched.
  // The handle chip below is a CTA button, not a text treatment, and stays
  // exactly as it was in every style — a picked font colour takes the
  // headline's letters, never the chip.
  const paint = textStylePaint(textStyle, accent, "#ffffff", fontColor);
  fullLines.forEach((ln, i) => {
    const line = shown[i];
    if (!line) return;
    const cy = top + i * lineH + lineH / 2;
    const tw = ctx.measureText(line).width;
    if (paint.pill) {
      ctx.save();
      ctx.shadowColor = "rgba(0,0,0,0.5)";
      ctx.shadowBlur = headFont * (0.3 + m.glow01 * 0.9);
      ctx.fillStyle = paint.pill;
      pill(ctx, x - headFont * 0.24, cy - lineH * 0.46, tw + headFont * 0.48, lineH * 0.92, lineH * 0.22);
      ctx.fill();
      ctx.restore();
    }
    if (paint.stroke) {
      ctx.lineWidth = headFont * paint.strokeEm;
      ctx.strokeStyle = paint.stroke;
      ctx.strokeText(line, x, cy);
    }
    if (!paint.pill) {
      ctx.save();
      ctx.shadowColor = paint.glow || "rgba(0,0,0,0.5)";
      ctx.shadowBlur = headFont * (paint.shadow + m.glow01 * 0.9);
      ctx.fillStyle = paint.text;
      ctx.fillText(line, x, cy);
      ctx.restore();
    } else {
      ctx.fillStyle = paint.text;
      ctx.fillText(line, x, cy);
    }
  });

  // A blank optional handle means no chip, not placeholder text in the video.
  if (!handleText) {
    ctx.restore();
    return;
  }

  // Handle chip + pumping arrow pointing at the bio link.
  const chipY = top + fullLines.length * lineH + subFont * 0.9;
  ctx.font = `${subFont}px ${font}`;
  const hw = ctx.measureText(handleText.toUpperCase()).width;
  const chipH = subFont * 1.9;
  ctx.fillStyle = accent;
  pill(ctx, x, chipY - chipH / 2, hw + subFont * 2.6, chipH, chipH / 2);
  ctx.fill();
  ctx.fillStyle = "#0a0a0c";
  ctx.fillText(handleText.toUpperCase(), x + subFont * 0.8, chipY + subFont * 0.04);

  const pump = Math.sin(elapsed * 7) * subFont * 0.16;
  const ax = x + hw + subFont * 1.9 + pump;
  ctx.strokeStyle = "#0a0a0c";
  ctx.lineWidth = subFont * 0.16;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(ax - subFont * 0.34, chipY - subFont * 0.34);
  ctx.lineTo(ax + subFont * 0.1, chipY);
  ctx.lineTo(ax - subFont * 0.34, chipY + subFont * 0.34);
  ctx.stroke();

  ctx.restore();
}

function getMeasureCtx() {
  if (typeof OffscreenCanvas !== "undefined") {
    try {
      const c = new OffscreenCanvas(1, 1);
      const ctx = c.getContext("2d");
      if (ctx) return ctx;
    } catch {
      /* fallback below */
    }
  }
  return null;
}

function estimateLines(text, maxWidth, fontSize, maxLines = 0) {
  const words = String(text || "").split(/\s+/).filter(Boolean);
  if (!words.length) return { lines: [], maxLineWidth: 0 };
  const charW = fontSize * 0.56;
  const measure = (s) => s.length * charW;
  const lines = [];
  let line = "";
  // The estimator walks the wrap's own rule (Bundle E, finding
  // 15): an over-wide word breaks the same way, and the widest
  // line is reported as measured — never capped at the wrap
  // width, which is what let the bounds claim a block fits
  // while the painter painted it off the frame's edges.
  const startLine = (word) => {
    const chunks = breakWordToFit(measure, word, maxWidth);
    for (let i = 0; i < chunks.length - 1; i += 1) lines.push(chunks[i]);
    return chunks[chunks.length - 1] || "";
  };
  for (const word of words) {
    const next = line ? `${line} ${word}` : word;
    if (measure(next) > maxWidth && line) {
      lines.push(line);
      line = startLine(word);
    } else if (!line) {
      line = startLine(word);
    } else {
      line = next;
    }
  }
  if (line) lines.push(line);
  const capped = maxLines > 0 && lines.length > maxLines
    ? lines.slice(0, maxLines)
    : lines;
  const maxLineWidth = Math.max(...capped.map((l) => measure(l)));
  return { lines: capped, maxLineWidth };
}

/** Returns bounding box (in canvas coords) for the hook text overlay. */
export function getHookBounds(cw, ch, text, offsetX, offsetY, font = HOOK_FONT, scale = 1, maxLines = 0) {
  if (!String(text || "").trim()) return null;
  const fontSize = Math.round(cw * 0.108 * scale);
  const maxWidth = cw * (1 - SAFE_X * 2 - 0.02);
  const ctx = getMeasureCtx();
  let lines;
  let maxLineW;
  if (ctx) {
    ctx.font = `${fontSize}px ${font}`;
    lines = wrap(ctx, String(text).toUpperCase(), maxWidth, maxLines);
    // The width as measured, uncapped (Bundle E, finding 15):
    // the wrap breaks any word wider than the measure, so the
    // widest line is a width the painter will also read — the
    // cap that stood here reported the wrap width instead and
    // hid the painter's overflow from every bounds consumer.
    maxLineW = Math.max(...lines.map((l) => ctx.measureText(l).width));
  } else {
    const est = estimateLines(String(text).toUpperCase(), maxWidth, fontSize, maxLines);
    lines = est.lines;
    maxLineW = est.maxLineWidth;
  }
  const lineH = fontSize * 1.0;
  const padX = fontSize * 0.3;
  const padY = fontSize * 0.04;
  const blockH = lines.length * lineH;
  const blockW = maxLineW + padX * 2;
  const top = ch * 0.13 + offsetY * ch;
  const left = cw / 2 - blockW / 2 + offsetX * cw;
  return { x: left, y: top - padY, w: blockW, h: blockH + padY * 2 };
}

/**
 * Returns the wrapped lines drawHookOverlay paints for a hook text at
 * a canvas width — the same uppercase wrap, at the same max width,
 * measured the same way getHookBounds measures. The Export ready
 * card's live cover overlay renders these lines as DOM pills over
 * the finished video, so the preview's wrap is the cover build's
 * own wrap and the two can never drift apart.
 */
export function getHookLines(cw, text, font = HOOK_FONT, scale = 1, maxLines = 0) {
  if (!String(text || "").trim()) return [];
  const fontSize = Math.round(cw * 0.108 * scale);
  const maxWidth = cw * (1 - SAFE_X * 2 - 0.02);
  const ctx = getMeasureCtx();
  if (ctx) {
    ctx.font = `${fontSize}px ${font}`;
    return wrap(ctx, String(text).toUpperCase(), maxWidth, maxLines);
  }
  return estimateLines(String(text).toUpperCase(), maxWidth, fontSize, maxLines).lines;
}

/** Returns bounding box (in canvas coords) for the end card overlay. */
export function getEndCardBounds(cw, ch, headline, handle, offsetX, offsetY, font = HOOK_FONT, scale = 1) {
  if (!String(headline || "").trim()) return null;
  const headFont = Math.round(cw * 0.082 * scale);
  const subFont = Math.round(cw * 0.046 * scale);
  const boxW = cw * (1 - SAFE_X - SAFE_RIGHT);
  const ctx = getMeasureCtx();
  let lines;
  if (ctx) {
    ctx.font = `${headFont}px ${font}`;
    lines = wrap(ctx, String(headline).toUpperCase(), boxW - headFont * 0.6);
  } else {
    lines = estimateLines(String(headline).toUpperCase(), boxW - headFont * 0.6, headFont).lines;
  }
  const lineH = headFont * 1.14;
  const blockH = lines.length * lineH + (String(handle || "").trim() ? subFont * 2.6 : 0);
  const x = cw * SAFE_X + offsetX * cw;
  const bottom = ch * (1 - SAFE_BOTTOM) + offsetY * ch;
  const top = bottom - blockH;
  return { x, y: top, w: boxW, h: blockH };
}

/**
 * Checks whether an overlay bounding box collides with TikTok's UI rails
 * (right icon rail, bottom caption strip, left/top status margins) or drops
 * below legible mobile scale.
 */
export function checkOverlaySafety(bounds, cw, ch, scale = 1, kind = "hook", offsetX = 0, offsetY = 0) {
  if (!bounds || !cw || !ch) return { ok: true, issues: [], message: null };
  const issues = [];
  const label = kind === "cta" ? "End card" : "Hook text";

  if (scale < MIN_LEGIBLE_SCALE - 1e-6) {
    issues.push({
      code: "small_text",
      message: `${label} is below 80% size & may be hard to read on mobile.`,
    });
  }
  const rightLimit = kind === "hook" && Math.abs(offsetX) < 0.02
    ? cw * (1 - SAFE_X * 0.5) + 4
    : cw * (1 - SAFE_RIGHT) + 4;
  if (bounds.x + bounds.w > rightLimit) {
    issues.push({
      code: "right_rail",
      message: `${label} overlaps TikTok's right icon rail.`,
    });
  }
  if (bounds.y + bounds.h > ch * (1 - SAFE_BOTTOM) + 4) {
    issues.push({
      code: "bottom_caption",
      message: `${label} reaches into the bottom caption strip.`,
    });
  }
  const leftLimit = kind === "hook" && Math.abs(offsetX) < 0.02
    ? cw * SAFE_X * 0.5 - 4
    : cw * SAFE_X - 4;
  if (bounds.x < leftLimit) {
    issues.push({
      code: "left_edge",
      message: `${label} crosses the left safe margin.`,
    });
  }
  if (bounds.y < ch * SAFE_TOP - 4 || (offsetY < -0.06 && bounds.y < ch * 0.09)) {
    issues.push({
      code: "top_edge",
      message: `${label} reaches into the top status bar area.`,
    });
  }

  return {
    ok: issues.length === 0,
    issues,
    message: issues.map((i) => i.message).join(" "),
  };
}
