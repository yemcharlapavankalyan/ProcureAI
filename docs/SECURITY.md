# Security requirements

Phase 2 has no business endpoints or authentication. Keep it on loopback. Environment settings mask keys and passwords. Configure CORS_ORIGINS as a JSON array of explicit HTTP origins, empty by default. Development docs are disabled in production mode. The documented startup disables raw access logs. Application logs contain route templates, generated IDs, timings and outcomes. Never enable verbose HTTP wire logging with real credentials.

The following requirements remain subject to implementation and review.

| Risk | Required protection | Verification |
| --- | --- | --- |
| Cross-business access | Authenticate requests, derive membership server-side, deny by default and scope queries and file access | Attempt reads and writes using another business's IDs |
| Unauthorized purchases | Explicit human decision on the displayed version, permission check at execution, immutable totals and audit events | Reject model calls, stale versions, revoked roles and duplicate execution |
| Malicious uploads | Bound size and decompression, check type and structure, isolate parsing, use private storage and escape spreadsheet formulas on export | Exercise malformed, oversized and misleading files |
| Prompt injection | Treat quotes and transcripts as data, restrict tools to draft operations and validate all outputs | Embed fake approval instructions in a synthetic quote |
| Data leakage | Minimize collected data, encrypt transport and stored data, restrict backups and redact errors and logs | Inspect logs, responses, summaries and restore permissions |
| Cost or resource exhaustion | Bound requests, timeouts, solver effort and retries by business | Simulate dependency failure and repeated uploads |

## Secrets and privacy

Use blank placeholders in [.env.example](../.env.example). Inject private values at runtime through server-side configuration. Keep secrets out of client bundles, prompts, examples, logs and commits. Ignore rules are a convenience only. Review staged changes. If exposure occurs, revoke or rotate the credential, investigate access and remove leaked copies.

Before processing customer records, confirm consent, retention and deletion rules for audio, quotes, transcripts, audit records and backups. Review vendor data handling, residency and applicable legal obligations with qualified reviewers. No compliance claim is made. Send only authorized minimum data to approved providers.

Before release, select identity and session controls, address CSRF for cookie-based writes, restrict allowed origins, verify least-privilege database access and rehearse restore and incident response. External supplier dispatch requires a separate design and approval.
