# Security requirements

These are design requirements. No controls have been implemented or audited.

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
