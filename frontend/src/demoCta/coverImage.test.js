import {
  COVER_HEIGHT,
  COVER_WIDTH,
  buildCoverFilename,
  coverCandidateTimes,
  coverOffsetYForCentre,
  frameSharpness,
} from "./coverImage";

// The finished text cover's pure arithmetic (Kasra's order, Nov 30
// 2026): where the candidate frames stand, how sharpness scores,
// what the download is named, and where the cover block centres.
// The canvas walk itself is pinned by the render smoke checks that
// click the button; these pin the numbers it walks by. (The same
// claims stand in scripts/check-frontend-logic.cjs, which the gate
// runs — this file is the Jest mirror kept beside the module.)

describe("coverCandidateTimes", () => {
  test("candidates start after the burned-in hook window and stay inside the clip", () => {
    const times = coverCandidateTimes({ duration: 20, hookWindowEnd: 2.25 });
    expect(times).toHaveLength(5);
    times.forEach((t, i) => {
      expect(t).toBeGreaterThan(2.25);
      expect(t).toBeLessThan(20);
      if (i > 0) expect(t).toBeGreaterThan(times[i - 1]);
    });
  });

  test("with no hook window the opening seconds are sampled", () => {
    const times = coverCandidateTimes({ duration: 12, hookWindowEnd: 0 });
    expect(times).toHaveLength(5);
    expect(times[0]).toBeGreaterThanOrEqual(0);
    expect(times[times.length - 1]).toBeLessThanOrEqual(2);
  });

  test("a clip shorter than the hook window falls back to its middle", () => {
    const times = coverCandidateTimes({ duration: 1.5, hookWindowEnd: 2.25 });
    expect(times).toHaveLength(1);
    expect(times[0]).toBeGreaterThanOrEqual(0);
    expect(times[0]).toBeLessThan(1.5);
  });

  test("an unknown duration falls back to the first frame", () => {
    expect(coverCandidateTimes({ duration: 0 })).toEqual([0]);
    expect(coverCandidateTimes({ duration: NaN })).toEqual([0]);
  });
});

describe("frameSharpness", () => {
  test("a flat frame scores zero and a busy frame scores above it", () => {
    const flat = new Uint8ClampedArray(8 * 8 * 4).fill(120);
    const busy = new Uint8ClampedArray(8 * 8 * 4);
    for (let y = 0; y < 8; y += 1) {
      for (let x = 0; x < 8; x += 1) {
        const v = (x + y) % 2 === 0 ? 0 : 255;
        const i = (y * 8 + x) * 4;
        busy[i] = v;
        busy[i + 1] = v;
        busy[i + 2] = v;
        busy[i + 3] = 255;
      }
    }
    expect(frameSharpness(flat, 8, 8)).toBe(0);
    expect(frameSharpness(busy, 8, 8)).toBeGreaterThan(0);
  });

  test("unreadable frames score zero", () => {
    expect(frameSharpness(undefined, 8, 8)).toBe(0);
    expect(frameSharpness(new Uint8ClampedArray(16), 2, 2)).toBe(0);
  });
});

describe("buildCoverFilename", () => {
  test("the cover rides the video's own export name", () => {
    expect(buildCoverFilename("demo-cta-phone-tiktok-1080x1920.mp4")).toBe(
      "demo-cta-phone-tiktok-1080x1920-cover.png"
    );
    expect(buildCoverFilename("clip")).toBe("clip-cover.png");
    expect(buildCoverFilename("")).toBe("demo-cta-cover.png");
  });
});

describe("coverOffsetYForCentre", () => {
  test("the block centres on the lower portion of the frame", () => {
    const off = coverOffsetYForCentre({ y: 250, h: 120 }, 1920);
    expect(Math.abs(250 + 60 + off * 1920 - 0.7 * 1920)).toBeLessThan(1);
    expect(coverOffsetYForCentre(null, 1920)).toBe(0);
    expect(COVER_WIDTH).toBe(1080);
    expect(COVER_HEIGHT).toBe(1920);
  });
});
