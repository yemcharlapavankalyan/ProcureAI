# Working on ProcureAI

Build a maintainable procurement product for Indian SMEs. Preserve a usable core when AI providers are unavailable.

## Scope and process

1. Read [progress](docs/PROGRESS.md), [roadmap](docs/ROADMAP.md) and [decisions](docs/DECISIONS.md). Inspect the working tree and existing conventions. Preserve unrelated edits.
2. Confirm the approved phase from the user's instructions. Explain the plan, assumptions and blockers before editing. Roadmap entries alone grant no approval.
3. Implement only that scope. Keep changes small, document consequential trade-offs and verify compatibility before adding dependencies. Record unresolved questions explicitly.
4. Run relevant [checks](docs/TESTING.md). Report what ran, failures and skipped checks accurately. Never imply a mock exercised a live provider.
5. Update affected documents and progress, summarize changed files and risks, recommend a commit message and stop for approval before the next phase.

Obtain explicit authorization for purchases, deployment, external resource creation, publication or sending data to third parties. Never disclose credentials.

## Engineering rules

- Start with a modular monolith. Keep transport, provider clients and persistence outside domain calculations. Validate at boundaries and return structured, actionable errors.
- Use exact monetary arithmetic, explicit units and deterministic checks for every recommendation. AI output is untrusted input. Keep purchase authority outside model tools.
- Require an authenticated, authorized human decision tied to an immutable plan version. Check freshness and approval again at execution. Make writes transactional and retries idempotent.
- Scope data access by business. Use structured, redacted logs and separate audit records. Keep raw quotes, audio and secrets out of source control and logs.
- Label synthetic data in fixtures, UI and demos. Use only synthetic fixtures in tests. Add regression tests for business rules and failure paths.
- Keep examples, schemas, migrations and tests aligned. Document the reasoning behind a rule where future maintainers could accidentally weaken it.
