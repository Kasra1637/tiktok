import { createHookCtaDraft, hookCtaDraftReducer } from "./hookCtaDraft";

/**
 * The wrong-app draft (the audit's HookSnap P1): the page's load can
 * land a "profile-loaded" for one app while another app's draft is
 * open — the load re-runs when the ?project= link that opened the
 * draft is left behind (the sidebar's plain HookSnap link), and the
 * reducer used to move only the picker's id, leaving the open draft's
 * hook on screen with its edits and render still targeting the
 * original app. The invariant these tests pin: the picker and the
 * open draft can never name different apps.
 */

const papertrailDraft = {
  id: "hook-a",
  brand_profile_id: "p1",
  kind: "video",
  surface: "hook_cta",
  hook_line: "Papertrail's hook",
};

describe("hookCtaDraftReducer profile-loaded", () => {
  test("with no draft open it simply names the app", () => {
    const state = hookCtaDraftReducer(createHookCtaDraft(), { type: "profile-loaded", id: "p2" });
    expect(state.profileId).toBe("p2");
    expect(state.project).toBeNull();
  });

  test("with a draft of the SAME app open it keeps the draft", () => {
    let state = hookCtaDraftReducer(createHookCtaDraft(), { type: "draft-opened", project: papertrailDraft });
    state = hookCtaDraftReducer(state, { type: "profile-loaded", id: "p1" });
    expect(state.profileId).toBe("p1");
    expect(state.project?.id).toBe("hook-a");
  });

  test("with a draft of ANOTHER app open the draft resets to the named app", () => {
    let state = hookCtaDraftReducer(createHookCtaDraft(), { type: "draft-opened", project: papertrailDraft });
    state = hookCtaDraftReducer(state, {
      type: "edit-field",
      field: "hook_line",
      value: "An unsaved edit on Papertrail's draft",
    });
    expect(Object.keys(state.edits)).toContain("hook_line");
    state = hookCtaDraftReducer(state, { type: "profile-loaded", id: "p2" });
    // The picker now names Pocket Timer (p2): Papertrail's hook, its
    // project and its pending edits must not stand under that name.
    expect(state.profileId).toBe("p2");
    expect(state.project).toBeNull();
    expect(state.edits).toEqual({});
    expect(state.picks).toEqual({});
  });

  test("profile-selected still resets the draft outright", () => {
    let state = hookCtaDraftReducer(createHookCtaDraft(), { type: "draft-opened", project: papertrailDraft });
    state = hookCtaDraftReducer(state, { type: "profile-selected", id: "p2" });
    expect(state.profileId).toBe("p2");
    expect(state.project).toBeNull();
  });
});
