# Company Brain development roadmap

**75 of 77 checklist items implemented (97%).** 2 remain across the proposed roadmap. Each item counts once regardless of effort. This percentage measures checklist coverage only.

Company Brain currently lets a reviewer inspect skills, generate plans and compile instructions. The web planner supports generic previews and data-backed TechMart refund checks. Signed-in reviewers can inspect plan history and managers can decide other actors’ requests. Owners can simulate refunds, ticket updates and notifications in Reviews. Managers can review skill versions, inspect support findings and simulate onboarding, escalation and discount decisions. No live business actions run. The Knowledge page searches published sources and looks up order relationships through the API.

**Next milestone — verify the Phase 12 Docker staging and recovery drill.** Phase 11 covers the fictional TechMart demonstration only.

## Progress

| Phase | Scope | Done | Status |
| ---: | --- | ---: | --- |
| 1 | Local development and sample data | 7/7 | Implemented |
| 2 | Knowledge storage and retrieval | 7/7 | Implemented |
| 3 | Skills and generic planning | 7/7 | Implemented |
| 4 | TechMart refund planning | 6/6 | Implemented |
| 5 | React workspace | 5/5 | Implemented |
| 6 | Fix existing gaps and verify the baseline | 10/10 | Implemented |
| 7 | Connect the knowledge workspace | 6/6 | Implemented |
| 8 | Connect policy decisions to the planner | 6/6 | Implemented |
| 9 | Identity, approvals and audit history | 5/5 | Implemented |
| 10 | Controlled execution in a sandbox | 5/5 | Implemented |
| 11 | Additional workflows and skill maintenance | 6/6 | Demo implemented |
| 12 | Deployment and operations | 5/7 | Docker verification pending |

Checked items reflect code, tests or documentation present in the repository. Runtime verification remains open where listed. Future phases are proposed priorities. Use synthetic data until access controls are in place.

## Phase 1 — Local development and sample data

- [x] Configure FastAPI, local CORS, `/` and `/health` in `backend/app/main.py`.
- [x] Set up Compose volumes and services for PostgreSQL with pgvector and Neo4j.
- [x] Load root `.env` settings and configure SQLAlchemy sessions and the Neo4j driver.
- [x] Generate TechMart customers, employees, orders, tickets, emails, Slack messages and process events.
- [x] Include refund, escalation and discount policies plus the refund processing SOP in `data/documents/`.
- [x] Provide `run.ps1` to start local services, attempt graph loading and open the development UI.
- [x] Document project structure, setup and planning boundaries in [AGENT.md](AGENT.md).

## Phase 2 — Knowledge storage and retrieval

- [x] Define SQLAlchemy models for documents, chunks, entities, policies, rules, skills, steps, executions and audit logs.
- [x] Provide `app.core.init_db` to create missing tables in a prepared database.
- [x] Parse TXT, Markdown, JSON and CSV files under `data/`.
- [x] Skip previously ingested content by hash and save overlapping chunks with document references.
- [x] Batch missing embeddings with Gemini and store 1,536-dimensional vectors in pgvector.
- [x] Rank chunks by cosine distance for a query in `app.retrieval.semantic_search`.
- [x] Define Neo4j uniqueness constraints and load TechMart records, refund policies, processes, skills and tools.

## Phase 3 — Skills and generic planning

- [x] Define `process_refund` and `employee_onboarding` in `skills/*.yaml`.
- [x] Validate skill IDs, required metadata, step fields and unique ascending step order.
- [x] Discover YAML definitions and expose list and detail routes under `/api/skills`.
- [x] Implement `POST /api/plans` with missing input and optional tool checks.
- [x] Return ordered steps, constraints, risk and `execution_started: false` for review.
- [x] Compile a definition through `POST /api/skills/{skill_id}/compile` into a deterministic, hyphenated `SKILL.md` directory.
- [x] Add pytest coverage for the contract, registry, generic planner, compiler and API.

## Phase 4 — TechMart refund planning

- [x] Validate customers, order ownership, delivery, returnability and prior refunds against JSON records.
- [x] Enforce a delivery age of 0–30 days and reject nonpositive refund amounts.
- [x] Apply the manager approval rule above INR 50,000 in `policies/rule_engine.py`.
- [x] Check refund safety flags and pause the specialized plan before execution when approval is missing.
- [x] Build a plan from the recorded order amount in `services/refund_workflow.py`.
- [x] Add tests for the refund loader, data checks, rules and specialized planner.

## Phase 5 — React workspace

- [x] Build Overview, Knowledge, Skill library and Agent planner views in `frontend/src/App.jsx`.
- [x] Display backend status and allow users to refresh, search and inspect registered skills.
- [x] Collect inputs and tool names and display missing requirements and proposed steps.
- [x] Trigger compilation and display the API response.
- [x] Explain semantic retrieval and graph capabilities on the Knowledge page.

## Phase 6 — Fix existing gaps and verify the baseline

- [x] Return the actual compiler path in the API. Assert that `process_refund` resolves to `skills/generated/process-refund/SKILL.md` and the file exists.
- [x] Reject mismatches between filename and skill ID, and detect IDs that map to the same generated folder.
- [x] Reconcile `inputs` and `input_schema.required` for `refund_reason`. Test that the UI, API and compiler agree.
- [x] Distinguish unchecked tools from an empty tool list in the planner UI. Cover both cases in tests.
- [x] Add regression tests for day 30 versus 31, INR 50,000 versus 50,001, and a complete data-backed refund plan.
- [x] Isolate compiler test output in temporary directories and separate live Gemini checks from unit test discovery.
- [x] Populate `README.md` and `.env.example`, declare pytest as a development dependency and document supported Python and Node versions.
- [x] Declare frontend build dependencies in the frontend package, update lockfiles and stop tracking installed `node_modules/` files.
- [x] Add a migration that builds the schema with pgvector on an empty database and test upgrades for databases created by `init_db`. The initial Alembic revision is empty.
- [x] Run backend tests, frontend lint and build on a clean checkout in CI. Confirm testing leaves tracked files unchanged.

Local verification passed on a clean copy with Python 3.13 and Node 24. All 63 backend tests passed, including empty and legacy migrations using PGlite with pgvector. Alembic found no schema drift. Frontend lint, the planner test and the production build passed. The [hosted CI run for d23df3f](https://github.com/ganeshd1609/company-brain/actions/runs/50166825712) passed on PostgreSQL 16 with pgvector, including both migration paths and the clean checkout check.

## Phase 7 — Connect the knowledge workspace

- [x] Track ingestion runs, document versions and failures. Exclude superseded content from active search.
- [x] Add permission-filtered document listing and semantic search endpoints with source, version, chunk ID and distance.
- [x] Expose bounded graph lookups for an order, its customer, applicable policy and related procedure.
- [x] Replace the static Knowledge overview with live search, source previews and relationship navigation.
- [x] Test ingestion, re-indexing and graph loading against disposable databases with mocked embeddings.
- [x] Verify that a query about an INR 75,000 refund returns policy TM-REFUND-001 v2.1 and the correct approval clause.

Local checks used PGlite with pgvector, real sample files and mocked Gemini vectors. Keyword retrieval independently returned the refund approval clause. The live integration test passed on a fresh local Neo4j 5.26.24 instance after loading the TechMart graph twice. Run the opt-in graph test against a disposable instance as described in [README.md](README.md).

## Phase 8 — Connect policy decisions to the planner

- [x] Expose the data-backed refund workflow through FastAPI while retaining generic previews for other skills.
- [x] Validate typed inputs and compare the requested amount with the recorded order amount. Define how partial refunds should be handled.
- [x] Attach the rule decision, reasons, evidence references and policy version to each refund plan. Block conflicting or missing evidence.
- [x] Show eligibility, approval requirements and the stopping point in the UI. Distinguish generic review from a verified policy decision.
- [x] Use a server-side tool registry for capability checks and prevent draft skills from entering execution.
- [x] Test eligible, rejected and pending-approval cases from the browser through the API using fixed TechMart fixtures.

Local verification covered the refund API and three [Chromium scenarios](frontend/e2e/refunds.spec.js) using the built React app and FastAPI. The camera was eligible, the tablet was rejected and the laptop required manager approval. See [the demo instructions](README.md#try-a-policy-decision).

## Phase 9 — Identity, approvals and audit history

- [x] Authenticate users and agents. Enforce access to documents, plans, compilation and approvals on the server.
- [x] Persist versioned plans, step states, actor identity and policy evidence. Record each transition in an append-only audit history.
- [x] Build a manager review queue with approve, reject and expiry actions. Verify the approver role and prevent self-approval.
- [x] Bind approvals to the exact customer, order, amount, skill and policy version. Invalidate approvals when those facts change.
- [x] Test unauthorized reads, forged approvals, duplicate decisions and recovery after a restart. Redact sensitive fields from logs.

[Review tests](backend/tests/test_reviews.py) cover role enforcement, concurrent decisions, expiry, evidence changes, append-only history, redaction and a fresh API process reopening saved decisions. The [browser test](frontend/e2e/refunds.spec.js) signs in as a requester, switches to a different manager, and verifies the approval from the original requester account. See [local access setup](README.md#sign-in-and-review-a-plan).

## Phase 10 — Controlled execution in a sandbox

- [x] Implement a dry-run executor with explicit tool permissions and validated request and response schemas.
- [x] Recheck eligibility, approval and order state immediately before each consequential action.
- [x] Simulate refunds, ticket updates and notifications through test adapters. Prevent duplicate refunds on retries or concurrent requests.
- [x] Support timeouts, cancellation, safe resume and manual reconciliation when a tool outcome is uncertain.
- [x] Demonstrate a blocked refund, an approved simulated refund and a failed retry with a complete audit trail before considering live tools.

See the [sandbox walkthrough](README.md#try-the-refund-sandbox), [API tests](backend/tests/test_sandbox.py) and [browser scenarios](frontend/e2e/refunds.spec.js).

## Phase 11 — Additional workflows and skill maintenance

- [x] Add skill version history, review, publication, retirement and rollback with a preview of changed steps and constraints.
- [x] Test onboarding policy checks, restricted employee lookup and task creation with the synthetic demo policy.
- [x] Model complaint escalation and discount approval from the existing policy documents. Add approval and rejection examples for each.
- [x] Use support events and tickets to suggest procedure improvements. Require human review before publishing a revised skill.
- [x] Support a [private onboarding checklist](README.md#private-onboarding-checklist). Test approval metadata, digest checks, department and start-date restrictions, and revision-specific receipts with synthetic fixtures.
- [x] Add the [fictional TechMart HR policy](data/company/employee_onboarding_policy_v1.0.md), require independent demo review and verify all eight checklist tasks against the document.

**Before real HR use** obtain the organization-approved policy and verify the implemented rules and resulting tasks against the original document and approval reference. This requirement remains outside the demo milestone.

See the [workflow guide](README.md#manager-workflows), [policy and release tests](backend/tests/test_workflows.py) and [browser exercises](frontend/e2e/refunds.spec.js).

## Phase 12 — Deployment and operations

- [x] Define the Docker build and package the frontend. Verify the staged bundle, API, environment configuration, migrations and ingestion locally.
- [ ] Verify full startup and readiness in the Docker staging job with PostgreSQL and Neo4j.
- [x] Add dependency readiness checks, structured logs and manager alerts for failed ingestion, stalled approvals and tool failures.
- [x] Define retention, redaction and external embedding rules for company data. Test access boundaries and secret handling.
- [x] Measure local keyword search quality and latency, estimate embedding costs offline and test SQLite backup restoration.
- [ ] Verify image rollback and a full isolated restore of the review ledger, PostgreSQL and Neo4j on a Docker host.
- [x] Document a limited pilot, responsible reviewers, stop conditions and a disable switch. Require explicit approval before enabling any live business action.

See the [pilot report](PILOT.md#verification-report), [operations tests](backend/tests/test_operations.py), [benchmark](backend/app/benchmark.py) and [staging drill](scripts/stage.sh).

## Updating this tracker

Check an item when its stated outcome is implemented and verified. Link the relevant test or evidence for significant changes. Split partially completed work into separate items and update the phase counts and overall total. Keep setup instructions in [AGENT.md](AGENT.md).
