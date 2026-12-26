import { useCallback, useEffect, useRef, useState } from "react";
import { useBlocker } from "react-router-dom";
import { getErrorMessage } from "../lib/api";
import { useUnsavedChangesGuard } from "../lib/useUnsavedChangesGuard";

export function useWorkspaceNavigation({ dirty, isDirty, flush, discard, queryKeys = [] }) {
  useUnsavedChangesGuard(dirty);
  const editor = useRef(null);
  editor.current = { isDirty, queryKeys, flush, discard };
  const shouldBlock = useCallback(({ currentLocation, nextLocation }) => {
    if (!editor.current.isDirty()) return false;
    if (currentLocation.pathname !== nextLocation.pathname) return true;
    const current = new URLSearchParams(currentLocation.search);
    const next = new URLSearchParams(nextLocation.search);
    return editor.current.queryKeys.some((key) => current.get(key) !== next.get(key));
  }, []);
  const blocker = useBlocker(shouldBlock);
  const latest = useRef(blocker);
  latest.current = blocker;
  const attempt = useRef(null);
  const [failure, setFailure] = useState(null);

  const save = useCallback(async () => {
    const blocked = latest.current;
    if (blocked.state !== "blocked") return;
    const flight = { location: blocked.location };
    attempt.current = flight;
    setFailure(null);
    const isCurrent = () => attempt.current === flight &&
      latest.current.state === "blocked" && latest.current.location === flight.location;
    try {
      const saved = await editor.current.flush();
      if (!isCurrent()) return;
      if (saved === false || editor.current.isDirty()) {
        setFailure("The server did not confirm all of your changes.");
      } else {
        latest.current.proceed();
      }
    } catch (error) {
      if (isCurrent()) setFailure(getErrorMessage(error));
    }
  }, []);

  useEffect(() => {
    if (blocker.state !== "blocked") {
      attempt.current = null;
      return;
    }
    if (attempt.current?.location !== blocker.location) save();
  }, [blocker.state, blocker.location, save]);
  useEffect(() => () => { attempt.current = null; }, []);

  const stay = () => {
    attempt.current = null;
    if (latest.current.state === "blocked") latest.current.reset();
  };
  const discardAndLeave = () => {
    if (!failure || latest.current.state !== "blocked") return;
    discard();
    attempt.current = null;
    latest.current.proceed();
  };
  return { open: blocker.state === "blocked", failure, save, stay, discardAndLeave };
}
