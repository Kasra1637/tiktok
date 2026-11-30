import { Button } from "../ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../ui/dialog";

/**
 * The one confirmation for a bulk delete in Assets (Kasra's order,
 * Nov 30 2026).
 *
 * Select mode ends in exactly one ask, and the ask names the count:
 * how many items are about to go, and that it cannot be undone. When
 * some of the picked items are used in projects, the consequence rides
 * as one plain line — the same fact single delete's dialog states for
 * one asset (ADR 0212), counted across the batch. Nothing is deleted
 * while this is open: Cancel is the focused default, and the delete
 * runs only from the confirm button.
 */
export function BulkDeleteConfirmDialog({ confirm, onCancel, onConfirm }) {
  const count = confirm?.count || 0;
  const usedCount = confirm?.usedCount || 0;

  return (
    <Dialog
      open={Boolean(confirm)}
      onOpenChange={(open) => {
        if (!open) onCancel();
      }}
    >
      <DialogContent data-testid="bulk-delete-dialog">
        <DialogHeader>
          <DialogTitle>
            {`Delete ${count} item${count === 1 ? "" : "s"}?`}
          </DialogTitle>
          <DialogDescription>This cannot be undone.</DialogDescription>
        </DialogHeader>

        {usedCount > 0 && (
          <ul
            className="list-disc space-y-1 pl-5 text-sm text-muted-foreground"
            data-testid="bulk-delete-consequences"
          >
            <li>
              {`${usedCount} of them ${usedCount === 1 ? "is" : "are"} used in projects. `}
              Deleting removes the file those projects reference until a new
              one is attached.
            </li>
          </ul>
        )}

        <DialogFooter>
          <Button
            variant="secondary"
            autoFocus
            onClick={onCancel}
            data-testid="bulk-delete-cancel"
          >
            Cancel
          </Button>
          <Button
            variant="accent"
            onClick={onConfirm}
            data-testid="bulk-delete-confirm"
          >
            Delete items
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default BulkDeleteConfirmDialog;
