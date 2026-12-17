"""FastAPI application.

On the study laptop: `python run.py` serves the built frontend and API on port 8000.
In development: `make dev` (this app with --reload on :8000, the Vite server on :5173 forwarding /api here).
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from backend import config, network
from backend.counterbalance import study_domains
from backend.db import create_tables
from backend.provenance import build_snapshot, content_snapshot
from backend.routes import admin, participant
from backend.runner import RunnerUnavailable
from backend.scenes import ASSET_NAME_RE, MAX_ASSET_BYTES

FRONTEND_DIST = config.ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    build_snapshot()
    if config.PROTOCOL_VERSION == config.PAPER_PROTOCOL:
        content_snapshot()
    create_tables()
    yield


app = FastAPI(title="Who Controls the Help?", lifespan=lifespan)
app.include_router(participant.router)
app.include_router(admin.public)
app.include_router(admin.router)


@app.exception_handler(RunnerUnavailable)
async def code_runner_unavailable(_request: Request, error: RunnerUnavailable):
    return JSONResponse(status_code=503, content={"detail": str(error)})


@app.get("/api/health")
def health():
    return {"ok": True, "time_scale": config.TIME_SCALE}


@app.get("/api/assets/{domain}/{filename}")
def get_asset(domain: str, filename: str):
    """Serve read-only topic bitmap assets (PNG/JPEG/WebP, <= 1.5 MB) for the active study domains."""
    if config.PROTOCOL_VERSION not in config.INTERACTIVE_PROTOCOLS:
        raise HTTPException(status_code=404, detail="Not found.")
    if domain not in study_domains() or not ASSET_NAME_RE.fullmatch(filename):
        raise HTTPException(status_code=404, detail="Not found.")
    root = (config.STUDY_CONTENT_DIR / "assets" / domain).resolve()
    target = (root / filename).resolve()
    if not target.is_relative_to(root) or not target.is_file() or target.stat().st_size > MAX_ASSET_BYTES:
        raise HTTPException(status_code=404, detail="Not found.")
    return FileResponse(target)


# Must stay the LAST route: everything that is not /api/... is the frontend.
@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str, request: Request):
    """Serve the built frontend. Pages like /s/<token> or /admin all get index.html."""
    if path.startswith("api/") or path == "build-info.json":
        raise HTTPException(status_code=404, detail="Not found.")
    # /kit, the content preview for topic authors, is local only like the experimenter page.
    local_only = any(path == page or path.startswith(page + "/") for page in ("admin", "kit"))
    if local_only and not config.ALLOW_REMOTE_ADMIN and not network.is_local(request):
        return PlainTextResponse(admin.REMOTE_ADMIN_REFUSED, status_code=403)
    dist = FRONTEND_DIST.resolve()
    file = (dist / path).resolve()
    if path and file.is_file() and file.is_relative_to(dist):
        return FileResponse(file)
    index = dist / "index.html"
    if not index.is_file():
        message = "Frontend not built. Run `make build`, or use `make dev` and open http://localhost:5173."
        return PlainTextResponse(message, status_code=404)
    return FileResponse(index)
