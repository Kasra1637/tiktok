import { ACCENT_SWATCHES } from "./constants";
import { coverAccentContrastIssue, drawHookOverlay, getHookBounds, getHookLines, paintsEndCard, paintsHookStory } from "./overlays";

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
