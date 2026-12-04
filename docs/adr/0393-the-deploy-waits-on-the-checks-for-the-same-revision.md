# 0393. The deploy waits on the checks for the same revision

**Status:** Accepted

Backend CI ran on backend changes only, the frontend gates ran nowhere but on
a developer's machine, and the push-to-main deploy workflow ran on its own. A
frontend-only change deployed without any check, and a backend change could
deploy while its own suite was still running.

The CI workflow now carries a frontend job: the frontend gates, the Jest
suite and the production build, beside the backend suite. Pull requests run
both jobs. The deploy workflow's first job calls the CI workflow and the
build-and-deploy job needs it, so the revision that deploys is the revision
that passed. CI is no longer triggered directly by pushes to main, which
would have raced the called run under its cancel-in-progress group.

Making Jest a gate meant repairing what had never run: Jest could not resolve
the `@/` webpack alias, so two suites never loaded, and three tests asserted
contracts that later design rounds replaced (the busy button's surface classes,
a "saved" status the draft session no longer prints, and a stale-note remedy
that left the surface with ADR 0313). Each was read against the shipped
implementation and the recorded decision before it was changed; the product
behaviour is unchanged.
