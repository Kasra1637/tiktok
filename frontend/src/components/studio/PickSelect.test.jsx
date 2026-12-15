import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { PickDropDown, PickRow } from "./PickSelect";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const OPTIONS = [
  { value: "question", label: "Question" },
  { value: "statement", label: "Statement" },
  { value: "command", label: "Command" },
];

// The stage the flip is measured against (Dec 14 2026): jsdom
// hands every element a zero rect, so the button's place in the
// viewport, the viewport's height and the sticky bar's seat are
// stubbed per test and restored after it. The bar is a plain div
// wearing the wizard bar's testid, exactly the element the
// control looks for.
function stubStage({ innerHeight, buttonTop, buttonBottom, barTop = null }) {
  const originalRect = Element.prototype.getBoundingClientRect;
  const originalHeight = window.innerHeight;
  Object.defineProperty(window, "innerHeight", { configurable: true, value: innerHeight });
  let bar = null;
  if (barTop !== null) {
    bar = document.createElement("div");
    bar.setAttribute("data-testid", "wizard-arrows");
    document.body.appendChild(bar);
  }
  Element.prototype.getBoundingClientRect = function () {
    if (this.getAttribute && this.getAttribute("data-testid") === "wizard-arrows") {
      return { top: barTop, bottom: barTop + 60, left: 0, right: 0, width: 0, height: 60, x: 0, y: barTop, toJSON: () => ({}) };
    }
    if (this.tagName === "BUTTON") {
      return { top: buttonTop, bottom: buttonBottom, left: 0, right: 200, width: 200, height: buttonBottom - buttonTop, x: 0, y: buttonTop, toJSON: () => ({}) };
    }
    return { top: 0, bottom: 0, left: 0, right: 0, width: 0, height: 0, x: 0, y: 0, toJSON: () => ({}) };
  };
  return () => {
    Element.prototype.getBoundingClientRect = originalRect;
    Object.defineProperty(window, "innerHeight", { configurable: true, value: originalHeight });
    if (bar) bar.remove();
  };
}

async function mount(ui) {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  await act(async () => {
    root.render(ui);
  });
  const q = (id) => container.querySelector(`[data-testid="${id}"]`);
  return {
    container, q,
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

describe("the unified selection design (Dec 11 2026)", () => {
  test("a list pick is one button showing only its current choice, its list hidden", async () => {
    const onChange = jest.fn();
    const view = await mount(
      <PickDropDown
        options={OPTIONS}
        current="statement"
        onChange={onChange}
        testId="shape"
        ariaLabel="Hook shape"
      />
    );
    const button = view.q("shape-button");
    expect(button.textContent).toContain("Statement");
    expect(button.getAttribute("aria-expanded")).toBe("false");
    // No option stands anywhere until the button opens the list.
    expect(view.q("shape-question")).toBeNull();
    expect(view.container.textContent).not.toContain("Command");
    await act(async () => {
      button.click();
    });
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(view.q("shape-statement").getAttribute("aria-selected")).toBe("true");
    expect(view.q("shape-question").getAttribute("aria-selected")).toBe("false");
    await act(async () => {
      view.q("shape-command").click();
    });
    expect(onChange).toHaveBeenCalledWith("command");
    expect(view.q("shape-command")).toBeNull();
    await view.unmount();
  });

  test("no info line stands under the row, and a pick writes no text outside its toggle", async () => {
    // Kasra's order (Dec 12 2026, his standing law): all the
    // information belongs to its designated UI and toggle,
    // not sitting outside anywhere else. The shared info line
    // the Dec 11 design stood under the row — naming the
    // pick just changed — is removed whole: no line, no
    // reserved space, and choosing a pick reports only
    // through the button's own face.
    const onChange = jest.fn();
    function Harness() {
      const [current, setCurrent] = React.useState("question");
      return (
        <PickRow rowClassName="section-trio">
          <div>
            <PickDropDown
              options={OPTIONS}
              current={current}
              onChange={(value) => { setCurrent(value); onChange(value); }}
              testId="shape"
              ariaLabel="Hook shape"
            />
          </div>
        </PickRow>
      );
    }
    const view = await mount(<Harness />);
    expect(view.container.querySelector(".pick-row")).not.toBeNull();
    expect(view.container.querySelector(".pick-row-info")).toBeNull();
    expect(view.q("picks-info-line")).toBeNull();
    await act(async () => {
      view.q("shape-button").click();
    });
    await act(async () => {
      view.q("shape-statement").click();
    });
    expect(onChange).toHaveBeenCalledWith("statement");
    // The button names the new pick; nothing else on the
    // page carries its label as a line of its own.
    expect(view.q("shape-button").textContent).toContain("Statement");
    expect(view.container.querySelector(".pick-row-info")).toBeNull();
    await view.unmount();
  });

  test("a list with room below opens downward, as it always has", async () => {
    const restore = stubStage({ innerHeight: 768, buttonTop: 20, buttonBottom: 60 });
    const view = await mount(
      <PickDropDown
        options={OPTIONS}
        current="statement"
        onChange={() => {}}
        testId="shape"
        ariaLabel="Hook shape"
      />
    );
    await act(async () => {
      view.q("shape-button").click();
    });
    const menu = view.q("shape-menu");
    expect(menu.getAttribute("data-placement")).toBe("down");
    expect(menu.classList.contains("pick-select-menu-up")).toBe(false);
    await view.unmount();
    restore();
  });

  test("a list near the page bottom opens upward instead of under the sticky bar", async () => {
    // Kasra's live report (Dec 14 2026): the Backdrop list opened
    // downward near the Create page's foot and its second choice
    // sat hidden under the wizard's sticky bottom bar. The bar
    // stands in the room below the button, so the list flips.
    const restore = stubStage({ innerHeight: 768, buttonTop: 460, buttonBottom: 500, barTop: 560 });
    const view = await mount(
      <PickDropDown
        options={OPTIONS}
        current="statement"
        onChange={() => {}}
        testId="shape"
        ariaLabel="Hook shape"
      />
    );
    await act(async () => {
      view.q("shape-button").click();
    });
    const menu = view.q("shape-menu");
    expect(menu.getAttribute("data-placement")).toBe("up");
    expect(menu.classList.contains("pick-select-menu-up")).toBe(true);
    // The flip changes no option, order or word.
    expect(view.q("shape-question")).not.toBeNull();
    expect(view.q("shape-statement").getAttribute("aria-selected")).toBe("true");
    expect(view.q("shape-command")).not.toBeNull();
    await view.unmount();
    restore();
  });

  test("an unset pick rests on its named face and chooses nothing", async () => {
    const view = await mount(
      <PickDropDown
        options={[{ value: "woman", label: "Woman" }, { value: "man", label: "Man" }]}
        current=""
        restLabel="Not set"
        onChange={() => {}}
        testId="wearer"
        ariaLabel="Clothing for"
      />
    );
    expect(view.q("wearer-button").textContent).toContain("Not set");
    await act(async () => {
      view.q("wearer-button").click();
    });
    expect(view.q("wearer-woman").getAttribute("aria-selected")).toBe("false");
    expect(view.q("wearer-man").getAttribute("aria-selected")).toBe("false");
    await view.unmount();
  });
});
