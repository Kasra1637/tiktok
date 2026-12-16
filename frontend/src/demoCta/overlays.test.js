import { ACCENT_SWATCHES } from "./constants";
import { coverAccentContrastIssue, drawEndCard, drawHookOverlay, getHookBounds, getHookLines, paintsEndCard, paintsHookStory, textStylePaint } from "./overlays";

describe("end-card placement", () => {
  test("without a second clip the base is the whole timeline, so it keeps the card", () => {
    expect(paintsEndCard({ segment: 0, hasSecondClip: false })).toBe(true);
  });

  test("with a second clip the base never paints the card — it would flash mid-video", () => {
    expect(paintsEndCard({ segment: 0, hasSecondClip: true })).toBe(false);
  });

  test("with a second clip the appended segment closes the timeline with the card", () => {
    expect(paintsEndCard({ segment: 1, hasSecondClip: true })).toBe(true);
  });
});

describe("hook line wrap (the live cover overlay's lines)", () => {
  test("blank text paints nothing, so it wraps to no lines", () => {
    expect(getHookLines(1080, "")).toEqual([]);
    expect(getHookLines(1080, "   ")).toEqual([]);
    expect(getHookLines(1080, null)).toEqual([]);
  });

  test("the lines are the painter's uppercase wrap at the cover's own width", () => {
    // jsdom has no OffscreenCanvas, so this reads the estimator the
    // bounds check also falls back to: at 1080 wide and scale 1 the
    // font is 117px and the wrap width is 80% of the frame.
    expect(getHookLines(1080, "Trying to sleep, thoughts racing")).toEqual([
      "TRYING TO",
      "SLEEP,",
      "THOUGHTS",
      "RACING",
    ]);
  });

  test("a short line at a wide frame stays on one line", () => {
    expect(getHookLines(4000, "Hello world")).toEqual(["HELLO WORLD"]);
  });

  test("a bigger scale wraps sooner — the size pick moves the wrap", () => {
    // At scale 2 the estimator's font is 233px (a 130px
    // character), so THOUGHTS alone measures 1044px against the
    // 864px wrap width: the word is over-wide at this size pick
    // and breaks inside the wrap (Bundle E, finding 15) — the
    // old expectation stood it whole at a width the measure
    // itself calls too wide, which is the overflow the finding
    // names. Every other word wraps exactly as before.
    expect(getHookLines(1080, "Trying to sleep, thoughts racing", undefined, 2)).toEqual([
      "TRYING",
      "TO",
      "SLEEP,",
      "THOUGH",
      "TS",
      "RACING",
    ]);
  });
});

// One measurement truth (Bundle E, audit finding 15): the
// painter and the bounds used to disagree about a word wider
// than the wrap width — the painter measured it uncapped and
// painted its pill off both frame edges, while the bounds
// capped their width at the wrap width and reported that the
// block fits. The word is now broken inside the shared wrap, so
// every line the painter paints is a line the bounds measured.
describe("an over-wide word (Bundle E, finding 15)", () => {
  const WORD = "ANTIDISESTABLISHMENTARIANISM"; // 28 chars, one word

  test("the wrap breaks it into lines that fit the measure, losing nothing", () => {
    const lines = getHookLines(1080, WORD);
    expect(lines.length).toBeGreaterThan(1);
    expect(lines.join("")).toBe(WORD);
    // jsdom reads the estimator: at 1080 the font is 117px, the
    // estimator's character is 0.56 of that, the wrap width 864.
    lines.forEach((line) => {
      expect(line.length * 117 * 0.56).toBeLessThanOrEqual(864);
    });
  });

  test("the bounds agree with the lines: the block they report is the block that paints", () => {
    const bounds = getHookBounds(1080, 1920, WORD, 0, 0);
    const lines = getHookLines(1080, WORD);
    expect(bounds).not.toBeNull();
    // The widest line, in the estimator's own arithmetic, fits
    // inside the reported block once its padding is removed.
    const widest = Math.max(...lines.map((l) => l.length * 117 * 0.56));
    expect(widest).toBeLessThanOrEqual(bounds.w - 2 * (117 * 0.3) + 1e-6);
    // And the whole block stands inside the frame.
    expect(bounds.x).toBeGreaterThanOrEqual(0);
    expect(bounds.x + bounds.w).toBeLessThanOrEqual(1080);
    expect(bounds.h).toBeCloseTo(lines.length * 117 + 2 * (117 * 0.04), 6);
  });

  test("the painter keeps an over-wide word inside the frame", () => {
    const fills = [];
    const moveTos = [];
    const ctx = {
      save() {}, restore() {}, translate() {}, scale() {},
      beginPath() {}, closePath() {}, fill() {}, stroke() {},
      moveTo(x) { moveTos.push(x); },
      lineTo() {}, quadraticCurveTo() {},
      measureText: (s) => ({ width: String(s).length * 10 }),
      fillText: (s) => { fills.push(String(s)); },
    };
    // 200 characters at the fake measure's 10px: a 2000px line
    // on an 864px wrap width — the pill's left edge stood at
    // -495 before the fix.
    drawHookOverlay(ctx, 1080, 1920, 2, {
      text: "A".repeat(200),
      duration: 10,
      accent: "#c8ff2e",
    });
    expect(fills.length).toBeGreaterThan(1);
    fills.forEach((line) => {
      expect(line.length * 10).toBeLessThanOrEqual(864);
    });
    expect(fills.join("")).toBe("A".repeat(200));
    moveTos.forEach((x) => {
      expect(x).toBeGreaterThanOrEqual(0);
    });
  });

  test("the line cap holds the cover block to the count it was given", () => {
    const text = Array.from({ length: 200 }, () => "aaaa").join(" ");
    const capped = getHookBounds(1080, 1920, text, 0, 0, undefined, 1, 8);
    const uncapped = getHookBounds(1080, 1920, text, 0, 0);
    expect(uncapped.h).toBeGreaterThan(8 * 117);
    expect(capped.h).toBeCloseTo(8 * 117 + 2 * (117 * 0.04), 6);
    // The painter paints the same capped count.
    const fills = [];
    const ctx = {
      save() {}, restore() {}, translate() {}, scale() {},
      beginPath() {}, closePath() {}, fill() {}, stroke() {},
      moveTo() {}, lineTo() {}, quadraticCurveTo() {},
      measureText: (s) => ({ width: String(s).length * 10 }),
      fillText: (s) => { fills.push(String(s)); },
    };
    drawHookOverlay(ctx, 1080, 1920, 2, {
      text,
      duration: 10,
      accent: "#c8ff2e",
      maxLines: 8,
    });
    expect(fills).toHaveLength(8);
  });
});

// The near-black accent guard (Bundle E, audit finding 20):
// #17181c seats near-black words on a near-black pill in the
// signature style, and near-black words on itself as the pill
// in the highlight style — unreadable either way. The guard
// flags exactly those two pairings; every other accent in
// every style reads clean, and glow (no pill) never warns.
describe("the cover accent contrast guard (Bundle E, finding 20)", () => {
  test("the near-black accent warns in both pill styles and no other pairing warns", () => {
    for (const accent of ACCENT_SWATCHES) {
      for (const style of ["signature", "highlight", "glow"]) {
        const issue = coverAccentContrastIssue(accent, style);
        if (accent === "#17181c" && style !== "glow") {
          expect(issue).toMatch(/too dark/);
        } else {
          expect(issue).toBeNull();
        }
      }
    }
  });

  test("an unlisted bright accent reads clean, and a missing accent never warns", () => {
    expect(coverAccentContrastIssue("#00e5ff", "signature")).toBeNull();
    expect(coverAccentContrastIssue("#00e5ff", "highlight")).toBeNull();
    expect(coverAccentContrastIssue("", "signature")).toBeNull();
    expect(coverAccentContrastIssue(undefined, "highlight")).toBeNull();
  });
});

// The letters' own colour (Kasra's order, Dec 15 2026): a pick
// beside the accent that paints the glyphs only. The recipe takes
// it over for the text — and for the glow halo, the text's own
// colour worn as light — while the pill, the underline and the
// end card's handle chip stay the accent's. Unset ("" or omitted)
// the recipe and both painters produce exactly today's fills.
describe("the font colour (Dec 15 2026)", () => {
  const ACCENT = "#c8ff2e";
  const FONT = "#ff4d8d";

  test("a picked font colour paints the glyphs in all three styles", () => {
    expect(textStylePaint("signature", ACCENT, ACCENT, FONT).text).toBe(FONT);
    expect(textStylePaint("highlight", ACCENT, ACCENT, FONT).text).toBe(FONT);
    const glow = textStylePaint("glow", ACCENT, ACCENT, FONT);
    expect(glow.text).toBe(FONT);
    expect(glow.glow).toBe(FONT);
  });

  test("the pill and the underline stay the accent's under a font colour", () => {
    const signature = textStylePaint("signature", ACCENT, ACCENT, FONT);
    expect(signature.pill).toBe("rgba(9,9,12,0.86)");
    expect(signature.underline).toBe(true);
    expect(textStylePaint("highlight", ACCENT, ACCENT, FONT).pill).toBe(ACCENT);
  });

  test("unset, the recipe is today's exactly, in every style", () => {
    for (const style of ["signature", "highlight", "glow"]) {
      expect(textStylePaint(style, ACCENT, ACCENT, "")).toEqual(textStylePaint(style, ACCENT, ACCENT));
      expect(textStylePaint(style, ACCENT, "#ffffff", "")).toEqual(textStylePaint(style, ACCENT, "#ffffff"));
    }
    expect(textStylePaint("signature", ACCENT, ACCENT)).toEqual({
      pill: "rgba(9,9,12,0.86)", text: ACCENT, stroke: null, strokeEm: 0, glow: null, shadow: 0.28, underline: true,
    });
    expect(textStylePaint("highlight", ACCENT, ACCENT).text).toBe("#0b0b0e");
    expect(textStylePaint("glow", ACCENT, ACCENT)).toEqual({
      pill: null, text: ACCENT, stroke: null, strokeEm: 0, glow: ACCENT, shadow: 0.9, underline: false,
    });
  });

  // A recording context in the over-wide tests' pattern, extended
  // to remember the fillStyle standing at each fill and fillText.
  const recordingCtx = (records) => {
    const ctx = {
      save() {}, restore() {}, translate() {}, scale() {},
      beginPath() {}, closePath() {}, stroke() {},
      moveTo() {}, lineTo() {}, quadraticCurveTo() {},
      measureText: (s) => ({ width: String(s).length * 10 }),
      fill() { records.fills.push(ctx.fillStyle); },
      fillText(s) { records.texts.push({ text: String(s), fill: ctx.fillStyle }); },
    };
    return ctx;
  };

  test("the hook painter fills its letters in the font colour and its underline in the accent", () => {
    const records = { fills: [], texts: [] };
    drawHookOverlay(recordingCtx(records), 1080, 1920, 2, {
      text: "Trying to sleep",
      duration: 10,
      accent: ACCENT,
      fontColor: FONT,
    });
    expect(records.texts.length).toBeGreaterThan(0);
    records.texts.forEach(({ fill }) => expect(fill).toBe(FONT));
    expect(records.fills).toContain(ACCENT);
  });

  test("the end card painter fills its headline in the font colour and its handle chip in the accent", () => {
    const records = { fills: [], texts: [] };
    drawEndCard(recordingCtx(records), 1080, 1920, 1, {
      headline: "Try it free",
      handle: "@yourhandle",
      duration: 2,
      accent: ACCENT,
      fontColor: FONT,
    });
    const headline = records.texts.filter(({ text }) => text.includes("TRY"));
    expect(headline.length).toBeGreaterThan(0);
    headline.forEach(({ fill }) => expect(fill).toBe(FONT));
    // The chip is a CTA button, not a text treatment: its fill
    // stays the accent and the handle's own words stay near-black.
    expect(records.fills).toContain(ACCENT);
    const handle = records.texts.filter(({ text }) => text.includes("@YOURHANDLE"));
    expect(handle).toHaveLength(1);
    expect(handle[0].fill).toBe("#0a0a0c");
  });

  test("the contrast guard reads the font colour the words will wear, and names it", () => {
    // Near-black letters on the signature pill warn in the font
    // colour's name, whatever the accent.
    expect(coverAccentContrastIssue(ACCENT, "signature", "#17181c")).toMatch(/font colour is too dark/);
    // A readable font colour rescues the near-black accent's pairing.
    expect(coverAccentContrastIssue("#17181c", "signature", "#ffffff")).toBeNull();
    // No font colour picked: the guard reads and names the accent,
    // exactly as before.
    expect(coverAccentContrastIssue("#17181c", "signature", "")).toMatch(/accent is too dark/);
    expect(coverAccentContrastIssue("#17181c", "signature")).toMatch(/accent is too dark/);
  });
});

describe("hook/story mirroring", () => {
  test("the base always opens with hook and story", () => {
    expect(paintsHookStory({ segment: 0, hasSecondClip: true, mirrorOverlays: false })).toBe(true);
    expect(paintsHookStory({ segment: 0, hasSecondClip: false, mirrorOverlays: false })).toBe(true);
  });

  test("the second clip only repeats them under the both-clips toggle", () => {
    expect(paintsHookStory({ segment: 1, hasSecondClip: true, mirrorOverlays: false })).toBe(false);
    expect(paintsHookStory({ segment: 1, hasSecondClip: true, mirrorOverlays: true })).toBe(true);
  });
});
