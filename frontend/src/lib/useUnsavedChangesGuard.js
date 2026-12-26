import { useEffect, useRef } from "react";

/**
 * Ask before the tab closes or reloads while `dirty` is true (ADR 0390).
 *
 * A tab close or reload cannot wait for an asynchronous save, so the
 * browser asks before discarding the open editor. The listener
 * is attached once and reads the latest value through a ref, so typing does
 * not re-subscribe it.
 */
export function useUnsavedChangesGuard(dirty) {
  const dirtyRef = useRef(dirty);
  dirtyRef.current = dirty;
  useEffect(() => {
    const onBeforeUnload = (event) => {
      if (!dirtyRef.current) return;
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, []);
}

export default useUnsavedChangesGuard;
