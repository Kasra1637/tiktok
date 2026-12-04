# 0385. Verify the demo backdrop before rendering

**Status:** Accepted

Create Video now resolves the selected screen recording from the same App
Profile's active library and decodes one video frame before reserving or
submitting a paid render. A missing or unreadable clip is rejected with a
request to pick another; an attached cover image alone is not a video.

The reservation rechecks the asset in its write transaction, and the library
cannot delete the reserved backdrop while the render or its queued storage
job is active. Draft backdrop picks count toward the asset's usage warning,
but a reference from an idle draft alone does not block deletion. The
delivery-side check remains in place. Real-place renders and HookSnap don't
use this preflight.
