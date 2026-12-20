# Company Brain

## Run the packaged demo

From a fresh local checkout with Docker Compose, run `docker compose up --build` and open [Company Brain](http://127.0.0.1:8080). In another terminal use `docker compose exec web python -m app.core.identity issue demo manager` to create a local sign-in key. Keep the printed key private. For the five-person staging setup, use the [pilot guide](PILOT.md) instead of creating a demo key. The packaged app runs on one origin and external AI processing is disabled.

See [the readiness report and recovery drill](PILOT.md#verification-report) for measured results and remaining deployment checks.


Browse company procedures, compile them to Markdown and review proposed plans. The React workspace uses a FastAPI backend. The TechMart refund demo evaluates sample orders separately. Neither planner performs business actions.

See the [project explanation](projectexplanation.md), [contributor guide](AGENT.md) and [roadmap](tasks.md).

## Run locally

Use Python 3.13 and Node.js 24 with npm. The following PowerShell commands start in the repository root. The planner and reviews use an automatically created local SQLite file. PostgreSQL, Neo4j and Gemini are optional for these features.

```powershell
Set-Location backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
# Run once per local test identity. Save each printed key privately.
python -m app.core.identity issue alex requester
python -m app.core.identity issue sam manager
python -m uvicorn app.main:app --reload
```

In another terminal, install frontend packages and start Vite.

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open [the workspace](http://localhost:5173) or [API docs](http://127.0.0.1:8000/docs). Set `VITE_API_BASE_URL` in `frontend/.env.local` to change the API address. Keep secrets out of frontend variables.

## Sign in and review a plan

Use the requester key in the workspace, or choose **Authorize** in Swagger. The browser holds the key in memory. Reloading or signing out clears it. Use separate keys for each person and agent. From the activated backend terminal, `python -m app.core.identity issue <name> <role>` creates or rotates a key. Reissuing a name immediately replaces its old key and role. Use `python -m app.core.identity revoke <name>` to disable access. Only trusted local administrators should have terminal and database access.

| Role | Access |
| --- | --- |
| viewer | Browse skills and published knowledge |
| requester | Viewer access plus planning and personal history |
| agent | Same API permissions as requester, with a distinct agent identity |
| manager | Planning, compilation, all histories and decisions on other actors' requests |

1. Select **Agent planner**, **Process Customer Refund**, then the laptop demo. Check the policy. The proposal enters the local pending queue automatically.
2. Sign out and sign in with the manager key. Open **Reviews**, select the pending order, check the amount and evidence, then confirm **Approve**, **Reject** or **Expire**.
3. Sign back in as the requester to inspect the decision and step history. Approval records a review only. No money moves.

All `/api/*` routes require `Authorization: Bearer <key>`. Use `GET /api/me` to verify identity. Use `GET /api/plans?pending=true` for the queue or omit the filter for history. Pass the returned `next` cursor as `before` for older entries. Use `GET /api/plans/{plan_id}` to inspect the original snapshot, current steps and audit events. Managers can send `{"action":"approve"}`, `{"action":"reject"}` or `{"action":"expire"}` to `POST /api/plans/{plan_id}/decision`. Duplicate or stale decisions return 409.

Pending and approved requests expire 24 hours after creation. Reading or deciding a plan rechecks the time, order, customer, skill and policy evidence. Changes invalidate the review. A new refund plan from the same identity for the same order supersedes its previous active review. Demo and current-date reviews are separate.

The default file `.company-brain/reviews.sqlite3` contains hashed keys, immutable proposals and append-only review events. Set `REVIEW_DB` to an absolute path to override it. Treat the file as private. Snapshots include refund reasons and identifiers. Audit events contain only state, timestamp and actor metadata. Database triggers protect application records against updates and deletes. This single-host prototype assumes trusted filesystem administrators and synthetic data.

## Verify changes

- In the activated backend terminal run `python -m pytest -q`. The database tests skip by default. Run `python -m app.services.refund_workflow` to see a sample plan pause for approval.
- From `frontend/` run `npm run lint`, `npm test` and `npm run build`.
- In the planner, leave tools blank to model an empty tool list. Select **Skip tool checks** to preview without checking availability.

## Optional knowledge services

Copy `.env.example` to `.env` at the root if you need to override local defaults. The sample credentials match the local Docker Compose services. Keep the file private. Run `docker compose up -d postgres neo4j` at the root and wait for PostgreSQL and Neo4j to become ready.

From the activated backend terminal run the following commands as needed.

```powershell
python -m alembic upgrade head
python -m alembic check
python -m app.ingestion.run_ingestion
python -m app.graph.neo4j_schema
python -m app.graph.load_techmart_graph
```

The baseline migration needs permission to enable pgvector. It creates missing tables and indexes and retains existing `init_db` data. Back up existing databases first. Check for schema drift with `alembic check`. The baseline blocks destructive downgrades.

For migration tests use a disposable PostgreSQL database with pgvector available. Set the backend's `POSTGRES_*` variables to target it, then run the following from `backend/`.

```powershell
$env:RUN_DB_TESTS = "1"
python -m pytest tests/test_migrations.py -q
Remove-Item Env:RUN_DB_TESTS
```

Only configure `ALLOW_EXTERNAL_EMBEDDINGS=true` and `GEMINI_API_KEY` for approved data. Running `python -m app.retrieval.index_embeddings` sends document chunks to Gemini. Running `python -m app.retrieval.semantic_search` sends a query. Both can incur charges.

## Knowledge workspace

Run migrations and ingestion using the commands above, including on previously initialized databases. Re-run the graph loader after upgrading to add links between the policy and its procedure. Restart FastAPI with the development dependencies installed.

- **Keyword** searches local published text. Try `Who approves an INR 75,000 refund?` and open the source for TM-REFUND-001 v2.1. The manager approval clause applies above INR 50,000.
- **Semantic** requires an indexed collection and a Gemini key. It sends the query to Gemini and returns cosine distances. Smaller distances indicate closer matches.
- **Order relationships** requires Neo4j. Try `ORD-18291` to navigate from the customer ID to the policy and procedure.

The authenticated workspace publishes four allowlisted Markdown families in `data/documents/` with matching policy or SOP IDs. Other files are retained privately in the ingestion database. Use synthetic records only. All authenticated roles can read these published sources.

The API provides `GET /api/knowledge/documents`, `GET /api/knowledge/documents/{id}`, `POST /api/knowledge/search` and `GET /api/knowledge/orders/{order_id}`. Search accepts a query up to 500 characters, a mode of `keyword` or `semantic`, and an optional limit from 1 to 20. Results include a filename, document identifier, version, revision, chunk identifier and content. Keyword distance is null.

Each import records processing counts and failed filenames in `ingestion_runs`. Repeated content is skipped for the same source. Changed documents receive a new revision. Older published versions cannot replace a newer active version. Re-run indexing after changes.

For integration tests point the backend at **disposable** PostgreSQL and Neo4j instances. The graph test writes sample records twice to exercise repeated loading. Database tests mock embeddings and require no Gemini credentials.

```powershell
$env:RUN_DB_TESTS = "1"
$env:RUN_GRAPH_TESTS = "1"
python -m pytest tests/test_knowledge.py -q
Remove-Item Env:RUN_DB_TESTS, Env:RUN_GRAPH_TESTS
```

## Try a policy decision

Open **Agent planner**, select **Process Customer Refund**, and keep **Check records and policy** selected. The default clock uses the server date. The following demo choices use 20 September 2026, because the sample deliveries are historical.

| Sample order | Expected result | Explanation |
| --- | --- | --- |
| Camera, ORD-18292 | Eligible | INR 42,000 meets the automatic threshold |
| Laptop, ORD-18291 | Pending approval | INR 75,000 requires the Customer Operations Manager |
| Tablet, ORD-18295 | Rejected | The item is non-returnable |

The following body can be submitted to `POST /api/plans/refund` in Swagger.

```json
{
  "customer_id": "CUST-1001",
  "order_id": "ORD-18291",
  "refund_amount": "75000.00",
  "refund_reason": "Product defect",
  "demo": true
}
```

The API checks the local JSON records, active skill, approved policy digest and server capabilities. Requests above the recorded total are rejected. Partial refunds stop for manual review. Missing or conflicting evidence blocks a decision. The planner queues requests locally without contacting external services or issuing payments. Generic preview at `POST /api/plans` checks input presence and simulated tool lists only.

For browser tests, activate the Python 3.13 backend environment and run these commands from `frontend/` after `npm ci`.

```powershell
npx playwright install chromium --only-shell
npm run test:e2e
```

The tests use a temporary FastAPI server on port 8018. They require no Neo4j, PostgreSQL or model credentials.

## Try the refund sandbox

Use the laptop demo above with separate requester and manager accounts. Use a fresh temporary `REVIEW_DB` for repeatable tests, with both test identities created in that database. Each order can have only one simulated receipt per tool in a ledger, even across versions and requesters.

1. As requester, open **Reviews → All plans → ORD-18291**. Choose **Check sandbox gate**. The history records a blocked attempt with zero receipts.
2. As a different manager, approve the pending plan. Approval alone starts nothing.
3. Return as the owner and select **Simulate refund**. Select **Fail before saving** for the ticket update, then repeat that scenario on retry. Inspect **Sandbox history**. Only the refund has a receipt.
4. Retry normally. For the notification choose **Lose response after saving**. As manager, open **All plans**, select the order and choose **Reconcile receipt**. The third receipt is confirmed without repeating the step. A timeout without a receipt instead permits an owner retry after reconciliation.

**Cancel run** stops between steps. Resume checks the current evidence and runs the next step. No external system changes. The API exposes the history at `GET /api/plans/{plan_id}/sandbox`. POST to the same path with the latest revision, for example `{"action":"advance","revision":0}`. Actions are `advance`, `cancel`, `resume` and `reconcile`. The optional scenario for advance or resume is `normal`, `fail`, `timeout` or `lost_response`. Reload after a revision conflict.

## Manager workflows

Open **Workflows** as a manager. All exercises use synthetic data. Approval here means the proposed route matches the policy. It never applies a discount, changes a ticket, edits an employee record or contacts another service.

| Exercise | Matching example | Rejected example |
| --- | --- | --- |
| Complaint on TKT-5003 | Medium → Tier 2 support | Medium → Tier 1 support |
| Discount of 15% | Sales Manager | Sales Representative |
| Onboarding | EMP-001, Customer Operations and a start date | EMP-001 and Sales |

Low severity routes to Tier 1 and high severity to the Customer Operations Manager. Discounts through 10% route to a Sales Representative, above 10% through 20% to a Sales Manager and above 20% to a Regional Sales Director. The proposed role is a scenario input. The server records the signed-in reviewer separately.

### Try TechMart onboarding

The fictional [TechMart onboarding policy](data/company/employee_onboarding_policy_v1.0.md) and [checklist](data/company/hr_demo_policy.json) start in draft. The review decision lives in the local ledger. No real accounts, access or messages are created.

1. As a manager, open **Workflows**, select **Onboarding**, read **TM-HR-001 v1.0** and click **Submit HR policy for review**.
2. Sign in as a different manager and return to **Workflows → Onboarding**. Open **Read policy and review history**. Choose **Approve for demo** or **Reject policy**. Rejection permits resubmission. Only demo approval unlocks the checklist.
3. Use **EMP-001**, **Customer Operations** and **2027-01-15**. Choose **Create sample tasks**. Expect eight tasks, ending with onboarding confirmation. Repeat the request to see the same receipt. An earlier date than 2026-01-01 or an incorrect department blocks creation.

A private checklist takes precedence if configured. The training decision cannot approve a private document. The standard Docker image includes the fictional files only.

Under **Suggested changes**, choose a support finding to fill the manual step field, or select a procedure directly. Add a step or constraint and submit for review. Sign in as a different manager, select the same procedure, inspect the before and after values, then publish or reject. Retirement and rollback use the same review process. Retired procedures remain in Workflows for restoration. Published changes apply to the local library, planner and subsequent compilation. They do not rewrite YAML, change tool permissions or turn prose into executable checks.

### Private onboarding checklist

The backend can apply a reviewed checklist to synthetic employee records. Keep the original HR document and checklist outside the checkout. Only use task labels cleared for display to all managers and storage in the review ledger and backups. No employee record changes or notifications are enabled.

The following example is **test data only**. Its draft status deliberately blocks use.

```json
{
  "id": "EXAMPLE-ONLY",
  "version": "1.0",
  "approval_reference": "REPLACE-WITH-VERIFIED-REFERENCE",
  "status": "draft",
  "role": "manager",
  "effective_from": "2027-01-01",
  "effective_until": "2027-12-31",
  "departments": ["Customer Operations"],
  "tasks": ["Schedule sample orientation"]
}
```

1. Have the policy owner review the checklist against the approved document. Verify the ID, version, approval reference, departments, inclusive start-date range and ordered tasks. Omit `effective_until` for open-ended coverage. If additional conditions apply, extend the evaluator and tests before using it. A file hash checks integrity only. Approval must be verified separately.
2. After approval, use the reviewed JSON with status `approved`. Set `HR_POLICY_FILE` to its absolute path and `HR_POLICY_SHA256` to the lowercase SHA-256 of its exact bytes from that review. In PowerShell, `(Get-FileHash -LiteralPath $env:HR_POLICY_FILE -Algorithm SHA256).Hash.ToLowerInvariant()` shows the digest. Never automatically refresh the pin when the file changes.
3. Restart the local backend. For Docker use `docker compose -f docker-compose.yml -f compose.hr.yaml up -d --build` with both variables set and the file readable by the container user. Keep both files specified for subsequent Compose operations. Standard Compose and CI use the synthetic fixture.
4. In **Workflows → Onboarding**, verify the displayed version and resulting tasks against the original, then test excluded departments and dates. A missing or mismatched configured source blocks onboarding. Removing both settings restores demo mode. Repeating a sample employee and start date within the same checklist revision reuses its receipt.
