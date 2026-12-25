import { CREATE_ACTION, pickDashboardAction } from "./dashboardNextAction";

const draft = { projectId: "proj-1", appName: "Vocolens", step: "review" };
const draftLink = "/create?project=proj-1&step=review";

describe("pickDashboardAction", () => {
  test("no app profiles sends the founder to App Profile first", () => {
    const action = pickDashboardAction({ profilesCount: 0, generationState: {} });
    expect(action.kind).toBe("profile");
    expect(action.to).toBe("/brand");
  });

  test("no profiles outranks a remembered draft and an in-flight render", () => {
    const action = pickDashboardAction({
      profilesCount: 0,
      draft,
      draftLink,
      generationState: { rendering: true },
    });
    expect(action.kind).toBe("profile");
  });

  test("a remembered draft is continued, named for its app", () => {
    const action = pickDashboardAction({
      profilesCount: 2,
      draft,
      draftLink,
      generationState: {},
    });
    expect(action.kind).toBe("draft");
    expect(action.title).toBe("Continue your draft for Vocolens");
    expect(action.to).toBe(draftLink);
  });

  test("a draft without a usable link is not an action", () => {
    const action = pickDashboardAction({
      profilesCount: 1,
      draft,
      draftLink: "",
      generationState: { source_id: "g9" },
    });
    expect(action.kind).toBe("finish");
  });

  test("a draft outranks a render in flight", () => {
    const action = pickDashboardAction({
      profilesCount: 1,
      draft,
      draftLink,
      generationState: { rendering: true },
    });
    expect(action.kind).toBe("draft");
  });

  test("a render in flight is watched in History", () => {
    const action = pickDashboardAction({ profilesCount: 1, generationState: { rendering: true } });
    expect(action.kind).toBe("rendering");
    expect(action.to).toBe("/history");
  });

  test("an in-flight render outranks an eligible source", () => {
    const action = pickDashboardAction({
      profilesCount: 1,
      generationState: { rendering: true, source_id: "old" },
    });
    expect(action.kind).toBe("rendering");
  });

  test("the eligible source opens its own Demo + CTA", () => {
    const action = pickDashboardAction({
      profilesCount: 1,
      generationState: { source_id: "newest-eligible" },
    });
    expect(action.to).toBe("/demo-cta/newest-eligible");
  });

  test("completed milestones can coexist with no eligible source", () => {
    const action = pickDashboardAction({
      profilesCount: 1,
      generationState: { has_render: true, has_export: true, source_id: null },
    });
    expect(action).toBe(CREATE_ACTION);
  });

  test("nothing pending anywhere falls back to Create a video", () => {
    expect(pickDashboardAction({ profilesCount: 3, generationState: {} })).toBe(CREATE_ACTION);
    expect(CREATE_ACTION.to).toBe("/create");
  });

  test("missing inputs read as no profiles, never a crash", () => {
    expect(pickDashboardAction().kind).toBe("profile");
    expect(pickDashboardAction({ profilesCount: 1, generationState: null }).kind).toBe("create");
  });
});
