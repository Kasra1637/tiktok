import { act } from "react";
import { createRoot } from "react-dom/client";
import { useWorkspaceNavigation } from "./useWorkspaceNavigation";

let mockBlocker;
let mockPredicate;
jest.mock("react-router-dom", () => ({
  useBlocker: (predicate) => {
    mockPredicate = predicate;
    return mockBlocker;
  },
}), { virtual: true });
jest.mock("../lib/api", () => ({ getErrorMessage: (error) => error.message }));

let root;
let container;
let dirty;
let flush;
let discard;
let navigation;

function Editor() {
  navigation = useWorkspaceNavigation({
    dirty,
    isDirty: () => dirty,
    flush,
    discard,
    queryKeys: ["project"],
  });
  return null;
}

const render = () => act(async () => { root.render(<Editor />); });
const location = (pathname, search = "") => ({ pathname, search });

function blockNext(location) {
  mockBlocker = { state: "blocked", location, proceed: jest.fn(), reset: jest.fn() };
  return render();
}

beforeEach(() => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div");
  root = createRoot(container);
  mockBlocker = { state: "unblocked" };
  dirty = true;
  flush = jest.fn();
  discard = jest.fn();
});

afterEach(async () => {
  await act(async () => root.unmount());
  delete global.IS_REACT_ACT_ENVIRONMENT;
});

test("guards document switches and leaves wizard steps alone", async () => {
  await render();
  const currentLocation = location("/create", "?project=a&step=review");
  const shouldBlock = (nextLocation) => mockPredicate({ currentLocation, nextLocation });
  expect(shouldBlock(location("/create", "?project=a&step=finish"))).toBe(false);
  expect(shouldBlock(location("/create", "?project=b&step=review"))).toBe(true);
  expect(shouldBlock(location("/dashboard"))).toBe(true);
  dirty = false;
  expect(shouldBlock(location("/dashboard"))).toBe(false);
});

test("keeps the editor open after a failed save and proceeds after confirmation", async () => {
  flush.mockRejectedValueOnce(new Error("Save interrupted")).mockImplementationOnce(async () => {
    dirty = false;
    return true;
  });
  await blockNext(location("/dashboard"));
  expect(navigation.failure).toBe("Save interrupted");
  expect(mockBlocker.proceed).not.toHaveBeenCalled();
  await act(async () => navigation.save());
  expect(mockBlocker.proceed).toHaveBeenCalledTimes(1);
});

test("requires a deliberate discard when edits are still pending", async () => {
  flush.mockResolvedValue(true);
  await blockNext(location("/dashboard"));
  expect(navigation.failure).toMatch(/did not confirm/);
  expect(mockBlocker.proceed).not.toHaveBeenCalled();
  await act(async () => navigation.discardAndLeave());
  expect(discard).toHaveBeenCalledTimes(1);
  expect(mockBlocker.proceed).toHaveBeenCalledTimes(1);
});

test("a late save cannot navigate after the user chooses to stay", async () => {
  let resolveSave;
  flush.mockImplementation(() => new Promise((resolve) => { resolveSave = resolve; }));
  await blockNext(location("/dashboard"));
  await act(async () => {
    navigation.stay();
    dirty = false;
    resolveSave(true);
  });
  expect(mockBlocker.reset).toHaveBeenCalledTimes(1);
  expect(mockBlocker.proceed).not.toHaveBeenCalled();
});
