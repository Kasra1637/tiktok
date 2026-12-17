/**
 * Asserts the pure helpers in src/lib/videoLength.js against the values the API
 * actually returns.
 *
 * Why this exists: `npm run build` type-checks and lints but never evaluates a
 * comparison at runtime, and the backend suite cannot see frontend code at all.
 * That gap is exactly how `project.extend_intent === 0` survived against a
 * boolean return (the toggle could never turn off) and `Number("target")`
 * survived to become a silent 5s request.
 *
 * The source is read and evaluated directly rather than imported, because the
 * frontend package is CommonJS to Node and the module uses ESM exports.
 * Evaluating the real file means the assertions cannot drift from what ships.
 *
 * The videoLength section was rewritten when a video became one render: the
 * extend lock, the coverage counter and the multi-pass trim math it asserted are
 * gone from the product, and the checks that protected real properties were
 * re-pointed at the checks that protect the same properties now. The specific
 * substitutions are called out where they are made.
 *
 * Run: node scripts/check-frontend-logic.cjs
 */
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const SRC = path.resolve(__dirname, "..", "src", "lib", "videoLength.js");

const failures = [];
function check(label, condition, detail) {
  // The condition is the contract: a truthy non-boolean (a problems string,
  // a match array) passes a broken product, which is exactly how two gates
  // below used to pass forever. Reject anything but a boolean, loudly.
  if (typeof condition !== "boolean") {
    console.log(`  [FAIL] ${label}`);
    console.log(`         broken check: condition is ${typeof condition}, not boolean`);
    failures.push(label);
    return;
  }
  if (condition) {
    console.log(`  [PASS] ${label}`);
  } else {
    console.log(`  [FAIL] ${label}`);
    if (detail !== undefined) console.log(`         got: ${JSON.stringify(detail)}`);
    failures.push(label);
  }
}

function loadModule(src = SRC, extraGlobals = {}) {
  const source = fs.readFileSync(src, "utf8");
  // Strip the ESM export keywords so the file can be evaluated as a script, and
  // re-expose whatever it declared. Only the export syntax changes; the code
  // under test is evaluated verbatim, so the assertions cannot drift from what
  // ships.
  const stripped = source.replace(/^export\s+/gm, "");
  const names = new Set();
  const decl = /^(?:const|let|var|function|class)\s+([A-Za-z_$][\w$]*)/gm;
  let m;
  while ((m = decl.exec(stripped))) names.add(m[1]);
  if (names.size === 0) {
    throw new Error("found no top-level declarations in " + src);
  }
  const expose = `\n;module.exports = { ${[...names].join(", ")} };`;
  // `process` is in the sandbox because app modules read `process.env.PUBLIC_URL`
  // to build asset paths, and CRA inlines that at build time. Handing over the
  // real object keeps the evaluated code identical to what ships; an undefined
  // PUBLIC_URL is exactly what a plain dev server sees.
  const sandbox = {
    module: { exports: {} },
    exports: {},
    process: { env: { ...process.env } },
    // Test-only globals (a stubbed MediaRecorder, say). The shipped code reads
    // them as bare identifiers, which resolve against this sandbox rather than
    // Node's global — so stubbing `global.X` in the test would silently test
    // nothing. Anything passed here is explicit and visible at the call site.
    ...extraGlobals,
  };
  vm.createContext(sandbox);
  vm.runInContext(stripped + expose, sandbox, { filename: SRC });
  return sandbox.module.exports;
}

const L = loadModule();
// HeyGen Video is the only studio-eligible model (ADR 0327), and it is the
// only one these helpers are predicting against. WIDE is a hypothetical
// longer-range capability, kept so the ceiling math is asserted against two
// shapes instead of one — which is the point: the helpers must read the
// ceiling off the capability rather than hard-code 15.
const WIDE = { min_duration: 4, max_duration: 30 };
const HEYGEN = { min_duration: 5, max_duration: 15 };

console.log("=".repeat(70));
console.log("frontend/src/lib/videoLength.js");
console.log("=".repeat(70));

// ---------------------------------------------------------------------------
// DEFAULT_DURATION
// ---------------------------------------------------------------------------
// The property the old `a fresh wizard starts on a single-pass length` check
// protected, at the level it now lives. The founder no longer picks a length, so
// there is no "default the user starts on" — there is a fallback the product
// uses when neither the project nor the template states one, and it has to be a
// length the one eligible model can actually render in a single pass.
console.log("\nDEFAULT_DURATION - the fallback, not a user choice");
check("it is 15s", L.DEFAULT_DURATION === 15, L.DEFAULT_DURATION);
check("the fallback is inside the only eligible model's single pass",
  !L.exceedsSinglePass(L.DEFAULT_DURATION, HEYGEN), L.DEFAULT_DURATION);
check("the fallback is also inside a longer model's single pass",
  !L.exceedsSinglePass(L.DEFAULT_DURATION, WIDE), L.DEFAULT_DURATION);
check("it is a real number, not a string the template math would swallow",
  Number.isFinite(L.DEFAULT_DURATION), typeof L.DEFAULT_DURATION);

console.log("\nDEFAULT_DURATION - the old helper it replaced is really gone");
// Not a style rule. `resolveExtendLock` and `plannedCoverage` were the two
// exports that only existed to govern repeated extension, and both read fields
// the server deleted. Left in place they would be callable, and the first person
// to call one would get a confident null or a number computed from
// `max_planned_index`, which no longer exists on any strategy.
for (const retired of ["resolveExtendLock", "plannedCoverage", "readExtendIntent", "highestSegmentIndex"]) {
  check(`${retired} is no longer exported`, L[retired] === undefined, L[retired]);
}

console.log("\n" + "-".repeat(70));
console.log("The hook is a boundary, not a clip");
console.log("-".repeat(70));

// The replacement for `readExtendIntent`, which read a field the server deleted.
// Same failure shape it was written for — a raw SQLite integer leaking through
// where a boolean was expected — except the field is now a length, and the
// server's answer to an out-of-range value is to CLAMP it rather than reject
// the save. A UI that trusted its own stored number could therefore display a
// 9s hook the server had already moved to 4s, and nothing downstream would
// catch it.
console.log("\nclampHookSeconds - the boundary the backend will actually use");
check("3s is left alone", L.clampHookSeconds(3) === 3, L.clampHookSeconds(3));
check("2s is left alone", L.clampHookSeconds(2) === 2, L.clampHookSeconds(2));
check("4s is left alone", L.clampHookSeconds(4) === 4, L.clampHookSeconds(4));
check("5s is pulled down to the ceiling", L.clampHookSeconds(5) === 4, L.clampHookSeconds(5));
check("9s is pulled down to the ceiling, not refused",
  L.clampHookSeconds(9) === 4, L.clampHookSeconds(9));
check("1s is pulled up to the floor", L.clampHookSeconds(1) === 2, L.clampHookSeconds(1));
check("a negative length becomes 0, which means 'follow the template'",
  L.clampHookSeconds(-4) === 0, L.clampHookSeconds(-4));
// Zero is the sentinel that means "decide from the template", so it must not be
// clamped UP to the floor. A 2 would silently override every template's own
// hook length, which is the one thing the field is allowed to defer on.
check("0 stays 0 rather than becoming the floor",
  L.clampHookSeconds(0) === 0, L.clampHookSeconds(0));
check("a missing value is 0, not NaN", L.clampHookSeconds(undefined) === 0);
check("null is 0, not NaN", L.clampHookSeconds(null) === 0);
check("garbage is 0, not NaN", L.clampHookSeconds("junk") === 0, L.clampHookSeconds("junk"));
check("a legacy string integer still clamps",
  L.clampHookSeconds("9") === 4, L.clampHookSeconds("9"));
check("a 2.6s boundary rounds to a whole second",
  L.clampHookSeconds(2.6) === 3, L.clampHookSeconds(2.6));
check("the floor and ceiling are the numbers the server uses",
  L.MIN_HOOK_SECONDS === 2 && L.MAX_HOOK_SECONDS === 4,
  { min: L.MIN_HOOK_SECONDS, max: L.MAX_HOOK_SECONDS });
check("the default boundary is inside the range",
  L.clampHookSeconds(L.DEFAULT_HOOK_SECONDS) === L.DEFAULT_HOOK_SECONDS,
  L.DEFAULT_HOOK_SECONDS);

console.log("\n" + "-".repeat(70));
console.log("The length is computed, so it is read rather than chosen");
console.log("-".repeat(70));

// New surface: this is the read-only statement the "Audience & template" step
// renders. The property it has to hold is that every branch produces a usable
// number, because a NaN here does not fail a render — it prints "NaN seconds" in
// the one sentence telling the founder what they are about to get.
console.log("\nreadPieceSeconds - the project's own number wins");
const TEMPLATE_T = { id: "t1", default_duration: 12 };
check("a project at 10s reads 10s", L.readPieceSeconds({ duration_seconds: 10 }, TEMPLATE_T) === 10);
check("a project at 15s reads 15s even against a 12s template",
  L.readPieceSeconds({ duration_seconds: 15 }, TEMPLATE_T) === 15);
// Before a project exists the template's declared length is not a guess, it is
// literally what create_studio_project will seed the project from.
check("with no project the template's declared length is used",
  L.readPieceSeconds(null, TEMPLATE_T) === 12, L.readPieceSeconds(null, TEMPLATE_T));
check("with neither, the library default is used",
  L.readPieceSeconds(null, null) === L.DEFAULT_DURATION);
check("a project with no length yet falls through to the template",
  L.readPieceSeconds({ duration_seconds: 0 }, TEMPLATE_T) === 12);
check("a template with no declared length falls through to the default",
  L.readPieceSeconds(null, { id: "t1" }) === L.DEFAULT_DURATION);
check("a null project and a null template are safe",
  L.readPieceSeconds(null, null) === L.DEFAULT_DURATION);
check("no arguments at all is safe", L.readPieceSeconds() === L.DEFAULT_DURATION);
check("a string length is coerced, not concatenated",
  L.readPieceSeconds({ duration_seconds: "12" }, null) === 12,
  L.readPieceSeconds({ duration_seconds: "12" }, null));
check("garbage lengths never reach the copy",
  L.readPieceSeconds({ duration_seconds: "junk" }, TEMPLATE_T) === 12,
  L.readPieceSeconds({ duration_seconds: "junk" }, TEMPLATE_T));
for (const bad of [null, 0, -5, "x", undefined, NaN]) {
  const got = L.readPieceSeconds({ duration_seconds: bad }, TEMPLATE_T);
  check(`a length of ${JSON.stringify(bad)} still yields a positive number`,
    Number.isFinite(got) && got > 0, got);
}

console.log("\n" + "-".repeat(70));
console.log("The replacement for the extend lock");
console.log("-".repeat(70));

// The property `resolveExtendLock` was asserting — "a remainder beyond one pass
// is null, not guessed" — is real and still load-bearing. What changed is who
// enforces it: the extend lock refused to offer a second step, and there is no
// second step, so the endpoint refuses the whole request with a 400. The UI's
// job is now to say so before the click rather than to compute a step.
console.log("\nsinglePassCeiling - read off the model, never assumed");
check("15s on HeyGen", L.singlePassCeiling(HEYGEN) === 15, L.singlePassCeiling(HEYGEN));
check("30s on a longer model", L.singlePassCeiling(WIDE) === 30, L.singlePassCeiling(WIDE));
check("an unknown capability is 0, not a hard-coded 15",
  L.singlePassCeiling(null) === 0, L.singlePassCeiling(null));
check("a missing capability is 0", L.singlePassCeiling({}) === 0);
check("a non-numeric ceiling is 0", L.singlePassCeiling({ max_duration: "lots" }) === 0);
check("a zero or negative ceiling is 0", L.singlePassCeiling({ max_duration: 0 }) === 0);

console.log("\nexceedsSinglePass - the refusal the endpoint will make");
check("10s on HeyGen fits", L.exceedsSinglePass(10, HEYGEN) === false);
check("15s on HeyGen is exactly the ceiling and still fits",
  L.exceedsSinglePass(15, HEYGEN) === false);
check("16s on HeyGen does not fit", L.exceedsSinglePass(16, HEYGEN) === true);
check("30s on HeyGen does not fit", L.exceedsSinglePass(30, HEYGEN) === true);
check("30s on a 30s model fits", L.exceedsSinglePass(30, WIDE) === false);
check("31s on a 30s model does not", L.exceedsSinglePass(31, WIDE) === true);
// Every length the facets endpoint offers is one render, which is the invariant
// that replaced the old "a length that needs more than one render says so up
// front" label check. A new supported length that needs two passes would break
// the product, so it is asserted here against the real set.
for (const d of [8, 10, 12, 15]) {
  check(`${d}s is one render on the only eligible model`,
    L.exceedsSinglePass(d, HEYGEN) === false, d);
}
// Fail OPEN on an unknown ceiling. The one thing this must never do is block a
// render the model would have accepted: a hard-coded fallback would tell a
// founder their 20s video is impossible when the only studio-eligible model was
// swapped for a longer one, which is a false refusal, and the server is the
// authority anyway.
check("an unknown ceiling never blocks a render",
  L.exceedsSinglePass(60, null) === false, L.exceedsSinglePass(60, null));
check("garbage against an unknown ceiling never blocks",
  L.exceedsSinglePass("junk", {}) === false);
check("a zero length never trips the guard", L.exceedsSinglePass(0, HEYGEN) === false);
check("a negative length never trips the guard", L.exceedsSinglePass(-9, HEYGEN) === false);

console.log("\n" + "-".repeat(70));
console.log("Two sections, in render order");
console.log("-".repeat(70));

console.log("\nsectionSplit - the two numbers the founder is shown");
const split = L.sectionSplit(10, 3);
check("a 10s piece with a 3s hook splits 3 / 7",
  JSON.stringify(split) === JSON.stringify({ hookSeconds: 3, middleSeconds: 7 }), split);
check("the two sections always add up to the piece",
  split.hookSeconds + split.middleSeconds === 10, split);
// The regression a naive subtraction would ship: a hand-edited or legacy
// boundary longer than the piece produces a negative middle, which reads on
// screen as though the product had already filmed footage it does not have.
check("a boundary longer than the piece never yields a negative middle",
  L.sectionSplit(8, 12).middleSeconds === 0, L.sectionSplit(8, 12));
check("a boundary longer than the piece is itself pulled back to it",
  L.sectionSplit(8, 12).hookSeconds === 8, L.sectionSplit(8, 12));
check("a zero boundary leaves the whole piece as middle",
  JSON.stringify(L.sectionSplit(10, 0)) === JSON.stringify({ hookSeconds: 0, middleSeconds: 10 }),
  L.sectionSplit(10, 0));
check("a piece with no boundary is all middle, not NaN",
  L.sectionSplit(10, null).middleSeconds === 10, L.sectionSplit(10, null));
check("a missing piece is all zeroes, never NaN",
  JSON.stringify(L.sectionSplit(null, 3)) === JSON.stringify({ hookSeconds: 0, middleSeconds: 0 }),
  L.sectionSplit(null, 3));
check("garbage on both sides is all zeroes, never NaN",
  JSON.stringify(L.sectionSplit("x", "y")) === JSON.stringify({ hookSeconds: 0, middleSeconds: 0 }),
  L.sectionSplit("x", "y"));
for (const [piece, hook] of [[10, 3], [8, 2], [15, 4], [8, 12], [10, 0]]) {
  const s = L.sectionSplit(piece, hook);
  check(`[${piece}, ${hook}] survives a JSON round trip`,
    Number.isFinite(s.hookSeconds) && Number.isFinite(s.middleSeconds), s);
}

console.log("\n" + "-".repeat(70));
console.log("plannedSections - the two the render actually produces");
console.log("-".repeat(70));

// The replacement for the `plannedCoverage` checks. Those answered "how many more
// beats can this finite plan produce", which was a question about a chain. The
// property that still matters is sharper: whatever the strategy says, the review
// surface shows exactly two sections, in render order, and never a role the
// product does not generate.
const TWO = [
  { index: 0, role: "hook", seconds: 3, goal: "stop the scroll", script: "You do not have a focus problem.", action: "look up" },
  { index: 1, role: "middle", seconds: 7, goal: "Develop it, stop at the reach", script: "You have too many lists.", action: "count on fingers" },
];
const shown = L.plannedSections({ segments: TWO });
check("a well-formed strategy shows two sections", shown.length === 2, shown.length);
check("the first is the hook", shown[0].role === "hook", shown[0].role);
check("the second is the middle", shown[1].role === "middle", shown[1].role);
check("the seconds survive", shown[0].seconds === 3 && shown[1].seconds === 7, shown);
check("the goal, script and action survive",
  shown[1].goal === "Develop it, stop at the reach" && shown[1].action === "count on fingers",
  shown[1]);
check("the roles come from position, not from the model",
  L.plannedSections({ segments: [{ role: "cta" }, { role: "fix" }] }).map((s) => s.role).join() === "hook,middle",
  L.plannedSections({ segments: [{ role: "cta" }, { role: "fix" }] }).map((s) => s.role));
// A strategy saved by a model that remembered the old eight-beat shape is the
// case that matters. Truncating alone is not enough — the eighth beat's role is
// "cta", and the render prompt reads the role.
const LEGACY = [
  { role: "hook", seconds: 5, goal: "hook it" },
  { role: "problem", seconds: 6, goal: "state it" },
  { role: "fix", seconds: 7, goal: "solve it" },
  { role: "cta", seconds: 4, goal: "close it" },
  { role: "cta", seconds: 4, goal: "close harder" },
];
const fromLegacy = L.plannedSections({ segments: LEGACY });
check("an old eight-beat strategy is shown as two sections", fromLegacy.length === 2, fromLegacy.length);
check("no retired role survives", fromLegacy.every((s) => s.role === "hook" || s.role === "middle"),
  fromLegacy.map((s) => s.role));
check("a legacy 'cta' goal is not rendered as a close of its own",
  !fromLegacy.some((s) => s.role === "cta"), fromLegacy.map((s) => s.role));
check("the two sections take the first two beats, in order",
  fromLegacy[0].goal === "hook it" && fromLegacy[1].goal === "state it",
  fromLegacy.map((s) => s.goal));
check("no strategy at all still renders two rows",
  L.plannedSections({}).length === 2, L.plannedSections({}));
check("a null strategy still renders two rows", L.plannedSections(null).length === 2);
check("no arguments at all still renders two rows", L.plannedSections().length === 2);
check("a non-array segments value is safe",
  L.plannedSections({ segments: "junk" }).length === 2, L.plannedSections({ segments: "junk" }));
check("a shorter list is padded, not truncated to one",
  L.plannedSections({ segments: [{ role: "hook", seconds: 3 }] }).length === 2);
check("the padded middle is empty rather than undefined",
  L.plannedSections({ segments: [{ role: "hook", seconds: 3 }] })[1].goal === "");
check("a missing middle is present with zero seconds",
  L.plannedSections({ segments: [{ role: "hook", seconds: 3 }] })[1].seconds === 0);
check("a non-dict beat does not throw",
  L.plannedSections({ segments: [null, "junk"] }).length === 2);
check("missing seconds are 0, not NaN",
  L.plannedSections({ segments: [{}, {}] }).every((s) => Number.isFinite(s.seconds) &&
    Number.isFinite(s.seconds)),
  L.plannedSections({ segments: [{}, {}] }).map((s) => s.seconds));
check("garbage seconds are 0, not NaN",
  L.plannedSections({ segments: [{ seconds: "junk" }] })[0].seconds === 0,
  L.plannedSections({ segments: [{ seconds: "junk" }] })[0].seconds);
check("every section is index-labelled in render order",
  shown[0].index === 0 && shown[1].index === 1, shown.map((s) => s.index));

console.log("\n" + "=".repeat(70));
console.log("frontend/src/lib/profileSelection.js");
console.log("=".repeat(70));

const P = loadModule(path.resolve(__dirname, "..", "src", "lib", "profileSelection.js"));

// The regression: the studio's first step used to render only approved
// profiles, so a profile the founder had already created but not yet approved
// was invisible. Five apps and two approvals showed two, with no hint that the
// other three existed. These assert that nothing is ever silently dropped.
console.log("\npartitionProfiles - nothing may be dropped");
const MIXED = [
  { id: "a", brand_name: "Approved App", status: "approved" },
  { id: "b", brand_name: "Waiting One", status: "draft" },
  { id: "c", brand_name: "Waiting Two", status: "metadata_ready" },
  { id: "d", brand_name: "Also Approved", status: "approved" },
];
const part = P.partitionProfiles(MIXED);
check("every profile lands in exactly one bucket",
  part.approved.length + part.unapproved.length === MIXED.length,
  { approved: part.approved.length, unapproved: part.unapproved.length });
check("approved holds only approved", part.approved.every((p) => p.status === "approved"),
  part.approved.map((p) => p.status));
check("unapproved holds none of the approved",
  part.unapproved.every((p) => p.status !== "approved"),
  part.unapproved.map((p) => p.status));
check("both approved profiles are selectable",
  part.approved.map((p) => p.id).join() === "a,d", part.approved.map((p) => p.id));
check("the two drafts are reported, not hidden",
  part.unapproved.map((p) => p.id).join() === "b,c", part.unapproved.map((p) => p.id));
check("a profile never appears in both buckets",
  !part.approved.some((a) => part.unapproved.some((u) => u.id === a.id)));

console.log("\nisProfileSelectable - the gate itself stays strict");
// An unrecognised status must fail closed. If a new status were ever treated as
// approved, a video could be built on facts nobody reviewed.
check("approved is selectable", P.isProfileSelectable({ status: "approved" }) === true);
for (const status of ["draft", "metadata_ready", "pending", "", null, undefined, "Approved"]) {
  check(`status ${JSON.stringify(status)} is NOT selectable`,
    P.isProfileSelectable({ status }) === false, status);
}
check("a missing profile is not selectable", P.isProfileSelectable(null) === false);
check("gate and partition never disagree",
  MIXED.every((p) => P.isProfileSelectable(p) === (part.approved.includes(p))));

console.log("\ndescribeUnapprovedCount - the count a founder reads");
check("zero says nothing", P.describeUnapprovedCount(0) === "", P.describeUnapprovedCount(0));
check("one is singular", P.describeUnapprovedCount(1) === "1 profile waiting for approval",
  P.describeUnapprovedCount(1));
check("three is plural", P.describeUnapprovedCount(3) === "3 profiles waiting for approval",
  P.describeUnapprovedCount(3));
check("a nonsense count says nothing", P.describeUnapprovedCount(NaN) === "");

console.log("\nprofileLabel - never a blank row");
check("a real name is used", P.profileLabel({ brand_name: "Zest" }) === "Zest");
check("a missing name is not blank", P.profileLabel({}) === "Untitled app");
check("a whitespace name is not blank", P.profileLabel({ brand_name: "   " }) === "Untitled app",
  P.profileLabel({ brand_name: "   " }));
check("a null profile is not blank", P.profileLabel(null) === "Untitled app");

console.log("\ndescribeEmptySelection - names the profiles that are waiting");
check("with none waiting it says what to do next",
  P.describeEmptySelection([]) === "Research an app and approve the profile before creating a video.",
  P.describeEmptySelection([]));
const oneWaiting = P.describeEmptySelection([{ brand_name: "Wait", status: "draft" }]);
check("with one waiting it names it", oneWaiting.includes("Wait"), oneWaiting);
check("with one waiting it counts correctly", oneWaiting.includes("1 profile"), oneWaiting);
const twoWaiting = P.describeEmptySelection(MIXED);
check("with several waiting it names them all",
  twoWaiting.includes("Waiting One") && twoWaiting.includes("Waiting Two"), twoWaiting);
check("with several waiting it does not claim an approved app is waiting",
  !twoWaiting.includes("Approved App"), twoWaiting);
check("the empty state agrees with the partition",
  P.describeEmptySelection(MIXED) === P.describeEmptySelection(part.unapproved.map((p, i) => ({
    ...p, id: String(i),
  }))), "same set, different ids");

// The sidebar's Asset Library link carries no profile, so this resolution is
// the only thing between that page and "Choose an App Profile first" with no
// way to choose one.
console.log("\nresolveActiveProfileId - explicit sources win, in order");
const MIXED2 = [
  { id: "recent-approved", brand_name: "Recent Approved", status: "approved" },
  { id: "older-approved", brand_name: "Older Approved", status: "approved" },
  { id: "draft-only", brand_name: "Draft Only", status: "draft" },
];
check("the studio's prop is never overridden by a default",
  P.resolveActiveProfileId({ propId: "from-wizard", profiles: MIXED2 }) === "from-wizard");
check("a route param beats a remembered default",
  P.resolveActiveProfileId({ paramId: "from-url", rememberedId: "older-approved", profiles: MIXED2 })
  === "from-url");
check("?profile= beats a remembered default",
  P.resolveActiveProfileId({ queryId: "from-query", rememberedId: "older-approved", profiles: MIXED2 })
  === "from-query");
check("the prop beats the param",
  P.resolveActiveProfileId({ propId: "a", paramId: "b", queryId: "c" }) === "a");
check("an explicit id is trusted while profiles are still loading",
  P.resolveActiveProfileId({ propId: "not-loaded-yet", profiles: [] }) === "not-loaded-yet");

console.log("\nresolveActiveProfileId - remembered, but only if it still exists");
// The stale case: the id refers to an app from a previous session.
check("a remembered id that still exists is used",
  P.resolveActiveProfileId({ rememberedId: "older-approved", profiles: MIXED2 })
  === "older-approved");
check("a remembered id that is gone is ignored, not used",
  P.resolveActiveProfileId({ rememberedId: "deleted-app", profiles: MIXED2 })
  === "recent-approved",
  P.resolveActiveProfileId({ rememberedId: "deleted-app", profiles: MIXED2 }));
check("whitespace is not treated as an id",
  P.resolveActiveProfileId({ propId: "   ", profiles: MIXED2 }) === "recent-approved");
check("a remembered id with whitespace still matches",
  P.resolveActiveProfileId({ rememberedId: "  older-approved  ", profiles: MIXED2 })
  === "older-approved");

console.log("\nresolveActiveProfileId - never empty while an app exists");
check("the newest approved is the default",
  P.resolveActiveProfileId({ profiles: MIXED2 }) === "recent-approved");
// The API orders by updated_at DESC, so position 0 is the newest. This function
// must not re-sort, or the two would disagree about "newest".
check("newest means position 0, as the API ordered it",
  P.resolveActiveProfileId({ profiles: [...MIXED2].reverse() }) === "older-approved");
check("one unapproved app is still usable, not a dead end",
  P.resolveActiveProfileId({ profiles: [{ id: "solo-draft", status: "draft" }] }) === "solo-draft");
check("a mixture prefers approved over a draft",
  P.resolveActiveProfileId({ profiles: [{ id: "d", status: "draft" }, { id: "a", status: "approved" }] })
  === "a");
check("no profiles resolves to empty, which shows the editor link",
  P.resolveActiveProfileId({ profiles: [] }) === "");
check("a missing profiles array is safe", P.resolveActiveProfileId({}) === "");
check("a non-array profiles value is safe",
  P.resolveActiveProfileId({ profiles: "nonsense" }) === "");
check("no arguments at all is safe", P.resolveActiveProfileId() === "");

console.log("\n" + "=".repeat(70));
console.log("frontend/src/lib/authRecovery.js");
console.log("=".repeat(70));

const A = loadModule(path.resolve(__dirname, "..", "src", "lib", "authRecovery.js"));

// The regression: a 401 fell through to page-level `.catch(() => setX([]))`,
// so a dead session rendered as "no apps" — an existing profile looked
// deleted. The interceptor retries once with a fresh token; these pin the two
// decisions around that retry.
console.log("\nshouldRetryWithFreshToken - exactly one retry, only for 401");
check("a first-time 401 retries",
  A.shouldRetryWithFreshToken({ status: 401, alreadyRetried: false }) === true);
check("an already-retried 401 does not loop",
  A.shouldRetryWithFreshToken({ status: 401, alreadyRetried: true }) === false);
for (const status of [400, 403, 404, 500, null, undefined]) {
  check(`status ${JSON.stringify(status)} never retries`,
    A.shouldRetryWithFreshToken({ status, alreadyRetried: false }) === false);
}
check("no arguments never retries", A.shouldRetryWithFreshToken() === false);

console.log("\nshouldForceSignIn - dead session goes to sign-in, nothing else does");
check("dead session with credentials goes to sign-in",
  A.shouldForceSignIn({ attemptedAuth: true, clerkConfigured: true, pathname: "/create" }) === true);
check("a credential-less 401 never redirects (public page, backend problem)",
  A.shouldForceSignIn({ attemptedAuth: false, clerkConfigured: true, pathname: "/create" }) === false);
check("no-auth mode never redirects (no sign-in exists to go to)",
  A.shouldForceSignIn({ attemptedAuth: true, clerkConfigured: false, pathname: "/create" }) === false);
check("already on /sign-in never redirects (reload loop)",
  A.shouldForceSignIn({ attemptedAuth: true, clerkConfigured: true, pathname: "/sign-in" }) === false);
check("already on /sign-up never redirects",
  A.shouldForceSignIn({ attemptedAuth: true, clerkConfigured: true, pathname: "/sign-up" }) === false);
check("a sub-path of sign-in counts as the auth page",
  A.shouldForceSignIn({ attemptedAuth: true, clerkConfigured: true, pathname: "/sign-in/sso-callback" }) === false);
check("no arguments never redirects", A.shouldForceSignIn() === false);
check("a missing pathname is not an auth page",
  A.shouldForceSignIn({ attemptedAuth: true, clerkConfigured: true }) === true);

console.log("\n" + "=".repeat(70));
console.log("frontend/src/lib/templateRequirements.js");
console.log("=".repeat(70));

const T = loadModule(path.resolve(__dirname, "..", "src", "lib", "templateRequirements.js"));

// Step 2 names what a template needs; step 3 attaches it. Without a
// have/missing state the founder holds the requirement in memory across
// steps. These pin the matching rule behind the have/missing rows.
console.log("\nrequiredAssetStatus - the draft's kinds decide, nothing else");
const ATTACHED = [{ kind: "screenshot" }, { kind: "Character_Reference" }];
let rows = T.requiredAssetStatus(["character_reference", "screenshot", "logo"], ATTACHED);
check("matching ignores case and whitespace",
  rows[0].have === true && rows[1].have === true && rows[2].have === false, rows);
check("template order is preserved",
  rows.map((r) => r.kind).join() === "character_reference,screenshot,logo");
check("an attached asset with no kind never matches",
  T.requiredAssetStatus(["screenshot"], [{}, { kind: null }])[0].have === false);
check("a blank requirement is named but never met",
  (() => { const r = T.requiredAssetStatus(["  "], ATTACHED)[0]; return r.kind === "" && r.have === false; })());
check("non-array required is safe", T.requiredAssetStatus(null, ATTACHED).join() === "");
check("non-array attached is safe",
  T.requiredAssetStatus(["screenshot"], "nonsense")[0].have === false);
check("no arguments is safe", T.requiredAssetStatus().join() === "");

console.log("\nallRequiredAssetsAttached - the jump link's condition");
check("all attached", T.allRequiredAssetsAttached(["screenshot"], ATTACHED) === true);
check("one missing",
  T.allRequiredAssetsAttached(["screenshot", "logo"], ATTACHED) === false);
check("no requirements is vacuously complete",
  T.allRequiredAssetsAttached([], ATTACHED) === true);
check("no attachments meets nothing",
  T.allRequiredAssetsAttached(["screenshot"], []) === false);

console.log("\nblocking requirements - only a missing face stops generation");
check("an attached reference never blocks",
  T.blockingRequirements(["character_reference"], ATTACHED).length === 0);
check("a missing reference does block",
  T.blockingRequirements(["character_reference"], []).map((r) => r.kind).join()
    === "character_reference");
check("the blocker is the face even among retired kinds",
  // Retired kinds can still sit on old rows: they never block here because
  // the backend refuses those projects outright before generation.
  T.blockingRequirements(["character_reference", "screenshot"], [{ kind: "screenshot" }])
    .map((r) => r.kind).join() === "character_reference");
check("matching is still case-insensitive when blocking",
  T.blockingRequirements(["Character_Reference"], []).length === 1);
check("nothing required means nothing blocks",
  T.blockingRequirements([], []).length === 0);
check("a blank requirement never blocks",
  T.blockingRequirements([""], []).length === 0);
check("a non-array requirement never blocks",
  T.blockingRequirements(null, []).length === 0);

/**
 * Native Product Demo + CTA engine math.
 *
 * Preview and export must resolve the same saved locks, while a paused
 * framing edit can audition a live draft. These pin the pure helpers the
 * canvas loop reads and the export naming the file carries into History.
 */
const ZOOM_SRC = path.resolve(__dirname, "..", "src", "demoCta", "zoom.js");
const DEMO_CONST_SRC = path.resolve(__dirname, "..", "src", "demoCta", "constants.js");
const Z = loadModule(ZOOM_SRC);
const DC = loadModule(DEMO_CONST_SRC);

const LIVE = { scale: 2, offX: 10, offY: -5, handZoom: 1.5, handPanX: 0.2, handPanY: -0.1 };

// No keyframes: the sliders are the truth, preview or export.
check("no keyframes means live sliders during preview",
  JSON.stringify(Z.getEffectiveZoom({ keyframes: [], live: LIVE, videoTime: 3, isExporting: false }))
    === JSON.stringify({ vScale: 2, vOffX: 10, vOffY: -5, hZoom: 1.5, hPanX: 0.2, hPanY: -0.1, phoneScale: 0.82 }));
check("no keyframes means live sliders during export",
  Z.getEffectiveZoom({ keyframes: [], live: LIVE, videoTime: 3, isExporting: true }).vScale === 2);

const KF = [
  { id: "a", time: 2, scale: 1.5, offX: 1, offY: 2, handZoom: 1, handPanX: 0, handPanY: 0 },
  { id: "b", time: 5, scale: 2.5, offX: 3, offY: 4, handZoom: 2, handPanX: 0.5, handPanY: 0.5 },
];

// Before the first lock, playback and export agree on default framing.
// An explicit paused edit can still audition a new lock without changing it.
check("before the first keyframe preview and export share default framing",
  JSON.stringify(Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 1, isExporting: false }))
    === JSON.stringify(Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 1, isExporting: true })));
check("before the first keyframe the export uses defaults",
  JSON.stringify(Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 1, isExporting: true }))
    === JSON.stringify({ vScale: 1, vOffX: 0, vOffY: 0, hZoom: 1, hPanX: 0, hPanY: 0, phoneScale: 0.82 }));

// Between locks: the active lock, rigidly, in both modes.
check("between keyframes the active lock applies",
  Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 3, isExporting: false }).vScale === 1.5
    && Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 3, isExporting: true }).vOffX === 1);
check("the second lock takes over at its timestamp",
  Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 6, isExporting: true }).vScale === 2.5);

// Past the last lock: the lock holds, in both modes. The preview used to fall
// back to the sliders here, which showed a framing the export would not bake;
// locked values apply in preview and export alike so the two agree.
check("past the last keyframe the preview keeps the last lock",
  Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 9, isExporting: false }).vScale === 2.5
    && Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 9, isExporting: false }).hPanX === 0.5);
check("past the last keyframe the export keeps the last lock",
  Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 9, isExporting: true }).vScale === 2.5
    && Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 9, isExporting: true }).hPanX === 0.5);

check("a paused draft can preview the next zoom after an existing lock",
  Z.getEffectiveZoom({ keyframes: KF, live: { ...LIVE, phoneScale: 0.95 }, videoTime: 6, isEditing: true, isExporting: false }).hZoom === 1.5
    && Z.getEffectiveZoom({ keyframes: KF, live: { ...LIVE, phoneScale: 0.95 }, videoTime: 6, isEditing: true, isExporting: false }).phoneScale === 0.95);
check("export ignores an uncommitted preview draft",
  Z.getEffectiveZoom({ keyframes: KF, live: LIVE, videoTime: 6, isEditing: true, isExporting: true }).hZoom === 2);
check("multiple hand and phone locks replay zoom-in and zoom-out at exact boundaries",
  (() => {
    let locks = [];
    for (const [time, handZoom, phoneScale] of [[0, 1, 0.82], [2, 2, 1], [5, 0.8, 0.5]]) {
      locks = Z.captureZoomLock(locks, time, { ...LIVE, handZoom, phoneScale });
    }
    return [[0, 1, 0.82], [1.99, 1, 0.82], [2, 2, 1], [4.99, 2, 1], [5, 0.8, 0.5], [8, 0.8, 0.5]]
      .every(([videoTime, handZoom, phoneScale]) => [false, true].every((isExporting) => {
        const actual = Z.getEffectiveZoom({ keyframes: locks, live: LIVE, videoTime, isExporting });
        return actual.hZoom === handZoom && actual.phoneScale === phoneScale;
      }));
  })());

// Capture: a lock within 0.05s updates in place, otherwise it appends.
const captured = Z.captureZoomLock(KF, 2.02, { scale: 9, offX: 0, offY: 0, handZoom: 1, handPanX: 0, handPanY: 0 });
check("a near-duplicate timestamp updates the lock in place",
  captured.length === 2 && captured.some((k) => k.id === "a" && k.scale === 9));
const appended = Z.captureZoomLock(KF, 3, { scale: 9, offX: 0, offY: 0, handZoom: 1, handPanX: 0, handPanY: 0 });
check("a distinct timestamp appends a lock",
  appended.length === 3 && appended.some((k) => k.time === 3));
check("sorting never mutates the input",
  (() => {
    const unsorted = [KF[1], KF[0]];
    const sorted = Z.sortKeyframes(unsorted);
    return sorted[0].id === "a" && unsorted[0].id === "b";
  })());
check("removing a lock keeps the rest",
  Z.removeZoomKeyframe(KF, "a").length === 1 && Z.removeZoomKeyframe(KF, "a")[0].id === "b");

// Timeline ticks aim for roughly 6–10 visible marks.
check("tick intervals follow duration",
  Z.tickInterval(90) === 10 && Z.tickInterval(40) === 5 && Z.tickInterval(20) === 2
    && Z.tickInterval(8) === 1 && Z.tickInterval(3) === 0.5);
check("time formats as m:ss.d",
  DC.formatTime(0) === "0:00.0" && DC.formatTime(65.25) === "1:05.2" && DC.formatTime(9.99) === "0:09.9");

// Export naming carries the render facts and no product branding.
check("export filenames stay neutral and unbranded",
  DC.buildExportFilename({ device: "s24", preset: "tiktok", width: 1080, height: 1920, ext: "mp4" })
    === "demo-cta-s24-tiktok-1080x1920.mp4");
check("export filenames carry no superseded app branding",
  !/mockreel|phoneframe|hookforge/i.test(
    DC.buildExportFilename({ device: "s24", preset: "tiktok", width: 1080, height: 1920, ext: "mp4" })));
check("export filenames sanitize hostile parts",
  DC.buildExportFilename({ device: "S24 Ultra!", preset: "", width: 1080.7, height: 1920.2, ext: "webm" })
    === "demo-cta-s24-ultra-preset-1081x1920.webm");
check("TikTok is the only output size and transparency is unavailable",
  DC.PRESETS.length === 1 && DC.PRESETS[0].id === "tiktok" &&
  DC.PRESETS[0].w === 1080 && DC.PRESETS[0].h === 1920 &&
  !DC.BACKGROUNDS.some((bg) => bg.id === "transparent"));

check("an mp4 recording opens with an ftyp box",
  DC.sniffRecordingContainer(new Uint8Array([0x00, 0x00, 0x00, 0x20, 0x66, 0x74, 0x79, 0x70])) === "mp4");
check("a webm recording opens with the EBML header",
  DC.sniffRecordingContainer(new Uint8Array([0x1a, 0x45, 0xdf, 0xa3, 0x93, 0x42, 0x82, 0x88])) === "webm");
check("a truncated header sniffs as nothing, not as a guess",
  DC.sniffRecordingContainer(new Uint8Array([0x00, 0x00, 0x00])) === null
    && DC.sniffRecordingContainer(new Uint8Array(8)) === null
    && DC.sniffRecordingContainer(new Uint8Array([0x3c, 0x21, 0x44, 0x4f, 0x43, 0x54, 0x59, 0x50])) === null);

// Catalog parity with the standalone app plus iPhone, Web/Browser, and Desktop/Monitor frames (ADR 0256).
check("the device catalog survived the port",
  DC.DEVICES.length === 11 && DC.DEVICES[0].id === "s24" && DC.DEVICES[6].id === "lg_g8"
    && DC.DEVICES[7].id === "iphone_16_pro" && DC.DEVICES[8].id === "browser_window"
    && DC.DEVICES[9].id === "desktop_browser" && DC.DEVICES[10].id === "desktop_monitor");
// Every frame carries its frame-type tag (ADR 0260): handsets are Phone,
// the portrait window-bar frame is Web / Browser, and the landscape widescreen
// frames are Desktop / Monitor.
check("every device frame carries its frame-type tag",
  DC.DEVICES.every((d) => d.kind === "phone" || d.kind === "browser" || d.kind === "desktop")
    && DC.DEVICES.filter((d) => d.kind === "browser").length === 1
    && DC.DEVICES.filter((d) => d.kind === "desktop").length === 2
    && DC.DEVICE_KIND_LABELS.phone === "Phone"
    && DC.DEVICE_KIND_LABELS.browser === "Web / Browser"
    && DC.DEVICE_KIND_LABELS.desktop === "Desktop / Monitor"
    && DC.deviceKindTag(DC.DEVICES[7]) === "Phone"
    && DC.deviceKindTag(DC.DEVICES[8]) === "Web / Browser"
    && DC.deviceKindTag(DC.DEVICES[9]) === "Desktop / Monitor"
    && DC.deviceKindTag(DC.DEVICES[10]) === "Desktop / Monitor");
check("the preset catalog survived the port",
  DC.PRESETS.length === 1 && DC.PRESETS[0].id === "tiktok");
// Aurora Waves was removed deliberately (a catalog trim, not port drift),
// and six low-pick motions followed in ADR 0018 — so the animation count is
// 9 and each absence is pinned below. The accent count is 7 since
// Dec 10 2026 (Kasra's order): the standing five plus amber and a
// near-black, the dark colour he named.
check("backgrounds, animations, environments and accents survived the port",
  DC.BACKGROUNDS.length === 7 && DC.ANIMATIONS.length === 9
    && DC.ENVIRONMENTS.length === 5 && DC.ACCENT_SWATCHES.length === 7
    && DC.ACCENT_SWATCHES.includes("#8b5cf6")
    && DC.ACCENT_SWATCHES.includes("#ffb02e")
    && DC.ACCENT_SWATCHES.includes("#17181c"));

check("the animation catalog holds nine motions, without Aurora or the six retired in ADR 0018",
  DC.ANIMATIONS.some((a) => a.id === "bloom") && DC.ANIMATIONS.some((a) => a.id === "embers")
    && DC.ANIMATIONS.some((a) => a.id === "meteor")
    && !DC.ANIMATIONS.some((a) => a.id === "aurora")
    && !["float", "pulse", "rays", "orbit", "surge", "cascade"].some((id) => DC.ANIMATIONS.some((a) => a.id === id))
    && new Set(DC.ANIMATIONS.map((a) => a.id)).size === 9,
  DC.ANIMATIONS && DC.ANIMATIONS.map((a) => a.id).join(","));
check("defaults match the standalone app, the base look pinned to Real Video (ADR 0374)",
  DC.DEFAULTS.device === "s24_ultra" && DC.DEFAULTS.preset === "tiktok" && DC.DEFAULTS.bg === "lavender"
    && DC.DEFAULTS.anim === "bloom" && DC.DEFAULTS.scale === 0.82
    && DC.DEFAULTS.hookDuration === 1.8 && DC.DEFAULTS.ctaDuration === 2
    && DC.DEFAULTS.overlayAccent === "#c8ff2e" && DC.DEFAULTS.viewMode === "realistic");
check("slider ranges match the standalone app",
  DC.RANGES.scale.min === 0.3 && DC.RANGES.videoScale.max === 3
    && DC.RANGES.handPan.step === 0.005 && DC.RANGES.screen.step === 0.001
    && DC.RANGES.hookDuration.min === 0.8 && DC.RANGES.ctaDuration.max === 5);

// Onboarding shows itself once. The rule lives in a pure module precisely so it
// can be asserted as behaviour: a tour auto-opens the first time its route is
// reached, never again on its own, and is always re-openable by hand.
const ST = loadModule(path.resolve(__dirname, "..", "src", "lib", "onboarding", "seenTours.js"));
function fakeStorage(initial) {
  const data = new Map(Object.entries(initial || {}));
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
  };
}
check("a tour nobody has opened is not seen",
  ST.hasSeenTour({}, "create") === false && ST.hasSeenTour({ create: 1 }, "create") === true);
check("marking a tour seen persists it and is idempotent",
  (() => {
    const s = fakeStorage();
    const once = ST.markTourSeen(s, {}, "create");
    if (!ST.hasSeenTour(once, "create")) return false;
    // Identity on the second call, so a state holder can skip re-rendering.
    return ST.markTourSeen(s, once, "create") === once;
  })());
check("a seen tour survives a reload through storage",
  (() => {
    const s = fakeStorage();
    ST.markTourSeen(s, {}, "create");
    return ST.hasSeenTour(ST.readSeenTours(s), "create");
  })());
check("seen state is per tour, so one page does not suppress another",
  (() => {
    const s = fakeStorage();
    const seen = ST.markTourSeen(s, {}, "create");
    return ST.hasSeenTour(seen, "create") && !ST.hasSeenTour(seen, "brand");
  })());
// The failure that matters: unreadable state must read as EMPTY, never as
// "everything seen". Reading it as full suppresses every tour forever and the
// only symptom is onboarding that never appears again.
check("corrupt or unexpected stored state reads as nothing seen",
  ["not json at all", "[1,2,3]", '"a string"', "42", "null", "[]"].every((raw) => {
    const s = fakeStorage({ [ST.SEEN_TOURS_STORAGE_KEY]: raw });
    return Object.keys(ST.readSeenTours(s)).length === 0;
  }));
check("storage that throws still lets the tour be treated as unseen, then seen",
  (() => {
    const hostile = {
      getItem() { throw new Error("denied"); },
      setItem() { throw new Error("denied"); },
    };
    let seen = ST.readSeenTours(hostile);
    if (ST.hasSeenTour(seen, "create")) return false;
    // Must not throw: the tour opens, it just opens again next visit.
    seen = ST.markTourSeen(hostile, seen, "create");
    return ST.hasSeenTour(seen, "create");
  })());

// Seen means COMPLETED now, not opened (audit 2026-11-14, finding 13). A
// tour dismissed early is recorded as a dismissal: it earns exactly one
// re-offer on the next eligible visit, and a second dismissal ends the
// offers. These checks pin that arithmetic as behaviour.
check("a tour never opened and never dismissed may auto-open",
  ST.shouldAutoOpenTour({}, {}, "create") === true);
check("a completed tour never auto-opens again",
  ST.shouldAutoOpenTour({ create: 1 }, {}, "create") === false);
check("one early dismissal earns exactly one re-offer",
  (() => {
    const s = fakeStorage();
    const once = ST.markTourDismissed(s, {}, "create");
    if (ST.tourDismissalCount(once, "create") !== 1) return false;
    if (!ST.shouldAutoOpenTour({}, once, "create")) return false;
    // The dismissal survives a reload, so the re-offer lands next visit.
    return ST.tourDismissalCount(ST.readDismissedTours(s), "create") === 1;
  })());
check("a second early dismissal ends the offers, and the count is capped",
  (() => {
    const s = fakeStorage();
    let dismissed = ST.markTourDismissed(s, {}, "create");
    dismissed = ST.markTourDismissed(s, dismissed, "create");
    if (ST.shouldAutoOpenTour({}, dismissed, "create")) return false;
    // Past the cap the ledger stops changing — identity, like markTourSeen.
    return ST.markTourDismissed(s, dismissed, "create") === dismissed;
  })());
check("completion wins over dismissals: a seen tour stays silent",
  (() => {
    const s = fakeStorage();
    let dismissed = ST.markTourDismissed(s, {}, "create");
    dismissed = ST.markTourDismissed(s, dismissed, "create");
    return ST.shouldAutoOpenTour({ create: 1 }, dismissed, "create") === false;
  })());
check("corrupt dismissal state reads as never dismissed",
  ["not json at all", "[1,2,3]", '"a string"', "42", "null", "[]",
   '{"create": "yes"}', '{"create": -2}', '{"create": 0}'].every((raw) => {
    const s = fakeStorage({ [ST.DISMISSED_TOURS_STORAGE_KEY]: raw });
    return ST.tourDismissalCount(ST.readDismissedTours(s), "create") === 0;
  }));

// How a clip is fitted to the phone screen. The bug these exist for: "fill" was
// unreachable in the floating phone because the only branch was
// `contain ? min : max`, so the one control whose purpose is "no bars" silently
// behaved like cover. The hand-held phone implemented it. These assert the
// behaviour numerically so the two renderers cannot disagree again.
const FIT = loadModule(path.resolve(__dirname, "..", "src", "demoCta", "fit.js"));
// A 9:16 clip in a real s24 screen area: taller than the clip, so cover crops
// the sides, contain pads top and bottom, and fill stretches.
const SCREEN = { screenW: 916, screenH: 2083 };
const CLIP = { videoW: 1080, videoH: 1920 };
const fitOf = (fit, extra = {}) =>
  FIT.fitVideoToScreen({ fit, ...CLIP, ...SCREEN, scale: 1, ...extra });

check("fill stretches to the screen box instead of behaving like cover",
  (() => {
    const f = fitOf("fill");
    // The whole point: exactly the screen, no gap, aspect ignored.
    return f.dw === SCREEN.screenW && f.dh === SCREEN.screenH;
  })());
check("fill is genuinely different from cover for a mismatched aspect",
  (() => {
    // If these were equal, the bug is back. Cover overflows on width; fill does
    // not overflow at all.
    const cover = fitOf("cover");
    const fill = fitOf("fill");
    return cover.dw > SCREEN.screenW && fill.dw === SCREEN.screenW;
  })());
check("cover fills the screen and contain shows the whole clip",
  (() => {
    const cover = fitOf("cover");
    const contain = fitOf("contain");
    const coversBoth = cover.dw >= SCREEN.screenW && cover.dh >= SCREEN.screenH;
    const containsBoth = contain.dw <= SCREEN.screenW && contain.dh <= SCREEN.screenH;
    return coversBoth && containsBoth && contain.dw === SCREEN.screenW;
  })());
check("only contain leaves the screen uncovered",
  (() => {
    const gap = (fit) =>
      FIT.leavesUncoveredScreen({ fit, ...CLIP, ...SCREEN, scale: 1 });
    return gap("cover") === false && gap("fill") === false && gap("contain") === true;
  })());
check("an unknown fit mode falls back to cover rather than breaking",
  (() => {
    const weird = fitOf("nonsense");
    return weird.dw === fitOf("cover").dw && weird.dh === fitOf("cover").dh;
  })());
check("zoom applies in every mode, and below 1 re-opens a gap in cover",
  (() => {
    const coverZoomedOut = fitOf("cover", { scale: 0.85 });
    const fillZoomedOut = fitOf("fill", { scale: 0.85 });
    const zoomed = coverZoomedOut.dw < fitOf("cover").dw;
    return zoomed
      && fillZoomedOut.dw === SCREEN.screenW * 0.85
      && FIT.leavesUncoveredScreen({ fit: "cover", ...CLIP, ...SCREEN, scale: 0.85 }) === true;
  })());
check("missing dimensions produce no box rather than NaN geometry",
  [{}, { videoW: 0, videoH: 1920 }, { videoW: 1080, videoH: 0 },
   { ...CLIP, screenW: 0 }, { ...CLIP, screenH: 0 }].every((bad) =>
    FIT.fitVideoToScreen({ fit: "cover", scale: 1, ...bad }) === null));
check("a nonsense zoom is treated as 1 rather than blanking the screen",
  (() => {
    const zero = fitOf("cover", { scale: 0 });
    const nan = fitOf("cover", { scale: NaN });
    return zero.dw === fitOf("cover").dw && nan.dw === fitOf("cover").dw;
  })());

// What the founder is told when a request fails. The 502 rule is the one that
// matters: our handlers always answer with a JSON detail, so a bodyless 502 came
// from the edge -- the app restarting -- and reporting it as a raw status sends
// people to retry work that never started.
const EM = loadModule(path.resolve(__dirname, "..", "src", "lib", "errorMessage.js"));
check("a handler's own detail is preferred over anything generic",
  EM.errorMessageFor({ response: { status: 502, data: { detail: "Storage recovery failed." } } })
    === "Storage recovery failed.");
check("a bodyless 502 is reported as a restart, not as a raw status",
  (() => {
    const msg = EM.errorMessageFor({ response: { status: 502, data: "" } });
    return msg.includes("restarted") && !msg.includes("502");
  })());
check("a bodyless 502 from an error with no data at all is still named",
  EM.errorMessageFor({ response: { status: 502 } }).includes("restarted"));
check("other statuses keep their own message",
  EM.errorMessageFor({ message: "Request failed with status code 500" })
    === "Request failed with status code 500");
check("nothing usable falls back to a generic line",
  EM.errorMessageFor({}) === "Something went wrong. Please try again.");

// ---------------------------------------------------------------------------
// copyCase.js -- the last mile of the capitalization passes.
//
// The source was swept twice for lowercase copy that ships to the founder
// (0e40336, 91e5931). Neither could reach text a MODEL wrote: angles, tailored
// template outcomes and strategy fields are generated from schema examples that
// read like "the concrete problem this angle speaks to", so every one of them
// opens lowercase and renders that way.
//
// These assertions exist because getting this wrong in the obvious direction is
// silent. A naive capitalize-after-a-space on the JSX continuation literals in
// CreateVideo.jsx turns "...below " + "before rendering" into "...below
// Before rendering" -- a real sentence, broken. So the first, second and third
// cases below are the shapes a careless version produces.
const SC = loadModule(path.resolve(__dirname, "..", "src", "lib", "copyCase.js"));

check("a lowercase opening sentence is capitalized",
  SC.sentenceCase("develop it, stop at the reach") === "Develop it, stop at the reach",
  SC.sentenceCase("develop it, stop at the reach"));
check("a second sentence after a full stop is capitalized too",
  SC.sentenceCase("nothing gets finished. it stays with them")
    === "Nothing gets finished. It stays with them",
  SC.sentenceCase("nothing gets finished. it stays with them"));
check("text that is already correct is returned untouched",
  SC.sentenceCase("Leaves them wanting the answer.") === "Leaves them wanting the answer.");
check("a leading email is never touched -- a broken mailto is worse than a lowercase letter",
  SC.sentenceCase("privacy@hookforge.app is the address") === "privacy@hookforge.app is the address",
  SC.sentenceCase("privacy@hookforge.app is the address"));
check("a leading bare domain is left alone rather than link-broken",
  SC.sentenceCase("taskly.com/sync is where it happens") === "taskly.com/sync is where it happens",
  SC.sentenceCase("taskly.com/sync is where it happens"));
check("a value that does not open with a letter is out of scope",
  SC.sentenceCase("9:16 pacing keeps it vertical") === "9:16 pacing keeps it vertical",
  SC.sentenceCase("9:16 pacing keeps it vertical"));
check("a brand name with an internal capital keeps its own spelling",
  SC.sentenceCase("iOS") === "iOS" && SC.sentenceCase("iPhone users") === "iPhone users",
  `${SC.sentenceCase("iOS")} / ${SC.sentenceCase("iPhone users")}`);
check("empty, null and undefined are empty strings, not crashes",
  SC.sentenceCase("") === "" && SC.sentenceCase(null) === "" && SC.sentenceCase(undefined) === "");
check("the trimmed variant strips leading and trailing whitespace",
  SC.sentenceCaseTrimmed("  stops mid-scroll  ") === "Stops mid-scroll",
  SC.sentenceCaseTrimmed("  stops mid-scroll  "));

// ---------------------------------------------------------------------------
// Caption/CTA overlay catalogs: every selectable font must resolve to a file
// on disk (canvas falls back silently otherwise), every animation must be a
// pure function of video time (wall-clock would make the export differ from
// the preview), and the two legacy defaults must reproduce their old output
// exactly so existing renders do not change.
// ---------------------------------------------------------------------------
console.log("=".repeat(70));
console.log("frontend/src/demoCta/overlays.js + constants.js");
console.log("=".repeat(70));

const OV = loadModule(path.resolve(__dirname, "..", "src", "demoCta", "overlays.js"));
// DC (demoCta/constants.js) is already loaded above; the overlay catalogs ride it.

check("nine overlay fonts with unique ids, Anton first, Sora retired",
  Array.isArray(DC.OVERLAY_FONTS) && DC.OVERLAY_FONTS.length === 9 &&
  DC.OVERLAY_FONTS[0].id === "anton" &&
  new Set(DC.OVERLAY_FONTS.map((f) => f.id)).size === 9 &&
  !DC.OVERLAY_FONTS.some((f) => f.id === "sora"),
  DC.OVERLAY_FONTS && DC.OVERLAY_FONTS.map((f) => f.id).join(","));

check("every overlay font file exists under public/fonts with an @font-face rule",
  (() => {
    const css = fs.readFileSync(path.resolve(__dirname, "..", "src", "index.css"), "utf8");
    return DC.OVERLAY_FONTS.every((f) =>
      css.includes(`font-family: "${f.label}"`) &&
      fs.existsSync(path.resolve(__dirname, "..", "public", "fonts", `${f.id}-latin-400-normal.woff2`)));
  })(),
  "missing woff2 or @font-face block");

check("eighteen overlay animations with unique ids, punch and rise present",
  Array.isArray(DC.OVERLAY_ANIMS) && DC.OVERLAY_ANIMS.length === 18 &&
  new Set(DC.OVERLAY_ANIMS.map((a) => a.id)).size === 18 &&
  !DC.OVERLAY_ANIMS.some((a) => a.id === "underline") &&
  !DC.OVERLAY_ANIMS.some((a) => a.id === "spotlight") &&
  DC.OVERLAY_ANIMS.some((a) => a.id === "punch") &&
  DC.OVERLAY_ANIMS.some((a) => a.id === "rise") &&
  DC.OVERLAY_ANIMS.some((a) => a.id === "whip") &&
  DC.OVERLAY_ANIMS.some((a) => a.id === "thud"),
  DC.OVERLAY_ANIMS && DC.OVERLAY_ANIMS.map((a) => a.id).join(","));

check("every new overlay entrance is deterministic and shared-channel (hook and end card agree)",
  ["whip", "backslide", "slam", "bounce", "flicker", "glitch", "spotlight", "wipe", "sway", "thud"].every((id) => {
    const a = OV.overlayIntro(id, 0.2, 2);
    const b = OV.overlayIntro(id, 0.2, 2);
    return JSON.stringify(a) === JSON.stringify(b)
      && Number.isFinite(a.alpha) && Number.isFinite(a.dxEm) && Number.isFinite(a.dyEm)
      && Number.isFinite(a.rise01) && Number.isFinite(a.reveal01) && Number.isFinite(a.glow01);
  }),
  "new entrance diverged or left a shared channel non-finite");

check("overlay motion is a pure function of its arguments (deterministic)",
  JSON.stringify(OV.overlayIntro("slide", 0.2, 2)) === JSON.stringify(OV.overlayIntro("slide", 0.2, 2)) &&
  JSON.stringify(OV.overlayIntro("glow", 1.1, 3)) === JSON.stringify(OV.overlayIntro("glow", 1.1, 3)),
  "same inputs diverged");

check("overlay motion reads no wall-clock",
  !/(performance\.now|Date\.now|new Date\(|Math\.random)/.test(
    fs.readFileSync(path.resolve(__dirname, "..", "src", "demoCta", "overlays.js"), "utf8")
      .split("export function overlayIntro")[1].split("export function revealLines")[0]),
  "time source leaked into overlayIntro");

check("punch at t=0 starts overscaled and invisible",
  (() => {
    const m = OV.overlayIntro("punch", 0, 2);
    return m.alpha === 0 && Math.abs(m.scale - 1.24) < 1e-9;
  })(),
  JSON.stringify(OV.overlayIntro("punch", 0, 2)));

check("unknown animation ids fall back to punch",
  JSON.stringify(OV.overlayIntro("nope", 0.2, 2)) === JSON.stringify(OV.overlayIntro("punch", 0.2, 2)),
  "unlisted style diverged from punch");

check("rise at rest matches the legacy fade-plus-lift exactly",
  (() => {
    const m = OV.overlayIntro("rise", 0.2, 2, 0.4, 0);
    const e = 1 - Math.pow(1 - Math.min(1, 0.2 / 0.4), 3);
    return Math.abs(m.alpha - e) < 1e-9 && Math.abs(m.rise01 - (1 - e)) < 1e-9;
  })(),
  JSON.stringify(OV.overlayIntro("rise", 0.2, 2, 0.4, 0)));

check("steady has no entrance and typewriter reveals progressively",
  (() => {
    const s = OV.overlayIntro("steady", 0.05, 2);
    const t0 = OV.revealLines(["ab", "cd"], 0);
    const t1 = OV.revealLines(["ab", "cd"], 1);
    const half = OV.revealLines(["ab", "cd"], 0.5);
    return s.alpha === 1 && s.scale === 1 &&
      JSON.stringify(t0) === JSON.stringify(["", ""]) &&
      JSON.stringify(t1) === JSON.stringify(["ab", "cd"]) &&
      half.join("").length === 2;
  })(),
  "steady moved or typewriter mis-split");

check("overlay size range is 70-130%",
  DC.RANGES.overlayScale.min === 0.7 && DC.RANGES.overlayScale.max === 1.3,
  JSON.stringify(DC.RANGES.overlayScale));

check("overlay defaults preserve the long-standing look",
  DC.DEFAULTS.captionFont === "anton" && DC.DEFAULTS.ctaFont === "anton" &&
  DC.DEFAULTS.captionAnim === "punch" && DC.DEFAULTS.ctaAnim === "rise" &&
  DC.DEFAULTS.captionScale === 1 && DC.DEFAULTS.ctaScale === 1 &&
  DC.DEFAULTS.textStyle === "signature",
  JSON.stringify({ f: DC.DEFAULTS.captionFont, a: DC.DEFAULTS.captionAnim, s: DC.DEFAULTS.captionScale, t: DC.DEFAULTS.textStyle }));

// One shared text treatment for hook, story and end card: three styles, the
// default is the long-standing signature look, and every painter falls back
// to it for unknown ids so a stale stored value never blanks the text.
check("three overlay text styles with signature default and fallback",
  Array.isArray(DC.TEXT_STYLES) && DC.TEXT_STYLES.length === 3 &&
  new Set(DC.TEXT_STYLES.map((s) => s.id)).size === 3 &&
  DC.DEFAULTS.textStyle === "signature" &&
  DC.TEXT_STYLES.some((s) => s.id === "signature") &&
  ["highlight", "glow"].every((id) => DC.TEXT_STYLES.some((s) => s.id === id)) &&
  ["outline", "clean", "sticker"].every((id) => !DC.TEXT_STYLES.some((s) => s.id === id)) &&
  ["signature", "highlight", "glow", "nope"].every((id) => {
    const paints = (draw, props) => {
      const calls = [];
      const ctx = new Proxy({}, { get: (_, key) => key === "measureText" ? (text) => ({ width: text.length * 20 }) : (...args) => calls.push([key, ...args]), set: (_, key, value) => { calls.push([key, value]); return true; } });
      draw(ctx, 1080, 1920, 1, { ...props, textStyle: id });
      return calls;
    };
    // Every style (plus unknown ids, via the signature fallback) paints
    // without throwing on both painters.
    const hook = paints(OV.drawHookOverlay, { text: "Hi", duration: 4, accent: "#c8ff2e" });
    const end = paints((c, w, h, t, p) => OV.drawEndCard(c, w, h, t, p), { headline: "Hi", handle: "@x", duration: 2, accent: "#c8ff2e" });
    const fills = (calls) => calls.filter(([k]) => k === "fillStyle").map(([, v]) => v);
    const painted = hook.length > 0 && end.length > 0;
    if (id === "signature") {
      // Signature paints exactly the old look: dark pill + accent text on
      // the hook, dark pill + white text on the end card.
      return painted && fills(hook).includes("rgba(9,9,12,0.86)") && fills(hook).includes("#c8ff2e") &&
        fills(end).includes("rgba(9,9,12,0.86)") && fills(end).includes("#ffffff");
    }
    return painted;
  }),
  DC.TEXT_STYLES && DC.TEXT_STYLES.map((s) => s.id).join(","));

// The finished text cover (Kasra's order, Nov 30 2026): Export Ready
// builds the cover in the browser from the finished video the card
// already holds — sample candidate frames past the burned-in hook
// window, keep the sharpest, paint the cover text over it. The pure
// arithmetic stands here; the canvas walk itself is pinned by the
// render smoke checks that click the button.
const COVER = loadModule(path.resolve(__dirname, "..", "src", "demoCta", "coverImage.js"));
check("cover candidates start after the burned-in hook window and stay inside the clip",
  (() => {
    const times = COVER.coverCandidateTimes({ duration: 20, hookWindowEnd: 2.25 });
    return times.length === 5 &&
      times.every((t, i) => t > 2.25 && t < 20 && (i === 0 || t > times[i - 1]));
  })());
check("cover candidates with no hook window sample the opening seconds",
  (() => {
    const times = COVER.coverCandidateTimes({ duration: 12, hookWindowEnd: 0 });
    return times.length === 5 && times[0] >= 0 && times[times.length - 1] <= 2 &&
      times.every((t, i) => i === 0 || t > times[i - 1]);
  })());
check("cover candidates survive a clip shorter than the hook window",
  (() => {
    const times = COVER.coverCandidateTimes({ duration: 1.5, hookWindowEnd: 2.25 });
    return times.length === 1 && times[0] >= 0 && times[0] < 1.5;
  })());
check("cover candidates with an unknown duration fall back to the first frame",
  (() => {
    return JSON.stringify(COVER.coverCandidateTimes({ duration: 0 })) === "[0]" &&
      JSON.stringify(COVER.coverCandidateTimes({ duration: NaN })) === "[0]";
  })());
check("a flat frame scores zero sharpness and a busy frame scores above it",
  (() => {
    const flat = new Uint8ClampedArray(8 * 8 * 4).fill(120);
    const busy = new Uint8ClampedArray(8 * 8 * 4);
    for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
      const v = (x + y) % 2 === 0 ? 0 : 255;
      const i = (y * 8 + x) * 4;
      busy[i] = v; busy[i + 1] = v; busy[i + 2] = v; busy[i + 3] = 255;
    }
    return COVER.frameSharpness(flat, 8, 8) === 0 &&
      COVER.frameSharpness(busy, 8, 8) > 0 &&
      COVER.frameSharpness(undefined, 8, 8) === 0 &&
      COVER.frameSharpness(new Uint8ClampedArray(16), 2, 2) === 0;
  })());
check("the cover filename rides the video's own export name",
  (() => {
    return COVER.buildCoverFilename("demo-cta-phone-tiktok-1080x1920.mp4") ===
        "demo-cta-phone-tiktok-1080x1920-cover.png" &&
      COVER.buildCoverFilename("clip") === "clip-cover.png" &&
      COVER.buildCoverFilename("") === "demo-cta-cover.png";
  })());
check("the cover block centres on the lower portion of the frame",
  (() => {
    // A block standing at the hook's seat (top 13%) moves so its
    // centre lands at 70% of the frame height — the lower portion.
    const off = COVER.coverOffsetYForCentre({ y: 250, h: 120 }, 1920);
    return Math.abs((250 + 60 + off * 1920) - 0.7 * 1920) < 1 &&
      COVER.coverOffsetYForCentre(null, 1920) === 0 &&
      COVER.COVER_WIDTH === 1080 && COVER.COVER_HEIGHT === 1920;
  })());
// The cover text's position control (Kasra's order, Dec 10 2026):
// steps move the painted block from its standing centre, the
// default is the standing centre exactly, and the travel clamps
// so the whole block always stays inside the frame's safe band.
check("the cover text position steps move the block and clamp inside the frame (Dec 10 2026)",
  (() => {
    if (typeof COVER.coverOffsetYForSteps !== "function" ||
        typeof COVER.coverStepsRange !== "function" ||
        typeof COVER.clampCoverSteps !== "function") return false;
    const bounds = { y: 250, h: 120 };
    const centre = (steps) => 250 + 60 + COVER.coverOffsetYForSteps(bounds, 1920, steps) * 1920;
    const range = COVER.coverStepsRange(bounds, 1920);
    return COVER.coverOffsetYForSteps(bounds, 1920, 0) === COVER.coverOffsetYForCentre(bounds, 1920) &&
      Math.abs(centre(3) - 0.76 * 1920) < 1 &&
      Math.abs(centre(-2) - 0.66 * 1920) < 1 &&
      centre(100) <= 0.95 * 1920 - 60 + 1 &&
      centre(-100) >= 0.05 * 1920 + 60 - 1 &&
      COVER.clampCoverSteps(100, bounds, 1920) === range.max &&
      COVER.clampCoverSteps(-100, bounds, 1920) === range.min &&
      COVER.coverOffsetYForSteps(null, 1920, 5) === 0;
  })());

// Paused/idle preview paints on demand, not per frame. A paused clip with
// settled settings renders the same frame forever, so the draw loop must
// only reschedule while the video plays and paint single dirty frames
// otherwise; the time-smoothing tick must likewise park when paused. A
// paused seek repaints through the `seeked` event, not the scrub handler:
// seekTo sets currentTime and deliberately paints nothing (a synchronous
// paint would show the stale pre-seek frame), so the landed frame arrives
// via onSeekedPaint. Each row names one behavior and the source shape that
// carries it; rows must match, except the one marked "absent". A failing
// row names the breakage, so a dropped listener or a resurrected always-on
// loop reads as the behavior that broke.
const PREVIEW_WIRING_ROWS = [
  ["draw reschedules only while playing",
    /if \(playing\) rafRef\.current = requestAnimationFrame\(draw\)/],
  ["paused changes and seeks paint one dirty frame",
    /dirtyRef\.current = false;\s*\n\s*paintFrame\(canvas/],
  ["the smoothing tick parks while paused",
    /if \(!video \|\| video\.paused\) return;/],
  // Anchored to line start: the conditional reschedules (`if (playing) …`
  // and `kick`'s guarded schedule carry an `if` before `rafRef` and must
  // not match. Only a bare statement-own-line reschedule is the old
  // always-on loop.
  ["no unconditional reschedule at the end of draw",
    /\n\s*rafRef\.current = requestAnimationFrame\(draw\);\s*\n\s*\};/, "absent"],
  ["the preview video repaints on seeked",
    /addEventListener\("seeked", onSeekedPaint\)/],
  ["the seeked handler marks dirty then kicks one frame",
    /onSeekedPaint = \(\) => \{\s*\n\s*dirtyRef\.current = true;\s*\n\s*kick\(\);/],
  ["the seeked listener is cleaned up",
    /removeEventListener\("seeked", onSeekedPaint\)/],
];
const editorSrc = fs.readFileSync(path.join(__dirname, "..", "src", "demoCta", "DemoCtaEditor.jsx"), "utf8");
const previewHookSrc = fs.readFileSync(path.join(__dirname, "..", "src", "demoCta", "usePreviewLoop.js"), "utf8");
// Transport lives in the hook, composition in the editor: wiring rows match
// across both files, while scrub/focus-ring rows below keep reading the
// editor through previewSrc.
const previewSrc = editorSrc + previewHookSrc;
const trimSrc = fs.readFileSync(path.join(__dirname, "..", "src", "demoCta", "TrimTimeline.jsx"), "utf8");
check("each Demo + CTA clip carries start and end controls on the compact timeline",
  editorSrc.includes("<TrimTimeline") && ["base", "append"].every((id) => editorSrc.includes(`id: "${id}"`)) &&
    trimSrc.includes('["start", "end"]') && trimSrc.includes('type="range"'),
  "a clip has no start/end control, so its kept frames cannot be chosen");
const brokenPreviewWiring = PREVIEW_WIRING_ROWS
  .filter(([, re, kind]) => (kind === "absent") === re.test(previewSrc))
  .map(([name]) => name);
check("the paused preview paints on demand with no parked per-frame work",
  brokenPreviewWiring.length === 0,
  brokenPreviewWiring.length ? `broken: ${brokenPreviewWiring.join("; ")}` : "paused preview paints on demand");

// Keyboard and screen-reader access to the scrub strip. The ticks and the
// transport buttons already seek, but continuous scrubbing lived on a
// pointer-only surface; the strip is a slider with arrow/Home/End handling,
// and every pressable without its own inline ring shares .focus-ring.
// Rows must match, except the one marked "absent".
const SCRUB_A11Y_ROWS = [
  ["the scrub strip exposes a slider", /role="slider"[\s\S]{0,400}tabIndex=\{0\}/, "editor"],
  ["the slider reports range, position and a spoken value",
    /aria-valuemin[\s\S]{0,200}aria-valuemax[\s\S]{0,200}aria-valuenow[\s\S]{0,300}aria-valuetext/, "editor"],
  ["arrow keys scrub a second each way",
    /"ArrowLeft"[\s\S]{0,120}currentTime - 1[\s\S]{0,300}"ArrowRight"[\s\S]{0,120}currentTime \+ 1/, "editor"],
  ["Home and End jump to the clip ends",
    /"Home"\) handleSeek\(0\)[\s\S]{0,60}handleSeek\(duration\)/, "editor"],
  ["the shared focus ring exists in the stylesheet",
    /\.focus-ring:focus-visible/, "css"],
  ["Chip carries the focus ring to every pill",
    /pill-studio focus-ring/, "chip"],
];
const cssSrc = fs.readFileSync(path.join(__dirname, "..", "src", "index.css"), "utf8");
const chipSrc = fs.readFileSync(path.join(__dirname, "..", "src", "components", "Chip.jsx"), "utf8");
const scrubA11ySources = { editor: previewSrc, css: cssSrc, chip: chipSrc };
const brokenScrubA11y = SCRUB_A11Y_ROWS
  .filter(([, re, where]) => !re.test(scrubA11ySources[where]))
  .map(([name]) => name);
// Ten ringless patterns share the class (presets, entrances, fonts, accents,
// swatches, view modes, scenes, look delete, keyframe jump/remove, summaries);
// the count pins the habit against wholesale removal without freezing adds.
if ((editorSrc.match(/focus-ring/g) || []).length < 10) {
  brokenScrubA11y.push("fewer than ten editor controls share focus-ring");
}
check("the scrub strip is keyboard-operable with visible focus",
  brokenScrubA11y.length === 0,
  brokenScrubA11y.length ? `broken: ${brokenScrubA11y.join("; ")}` : "scrub strip is a keyboard slider with focus rings");

check("an empty optional CTA handle draws no placeholder chip or arrow", (() => {
  const paint = (handle) => {
    const calls = [];
    const ctx = new Proxy({}, {
      get: (_, key) => key === "measureText"
        ? (text) => ({ width: text.length * 20 })
        : (...args) => calls.push([key, ...args]),
      set: () => true,
    });
    OV.drawEndCard(ctx, 1080, 1920, 1, { headline: "Try it now", handle, duration: 2, accent: "#c8ff2e", anim: "steady" });
    return calls;
  };
  return ["", "   ", null].every((handle) => {
    const calls = paint(handle);
    return calls.some(([op, text]) => op === "fillText" && text === "TRY IT NOW") &&
      !calls.some(([op, text]) => op === "fillText" && text.startsWith("@")) &&
      !calls.some(([op]) => op === "stroke");
  }) && paint("@founder").some(([op, text]) => op === "fillText" && text === "@FOUNDER");
})(), "clearing the optional handle still paints a placeholder chip or arrow");

check("CTA drag and safety bounds follow the painted vertical position", (() => {
  return [[1080, 1920], [360, 640]].every(([cw, ch]) => ["@founder", ""].every((handle) => {
    const positions = [];
    const ctx = new Proxy({}, {
      get: (_, key) => key === "measureText"
        ? (text) => ({ width: text.length * 10 })
        : (...args) => { if (key === "fillText") positions.push(args); },
      set: () => true,
    });
    const initial = OV.getEndCardBounds(cw, ch, "Try it", handle, 0, 0);
    const moved = OV.getEndCardBounds(cw, ch, "Try it", handle, 0, 0.1);
    OV.drawEndCard(ctx, cw, ch, 1, { headline: "Try it", handle, duration: 2, accent: "#c8ff2e", offsetY: 0.1, anim: "steady" });
    const paintedTop = positions[0][2] - Math.round(cw * 0.082) * 1.14 / 2;
    return Math.abs(moved.y - initial.y - ch * 0.1) < 1e-6 &&
      Math.abs(moved.y - paintedTop) < 1e-6;
  }));
})(), "the CTA hit target uses different vertical units than its drawing");

check("checkOverlaySafety passes default centered hook and end card",
  (() => {
    const hb = OV.getHookBounds(1080, 1920, DC.DEFAULTS.hookText, 0, 0, OV.HOOK_FONT, 1);
    const cb = OV.getEndCardBounds(1080, 1920, DC.DEFAULTS.ctaHeadline, DC.DEFAULTS.ctaHandle, 0, 0, OV.HOOK_FONT, 1);
    const hs = OV.checkOverlaySafety(hb, 1080, 1920, 1, "hook");
    const cs = OV.checkOverlaySafety(cb, 1080, 1920, 1, "cta");
    return Boolean(hb && cb && hs.ok && cs.ok);
  })(),
  "default overlay bounds tripped safe-area guard");

check("checkOverlaySafety flags right-rail, bottom-strip, and small-scale issues",
  (() => {
    const hbRight = OV.getHookBounds(1080, 1920, DC.DEFAULTS.hookText, 0.35, 0, OV.HOOK_FONT, 1);
    const hsRight = OV.checkOverlaySafety(hbRight, 1080, 1920, 1, "hook", 0.35, 0);
    const cbBottom = OV.getEndCardBounds(1080, 1920, DC.DEFAULTS.ctaHeadline, DC.DEFAULTS.ctaHandle, 0, 0.3, OV.HOOK_FONT, 1);
    const csBottom = OV.checkOverlaySafety(cbBottom, 1080, 1920, 1, "cta", 0, 0.3);
    const hsSmall = OV.checkOverlaySafety(
      OV.getHookBounds(1080, 1920, DC.DEFAULTS.hookText, 0, 0, OV.HOOK_FONT, 0.72),
      1080,
      1920,
      0.72,
      "hook",
      0,
      0
    );
    return (
      !hsRight.ok && hsRight.issues.some((i) => i.code === "right_rail") &&
      !csBottom.ok && csBottom.issues.some((i) => i.code === "bottom_caption") &&
      !hsSmall.ok && hsSmall.issues.some((i) => i.code === "small_text")
    );
  })(),
  "safe-area guard missed right_rail, bottom_caption, or small_text");

check("resolveCtaWindow anchors last2, last3, and full clip to loaded duration",
  DC.resolveCtaWindow(2, 12, "last2") === 2 &&
  DC.resolveCtaWindow(2, 12, "last3") === 3 &&
  DC.resolveCtaWindow(2, 12, "full") === 12 &&
  DC.resolveCtaWindow(4, 6, "custom") === 6 * 0.45,
  "resolveCtaWindow miscomputed anchored window");

// A clip start point is one number that the preview, the overlay windows and
// the encoder all read. These pin the clamp: never negative, never past the
// shortest run the editor is willing to export, and never inverted.
check("a clip start point trims the head and keeps a usable run", (() => {
  const full = DC.clipWindow(12, 0);
  const mid = DC.clipWindow(12, 3.5);
  const past = DC.clipWindow(12, 99);
  const negative = DC.clipWindow(12, -4);
  const unknown = DC.clipWindow(undefined, 2);
  return full.start === 0 && full.duration === 12 &&
    full.maxStart === 12 - DC.MIN_CLIP_SECONDS &&
    mid.start === 3.5 && mid.duration === 8.5 &&
    past.start === full.maxStart && Math.abs(past.duration - DC.MIN_CLIP_SECONDS) < 1e-9 &&
    negative.start === 0 && negative.duration === 12 &&
    unknown.duration === 0 && unknown.maxStart === 0;
})(), "clipWindow dropped the minimum run or ran past the source");

// The export has to open on the same frame the preview does: decoding starts
// at the segment's own start point, never at frame 0 of the file.
const EXPORT_SRC = fs.readFileSync(path.join(__dirname, "..", "src", "demoCta", "exportTikTok.js"), "utf8");
check("the export decodes from each clip's start point",
  EXPORT_SRC.includes("clipWindow(full, index ? appendStart : baseStart, undefined, index ? appendEnd : baseEnd)") &&
  EXPORT_SRC.includes("const origin = first + run.start;") &&
  EXPORT_SRC.includes("const length = run.duration;"),
  "exportTikTok encodes frame 0 of the file instead of the clip's start point");

check("Story timing clamps to the enabled hook and CTA windows", (() => {
  const config = { clipDuration: 12, hookEnabled: true, hookDuration: 2, ctaEnabled: true, ctaDuration: 3, ctaTimingMode: "last3" };
  const initial = DC.resolveStoryWindow(config);
  const clamped = DC.resolveStoryWindow({ ...config, start: -5, end: 20 });
  const shorter = DC.resolveStoryWindow({ ...config, clipDuration: 6, start: 8, end: 10 });
  const noRoom = DC.resolveStoryWindow({ ...config, ctaTimingMode: "full" });
  const unrestricted = DC.resolveStoryWindow({ ...config, hookEnabled: false, ctaEnabled: false });
  const unloaded = DC.resolveStoryWindow({ ...config, clipDuration: 0 });
  return initial.available && initial.start === 2 && initial.end === 9 &&
    clamped.start === 2 && clamped.end === 9 &&
    shorter.start >= shorter.min && shorter.end <= shorter.max && shorter.end > shorter.start &&
    !noRoom.available && !unloaded.available && unrestricted.start === 0 && unrestricted.end === 12;
})(), "Story overlapped reserved time or failed to clamp after a duration change");

check("Story paints only inside its window using hook styling and local video time", (() => {
  const calls = [];
  const ctx = new Proxy({}, { get: (_, key) => key === "measureText" ? (text) => ({ width: text.length * 20 }) : (...args) => calls.push([key, ...args]), set: (_, key, value) => { calls.push([key, value]); return true; } });
  const style = { text: "Story message", accent: "#abcdef", font: "Anton", anim: "fade", scale: 0.9, offsetY: 0.1 };
  OV.drawStoryOverlay(ctx, 1080, 1920, 1.9, { ...style, start: 2, end: 6 });
  OV.drawStoryOverlay(ctx, 1080, 1920, 6, { ...style, start: 2, end: 6 });
  if (calls.length) return false;
  OV.drawStoryOverlay(ctx, 1080, 1920, 3, { ...style, start: 2, end: 6 });
  const storyCalls = JSON.stringify(calls);
  calls.length = 0;
  OV.drawHookOverlay(ctx, 1080, 1920, 1, { ...style, duration: 4 });
  return calls.some(([key, text]) => key === "fillText" && text === "STORY MESSAGE") && storyCalls === JSON.stringify(calls);
})(), "Story leaked outside its window or diverged from the shared hook painter");

check("CTA variants and builtin look presets are populated",
  Array.isArray(DC.CTA_COPY_VARIANTS) && DC.CTA_COPY_VARIANTS.length === 4 &&
  DC.CTA_COPY_VARIANTS.includes("Start free in your browser — link in bio") &&
  Array.isArray(DC.BUILTIN_LOOK_PRESETS) && DC.BUILTIN_LOOK_PRESETS.length >= 3,
  "missing copy variants or look presets");

// ---------------------------------------------------------------------------
// Image-sequence motion - an uploaded image sits still unless told to move
// (ADR 0354)
// ---------------------------------------------------------------------------
// Until 0354 every uploaded still got the push-in whether the founder
// wanted it or not. Motion is now a per-image pick stored on the entry:
// absent (a fresh upload, or a draft saved before the pick existed)
// resolves to None, each named option resolves to its own transform, and
// the export carries the pick the preview showed.
const SEQ = loadModule(path.resolve(__dirname, "..", "src", "demoCta", "imageSequence.js"));
console.log("\nfrontend/src/demoCta/imageSequence.js - per-image motion (ADR 0354)");

check("a stored image with no motion choice resolves to None",
  SEQ.normalizeImageMotion(undefined) === "none" && SEQ.normalizeImageMotion(null) === "none" &&
  SEQ.normalizeImageMotion("bogus") === "none" && SEQ.DEFAULT_IMAGE_MOTION === "none");
check("the motion catalog offers None plus the six animations",
  JSON.stringify(SEQ.IMAGE_MOTIONS.map((m) => m.id)) === JSON.stringify(["none", "zoom-in", "zoom-out", "pan-right", "pan-left", "pan-up", "pan-down"]) &&
  JSON.stringify(SEQ.IMAGE_MOTIONS.map((m) => m.label)) === JSON.stringify(["None", "Zoom in", "Zoom out", "Pan right", "Pan left", "Pan up", "Pan down"]));
check("a fresh uploaded image sits still for its whole hold",
  [0, 0.5, 1].every((p) => {
    const m = SEQ.imageMotionAt({}, p);
    return m.scale === 1 && m.anchorX === 0.5;
  }));
check("Zoom in is the old automatic push-in, kept as a choice",
  SEQ.imageMotionAt({ motion: "zoom-in" }, 0).scale === 1 &&
  SEQ.imageMotionAt({ motion: "zoom-in" }, 1).scale === 1 + SEQ.IMAGE_PUSH_IN &&
  SEQ.imageMotionAt({ motion: "zoom-in" }, 0.5).anchorX === 0.5);
check("Zoom out starts pushed in and settles on the still",
  SEQ.imageMotionAt({ motion: "zoom-out" }, 0).scale === 1 + SEQ.IMAGE_PUSH_IN &&
  SEQ.imageMotionAt({ motion: "zoom-out" }, 1).scale === 1);
check("each Pan holds one overscan scale and drifts its own way across the frame",
  SEQ.imageMotionAt({ motion: "pan-right" }, 0).anchorX === 0 &&
  SEQ.imageMotionAt({ motion: "pan-right" }, 1).anchorX === 1 &&
  SEQ.imageMotionAt({ motion: "pan-left" }, 0).anchorX === 1 &&
  SEQ.imageMotionAt({ motion: "pan-left" }, 1).anchorX === 0 &&
  SEQ.imageMotionAt({ motion: "pan-up" }, 0).anchorY === 1 &&
  SEQ.imageMotionAt({ motion: "pan-up" }, 1).anchorY === 0 &&
  SEQ.imageMotionAt({ motion: "pan-down" }, 0).anchorY === 0 &&
  SEQ.imageMotionAt({ motion: "pan-down" }, 1).anchorY === 1 &&
  SEQ.imageMotionAt({ motion: "pan-up" }, 0.25).scale === 1 + SEQ.IMAGE_PUSH_IN &&
  SEQ.imageMotionAt({ motion: "pan-down" }, 0.75).scale === 1 + SEQ.IMAGE_PUSH_IN);
check("reduced motion parks every pick, as it parked the push-in",
  SEQ.IMAGE_MOTIONS.every(({ id }) => {
    const m = SEQ.imageMotionAt({ motion: id }, 0.5, true);
    return m.scale === 1 && m.anchorX === 0.5 && m.anchorY === 0.5;
  }));

// The pick round-trips: it is written on the entry at upload, survives the
// draft's JSON-shaped document, rides the export's image set, and stands
// in the export edit key so a changed pick retires a stale export file.
const roundTripped = JSON.parse(JSON.stringify({ id: "x", seconds: 2.5, motion: "pan-up" }));
check("a picked motion survives the draft document round-trip",
  SEQ.normalizeImageMotion(roundTripped.motion) === "pan-up" &&
  SEQ.normalizeImageMotion(JSON.parse(JSON.stringify({ id: "x", seconds: 2.5 })).motion) === "none");
const editorMotionSrc = fs.readFileSync(path.join(__dirname, "..", "src", "demoCta", "DemoCtaEditor.jsx"), "utf8");
const exportFlowSrc = fs.readFileSync(path.join(__dirname, "..", "src", "demoCta", "exportFlow.js"), "utf8");
// Entry creation moved into appendSequence.js when the second slot became
// a sequence; the default-motion contract rides with the factory.
const appendSequenceSrc = fs.readFileSync(path.join(__dirname, "..", "src", "demoCta", "appendSequence.js"), "utf8");
check("a fresh upload is created carrying the default motion",
  appendSequenceSrc.includes("motion: DEFAULT_IMAGE_MOTION"));
check("the editor offers the motion pick on each image row",
  editorMotionSrc.includes("append-image-motion-") && editorMotionSrc.includes("setAppendImageMotion"));
check("a changed motion retires the previous export",
  editorMotionSrc.includes("normalizeImageMotion(entry.motion)"));
check("the export's image set carries the pick the preview showed",
  exportFlowSrc.includes("motion: normalizeImageMotion(entry.motion)"));

// ---------------------------------------------------------------------------
// angleSetAge - the set's age in founder words
// ---------------------------------------------------------------------------
// The freshness line beside Regenerate answers "is this set stale?" A
// regen rewrites every derived row, so the newest row dates the refresh;
// unparseable or absent dates claim nothing rather than dating the set
// off a guess.
const AF = loadModule(path.resolve(__dirname, "..", "src", "lib", "angleFreshness.js"));
console.log("\nangleSetAge - the set's age in founder words");
const AGE_NOW = Date.parse("2026-10-28T12:00:00.000Z");
const ageAt = (agoMs) => new Date(AGE_NOW - agoMs).toISOString();
check("just now within the first minute",
  AF.angleSetAge([{ created_at: ageAt(30 * 1000) }], AGE_NOW) === "just now");
check("minutes under an hour",
  AF.angleSetAge([{ created_at: ageAt(12 * 60 * 1000) }], AGE_NOW) === "12m ago");
check("hours under a day",
  AF.angleSetAge([{ created_at: ageAt(5 * 60 * 60 * 1000) }], AGE_NOW) === "5h ago");
check("days beyond that",
  AF.angleSetAge([{ created_at: ageAt(3 * 24 * 60 * 60 * 1000) }], AGE_NOW) === "3d ago");
check("the newest row dates the set, not the oldest",
  AF.angleSetAge([{ created_at: ageAt(9 * 24 * 3600 * 1000) }, { created_at: ageAt(2 * 3600 * 1000) }], AGE_NOW) === "2h ago");
check("unparseable dates yield no claim",
  AF.angleSetAge([{ created_at: "not a date" }, {}], AGE_NOW) === null);
check("no rows yields no claim", AF.angleSetAge([], AGE_NOW) === null);
check("non-array input is safe", AF.angleSetAge(null, AGE_NOW) === null);
check("the future reads as just now, never negative",
  AF.angleSetAge([{ created_at: ageAt(-60 * 1000) }], AGE_NOW) === "just now");

// ---------------------------------------------------------------------------
// voiceWay - the Voice way's pure helpers
// ---------------------------------------------------------------------------
// The walk matches a spoken answer against the options the page offers.
// A wrong match applies a pick the founder never made, so the matching
// rules are pinned here at the level they live: the label itself when
// it is spoken whole (a label can carry a number word — "One-tap
// timer" is a name, not seat one), then the spoken number the bar's
// numbering invites, then a forgiving partial match — and a miss is
// always a miss, never a guess at the nearest option.
const VW = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"));
console.log("\n" + "=".repeat(70));
console.log("frontend/src/lib/voiceWay.js");
console.log("=".repeat(70));

console.log("\nparseSpokenNumber - number words, digits and ordinals");
check("a cardinal word parses", VW.parseSpokenNumber("two") === 2, VW.parseSpokenNumber("two"));
check("a digit parses", VW.parseSpokenNumber("1") === 1, VW.parseSpokenNumber("1"));
check("an ordinal parses", VW.parseSpokenNumber("third") === 3, VW.parseSpokenNumber("third"));
check("a number rides inside a phrase", VW.parseSpokenNumber("option three") === 3);
check("the trailing pronoun in 'the second one' is not a second number",
  VW.parseSpokenNumber("the second one") === 2, VW.parseSpokenNumber("the second one"));
check("a bare 'one' is the number one", VW.parseSpokenNumber("one") === 1);
check("no number is null, never a guess", VW.parseSpokenNumber("banana hammock") === null);
check("empty speech is null", VW.parseSpokenNumber("") === null);
check("non-string input is null", VW.parseSpokenNumber(null) === null);

console.log("\nmatchOptionIndex - the label spoken whole, then its number");
const VW_LABELS = ["Too many lists", "One-tap timer", "A private space to talk alone"];
check("a spoken number picks its seat", VW.matchOptionIndex("two", VW_LABELS) === 1);
check("a spoken ordinal picks its seat", VW.matchOptionIndex("the third one", VW_LABELS) === 2);
check("an exact label matches", VW.matchOptionIndex("One-tap timer", VW_LABELS) === 1);
check("case and punctuation do not matter",
  VW.matchOptionIndex("one-tap timer!", VW_LABELS) === 1);
check("a label spoken inside a sentence matches",
  VW.matchOptionIndex("I want the one-tap timer please", VW_LABELS) === 1);
check("a number past the list is a miss, not the last seat",
  VW.matchOptionIndex("seven", VW_LABELS) === -1);
check("unrelated speech is a miss", VW.matchOptionIndex("banana hammock", VW_LABELS) === -1);
check("a later recognition alternative can still match",
  VW.matchOptionIndex(["banana", "too many lists"], VW_LABELS) === 0);
check("an empty label list matches nothing", VW.matchOptionIndex("one", []) === -1);

console.log("\nmissVerdict - one retry, then the tap");
check("the first miss earns a retry", VW.missVerdict(1) === "retry", VW.missVerdict(1));
check("the second miss goes to the tap", VW.missVerdict(2) === "missed", VW.missVerdict(2));
check("further misses stay at the tap", VW.missVerdict(3) === "missed");

console.log("\nbuildQuestions - the queue the walk asks, in order");
const VW_DESCRIPTORS = [
  { id: "angle", question: "Which angle should lead?", options: [{ value: "a1", label: "Too many lists" }, { value: "a2", label: "One-tap timer" }] },
  { id: "location", question: "Which location fits?", applicable: false, options: [{ value: "x", label: "X" }] },
  { id: "photo", question: "Which photo should present?", pending: true, options: [] },
  { id: "camera", question: "Which camera setup?", options: [{ value: "handheld", label: "Handheld selfie" }] },
];
const VW_QUEUE = VW.buildQuestions(VW_DESCRIPTORS);
check("a question whose section does not apply is never queued",
  VW_QUEUE.map((q) => q.id).join() === "angle,photo,camera", VW_QUEUE.map((q) => q.id));
check("a pending question is not ready", VW_QUEUE[1].ready === false);
check("a question with options is ready", VW_QUEUE[0].ready === true);
check("a one-option question reads as single", VW_QUEUE[2].single === true);
check("a multi-option question is not single", VW_QUEUE[0].single === false);

console.log("\nquestionSpeechText - what the founder hears");
const VW_SPEECH = VW.questionSpeechText(VW_QUEUE[0]);
check("the question leads", VW_SPEECH.startsWith("Which angle should lead?"), VW_SPEECH);
check("the choices are numbered in order",
  VW_SPEECH.includes("One: Too many lists.") && VW_SPEECH.includes("Two: One-tap timer."), VW_SPEECH);
const VW_REVIEW_SPEECH = VW.questionSpeechText({
  question: "Make it, or change it?",
  reading: ["You do not have a focus problem.", "You have too many lists."],
  options: [{ value: "make", label: "Make it" }, { value: "change", label: "Change it" }],
});
check("a reading is spoken before its question",
  VW_REVIEW_SPEECH.indexOf("You do not have a focus problem.") < VW_REVIEW_SPEECH.indexOf("Make it, or change it?"),
  VW_REVIEW_SPEECH);
check("the heard line names the pick and nothing else",
  VW.heardSpeechText("One-tap timer") === "You picked: One-tap timer.");

console.log("\nquestionSpeechLines - the question in lines, for the reading light");
const VW_LINES = VW.questionSpeechLines(VW_QUEUE[0]);
check("the head line carries the question alone",
  VW_LINES[0] === "Which angle should lead?", VW_LINES);
check("one line per choice, numbered in order",
  VW_LINES.length === 3 && VW_LINES[1] === "One: Too many lists." && VW_LINES[2] === "Two: One-tap timer.",
  VW_LINES);
check("the lines joined are the whole turn, word for word",
  VW_LINES.join(" ") === VW_SPEECH, VW_LINES.join(" "));
const VW_REVIEW_LINES = VW.questionSpeechLines({
  question: "Make it, or change it?",
  reading: ["You do not have a focus problem.", "You have too many lists."],
  options: [{ value: "make", label: "Make it" }, { value: "change", label: "Change it" }],
});
check("a reading rides the head line, ahead of its question",
  VW_REVIEW_LINES[0] === "You do not have a focus problem. You have too many lists. Make it, or change it?",
  VW_REVIEW_LINES);
check("a choice's detail rides its own line",
  VW.questionSpeechLines({
    question: "Which angle should lead?",
    options: [{ value: "a1", label: "Too many lists", detail: "suggested 1st of 2" }],
  })[1] === "One: Too many lists. suggested 1st of 2.");
check("the refresh hint is the last line, never a choice's",
  VW.questionSpeechLines({
    question: "Which moment should the hook build on?",
    options: [{ value: "m1", label: "Lying awake at night" }],
    refreshable: true,
  }).join("|") === "Which moment should the hook build on?|One: Lying awake at night.|You can say new options to hear fresh choices.");

console.log("\nisRefreshRequest - the refresh asked for out loud");
check("the taught phrase asks for fresh choices", VW.isRefreshRequest("new options") === true);
check("the phrase rides inside a sentence", VW.isRefreshRequest("give me new options please") === true);
check("fresh choices asks too", VW.isRefreshRequest(["fresh choices"]) === true);
check("a later alternative can carry the request",
  VW.isRefreshRequest(["banana", "new options"]) === true);
check("a spoken number is a pick, not a refresh", VW.isRefreshRequest("two") === false);
check("a label is not a refresh request", VW.isRefreshRequest("One-tap timer") === false);
check("empty speech is not a refresh request", VW.isRefreshRequest("") === false);

console.log("\nquestionSpeechText - the refresh hint line");
const VW_HINTED = VW.questionSpeechText({
  question: "Which moment should the hook build on?",
  options: [{ value: "m1", label: "Lying awake at night" }],
  refreshable: true,
});
check("a refreshable question ends with the hint line",
  VW_HINTED.endsWith("You can say new options to hear fresh choices."), VW_HINTED);
check("a question without a refresh carries no hint",
  !VW_SPEECH.includes("new options"), VW_SPEECH);

console.log("\nspeakVoiceLines - the made voice first, the device voice behind it");
// The made voice's engine contract, at the level it lives: a
// registered provider is called ONCE for the whole turn (never
// line by line), its audio is what plays, and any failure — a
// refusal, a throw, no provider at all — speaks the turn with the
// device voice instead, so a turn is always spoken exactly once.
const VW_SPOKEN = [];
const VW_AUDIOS = [];
class VWFakeAudio {
  constructor(url) {
    this.url = url;
    this.onended = null;
    this.onerror = null;
    VW_AUDIOS.push(this);
  }
  play() { return Promise.resolve(); }
  pause() {}
}
const VW2 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    speechSynthesis: {
      speak: (utterance) => { VW_SPOKEN.push(utterance); },
      cancel: () => {},
      getVoices: () => [{ lang: "en-US", localService: true, default: true }],
    },
    SpeechSynthesisUtterance: class {
      constructor(text) { this.text = text; }
    },
  },
  setTimeout,
  clearTimeout,
  URL: { createObjectURL: () => "blob:turn", revokeObjectURL: () => {} },
  Audio: VWFakeAudio,
});
const vwProviderCalls = [];
let vwDoneCount = 0;
VW2.setVoiceSpeechProvider((text) => {
  vwProviderCalls.push(text);
  return { size: 2048 };
});
VW2.speakVoiceLines(["Which angle should lead?", "One: Too many lists."], () => { vwDoneCount += 1; });
check("the provider is called once for the whole turn", vwProviderCalls.length === 1, vwProviderCalls.length);
check("the turn's lines go up joined as one text",
  vwProviderCalls[0] === "Which angle should lead? One: Too many lists.", vwProviderCalls[0]);
check("the made voice plays instead of the device voice",
  VW_AUDIOS.length === 1 && VW_SPOKEN.length === 0);
VW_AUDIOS[0].onended();
check("the turn ends when its audio ends", vwDoneCount === 1, vwDoneCount);
VW2.setVoiceSpeechProvider(() => null);
let vwFallbackDone = 0;
VW2.speakVoiceLines(["Make it, or change it?"], () => { vwFallbackDone += 1; });
check("a failed provider falls back to the device voice",
  VW_SPOKEN.length === 1 && VW_SPOKEN[0].text === "Make it, or change it?",
  VW_SPOKEN.map((u) => u.text).join(" | "));
VW_SPOKEN[0].onend();
check("the fallback turn still ends", vwFallbackDone === 1, vwFallbackDone);
VW2.setVoiceSpeechProvider(() => { throw new Error("no route"); });
VW2.speakVoiceLines(["Once more?"], () => {});
check("a throwing provider falls back too", VW_SPOKEN.length === 2, VW_SPOKEN.length);
VW2.setVoiceSpeechProvider(null);
VW2.speakVoiceLines(["A plain device turn"], () => {});
check("with no provider the device voice speaks as before",
  VW_SPOKEN.length === 3 && VW_SPOKEN[2].text === "A plain device turn",
  VW_SPOKEN.map((u) => u.text).join(" | "));

console.log("\nquestionSpeechText - an option's subtitle is read with its title");
const VW_DETAILED = VW.questionSpeechText({
  question: "Which angle should lead?",
  options: [
    { value: "a1", label: "Too many lists", detail: "Grounded in the app's task timer · no results yet" },
    { value: "a2", label: "One-tap timer" },
  ],
});
check("the subtitle follows its title inside the numbered choice",
  VW_DETAILED.includes("One: Too many lists. Grounded in the app's task timer · no results yet."),
  VW_DETAILED);
check("an option with no subtitle still reads as before",
  VW_DETAILED.includes("Two: One-tap timer."), VW_DETAILED);

console.log("\nlistenVoiceOnce - the hearing spans sessions, a refusal is named");
// The hearing's contract, at the level it lives: one answer may
// span several recognition sessions (a session ends on its own
// after a few seconds of quiet, and a pause is not a miss), a
// microphone refusal ends the hearing at once and is reported by
// name rather than counted as speech that failed to match, and a
// full span of empty sessions is the one plain miss.
const VW3_RECOGNITIONS = [];
class VW3FakeRecognition {
  constructor() {
    this.lang = "";
    this.interimResults = false;
    this.continuous = false;
    this.maxAlternatives = 1;
    this.onresult = null;
    this.onerror = null;
    this.onend = null;
    VW3_RECOGNITIONS.push(this);
  }
  start() {}
  stop() { if (this.onend) this.onend(); }
}
const VW3 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    SpeechRecognition: VW3FakeRecognition,
    speechSynthesis: { speak: () => {}, cancel: () => {}, getVoices: () => [] },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  },
  setTimeout,
  clearTimeout,
});
let vw3Heard = null;
let vw3Miss = "unset";
VW3.listenVoiceOnce({
  onResult: (transcripts) => { vw3Heard = transcripts; },
  onMiss: (kind) => { vw3Miss = kind; },
});
check("the hearing opens one session", VW3_RECOGNITIONS.length === 1, VW3_RECOGNITIONS.length);
VW3_RECOGNITIONS[0].onend();
check("a session ending in quiet reopens the hearing, not a miss",
  VW3_RECOGNITIONS.length === 2 && vw3Miss === "unset" && vw3Heard === null,
  `${VW3_RECOGNITIONS.length} sessions, miss=${JSON.stringify(vw3Miss)}`);
VW3_RECOGNITIONS[1].onresult({
  resultIndex: 0,
  results: [[{ transcript: "two", confidence: 1 }]],
});
check("an answer in a later session is heard whole",
  Array.isArray(vw3Heard) && vw3Heard[0] === "two", JSON.stringify(vw3Heard));
check("a heard answer opens no further session", VW3_RECOGNITIONS.length === 2, VW3_RECOGNITIONS.length);
VW3_RECOGNITIONS.length = 0;
let vw3Refusal = "unset";
VW3.listenVoiceOnce({
  onResult: () => {},
  onMiss: (kind) => { vw3Refusal = kind; },
});
VW3_RECOGNITIONS[0].onerror({ error: "not-allowed" });
check("a microphone refusal is reported by name",
  vw3Refusal === "not-allowed", JSON.stringify(vw3Refusal));
check("a refusal is never retried into a second session",
  VW3_RECOGNITIONS.length === 1, VW3_RECOGNITIONS.length);
VW3_RECOGNITIONS.length = 0;
let vw3SpanMiss = "unset";
VW3.listenVoiceOnce({
  onResult: () => {},
  onMiss: (kind) => { vw3SpanMiss = kind; },
});
for (let i = 0; i < 4; i += 1) {
  const session = VW3_RECOGNITIONS[VW3_RECOGNITIONS.length - 1];
  // Each session opens (its start event) and then ends in
  // quiet: an opened mic that hears nothing is a plain miss —
  // the "not-open" name is only for a span that never opens.
  if (session && session.onstart) session.onstart();
  if (session && session.onend) session.onend();
}
check("a full span of quiet sessions is one plain miss",
  vw3SpanMiss === null && VW3_RECOGNITIONS.length === 4,
  `miss=${JSON.stringify(vw3SpanMiss)} sessions=${VW3_RECOGNITIONS.length}`);

console.log("\nlistenVoiceOnce - the mic must prove itself open, and silence is bounded");
// The Dec 13 2026 live fault, pinned at the level it lives: the
// walk showed Listening while the microphone had never opened —
// the hearing asserted its state instead of earning it from the
// mic's own start event, and a continuous session the browser
// accepted could sit open over a silent capture forever, firing
// no event the miss machine could judge. Fake timers drive the
// hearing's two bounds (a start must prove itself, a span must
// end) without waiting on real clocks.
const VW4_RECOGNITIONS = [];
class VW4FakeRecognition {
  constructor() {
    this.lang = "";
    this.interimResults = false;
    this.continuous = false;
    this.maxAlternatives = 1;
    this.onstart = null;
    this.onresult = null;
    this.onerror = null;
    this.onend = null;
    this.stopCalls = 0;
    VW4_RECOGNITIONS.push(this);
  }
  start() {}
  stop() { this.stopCalls += 1; }
}
const vw4Timers = new Map();
let vw4TimerSeq = 0;
const vw4SetTimeout = (fn, ms) => {
  const id = ++vw4TimerSeq;
  vw4Timers.set(id, { fn, ms });
  return id;
};
const vw4ClearTimeout = (id) => { vw4Timers.delete(id); };
const vw4FireTimer = (ms) => {
  for (const [id, t] of vw4Timers) {
    if (t.ms === ms) {
      vw4Timers.delete(id);
      t.fn();
      return true;
    }
  }
  return false;
};
const VW4 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    SpeechRecognition: VW4FakeRecognition,
    speechSynthesis: { speak: () => {}, cancel: () => {}, getVoices: () => [] },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  },
  setTimeout: vw4SetTimeout,
  clearTimeout: vw4ClearTimeout,
});
// The mic's start event is what opens the hearing: onOpen fires
// on the first session's start, and only there.
VW4_RECOGNITIONS.length = 0;
vw4Timers.clear();
let vw4Opened = 0;
let vw4Miss = "unset";
VW4.listenVoiceOnce({
  onResult: () => {},
  onMiss: (kind) => { vw4Miss = kind; },
  onOpen: () => { vw4Opened += 1; },
});
check("no start event yet, no open hearing",
  vw4Opened === 0 && VW4_RECOGNITIONS.length === 1,
  `opened=${vw4Opened} sessions=${VW4_RECOGNITIONS.length}`);
VW4_RECOGNITIONS[0].onstart();
check("the first start event opens the hearing, once",
  vw4Opened === 1, `opened=${vw4Opened}`);
VW4_RECOGNITIONS[0].onend();
VW4_RECOGNITIONS[1].onstart();
check("a reopened session does not open the hearing twice",
  vw4Opened === 1 && vw4Miss === "unset",
  `opened=${vw4Opened} miss=${JSON.stringify(vw4Miss)}`);
VW4_RECOGNITIONS[1].onresult({
  resultIndex: 0,
  results: [[{ transcript: "1", confidence: 1 }]],
});
// Kasra's exact failing case, at the hearing's level: the angle
// question stands, the founder says "1", and the first option is
// the pick the matcher returns — no click anywhere in the chain.
let vw4Heard = null;
VW4_RECOGNITIONS.length = 0;
vw4Timers.clear();
VW4.listenVoiceOnce({
  onResult: (transcripts) => { vw4Heard = transcripts; },
  onMiss: () => {},
  onOpen: () => {},
});
VW4_RECOGNITIONS[0].onstart();
VW4_RECOGNITIONS[0].onresult({
  resultIndex: 0,
  results: [[{ transcript: "1", confidence: 1 }]],
});
const VW4_ANGLE_LABELS = ["Too many lists", "One-tap timer", "Quiet focus", "Daily grind"];
check("a spoken \"1\" at the angle question is heard",
  Array.isArray(vw4Heard) && vw4Heard[0] === "1", JSON.stringify(vw4Heard));
check("a spoken \"1\" picks the first angle",
  VW4.matchOptionIndex(vw4Heard, VW4_ANGLE_LABELS) === 0,
  `index=${VW4.matchOptionIndex(vw4Heard, VW4_ANGLE_LABELS)}`);
check("a spoken \"one\" picks the first angle too",
  VW4.matchOptionIndex(["one"], VW4_ANGLE_LABELS) === 0,
  `index=${VW4.matchOptionIndex(["one"], VW4_ANGLE_LABELS)}`);
// A span in which no session ever opens ends named, not silent:
// each start that proves nothing is stopped and counted, and
// the fourth empty attempt reports "not-open".
VW4_RECOGNITIONS.length = 0;
vw4Timers.clear();
let vw4NeverMiss = "unset";
VW4.listenVoiceOnce({
  onResult: () => {},
  onMiss: (kind) => { vw4NeverMiss = kind; },
  onOpen: () => {},
});
for (let i = 0; i < 4; i += 1) {
  if (!vw4FireTimer(3000)) break;
}
check("a hearing that never opens is a named miss, not silence",
  vw4NeverMiss === "not-open" && VW4_RECOGNITIONS.length === 4,
  `miss=${JSON.stringify(vw4NeverMiss)} sessions=${VW4_RECOGNITIONS.length}`);
// A session that opens and then hangs — accepted, capturing
// nothing, firing nothing — is closed by the span's window and
// reported as the silence it was.
VW4_RECOGNITIONS.length = 0;
vw4Timers.clear();
let vw4HungMiss = "unset";
VW4.listenVoiceOnce({
  onResult: () => {},
  onMiss: (kind) => { vw4HungMiss = kind; },
  onOpen: () => {},
  windowMs: 5000,
});
VW4_RECOGNITIONS[0].onstart();
check("the hung session is still open before the window closes",
  vw4HungMiss === "unset" && VW4_RECOGNITIONS[0].stopCalls === 0,
  `miss=${JSON.stringify(vw4HungMiss)} stops=${VW4_RECOGNITIONS[0].stopCalls}`);
vw4FireTimer(5000);
check("the window closes a hung hearing and names its silence",
  vw4HungMiss === "no-sound" && VW4_RECOGNITIONS[0].stopCalls === 1,
  `miss=${JSON.stringify(vw4HungMiss)} stops=${VW4_RECOGNITIONS[0].stopCalls}`);
// No microphone at all ends the hearing at once, by name, the
// way a refusal does — it is never retried into silence.
VW4_RECOGNITIONS.length = 0;
vw4Timers.clear();
let vw4NoMicMiss = "unset";
VW4.listenVoiceOnce({
  onResult: () => {},
  onMiss: (kind) => { vw4NoMicMiss = kind; },
});
VW4_RECOGNITIONS[0].onerror({ error: "audio-capture" });
check("a missing microphone is reported by name at once",
  vw4NoMicMiss === "audio-capture" && VW4_RECOGNITIONS.length === 1,
  `miss=${JSON.stringify(vw4NoMicMiss)} sessions=${VW4_RECOGNITIONS.length}`);

console.log("\nspeakVoiceLines - the device voice is a woman's, and the same one every turn");
// The Dec 14 2026 live report, pinned at the level it lives:
// the guide's voice changed between a man's and a woman's
// inside one sitting. The old pick took the first local
// English voice on every turn — on this stub's machine that is
// the man's (he stands first, local and default), and a list
// still arriving could hand a later turn a different voice
// again. The pick now reads the names' own markers, takes the
// woman's voice, and keeps her for every turn after.
const VW5_SPOKEN = [];
const VW5 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    speechSynthesis: {
      speak: (utterance) => { VW5_SPOKEN.push(utterance); },
      cancel: () => {},
      getVoices: () => [
        { name: "Microsoft David - English (United States)", lang: "en-US", localService: true, default: true },
        { name: "Microsoft Zira - English (United States)", lang: "en-US", localService: true, default: false },
        { name: "Google UK English Male", lang: "en-GB", localService: false, default: false },
      ],
    },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  },
  setTimeout,
  clearTimeout,
});
VW5.speakVoiceLines(["Which angle should lead?"], () => {});
VW5.speakVoiceLines(["You picked: Too many lists."], () => {});
check("the device voice is the woman's, not the man's standing first",
  VW5_SPOKEN.length === 2 && VW5_SPOKEN[0].voice && VW5_SPOKEN[0].voice.name.includes("Zira"),
  VW5_SPOKEN.map((u) => u.voice && u.voice.name).join(" | "));
check("the same voice speaks every turn, never a switch mid-walk",
  VW5_SPOKEN.length === 2 && VW5_SPOKEN[0].voice === VW5_SPOKEN[1].voice,
  VW5_SPOKEN.map((u) => u.voice && u.voice.name).join(" | "));
// With no woman's voice on the machine, an English voice with
// no male marker speaks — a man's voice is never the pick.
const VW6_SPOKEN = [];
const VW6 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    speechSynthesis: {
      speak: (utterance) => { VW6_SPOKEN.push(utterance); },
      cancel: () => {},
      getVoices: () => [
        { name: "Microsoft David - English (United States)", lang: "en-US", localService: true, default: true },
        { name: "Plain English Voice", lang: "en-US", localService: true, default: false },
      ],
    },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  },
  setTimeout,
  clearTimeout,
});
VW6.speakVoiceLines(["Which angle should lead?"], () => {});
check("an unmarked voice speaks before a marked man's ever does",
  VW6_SPOKEN.length === 1 && VW6_SPOKEN[0].voice && VW6_SPOKEN[0].voice.name === "Plain English Voice",
  VW6_SPOKEN.map((u) => u.voice && u.voice.name).join(" | "));
// With only men's voices on the machine, no voice is forced:
// the utterance keeps the platform default rather than a voice
// known to be a man's.
const VW7_SPOKEN = [];
const VW7 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    speechSynthesis: {
      speak: (utterance) => { VW7_SPOKEN.push(utterance); },
      cancel: () => {},
      getVoices: () => [
        { name: "Microsoft David - English (United States)", lang: "en-US", localService: true, default: true },
        { name: "Google UK English Male", lang: "en-GB", localService: false, default: false },
      ],
    },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  },
  setTimeout,
  clearTimeout,
});
VW7.speakVoiceLines(["Which angle should lead?"], () => {});
check("a man's voice is never picked, even standing alone",
  VW7_SPOKEN.length === 1 && !VW7_SPOKEN[0].voice,
  VW7_SPOKEN.map((u) => u.voice && u.voice.name).join(" | "));

console.log("\nspeakVoiceLines - the guide's voice is the app's own playback voice");
// The second Dec 14 2026 order, pinned at the level it lives:
// the guide must speak in the woman's voice that already plays
// in the app's other parts — the Listen playback's pick
// (lib/listen.js), the platform-default English voice. On this
// stub's machine a local woman (Zira) stands beside the
// default the app plays (Google US English, remote): the
// marker-first pick took the local woman, and the guide and
// the Listen playback read in two different women's voices.
// The guide now takes the app's own voice — the default,
// exactly — and keeps her for every turn.
const VW10_SPOKEN = [];
const VW10 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    speechSynthesis: {
      speak: (utterance) => { VW10_SPOKEN.push(utterance); },
      cancel: () => {},
      getVoices: () => [
        { name: "Microsoft David - English (United States)", lang: "en-US", localService: true, default: false },
        { name: "Microsoft Zira - English (United States)", lang: "en-US", localService: true, default: false },
        { name: "Google US English", lang: "en-US", localService: false, default: true },
      ],
    },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  },
  setTimeout,
  clearTimeout,
});
VW10.speakVoiceLines(["Which angle should lead?"], () => {});
VW10.speakVoiceLines(["You picked: Too many lists."], () => {});
check("the guide speaks in the app's own playback voice, not another woman's",
  VW10_SPOKEN.length === 2 && VW10_SPOKEN[0].voice && VW10_SPOKEN[0].voice.name === "Google US English",
  VW10_SPOKEN.map((u) => u.voice && u.voice.name).join(" | "));
check("the app's own voice speaks every turn of the walk",
  VW10_SPOKEN.length === 2 && VW10_SPOKEN[0].voice === VW10_SPOKEN[1].voice,
  VW10_SPOKEN.map((u) => u.voice && u.voice.name).join(" | "));

console.log("\nspeakVoiceLines - the stand-in woman is the natural-class one");
// The Dec 15 2026 order, pinned at the level it lives: the
// guide must sound much more human. On this stub's machine
// the default is a man's (he cannot serve), and two women
// stand in the list: the standard local voice (Zira — the
// robotic class, no class word in her name) and the
// provider's natural-class voice (Aria Online (Natural) —
// the neural engine, named as such by its provider). The
// old ladder took the local woman on localService alone and
// never saw the class; the natural woman now stands in, and
// she speaks every turn.
const VW13_SPOKEN = [];
const VW13 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    speechSynthesis: {
      speak: (utterance) => { VW13_SPOKEN.push(utterance); },
      cancel: () => {},
      getVoices: () => [
        { name: "Microsoft David - English (United States)", lang: "en-US", localService: true, default: true },
        { name: "Microsoft Zira - English (United States)", lang: "en-US", localService: true, default: false },
        { name: "Microsoft Aria Online (Natural) - English (United States)", lang: "en-US", localService: false, default: false },
      ],
    },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  },
  setTimeout,
  clearTimeout,
});
VW13.speakVoiceLines(["Which angle should lead?"], () => {});
VW13.speakVoiceLines(["You picked: Too many lists."], () => {});
check("the natural-class woman stands in ahead of the standard local woman",
  VW13_SPOKEN.length === 2 && VW13_SPOKEN[0].voice && VW13_SPOKEN[0].voice.name.includes("Aria"),
  VW13_SPOKEN.map((u) => u.voice && u.voice.name).join(" | "));
check("the natural-class woman speaks every turn, never a switch mid-walk",
  VW13_SPOKEN.length === 2 && VW13_SPOKEN[0].voice === VW13_SPOKEN[1].voice,
  VW13_SPOKEN.map((u) => u.voice && u.voice.name).join(" | "));
// A natural-class MAN's voice is never the stand-in: the
// class rung reads the women's names only, so a machine
// whose only natural voice is a man's still lands on the
// standard woman.
const VW14_SPOKEN = [];
const VW14 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    speechSynthesis: {
      speak: (utterance) => { VW14_SPOKEN.push(utterance); },
      cancel: () => {},
      getVoices: () => [
        { name: "Microsoft David - English (United States)", lang: "en-US", localService: true, default: true },
        { name: "Microsoft Zira - English (United States)", lang: "en-US", localService: true, default: false },
        { name: "Microsoft Christopher Online (Natural) - English (United States)", lang: "en-US", localService: false, default: false },
      ],
    },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  },
  setTimeout,
  clearTimeout,
});
VW14.speakVoiceLines(["Which angle should lead?"], () => {});
check("a natural-class man's voice is never the stand-in",
  VW14_SPOKEN.length === 1 && VW14_SPOKEN[0].voice && VW14_SPOKEN[0].voice.name.includes("Zira"),
  VW14_SPOKEN.map((u) => u.voice && u.voice.name).join(" | "));

console.log("\nrequestVoiceMicrophone - the walk asks for the microphone itself");
// The other half of the Dec 14 2026 report: no permission ask
// ever appeared on the founder's machine, because nothing in
// the walk ever asked — the hearing relied on the recognition's
// start to surface it. The ask itself is pinned here (it is
// made once, for audio only, the moment the helper is called);
// what each answer earns the walk is pinned on the page in the
// render smoke, where the bar lives.
const VW8_CALLS = [];
const VW8 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    navigator: {
      mediaDevices: {
        getUserMedia: (constraints) => {
          VW8_CALLS.push(constraints);
          return Promise.resolve({ getTracks: () => [{ stop: () => {} }] });
        },
      },
    },
    speechSynthesis: { speak: () => {}, cancel: () => {}, getVoices: () => [] },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  },
  setTimeout,
  clearTimeout,
});
const vw8Ask = VW8.requestVoiceMicrophone();
check("the ask is made once, for audio only",
  VW8_CALLS.length === 1 && VW8_CALLS[0] && VW8_CALLS[0].audio === true && !("video" in VW8_CALLS[0]),
  JSON.stringify(VW8_CALLS));
check("the ask answers as a promise of one of its words",
  vw8Ask && typeof vw8Ask.then === "function");
const VW9 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    navigator: {},
    speechSynthesis: { speak: () => {}, cancel: () => {}, getVoices: () => [] },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
  },
  setTimeout,
  clearTimeout,
});
const vw9Ask = VW9.requestVoiceMicrophone();
check("a browser with no ask to make still answers, never throws",
  vw9Ask && typeof vw9Ask.then === "function");

console.log("\npauseVoiceSpeech / resumeVoiceSpeech - the playback holds, on both paths");
// The pause hold's engine contract (Dec 14 2026, Kasra's
// order), pinned at the level it lives: pausing holds
// whichever path is playing — the made voice's audio element
// pauses, the device voice's queue pauses — resuming plays
// the very sound on, and a turn still being made when the
// pause lands stands loaded and silent until the resume
// starts it. The hold binds one turn: a fresh speak starts
// unpaused, and a stop clears it, so no later sound can
// inherit an earlier question's pause.
const VW11_SPOKEN = [];
const VW11_AUDIOS = [];
let vw11SynthPauses = 0;
let vw11SynthResumes = 0;
class VW11FakeAudio {
  constructor(url) {
    this.url = url;
    this.onended = null;
    this.onerror = null;
    this.plays = 0;
    this.pauses = 0;
    VW11_AUDIOS.push(this);
  }
  play() { this.plays += 1; return Promise.resolve(); }
  pause() { this.pauses += 1; }
}
const VW11 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    speechSynthesis: {
      speak: (utterance) => { VW11_SPOKEN.push(utterance); },
      cancel: () => {},
      pause: () => { vw11SynthPauses += 1; },
      resume: () => { vw11SynthResumes += 1; },
      getVoices: () => [{ lang: "en-US", localService: true, default: true }],
    },
    SpeechSynthesisUtterance: class {
      constructor(text) { this.text = text; }
    },
  },
  setTimeout,
  clearTimeout,
  URL: { createObjectURL: () => "blob:turn", revokeObjectURL: () => {} },
  Audio: VW11FakeAudio,
});
// The device path: a spoken turn holds at its queue.
let vw11Done1 = 0;
VW11.speakVoiceLines(["A device turn"], () => { vw11Done1 += 1; });
VW11.pauseVoiceSpeech();
check("pausing holds the device voice's queue", vw11SynthPauses === 1, vw11SynthPauses);
VW11.resumeVoiceSpeech();
check("resuming releases the device voice's queue", vw11SynthResumes === 1, vw11SynthResumes);
VW11_SPOKEN[0].onend();
check("the resumed device turn still ends", vw11Done1 === 1, vw11Done1);
// The made path: a playing turn's audio pauses and plays on.
VW11.setVoiceSpeechProvider(() => ({ size: 2048 }));
let vw11Done2 = 0;
VW11.speakVoiceLines(["A made turn"], () => { vw11Done2 += 1; });
check("the made turn starts unpaused",
  VW11_AUDIOS.length === 1 && VW11_AUDIOS[0].plays === 1 && VW11_AUDIOS[0].pauses === 0,
  VW11_AUDIOS.map((a) => `${a.plays}/${a.pauses}`).join(" | "));
VW11.pauseVoiceSpeech();
check("pausing pauses the made voice's audio", VW11_AUDIOS[0].pauses === 1, VW11_AUDIOS[0].pauses);
// A fresh turn spoken over the hold starts unpaused: the
// hold bound the turn it was tapped in, never the walk.
let vw11Done3 = 0;
VW11.speakVoiceLines(["The next turn"], () => { vw11Done3 += 1; });
check("a new turn starts unpaused",
  VW11_AUDIOS.length === 2 && VW11_AUDIOS[1].plays === 1 && VW11_AUDIOS[1].pauses === 0,
  VW11_AUDIOS.map((a) => `${a.plays}/${a.pauses}`).join(" | "));
VW11_AUDIOS[1].onended();
check("the new turn ends on its own sound", vw11Done3 === 1, vw11Done3);
// A pause that lands while the turn is still being made: the
// provider's answer (delivered by hand through a thenable, so
// the moment is exact) arrives under the hold, and the turn
// stands loaded and silent until the resume starts it.
let vw11Deliver = null;
VW11.setVoiceSpeechProvider(() => ({
  then: (onOk) => { vw11Deliver = () => onOk({ size: 2048 }); },
}));
let vw11Done4 = 0;
VW11.speakVoiceLines(["A slow made turn"], () => { vw11Done4 += 1; });
VW11.pauseVoiceSpeech();
vw11Deliver();
check("a turn made under the hold stands silent",
  VW11_AUDIOS.length === 3 && VW11_AUDIOS[2].plays === 0,
  VW11_AUDIOS.map((a) => `${a.plays}/${a.pauses}`).join(" | "));
VW11.resumeVoiceSpeech();
check("the resume starts the held turn from its first sound",
  VW11_AUDIOS[2].plays === 1, VW11_AUDIOS[2].plays);
VW11_AUDIOS[2].onended();
check("the held turn still ends after its resume", vw11Done4 === 1, vw11Done4);
// A stop clears the hold: the next turn is never held by an
// earlier question's pause.
VW11.setVoiceSpeechProvider(null);
VW11.speakVoiceLines(["A turn to stop"], () => {});
VW11.pauseVoiceSpeech();
const vw11PausesAtStop = vw11SynthPauses;
VW11.stopVoiceSpeech();
VW11.speakVoiceLines(["A turn after the stop"], () => {});
check("a stop clears the hold for the next turn",
  vw11SynthPauses === vw11PausesAtStop, `${vw11SynthPauses} vs ${vw11PausesAtStop}`);

console.log("\npauseVoiceSpeech - a hold lands on the fallback turn too");
// The made voice's wait runs out under a pause (fake timers
// drive the wait, the way the hearing's bounds are driven
// above): the turn falls back to the device voice, and the
// hold the founder tapped in lands on that queue too, before
// its first sound.
const VW12_SPOKEN = [];
let vw12SynthPauses = 0;
const vw12Timers = new Map();
let vw12TimerSeq = 0;
const vw12SetTimeout = (fn, ms) => {
  const id = ++vw12TimerSeq;
  vw12Timers.set(id, { fn, ms });
  return id;
};
const vw12ClearTimeout = (id) => { vw12Timers.delete(id); };
const VW12 = loadModule(path.resolve(__dirname, "..", "src", "lib", "voiceWay.js"), {
  window: {
    speechSynthesis: {
      speak: (utterance) => { VW12_SPOKEN.push(utterance); },
      cancel: () => {},
      pause: () => { vw12SynthPauses += 1; },
      resume: () => {},
      getVoices: () => [{ lang: "en-US", localService: true, default: true }],
    },
    SpeechSynthesisUtterance: class {
      constructor(text) { this.text = text; }
    },
  },
  setTimeout: vw12SetTimeout,
  clearTimeout: vw12ClearTimeout,
  URL: { createObjectURL: () => "blob:turn", revokeObjectURL: () => {} },
  Audio: class { play() { return Promise.resolve(); } pause() {} },
});
VW12.setVoiceSpeechProvider(() => new Promise(() => {}));
let vw12Done = 0;
VW12.speakVoiceLines(["A turn the made voice never answers"], () => { vw12Done += 1; });
VW12.pauseVoiceSpeech();
const vw12PausesAtTap = vw12SynthPauses;
for (const [id, t] of [...vw12Timers]) {
  if (t.ms === 6000) {
    vw12Timers.delete(id);
    t.fn();
  }
}
check("the turn falls back to the device voice when the made voice never answers",
  VW12_SPOKEN.length === 1, VW12_SPOKEN.length);
check("the hold lands on the fallback's queue before its first sound",
  vw12SynthPauses === vw12PausesAtTap + 1, `${vw12SynthPauses} vs ${vw12PausesAtTap}`);
VW12.resumeVoiceSpeech();
VW12_SPOKEN[0].onend();
check("the resumed fallback turn still ends", vw12Done === 1, vw12Done);

// ---------------------------------------------------------------------------
console.log("\n" + "=".repeat(70));
if (failures.length === 0) {
  console.log("All frontend length/section logic behaves correctly.");
} else {
  console.log(`${failures.length} FAILURE(S):`);
  failures.forEach((f) => console.log(`  - ${f}`));
}
process.exit(failures.length === 0 ? 0 : 1);
