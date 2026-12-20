# Company Brain contributor guide

Company Brain turns company procedures into reusable skills that an AI agent can inspect and plan. A reviewer should be able to see what information is missing, which tools a procedure needs, and where policy requires approval. TechMart refunds exercise those controls. Employee onboarding demonstrates that the same skill format works across departments.

**Preserve the boundary between planning and acting.** Neither planner calls business tools. A successful plan does not authorize a payment, send a message, change an employee record, or prove an audit event was written. Compilation writes a local Markdown file.

## Identity and reviews

Use the key issuance commands in README from an activated backend environment. Keep keys out of commits, browser storage and logs. All `/api` routes require a bearer key. Requesters and agents can read their own plans. Managers can compile and review other actors' plans. Viewers can browse skills and published knowledge. Never accept a role, decision author or approval flag from a client.

The local review ledger lives under `.company-brain/` by default. Preserve original snapshots, append transitions in a transaction, and revalidate evidence before accepting or relying on any decision. Pending and approved requests expire after 24 hours. Neither a demo nor a recorded approval grants execution permission. Use temporary `REVIEW_DB` paths in tests and keep browser fixtures isolated from local identities.

## Trace a request

1. `frontend/src/App.jsx` loads the registry, shows skill details, collects inputs and comma-separated tools, and displays plans and compilation results.
2. `backend/app/main.py` mounts `backend/app/api/skills.py`. The root and `/health` endpoints report application status only. The skills API runs without PostgreSQL, Neo4j, or Gemini.
3. `GET /api/skills` discovers top-level `skills/*.yaml` through `skill_registry.py`. `GET /api/skills/{skill_id}` returns the validated definition. One invalid file can break discovery for the whole registry.
4. `POST /api/plans` calls `backend/app/skills/generic_planner.py`. It checks input presence and tool names. It does not verify business records, evaluate refund rules, enforce draft status, or grant approval.
5. `POST /api/skills/{skill_id}/compile` calls `skill_compiler.py` to render the definition independently of any plan.

### Generic planning contract

- The YAML `inputs` list determines required fields. Absent, null, empty, and whitespace-only values count as missing. Any `input_schema.required` must match this list, including `refund_reason` for refunds.
- Omitted or null `available_tools` skips tool checks. An empty list means no tools are available. The UI defaults to checking the list and sends null when the user chooses to skip. The response reports `tools_checked`.
- Status precedence is `blocked_missing_inputs`, then `blocked_missing_tools`, then `ready_for_review`. Preserve both missing lists, step order, and `execution_started: false`.

After authorizing in Swagger, submit this body to `POST /api/plans` through Swagger at `http://127.0.0.1:8000/docs`.

```json
{
  "skill_id": "employee_onboarding",
  "inputs": {"employee_id": "EMP-TEST", "start_date": "2026-11-01", "department": "Engineering"},
  "available_tools": []
}
```

Expect `blocked_missing_tools`. Remove the entire `available_tools` field to get `ready_for_review` with tool availability unchecked.

## Add or change a skill

- Edit `skills/<skill_id>.yaml`. Keep the filename stem and internal ID identical. Prefer lowercase snake_case like the existing examples. Avoid IDs that become identical after replacing underscores with hyphens.
- Follow `backend/app/skills/skill_contract.py`. Supply `skill_id`, `name`, a quoted string `version`, `description`, and nonempty `steps`. Each step needs a unique positive integer `order` in ascending sequence, a `name`, and an `action`. Include `tool_name` when a tool is needed.
- Use `skills/employee_onboarding.yaml` as the generic example. Keep domain rules out of the shared contract. For refunds, also satisfy the stricter `skill_loader.py` safety checks.
- Regenerate tracked outputs through the compile endpoint or from `backend/` with `python -c "from app.skills.skill_compiler import compile_skill; print(compile_skill('process_refund'))"`. Review the diff. Keep rendering deterministic and writes inside `skills/generated/`.
- The API returns the actual repository-relative artifact path, e.g. `skills/generated/process-refund/SKILL.md`. The directory and frontmatter name use hyphens. Filename mismatches and normalized ID collisions fail validation.

## TechMart refund workflow

Run `python -m app.services.refund_workflow` from `backend/` for a fixed-date example. Selecting the refund skill defaults to the same data-backed workflow through `POST /api/plans/refund`. Generic preview remains available for all skills.

- `services/techmart_service.py` reads `data/company/` JSON. Check customer and order existence, ownership, prior refunds, delivery status, returnability, and a delivery age of 0 through 30 days inclusive. Pass a fixed `as_of_date` in tests.
- `services/refund_workflow.py` uses the order amount. `policies/rule_engine.py` rejects nonpositive amounts and failed eligibility checks. Eligible amounts **above INR 50,000** require Customer Operations Manager approval. Exactly INR 50,000 is within the automatic threshold.
- `skills/execution_planner.py` under `backend/app/` stops at `pending_approval` before the refund step when approval is outstanding. Even `ready_for_execution` is a proposal. Preserve the validation and approval order.
- When changing policy, compare `data/documents/refund_policy_v2.1.md`, `refund_processing_sop_v1.4.md`, the YAML, rule engine, graph loader, fixture generator, and tests. These copies are maintained separately. Test day 30/31, the exact threshold and just above it, wrong ownership, repeat refunds, and missing approval.

## Local setup and checks

Run in PowerShell from the repository root with Python 3.13 and Node.js 24.

```powershell
Set-Location backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
python -m uvicorn app.main:app --reload
```

Use the activated environment from `backend/` for all Python module commands. Tests write compiler artifacts to temporary directories. The optional `python -m app.retrieval.smoke_embeddings` calls Gemini and is outside test discovery. See README for opt-in migration checks.

In a second terminal from the root, use the frontend package for all JavaScript dependencies.

```powershell
Set-Location frontend
npm ci
npm run lint
npm test
npm run build
npm run dev
```

Open `http://localhost:5173`. The client defaults to `http://127.0.0.1:8000` and accepts `VITE_API_BASE_URL`. FastAPI allows localhost and 127.0.0.1 on port 5173. For API changes, check `backend/tests/test_skills_api.py` and the React caller together. Exercise skill selection, blocked and ready plans, and compilation.

### Refund API and browser tests

- Use `customer_id`, `order_id`, `refund_amount` (positive INR, up to two decimals), and a nonblank `refund_reason`. Only the optional boolean `demo` can change the evaluation clock, from today to 2026-09-20. Unknown fields and client-supplied approvals are rejected.
- The web endpoint reports `eligible`, `pending_approval`, `rejected`, or `blocked`. It stops before any action. Treat partial refunds as manual review and reject amounts above the recorded total.
- The capability registry in `app/tools/registry.py` covers read-only checks. Generic tool lists are hypothetical. Never trust client input to enable a capability or approve a plan.
- Review the pinned digest in `app/policies/refund_evidence.py` against policy text and rules before adopting an updated policy. Inconsistent evidence must block planning.
- Run `npm run test:e2e` from `frontend/` with the backend virtual environment active. Playwright starts the FastAPI test server and built React bundle on port 8018.

## Knowledge workspace

The Knowledge page uses `/api/knowledge` separately from both planners. Publish only approved synthetic content. The signed-in workspace restricts search and preview to active published policy and SOP families identified in `app/ingestion/service.py`. Keep the visibility predicate consistent across previews, listings, indexing and retrieval. Order lookups return identifiers and the policy version for sample orders only.

After schema changes, run migrations before ingesting data again. Run the opt-in tests in `tests/test_knowledge.py` against disposable services. See README for flags. Mock embeddings in automated checks and keep live Gemini calls opt-in.

## Optional knowledge services

Run `docker compose up -d postgres neo4j` at the root for PostgreSQL with pgvector and Neo4j. Root `run.ps1` assumes dependencies are installed, starts Docker, attempts graph loading, and launches both development servers. It does not initialize PostgreSQL or index documents.

- **Configuration.** See `.env.example` and `backend/app/core/config.py` for local defaults. Keep credentials out of source control and browser variables.
- **Documents.** From `backend/`, run `python -m alembic upgrade head` then `python -m app.ingestion.run_ingestion`. The baseline enables pgvector and preserves matching tables from the old `init_db` setup. Use migrations for subsequent changes. Ingestion skips known content hashes and stores documents and chunks.
- **Retrieval.** With `ALLOW_EXTERNAL_EMBEDDINGS=true` and `GEMINI_API_KEY` configured, `python -m app.retrieval.index_embeddings` sends chunk text to Gemini. Use only data approved for external processing. Keep the 1,536 dimensions in `retrieval/embeddings.py` and `models/database_models.py` synchronized. Semantic search uses cosine distance.
- **Graph.** Once Neo4j is ready, run `python -m app.graph.neo4j_schema` then `python -m app.graph.load_techmart_graph` from `backend/`. The loader combines company records with refund policy, process, skill, and tool relationships.
- **Fixtures.** `scripts/generate_techmart_data.py` rewrites tracked sample data and policy documents. Run it only for intentional fixture changes and review the resulting diff.

Keep this guide current when changing the API, planner behavior, policy boundaries, setup commands, or generated paths. Report the checks run and any services left unverified.

## Refund sandbox

Keep the adapters in `backend/app/tools/sandbox.py` pure and local. Only the receipt counts as a simulated effect. Never add business credentials or external calls to these adapters. Keep the transaction, revision check, unique order/tool receipt and append-only history together in the review ledger. Recheck evidence and approval on every step, including retries and resume. An uncertain result requires reconciliation by a manager other than the owner. Test with `python -m pytest tests/test_sandbox.py` from the backend and `npm run test:e2e` from the frontend.

## Workflow maintenance

Managers use `GET /api/workflows` for support findings and recent simulations, `POST /api/workflows/simulate` for sample policy checks, and GET or POST on `/api/workflows/{skill_id}` for release history and transitions. Keep HR records restricted to synthetic exercises. The fictional TM-HR-001 starts in draft. Use `POST /api/workflows/onboarding/review` with the server-provided revision and digest. A second manager decides whether to approve the demo. Approval has no business authority. When updating the training policy, review both files, update the digest in `app/policies/hr_demo.py` and repeat the review. A configured private checklist disables demo review. See [private onboarding configuration](README.md#private-onboarding-checklist). Never commit a private policy, use it as a test fixture or infer approval from its digest. Keep the verified checklist separate from public knowledge and embeddings. Review pinned document digests in `app/api/workflows.py` alongside their rules and threshold tests.

Repository YAML is revision zero. The review ledger holds immutable overlays. Use `load_skill_definition` for consumers and reserve `source_definition` for release management. Publish, retire and roll back only through a different manager using the latest revision. An edited source fingerprint conflicts with existing release history. Keep the baseline stable for a ledger and plan an explicit migration before changing a reviewed source. Recompile after publication if a Markdown artifact is required. Run `python -m pytest tests/test_workflows.py` and the browser suite.

## Operations

Read [PILOT.md](PILOT.md) before deployment. The packaged root serves the built website. Local API-only mode keeps the JSON root. Keep `/health` independent of dependencies and `/ready` free of diagnostic details. Restrict `/api/operations` to managers. New write endpoints must honor the server pause gate. Keep Compose external processing disabled. Verify `python -m pytest tests/test_operations.py`, the browser suite, `python -m app.benchmark` on disposable published data and `bash scripts/stage.sh` on a disposable Docker host. Record actual results separately from checks configured in CI.
