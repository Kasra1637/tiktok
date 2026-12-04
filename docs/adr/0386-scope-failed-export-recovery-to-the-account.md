# 0386. Scope failed export recovery to the account

**Status:** Accepted

The editor captures the current account when saving an export. Recovery
metadata is stored separately per account, and same-tab bytes and all recovery
actions require the same account. History replaces the recovery subtree on
account changes and revokes its old download URLs. Legacy entries without an
owner are not recovered or assigned to the next person who signs in. Local
development has a separate anonymous scope, not a signed-out hosted fallback.

Every new browser upload, including each part and completion, carries the
original owner for a consistency check against the verified session. This
prevents an in-flight save or retry from being filed under a new account.
The request's owner field never authenticates it; older clients can omit it.
