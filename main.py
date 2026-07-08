"""
FastAPI service with 3 middleware layers:
  1. Request Context  -> assigns/reuses X-Request-ID
  2. CORS             -> only allows your assigned origin (+ exam page origin)
  3. Rate Limiter     -> 15 requests / 10 seconds per X-Client-Id

Run locally with:
    pip install fastapi uvicorn
    uvicorn main:app --reload --port 8000
"""

import time
import uuid
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware

# ---------------------------------------------------------------------------
# CONFIG — edit these two lines for your assignment
# ---------------------------------------------------------------------------
MY_EMAIL = "24f1000534@ds.study.iitm.ac.in"  

ALLOWED_ORIGINS = [
    "https://app-ccqhwq.example.com",   # your assigned CORS origin
    "https://exam.sanand.workers.dev/tds-2026-05-ga2", 
]

RATE_LIMIT = 15        # B = 15 requests
WINDOW_SECONDS = 10     # per 10 seconds

# ---------------------------------------------------------------------------
# MIDDLEWARE 1: Request Context
# ---------------------------------------------------------------------------
class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        incoming_id = request.headers.get("X-Request-ID")
        request_id = incoming_id if incoming_id else str(uuid.uuid4())

        # stash it so the route handler can read it
        request.state.request_id = request_id

        response = await call_next(request)

        # always stamp it on the way out too
        response.headers["X-Request-ID"] = request_id
        return response


# ---------------------------------------------------------------------------
# MIDDLEWARE 3: Per-client Rate Limiter (fixed-window-per-deque / sliding log)
# ---------------------------------------------------------------------------
# In-memory storage: { client_id: deque of timestamps }
_buckets: dict[str, deque] = defaultdict(deque)


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        client_id = request.headers.get("X-Client-Id", "anonymous")
        now = time.time()

        q = _buckets[client_id]

        # drop timestamps older than the window
        while q and now - q[0] > WINDOW_SECONDS:
            q.popleft()

        if len(q) >= RATE_LIMIT:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too Many Requests"},
            )

        q.append(now)
        return await call_next(request)


# ---------------------------------------------------------------------------
# APP SETUP
# ---------------------------------------------------------------------------
app = FastAPI()

# IMPORTANT: order of add_middleware calls.
# Starlette wraps them so the LAST one added runs FIRST (outermost layer).
# We want CORS to be the outermost layer, so OPTIONS preflight requests
# get handled by CORSMiddleware directly and never touch the rate limiter
# or burn a request_id unnecessarily.
app.add_middleware(RateLimitMiddleware)        # innermost
app.add_middleware(RequestContextMiddleware)   # middle
app.add_middleware(                             # outermost
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],  # so browser JS can read it from responses
)


# ---------------------------------------------------------------------------
# ROUTE
# ---------------------------------------------------------------------------
@app.get("/ping")
async def ping(request: Request):
    return {
        "email": MY_EMAIL,
        "request_id": request.state.request_id,
    }