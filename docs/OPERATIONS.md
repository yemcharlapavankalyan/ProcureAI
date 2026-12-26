# Backend operations

These procedures target an operator with authorized access to one environment. Never mix judge, development and customer databases, passwords or dump destinations. All rehearsal records must be synthetic. [Deployment](DEPLOYMENT.md) lists prerequisites for external access.

## Start and check

For host development follow the [README](../README.md). For an isolated, persistent local runtime use Docker with a current Compose v2 supporting `--wait` and `!override`. From the repository root, inject a dedicated `RUNTIME_DB_PASSWORD` into the process from a private secret store. Preserve it across restarts. Changing the environment alone does not rotate an initialized database. Avoid shell tracing, rendered Compose output and environment dumps.

```sh
umask 077
: "${RUNTIME_DB_PASSWORD:?set via a private secret store}"
runtime_compose() {
  docker compose --env-file /dev/null -f compose.runtime.yaml "$@"
}
runtime_compose up --build -d --wait --wait-timeout 120
runtime_compose ps -a
curl --fail --silent http://127.0.0.1:8000/health/live
curl --fail --silent http://127.0.0.1:8000/health/ready
```

Use `BACKEND_PORT` for a different loopback port. Expect live and ready. Check the migration exit code, database connectivity, revision, secrets and pool pressure on failure. Readiness checks exact migration heads. Production hides interactive API docs. `runtime_compose down` stops the project and retains its named database volume. Never add a volume deletion flag to this command.

## Migrate, back up and restore

1. Confirm target project, database, image revision, backup location and restore access. Stop incoming writes, finish in-flight operations and record outstanding document and speech claims. Make a protected snapshot. Treat backups as sensitive because they include commercial data, credential digests, transcripts, private PDFs and speech.
2. The runtime starts one Alembic job after PostgreSQL health and before API start. With a managed database use a single release job from the same image, `alembic current`, `alembic upgrade head`, `alembic check` and `alembic current`. Run from the backend directory. Do not race replicas. The readiness migration `c78d8f7fcaf8` follows `3dfd6f754045`. Previously active users receive a seven-day expiry from migration and begin the idle window. Communicate the recovery procedure before rollout.
3. Verify readiness, a scoped read, authorization denial and reconciliation. Reopen only after checks pass. For each release record the database head and immutable image digest together.

For a logical rehearsal, set `BACKUP_DIR` to a new private directory on encrypted storage outside Git. Use the runtime function above. This example creates a second database on the local server. Use a separate isolated server and roles for a production drill. Stop on any error.

```sh
set -e
umask 077
: "${BACKUP_DIR:?supply a private encrypted directory}"
dump_path="$BACKUP_DIR/procureai-$(date -u +%Y%m%dT%H%M%SZ).dump"
runtime_compose exec -T db pg_dump -U procureai -d procureai -Fc > "$dump_path"
runtime_compose exec -T db pg_restore --list < "$dump_path" > /dev/null
runtime_compose exec -T db createdb -U procureai restore_check
runtime_compose exec -T db pg_restore --single-transaction --exit-on-error --no-owner -U procureai -d restore_check < "$dump_path"
runtime_compose exec -T db psql -X -U procureai -d restore_check -c 'SELECT version_num FROM alembic_version'
```

Compare row counts, sequence values and reconciliation with the captured source. Verify old credentials cannot be reused before cutting over. A restore may resurrect sessions, reset quota counters or lose recent revocations and purchase events. Keep providers off, reconcile intervening decisions and rotate credentials. Do not replay supplier operations. Require separate approval for a production cutover or deletion. Define backup frequency, retention, off-site encryption, point-in-time recovery and acceptable data loss and downtime before onboarding. The automated [verification script](../backend/scripts/verify_backend.py) exercises dump/restore against synthetic data only.

## Credentials

- A trusted operator creates the first owner offline. From backend run `uv run --locked python -m procureai.access "Organization name" "Owner name"` with the intended database configured. The command prints a path only. Transfer its mode 0600 file under the ignored secrets directory directly to a password manager and remove the local copy after validation. A container uses ephemeral `/app/secrets`. With `runtime_compose exec -T api python -m procureai.access ...`, copy the indicated file only via private redirection to a new 0600 file, never to the terminal. Restrict Docker operator access.
- Check `GET /api/v1/session` for expiry and idle policy. Default `CREDENTIAL_HOURS=168` (1–720), `IDLE_MINUTES=720` (1–43,200). Last activity updates at bounded intervals up to a minute, so a session can end slightly sooner than expected. POST `session/rotate` while valid and store the replacement once. The old token fails on every device. Verify with `me`. Do not automatically retry after an ambiguous rotation.
- POST `session/revoke` disables the calling member, including an owner. Owners can DELETE `members/{id}` for non-owners. Revoke compromised or lost member access before issuing another membership with a distinct name. Disabled names remain reserved. New memberships cannot read earlier private conversations. There is no self-service reset.
- For a lost, expired or revoked owner, independently verify the requester's identity and authority, record a recovery ticket and have an authorized database operator run the same provisioning command with `--recover-owner` and the exact existing names. This rotates and reactivates only that non-demo owner. Confirm `owner.recovered` in the audit, invalidate copies and review recent actions. Recovery depends on trusted host access. No online account discovery route exists.
- For a database or provider credential incident, disable affected access at the source, rotate via the authorized secret store, restart all instances, verify health and review usage. Do not place keys in arguments, chat, tickets or source control.

## Capacity, provider use and outages

Use the same validated `LIMITS` JSON policy and PostgreSQL database on every replica. Partial overrides retain other defaults. For example `{"provider_per_day":30,"concurrent":4}`. Restart all instances after changes. Runtime Compose maps `RUNTIME_LIMITS`. Minute and UTC-day windows are fixed. A boundary can admit a burst across consecutive windows.

| Scope | Defaults |
| --- | --- |
| Direct peer, per minute | auth_per_minute 600, failures_per_minute 30 |
| Organization | requests_per_minute 300, concurrent 10 |
| Organization, per minute | agent 30, optimize 20, upload 15, extract 10, transcribe 10, synthesize 10, translate 20. Add `_per_minute` to these names. |
| Organization, UTC day | provider_per_day 200, documents_per_day 10, audio_seconds_per_day 600, upload_bytes_per_day 25,000,000 |
| All organizations, UTC day | global_provider_per_day 1,000 |

- Read owner-only `GET /api/v1/usage`. The daily report omits the shared ceiling. It includes recorded resource requests, uploaded_bytes, provider_attempts and per-adapter attempts, documents submitted, reported_tokens where returned, audio_reserved_ms and synthesized_ms. Attempts include retries and document status/result calls. Recognition reserves measured input duration. Synthesis initially reserves 30 seconds per attempt, then reduces a valid result to its measured duration. Failures can retain reservations. These figures do not establish billing or credits. Compare separately with authorized account records. Standalone evaluation CLIs have no organization meter.
- Set `PROVIDERS_DISABLED=true` (`RUNTIME_PROVIDERS_DISABLED=true` in Compose) or `DISABLED_PROVIDERS` to a JSON list of adapter identifiers from [settings](../backend/procureai/config.py). Restart all replicas. Stop egress or revoke the key directly for immediate containment. A restart cannot recall an already submitted call. Default runtime switches are off for agent and extraction, with the emergency stop on. Host development also requires explicit feature enablement. Never enable for judges.
- Respect 429 Retry-After and 503 PROVIDER_DISABLED. Use manual quote review, inventory, deterministic plans, owner decisions and plain text where available. Chat and language adapters have a 20-second default HTTP timeout with one configured retry, maximum two retries. This is a per-operation network timeout, not a workflow deadline. Document requests use that timeout without automatic resubmission. Check failure rate and independent counters before selectively restoring traffic with permission.
- Each worker can use up to POSTGRES_POOL_SIZE + 2 business connections (default 8 + 2, runtime 6 + 2) and 3 + 2 control connections. Leave room for migrations, operators and monitoring. Pool wait and connect timeouts are three seconds and SQL statement timeout is five seconds. Investigate repeated 503s before scaling workers. Never trust arbitrary forwarded client addresses. When a proxy is the direct peer, one source can exhaust the shared failure allowance for other users. Configure an authenticated edge with independent request size, rate, timeout and IP controls before public exposure.

## Recover work and investigate

| Signal | Action |
| --- | --- |
| Document pending or failed | GET the document. Only the owner can deliberately poll a pending job with POST extract. For failed, verify the source and manually review the complete quote. When processing is stuck after a crash, preserve the claim and investigate provider acceptance before any reviewed intervention. Never automatically repeat a submission. |
| Interrupted conversation | Check history, active_run, run and tool status. If the latest matching run failed or has not advanced for five minutes, retry its original payload and key, at most twice. A missing recording needs a new explicit turn. Check saved proposals before any new command. For a stuck speech claim, keep text and investigate the request before attempting another synthesis. |
| Inventory discrepancy | Owner calls GET `/api/v1/reconciliation`. Capture the count and first 100 mismatches. Pause affected writes. Compare movement deltas, external incoming, order lines, receipts, cancellations and quote pack allocations with the warehouse. Keep the audit intact. Seek approval for corrective entries, then rerun. |
| Suspected incident | Isolate affected access, stop risky writes and preserve restricted evidence. Correlate UTC time, server request ID, route, status and elapsed_ms with owner audit, procurement correlation, run and deployment version. Record scope and timeline. Never collect raw bearer headers, prompts, documents or audio in incident logs. Escalate unresolved discrepancies and follow the approved notification process. |
| Bad release | Drain traffic, stop writers and select the last verified image and compatible schema. Rehearse against a clone. If incompatible, prefer a reviewed forward repair or an approved restore. Downgrading this migration drops session and usage controls. Never downgrade live data blindly. Recheck migrations, health, permissions, quotas and reconciliation before reopening. |

## Synthetic judge sessions and reset

From backend run `uv run --locked python scripts/judges.py --sessions 2 --minutes 45 --port 8081`. Use `--verify` for an automated rehearsal and immediate teardown. The launcher creates a uniquely named Docker project, private database on tmpfs and 1–10 isolated organizations. It prints the project and private directory only. Give each authorized judge access to one short-lived credential via a private channel. Keep the launcher running. It binds only loopback and does not provide an internet endpoint.

1. With that credential GET `/api/v1/demo/guide` and `me`. Read synthetic inventory, week of sales, supplier comparisons and both PDFs using the guide's filenames under `/api/v1/demo/samples/`.
2. Start a conversation and send a guide message verbatim. The first five cover English, Telugu, Hindi, Tamil and Kannada planning. Deterministic offline fixtures stand in for provider interpretation. Inspect the proposal for 292,375 paise, compare the guide's exact and tighter budgets using direct requests, and simulate a change.
3. Submit the current version. Reject with the guide's review_text or approve with an empty object. Execute separately as the synthetic owner, then inspect the internal order and receive or cancel it. Check reconciliation. No payment or transmission exists. Use only synthetic inputs.
4. No uploads, new members, rotation, live speech or free-form agent prompts are allowed. The organization caps requests at 90/minute, agent turns at 8/minute, optimization at 5/minute and concurrent requests at 3. Tokens and organizations expire after 5–120 minutes. The launcher removes the containers and private directory on normal timeout or Ctrl-C. Stop and relaunch for a clean reset.
5. After a host failure or forced termination, identify the exact printed `procureai-judges-…` project with `docker compose ls -a`. Verify its containers and temporary folder before cleanup. Supply a disposable `RUNTIME_DB_PASSWORD` for Compose interpolation and run `docker compose --env-file /dev/null -p "$JUDGE_PROJECT" -f compose.runtime.yaml -f compose.judges.yaml down --volumes` only for that disposable project. Delete its residual private files. Confirm no containers or endpoints remain. Never target the runtime or development project.
