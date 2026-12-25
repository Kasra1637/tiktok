import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "../components/ui/button";
import { Alert, AlertDescription } from "../components/ui/alert";
import { api } from "../lib/api";
import { useAccountOwner } from "../components/auth/AccountOwner";
import {
  AlertTriangle,
  ChevronRight,
  Download,
  RotateCcw,
} from "lucide-react";
import {
  clearPendingSave,
  getPendingBlob,
  listPendingSaves,
  PENDING_SAVES_CHANGED,
  retryPendingSave,
} from "../demoCta/saveOutbox";
import { historyActionError } from "./historyRepair";

/**
 * One failed export that created no server row, repaired from the outbox.
 *
 * The bytes live in the editor tab's memory: while this tab is that tab,
 * Download keeps the clip and Retry save files it for real (success reloads
 * the list below). After a reload or in another tab the bytes are gone, so
 * the card says so and sends the founder back to re-export instead of
 * offering buttons that cannot act.
 */
export function PendingSaveCard({ entry, owner, onResolved }) {
  if (!owner || entry.owner !== owner) return null;
  return <OwnedPendingSaveCard key={`${owner}:${entry.id}`} entry={entry} owner={owner} onResolved={onResolved} />;
}

function OwnedPendingSaveCard({ entry, owner, onResolved }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const blob = getPendingBlob(entry.id, owner);
  const [url, setUrl] = useState(null);
  useEffect(() => {
    if (!blob) return undefined;
    const objectUrl = URL.createObjectURL(blob);
    setUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [blob]);
  const retry = async () => {
    setBusy(true);
    setError(null);
    try {
      await retryPendingSave(
        entry.id,
        (generationId, file, filename, exportId) => api.saveDemoCtaExport(generationId, file, filename, owner, exportId),
        owner,
      );
      onResolved?.();
    } catch (err) {
      setError(historyActionError(err, "retry this save"));
    } finally {
      setBusy(false);
    }
  };
  const dismiss = () => {
    clearPendingSave(entry.id, owner);
    onResolved?.();
  };
  return (
    <Alert variant="warning" data-testid={`pending-save-${entry.id}`}>
      <AlertTriangle className="h-4 w-4" />
      <AlertDescription className="flex flex-col gap-2">
        <span className="font-semibold text-foreground">
          {entry.filename || "demo-cta.mp4"} couldn&apos;t be saved — the file is kept.
        </span>
        {entry.message ? <span className="text-muted-foreground">{entry.message}</span> : null}
        <span className="text-muted-foreground">
          {blob
            ? "Download it here so nothing is lost, then press Retry save."
            : "The file bytes left with the editor tab, so re-export it from Demo + CTA."}
        </span>
        {error ? <span role="alert" className="text-destructive-text">{error}</span> : null}
        <span className="flex flex-wrap items-center gap-2">
          {blob && url ? (
            <Button variant="secondary" size="sm" asChild>
              <a href={url} download={entry.filename || "demo-cta.mp4"} data-testid={`pending-save-download-${entry.id}`}>
                <Download className="h-3.5 w-3.5" /> Download
              </a>
            </Button>
          ) : null}
          {blob ? (
            <Button variant="secondary" size="sm" disabled={busy} busy={busy} onClick={retry} data-testid={`pending-save-retry-${entry.id}`}>
              <RotateCcw className="h-3.5 w-3.5" /> {busy ? "Retrying" : "Retry save"}
            </Button>
          ) : (
            <Button variant="secondary" size="sm" asChild>
              <Link to={entry.generationId ? `/demo-cta/${encodeURIComponent(entry.generationId)}` : "/demo-cta"} data-testid={`pending-save-reexport-${entry.id}`}>
                Open Demo + CTA <ChevronRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          )}
          <Button variant="secondary" size="sm" disabled={busy} onClick={dismiss} data-testid={`pending-save-dismiss-${entry.id}`}>
            Dismiss
          </Button>
        </span>
      </AlertDescription>
    </Alert>
  );
}

export function PendingSaveRecovery({ onResolved }) {
  const owner = useAccountOwner();
  // Remount synchronously on account changes so the previous account's
  // entries and object URLs never survive into the next account's render.
  return owner ? <OwnedPendingSaves key={owner} owner={owner} onResolved={onResolved} /> : null;
}

function OwnedPendingSaves({ owner, onResolved }) {
  const [entries, setEntries] = useState(() => listPendingSaves(owner));
  const refresh = useCallback(() => setEntries(listPendingSaves(owner)), [owner]);
  useEffect(() => {
    refresh();
    window.addEventListener(PENDING_SAVES_CHANGED, refresh);
    window.addEventListener("storage", refresh);
    return () => {
      window.removeEventListener(PENDING_SAVES_CHANGED, refresh);
      window.removeEventListener("storage", refresh);
    };
  }, [refresh]);
  if (!entries.length) return null;
  return (
    <div className="space-y-4" data-testid="pending-saves">
      {entries.map((entry) => <PendingSaveCard key={entry.id} entry={entry} owner={owner} onResolved={onResolved} />)}
    </div>
  );
}
