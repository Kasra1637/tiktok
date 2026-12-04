import { useEffect, useRef } from "react";

/**
 * Ask before the tab closes or reloads while `dirty` is true (ADR 0390).
 *
 * In-app navigation is handled by each page's own unmount flush, because the
 * request survives the page leaving. A tab close or reload is the one exit
 * that cannot be flushed through, so the browser asks instead. The listener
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
