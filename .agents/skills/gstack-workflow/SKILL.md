---
name: gstack-workflow
description: Product-to-release engineering workflow with explicit planning, review, QA, and release gates.
---

# gstack-inspired engineering workflow

Apply the stages that fit the change; do not run ceremony for a trivial edit.

1. **CEO / product framing** — state the user problem, expected outcome, scope, non-goals, and whether the change should exist.
2. **Engineering plan** — inspect architecture and data flow; identify contracts, dependencies, migrations, failure modes, security boundaries, and acceptance criteria.
3. **Implementation** — assign a clear owner, keep changes isolated, and avoid concurrent writes to the same branch or files.
4. **Staff review** — inspect the diff for correctness, regressions, privacy/security, performance, compatibility, and missing tests. Fix material findings.
5. **QA** — run focused tests, regression tests, static checks, and then the build. Verify changed behavior, not only compilation.
6. **Ship gate** — confirm clean diff, passing CI, version/changelog, reproducible artifact, and rollback/recovery notes. Publish or perform destructive actions only with explicit human approval.
7. **Retro** — record the root cause, what was learned, and one concrete prevention improvement when a defect or incident occurred.

For Savana work, use the project's CEO, Architect, domain Engineer, QA, Security, Research, and Release roles. A role label is not proof of a separately running autonomous agent. Never bypass Savana's permission gateway or approval rules.

Upstream reference: https://github.com/garrytan/gstack (MIT). This is a Savana-native workflow adaptation; upstream scripts, hooks, browser tooling, and runtime are not installed by this file.
