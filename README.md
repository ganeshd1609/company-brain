# Company Brain

Browse company procedures, compile them to Markdown and review proposed plans. The React workspace uses a FastAPI backend. The TechMart refund demo evaluates sample orders separately. Neither planner performs business actions.

See the [project explanation](projectexplanation.md), [contributor guide](AGENT.md) and [roadmap](tasks.md).

## Run locally

Use Python 3.13 and Node.js 24 with npm. The following PowerShell commands start in the repository root. No database or Gemini key is required for the skill library and planner.

```powershell
Set-Location backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --reload
```

In another terminal, install frontend packages and start Vite.

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open [the workspace](http://localhost:5173) or [API docs](http://127.0.0.1:8000/docs). Set `VITE_API_BASE_URL` in `frontend/.env.local` to change the API address. Keep secrets out of frontend variables.

## Verify changes

- In the activated backend terminal run `python -m pytest -q`. The database tests skip by default. Run `python -m app.services.refund_workflow` to see a sample plan pause for approval.
- From `frontend/` run `npm run lint`, `npm test` and `npm run build`.
- In the planner, leave tools blank to model an empty tool list. Select **Skip tool checks** to preview without checking availability.

## Optional knowledge services

Copy `.env.example` to `.env` at the root if you need to override local defaults. The sample credentials match the local Docker Compose services. Keep the file private. Run `docker compose up -d` at the root and wait for PostgreSQL and Neo4j to become ready.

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

Only configure `GEMINI_API_KEY` for approved data. Running `python -m app.retrieval.index_embeddings` sends document chunks to Gemini. Running `python -m app.retrieval.semantic_search` sends a query. Both can incur charges.
