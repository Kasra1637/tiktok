import React, { act } from "react";
import { createRoot } from "react-dom/client";
import EnergyControl from "./EnergyControl";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

async function mount(props = {}) {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  const onChange = jest.fn();
  await act(async () => {
    root.render(<EnergyControl onChange={onChange} {...props} />);
  });
  const q = (id) => container.querySelector(`[data-testid="${id}"]`);
  return {
    container, q, onChange,
    open: async () => { await act(async () => { q("energy-button").click(); }); },
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

describe("EnergyControl", () => {
  test("offers exactly the three options, in order", async () => {
    // Kasra's order (Dec 9 2026): Steady, Lively, Bold — three
    // options, no fourth invented. Since Dec 11 2026 (the
    // unified selection design) they stand behind the one
    // drop-down button, in the same order.
    const view = await mount();
    expect(view.q("energy-steady")).toBeNull();
    await view.open();
    const options = [...view.container.querySelectorAll('[data-testid="energy"] [role="option"]')]
      .map((b) => b.dataset.value);
    expect(options).toEqual(["steady", "lively", "bold"]);
    await view.unmount();
  });

  test("rests on Lively, the middle option — the deliberate exception", async () => {
    // The one pick that does not rest on its left option:
    // Lively's definition is the level Kasra's research points
    // at, so an unset value stands on the middle option with
    // its name on the button.
    const view = await mount();
    expect(view.q("energy-button").textContent).toContain("Lively");
    expect(view.q("energy").dataset.value).toBe("lively");
    await view.open();
    expect(view.q("energy-lively").getAttribute("aria-selected")).toBe("true");
    await view.unmount();
  });

  test("a stale value reads as Lively, never as a dead option", async () => {
    const view = await mount({ value: "frantic" });
    expect(view.q("energy-button").textContent).toContain("Lively");
    expect(view.q("energy").dataset.value).toBe("lively");
    await view.unmount();
  });

  test("a stored Bold stands on the button", async () => {
    const view = await mount({ value: "bold" });
    expect(view.q("energy-button").textContent).toContain("Bold");
    expect(view.q("energy").dataset.value).toBe("bold");
    await view.unmount();
  });

  test("picking an option reports the choice", async () => {
    const view = await mount();
    await view.open();
    await act(async () => { view.q("energy-steady").click(); });
    expect(view.onChange).toHaveBeenCalledWith("steady");
    await view.open();
    await act(async () => { view.q("energy-bold").click(); });
    expect(view.onChange).toHaveBeenCalledWith("bold");
    await view.unmount();
  });

  test("Kasra's line lives in the hint beside the title, never standing under the pick", async () => {
    // Supersedes this test's first form (Dec 9 2026): the
    // line stood under the pick for its first hours, ordered
    // with the pick itself; the same day Kasra ordered it into
    // the hint seat like every other pick's — the eye beside
    // the title, the line on demand only, per his Nov 27 2026
    // rule that no explainer sentence stands under any toggle.
    // The words are his, unchanged.
    const view = await mount();
    const hint = view.q("energy-info");
    expect(hint).not.toBeNull();
    expect(hint.getAttribute("aria-label")).toBe(
      "Energy: How alive she is on screen, in her voice, face, hands, and body.");
    const standing = [...view.container.querySelectorAll("p")]
      .some((p) => p.textContent.includes("How alive she is"));
    expect(standing).toBe(false);
    await view.unmount();
  });

  test("the group wears the shared heading face with its name", async () => {
    const view = await mount();
    const heading = view.container.querySelector(".eyebrow");
    expect(heading).not.toBeNull();
    expect(heading.textContent).toContain("Energy");
    expect(heading.querySelector("svg")).not.toBeNull();
    await view.unmount();
  });
});
