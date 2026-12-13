import {
  demoCtaParentId,
  isOpenableGeneration,
  resolveDemoCtaOpenTarget,
} from "./resolveOpenTarget";

// The re-edit rule (Kasra's order, Dec 13 2026): a video that already has
// a Demo + CTA built opens the editor on the last edited state, never
// from scratch. The saved export is a new History row whose prompt_used
// names the render it was made from; these tests pin the walk from the
// export back to that render's session, and every way the walk must
// refuse to move.

const renderRow = (id, extra = {}) => ({
  id,
  status: "completed",
  segment_role: "hook",
  prompt_used: "the prompt the render was made from",
  r2_url: `https://cdn.example/${id}.mp4`,
  ...extra,
});

const exportRow = (id, parentId, extra = {}) => ({
  id,
  status: "completed",
  segment_role: "demo_cta",
  prompt_used: parentId,
  r2_url: `https://cdn.example/${id}.mp4`,
  ...extra,
});

const fetcherFrom = (rows) => {
  const calls = [];
  const fetchGeneration = async (id) => {
    calls.push(id);
    const row = rows[id];
    if (!row) throw new Error(`Generation ${id} not found`);
    return row;
  };
  return { fetchGeneration, calls };
};

describe("demoCtaParentId", () => {
  test("only a demo_cta row names a parent, and only another row's id", () => {
    expect(demoCtaParentId(exportRow("exp1", "gen1"))).toBe("gen1");
    // A plain render's prompt_used is its prompt text, never a parent.
    expect(demoCtaParentId(renderRow("gen1"))).toBeNull();
    // A standalone export was filed with no parent.
    expect(demoCtaParentId(exportRow("exp1", ""))).toBeNull();
    expect(demoCtaParentId(exportRow("exp1", null))).toBeNull();
    // A row naming itself is not its own parent.
    expect(demoCtaParentId(exportRow("exp1", "exp1"))).toBeNull();
    expect(demoCtaParentId(null)).toBeNull();
  });
});

describe("isOpenableGeneration", () => {
  test("a finished row with a durable copy opens; the rest do not", () => {
    expect(isOpenableGeneration(renderRow("gen1"))).toBe(true);
    expect(isOpenableGeneration(renderRow("gen1", { status: "generating" }))).toBe(false);
    expect(
      isOpenableGeneration(
        renderRow("gen1", { r2_url: "", playback_url: "", video_url: "https://provider.example/temp.mp4" })
      )
    ).toBe(false);
    expect(isOpenableGeneration(null)).toBe(false);
  });
});

describe("resolveDemoCtaOpenTarget", () => {
  test("a plain render opens on itself and fetches nothing", async () => {
    const start = renderRow("gen1");
    const { fetchGeneration, calls } = fetcherFrom({});
    await expect(resolveDemoCtaOpenTarget(fetchGeneration, start)).resolves.toBe(start);
    expect(calls).toEqual([]);
  });

  test("a saved export opens on the render it was made from", async () => {
    const parent = renderRow("gen1");
    const start = exportRow("exp1", "gen1");
    const { fetchGeneration, calls } = fetcherFrom({ gen1: parent });
    await expect(resolveDemoCtaOpenTarget(fetchGeneration, start)).resolves.toBe(parent);
    expect(calls).toEqual(["gen1"]);
  });

  test("a standalone export (no parent named) opens on itself", async () => {
    const start = exportRow("exp1", "");
    const { fetchGeneration, calls } = fetcherFrom({});
    await expect(resolveDemoCtaOpenTarget(fetchGeneration, start)).resolves.toBe(start);
    expect(calls).toEqual([]);
  });

  test("an export whose source is gone opens on the export itself", async () => {
    const start = exportRow("exp1", "gen-gone");
    const { fetchGeneration } = fetcherFrom({});
    await expect(resolveDemoCtaOpenTarget(fetchGeneration, start)).resolves.toBe(start);
  });

  test("an export whose source cannot open stays on the export", async () => {
    const unfinished = renderRow("gen1", { status: "generating" });
    const start = exportRow("exp1", "gen1");
    const { fetchGeneration } = fetcherFrom({ gen1: unfinished });
    await expect(resolveDemoCtaOpenTarget(fetchGeneration, start)).resolves.toBe(start);

    const noCopy = renderRow("gen2", { r2_url: "", playback_url: "" });
    const start2 = exportRow("exp2", "gen2");
    const second = fetcherFrom({ gen2: noCopy });
    await expect(resolveDemoCtaOpenTarget(second.fetchGeneration, start2)).resolves.toBe(start2);
  });

  test("an export of an export walks the chain to the render", async () => {
    const parent = renderRow("gen1");
    const middle = exportRow("exp1", "gen1");
    const start = exportRow("exp2", "exp1");
    const { fetchGeneration, calls } = fetcherFrom({ gen1: parent, exp1: middle });
    await expect(resolveDemoCtaOpenTarget(fetchGeneration, start)).resolves.toBe(parent);
    expect(calls).toEqual(["exp1", "gen1"]);
  });

  test("two exports naming each other cannot walk forever", async () => {
    const a = exportRow("exp-a", "exp-b");
    const b = exportRow("exp-b", "exp-a");
    const { fetchGeneration } = fetcherFrom({ "exp-a": a, "exp-b": b });
    // The walk steps to the first parent, then sees the start already
    // visited and stops there instead of looping.
    await expect(resolveDemoCtaOpenTarget(fetchGeneration, a)).resolves.toBe(b);
  });
});
