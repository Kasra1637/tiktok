# 0388. The panels read the provider render, not the export

**Status:** Accepted

A finished Demo + CTA export is filed beside its render under the same studio
project, so "the newest row for this project" can be the baked export. A panel
or finishing step that adopted it reopened the export as the editable base
clip, where further overlays could be applied a second time.

`GET /generations` accepts `exclude_segment_role`, and every read that means
the render passes `demo_cta`: both render panels' initial, recovery and
re-arm reads, and the Create finishing step's finished-render read. A row with
no role recorded is never excluded. The unfiltered list is unchanged, so
History still shows exports next to their renders. A project whose only
completed row is an export shows no finished render in the panel; the export
remains reachable in History.
