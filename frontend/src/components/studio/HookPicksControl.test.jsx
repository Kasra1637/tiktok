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

  test("the pick shows six lines at a time, the first six that stand alone", () => {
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
      "Spot the pattern before it builds",
      "End the day feeling settled",
      "Trust what your body is saying",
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
    expect(view.q("hook-picks-shape-auto")).toBeNull();
    expect(view.q("hook-picks-shape-question").getAttribute("aria-pressed")).toBe("true");
    expect(view.q("hook-picks-shape-statement").getAttribute("aria-pressed")).toBe("false");
    expect(view.q("hook-picks-stale-note")).toBeNull();
    await view.unmount();
  });

  test("the focus menu offers the app's own outcome lines", async () => {
    const view = await mount();
    const focus = view.q("hook-picks-focus");
    await act(async () => { focus.click(); });
    // The pop-up form opens its Result list through a portal into the document
    // body, so the options are read from there rather than from the control.
    const values = [...document.body.querySelectorAll('[role="option"]')].map((o) => o.dataset.value);
    // The standing lines alone (Nov 28 2026): the menu's old
    // first row — the empty app's-choice value — is gone.
    expect(values).toEqual([...OUTCOMES]);
    await view.unmount();
  });

  test("picking a focus reports the outcome line itself", async () => {
    const view = await mount();
    const focus = view.q("hook-picks-focus");
    await act(async () => { focus.click(); });
    const option = [...document.body.querySelectorAll('[role="option"]')]
      .find((o) => o.dataset.value === OUTCOMES[1]);
    await act(async () => { option.click(); });
    expect(view.onFocusChange).toHaveBeenCalledWith(OUTCOMES[1]);
    await view.unmount();
  });

  test("picking a shape reports the pick", async () => {
    const view = await mount();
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

  test("the slider form renders three sliders, Result first among them", async () => {
    // Result (named Focus until Kasra renamed it, Nov 30 2026)
    // stands in the pick row as its first group (Kasra's
    // order, Nov 27 2026) — three sliders on one line since the
    // Tone removal (Nov 30 2026). Every knob
    // rests on its first stop (Nov 28 2026): the mount's legacy
    // values heal — focus to the first line,
    // shape to Question, opening to Action — and each slider's
    // one name line names that first pick.
    const onOpeningChange = jest.fn();
    const view = await mount({ picksAsSliders: true, opening: "auto", onOpeningChange });
    const firstNames = {
      focus: OUTCOMES[0], shape: "Question", opening: "Action",
    };
    for (const key of ["focus", "shape", "opening"]) {
      expect(view.q(`hook-picks-${key}-slider`)).not.toBeNull();
      const knob = view.q(`hook-picks-${key}-knob`);
      expect(knob).not.toBeNull();
      expect(knob.getAttribute("role")).toBe("slider");
      expect(knob.getAttribute("aria-valuenow")).toBe("0");
      expect(view.q(`hook-picks-${key}-value`).textContent).toBe(firstNames[key]);
    }
    // No tone slider stands in the row (Nov 30 2026).
    expect(view.q("hook-picks-tone-slider")).toBeNull();
    expect(view.q("hook-picks-tone")).toBeNull();
    // The unified face (Nov 27 2026): no stop-names row stands
    // under any slider — only the one pick-name line, asserted
    // above for each of the three.
    expect(view.q("hook-picks-opening-names")).toBeNull();
    expect(view.container.querySelector(".pick-slider-name")).toBeNull();
    // Tapping a stop reports the pick, like the pills do. A tap on the stop
    // the knob already rests on changes nothing, so the tap lands on another.
    await act(async () => { view.q("hook-picks-opening-feeling").click(); });
    expect(onOpeningChange).toHaveBeenCalledWith("feeling");
    await view.unmount();
  });

  test("the slider form caps the Result stops at four standing (Nov 27 2026)", async () => {
    // Kasra's 3–4 range rule: the Result slider's standing stops
    // are the first four complete lines (the app's-choice stop
    // that used to lead them was removed Nov 28 2026); a chosen
    // line outside them takes the fourth seat. The option list
    // itself (the pop-up form's menu) keeps every line —
    // profileOutcomeLines' six-line cap above stands.
    const lines = ["Line one", "Line two", "Line three", "Line four", "Line five"];
    const stopsOf = (view) =>
      [...view.container.querySelectorAll('[data-testid="hook-picks-focus-slider"] .pick-slider-stop')]
        .map((b) => b.dataset.value);
    const plain = await mount({ picksAsSliders: true, focusOptions: lines, focus: "" });
    expect(stopsOf(plain)).toEqual(["Line one", "Line two", "Line three", "Line four"]);
    // Unpicked, the knob stands on the first line — the heal.
    expect(plain.q("hook-picks-focus-knob").getAttribute("aria-valuenow")).toBe("0");
    expect(plain.q("hook-picks-focus-value").textContent).toBe("Line one");
    await plain.unmount();
    const chosen = await mount({ picksAsSliders: true, focusOptions: lines, focus: "Line five" });
    expect(stopsOf(chosen)).toEqual(["Line one", "Line two", "Line three", "Line five"]);
    expect(chosen.q("hook-picks-focus-knob").getAttribute("aria-valuenow")).toBe("3");
    expect(chosen.q("hook-picks-focus-value").textContent).toBe("Line five");
    await chosen.unmount();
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
    expect(note.textContent).toContain("generate a new hook");
    expect(note.textContent).not.toContain("suggest a clearer hook");
    await view.unmount();
  });
});
