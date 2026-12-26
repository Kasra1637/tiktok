import { useRef, useState } from "react";
import { Sparkles } from "lucide-react";
import { Button } from "../ui/button";
import { api, getErrorMessage } from "../../lib/api";

/**
 * The clearer-line rewrite for one spoken line — the hook, or one sentence
 * of the script — and, with the whole script as its line, the script's
 * one whole-script remake (ADR 0205).
 *
 * A suggestion only, offered on every line with no warning gate: the
 * founder asks, reads the suggestion beside their own words, and either
 * takes it — the accept button goes through the normal draft edit, so
 * autosave and the version rules run exactly as if they had typed it — or
 * keeps theirs. A suggestion made for a line the founder has since edited
 * is stale and hides rather than overwriting their newer words.
 */
export default function LineRewriteAction({
  projectId, line, role, hookLine = "", script = "", onAccept, disabled,
  testIdPrefix, buttonLabel, busyLabel, acceptLabel = "Use this line",
}) {
  const key = JSON.stringify([projectId, role, line, hookLine, script]);
  const scopeRef = useRef({ key });
  if (scopeRef.current.key !== key) scopeRef.current = { key };
  const scope = scopeRef.current;
  const [busyFor, setBusyFor] = useState(null);
  const [error, setError] = useState(null);
  const [suggestion, setSuggestion] = useState(null);
  const busy = busyFor === scope;
  const live = suggestion?.scope === scope ? suggestion.line : "";

  const suggest = async () => {
    setBusyFor(scope);
    setError(null);
    try {
      const out = await api.rewriteLine(projectId, { line, role, hook_line: hookLine, script });
      if (scopeRef.current !== scope) return;
      if (!out || typeof out.line !== "string" || !out.line.trim()) {
        throw new Error("No clearer line came back. Try again, or edit the line yourself.");
      }
      setSuggestion({ line: out.line, scope });
    } catch (err) {
      if (scopeRef.current === scope) setError({ scope, message: getErrorMessage(err) });
    } finally {
      setBusyFor((current) => current === scope ? null : current);
    }
  };

  return (
    <div className="space-y-3">
      {!live && (
        // ADR 0382: the rewrite trigger is a re-roll assist, so it
        // stands as an icon + text link, not a pill. The suggestion's
        // own Accept/Dismiss actions below keep their buttons.
        <button type="button"
          className={`inline-flex shrink-0 items-center gap-1.5 text-sm text-muted-foreground underline disabled:opacity-50${busy ? " text-link-busy" : ""}`}
          onClick={suggest}
          disabled={busy || disabled || !projectId || !String(line || "").trim()}
          aria-busy={busy || undefined}
          data-testid={`${testIdPrefix}-button`}>
          <Sparkles className="h-3.5 w-3.5" />
          {busy ? busyLabel : buttonLabel}
        </button>
      )}
      {error?.scope === scope && <p className="text-sm text-destructive-text" role="alert" data-testid={`${testIdPrefix}-error`}>{error.message}</p>}
      {live && (
        <div className="inset-panel space-y-3" data-testid={`${testIdPrefix}-suggestion`}>
          {/* The suggested words wear the generated-text highlight
              (ADR 0258), like the line they would replace; the panel
              around them is the decision's own surface — the accept
              and keep buttons live here — not the words' box. */}
          <p className="text-base"><span key={live} className="generated-highlight font-semibold">{live}</span></p>
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" disabled={disabled} data-testid={`${testIdPrefix}-accept`}
              onClick={() => { onAccept(live); setSuggestion(null); }}>
              {acceptLabel}
            </Button>
            <Button type="button" variant="secondary" size="sm" data-testid={`${testIdPrefix}-dismiss`}
              onClick={() => setSuggestion(null)}>
              Keep mine
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
