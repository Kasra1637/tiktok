import React, { act } from "react";
import { createRoot } from "react-dom/client";

// react-router-dom v7 and lucide-react's ESM cannot be resolved by this
// repo's jest version, so the page is mounted against stand-ins: the
// assertions are about the words the cards carry and the routes their
// buttons hand the router, not about navigation itself.
jest.mock(
  "react-router-dom",
  () => {
    const ReactStub = require("react");
    return {
      Link: ({ to, children, ...rest }) =>
        ReactStub.createElement("a", { href: to, ...rest }, children),
    };
  },
  { virtual: true }
);
jest.mock(
  "lucide-react",
  () => {
    const ReactStub = require("react");
    const glyph = () => ReactStub.createElement("span");
    return { Check: glyph, Clapperboard: glyph, Play: glyph, Zap: glyph };
  },
  { virtual: true }
);
// The shared Button imports through the "@" alias this repo's jest
// cannot resolve, so it is mounted against the same stand-in the
// History tests use: a plain button carrying the children (the
// card's Link keeps its own href and testid inside it).
jest.mock("../components/ui/button", () => {
  const ReactStub = require("react");
  return {
    Button: ({ asChild, variant, size, busy, children, ...rest }) =>
      ReactStub.createElement("button", rest, children),
  };
});

import CreateChooser from "./CreateChooser";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

async function mount() {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  await act(async () => {
    root.render(<CreateChooser />);
  });
  const q = (id) => container.querySelector(`[data-testid="${id}"]`);
  return {
    container,
    q,
    unmount: async () => {
      await act(async () => root.unmount());
      container.remove();
    },
  };
}

describe("CreateChooser", () => {
  test("the masthead names the page and the choice it offers", async () => {
    const view = await mount();
    const header = view.q("create-chooser-header");
    expect(header).not.toBeNull();
    expect(header.textContent).toContain("Create");
    expect(header.textContent).toContain("Choose how you want to make your video.");
    await view.unmount();
  });

  test("the Quick Hook card carries its exact words and routes to HookSnap", async () => {
    const view = await mount();
    const card = view.q("create-chooser-quick-hook");
    expect(card).not.toBeNull();
    expect(card.textContent).toContain("Quick Hook");
    expect(card.textContent).toContain("One idea in, a short hook video out.");
    const bullets = [...card.querySelectorAll("li")].map((li) => li.textContent.trim());
    expect(bullets).toEqual([
      "Hook and script written for you",
      "AI presenter, demo and cover included",
      "Ready in minutes, made for TikTok",
    ]);
    const start = view.q("create-chooser-quick-hook-start");
    expect(start.textContent).toContain("Start a quick hook");
    expect(start.getAttribute("href")).toBe("/hook-cta");
    await view.unmount();
  });

  test("the Full Video card carries its exact words and routes to the wizard", async () => {
    const view = await mount();
    const card = view.q("create-chooser-full-video");
    expect(card).not.toBeNull();
    expect(card.textContent).toContain("Full Video");
    expect(card.textContent).toContain("Build a longer video, scene by scene.");
    const bullets = [...card.querySelectorAll("li")].map((li) => li.textContent.trim());
    expect(bullets).toEqual([
      "Full script and scenes, planned by you",
      "Your own footage and voice options",
      "Made for longer, deeper videos",
    ]);
    const start = view.q("create-chooser-full-video-start");
    expect(start.textContent).toContain("Start a full video");
    expect(start.getAttribute("href")).toBe("/create");
    await view.unmount();
  });

  test("both cards stand in one row on the page frame, wearing the surface panel", async () => {
    const view = await mount();
    const row = view.q("create-chooser-cards");
    expect(row).not.toBeNull();
    expect(row.className).toContain("md:grid-cols-2");
    const cards = [...row.querySelectorAll("section")];
    expect(cards).toHaveLength(2);
    for (const card of cards) {
      expect(card.className).toContain("surface");
    }
    // The page stands in PageFrame's column and paints no background of
    // its own — AppShell's standing page background is its background,
    // like every other in-app page.
    const frame = view.container.firstChild;
    expect(frame.className).toContain("max-w-[1150px]");
    expect(view.container.querySelector(".hero-wash")).toBeNull();
    await view.unmount();
  });
});
