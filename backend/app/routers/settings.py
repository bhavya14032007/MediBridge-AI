from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ActivityLog, User
from app.schemas import SystemSettingUpdate
from app.security import ROLE_SYSTEM_ADMIN, get_current_user, require_roles
from app.seed import seed_demo_data
from app.services.analytics import get_or_create_settings

router = APIRouter(prefix="/api/settings", tags=["System Configuration"])


@router.get("")
def read_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_or_create_settings(db)


@router.put("")
def update_settings(
    payload: SystemSettingUpdate,
    current_user: User = Depends(require_roles(ROLE_SYSTEM_ADMIN)),
    db: Session = Depends(get_db),
):
    if not (
        payload.critical_days_threshold
        < payload.high_days_threshold
        < payload.moderate_days_threshold
    ):
        raise HTTPException(
            status_code=400,
            detail="Thresholds must satisfy Critical < High < Moderate days.",
        )

    settings = get_or_create_settings(db)
    for field, val in payload.model_dump().items():
        setattr(settings, field, val)
    settings.updated_at = datetime.now(timezone.utc)
    db.add(
        ActivityLog(
            event_type="settings",
            title="Forecasting & Threshold Settings Updated",
            description=f"Window={payload.forecast_window_days}d, Critical<={payload.critical_days_threshold}d, High<={payload.high_days_threshold}d, Moderate<={payload.moderate_days_threshold}d.",
            actor=current_user.username,
            severity="info",
        )
    )
    db.commit()
    db.refresh(settings)
    return settings


@router.post("/reset-demo")
def reset_demo_dataset(
    current_user: User = Depends(require_roles(ROLE_SYSTEM_ADMIN)),
    db: Session = Depends(get_db),
):
    seed_demo_data(db, force_reset=True)
    return {"message": "Demo dataset reset to baseline scenario."}
