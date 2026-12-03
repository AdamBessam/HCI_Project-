"""FastAPI application.

Run from the repo root:  python -m uvicorn backend.main:app --reload --port 8000

In development the Vite server (:5173) serves the frontend and forwards /api here.
On the study laptop (`make build && make serve`) this app also serves the built frontend.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse

from backend import config
from backend.db import create_tables
from backend.routes import admin, participant

FRONTEND_DIST = config.ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    yield


app = FastAPI(title="Who Controls the Help?", lifespan=lifespan)
app.include_router(participant.router)
app.include_router(admin.public)
app.include_router(admin.router)


@app.get("/api/health")
def health():
    return {"ok": True, "time_scale": config.TIME_SCALE}


# Must stay the LAST route: everything that is not /api/... is the frontend.
@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    """Serve the built frontend. Pages like /s/<token> or /admin all get index.html."""
    if path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found.")
    dist = FRONTEND_DIST.resolve()
    file = (dist / path).resolve()
    if path and file.is_file() and file.is_relative_to(dist):
        return FileResponse(file)
    index = dist / "index.html"
    if not index.is_file():
        message = "Frontend not built. Run `make build`, or use `make dev` and open http://localhost:5173."
        return PlainTextResponse(message, status_code=404)
    return FileResponse(index)
