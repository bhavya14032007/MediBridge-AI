from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.routers import (
    analytics,
    auth,
    dashboard,
    facilities,
    insights,
    inventory,
    procurement,
    settings as settings_router,
    transfers,
)
from app.seed import seed_demo_data

app_settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=app_settings.APP_NAME,
    description=app_settings.APP_TAGLINE,
    version=app_settings.VERSION,
    lifespan=lifespan,
)

allow_all_origins = "*" in app_settings.CORS_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if allow_all_origins else app_settings.CORS_ORIGINS,
    allow_origin_regex=None if allow_all_origins else (app_settings.CORS_ORIGIN_REGEX or None),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach defensive OWASP HTTP security headers to all API responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["X-XSS-Protection"] = "0"
    if request.url.path.startswith("/api/auth"):
        response.headers["Cache-Control"] = "no-store"
    if app_settings.ENVIRONMENT.lower() == "production":
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(facilities.router)
app.include_router(inventory.router)
app.include_router(analytics.router)
app.include_router(transfers.router)
app.include_router(procurement.router)
app.include_router(insights.router)
app.include_router(settings_router.router)


@app.get("/")
def root_status():
    return {
        "status": "ok",
        "service": app_settings.APP_NAME,
        "tagline": app_settings.APP_TAGLINE,
        "health": "/api/health",
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": app_settings.APP_NAME,
        "tagline": app_settings.APP_TAGLINE,
        "version": app_settings.VERSION,
    }
