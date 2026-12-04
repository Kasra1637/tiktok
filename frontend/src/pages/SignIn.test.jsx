import React, { act } from "react";
import { createRoot } from "react-dom/client";

// react-router-dom v7, lucide-react and Clerk's ESM package cannot be resolved
// by this repo's jest version, so the pages are mounted against stand-ins: the
// assertions are about the redirect props the pages hand Clerk.
jest.mock(
  "react-router-dom",
  () => {
    const ReactStub = require("react");
    return {
      Link: ({ to, children }) => ReactStub.createElement("a", { href: to }, children),
      useSearchParams: () => [new URLSearchParams(global.__query || "")],
    };
  },
  { virtual: true }
);
jest.mock("lucide-react", () => {
  const ReactStub = require("react");
  return {
    Sparkles: () => ReactStub.createElement("span"),
    ArrowLeft: () => ReactStub.createElement("span"),
  };
}, { virtual: true });
jest.mock("@clerk/clerk-react", () => {
  const ReactStub = require("react");
  return {
    SignIn: (props) =>
      ReactStub.createElement("div", {
        "data-testid": "clerk-sign-in",
        "data-force": props.forceRedirectUrl,
        "data-fallback": props.fallbackRedirectUrl,
        "data-other": props.signUpUrl,
      }),
    SignUp: (props) =>
      ReactStub.createElement("div", {
        "data-testid": "clerk-sign-up",
        "data-force": props.forceRedirectUrl,
        "data-fallback": props.fallbackRedirectUrl,
        "data-other": props.signInUrl,
      }),
  };
}, { virtual: true });
jest.mock("../lib/clerk", () => ({ isClerkConfigured: true }));

import SignIn from "./SignIn";
import SignUp from "./SignUp";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

async function render(Page, testid) {
  const host = document.createElement("div");
  const root = createRoot(host);
  await act(async () => root.render(<Page />));
  const clerk = host.querySelector(`[data-testid="${testid}"]`);
  if (!clerk) throw new Error(`${testid} was not rendered`);
  return {
    force: clerk.getAttribute("data-force"),
    fallback: clerk.getAttribute("data-fallback"),
    other: clerk.getAttribute("data-other"),
    unmount: async () => { await act(async () => root.unmount()); },
  };
}

beforeEach(() => { global.__query = ""; });

test("with no destination, sign-in and sign-up land on the Dashboard", async () => {
  for (const [Page, testid, other] of [[SignIn, "clerk-sign-in", "/sign-up?redirect=%2Fdashboard"], [SignUp, "clerk-sign-up", "/sign-in?redirect=%2Fdashboard"]]) {
    const page = await render(Page, testid);
    try {
      expect(page.force).toBe("/dashboard");
      expect(page.fallback).toBe("/dashboard");
      expect(page.other).toBe(other);
    } finally {
      await page.unmount();
    }
  }
});

test("a deep link is where the founder lands after signing in (ADR 0392)", async () => {
  global.__query = "?redirect=%2Fhistory%3Fq%3Dplumber%23generation-1";
  const signIn = await render(SignIn, "clerk-sign-in");
  try {
    expect(signIn.force).toBe("/history?q=plumber#generation-1");
    expect(signIn.fallback).toBe("/history?q=plumber#generation-1");
    expect(signIn.other).toBe("/sign-up?redirect=%2Fhistory%3Fq%3Dplumber%23generation-1");
  } finally {
    await signIn.unmount();
  }
  const signUp = await render(SignUp, "clerk-sign-up");
  try {
    expect(signUp.force).toBe("/history?q=plumber#generation-1");
  } finally {
    await signUp.unmount();
  }
});

test("a destination off this origin never reaches Clerk", async () => {
  global.__query = "?redirect=//evil.example/steal";
  const signIn = await render(SignIn, "clerk-sign-in");
  try {
    expect(signIn.force).toBe("/dashboard");
    expect(signIn.fallback).toBe("/dashboard");
  } finally {
    await signIn.unmount();
  }
});
