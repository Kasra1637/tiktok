import { getHookLines, paintsEndCard, paintsHookStory } from "./overlays";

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
    expect(getHookLines(1080, "Trying to sleep, thoughts racing", undefined, 2)).toEqual([
      "TRYING",
      "TO",
      "SLEEP,",
      "THOUGHTS",
      "RACING",
    ]);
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
