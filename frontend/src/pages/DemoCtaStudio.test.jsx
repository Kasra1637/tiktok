import React, { act } from "react";
import { createRoot } from "react-dom/client";

// The Demo + CTA route, mounted against stand-ins (this repo's jest
// cannot resolve react-router-dom v7 or lucide-react ESM, the same
// constraint CreateChooser.test.jsx works under). The editor itself is
// stubbed to a probe that records the generation it was handed: the
// assertions are about WHICH generation the route opens on, because that
// id is the editor session's draft key — the seat of the last edited
// state the re-edit rule (Kasra's order, Dec 13 2026) protects.

let mockRouteId = "gen1";
let mockEditorProps = null;

jest.mock(
  "react-router-dom",
  () => {
    const ReactStub = require("react");
    return {
      Link: ({ to, children, ...rest }) =>
        ReactStub.createElement("a", { href: to, ...rest }, children),
      useParams: () => ({ generationId: mockRouteId }),
    };
  },
  { virtual: true }
);
jest.mock(
  "lucide-react",
  () => {
    const ReactStub = require("react");
    const glyph = () => ReactStub.createElement("span");
    return { TriangleAlert: glyph, Smartphone: glyph };
  },
  { virtual: true }
);
jest.mock("../components/ui/button", () => {
  const ReactStub = require("react");
  return {
    Button: ({ asChild, variant, size, busy, children, ...rest }) =>
      ReactStub.createElement("button", rest, children),
  };
});
jest.mock("../components/ui/alert", () => {
  const ReactStub = require("react");
  return {
    Alert: ({ children, ...rest }) => ReactStub.createElement("div", rest, children),
    AlertDescription: ({ children, ...rest }) => ReactStub.createElement("div", rest, children),
  };
});
jest.mock("../components/ui/skeleton", () => {
  const ReactStub = require("react");
  return {
    Skeleton: (props) => ReactStub.createElement("div", props),
  };
});
jest.mock("../components/PageHeader", () => {
  const ReactStub = require("react");
  return {
    __esModule: true,
    default: () => ReactStub.createElement("div"),
  };
});
jest.mock("../components/PageFrame", () => {
  const ReactStub = require("react");
  return {
    __esModule: true,
    default: ({ children }) => ReactStub.createElement("div", null, children),
  };
});
jest.mock("../components/auth/AccountOwner", () => ({
  useAccountOwner: () => "owner-1",
}));
jest.mock("../demoCta/DemoCtaEditor", () => {
  const ReactStub = require("react");
  return {
    DemoCtaEditor: (props) => {
      mockEditorProps = props;
      return ReactStub.createElement("div", { "data-testid": "editor-probe" });
    },
  };
});
jest.mock("../lib/api", () => {
  const actual = jest.requireActual("../lib/api");
  return { ...actual, api: { getGeneration: jest.fn() } };
});

import { api } from "../lib/api";
import { DemoCtaStudio, DemoCtaGenerationEditor } from "./DemoCtaStudio";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const renderRow = (id, extra = {}) => ({
  id,
  status: "completed",
  segment_role: "hook",
  prompt_used: "the prompt the render was made from",
  r2_url: `https://cdn.example/${id}.mp4`,
  ...extra,
});

const exportRow = (id, parentId, extra = {}) => ({
  id,
  status: "completed",
  segment_role: "demo_cta",
  prompt_used: parentId,
  r2_url: `https://cdn.example/${id}.mp4`,
  ...extra,
});

function installGetGeneration(rows) {
  api.getGeneration.mockImplementation(async (id) => {
    const row = rows[id];
    if (!row) throw new Error(`Generation ${id} not found`);
    return row;
  });
}

async function mount(element) {
  mockEditorProps = null;
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  await act(async () => {
    root.render(element);
  });
  // The route's load is a promise chain; let it settle inside act so the
  // editor's mount (or the error face) is on screen before asserting.
  await act(async () => {});
  return {
    container,
    unmount: async () => {
      await act(async () => root.unmount());
      container.remove();
    },
  };
}

describe("the Demo + CTA route's open target", () => {
  test("a render named in the route opens the editor on that render", async () => {
    mockRouteId = "gen1";
    installGetGeneration({ gen1: renderRow("gen1") });
    const view = await mount(<DemoCtaStudio />);
    expect(mockEditorProps?.generation?.id).toBe("gen1");
    expect(mockEditorProps?.sourceUrl).toBe("https://cdn.example/gen1.mp4");
    expect(api.getGeneration).toHaveBeenCalledTimes(1);
    await view.unmount();
  });

  test("a saved Demo + CTA export opens the editor on the render it was made from", async () => {
    mockRouteId = "exp1";
    installGetGeneration({ exp1: exportRow("exp1", "gen1"), gen1: renderRow("gen1") });
    const view = await mount(<DemoCtaStudio />);
    // The parent render's id is the editor's draft key, so the editor
    // restores the last edited state instead of starting from scratch.
    expect(mockEditorProps?.generation?.id).toBe("gen1");
    expect(mockEditorProps?.sourceUrl).toBe("https://cdn.example/gen1.mp4");
    await view.unmount();
  });

  test("an export whose source is gone opens on the export itself", async () => {
    mockRouteId = "exp1";
    installGetGeneration({ exp1: exportRow("exp1", "gen-gone") });
    const view = await mount(<DemoCtaStudio />);
    expect(mockEditorProps?.generation?.id).toBe("exp1");
    expect(mockEditorProps?.sourceUrl).toBe("https://cdn.example/exp1.mp4");
    await view.unmount();
  });

  test("the wizard's finishing step still opens on its own render", async () => {
    installGetGeneration({ gen1: renderRow("gen1") });
    const view = await mount(<DemoCtaGenerationEditor generationId="gen1" />);
    expect(mockEditorProps?.generation?.id).toBe("gen1");
    expect(api.getGeneration).toHaveBeenCalledTimes(1);
    await view.unmount();
  });
});
