// Location direction state and History classification; API calls are MOCKED.
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { useWizardDirections } from "./useWizardDirections";
import { hasCopyContext } from "./historyRepair";

jest.mock("../lib/api", () => ({
  api: { getDirectionOptions: jest.fn(), refreshDirectionOptions: jest.fn() },
  getErrorMessage: (error) => error.message,
  durableMediaUrl: () => null,
}));
import { api } from "../lib/api";
jest.mock("lucide-react", () => {
  const Icon = () => null;
  return { Loader2: Icon, AlertTriangle: Icon, Info: Icon, MapPin: Icon, ShieldQuestion: Icon, Sparkles: Icon, Target: Icon, ChevronDown: Icon };
});
jest.mock("../components/ui/button", () => ({ Button: ({ children }) => <button>{children}</button> }));
jest.mock("../components/ui/badge", () => ({ Badge: ({ children }) => <span>{children}</span> }));
jest.mock("../components/ui/alert", () => ({
  Alert: ({ children }) => <div>{children}</div>,
  AlertTitle: ({ children }) => <div>{children}</div>,
  AlertDescription: ({ children }) => <div>{children}</div>,
}));
jest.mock("../components/SectionCard", () => ({ GroupLabel: ({ children }) => <span>{children}</span> }));
// The suggestion modal rides the shared Dialog since ADR 0140; the real
// one pulls in the "@/lib/utils" alias jest cannot resolve, and these
// tests never open the modal — a stand-in with the same shape suffices.
jest.mock("../components/ui/dialog", () => ({
  Dialog: ({ children, open }) => (open ? <div>{children}</div> : null),
  DialogContent: ({ children }) => <div>{children}</div>,
  DialogHeader: ({ children }) => <div>{children}</div>,
  DialogFooter: ({ children }) => <div>{children}</div>,
  DialogTitle: ({ children }) => <div>{children}</div>,
  DialogDescription: ({ children }) => <div>{children}</div>,
}));
import { HookContinuityPanel } from "../components/HookContinuityPanel";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

test("strategy scene shows the location in the collapsed summary, once", async () => {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  try {
    await act(async () => { root.render(<HookContinuityPanel project={{
      id: "TEST_scene", status: "draft", content_angle_id: "TEST_angle", assets: [],
      strategy: { hook_line: "Test hook", content_angle_id: "TEST_angle",
        scene: { location: "A city rooftop at noon.", lighting: "Soft light" }, performance: {} },
    }} />); });
    const scene = container.querySelector('[data-testid="strategy-scene-details"]');
    expect(scene.querySelector("summary").textContent).toContain("A city rooftop at noon.");
    expect(scene.textContent.split("A city rooftop at noon.")).toHaveLength(2);
    expect(scene.querySelector('[data-testid="strategy-location"]')).toBeNull();
    expect(container.querySelector('[data-testid="strategy-environment"], [data-testid="strategy-background"], [data-testid="strategy-setting"]')).toBeNull();
  } finally {
    await act(async () => { root.unmount(); });
    container.remove();
  }
});

test("Location-only result is classified as containing context", () => {
  expect(hasCopyContext({ location: "A city rooftop at noon." })).toBe(true);
});

test("direction Location selection dispatches the same editable Location field", async () => {
  api.getDirectionOptions.mockResolvedValue({ location: ["Kitchen", "Rooftop"], lighting: [], wardrobe: [], voice: [], tone: [] });
  const dispatchDraft = jest.fn();
  let direction;
  function Harness() {
    direction = useWizardDirections({
      profileId: "TEST_profile", project: { id: "TEST_project", location: "Kitchen" },
      angle: null, dispatchDraft,
    });
    return <span data-testid="location-selection">{direction.dirSel.location}</span>;
  }
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  try {
    await act(async () => { root.render(<Harness />); });
    expect(container.querySelector('[data-testid="location-selection"]').textContent).toBe("Kitchen");
    await act(async () => { direction.pickScenePart("location")("Rooftop"); });
    expect(dispatchDraft).toHaveBeenLastCalledWith({ type: "edit-field", field: "location", value: "Rooftop", omitDefault: true });
    expect(container.querySelector('[data-testid="location-selection"]').textContent).toBe("Rooftop");
    await act(async () => { direction.pickScenePart("lighting")("Soft light"); });
    expect(dispatchDraft).toHaveBeenLastCalledWith({ type: "edit-field", field: "visual_direction", value: "Soft light", omitDefault: true });
    expect(container.querySelector('[data-testid="location-selection"]').textContent).toBe("Rooftop");
  } finally {
    await act(async () => { root.unmount(); });
    container.remove();
  }
});

test("a wardrobe refresh sends the current location pick; other refreshes send none", async () => {
  // Kasra's order (Nov 29 2026): wardrobe reads the location, so its
  // New options are grounded in the picked place — sleepwear is never
  // offered for an outdoor place. The location rides only on the
  // wardrobe refresh; a location refresh itself carries none.
  api.getDirectionOptions.mockResolvedValue({ location: ["Kitchen", "Garden bench"], lighting: [], wardrobe: ["Plain navy t-shirt"], voice: [], tone: [] });
  api.refreshDirectionOptions.mockResolvedValue({ field: "wardrobe", options: ["Denim jacket over a tee"] });
  const dispatchDraft = jest.fn();
  let direction;
  function Harness() {
    direction = useWizardDirections({
      profileId: "TEST_profile", project: { id: "TEST_project", location: "Garden bench" },
      angle: null, dispatchDraft,
    });
    return <span data-testid="location-selection">{direction.dirSel.location}</span>;
  }
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  try {
    await act(async () => { root.render(<Harness />); });
    expect(container.querySelector('[data-testid="location-selection"]').textContent).toBe("Garden bench");
    await act(async () => { await direction.refreshDirectionField("wardrobe")(); });
    expect(api.refreshDirectionOptions).toHaveBeenLastCalledWith("TEST_profile", expect.objectContaining({
      field: "wardrobe", location: "Garden bench",
    }));
    await act(async () => { await direction.refreshDirectionField("location")(); });
    expect(api.refreshDirectionOptions).toHaveBeenLastCalledWith("TEST_profile", expect.objectContaining({
      field: "location", location: "",
    }));
  } finally {
    await act(async () => { root.unmount(); });
    container.remove();
  }
});

test("a wardrobe refresh sends the resolved Moment; other refreshes send none", async () => {
  // Kasra's order (Dec 14 2026): the Moment dictates the scene, so its
  // wardrobe must be generated for that situation — a family-funeral
  // moment earns dark formal clothing, never a pink hoodie. The hook
  // reads the host's resolved Moment through the ref at refresh time,
  // the location ref's pattern; the moment rides only on the wardrobe
  // refresh, and a host that passes no ref (Create — the server
  // resolves its angle's moment) sends nothing.
  api.getDirectionOptions.mockResolvedValue({ location: ["Park"], lighting: [], wardrobe: ["Plain navy blouse"], voice: [], tone: [] });
  api.refreshDirectionOptions.mockResolvedValue({ field: "wardrobe", options: ["Black formal dress"] });
  const dispatchDraft = jest.fn();
  let direction;
  function Harness() {
    direction = useWizardDirections({
      profileId: "TEST_profile", project: { id: "TEST_project" },
      angle: null, dispatchDraft,
      wardrobeMomentRef: { current: "Attending my family's funeral, held in the park" },
    });
    return null;
  }
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  try {
    await act(async () => { root.render(<Harness />); });
    await act(async () => { await direction.refreshDirectionField("wardrobe")(); });
    expect(api.refreshDirectionOptions).toHaveBeenLastCalledWith("TEST_profile", expect.objectContaining({
      field: "wardrobe", moment: "Attending my family's funeral, held in the park",
    }));
    await act(async () => { await direction.refreshDirectionField("location")(); });
    expect(api.refreshDirectionOptions).toHaveBeenLastCalledWith("TEST_profile", expect.objectContaining({
      field: "location", moment: "",
    }));
  } finally {
    await act(async () => { root.unmount(); });
    container.remove();
  }
});

test("a refresh that returns no options names the failure instead of dying silently", async () => {
  // Kasra's dead button (Nov 21 2026): "New options" for the location
  // produced nothing and said nothing. The endpoint now fails loudly
  // when nothing survives its filters (ADR 0257), and the hook must
  // never swallow an empty success either — an empty list is the same
  // failure wearing a 200, and the section's error line is where it
  // belongs.
  api.getDirectionOptions.mockResolvedValue({ location: ["Kitchen", "Rooftop"], lighting: [], wardrobe: [], voice: [], tone: [] });
  api.refreshDirectionOptions.mockResolvedValue({ field: "location", options: [] });
  const dispatchDraft = jest.fn();
  let direction;
  function Harness() {
    direction = useWizardDirections({
      profileId: "TEST_profile", project: { id: "TEST_project", location: "Kitchen" },
      angle: null, dispatchDraft,
    });
    return <span data-testid="refresh-error">{direction.refreshError}</span>;
  }
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  try {
    await act(async () => { root.render(<Harness />); });
    await act(async () => { await direction.refreshDirectionField("location")(); });
    expect(container.querySelector('[data-testid="refresh-error"]').textContent)
      .toBe("AI direction options failed. Please try again.");
    // The offered list is untouched by the failed refresh.
    expect(direction.directionOptions.location).toEqual(["Kitchen", "Rooftop"]);
  } finally {
    await act(async () => { root.unmount(); });
    container.remove();
  }
});

test("a Location refresh takes over: fresh set stands, first fresh option becomes the pick, old pick on the last seat", async () => {
  // Kasra's order (Nov 30 2026, his pick of the recommended
  // behaviour): the old merge placed the current pick first, so
  // a successful New options left the slider's face identical
  // and the founder saw nothing change. For Location only, the
  // fresh set now takes over in its returned order, the pick
  // moves to the first fresh option through the same dispatch a
  // manual pick makes, and the old pick survives on the last
  // seat, displacing the third fresh option (the standing list
  // is three under Kasra's universal three cap, Dec 11 2026) —
  // never destroyed, one drag away.
  api.getDirectionOptions.mockResolvedValue({ location: ["Kitchen", "Rooftop", "Balcony", "Studio"], lighting: [], wardrobe: [], voice: [], tone: [] });
  api.refreshDirectionOptions.mockResolvedValue({ field: "location", options: ["Harbour", "Market", "Library", "Station"] });
  const dispatchDraft = jest.fn();
  let direction;
  function Harness() {
    direction = useWizardDirections({
      profileId: "TEST_profile", project: { id: "TEST_project", location: "Kitchen" },
      angle: null, dispatchDraft,
    });
    return <span data-testid="location-selection">{direction.dirSel.location}</span>;
  }
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  try {
    await act(async () => { root.render(<Harness />); });
    expect(container.querySelector('[data-testid="location-selection"]').textContent).toBe("Kitchen");
    await act(async () => { await direction.refreshDirectionField("location")(); });
    expect(direction.directionOptions.location).toEqual(["Harbour", "Market", "Kitchen"]);
    expect(container.querySelector('[data-testid="location-selection"]').textContent).toBe("Harbour");
    expect(dispatchDraft).toHaveBeenLastCalledWith({ type: "edit-field", field: "location", value: "Harbour", omitDefault: true });
  } finally {
    await act(async () => { root.unmount(); });
    container.remove();
  }
});

test("a Location refresh whose fresh set carries the old pick still moves the pick to the first fresh option", async () => {
  api.getDirectionOptions.mockResolvedValue({ location: ["Kitchen", "Rooftop", "Balcony", "Studio"], lighting: [], wardrobe: [], voice: [], tone: [] });
  api.refreshDirectionOptions.mockResolvedValue({ field: "location", options: ["Harbour", "Kitchen", "Library", "Station"] });
  const dispatchDraft = jest.fn();
  let direction;
  function Harness() {
    direction = useWizardDirections({
      profileId: "TEST_profile", project: { id: "TEST_project", location: "Kitchen" },
      angle: null, dispatchDraft,
    });
    return <span data-testid="location-selection">{direction.dirSel.location}</span>;
  }
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  try {
    await act(async () => { root.render(<Harness />); });
    expect(container.querySelector('[data-testid="location-selection"]').textContent).toBe("Kitchen");
    await act(async () => { await direction.refreshDirectionField("location")(); });
    expect(direction.directionOptions.location).toEqual(["Harbour", "Kitchen", "Library"]);
    expect(container.querySelector('[data-testid="location-selection"]').textContent).toBe("Harbour");
    expect(dispatchDraft).toHaveBeenLastCalledWith({ type: "edit-field", field: "location", value: "Harbour", omitDefault: true });
  } finally {
    await act(async () => { root.unmount(); });
    container.remove();
  }
});

test("a Wardrobe refresh takes over: fresh set stands, first fresh option becomes the pick, old pick on the last seat", async () => {
  // Kasra's order (later Nov 30 2026): Wardrobe's refresh showed
  // the same stuck face Location's did — the standing merge
  // placed the current pick first, so after New options the
  // first option still showed the old outfit ("Comfortable
  // cream knit") and the set never visibly became new choices.
  // Wardrobe now takes over exactly as Location does: the fresh
  // set stands in its returned order, the pick moves to the
  // first fresh option through the same dispatch a manual pick
  // makes (the composed visual direction), the old pick
  // survives on the last seat — and the refresh guard keeps the
  // saved-text derivation from restoring the old outfit out of
  // the project's saved visual direction while the move's own
  // save is still in flight (the derivation re-runs on the
  // refreshed list below, and the saved text still names the
  // old outfit, which the list still carries on its last seat).
  api.getDirectionOptions.mockResolvedValue({ location: ["Kitchen"], lighting: [], wardrobe: ["Plain navy t-shirt", "Denim jacket"], voice: [], tone: [] });
  api.refreshDirectionOptions.mockResolvedValue({ field: "wardrobe", options: ["Wool coat", "Linen shirt", "Canvas jacket", "Silk scarf"] });
  const dispatchDraft = jest.fn();
  let direction;
  function Harness() {
    direction = useWizardDirections({
      profileId: "TEST_profile", project: { id: "TEST_project", visual_direction: "Plain navy t-shirt" },
      angle: null, dispatchDraft,
    });
    return <span data-testid="wardrobe-selection">{direction.dirSel.wardrobe}</span>;
  }
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  try {
    await act(async () => { root.render(<Harness />); });
    expect(container.querySelector('[data-testid="wardrobe-selection"]').textContent).toBe("Plain navy t-shirt");
    await act(async () => { await direction.refreshDirectionField("wardrobe")(); });
    expect(direction.directionOptions.wardrobe).toEqual(["Wool coat", "Linen shirt", "Plain navy t-shirt"]);
    expect(container.querySelector('[data-testid="wardrobe-selection"]').textContent).toBe("Wool coat");
    expect(dispatchDraft).toHaveBeenLastCalledWith({ type: "edit-field", field: "visual_direction", value: "Wool coat", omitDefault: true });
  } finally {
    await act(async () => { root.unmount(); });
    container.remove();
  }
});
