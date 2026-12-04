# 0383. Hosted Demo + CTA exports require durable storage

**Status:** Accepted

A native Demo + CTA export has no provider rendition to recover. On a hosted
instance, local disk is not enough to report an export as saved to History.

Both the small-file and multi-part saves require a confirmed object-store
upload before inserting the completed History row. Without confirmation the
server returns HTTP 503 and discards the assembled local cache, leaving any
staged parts available for a retry. The browser retains the encoded file for
Download and Retry save. Isolated local development may still use local disk.
Provider render storage and recovery are unchanged.
