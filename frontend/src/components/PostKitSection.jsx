import { useEffect, useState } from "react";
import { Check, Copy, PenLine } from "lucide-react";
import RefreshIconButton from "./studio/RefreshIconButton";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { GroupLabel } from "./SectionCard";
import { FactChip, FactList } from "./FactChip";
import { useCopyButton } from "../lib/copyClipboard";
import { api, getErrorMessage } from "../lib/api";

/**
 * The frozen post copy for one render: 1 caption, a hashtag set, cover text.
 *
 * Owns display and regeneration. `onUpdated` optionally commits confirmed
 * copy to a containing record (History), so reopening a drawer or switching
 * between it and Details cannot resurrect the old snapshot.
 *
 * A null or empty kit renders nothing — no placeholder, no derived copy.
 * Old renders frozen with three `captions` still display their first one.
 * Shared by History's drawer, the Details modal, the studio output moment,
 * and the export card.
 *
 * Regeneration is explicit: it only runs when the founder clicks Regenerate,
 * and a failure keeps the current copy on screen with the error instead of
 * replacing it.
 *
 * Copy is one action for the whole kit. The three fields are selectable text,
 * so a Copy button beside each one only repeated the same clipboard write
 * three more times beside the label it sat next to.
 *
 * `ttsText` is the silent render's text-to-speech line (ADR 0246): the
 * creation surfaces pass the render's spoken words when the project's
 * voice pick is silent, and the kit shows them as the paste-for-TikTok
 * guidance beside the rest of the post copy. Empty — every talking
 * render, and every caller that does not know the pick — shows nothing.
 *
 * `pairHashtagsCover` is the Export ready card's layout alone
 * (Kasra's order, Dec 9 2026): the hashtags and the cover text stand
 * side by side under the caption, the cover at the hashtags' right,
 * each keeping its own label and space. Every other seat leaves it
 * off; History's record panel pairs the two fields on its own wide
 * stage (see `pairHashtagsCoverWide` below), and Details and the
 * studio output keep the three stacked rows exactly as they stand.
 *
 * `pairHashtagsCoverWide` is History's record panel layout alone
 * (Kasra's order, Dec 15 2026): inside the record's Post copy
 * section the hashtags and the cover text share one row under the
 * full-width caption — the hashtags at the left in the wider seat
 * (two thirds), the cover text at the right in the narrower one
 * (one third), the ladder's 20px between them — where the record
 * used to stack the three fields one per row. Below the shared
 * breakpoint the pair stacks back to one field per row, hashtags
 * first. Every other seat leaves it off.
 *
 * The wide seat's fields box itself is superseded (Kasra's
 * order, Dec 17 2026, approved from his before/after mock):
 * where this flag stands, the one spec-sheet panel is gone and
 * every field stands in its own `.inset-panel` seat on the
 * detail grid's uniform rhythm — the caption full width at the
 * head, the hashtags and cover text as the pair of seats, and
 * the record's context fields closing the grid as seat rows of
 * their own. The flag is the seat layout's gate, so every other
 * surface keeps the one panel exactly as it stands.
 *
 * `hideCoverText` is the same card's later order (Kasra, Dec 12
 * 2026): the cover text stands ONCE — the Export ready panel above
 * is its single seat — so this section renders no cover row at
 * all. The kit still carries and regenerates the text (the panel
 * reads the same value); only the duplicate seat is gone. Every
 * other seat leaves it off and keeps the cover row.
 *
 * `contextFields` is History's record panel alone (Kasra's
 * order, Dec 15 2026): the record's Plan context fields stand
 * inside this same fields box, closing it under the caption
 * and the hashtags/cover pair — one nest for the copy and its
 * context, no second box and no heading of their own. The
 * caller passes the fields as a node; the box's divide
 * hairline separates them from the pair above. Every other
 * seat leaves it off, and the section renders as it always has.
 * Since the Dec 17 2026 seat layout the nest is the detail
 * grid: the node lands as the grid's closing rows, its fields
 * standing as seats like the copy's own.
 *
 * `editableCoverText` is History's record panel alone
 * (Kasra's order, Dec 17 2026): the cover text seat gains an
 * in-place edit — the founder can replace the frozen kit's
 * cover line where it stands and save it through the
 * post-kit cover-text endpoint, which rewrites only that
 * one field of the stored kit; the saved kit commits
 * through the same `onUpdated` a regenerate uses, so the
 * record and the seat cannot drift apart. A failed save
 * keeps the editor open on the typed words with the error,
 * and the stored line stands. Every other seat leaves it
 * off and keeps the cover row read-only exactly as it
 * stands; the caption and the hashtags stay read-only
 * everywhere, this seat included.
 */
export function PostKitSection({ postKit: initialKit, generationId, onUpdated, ttsText = "", headingIcon = null, pairHashtagsCover = false, pairHashtagsCoverWide = false, hideCoverText = false, contextFields = null, editableCoverText = false }) {
  const { copiedKey, copy } = useCopyButton();
  const [kit, setKit] = useState(initialKit);
  const [regenBusy, setRegenBusy] = useState(false);
  const [regenError, setRegenError] = useState(null);
  const [coverEditing, setCoverEditing] = useState(false);
  const [coverDraft, setCoverDraft] = useState("");
  const [coverBusy, setCoverBusy] = useState(false);
  const [coverError, setCoverError] = useState(null);
  useEffect(() => { setKit(initialKit); }, [initialKit]);
  // A fresh kit from outside (a regenerate committed by the
  // record, a drawer reopened on another render) closes the
  // cover editor: its draft was typed against the old line.
  useEffect(() => { setCoverEditing(false); setCoverError(null); }, [initialKit]);

  const legacyFirst = Array.isArray(kit?.captions)
    ? kit.captions.map((c) => String(c || "").trim()).find((c) => c)
    : "";
  const caption =
    (typeof kit?.caption === "string" && kit.caption.trim()) ||
    legacyFirst ||
    "";
  const hashtags = kit && Array.isArray(kit.hashtags)
    ? kit.hashtags.filter((t) => String(t || "").trim())
    : [];
  const coverText = kit && typeof kit.cover_text === "string"
    ? kit.cover_text.trim()
    : "";

  // A null or empty kit renders nothing: there is nothing honest to show.
  // With the cover seat hidden, a kit carrying only cover text has
  // nothing left to show here either — its words stand in the panel.
  if (!caption && hashtags.length === 0 && (!coverText || hideCoverText)) return null;

  const allText = [caption, hashtags.join(" ")].filter(Boolean).join("\n\n");
  const canRegenerate = !!generationId;
  // The pair forms only when both fields stand: a lone field keeps
  // its stacked row, paired with nothing.
  const pairFields = (pairHashtagsCover || pairHashtagsCoverWide) && !hideCoverText && hashtags.length > 0 && !!coverText;

  // The History seat's cover edit (see `editableCoverText` above):
  // the draft starts from the standing line, an unchanged or empty
  // draft never calls the endpoint, and a save commits the returned
  // kit exactly as a regenerate does.
  const canEditCover = editableCoverText && canRegenerate;
  const startCoverEdit = () => {
    setCoverDraft(coverText);
    setCoverError(null);
    setCoverEditing(true);
  };
  const cancelCoverEdit = () => {
    setCoverEditing(false);
    setCoverError(null);
  };
  const handleCoverSave = async () => {
    if (coverBusy || !canRegenerate) return;
    const next = coverDraft.trim();
    if (!next) return;
    if (next === coverText) {
      setCoverEditing(false);
      return;
    }
    setCoverBusy(true);
    setCoverError(null);
    try {
      const res = await api.updatePostKitCoverText(generationId, next);
      const nextKit = res && typeof res === "object" && res.post_kit ? res.post_kit : res;
      setKit(nextKit);
      onUpdated?.(nextKit);
      setCoverEditing(false);
    } catch (err) {
      // The stored kit is untouched server-side, so the typed words
      // stay in the open editor with the error instead of being lost.
      setCoverError(getErrorMessage(err));
    } finally {
      setCoverBusy(false);
    }
  };

  const captionField = caption ? (
    <div className="post-kit-row post-kit-row-stacked">
      {/* The description's length against TikTok's limit
          rides the label line (ADR 0353): since Kasra's
          Dec 5 2026 order the kit's caption field carries a
          long teaching description whose only bound is the
          2,200-character posting limit, and the count lets
          the founder see the finished description sits
          under it. */}
      <div className="flex items-baseline justify-between gap-2">
        <dt className="eyebrow">Caption</dt>
        <span
          className="font-normal normal-case tracking-normal text-muted-foreground"
          data-testid="postkit-caption-count"
        >
          {String(caption).length} / 2,200
        </span>
      </div>
      {/* The caption contains its own length (Kasra's
          standing rule, Dec 10 2026): captions are always
          long, so the caption's box caps its height and
          scrolls inside itself — a long caption can never
          grow this panel or stretch any section standing
          beside it, on any surface the kit stands on. */}
      <dd className="post-kit-caption min-w-0 break-words text-base leading-relaxed text-foreground/90">
        <span key={String(caption)} className="generated-highlight">{String(caption)}</span>
      </dd>
    </div>
  ) : null;

  const hashtagsField = hashtags.length > 0 ? (
    <div className="post-kit-row post-kit-row-stacked">
      <dt className="eyebrow">Hashtags</dt>
      <dd className="min-w-0">
        <FactList>
          {hashtags.map((tag, i) => (
            <FactChip key={`${tag}-${i}`}>{String(tag)}</FactChip>
          ))}
        </FactList>
      </dd>
    </div>
  ) : null;

  const coverField = coverText && !hideCoverText ? (
    <div className="post-kit-row post-kit-row-stacked">
      {canEditCover ? (
        <div className="flex items-baseline justify-between gap-2">
          <dt className="eyebrow">Cover text</dt>
          {!coverEditing && (
            <Button
              variant="secondary"
              size="sm"
              onClick={startCoverEdit}
              data-testid="postkit-cover-edit"
              className="gap-1.5"
            >
              <PenLine className="h-3.5 w-3.5" aria-hidden="true" />
              Edit
            </Button>
          )}
        </div>
      ) : (
        <dt className="eyebrow">Cover text</dt>
      )}
      <dd className="min-w-0">
        {canEditCover && coverEditing ? (
          <div className="space-y-2">
            <Input
              value={coverDraft}
              onChange={(e) => setCoverDraft(e.target.value)}
              aria-label="Cover text for this render"
              data-testid="postkit-cover-input"
              disabled={coverBusy}
              className="h-9"
            />
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={coverBusy || !coverDraft.trim()}
                busy={coverBusy}
                onClick={handleCoverSave}
                data-testid="postkit-cover-save"
              >
                {coverBusy ? "Saving cover text" : "Save cover text"}
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={coverBusy}
                onClick={cancelCoverEdit}
                data-testid="postkit-cover-cancel"
              >
                Cancel
              </Button>
            </div>
            {coverError && (
              <p className="text-sm text-destructive-text" role="alert" data-testid="postkit-cover-error">
                {coverError}
              </p>
            )}
          </div>
        ) : (
          <span key={coverText} className="generated-highlight text-base font-semibold">{coverText}</span>
        )}
      </dd>
    </div>
  ) : null;

  const handleRegenerate = async () => {
    if (regenBusy || !canRegenerate) return;
    setRegenBusy(true);
    setRegenError(null);
    try {
      const res = await api.regeneratePostKit(generationId);
      const nextKit = res && typeof res === "object" && res.post_kit ? res.post_kit : res;
      setKit(nextKit);
      onUpdated?.(nextKit);
    } catch (err) {
      // The stored copy is untouched server-side, so the current copy stays.
      setRegenError(getErrorMessage(err));
    } finally {
      setRegenBusy(false);
    }
  };

  return (
    <div className="space-y-3" data-testid="post-kit">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <GroupLabel icon={headingIcon || undefined}>Caption, hashtags, cover</GroupLabel>
        <div className="flex flex-wrap items-center gap-2">
          {canRegenerate && (
            // ADR 0382: a regenerate stands as an icon + text link
            // beside its section heading, never a pill — it already
            // sat on this heading line, beside Copy all.
            // Dec 9 2026 (Kasra's order, superseding the face): the
            // shared refresh icon button stands here now — the icon
            // alone, named for the copy it regenerates in its label.
            <RefreshIconButton
              label="Regenerate caption, hashtags and cover"
              testId="postkit-regenerate"
              refreshing={regenBusy}
              onClick={handleRegenerate}
            />
          )}
          <CopyButton
            testId="postkit-copy-all"
            copied={copiedKey === "all"}
            onCopy={() => copy("all", allText, "Post copy")}
            label="Copy all"
          />
        </div>
      </div>
      {regenError && (
        <p className="text-sm text-destructive-text" role="alert" data-testid="postkit-regenerate-error">
          {regenError}
        </p>
      )}

      {/* A silent render's voice lives here, with the rest of the post
          copy (ADR 0246): the kit is what the founder copies at
          posting time, so the text-to-speech line rides with it —
          the exact words TikTok should read aloud, named at the
          moment they are needed. Callers pass the text only for a
          silent render; a talking render's kit shows nothing. */}
      {String(ttsText || "").trim() && (
        <p role="status" className="text-sm text-muted-foreground" data-testid="post-kit-tts-note">
          This video is silent — the character does not speak in it. For a voice on TikTok,
          paste this into TikTok&rsquo;s text-to-speech so TikTok reads it aloud:{" "}
          <span className="font-semibold text-foreground">&ldquo;{String(ttsText).trim()}&rdquo;</span>
        </p>
      )}

      {/* One panel, three labelled rows divided by hairlines: the copy reads as
          a single spec sheet instead of three stacked boxes that each carried
          their own redundant Copy button. Each label stands above its value
          (ADR 0159), and the panel carries no explainer line — the copy
          stands on its own. The generated values themselves wear the one
          generated-text highlight (ADR 0258): plain words, light wash,
          no box of their own inside the panel.
          History's record panel alone (the wide flag) trades the
          panel for the detail seat grid (Kasra's order, Dec 17
          2026): the same fields, each in its own inset-panel seat
          — the caption full width at the head, the hashtags and
          cover text as the pair of seats — and the record's
          context fields closing the grid as seat rows. A lone
          field of the pair keeps its own full-width seat. */}
      {pairHashtagsCoverWide ? (
        <dl className="history-detail-grid" data-testid="post-kit-fields">
          {captionField && (
            <div className="inset-panel history-detail-seat">
              {captionField}
            </div>
          )}

          {pairFields ? (
            <div className="history-detail-pair">
              <div className="inset-panel history-detail-seat">{hashtagsField}</div>
              <div className="inset-panel history-detail-seat">{coverField}</div>
            </div>
          ) : (
            <>
              {hashtagsField && (
                <div className="inset-panel history-detail-seat">{hashtagsField}</div>
              )}
              {coverField && (
                <div className="inset-panel history-detail-seat">{coverField}</div>
              )}
            </>
          )}

          {contextFields}
        </dl>
      ) : (
        <dl
          className="inset-panel divide-fade"
          data-testid="post-kit-fields"
        >
          {captionField}

          {pairFields ? (
            <div className="post-kit-pair">
              {hashtagsField}
              {coverField}
            </div>
          ) : (
            <>
              {hashtagsField}
              {coverField}
            </>
          )}

          {contextFields}
        </dl>
      )}
    </div>
  );
}

function CopyButton({ testId, copied, onCopy, label = "Copy" }) {
  return (
    <Button variant="secondary" size="sm" onClick={onCopy} data-testid={testId}>
      {copied ? (
        <Check className="h-3.5 w-3.5" aria-hidden="true" />
      ) : (
        <Copy className="h-3.5 w-3.5" aria-hidden="true" />
      )}
      {copied ? "Copied" : label}
    </Button>
  );
}

export default PostKitSection;
