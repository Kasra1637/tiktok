import React, { act } from "react";
import { createRoot } from "react-dom/client";
import RefreshIconButton from "./RefreshIconButton";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

async function mount(props = {}) {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  await act(async () => {
    root.render(
      <RefreshIconButton
        label="New Wardrobe options"
        testId="refresh-under-test"
        onClick={() => {}}
        {...props}
      />
    );
  });
  return {
    container,
    button: container.querySelector('[data-testid="refresh-under-test"]'),
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

describe("RefreshIconButton (Kasra's order, Dec 9 2026)", () => {
  test("the face is the cycling icon alone — no words stand on it", async () => {
    const view = await mount();
    expect(view.button).not.toBeNull();
    expect(view.button.textContent.trim()).toBe("");
    expect(view.button.querySelector("svg")).not.toBeNull();
    await view.unmount();
  });

  test("the action's name lives in the accessible label and the hover title", async () => {
    const view = await mount();
    expect(view.button.getAttribute("aria-label")).toBe("New Wardrobe options");
    expect(view.button.getAttribute("title")).toBe("New Wardrobe options");
    await view.unmount();
  });

  test("one push fires the same fresh deal the link fired", async () => {
    const onClick = jest.fn();
    const view = await mount({ onClick });
    await act(async () => { view.button.click(); });
    expect(onClick).toHaveBeenCalledTimes(1);
    await view.unmount();
  });

  test("while the fresh set is dealt the arrows spin and the button rests disabled", async () => {
    const view = await mount({ refreshing: true });
    expect(view.button.disabled).toBe(true);
    expect(view.button.getAttribute("aria-busy")).toBe("true");
    const icon = view.button.querySelector("svg");
    expect(icon.getAttribute("class")).toContain("refresh-icon-spin");
    await view.unmount();
  });

  test("at rest the arrows stand still and the button is live", async () => {
    const view = await mount();
    expect(view.button.disabled).toBe(false);
    expect(view.button.getAttribute("aria-busy")).toBeNull();
    const icon = view.button.querySelector("svg");
    expect(icon.getAttribute("class")).not.toContain("refresh-icon-spin");
    await view.unmount();
  });

  test("a host's longer title wins over the label for the hover words", async () => {
    const view = await mount({ title: "Same suggestions, a different ranking" });
    expect(view.button.getAttribute("title")).toBe("Same suggestions, a different ranking");
    expect(view.button.getAttribute("aria-label")).toBe("New Wardrobe options");
    await view.unmount();
  });
});
