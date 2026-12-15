const mockPost = jest.fn();
const mockGet = jest.fn();

jest.mock("axios", () => ({
  __esModule: true,
  default: {
    create: () => ({
      get: (...args) => mockGet(...args),
      post: (...args) => mockPost(...args),
      patch: jest.fn(),
      delete: jest.fn(),
      interceptors: { request: { use: jest.fn() }, response: { use: jest.fn() } },
    }),
  },
}));

import { api, DEMO_CTA_PART_BYTES, ASSET_PART_BYTES, ASSET_MAX_BYTES } from "./api";

beforeEach(() => {
  mockPost.mockReset();
  mockPost.mockResolvedValue({ data: { id: "saved-1" } });
  mockGet.mockReset();
  mockGet.mockResolvedValue({ data: {} });
});

test("the angle list read carries the camera setup when one is given", async () => {
  // ADR 0233: the wizard reads the angles with the project's setup so a
  // fixed camera's list restates outdoor places indoors server-side.
  // No setup (the profile page) sends no param and reads as written.
  await api.getContentAngles("p1", "fixed");
  expect(mockGet.mock.calls[0][0]).toBe("/app-profiles/p1/content-angles");
  expect(mockGet.mock.calls[0][1]).toEqual({ params: { camera_setup: "fixed" } });
  await api.getContentAngles("p1");
  expect(mockGet.mock.calls[1][1]).toEqual({ params: {} });
});

test("angle generation carries the camera setup for the response's display", async () => {
  await api.generateContentAngles("p1", { cameraSetup: "fixed" });
  expect(mockPost.mock.calls[0][0]).toBe("/app-profiles/p1/content-angles");
  expect(mockPost.mock.calls[0][1]).toEqual({ camera_setup: "fixed" });
  await api.regenerateContentAngles("p1", { objective: "educate_viewers", cameraSetup: "fixed" });
  expect(mockPost.mock.calls[1][0]).toBe("/app-profiles/p1/content-angles/regenerate");
  expect(mockPost.mock.calls[1][1]).toEqual({ objective: "educate_viewers", camera_setup: "fixed" });
  await api.generateContentAngles("p1");
  expect(mockPost.mock.calls[2][1]).toEqual({});
});

describe("Hook + CTA calls (ADR 0244)", () => {
  test("creating a hook-cta draft posts to the hook-cta router", async () => {
    await api.createHookCtaProject({ brand_profile_id: "p1" });
    expect(mockPost.mock.calls[0][0]).toBe("/hook-cta/projects");
    expect(mockPost.mock.calls[0][1]).toEqual({ brand_profile_id: "p1" });
  });

  test("the drafts list reads the studio list and keeps only hook-cta rows", async () => {
    mockGet.mockResolvedValue({
      data: {
        projects: [
          { id: "h1", surface: "hook_cta" },
          { id: "w1", surface: null },
          { id: "w2" },
          { id: "h2", surface: "hook_cta" },
        ],
      },
    });
    const out = await api.getHookCtaProjects("p1");
    expect(mockGet.mock.calls[0][0]).toBe("/studio/projects");
    expect(mockGet.mock.calls[0][1]).toEqual({ params: { brand_profile_id: "p1" } });
    expect(out.projects.map((p) => p.id)).toEqual(["h1", "h2"]);
  });

  test("writing the hook posts to the hook endpoint with the chain limit", async () => {
    await api.generateHookLine("h1", { frame_seconds: 4 });
    expect(mockPost.mock.calls[0][0]).toBe("/hook-cta/projects/h1/hook");
    expect(mockPost.mock.calls[0][1]).toEqual({ frame_seconds: 4 });
    expect(mockPost.mock.calls[0][2]).toEqual({ timeout: 600000 });
  });

  test("the render submit posts to the generate endpoint on the default timeout", async () => {
    await api.generateHookCta("h1", { model: "heygen-video-1", duration_seconds: 4 });
    expect(mockPost.mock.calls[0][0]).toBe("/hook-cta/projects/h1/generate");
    expect(mockPost.mock.calls[0][1]).toEqual({ model: "heygen-video-1", duration_seconds: 4 });
    // The render submit stays on the client default: its wait is the
    // polling progress bar with real position, not this request.
    expect(mockPost.mock.calls[0][2]).toBeUndefined();
  });
});

test("the generation poll carries the save's own timeout", async () => {
  await api.pollGeneration("gen-1");
  expect(mockPost.mock.calls[0][0]).toBe("/generations/gen-1/poll");
  expect(mockPost.mock.calls[0][1]).toBeNull();
  // ADR 0395: the poll that notices a finished render runs the durable
  // save inside its own request, and the server bounds one save at
  // 1,800s (_PERSIST_EXECUTION_LIMIT_SECONDS) — the poll's limit sits
  // just past it, so the browser never aborts a healthy save
  // mid-flight the way the 120s default once did.
  expect(mockPost.mock.calls[0][2]).toEqual({ timeout: 1900000 });
});

test("a small export saves in one request to the generation path", async () => {
  const blob = new Blob([new Uint8Array(100)]);
  const row = await api.saveDemoCtaExport("gen-1", blob, "demo-cta.mp4", "user_alex");
  expect(row).toEqual({ id: "saved-1" });
  expect(mockPost).toHaveBeenCalledTimes(1);
  const [url, form, config] = mockPost.mock.calls[0];
  expect(url).toBe("/generations/gen-1/demo-cta-result");
  expect(form.get("file")).toBeInstanceOf(Blob);
  expect(form.get("file").size).toBe(100);
  expect(form.get("file").name).toBe("demo-cta.mp4");
  expect(config.headers["X-Export-Owner"]).toBe("user_alex");
});

test("a standalone small export posts to the bare path", async () => {
  const blob = new Blob([new Uint8Array(100)]);
  await api.saveDemoCtaExport(null, blob, "demo-cta.mp4", "user_alex");
  expect(mockPost).toHaveBeenCalledTimes(1);
  expect(mockPost.mock.calls[0][0]).toBe("/demo-cta-result");
});

test("an export past 8 MB goes up in parts, then completes under one id", async () => {
  const bytes = new Uint8Array(DEMO_CTA_PART_BYTES + 10);
  bytes.fill(7);
  const blob = new Blob([bytes]);
  mockPost.mockResolvedValue({ data: { id: "saved-9" } });
  const row = await api.saveDemoCtaExport("gen-2", blob, "big.mp4", "user_alex");
  expect(row).toEqual({ id: "saved-9" });
  // Two parts plus the complete call, in order.
  expect(mockPost).toHaveBeenCalledTimes(3);
  expect(mockPost.mock.calls.map(([, , config]) => config.headers["X-Export-Owner"]))
    .toEqual(["user_alex", "user_alex", "user_alex"]);
  const partCalls = mockPost.mock.calls.slice(0, 2);
  const ids = partCalls.map(([url]) => url.match(/^\/demo-cta-uploads\/(.+)\/parts$/)[1]);
  expect(ids[0]).toMatch(/^[0-9a-f-]{36}$/);
  expect(ids[1]).toBe(ids[0]);
  expect(partCalls[0][1].get("index")).toBe("0");
  expect(partCalls[0][1].get("total")).toBe("2");
  expect(partCalls[1][1].get("index")).toBe("1");
  expect(partCalls[1][1].get("total")).toBe("2");
  expect(partCalls[0][1].get("chunk").size).toBe(DEMO_CTA_PART_BYTES);
  expect(partCalls[1][1].get("chunk").size).toBe(10);
  const [completeUrl, completeBody] = mockPost.mock.calls[2];
  expect(completeUrl).toBe(`/demo-cta-uploads/${ids[0]}/complete`);
  expect(completeBody).toEqual({ generation_id: "gen-2", filename: "big.mp4", total: 2 });
});

test("a standalone large export completes with a null generation", async () => {
  const bytes = new Uint8Array(DEMO_CTA_PART_BYTES + 1);
  const blob = new Blob([bytes]);
  await api.saveDemoCtaExport(null, blob, "big.mp4", "user_alex");
  const completeBody = mockPost.mock.calls[mockPost.mock.calls.length - 1][1];
  expect(completeBody).toEqual({ generation_id: null, filename: "big.mp4", total: 2 });
});

test("a small asset uploads in one request to the profile path", async () => {
  const form = new FormData();
  form.append("kind", "character_reference");
  form.append("file", new File([new Uint8Array(100)], "face.png", { type: "image/png" }));
  form.append("label", "Founder");
  form.append("rights_confirmed", "true");
  const row = await api.uploadAsset("p1", form);
  expect(row).toEqual({ id: "saved-1" });
  expect(mockPost).toHaveBeenCalledTimes(1);
  const [url, sent] = mockPost.mock.calls[0];
  expect(url).toBe("/app-profiles/p1/assets");
  expect(sent.get("file").name).toBe("face.png");
});

test("an asset past 8 MB goes up in parts, then completes under one id", async () => {
  const bytes = new Uint8Array(ASSET_PART_BYTES + 10);
  bytes.fill(7);
  const form = new FormData();
  form.append("kind", "screen_recording");
  form.append("file", new File([bytes], "walkthrough.mp4", { type: "video/mp4" }));
  form.append("label", "Walkthrough");
  form.append("notes", "A note");
  form.append("rights_confirmed", "true");
  mockPost.mockResolvedValue({ data: { id: "asset-9" } });

  const row = await api.uploadAsset("p1", form);
  expect(row).toEqual({ id: "asset-9" });
  expect(mockPost).toHaveBeenCalledTimes(3);
  const partCalls = mockPost.mock.calls.slice(0, 2);
  const ids = partCalls.map(([url]) => url.match(/^\/assets\/uploads\/(.+)\/parts$/)[1]);
  expect(ids[0]).toMatch(/^[0-9a-f-]{36}$/);
  expect(ids[1]).toBe(ids[0]);
  expect(partCalls[0][1].get("index")).toBe("0");
  expect(partCalls[0][1].get("total")).toBe("2");
  expect(partCalls[0][1].get("profile_id")).toBe("p1");
  expect(partCalls[0][1].get("kind")).toBe("screen_recording");
  expect(partCalls[0][1].get("chunk").size).toBe(ASSET_PART_BYTES);
  expect(partCalls[1][1].get("chunk").size).toBe(10);
  const [completeUrl, completeBody] = mockPost.mock.calls[2];
  expect(completeUrl).toBe(`/assets/uploads/${ids[0]}/complete`);
  expect(completeBody).toEqual({
    profile_id: "p1",
    kind: "screen_recording",
    filename: "walkthrough.mp4",
    content_type: "video/mp4",
    label: "Walkthrough",
    notes: "A note",
    rights_confirmed: true,
    total: 2,
  });
});

test("the library ceiling the Assets page states is the one the client carries", () => {
  expect(ASSET_MAX_BYTES).toBe(200 * 1024 * 1024);
  expect(ASSET_PART_BYTES).toBe(8 * 1024 * 1024);
});

test("an export without a resolved owner does not start an upload", async () => {
  await expect(api.saveDemoCtaExport(null, new Blob(["export"]), "demo.mp4", null)).rejects.toThrow(/sign in/i);
  expect(mockPost).not.toHaveBeenCalled();
});

// The 120s client default is ONE server-side model call's budget
// (ai_service._chat_json: timeout=120, attempts=2+). Every AI generation
// endpoint chains calls or retries inside one request, so on the default
// the browser aborted healthy work mid-flight and the founder met the raw
// "timeout of 120000ms exceeded". The long calls carry their own limit,
// sized to the chain behind them; ordinary calls keep the default.
describe("AI generation calls carry a timeout sized to their server chain", () => {
  const configOf = (callIndex = 0) => mockPost.mock.calls[callIndex][2];

  test("the plan pass gets its one-minute limit and its chained forms keep the chain limit", async () => {
    await api.generatePlan("p1");
    expect(configOf()).toEqual({ timeout: 600000 });
    mockPost.mockClear();
    // The pass is capped at sixty seconds server-side (Dec 14
    // 2026), so its client limit sits just past the cap instead
    // of at the chain's ten minutes.
    await api.generatePlanAndStrategy("p1");
    expect(configOf()).toEqual({ timeout: 75000 });
    mockPost.mockClear();
    await api.suggestStrategyRefresh("p1");
    expect(configOf()).toEqual({ timeout: 600000 });
  });

  test("the strategy build retries three 120s attempts server-side, so it gets the chain limit", async () => {
    await api.generateStrategy("p1", {});
    expect(configOf()).toEqual(expect.objectContaining({ timeout: 600000 }));
  });

  test("angle generation and its server-chained forms get the chain limit", async () => {
    await api.generateContentAngles("b1");
    expect(configOf()).toEqual(expect.objectContaining({ timeout: 600000 }));
    mockPost.mockClear();
    await api.regenerateContentAngles("b1");
    expect(configOf()).toEqual(expect.objectContaining({ timeout: 600000 }));
    mockPost.mockClear();
    await api.approveAppProfile("b1");
    expect(configOf()).toEqual(expect.objectContaining({ timeout: 600000 }));
    mockPost.mockClear();
    await api.refreshAppProfile("b1");
    expect(configOf()).toEqual({ timeout: 600000 });
    mockPost.mockClear();
    await api.regenerateEverything("b1");
    expect(configOf()).toEqual({ timeout: 600000 });
  });

  test("the clearer-line rewrites get the chain limit", async () => {
    await api.rewriteHook("p1", "A hook.");
    expect(configOf()).toEqual({ timeout: 600000 });
    mockPost.mockClear();
    await api.rewriteLine("p1", { line: "A line." });
    expect(configOf()).toEqual({ timeout: 600000 });
  });

  test("single-call text generations get the single-call limit", async () => {
    await api.researchAppProfile({});
    expect(configOf()).toEqual({ timeout: 300000 });
    mockPost.mockClear();
    await api.generateAngleGoals("b1", "a1");
    expect(configOf()).toEqual(expect.objectContaining({ timeout: 300000 }));
    mockPost.mockClear();
    await api.ensureObjectiveTemplates("b1", {});
    expect(configOf()).toEqual(expect.objectContaining({ timeout: 300000 }));
    mockPost.mockClear();
    await api.generateOpeningMessages("b1");
    expect(configOf()).toEqual(expect.objectContaining({ timeout: 300000 }));
    mockPost.mockClear();
    await api.refreshDirectionOptions("b1", { field: "location" });
    expect(configOf()).toEqual(expect.objectContaining({ timeout: 300000 }));
    mockPost.mockClear();
    await api.regeneratePostKit("g1");
    expect(configOf()).toEqual({ timeout: 300000 });
  });

  test("a wardrobe refresh carries the resolved Moment; without one it sends none", async () => {
    // Kasra's order (Dec 14 2026): the Moment dictates the scene, so a
    // wardrobe refresh carries the resolved Moment and the fresh outfits
    // are written and judged for that situation. No moment standing —
    // the body carries no moment value, exactly as before this round.
    await api.refreshDirectionOptions("b1", { field: "wardrobe", moment: "Attending my family's funeral, held in the park" });
    expect(mockPost.mock.calls[0][1]).toEqual(expect.objectContaining({
      field: "wardrobe", moment: "Attending my family's funeral, held in the park",
    }));
    mockPost.mockClear();
    await api.refreshDirectionOptions("b1", { field: "wardrobe" });
    expect(mockPost.mock.calls[0][1].moment).toBeUndefined();
  });

  test("ordinary calls keep the client default — no override is sent", async () => {
    await api.markProjectReady("p1");
    expect(configOf()).toBeUndefined();
    mockPost.mockClear();    // The render submit stays on the default too: its wait is the polling
    // progress bar with real position, not this request.
    await api.generateVideo("p1", {});
    expect(configOf()).toBeUndefined();
  });
});
