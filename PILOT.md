# Company Brain pilot and recovery guide

## Current decision

**Hold the pilot until the isolated staging and restore drill passes.** This is a single-host synthetic exercise. The only operator privileges are host access. The operator signs in to the application as a manager. Real customer and employee data, external embeddings, notifications, ticket edits and payments are outside this trial. Enabling business integrations requires separate explicit approval and a new review. The HR exercise uses fictional TM-HR-001. One manager submits the policy and another approves it for training. Actual HR use requires an organization-approved source and independent verification of every rule.

## Start an isolated trial

Use Docker Compose v2 with Linux containers. From a clean checkout on a trusted host use a separate project and fresh credentials. Keep both passwords in a private password manager for recovery. Use URL-safe random strings. In PowerShell set the following session values before starting. Do not commit credentials, capture terminal transcripts or share raw Compose configuration.

```powershell
$env:COMPOSE_PROJECT_NAME = "brain-pilot"
$env:APP_ENV = "staging"
$env:BRAIN_RELEASE = git rev-parse --short HEAD
$env:POSTGRES_PASSWORD = python -c "import secrets; print(secrets.token_hex(24))"
$env:NEO4J_PASSWORD = python -c "import secrets; print(secrets.token_hex(24))"
docker compose up -d --build --wait --wait-timeout 300
Invoke-RestMethod http://127.0.0.1:8080/ready
docker compose exec -T web python -m app.pilot
```

Generate passwords only once. Reuse the same project, database credentials and immutable image tag on restart. The web service migrates PostgreSQL, imports the four documents and initializes the sample graph. SQLite and compiled Markdown have their own volumes. Open [Company Brain](http://127.0.0.1:8080) from the host. Ports bind to loopback only. Do not expose this stack to the internet.

Provisioning refuses an occupied ledger. It writes five keys inside the container to `/tmp/pilot-keys.json` with owner-only permissions. On a private console use `docker compose exec web cat /tmp/pilot-keys.json`, distribute each key privately, then run `docker compose exec web rm /tmp/pilot-keys.json` before replacing the container. Use `docker compose exec web python -m app.core.identity revoke NAME` to revoke a key. Reissue with `issue NAME ROLE` to rotate it. Keys have no automatic expiry. Revoke all trial accounts when the trial closes.

## Daily checks and stop conditions

- **Operator** checks `/health` for the API process, `/ready` for migrated PostgreSQL, Neo4j connectivity and writable review storage, then **System status** for warnings. A readiness failure returns 503. Optional Gemini availability never blocks readiness. The page polls every minute while open. There are no external notifications. If review storage is offline, login may also be unavailable. Inspect readiness and container health from the host.
- **requester-one** and **requester-two** check the sample refund decisions and published knowledge. Use separate orders for independent sandbox runs. **reviewer-one** handles pending approvals before the 24-hour expiry. **reviewer-two** checks uncertain receipts and reviews proposed procedure changes. The reviewer must differ from the owner or author.
- **Operator** investigates files that failed the last import, missing imports, approvals waiting at least 12 hours, failed steps and unresolved outcomes. Correct sample files and rebuild for import problems. Use the recorded receipts before retrying. Reconcile uncertain steps in Reviews. At the end of each day, verify the backup and record outstanding issues without customer details.
- **Stop immediately** for unauthorized access, sensitive output, duplicate refunds, missing audit events or unexplained state changes. Stop the web container first with `docker compose stop web`. Preserve the volumes and restrict host access. For read access after containment, set `$env:WORKFLOWS_ENABLED = "false"` and run `docker compose up -d --no-build --force-recreate --no-deps web`. Check that System status reports **Paused**. The gate rejects planning, approval decisions, compilation, simulation and publication with 503. Search and review reads remain available. Automatic expiry, startup migrations and host administration are independent of the gate.
- **Resume** only after the operator and both reviewers verify the fix, audit history and recovery checks. Set the switch to `"true"` and recreate web. Never resume a compromised installation before rotating affected keys. Stop normally with `docker compose down`. Keep volumes.

## Data rules for the trial

Keep only synthetic fixtures in the checkout. Publish only the four approved document families. Do not send raw tickets, emails, employee records or credentials to embedding providers. Compose sets external processing off and supplies no provider key. Outside Compose, an approved exercise requires both `ALLOW_EXTERNAL_EMBEDDINGS=true` and a backend-only Gemini key. Semantic queries themselves leave the host. Use synthetic queries only.

API event logs use route templates, status codes and timing. Do not log request bodies, authorization headers, identities, query strings or error details. Only the operator can access host logs and backups. The web container uses size-based rotation. The operator must remove exported logs and rotate containers at or before 30 days. This is a manual maximum age. Protect backups with encrypted operator-controlled storage. Keep the ledger and its audit backups under restricted access pending a retention decision. Remove disposable trial copies and keys at closure after preserving required evidence. Do not edit immutable history to remove a secret. Isolate affected copies and rotate the secret immediately.

## Recovery and release verification

On a disposable Linux Docker host run `bash scripts/stage.sh` from the repository root. GitHub Actions runs the same drill after the existing tests. It uses fresh Compose projects and random passwords, tests authenticated reads and synthetic records, runs the keyword benchmark, deploys a deliberately failing image, then switches back to the known working image. This tests rollback without a schema change.

For the backup drill, stop writers and both databases cleanly, archive the PostgreSQL, Neo4j, review and generated skill volumes, and restore into a separate project with the same database images and credentials. The script starts the restored API without ingestion or graph loading. It compares fingerprints of documents, chunks, migration state, ingestion records, graph nodes and edges, identities, proposals, decisions, simulation events, receipts and skill changes. The disposable projects and temporary archives are removed on exit. This drill does not keep a daily backup.

For a persistent pilot, follow the volume archive and restore commands in the script with the actual project prefix and an encrypted backup directory. Keep the previous application image, source revision and matching database image digests with each snapshot. Confirm all containers stopped cleanly before archiving. Never extract over the only copy. Test access, record counts and receipts on an isolated restore before routing users to it. For a compatible rollback set `BRAIN_RELEASE` to the prior tag and run `docker compose up -d --no-build --no-deps web`. If schema or source baselines changed, restore the matching full snapshot in isolation and reconcile newer events before reopening. Verify revocations again after any restore.

## Verification report

Local verification used a temporary PostgreSQL-compatible PGlite instance, pgvector, a separate SQLite ledger and synthetic data. The staged frontend and FastAPI served from one origin. Migrations and ingestion completed with four documents and zero import errors. The SQLite backup test compared records in a second database. The backend suite passed 129 tests with the live Neo4j check skipped. Both frontend tests, all five browser tests, lint and build passed.

`python -m app.benchmark` runs 40 keyword questions and 40 skill list reads through the app in process. The local result was 39/40 correct sources in the first three results (97.5%). The 95th percentile was 16.87 ms for search and 30.69 ms for the skills list. Targets are at least 36/40, below 2,000 ms and below 1,000 ms respectively. This measures sequential requests without internet latency. It does not measure semantic relevance or production load.

The offline estimate used approximately 1,078 tokens for published chunks plus questions at four characters per token. The illustrative `USD_PER_MILLION=1` assumption gives $0.001078. Replace it with an approved rate for budgeting. No provider was called. Docker startup, real graph connectivity, image rollback and cross-volume restore still need a successful staging run.
