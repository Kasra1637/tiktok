import React, { act } from "react";
import { createRoot } from "react-dom/client";
import HookPicksControl, { profileOutcomeLines, profileOutcomeMenuStale } from "./HookPicksControl";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const OUTCOMES = ["Clearing the day's thoughts out loud", "Fall asleep without replaying the day"];

async function mount(props = {}) {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  const handlers = {
    onFocusChange: jest.fn(),
    onShapeChange: jest.fn(),
  };
  await act(async () => {
    root.render(
      <HookPicksControl
        // The legacy stored values on purpose: an unpicked focus
        // and a shape stored "auto" — the state a project
        // from before the App's choice removal (Nov 28 2026)
        // arrives in. The control heals each to its first standing
        // pick, which is what the pick tests below assert.
        focusOptions={OUTCOMES}
        focus=""
        shape="auto"
        {...handlers}
        {...props}
      />
    );
  });
  const q = (id) => container.querySelector(`[data-testid="${id}"]`);
  return {
    container, q, ...handlers,
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

describe("profileOutcomeLines", () => {
  test("statements first, then the flat outcomes they do not already say", () => {
    const profile = {
      outcome_statements: [
        { outcome: "Clearing the day's thoughts out loud", from_feature: "Voice entries" },
        { outcome: "  ", from_feature: "Ignored" },
      ],
      desired_outcomes: [
        "Clearing the day's thoughts out loud",
        "Fall asleep without replaying the day",
      ],
    };
    expect(profileOutcomeLines(profile)).toEqual(OUTCOMES);
  });

  test("chopped fragments an old profile still stores are never offered", () => {
    const profile = {
      outcome_statements: [
        { outcome: "See your own rhythms", from_feature: "Patterns" },
        { outcome: "triggers", from_feature: "Patterns" },
      ],
      desired_outcomes: [
        "and growth over time",
        "from your own words",
        "Fall asleep without replaying the day",
      ],
    };
    expect(profileOutcomeLines(profile)).toEqual([
      "See your own rhythms",
      "Fall asleep without replaying the day",
    ]);
  });

  test("the pick shows three lines at a time, the first three that stand alone", () => {
    const profile = {
      desired_outcomes: [
        "Fall asleep without replaying the day",
        "See your own rhythms",
        "Name the feeling in plain words",
        "Spot the pattern before it builds",
        "End the day feeling settled",
        "Trust what your body is saying",
        "Carry the calm into the morning",
        "Notice the shift as it happens",
      ],
    };
    expect(profileOutcomeLines(profile)).toEqual([
      "Fall asleep without replaying the day",
      "See your own rhythms",
      "Name the feeling in plain words",
    ]);
  });

  test("an empty profile offers no lines", () => {
    expect(profileOutcomeLines(null)).toEqual([]);
    expect(profileOutcomeLines({})).toEqual([]);
  });
});

describe("profileOutcomeMenuStale (ADR 0320)", () => {
  test("a stored fragment makes the menu stale", () => {
    expect(profileOutcomeMenuStale({ desired_outcomes: ["and growth over time"] })).toBe(true);
    expect(
      profileOutcomeMenuStale({
        outcome_statements: [{ outcome: "triggers", from_feature: "Patterns" }],
      })
    ).toBe(true);
  });

  test("whole stored lines and empty profiles are not stale", () => {
    expect(profileOutcomeMenuStale({ desired_outcomes: OUTCOMES })).toBe(false);
    expect(profileOutcomeMenuStale(null)).toBe(false);
    expect(profileOutcomeMenuStale({})).toBe(false);
  });
});

describe("HookPicksControl", () => {
  test("the Buffet is staged: absent before a hook on a fresh menu (ADR 0320)", async () => {
    const view = await mount({ onRefreshFocus: jest.fn() });
    expect(view.q("hook-picks-focus-refresh")).toBeNull();
    expect(view.q("hook-picks-focus-stale-note")).toBeNull();
    await view.unmount();
  });

  test("the Buffet stands once a hook exists to steer (ADR 0320)", async () => {
    const view = await mount({ onRefreshFocus: jest.fn(), hasHook: true });
    expect(view.q("hook-picks-focus-refresh")).not.toBeNull();
    expect(view.q("hook-picks-focus-stale-note")).toBeNull();
    await view.unmount();
  });

  test("the Buffet stands early on a stale menu, with its reason (ADR 0320)", async () => {
    const view = await mount({ onRefreshFocus: jest.fn(), focusStale: true });
    expect(view.q("hook-picks-focus-refresh")).not.toBeNull();
    expect(view.q("hook-picks-focus-stale-note")).not.toBeNull();
    await view.unmount();
  });

  test("the link surface offers the refresh icon from the start (ADR 0325; the icon face, Dec 9 2026)", async () => {
    // ADR 0325's rule stands — this surface offers the refresh
    // from the start — but its face changed (Kasra's order,
    // Dec 9 2026, superseding the "New options" text link):
    // the shared refresh icon button stands in the seat, no
    // words on its face, the action named in its label.
    const onRefreshFocus = jest.fn();
    const view = await mount({ onRefreshFocus, focusRefreshAsLink: true });
    const refresh = view.q("hook-picks-focus-refresh");
    expect(refresh).not.toBeNull();
    expect(refresh.textContent.trim()).toBe("");
    expect(refresh.getAttribute("aria-label")).toBe("New Result options");
    expect(refresh.textContent).not.toContain("Buffet");
    await act(async () => { refresh.click(); });
    expect(onRefreshFocus).toHaveBeenCalledTimes(1);
    await view.unmount();
  });

  test("the Buffet stands as the shared refresh icon button, named Buffet in its label (Dec 9 2026)", async () => {
    // Kasra's decision (Dec 9 2026, later the same day as the
    // regenerate icon round): the Buffet converts to the shared
    // RefreshIconButton like the other eight seats, superseding
    // the survival the icon round pinned for it. The face is the
    // cycling icon alone — no words — and the name Buffet (his
    // own name for the control, ADR 0308) stands in the
    // accessible label and the hover title. The staging
    // (ADR 0320) and the click's fresh deal are unchanged.
    const onRefreshFocus = jest.fn();
    const view = await mount({ onRefreshFocus, hasHook: true });
    const refresh = view.q("hook-picks-focus-refresh");
    expect(refresh).not.toBeNull();
    expect(refresh.textContent.trim()).toBe("");
    expect(refresh.getAttribute("aria-label")).toBe("Buffet");
    expect(refresh.getAttribute("title")).toBe("Buffet");
    expect(refresh.querySelector("svg")).not.toBeNull();
    expect(refresh.querySelector("svg").getAttribute("class") || "").not.toContain("refresh-icon-spin");
    await act(async () => { refresh.click(); });
    expect(onRefreshFocus).toHaveBeenCalledTimes(1);
    await view.unmount();
  });

  test("the Buffet's arrows spin while its own refresh runs (Dec 9 2026)", async () => {
    // The shared button's busy face replaces the Buffet's old
    // text-link pulse (Nov 29 2026): while the outcome refresh
    // is in flight the arrows spin and the button rests
    // disabled; the pulse class stands nowhere on the seat.
    const view = await mount({ onRefreshFocus: jest.fn(), hasHook: true, focusRefreshing: true });
    const refresh = view.q("hook-picks-focus-refresh");
    expect(refresh).not.toBeNull();
    expect(refresh.disabled).toBe(true);
    expect(refresh.getAttribute("data-refreshing")).toBe("true");
    expect(refresh.classList.contains("text-link-busy")).toBe(false);
    expect(refresh.querySelector("svg").getAttribute("class") || "").toContain("refresh-icon-spin");
    await view.unmount();
  });

  test("the link surface names New options in its stale note (ADR 0325)", async () => {
    const view = await mount({ onRefreshFocus: jest.fn(), focusStale: true, focusRefreshAsLink: true });
    const note = view.q("hook-picks-focus-stale-note");
    expect(note).not.toBeNull();
    expect(note.textContent).toContain("New options");
    expect(note.textContent).not.toContain("Buffet");
    await view.unmount();
  });

  test("renders the picks, each standing on its first pick", async () => {
    // The App's choice removal (Nov 28 2026, Kasra's order): no
    // toggle offers the removed stop — the mount's legacy values
    // ("auto" shape, unpicked focus) heal to the
    // first standing picks, and the removed stops' testids do
    // not exist. The Tone removal (Nov 30 2026) adds: no tone
    // face stands at all — no group, no slider, no info hint.
    const view = await mount();
    const focus = view.q("hook-picks-focus");
    expect(focus).not.toBeNull();
    expect(focus.textContent).toContain(OUTCOMES[0]);
    expect(focus.textContent).not.toContain("Let the app choose");
    expect(view.q("hook-picks-tone")).toBeNull();
    expect(view.q("hook-picks-tone-info")).toBeNull();
    expect(view.q("hook-picks-tone-catchy")).toBeNull();
    // The toggle sweep (Dec 12 2026): the Shape pair of pills is
    // the shared drop-down — the button names the healed first
    // pick, and the menu marks it chosen; no "auto" stop exists
    // in either face.
    expect(view.q("hook-picks-shape-auto")).toBeNull();
    expect(view.q("hook-picks-shape-button").textContent).toContain("Question");
    await act(async () => { view.q("hook-picks-shape-button").click(); });
    expect(view.q("hook-picks-shape-auto")).toBeNull();
    expect(view.q("hook-picks-shape-question").getAttribute("aria-selected")).toBe("true");
    expect(view.q("hook-picks-shape-statement").getAttribute("aria-selected")).toBe("false");
    expect(view.q("hook-picks-stale-note")).toBeNull();
    await view.unmount();
  });

  test("the focus menu offers the app's own outcome lines", async () => {
    const view = await mount();
    await act(async () => { view.q("hook-picks-focus-button").click(); });
    // The toggle sweep (Dec 12 2026) retired the centered
    // pop-up: the Result menu opens inside the control like
    // every list pick's, so the options are read from the
    // control itself.
    const values = [...view.container.querySelectorAll('[role="option"]')].map((o) => o.dataset.value);
    // The standing lines alone (Nov 28 2026): the menu's old
    // first row — the empty app's-choice value — is gone.
    expect(values).toEqual([...OUTCOMES]);
    await view.unmount();
  });

  test("picking a focus reports the outcome line itself", async () => {
    const view = await mount();
    await act(async () => { view.q("hook-picks-focus-button").click(); });
    const option = [...view.container.querySelectorAll('[role="option"]')]
      .find((o) => o.dataset.value === OUTCOMES[1]);
    await act(async () => { option.click(); });
    expect(view.onFocusChange).toHaveBeenCalledWith(OUTCOMES[1]);
    await view.unmount();
  });

  test("picking a shape reports the pick", async () => {
    // Mounted on Statement so the Question pick is a change:
    // the drop-down reports a pick when it is chosen, exactly
    // as the pills reported theirs.
    const view = await mount({ shape: "statement" });
    await act(async () => { view.q("hook-picks-shape-button").click(); });
    await act(async () => { view.q("hook-picks-shape-question").click(); });
    expect(view.onShapeChange).toHaveBeenCalledWith("question");
    await view.unmount();
  });

  test("the default rendering carries no sliders and no opening pick", async () => {
    const view = await mount();
    expect(view.q("hook-picks-shape-slider")).toBeNull();
    expect(view.q("hook-picks-opening-slider")).toBeNull();
    await view.unmount();
  });

  test("the row form renders three drop-downs, Result first among them", async () => {
    // Result (named Focus until Kasra renamed it, Nov 30 2026)
    // stands in the pick row as its first group (Kasra's
    // order, Nov 27 2026) — three picks on one line since the
    // Tone removal (Nov 30 2026). Since Dec 11 2026 (the
    // unified selection design) each is ONE drop-down button
    // showing only its current choice. Every button rests on
    // its first pick (Nov 28 2026): the mount's legacy values
    // heal — focus to the first line, shape to Question,
    // opening to Action — and each button names that pick.
    const onOpeningChange = jest.fn();
    const view = await mount({ picksAsSliders: true, opening: "auto", onOpeningChange });
    const firstNames = {
      focus: OUTCOMES[0], shape: "Question", opening: "Action",
    };
    for (const key of ["focus", "shape", "opening"]) {
      const button = view.q(`hook-picks-${key}-button`);
      expect(button).not.toBeNull();
      expect(button.textContent).toContain(firstNames[key]);
      expect(button.getAttribute("aria-expanded")).toBe("false");
    }
    // No tone pick stands in the row (Nov 30 2026).
    expect(view.q("hook-picks-tone")).toBeNull();
    // No info line stands under the row (Kasra's order,
    // Dec 12 2026): the shared line that named the pick just
    // changed is removed whole, and no space stands for it.
    expect(view.q("hook-picks-info-line")).toBeNull();
    expect(view.container.querySelector(".pick-row-info")).toBeNull();
    // Picking from a menu reports the pick, like the pills
    // do — and no line anywhere names it in the pick's
    // place; the value lives on the button and in its menu.
    await act(async () => { view.q("hook-picks-opening-button").click(); });
    await act(async () => { view.q("hook-picks-opening-feeling").click(); });
    expect(onOpeningChange).toHaveBeenCalledWith("feeling");
    expect(view.container.querySelector(".pick-row-info")).toBeNull();
    await view.unmount();
  });

  test("the row form's Result menu carries the set it is handed, and a saved line outside it stands on the button", async () => {
    // The slider this form wore capped its standing stops at
    // four (Kasra's 3–4 range rule, Nov 27 2026); the drop-down
    // that replaced it (Dec 11 2026) renders the set the host
    // hands it — in the app that set is the derivation's
    // standing three (Kasra's universal three cap, Dec 11
    // 2026) — and a chosen line outside the handed set simply
    // stands on the button.
    const lines = ["Line one", "Line two", "Line three", "Line four", "Line five"];
    const optionsOf = (view) =>
      [...view.container.querySelectorAll('[data-testid="hook-picks-focus"] [role="option"]')]
        .map((b) => b.dataset.value);
    const plain = await mount({ picksAsSliders: true, focusOptions: lines, focus: "" });
    // Unpicked, the button stands on the first line — the heal.
    expect(plain.q("hook-picks-focus-button").textContent).toContain("Line one");
    await act(async () => { plain.q("hook-picks-focus-button").click(); });
    expect(optionsOf(plain)).toEqual(lines);
    await plain.unmount();
    const chosen = await mount({ picksAsSliders: true, focusOptions: lines, focus: "Line five" });
    expect(chosen.q("hook-picks-focus-button").textContent).toContain("Line five");
    await act(async () => { chosen.q("hook-picks-focus-button").click(); });
    expect(chosen.q("hook-picks-focus-Line five").getAttribute("aria-selected")).toBe("true");
    await chosen.unmount();
  });

  test("the Opening menu lists its whole standing set — Action, Feeling, Reaction", async () => {
    // Kasra's live report (Dec 11 2026): the Opening menu
    // showed only Action as selectable, its other options
    // never appearing. The menu the control renders carries
    // the whole closed set, three inside the universal cap —
    // pinned here at the DOM the founder's click opens. (The
    // live fault was the reveal wrapper's clip cutting the
    // open menu at the card's foot; its stylesheet pin stands
    // in the render smoke.)
    const view = await mount({ picksAsSliders: true });
    await act(async () => { view.q("hook-picks-opening-button").click(); });
    const options = [...view.container.querySelectorAll('[data-testid="hook-picks-opening"] [role="option"]')]
      .map((b) => b.dataset.value);
    expect(options).toEqual(["action", "feeling", "reaction"]);
    await view.unmount();
  });

  test("the Opening Tools handed in stand as the row's fourth column on the quad spelling", async () => {
    // Kasra's order (Dec 11 2026, from his live screenshots):
    // the tools join the picks row — Result, Shape, Opening,
    // Opening Tools on one even row, the quad spelling —
    // instead of standing alone above it. Without a tools
    // node the row keeps the trio spelling and its three
    // columns, exactly as before.
    const tools = <div data-testid="tools-seat">Opening Tools</div>;
    const withTools = await mount({ picksAsSliders: true, openingTools: tools });
    const quadRow = withTools.container.querySelector(".pick-row");
    expect(quadRow.className).toContain("section-trio");
    expect(quadRow.className).toContain("section-quad");
    expect(quadRow.children.length).toBe(4);
    expect(quadRow.children[3].getAttribute("data-testid")).toBe("tools-seat");
    await withTools.unmount();
    const plain = await mount({ picksAsSliders: true });
    const trioRow = plain.container.querySelector(".pick-row");
    expect(trioRow.className).toContain("section-trio");
    expect(trioRow.className).not.toContain("section-quad");
    expect(trioRow.children.length).toBe(3);
    await plain.unmount();
  });

  test("a saved focus the profile no longer carries reads as the first standing line", async () => {
    // The heal (Nov 28 2026): the dropped line's seat is taken by
    // the first line the profile still carries — the pick the
    // page shows, and the one generation steers with.
    const view = await mount({ focus: "An outcome the profile dropped" });
    expect(view.q("hook-picks-focus").textContent).toContain(OUTCOMES[0]);
    await view.unmount();
  });

  test("the stale note shows only when the line on file predates the picks", async () => {
    const view = await mount({ stale: true });
    const note = view.q("hook-picks-stale-note");
    expect(note).not.toBeNull();
    // The remedy is a fresh generate (ADR 0265); the clearer-hook suggestion
    // left this surface with ADR 0313 and the note must not name it.
    expect(note.textContent).toContain("the Generate button beside the line");
    expect(note.textContent).not.toContain("suggest a clearer hook");
    await view.unmount();
  });
});
