import { Button } from "./ui/button";

export default function WorkspaceRecoveryNotice({ recovery, revision, onRestore }) {
  if (!recovery.record) return null;
  const changed = recovery.record.revision !== revision;
  return (
    <aside className="inset-panel space-y-2" aria-label="Recover unsaved edits" data-testid="workspace-recovery">
      <p className="text-sm">
        Unsaved text is available on this device.
        {changed && " The server version has changed. Review the recovered text and the current fields before applying it."}
      </p>
      <details className="text-sm">
        <summary>Review recovered text</summary>
        <dl className="space-y-2">
          {Object.entries(recovery.record.text).map(([field, value]) => (
            <div key={field}>
              <dt className="font-semibold capitalize">{field.replaceAll("_", " ")}</dt>
              <dd className="whitespace-pre-wrap break-words">{value || "Cleared"}</dd>
            </div>
          ))}
        </dl>
      </details>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" size="sm" disabled={recovery.hasEdits} onClick={() => recovery.restore(onRestore)}>
          Apply recovered text
        </Button>
        <Button variant="ghost" size="sm" onClick={recovery.dismiss}>Discard recovery</Button>
      </div>
    </aside>
  );
}
