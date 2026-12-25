# 0396 — Features shows captures of the app

Status: accepted

The public Features page needs to show founders the six parts of the
workflow in a layout they can scan on desktop and mobile. Its schematic
previews used a single fixed desktop height, which left large gaps beside
the shorter examples.

The approved layout places the six features on one desktop grid and
stacks each preview under its copy on phones. The feature links jump to
those sections. The marketing heading scale, gradient, backdrop and
chrome come from the same styles as the homepage.

The visuals are local WebP captures of the app with sample records.
`FeaturePreview` selects focused mobile crops and supplies intrinsic sizes
and alternative text. The public page can show the workspace without
loading its application routes or contacting an API. Refresh the
captures when a depicted workflow changes.

Implementation: [Features](../../frontend/src/pages/Features.jsx) and
[FeaturePreview](../../frontend/src/pages/FeaturePreview.jsx).
