
import json
import logging
import time

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.operations import router as operations_router
from app.core.config import PROJECT_ROOT, settings
from app.audit.access import AccessFilter, log_route

from app.api.workflows import router as workflows_router
from app.api.reviews import router as reviews_router
from app.core.identity import current_actor

from app.api.skills import router as skills_router
from app.api.knowledge import router as knowledge_router
from fastapi.middleware.cors import CORSMiddleware

logging.getLogger("uvicorn.access").addFilter(AccessFilter())

app = FastAPI(
    dependencies=[Depends(log_route)],
    title="Company Brain API",
    description="Organizational Intelligence Layer for AI Agents",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SITE = PROJECT_ROOT / "site"
app.include_router(operations_router)


@app.middleware("http")
async def log_request(request: Request, call_next):
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        response = JSONResponse({"detail": "Internal service error."}, status_code=500)
    route = getattr(request.scope.get("route"), "path", "unknown")
    print(json.dumps({"event": "http", "route": route, "status": response.status_code,
                      "ms": round((time.monotonic() - started) * 1000)}))
    return response


def workflow_gate(request: Request):
    if (not settings.WORKFLOWS_ENABLED and request.method not in ("GET", "HEAD", "OPTIONS")
            and request.scope["route"].path != "/api/knowledge/search"):
        raise HTTPException(503, "Workflows paused by operator. Read access remains available.")


for router in (skills_router, knowledge_router, reviews_router, workflows_router):
    app.include_router(router, dependencies=[Depends(current_actor), Depends(workflow_gate)])


@app.get("/")
def root():
    if (SITE / "index.html").is_file():
        return FileResponse(SITE / "index.html")
    return {
        "project": "Company Brain",
        "status": "running",
        "version": "0.1.0",
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


if SITE.is_dir():
    app.mount("/", StaticFiles(directory=SITE), name="website")
