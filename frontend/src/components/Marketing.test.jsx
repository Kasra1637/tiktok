import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { MarketingHeader, MARKETING_NAV_LINKS } from "./Marketing";

jest.mock("react-router-dom", () => {
  const { createElement } = require("react");
  return {
    Link: ({ to, ...props }) => createElement("a", { href: to, ...props }),
  };
}, { virtual: true });

jest.mock("lucide-react", () => {
  const { createElement } = require("react");
  const Icon = () => createElement("span");
  return { Sparkles: Icon, Zap: Icon, Film: Icon, Wand2: Icon, Menu: Icon, X: Icon };
}, { virtual: true });

let mockSignedIn = false;

jest.mock("./auth/AuthControls", () => {
  const { createElement } = require("react");
  return {
    UnauthedOnly: ({ children }) => (mockSignedIn ? null : children),
    SignInTrigger: ({ children }) => children,
    AuthedOnly: ({ children }) => (mockSignedIn ? children : null),
    AccountButton: () => createElement("button", null, "Account"),
  };
});

jest.mock("./ui/button", () => {
  const { createElement, forwardRef } = require("react");
  return {
    Button: forwardRef(function TestButton({ variant, size, ...props }, ref) {
      return createElement("button", { ...props, ref });
    }),
  };
});

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let host;
let root;

async function mount(links) {
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  await act(async () => root.render(<MarketingHeader navLabel="Public navigation" links={links} />));
  const toggle = host.querySelector('button[aria-label="Navigation menu"]');
  const nav = document.getElementById(toggle.getAttribute("aria-controls"));
  return { toggle, nav };
}

afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  mockSignedIn = false;
});

test("the disclosure exposes one nav and restores trigger focus on Escape", async () => {
  const { toggle, nav } = await mount(MARKETING_NAV_LINKS);
  expect(nav).toBe(host.querySelector("nav"));
  expect(toggle.getAttribute("aria-expanded")).toBe("false");
  expect(nav.classList.contains("hidden")).toBe(true);
  expect(host.textContent).toContain("Sign In");

  toggle.focus();
  await act(async () => toggle.click());
  expect(toggle.getAttribute("aria-expanded")).toBe("true");
  expect(nav.classList.contains("hidden")).toBe(false);
  expect(document.activeElement).toBe(toggle);

  const first = nav.querySelector("a");
  first.focus();
  const escape = new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true });
  await act(async () => first.dispatchEvent(escape));
  expect(escape.defaultPrevented).toBe(true);
  expect(toggle.getAttribute("aria-expanded")).toBe("false");
  expect(nav.classList.contains("hidden")).toBe(true);
  expect(document.activeElement).toBe(toggle);
});

test.each(["", "/"])("selection closes the menu and preserves link order and anchors with prefix %p", async (prefix) => {
  const links = MARKETING_NAV_LINKS.map((link) => (
    link.href ? { ...link, href: prefix + link.href } : link
  ));
  const { toggle, nav } = await mount(links);
  await act(async () => toggle.click());

  const items = [...nav.querySelectorAll("a")];
  expect(items.map((link) => [link.textContent.trim(), link.getAttribute("href")])).toEqual([
    ["Features", "/features"],
    ["How it works", prefix + "#how-it-works"],
    ["Why it works", prefix + "#your-week"],
    ["What you get", prefix + "#features"],
    ["Your control", prefix + "#pipeline"],
  ]);

  for (const item of [items[0], items[1]]) {
    item.addEventListener("click", (event) => event.preventDefault(), { once: true });
    await act(async () => item.click());
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    await act(async () => toggle.click());
  }
});


test("the signed-in account control stays outside the disclosure", async () => {
  mockSignedIn = true;
  const { toggle, nav } = await mount(MARKETING_NAV_LINKS);
  const account = [...host.querySelectorAll("button")].find((button) => button.textContent === "Account");
  expect(account).toBeDefined();
  await act(async () => toggle.click());
  expect(nav.contains(account)).toBe(false);
  expect(host.contains(account)).toBe(true);
});
