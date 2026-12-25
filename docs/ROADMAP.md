# Development roadmap

Only Phase 1 is authorized. Each later phase requires separate approval after review of scope, risks and test evidence. No delivery dates are assumed.

| Phase | Scope | Exit evidence |
| --- | --- | --- |
| 1 | Local initialization, product and engineering documentation | File, link, example and ignore checks recorded |
| 2 | Local backend foundation | Reproducible Python setup, pinned compatible dependencies, configuration validation, structured errors and redacted logs, one health route, passing local tests and setup guide |
| 3 | Persistence and business isolation | PostgreSQL migrations, membership checks, tenant isolation and transaction tests |
| 4 | Inventory and sales | Synthetic imports, row validation, atomic commit, deduplication and reproducible shortage calculations |
| 5 | Supplier quotes and text instructions | Reviewable structured inputs, normalized units, comparable charges and rejected ambiguous terms |
| 6 | Deterministic planning | Budget and constraint validator, solver comparison, explanations and infeasibility cases |
| 7 | Review and purchase records | Authenticated decisions, stale-input checks, cross-plan safeguards, atomic orders, history and concurrency tests |
| 8 | Web workflow | Accessible import, comparison, decision and history screens backed by tested contracts |
| 9 | Multilingual assistance | Approved provider evaluation, voice and quote drafts, verified localized summaries, manual fallback and language review |
| 10 | Release readiness and demonstration | End-to-end synthetic rehearsal, security and recovery review, measured limits and deployment proposal |

## Proposed Phase 2 boundary

Inspect Python tooling and verify current package support before choosing versions. Prefer one small backend package with a test directory. Specify the liveness contract in [API spec](API_SPEC.md), test successful and invalid configuration, and document clean local start and test commands.

Defer database provisioning, UI, solver, AI calls, hosted CI and deployment. An early provider feasibility study may be worth scheduling separately if verified competition rules make it time-sensitive. No phase authorizes external resources by itself.
