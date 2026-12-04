# 0394. The Dashboard's narrow column cannot widen the page

**Status:** Accepted

The Dashboard's destination grid declared its two- and three-column layouts
but no single-column one, so below the `sm` breakpoint the grid fell back to
one implicit `auto` column. An auto column is floored by its items' min-content
width, and each card's hint is a single truncated line, so the column grew to
the longest hint and pushed the whole page 17 px wider than a 390 px phone.

The grid now names its base column (`grid-cols-1`, which Tailwind emits as
`minmax(0, 1fr)`) and each card carries `min-w-0`, so the column shrinks to
the page and the hints truncate inside it. The two wider layouts are unchanged.
