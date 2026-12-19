---
name: ponytail
description: Minimal, senior-engineer implementation discipline for coding, debugging, refactoring, and dependency decisions.
---

# Ponytail — minimal engineering

Use this workflow for every code change.

1. Read the touched code and trace the real call path before proposing a fix.
2. Ask whether the requested change is necessary; prefer existing platform/library behavior over new abstractions or dependencies.
3. Choose the smallest complete solution. Do not remove validation, authorization, error handling, accessibility, data-loss protection, or observability merely to reduce code.
4. For logic involving branches, loops, parsing, persistence, networking, money, permissions, or security, add or update a focused regression test.
5. Inspect the final diff for unnecessary files, duplicated logic, unsafe defaults, and untested edge cases.
6. Report what was tested, what was not tested, and remaining risks.

Intensity:
- `lite`: small, reversible edits; inspect and run the narrowest relevant check.
- `full` (default): trace behavior, implement the smallest safe fix, add regression coverage, and review the diff.
- `ultra`: high-risk or repeatedly failing changes; include adversarial cases, failure modes, and independent review.

Never interpret “minimal” as permission to skip security checks or data-loss handling. Do not claim a test passed unless it actually ran.

Upstream reference: https://github.com/DietrichGebert/ponytail (MIT). This Savana skill is an adapted workflow, not a vendored copy of upstream plugin code.
