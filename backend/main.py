import hashlib
import hmac
import os
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from sqlalchemy import text

import models
from database import engine
from routers import analytics, issues, users

os.makedirs("local_uploads", exist_ok=True)
models.Base.metadata.create_all(bind=engine)

# Safe, idempotent PostgreSQL enum upgrade (no-op on SQLite).
if engine.dialect.name == "postgresql":
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("ALTER TYPE issuestatus ADD VALUE IF NOT EXISTS 'WITHDRAWN'"))

app = FastAPI(title="CivicLens API", version="1.0.0")
app.mount("/local-uploads", StaticFiles(directory="local_uploads"), name="local-uploads")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def verify_cloudshield(request: Request, call_next):
    # Leave health check open (optional) and ignore CORS preflight
    if request.url.path == "/health" or request.method == "OPTIONS":
        return await call_next(request)

    secret = os.getenv("CLOUDSHIELD_SIGNING_SECRET", "")
    if not secret:
        return JSONResponse(
            {"detail": "Gateway signing secret not configured"},
            status_code=500,
        )

    ts = request.headers.get("X-CloudShield-Timestamp", "")
    sig = request.headers.get("X-CloudShield-Signature", "")
    rid = request.headers.get("X-CloudShield-Request-Id", "")

    if not ts.isdigit() or abs(int(time.time()) - int(ts)) > 30:
        return JSONResponse(
            {"detail": "Direct backend access forbidden"},
            status_code=403,
        )

    payload = f"{ts}.{request.method.upper()}.{request.url.path}.{rid}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()

    if not hmac.compare_digest(expected, sig):
        return JSONResponse(
            {"detail": "Invalid gateway signature"},
            status_code=403,
        )

    return await call_next(request)


app.include_router(users.router)
app.include_router(issues.router)
app.include_router(analytics.router)


@app.get("/")
def read_root():
    return {"status": "success", "message": "Welcome to the CivicLens API"}


@app.get("/health")
def health():
    return {"status": "ok"}
