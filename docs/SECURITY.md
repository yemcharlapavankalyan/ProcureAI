# Security requirements

Phase 2 introduced public health and metadata endpoints. Keep it on loopback. Environment settings mask keys and passwords. Configure CORS_ORIGINS as a JSON array of explicit HTTP origins, empty by default. Development docs are disabled in production mode. The documented startup disables raw access logs. Application logs contain route templates, generated IDs, timings and outcomes. Never enable verbose HTTP wire logging with real credentials.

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

## Phase 3 local identity

A trusted operator creates an organization and its owner offline. Store the one-time, randomly generated 256-bit bearer token in a password manager. Only its SHA-256 digest is persisted. Owner-issued editor and viewer tokens can be revoked. Never pass tokens in URLs. Use loopback locally and TLS before any remote use. Tokens have absolute and idle expiry. Self-service rotation and revocation affect every device. Trusted operators can restore an owner's access offline. See [credentials](OPERATIONS.md#credentials). Managed identity awaits approval. Authentication determines organization on every request. Ownership cannot be supplied in resource bodies. Application transactions finish before responses are sent.

## Phase 3 document limits

Uploads use a bounded stream, MIME and PDF signature, trailer and cross-reference checks plus rejection of common active or encrypted markers. This is a format screen, not malware detection. The service does not render PDFs, execute embedded content or expose file paths. Keep original files in a trusted viewer for human review. Draft data and source snippets may contain private text. Treat them as inert data, escape them in future UI and never use them for authorization.

Database backups now contain PDFs. Require a retention policy, approved vendor handling, encryption, malware scanning and production role separation before customer rollout. Application scoping does not implement PostgreSQL row-level security. Users within an organization can read draft evidence. Limit membership accordingly.

## Phase 4 proposal controls

Keep request keys random and distinct from credentials. The database stores key digests and enforces organization-qualified ownership and replay uniqueness. Viewers cannot run the solver. Bounded request shapes and per-solve node and time limits reduce CPU exposure. Shared limits and application body bounds apply. Configure an independent ingress policy before hosting. The solver has no file, model or network capabilities. Proposal and simulation records include sensitive terms and prices, which inherit business access and retention requirements. Never treat stored plan validation as execution authority.

## Agent boundary

Keep AGENT_ENABLED off until provider use is authorized. Never put credentials in messages or recordings. A heuristic rejects common secret markers and external URLs. It cannot detect every sensitive value. Raw voice is transient. Transcripts, private history, evidence and generated audio persist in PostgreSQL. Apply retention limits, encrypted storage, deletion rules and environment-specific quota tuning before wider deployment. Do not log payloads, model identifiers from private settings, raw errors or reasoning. The local graph disables external tracing.

Tool identifiers come from code. The model cannot set actor or organization, choose network destinations, run SQL, execute code, approve or order. Even a missed injection stays inside the authenticated allowlist. Treat displayed supplier strings and translations as untrusted text. A provider may still misunderstand the user. Review the source and current proposal before relying on it. Generated speech represents the recorded snapshot and can become stale. A crash during speech generation may require operator recovery of the outstanding claim. Never blindly replay a potentially billed call.

## Phase 6 controls

A server-resolved active owner must explicitly decide and separately execute a review. Role and identity are outside the input schema. Editors may submit. Viewers have read access to reviews and orders, including notes, so keep comments and rejection reasons business-only and free of credentials. Audit access is owner-only. Authorization refusals record the operation, actor, target and request ID without request bodies. Never expose an owner token to a model or general-purpose tool.

Plan digests detect mismatched versions, selections and totals. They are not signatures against a privileged database administrator. Production needs stronger identity and token lifecycle controls, tamper-resistant backups and a policy for separation of duties. An issued order stays internal. No supplier transmission or payment is authorized by this API.

## Phase 7 threat review

| Exposure | Control and evidence | Remaining boundary |
| --- | --- | --- |
| Revocation during a write | Reload actor and role under lock after waiting. A regression test revokes between authentication and the shared writer check. | Existing read requests can finish. Managed identity and device-specific sessions remain open. |
| Ambiguous credentials or oversized bodies | Reject duplicate authorization headers and excessive token length. Count streamed bytes before JSON decoding. Test a chunked over-limit request. | Public deployment still needs upstream limits and timeouts. |
| Cross-tenant reuse | Four synthetic tenants use the same conversation key concurrently. Same-tenant retries converge and foreign reads return 404. | This small in-process test does not establish production throughput. |
| Divergent stock or supplier counters | Owner-only reconciliation reports differences against ledgers. Tests introduce five discrepancies. | No repair authority, warehouse verification or upstream reconciliation. |
| Changed model amounts and outages | Test altered explanations in five languages, a timeout and disabled-provider manual planning. | Provider behavior, speech quality and translation accuracy require separate live evaluation. |
| Recovery with older schema | Readiness rejects older revisions. Restore synthetic data into an independent database and verify contents. | Production backup encryption, retention, offsite copies and recovery objectives remain open. |

Responses use no-store and nosniff. Gitleaks and local credential comparisons cover tracked content and reachable history. They do not establish the absence of all confidential data.

## Backend readiness review

- The API requires one opaque bearer token and stores its digest. Rotation and revocation lock the member. Organization writers, agent tools and publication of a solved plan recheck access. Expiry and disablement stop new authenticated requests. In-flight reads and provider operations may finish. Recovery is offline and audited. Require independent proof of identity and control of the host. A leaked bearer remains usable until revoked or expired.
- [Shared quotas](OPERATIONS.md#capacity-provider-use-and-outages) persist across workers. An independent database transaction charges provider attempts even when workflow writes roll back. Missing metadata, interrupted requests and traffic outside the API limit what these counters establish. Fixed windows permit bursts. Hashed peer addresses still require restricted access. Limit abusive traffic and enforce trustworthy client attribution at the edge.
- The synthetic judge service uses an isolated PostgreSQL project, expiring organizations, a restricted command list and offline preset prompts. It rejects ordinary organization credentials. No shared owner token or third-party service is required. Treat the launcher host, local Docker access, temporary files and handoff as privileged. Eligibility for an internet-facing deployment still depends on the [hosted judge safeguards](DEPLOYMENT.md#conditions-for-hosted-judging).
- Review [identity options](DEPLOYMENT.md#identity-and-growth-path), retention, least privilege, ingress, backup protection and incident notification before processing real records. Security scanning reduces risk and cannot certify confidentiality.
