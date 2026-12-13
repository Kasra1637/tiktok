import { durableMediaUrl } from "../lib/api";

/**
 * Whether a generation row can stand as the editor's source at all: a
 * finished clip with a copy the browser can fetch. The Demo + CTA route
 * has always refused anything else; which half failed is the route's to
 * word, this only answers the yes/no.
 */
export function isOpenableGeneration(row) {
  return Boolean(row) && row.status === "completed" && Boolean(durableMediaUrl(row));
}

/**
 * The parent a saved Demo + CTA export was made from, or null.
 *
 * Filing an export writes the source generation's id into the export
 * row's prompt_used (backend _store_demo_cta_result) — the one
 * server-side link from a finished Demo + CTA video back to the render
 * whose editor session made it. Only a demo_cta row carries an id there:
 * a plain render's prompt_used is its prompt text, and a standalone
 * export (made from the founder's own footage) carries none.
 */
export function demoCtaParentId(row) {
  if (!row || row.segment_role !== "demo_cta") return null;
  const parent = typeof row.prompt_used === "string" ? row.prompt_used.trim() : "";
  if (!parent || parent === row.id) return null;
  return parent;
}

// An export of an export names its own source in turn, so the walk
// follows the chain; the cap and the visited set keep a malformed cycle
// (two rows naming each other) from walking forever.
const MAX_PARENT_HOPS = 8;

/**
 * The generation the Demo + CTA editor opens on, given the row a door
 * named. A plain render opens on itself. A saved Demo + CTA export opens
 * on the render it was made from — that render's editor session is where
 * the last edited state lives (its draft is keyed by the render's id),
 * so re-editing continues where the founder left off instead of starting
 * from scratch on footage with the demo already baked in.
 *
 * A hop is taken only when the named parent still loads as an openable
 * generation. A parent that is gone, unfinished, or has no fetchable
 * copy leaves the walk where it stands, and the export row itself opens
 * exactly as it did before this resolution existed.
 */
export async function resolveDemoCtaOpenTarget(fetchGeneration, startRow) {
  let target = startRow;
  const seen = new Set([startRow?.id]);
  for (let hop = 0; hop < MAX_PARENT_HOPS; hop += 1) {
    const parentId = demoCtaParentId(target);
    if (!parentId || seen.has(parentId)) break;
    seen.add(parentId);
    let parent = null;
    try {
      parent = await fetchGeneration(parentId);
    } catch {
      parent = null;
    }
    if (!isOpenableGeneration(parent)) break;
    target = parent;
  }
  return target;
}
