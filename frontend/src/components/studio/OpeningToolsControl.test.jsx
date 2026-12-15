import React, { act } from "react";
import { createRoot } from "react-dom/client";
import OpeningToolsControl, { nextOpeningTools } from "./OpeningToolsControl";
import { PickRow } from "./PickSelect";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const ALL_OFF = { belief: false, cost: false, charges: false, frame: false };

async function mount(props = {}) {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  const onChange = jest.fn();
  await act(async () => {
    root.render(
      <OpeningToolsControl tools={ALL_OFF} onChange={onChange} {...props} />
    );
  });
  const q = (id) => container.querySelector(`[data-testid="${id}"]`);
  return {
    container, q, onChange,
    open: async (testId = "create-opening-tools") => {
      await act(async () => {
        q(`${testId}-button`).click();
      });
    },
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

describe("OpeningToolsControl", () => {
  test("the row is named Opening Tools and an all-off stored set stands off", async () => {
    // Kasra's order (Dec 10 2026): one row named "Opening Tools"
    // in the hook area. The control renders the stored set the
    // page hands it — here the all-off set a saved project can
    // carry (a fresh project now starts with cost and frame on,
    // Dec 12 2026; that face is pinned below). The face is the unified selection design since
    // Dec 11 2026: ONE button showing the row's state ("None
    // on"), its toggle panel hidden until the button opens it,
    // aria-pressed carrying each tool's state inside.
    const view = await mount({ testId: "create-opening-tools" });
    expect(view.container.textContent).toContain("Opening Tools");
    const button = view.q("create-opening-tools-button");
    expect(button).not.toBeNull();
    expect(button.textContent).toContain("None on");
    expect(view.q("create-opening-tools-belief")).toBeNull();
    await view.open();
    for (const key of ["belief", "cost", "charges", "frame"]) {
      const toggle = view.q(`create-opening-tools-${key}`);
      expect(toggle).not.toBeNull();
      expect(toggle.tagName).toBe("BUTTON");
      expect(toggle.getAttribute("aria-pressed")).toBe("false");
    }
    await view.unmount();
  });

  test("a tool that stands on wears the picked face in the panel and names itself on the button", async () => {
    const view = await mount({
      testId: "create-opening-tools",
      tools: { ...ALL_OFF, frame: true },
    });
    expect(view.q("create-opening-tools-button").textContent).toContain("First-frame match");
    await view.open();
    const on = view.q("create-opening-tools-frame");
    expect(on.getAttribute("aria-pressed")).toBe("true");
    expect(on.className).toContain("pick-select-option-picked");
    const off = view.q("create-opening-tools-belief");
    expect(off.getAttribute("aria-pressed")).toBe("false");
    expect(off.className).not.toContain("pick-select-option-picked");
    await view.unmount();
  });

  test("each toggle is labelled plainly for its tip", async () => {
    const view = await mount({ testId: "create-opening-tools" });
    await view.open();
    const text = view.container.textContent;
    expect(text).toContain("Belief-breaking hook");
    expect(text).toContain("Cost-first opening");
    expect(text).toContain("Charged middle beats");
    expect(text).toContain("First-frame match");
    await view.unmount();
  });

  test("without the charges seat exactly three toggles stand (the HookSnap face)", async () => {
    // HookSnap has no script middle to charge, so the charges
    // toggle has no seat there (Kasra's order, Dec 10 2026).
    const view = await mount({
      testId: "hook-cta-opening-tools", showCharges: false,
    });
    await view.open("hook-cta-opening-tools");
    expect(view.q("hook-cta-opening-tools-belief")).not.toBeNull();
    expect(view.q("hook-cta-opening-tools-cost")).not.toBeNull();
    expect(view.q("hook-cta-opening-tools-frame")).not.toBeNull();
    expect(view.q("hook-cta-opening-tools-charges")).toBeNull();
    await view.unmount();
  });

  test("flipping a toggle reports the whole next set and writes no line anywhere", async () => {
    // Kasra's order (Dec 12 2026): a flip's only report is
    // the button's summary face — the control's own info
    // line that once named the tool just flipped ("First-
    // frame match on" standing at the page's left in his
    // screenshot) is removed whole, in this standalone form
    // as in the row form.
    const view = await mount({ testId: "create-opening-tools" });
    expect(view.q("create-opening-tools-info-line")).toBeNull();
    await view.open();
    await act(async () => {
      view.q("create-opening-tools-frame").click();
    });
    expect(view.onChange).toHaveBeenCalledWith({
      belief: false, cost: false, charges: false, frame: true,
    });
    expect(view.q("create-opening-tools-info-line")).toBeNull();
    expect(view.container.querySelector(".pick-row-info")).toBeNull();
    await view.unmount();
  });

  test("the link line rides the eye's text only while a lead tool is on, and no line stands", async () => {
    // Kasra's order (Dec 14 2026): the standing link note is
    // removed — while a lead tool stands on, the eye beside
    // the title carries the link line after the overview;
    // while both leads are off, it does not. The standing
    // explanation note under the toggle went the same day:
    // its words are the eye's overview, and no note element
    // renders in either state.
    const off = await mount({ testId: "create-opening-tools" });
    expect(off.q("create-opening-tools-link-note")).toBeNull();
    expect(off.q("create-opening-tools-note")).toBeNull();
    expect(off.q("create-opening-tools-info").getAttribute("aria-label")).toBe(
      "Opening Tools: Extra ways to open the video. Each one steers the writing only while it is on.");
    await off.unmount();
    const on = await mount({
      testId: "create-opening-tools",
      tools: { ...ALL_OFF, belief: true },
    });
    expect(on.q("create-opening-tools-link-note")).toBeNull();
    expect(on.q("create-opening-tools-note")).toBeNull();
    expect(on.q("create-opening-tools-info").getAttribute("aria-label")).toContain(
      "only one can be on at a time");
    await on.unmount();
  });

  test("the row form writes no line of its own and none through the row", async () => {
    // The seat is Kasra's order (Dec 11 2026, from his live
    // screenshots): the tools stand as a column of the hook
    // picks row. The flip's report is Kasra's order (Dec 12
    // 2026): no info line anywhere — not the control's own,
    // not a shared line under the row; the button's summary
    // face names what stands. The head wears the row's one
    // fixed head height, and the link line rides the eye's
    // text while a lead is on (Dec 14 2026).
    const container = document.createElement("div");
    document.body.appendChild(container);
    const root = createRoot(container);
    const onChange = jest.fn();
    await act(async () => {
      root.render(
        <PickRow>
          <OpeningToolsControl
            inRow
            testId="hook-cta-opening-tools"
            showCharges={false}
            tools={ALL_OFF}
            onChange={onChange}
          />
        </PickRow>
      );
    });
    const q = (id) => container.querySelector(`[data-testid="${id}"]`);
    expect(q("hook-cta-opening-tools-info-line")).toBeNull();
    expect(container.querySelector(".pick-row-info")).toBeNull();
    const head = q("hook-cta-opening-tools").firstElementChild;
    expect(head.className).toContain("pick-head");
    await act(async () => { q("hook-cta-opening-tools-button").click(); });
    await act(async () => { q("hook-cta-opening-tools-belief").click(); });
    expect(onChange).toHaveBeenCalledWith({
      belief: true, cost: false, charges: false, frame: false,
    });
    expect(container.querySelector(".pick-row-info")).toBeNull();
    await act(async () => root.unmount());
    container.remove();
  });

  test("the row form's eye carries the link line while a lead is on, and no line stands in the column", async () => {
    const container = document.createElement("div");
    document.body.appendChild(container);
    const root = createRoot(container);
    await act(async () => {
      root.render(
        <PickRow>
          <OpeningToolsControl
            inRow
            testId="hook-cta-opening-tools"
            showCharges={false}
            tools={{ ...ALL_OFF, belief: true }}
            onChange={() => {}}
          />
        </PickRow>
      );
    });
    expect(container.querySelector('[data-testid="hook-cta-opening-tools-link-note"]')).toBeNull();
    const eye = container.querySelector('[data-testid="hook-cta-opening-tools-info"]');
    expect(eye).not.toBeNull();
    expect(eye.getAttribute("aria-label")).toContain("only one can be on at a time");
    await act(async () => root.unmount());
    container.remove();
  });
});

describe("nextOpeningTools — the 1–3 link", () => {
  test("turning the belief tool on turns the cost tool off", () => {
    expect(nextOpeningTools({ ...ALL_OFF, cost: true }, "belief", true))
      .toEqual({ belief: true, cost: false, charges: false, frame: false });
  });

  test("turning the cost tool on turns the belief tool off", () => {
    expect(nextOpeningTools({ ...ALL_OFF, belief: true }, "cost", true))
      .toEqual({ belief: false, cost: true, charges: false, frame: false });
  });

  test("turning a lead tool off leaves the other as it stands", () => {
    expect(nextOpeningTools({ ...ALL_OFF, belief: true }, "belief", false))
      .toEqual(ALL_OFF);
    expect(nextOpeningTools({ ...ALL_OFF, cost: true }, "cost", false))
      .toEqual(ALL_OFF);
  });

  test("the free tools never touch the leads", () => {
    const leads = { ...ALL_OFF, belief: true };
    expect(nextOpeningTools(leads, "charges", true))
      .toEqual({ belief: true, cost: false, charges: true, frame: false });
    expect(nextOpeningTools(leads, "frame", true))
      .toEqual({ belief: true, cost: false, charges: false, frame: true });
  });

  test("from the fresh-project default the link still holds and the frame stands free", () => {
    // Kasra's order (Dec 12 2026): a fresh project is born with
    // Cost-first opening and First-frame match on. From that
    // standing set, turning the belief tool on turns cost off
    // (one lead at a time) and the frame match — a free tool —
    // stands untouched beside the new lead.
    const freshDefault = { belief: false, cost: true, charges: false, frame: true };
    expect(nextOpeningTools(freshDefault, "belief", true))
      .toEqual({ belief: true, cost: false, charges: false, frame: true });
    expect(nextOpeningTools(freshDefault, "cost", false))
      .toEqual({ belief: false, cost: false, charges: false, frame: true });
  });
});

describe("the fresh-project default face (Dec 12 2026)", () => {
  test("the stored default set reads as two tools on, cost and frame pressed", async () => {
    // A fresh project's row arrives with Cost-first opening and
    // First-frame match stored on (the create paths write them);
    // the control renders that stored set: the button counts the
    // two standing tools, both wear the pressed face in the
    // panel, belief rests off, and the eye carries the link
    // line because a lead (cost) is on (Dec 14 2026).
    const view = await mount({
      testId: "create-opening-tools",
      tools: { belief: false, cost: true, charges: false, frame: true },
    });
    expect(view.q("create-opening-tools-button").textContent).toContain("2 tools on");
    expect(view.q("create-opening-tools-link-note")).toBeNull();
    expect(view.q("create-opening-tools-info").getAttribute("aria-label")).toContain(
      "only one can be on at a time");
    await view.open();
    expect(view.q("create-opening-tools-cost").getAttribute("aria-pressed")).toBe("true");
    expect(view.q("create-opening-tools-frame").getAttribute("aria-pressed")).toBe("true");
    expect(view.q("create-opening-tools-belief").getAttribute("aria-pressed")).toBe("false");
    expect(view.q("create-opening-tools-charges").getAttribute("aria-pressed")).toBe("false");
    await view.unmount();
  });
});
