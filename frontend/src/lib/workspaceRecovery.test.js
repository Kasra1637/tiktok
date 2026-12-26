import {
  clearWorkspaceRecovery, discardRecovery, latestRecovery, preserveRecovery, recoveryScope, recoveryText,
} from "./workspaceRecovery";

beforeEach(() => localStorage.clear());

test("preserves only changed editorial text and only for the same account and record", () => {
  const owner = "owner-a";
  const scope = recoveryScope(owner, "profile", "profile-1");
  const text = recoveryText("profile", {
    brand_name: "Revised app",
    notes: "Private research notes",
    website_url: "https://example.org/?token=unrelated",
    proof_moment: "Unchanged",
    media: "data:image/png;base64,test",
  }, { proof_moment: "Unchanged" });
  expect(text).toEqual({ brand_name: "Revised app" });
  expect(preserveRecovery(owner, scope, 3, text)).toBeTruthy();
  expect(latestRecovery(scope, "profile", { brand_name: "Old name" })).toMatchObject({ revision: 3, text });
  expect(latestRecovery(recoveryScope("owner-b", "profile", "profile-1"), "profile", {})).toBeNull();
  expect(latestRecovery(recoveryScope(owner, "profile", "profile-2"), "profile", {})).toBeNull();
  expect(latestRecovery(scope, "profile", { brand_name: "Revised app" })).toBeNull();
});

test("removes a dismissed copy or previous account's journal without clearing someone else's", () => {
  const own = recoveryScope("a", "quick-hook", "hook");
  const other = recoveryScope("b", "quick-hook", "hook");
  const text = { hook_line: "A new opening" };
  const key = preserveRecovery("a", own, 5, text);
  preserveRecovery("b", other, 7, text);
  discardRecovery(key);
  expect(latestRecovery(own, "quick-hook", {})).toBeNull();
  preserveRecovery("a", own, 5, text);
  clearWorkspaceRecovery("a");
  expect(latestRecovery(own, "quick-hook", {})).toBeNull();
  expect(latestRecovery(other, "quick-hook", {})).toMatchObject({ revision: 7, text });
});

test("caps retention and avoids persisting an oversize or unversioned edit", () => {
  const owner = "owner";
  for (let i = 0; i < 15; i += 1) {
    preserveRecovery(owner, recoveryScope(owner, "full-video", String(i)), 1, { script: "Some text" });
  }
  expect(localStorage.length).toBe(12);
  const scope = recoveryScope(owner, "full-video", "video");
  expect(preserveRecovery(owner, scope, 2, { script: "a".repeat(50000) })).toBe("");
  expect(preserveRecovery(owner, scope, undefined, { script: "Unversioned" })).toBe("");
});
