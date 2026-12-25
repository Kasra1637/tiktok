import {
  __resetPendingSavesForTests,
  clearPendingSave,
  clearPendingSavesFor,
  getPendingBlob,
  listPendingSaves,
  recordFailedSave,
  retryPendingSave,
} from "./saveOutbox";

const owner = "anonymous";

beforeEach(() => {
  __resetPendingSavesForTests();
});

test("a recorded failed save lists newest first with its message", () => {
  recordFailedSave({ owner, generationId: "gen-1", filename: "demo-cta.mp4", size: 9, message: "Too large.", blob: new Blob(["x"]) });
  const entries = listPendingSaves(owner);
  expect(entries).toHaveLength(1);
  expect(entries[0].generationId).toBe("gen-1");
  expect(entries[0].message).toBe("Too large.");
});

test("a successful save clears its matching pending entry", () => {
  const blob = new Blob(["x"]);
  const entry = recordFailedSave({ owner, generationId: "gen-1", filename: "demo-cta.mp4", blob });
  recordFailedSave({ owner, generationId: "gen-2", filename: "other.mp4", blob: new Blob(["y"]) });
  clearPendingSavesFor({ owner, generationId: "gen-1", filename: "demo-cta.mp4", blob });
  expect(listPendingSaves(owner).some((e) => e.id === entry.id)).toBe(false);
  expect(listPendingSaves(owner)).toHaveLength(1);
});

test("retrying re-saves the bytes and clears the entry", async () => {
  const blob = new Blob(["bytes"], { type: "video/mp4" });
  const entry = recordFailedSave({ owner, generationId: "gen-9", filename: "big.mp4", blob });
  const saveFn = jest.fn().mockResolvedValue({ id: "saved-1" });
  const row = await retryPendingSave(entry.id, saveFn, owner);
  expect(row).toEqual({ id: "saved-1" });
  expect(saveFn).toHaveBeenCalledWith("gen-9", blob, "big.mp4", entry.id);
  expect(listPendingSaves(owner)).toHaveLength(0);
});

test("retrying without bytes names re-export instead of failing silently", async () => {
  const entry = recordFailedSave({ owner, generationId: null, filename: "demo-cta.mp4", message: "Too large." });
  await expect(retryPendingSave(entry.id, jest.fn(), owner)).rejects.toThrow(/re-export/i);
  expect(listPendingSaves(owner)).toHaveLength(1);
});

test("a failed retry refreshes the message and keeps the entry", async () => {
  const entry = recordFailedSave({ owner, generationId: "gen-1", filename: "demo-cta.mp4", blob: new Blob(["x"]) });
  const saveFn = jest.fn().mockRejectedValue(new Error("Still too large."));
  await expect(retryPendingSave(entry.id, saveFn, owner)).rejects.toThrow("Still too large.");
  const entries = listPendingSaves(owner);
  expect(entries).toHaveLength(1);
  expect(entries[0].message).toBe("Still too large.");
});

test("dismissing drops the entry", () => {
  const entry = recordFailedSave({ owner, filename: "demo-cta.mp4", blob: new Blob(["x"]) });
  clearPendingSave(entry.id, owner);
  expect(listPendingSaves(owner)).toHaveLength(0);
});

test("switching accounts isolates recovery metadata, bytes, mutations, and retries", async () => {
  const a = "user_alex";
  const b = "user_blair";
  const bytes = new Blob(["first account's export"]);
  const first = recordFailedSave({ owner: a, filename: "first.mp4", blob: bytes });
  const second = recordFailedSave({ owner: b, filename: "second.mp4", blob: new Blob(["second export"]) });
  expect(listPendingSaves(b).map(({ id }) => id)).toEqual([second.id]);
  expect(listPendingSaves(null)).toEqual([]);
  expect(getPendingBlob(first.id, b)).toBeNull();
  const save = jest.fn().mockResolvedValue({ id: "saved" });
  await expect(retryPendingSave(first.id, save, b)).rejects.toThrow(/no longer listed/);
  expect(save).not.toHaveBeenCalled();
  clearPendingSave(first.id, b);
  clearPendingSavesFor({ owner: b, filename: "first.mp4", blob: bytes });
  expect(listPendingSaves(a)).toEqual([first]);
  expect(getPendingBlob(first.id, a)).toBe(bytes);
  await expect(retryPendingSave(first.id, save, a)).resolves.toEqual({ id: "saved" });
  expect(save).toHaveBeenCalledWith(null, bytes, "first.mp4", first.id);
  expect(listPendingSaves(a)).toEqual([]);
  expect(listPendingSaves(b)).toEqual([second]);
});

test("legacy entries without an owner are not adopted by any account or local mode", async () => {
  localStorage.setItem("hookforge.demo-cta-pending-saves", JSON.stringify([{ id: "legacy", filename: "private.mp4" }]));
  const save = jest.fn();
  for (const owner of ["user_alex", "user_blair", "anonymous", null]) {
    expect(listPendingSaves(owner)).toEqual([]);
    expect(getPendingBlob("legacy", owner)).toBeNull();
    await expect(retryPendingSave("legacy", save, owner)).rejects.toThrow(/no longer listed/);
  }
  expect(save).not.toHaveBeenCalled();
});

test("the same export upserts one entry and concurrent retries share its save", async () => {
  const blob = new Blob(["same video"], { type: "video/mp4" });
  const entry = recordFailedSave({ owner, generationId: "gen-9", blob, message: "First failure" });
  expect(recordFailedSave({ owner, generationId: "gen-9", blob, message: "Second failure" }).id).toBe(entry.id);
  expect(listPendingSaves(owner).map((item) => item.message)).toEqual(["Second failure"]);
  const save = jest.fn().mockResolvedValue({ id: "saved" });
  const first = retryPendingSave(entry.id, save, owner);
  const second = retryPendingSave(entry.id, save, owner);
  await expect(Promise.all([first, second])).resolves.toEqual([{ id: "saved" }, { id: "saved" }]);
  expect(save).toHaveBeenCalledTimes(1);
});
