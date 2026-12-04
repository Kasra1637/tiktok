# 0392. Sign-in keeps the destination; unknown addresses say so

**Status:** Accepted

A signed-out founder who opened a deep link was sent to `/sign-in` and, after
signing in, landed on the Dashboard. The gate now redirects to
`/sign-in?redirect=…` carrying the path, the query and the anchor, and the
sign-in and sign-up pages hand that destination to Clerk. The value is
validated to this origin before it is used: only a path with a single leading
slash is accepted, so an absolute URL, a protocol-relative host, a backslash
the browser would read as one, control characters and the sign-in and sign-up
pages themselves fall back to the Dashboard. The parameter never
authenticates anything; it only says where to go next.

Inside the signed-in app, an address that matches no route renders a
not-found page with links to the Dashboard and History. Before it, an unknown
path rendered the shell with an empty stage, so a stale bookmark looked like a
broken app.

This supersedes ADR 0306's "a finished login lands on the Dashboard — always":
the Dashboard is still where a login with no destination lands, and both auth
pages still force the redirect, but a deep link the gate interrupted is now
where the founder arrives.
