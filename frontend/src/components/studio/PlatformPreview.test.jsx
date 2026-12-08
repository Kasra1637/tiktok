import React, { act } from "react";
import { createRoot } from "react-dom/client";
import PlatformPreview from "./PlatformPreview";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

async function mount(props = {}) {
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  await act(async () => {
    root.render(<PlatformPreview {...props} />);
  });
  const q = (id) => container.querySelector(`[data-testid="${id}"]`);
  return {
    container, q,
    unmount: async () => { await act(async () => root.unmount()); container.remove(); },
  };
}

describe("PlatformPreview", () => {
  test("shows the honest placeholder before any render", async () => {
    const view = await mount();
    expect(view.q("platform-preview-video")).toBeNull();
    expect(view.container.textContent).toContain("The frame previews here once it renders.");
    await view.unmount();
  });

  test("shows the finished clip inside the frame", async () => {
    const view = await mount({ videoUrl: "/api/media/videos/gen-1.mp4?exp=1&sig=abc" });
    const video = view.q("platform-preview-video");
    expect(video).not.toBeNull();
    expect(video.getAttribute("src")).toContain("/api/media/videos/gen-1.mp4");
    await view.unmount();
  });

  test("a broken clip says so inside the frame, in the panels' words", async () => {
    const view = await mount({ videoUrl: "/api/media/videos/gen-1.mp4", videoBroken: true });
    expect(view.q("platform-preview-video")).toBeNull();
    expect(view.container.textContent).toContain("Preview unavailable — download it to view.");
    await view.unmount();
  });

  // Dec 7 2026 (Kasra's order): the Instagram / TikTok toggles are
  // gone from the finished preview, and the safe-zone bands went
  // with them — the frame is the plain video, as HookSnap's has
  // stood since Nov 28 2026. These two tests supersede the zone
  // geometry and toggle tests that stood here under ADR 0245.
  test("renders no platform toggles and no zones", async () => {
    const view = await mount({ videoUrl: "/api/media/videos/gen-1.mp4" });
    expect(view.q("platform-preview-platform-instagram")).toBeNull();
    expect(view.q("platform-preview-platform-tiktok")).toBeNull();
    expect(view.q("platform-preview-zones")).toBeNull();
    expect(view.container.textContent).toContain("Preview");
    await view.unmount();
  });

  test("keeps the video's controls contract and its poster", async () => {
    const view = await mount({
      videoUrl: "/api/media/videos/gen-1.mp4",
      posterUrl: "/api/media/posters/gen-1.jpg",
    });
    const video = view.q("platform-preview-video");
    expect(video.getAttribute("controlsList")).toBe("nodownload noremoteplayback");
    expect(video.getAttribute("poster")).toContain("/api/media/posters/gen-1.jpg");
    await view.unmount();
  });
});
