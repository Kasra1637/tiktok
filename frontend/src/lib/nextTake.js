/**
 * The winner rule both surfaces share (ADR 0032, verdict per ADR 0124):
 * a "worked" verdict on the whole finished video plus its posted link.
 * A link alone carries no weight, and a verdict alone is judgment
 * without proof of shipping — only the pair counts, everywhere.
 */
export function isWinnerRow(row) {
  return row?.video_verdict === "up" && !!row?.tiktok_url;
}

/**
 * The one row the ledger earns the right to advise on: a finished winner
 * with a recorded count. Archived clips are shelved on purpose, so they
 * stay comparison and never become the suggestion.
 */
export function pickNextTake(renders) {
  return (renders || [])
    .filter((row) => row.status === "completed" && row.tiktok_views != null && isWinnerRow(row))
    .sort((a, b) => (b.tiktok_views ?? -1) - (a.tiktok_views ?? -1))[0] || null;
}

// Older History responses may omit the flag. Only a confirmed absence hides a draft.
export function hasLiveDraft(row) {
  return Boolean(row.studio_project_id && row.project_exists !== false);
}

export function nextTakeFor(row, historyHref) {
  if (hasLiveDraft(row)) {
    const path = row.project_surface === "hook_cta" ? "/hook-cta" : "/create";
    return {
      label: isWinnerRow(row) ? "Another take like this" : "Reuse draft",
      to: `${path}?project=${encodeURIComponent(row.studio_project_id)}`,
    };
  }
  if (row.status === "completed") return { label: "Style clip", to: `/demo-cta/${row.id}` };
  return { label: "Review clip", to: `${historyHref}#generation-${row.id}` };
}
