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
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

describe("EnergyControl", () => {
  test("offers exactly the three stops, in order", async () => {
    // Kasra's order (Dec 9 2026): Steady, Lively, Bold — three
    // stops, no fourth invented.
    const view = await mount();
    const stops = [...view.container.querySelectorAll('[data-testid="energy-slider"] .pick-slider-stop')]
      .map((b) => b.dataset.value);
    expect(stops).toEqual(["steady", "lively", "bold"]);
    await view.unmount();
  });

  test("rests on Lively, the middle stop — the deliberate exception", async () => {
    // The one pick that does not rest on its left stop: Lively's
    // definition is the level Kasra's research points at, so an
    // unset value stands on the middle stop with its name lit.
    const view = await mount();
    const knob = view.q("energy-knob");
    expect(knob).not.toBeNull();
    expect(knob.getAttribute("aria-valuenow")).toBe("1");
    expect(view.q("energy-value").textContent).toBe("Lively");
    expect(view.q("energy").dataset.value).toBe("lively");
    await view.unmount();
  });

  test("a stale value reads as Lively, never as a dead stop", async () => {
    const view = await mount({ value: "frantic" });
    expect(view.q("energy-knob").getAttribute("aria-valuenow")).toBe("1");
    expect(view.q("energy-value").textContent).toBe("Lively");
    await view.unmount();
  });

  test("a stored Bold stands on the right stop", async () => {
    const view = await mount({ value: "bold" });
    expect(view.q("energy-knob").getAttribute("aria-valuenow")).toBe("2");
    expect(view.q("energy-value").textContent).toBe("Bold");
    await view.unmount();
  });

  test("picking a stop reports the choice", async () => {
    const view = await mount();
    await act(async () => { view.q("energy-steady").click(); });
    expect(view.onChange).toHaveBeenCalledWith("steady");
    await act(async () => { view.q("energy-bold").click(); });
    expect(view.onChange).toHaveBeenCalledWith("bold");
    await view.unmount();
  });

  test("the pick's own line stands under it, in Kasra's words", async () => {
    // Ordered with the pick itself (Dec 9 2026): the one short
    // line that says what the pick steers. It is this pick's own
    // line, not a return of the per-stop explainers removed on
    // Nov 27 2026 — no other toggle carries one.
    const view = await mount();
    expect(view.container.textContent).toContain(
      "How alive she is on screen, in her voice, face, hands, and body.");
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
