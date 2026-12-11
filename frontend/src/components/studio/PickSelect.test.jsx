import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { PickDropDown, PickRow } from "./PickSelect";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const OPTIONS = [
  { value: "question", label: "Question" },
  { value: "statement", label: "Statement" },
  { value: "command", label: "Command" },
];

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

  test("the row's shared info line stands reserved and names only the pick just changed", async () => {
    const view = await mount(
      <PickRow rowClassName="section-trio" infoTestId="picks-info-line">
        <div>
          <PickDropDown
            options={OPTIONS}
            current="question"
            onChange={() => {}}
            testId="shape"
            ariaLabel="Hook shape"
          />
        </div>
      </PickRow>
    );
    const line = view.q("picks-info-line");
    // The seat stands (its space reserved) before any change,
    // and says nothing.
    expect(line).not.toBeNull();
    expect(line.textContent).toBe("");
    expect(view.container.querySelector(".pick-row")).not.toBeNull();
    await act(async () => {
      view.q("shape-button").click();
    });
    await act(async () => {
      view.q("shape-statement").click();
    });
    expect(line.textContent).toBe("Statement");
    await view.unmount();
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
