import { useEffect, useState } from "react";
import { useAccountOwner } from "../components/auth/AccountOwner";
import { api } from "../lib/api";
import { forgetDraft, readRecentDraft, subscribeRecentDraft } from "../lib/recentDraft";

export function useVerifiedRecentDraft() {
  const owner = useAccountOwner();
  const [hint, setHint] = useState(readRecentDraft);
  const [checked, setChecked] = useState(null);
  const projectId = hint?.projectId;

  useEffect(() => subscribeRecentDraft(setHint), []);
  useEffect(() => {
    if (!owner || !projectId) return undefined;
    const controller = new AbortController();
    const scope = { owner, projectId };
    const forgetIfCurrent = () => {
      if (readRecentDraft()?.projectId === projectId) forgetDraft();
    };
    api.getStudioProjectResume(projectId, controller.signal).then((row) => {
      if (controller.signal.aborted) return;
      if (row.id === projectId && (row.kind || "video") === "video" &&
          row.surface !== "hook_cta" && row.status !== "archived" && row.profile_status !== "archived") {
        setChecked({ ...scope, name: row.brand_name || "" });
      } else {
        forgetIfCurrent();
      }
    }).catch((error) => {
      if (controller.signal.aborted) return;
      setChecked(null);
      if ([403, 404].includes(error.response?.status)) forgetIfCurrent();
    });
    return () => controller.abort();
  }, [owner, projectId]);
  return projectId && checked?.owner === owner && checked.projectId === projectId
    ? { ...hint, appName: checked.name }
    : null;
}
