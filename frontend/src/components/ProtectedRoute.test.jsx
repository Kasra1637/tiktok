import React, { act } from "react";
import { createRoot } from "react-dom/client";

// react-router-dom v7, lucide-react and Clerk's ESM package cannot be resolved
// by this repo's jest version, so the gate is mounted against stand-ins: the
// assertions are about which redirect the gate builds, not about navigation.
jest.mock(
  "react-router-dom",
  () => {
    const ReactStub = require("react");
    return {
      Navigate: ({ to, replace }) =>
        ReactStub.createElement("span", { "data-testid": "navigate", "data-to": to, "data-replace": String(replace) }),
      useLocation: () => global.__location,
      Link: ({ to, children }) => ReactStub.createElement("a", { href: to }, children),
    };
  },
  { virtual: true }
);
jest.mock("lucide-react", () => {
  const ReactStub = require("react");
  return { Loader2: () => ReactStub.createElement("span") };
}, { virtual: true });
jest.mock("@clerk/clerk-react", () => ({ useAuth: () => global.__auth }), { virtual: true });
jest.mock("../lib/clerk", () => ({ get isClerkConfigured() { return global.__clerkConfigured; } }));

import { ProtectedRoute } from "./ProtectedRoute";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

async function render(children) {
  const host = document.createElement("div");
  const root = createRoot(host);
  await act(async () => root.render(<ProtectedRoute>{children}</ProtectedRoute>));
  return { host, root };
}

beforeEach(() => {
  global.__clerkConfigured = true;
  global.__auth = { isLoaded: true, isSignedIn: false };
  global.__location = { pathname: "/history", search: "?q=plumber", hash: "#generation-1" };
});

test("a signed-out deep link goes to sign-in carrying its path, query and anchor (ADR 0392)", async () => {
  const { host, root } = await render(<p>secret</p>);
  try {
    const navigate = host.querySelector('[data-testid="navigate"]');
    expect(navigate.getAttribute("data-to"))
      .toBe("/sign-in?redirect=%2Fhistory%3Fq%3Dplumber%23generation-1");
    expect(navigate.getAttribute("data-replace")).toBe("true");
    expect(host.textContent).not.toContain("secret");
  } finally {
    await act(async () => root.unmount());
  }
});

test("a signed-in founder reaches the page", async () => {
  global.__auth = { isLoaded: true, isSignedIn: true };
  const { host, root } = await render(<p>secret</p>);
  try {
    expect(host.querySelector('[data-testid="navigate"]')).toBeNull();
    expect(host.textContent).toContain("secret");
  } finally {
    await act(async () => root.unmount());
  }
});

test("a session still loading shows the loading face, not a redirect", async () => {
  global.__auth = { isLoaded: false, isSignedIn: false };
  const { host, root } = await render(<p>secret</p>);
  try {
    expect(host.querySelector('[data-testid="navigate"]')).toBeNull();
    expect(host.textContent).toContain("Loading your session");
  } finally {
    await act(async () => root.unmount());
  }
});

test("without Clerk the gate lets the page through", async () => {
  global.__clerkConfigured = false;
  const { host, root } = await render(<p>secret</p>);
  try {
    expect(host.querySelector('[data-testid="navigate"]')).toBeNull();
    expect(host.textContent).toContain("secret");
  } finally {
    await act(async () => root.unmount());
  }
});
