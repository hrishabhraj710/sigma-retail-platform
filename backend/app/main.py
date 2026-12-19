import time
import uuid
from collections import defaultdict, deque

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.routes import (
    auth,
    dashboard,
    imports,
    integrations,
    intelligence,
    outlets,
    phase5,
    procurement,
    products,
    product_images,
    sku_mappings,
    tenants,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import logger
from app.services.ai_provider import check_ai_health

settings = get_settings()
settings.validate_production_safety()

app = FastAPI(
    title="SIGMA - Retail Operations Intelligence API",
    version="2.0.0",
    description="Phase 1 & 2: Retail Data Ingestion & Operations Intelligence Engine",
)


_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def security_and_observability_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    client_ip = request.client.host if request.client else "unknown"

    if request.url.path != "/health":
        now = time.monotonic()
        bucket = _rate_buckets[client_ip]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= settings.RATE_LIMIT_PER_MINUTE:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please retry shortly."},
                headers={"Retry-After": "60", "X-Request-ID": request_id},
            )
        bucket.append(now)

    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred."},
    )


@app.on_event("startup")
def maybe_seed_demo() -> None:
    # Explicit, idempotent demo seed. Disabled by default; safe no-op if already seeded.
    if settings.SIGMA_SEED_DEMO:
        try:
            from app.demo_seed import run_demo_seed

            run_demo_seed()
            logger.info("Demo seed check completed (SIGMA_SEED_DEMO enabled).")
        except Exception:
            logger.exception("Demo seed failed (SIGMA_SEED_DEMO enabled).")


@app.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)) -> dict:
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "service": "sigma-api",
        "env": settings.APP_ENV,
        "database": db_status,
        "ai": check_ai_health(),
    }


app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(tenants.router, prefix=settings.API_V1_PREFIX)
app.include_router(outlets.router, prefix=settings.API_V1_PREFIX)
app.include_router(products.router, prefix=settings.API_V1_PREFIX)
app.include_router(product_images.router, prefix=settings.API_V1_PREFIX)
app.include_router(imports.router, prefix=settings.API_V1_PREFIX)
app.include_router(dashboard.router, prefix=settings.API_V1_PREFIX)
app.include_router(integrations.router, prefix=settings.API_V1_PREFIX)
app.include_router(sku_mappings.router, prefix=settings.API_V1_PREFIX)
app.include_router(intelligence.router, prefix=settings.API_V1_PREFIX)
app.include_router(procurement.router, prefix=settings.API_V1_PREFIX)
app.include_router(phase5.router, prefix=settings.API_V1_PREFIX)
