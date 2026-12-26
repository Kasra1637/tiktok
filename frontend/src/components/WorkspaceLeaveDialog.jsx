import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "./ui/dialog";

export default function WorkspaceLeaveDialog({ navigation }) {
  const { open, failure, save, stay, discardAndLeave } = navigation;
  return (
    <Dialog open={open} onOpenChange={(next) => { if (!next) stay(); }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{failure ? "Your changes are still open" : "Saving before leaving"}</DialogTitle>
          <DialogDescription>
            {failure || "Waiting for the server to confirm your changes."}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button type="button" variant="secondary" onClick={stay}>Stay here</Button>
          {failure && (
            <>
              <Button type="button" variant="destructive" onClick={discardAndLeave}>Discard and leave</Button>
              <Button type="button" variant="accent" onClick={save}>Retry save</Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
