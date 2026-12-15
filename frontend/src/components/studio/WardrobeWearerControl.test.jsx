import React, { act } from "react";
import { createRoot } from "react-dom/client";
import WardrobeWearerControl from "./WardrobeWearerControl";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

async function mount(props = {}) {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  const onChange = jest.fn();
  await act(async () => {
    root.render(
      <WardrobeWearerControl value="" onChange={onChange} {...props} />
    );
  });
  const q = (id) => container.querySelector(`[data-testid="${id}"]`);
  const open = async () => {
    await act(async () => {
      q("wardrobe-wearer-button").click();
    });
  };
  return {
    container, q, onChange, open,
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

describe("WardrobeWearerControl — the drop-down face (Dec 11 2026)", () => {
  test("unset shows Not set on the one button, its list hidden, nothing chosen", async () => {
    // The unified selection design: ONE button showing only
    // the current pick — "Not set" while none stands — with
    // the option list hidden until the button opens it, and
    // no option reading as chosen. Nothing has written.
    const view = await mount({ testId: "wardrobe-wearer" });
    expect(view.q("wardrobe-wearer").getAttribute("data-value")).toBe("");
    const button = view.q("wardrobe-wearer-button");
    expect(button).not.toBeNull();
    expect(button.textContent).toContain("Not set");
    expect(button.getAttribute("aria-expanded")).toBe("false");
    expect(view.q("wardrobe-wearer-woman")).toBeNull();
    expect(view.q("wardrobe-wearer-man")).toBeNull();
    await view.open();
    expect(view.q("wardrobe-wearer-woman").getAttribute("aria-selected")).toBe("false");
    expect(view.q("wardrobe-wearer-man").getAttribute("aria-selected")).toBe("false");
    expect(view.onChange).not.toHaveBeenCalled();
    await view.unmount();
  });

  test("a tap on an option picks it — Woman first, Man alike", async () => {
    const view = await mount({ testId: "wardrobe-wearer" });
    await view.open();
    await act(async () => {
      view.q("wardrobe-wearer-woman").click();
    });
    expect(view.onChange).toHaveBeenCalledWith("woman");
    // The list closes behind the pick.
    expect(view.q("wardrobe-wearer-man")).toBeNull();
    await view.unmount();

    const view2 = await mount({ testId: "wardrobe-wearer" });
    await act(async () => {
      view2.q("wardrobe-wearer-button").click();
    });
    await act(async () => {
      view2.q("wardrobe-wearer-man").click();
    });
    expect(view2.onChange).toHaveBeenCalledWith("man");
    await view2.unmount();
  });

  test("a standing pick names itself on the button and reads chosen in the list", async () => {
    const view = await mount({ testId: "wardrobe-wearer", value: "man" });
    expect(view.q("wardrobe-wearer").getAttribute("data-value")).toBe("man");
    expect(view.q("wardrobe-wearer-button").textContent).toContain("Man");
    await view.open();
    expect(view.q("wardrobe-wearer-man").getAttribute("aria-selected")).toBe("true");
    expect(view.q("wardrobe-wearer-woman").getAttribute("aria-selected")).toBe("false");
    await act(async () => {
      view.q("wardrobe-wearer-woman").click();
    });
    expect(view.onChange).toHaveBeenCalledWith("woman");
    await view.unmount();
  });

  test("a value outside the two options reads as unset", async () => {
    const view = await mount({ testId: "wardrobe-wearer", value: "child" });
    expect(view.q("wardrobe-wearer").getAttribute("data-value")).toBe("");
    expect(view.q("wardrobe-wearer-button").textContent).toContain("Not set");
    await view.unmount();
  });

  test("the pick's words live behind the eye beside the title, and no line stands under the toggle", async () => {
    // Kasra's order (Dec 14 2026): the standing explanation
    // note under this toggle is removed; the eye the other
    // picks wear stands beside the Clothing for title, its
    // aria-label carrying the same words the note carried.
    const view = await mount({ testId: "wardrobe-wearer" });
    const eye = view.q("wardrobe-wearer-info");
    expect(eye).not.toBeNull();
    expect(eye.getAttribute("aria-label")).toBe(
      "Clothing for: Who the clothing is picked for — it steers the wardrobe options and nothing else.");
    expect(view.q("wardrobe-wearer-note")).toBeNull();
    expect(view.container.querySelector(".pick-note")).toBeNull();
    await view.unmount();
  });
});
