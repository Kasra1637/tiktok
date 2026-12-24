import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Button } from "../components/ui/button";
import { TriangleAlert as AlertTriangle, Smartphone } from "lucide-react";
import { Alert, AlertDescription } from "../components/ui/alert";
import PageHeader from "../components/PageHeader";
import PageFrame from "../components/PageFrame";
import { EditorGridMirror } from "../components/PageSkeletons";
import { api, getErrorMessage, durableMediaUrl } from "../lib/api";
import { DemoCtaEditor } from "../demoCta/DemoCtaEditor";
import { resolveDemoCtaOpenTarget } from "../demoCta/resolveOpenTarget";
import { useAccountOwner } from "../components/auth/AccountOwner";

function ScopedEditor(props) {
  const owner = useAccountOwner();
  if (!owner) {
    return (
      <div role="status" aria-label="Loading draft owner">
        <EditorGridMirror />
      </div>
    );
  }
  return <div className="page-content-enter"><DemoCtaEditor key={`${owner}:${props.generation?.id || "standalone"}`} {...props} draftOwner={owner} /></div>;
}

/**
 * Native Product Demo + CTA studio.
 *
 * One editor, two shapes:
 *
 * - `/demo-cta` — the editor standalone, so Demo + CTA works on the founder's
 *   own footage.
 * - `/demo-cta/:generationId` — the same editor with that render pinned as the
 *   source and the export filed beside it in History. A saved Demo + CTA
 *   export named here resolves to the render it was made from, so
 *   re-editing an exported video continues that render's session instead
 *   of starting over on the exported footage (resolveOpenTarget).
 *
 * Reached from the sidebar, from a finished render in the studio, and from a
 * finished clip in History. The list of finished renders that used to sit under
 * the standalone editor is gone: History is where a finished clip is chosen,
 * and the editor already takes its own footage, so a second way in below it was
 * a competing entry point rather than a shortcut.
 */
function EditorRoute({ generationId }) {
  const [generation, setGeneration] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    setError(null);
    api
      .getGeneration(generationId)
      .then(async (row) => {
        if (!row || row.status !== "completed") {
          setError(
            "This clip isn't finished yet. Pick a completed video to edit."
          );
          setGeneration(null);
          return;
        }
        // The fetchable copy must be durable. video_url carries the provider's
        // temporary link for a provider render, which the browser can never
        // fetch, so a row that has only that (no durable r2_url copy) is not
        // openable even though the generator is "completed".
        const sourceUrl = durableMediaUrl(row);
        if (!sourceUrl) {
          setError(
            "Clip not saved yet. Retry saving in History or upload your own footage."
          );
          setGeneration(null);
          return;
        }
        // A saved Demo + CTA export is a finished video, not an editing
        // session: no draft stands under its own id, so opening the editor
        // on it would start from scratch on footage with the demo already
        // baked in. The export names the render it was made from, and that
        // render's session is where the last edited state lives — open
        // there instead, so re-editing continues where the founder left
        // off. An export whose source can no longer open falls back to
        // the export itself, exactly as before (resolveOpenTarget).
        const target = await resolveDemoCtaOpenTarget(api.getGeneration, row);
        setGeneration({ ...target, sourceUrl: durableMediaUrl(target) });
      })
      .catch((err) => setError(getErrorMessage(err)));
  }, [generationId]);

  useEffect(() => {
    load();
  }, [load]);

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTriangle className="h-4 w-4" />
        <AlertDescription>
          {error}
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={load}>Try loading again</Button>
            <Button variant="accent" size="sm" asChild>
              <Link to={`/history#generation-${generationId}`}>Review clip in History</Link>
            </Button>
            <Button variant="secondary" size="sm" asChild>
              <Link to="/demo-cta">Upload your own clip</Link>
            </Button>
          </div>
        </AlertDescription>
      </Alert>
    );
  }

  if (!generation) {
    return (
      <div role="status" aria-label="Loading the finished render">
        <EditorGridMirror />
      </div>
    );
  }

  // `load()` already chose the durable copy from the row, so the editor just
  // uses what it was given.
  const sourceUrl = generation.sourceUrl;

  return (
    <ScopedEditor
      key={generation.id}
      generation={generation}
      sourceUrl={sourceUrl}
    />
  );
}

/**
 * The editor with one finished render loaded into it: fetch the row, prove
 * it is a finished clip with a copy the browser can open, then hand it to
 * the editor. Exported under this name because the Create Video wizard's
 * finishing step renders exactly this — the same loader and the same error
 * surface, so the last step of the flow and the standalone route can never
 * disagree about what "opening a render in Demo + CTA" means.
 */
export function DemoCtaGenerationEditor({ generationId }) {
  return <EditorRoute generationId={generationId} />;
}

export function DemoCtaStudio() {
  const { generationId } = useParams();
  return (
    <PageFrame className="space-y-7">
      {/* The page scrolls end to end on every width: the grid below is plain
          flow, and neither column scrolls inside itself (Nov 28 2026) — the
          settings column stands in the page's flow and the preview column
          sticks beside it on desktop at its natural height (Dec 23 2026),
          with no height budget and no inner scroll. No viewport lock —
          founders scroll up and down through every group (End Card, Story,
          Hook, Second clip, Base clip & look) instead of paging inside a
          fixed frame. */}
      <PageHeader
        icon={Smartphone}
        title="Demo + CTA"
        description={
          generationId
            ? "Style a finished clip: phone or full-frame, then add CTA."
            : "Style any clip: phone mockup or full-frame for History."
        }
      />
      {generationId ? (
        <EditorRoute generationId={generationId} />
      ) : (
        <ScopedEditor />
      )}
    </PageFrame>
  );
}

export default DemoCtaStudio;
