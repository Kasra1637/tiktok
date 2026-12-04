import { DEFAULT_AUTH_REDIRECT, safeRedirectTarget, signInPathFor } from "./authRedirect";

test("the sign-in path keeps the path, the query and the anchor", () => {
  expect(signInPathFor({ pathname: "/history", search: "?q=plumber", hash: "#generation-1" }))
    .toBe("/sign-in?redirect=%2Fhistory%3Fq%3Dplumber%23generation-1");
  expect(signInPathFor({ pathname: "/create", search: "", hash: "" })).toBe("/sign-in?redirect=%2Fcreate");
  expect(signInPathFor({})).toBe("/sign-in?redirect=%2F");
});

test("a same-origin path is a valid destination", () => {
  expect(safeRedirectTarget("/history?q=plumber#generation-1")).toBe("/history?q=plumber#generation-1");
  expect(safeRedirectTarget("/create?profile=p1")).toBe("/create?profile=p1");
  expect(safeRedirectTarget("/")).toBe("/");
});

test("a destination off this origin is refused", () => {
  for (const value of [
    "https://evil.example/steal",
    "//evil.example/steal",
    "/\\evil.example",
    "javascript:alert(1)",
    "history",
    "",
    null,
    undefined,
    42,
    "/history\nSet-Cookie: x",
  ]) {
    expect(safeRedirectTarget(value)).toBe(DEFAULT_AUTH_REDIRECT);
  }
});

test("sign-in and sign-up never redirect to themselves", () => {
  expect(safeRedirectTarget("/sign-in")).toBe(DEFAULT_AUTH_REDIRECT);
  expect(safeRedirectTarget("/sign-up?redirect=%2Fhistory")).toBe(DEFAULT_AUTH_REDIRECT);
  expect(safeRedirectTarget("/sign-in/factor-one")).toBe(DEFAULT_AUTH_REDIRECT);
});
