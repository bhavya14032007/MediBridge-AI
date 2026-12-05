from contextlib import asynccontextmanager
from fastapi import FastAPI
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
    allow_credentials=not allow_all_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
