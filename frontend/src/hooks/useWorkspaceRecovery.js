import { useEffect, useRef, useState } from "react";
import { discardRecovery, latestRecovery, preserveRecovery, recoveryScope, recoveryText } from "../lib/workspaceRecovery";

export function useWorkspaceRecovery({ owner, kind, recordId, revision, buffer, confirmed }) {
  const scope = recoveryScope(owner, kind, recordId);
  const confirmedRef = useRef(confirmed);
  confirmedRef.current = confirmed;
  const [found, setFound] = useState(null);
  const ownWrite = useRef(null);
  const serialized = JSON.stringify(recoveryText(kind, buffer, confirmed));

  useEffect(() => {
    setFound({ scope, record: latestRecovery(scope, kind, confirmedRef.current) });
  }, [kind, scope]);

  useEffect(() => {
    const text = JSON.parse(serialized);
    if (scope && Object.keys(text).length) {
      const key = preserveRecovery(owner, scope, revision, text);
      if (key) ownWrite.current = { scope, key };
    } else if (scope && ownWrite.current?.scope === scope) {
      discardRecovery(ownWrite.current.key);
      ownWrite.current = null;
    }
  }, [owner, revision, scope, serialized]);

  const record = found?.scope === scope ? found.record : null;
  const dismiss = () => {
    discardRecovery(record?.key);
    setFound(null);
  };
  const restore = (apply) => {
    if (!record) return;
    const key = preserveRecovery(owner, scope, revision, record.text);
    if (key) {
      ownWrite.current = { scope, key };
      if (key !== record.key) discardRecovery(record.key);
    }
    apply(record.text);
    setFound(null);
  };
  const discardCurrent = () => {
    if (ownWrite.current?.scope !== scope) return;
    discardRecovery(ownWrite.current.key);
    ownWrite.current = null;
  };
  return { record, restore, dismiss, discardCurrent, hasEdits: serialized !== "{}" };
}
