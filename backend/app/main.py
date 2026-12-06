import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .db import close_db, ensure_indexes
from .routers import shop, support
from .seed import seed
from .services.common import ServiceError

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await ensure_indexes()
    await seed()
    # Load the knowledge base off the event loop so the first chat isn't slow.
    from .ai.rag import get_kb

    await asyncio.to_thread(get_kb)
    yield
    await close_db()


app = FastAPI(title="Cartly API", lifespan=lifespan)
s = get_settings()
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in s.cors_origins.split(",")], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(ServiceError)
async def service_error_handler(_: Request, exc: ServiceError):
    return JSONResponse(status_code=400, content={"detail": exc.message, "code": exc.code})


app.include_router(shop.router)
if s.dev_mode:
    app.include_router(shop.dev)
app.include_router(support.router)


@app.get("/api/health")
async def health():
    return {"ok": True, "ai_configured": bool(s.groq_api_key), "db": "memory" if s.mongodb_uri.startswith("mongomock") else "atlas"}
