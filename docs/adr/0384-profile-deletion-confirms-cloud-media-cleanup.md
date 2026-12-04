# 0384. Profile deletion confirms cloud media cleanup

**Status:** Accepted

An App Profile and its media rows provide the inventory needed to remove
uploads, videos (including Demo + CTA exports), and posters. Dropping the rows
first can leave cloud objects the user no longer has a way to delete.

Delete by the owner's object keys before committing the database cascade. An
unconfirmed deletion leaves the profile and inventory in place and explains
that some files may already be gone. Repeating the delete is safe: an absent
object counts as removed. Without configured storage, hosted deletion with a
media inventory is refused, while local-only development still works. The
database commit rechecks the inventory and active renders after cloud cleanup.
Provider-call logs and dated performance records retain their existing policy.
