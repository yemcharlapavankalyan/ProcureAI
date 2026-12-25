# ProcureAI

ProcureAI is a planned multilingual procurement assistant for Indian small and medium-sized businesses. An owner should be able to ask what to reorder, compare supplier terms, review a plan within budget and approve specific purchases.

**Phase 1 · Documentation only.** No application, database, provider connection or test suite exists yet. There is nothing to install or run. No credentials are needed.

## A purchase from start to finish

An owner imports stock and sales, uploads quotes and gives instructions by text or voice. ProcureAI asks about ambiguous quantities and terms. Deterministic calculations produce an itemized recommendation showing costs, uncovered demand and alternatives. The owner can reject it or approve that exact version. A separate action records purchase orders and their history. External dispatch is outside the proposed MVP.

## Project guide

| Question | Start here |
| --- | --- |
| Who uses it and what counts as success? | [Product requirements](docs/PRD.md) · [Hackathon plan](docs/HACKATHON.md) |
| Where does each responsibility belong? | [Architecture](docs/ARCHITECTURE.md) · [Technology evaluation](docs/TECH_STACK.md) |
| How will records and requests work? | [Database](docs/DATABASE.md) · [HTTP API](docs/API_SPEC.md) |
| What can AI do safely? | [AI workflow](docs/AI_WORKFLOW.md) · [Security](docs/SECURITY.md) |
| How will we verify the product? | [Testing](docs/TESTING.md) |
| What is approved and what comes next? | [Decisions](docs/DECISIONS.md) · [Roadmap](docs/ROADMAP.md) · [Progress](docs/PROGRESS.md) |

Read [AGENTS.md](AGENTS.md) before making changes. The [environment template](.env.example) lists candidate names only. Keep private data and local configuration out of Git.

The target includes a portfolio demonstration and a possible Sarvam AI Year-End Hackathon submission. Eligibility and integration details remain unverified.
