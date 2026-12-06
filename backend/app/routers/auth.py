from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Facility, User
from app.schemas import LoginRequest, TokenResponse, UserCreate, UserOut, UserUpdate
from app.security import (
    ALL_ROLES,
    ROLE_SYSTEM_ADMIN,
    create_access_token,
    get_current_user,
    hash_password,
    login_rate_limiter,
    require_roles,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & Users"])


def _user_to_out(user: User, db: Session) -> UserOut:
    fac_name = None
    if user.facility_id:
        fac = db.get(Facility, user.facility_id)
        fac_name = fac.name if fac else None
    return UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        facility_id=user.facility_id,
        facility_name=fac_name,
        is_active=user.is_active,
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    client_host = request.client.host if request.client else "unknown"
    rate_key = f"{client_host}:{payload.username.strip().lower()}"
    login_rate_limiter.max_attempts = get_settings().LOGIN_RATE_LIMIT_PER_MINUTE
    login_rate_limiter.check(rate_key)

    user = db.query(User).filter(User.username == payload.username.strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled.",
        )
    login_rate_limiter.reset(rate_key)
    token = create_access_token(user)
    return TokenResponse(access_token=token, user=_user_to_out(user, db))


@router.get("/me", response_model=UserOut)
def read_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _user_to_out(current_user, db)


@router.get("/users", response_model=list[UserOut])
def list_users(
    current_user: User = Depends(require_roles(ROLE_SYSTEM_ADMIN)),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.id.asc()).all()
    return [_user_to_out(u, db) for u in users]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    current_user: User = Depends(require_roles(ROLE_SYSTEM_ADMIN)),
    db: Session = Depends(get_db),
):
    if payload.role not in ALL_ROLES:
        raise HTTPException(status_code=400, detail="Unsupported role specified.")
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=409, detail="Username already exists.")
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=409, detail="Email already registered.")
    if payload.facility_id is not None and not db.get(Facility, payload.facility_id):
        raise HTTPException(status_code=404, detail="Assigned facility not found.")

    user = User(
        username=payload.username.strip(),
        full_name=payload.full_name.strip(),
        email=payload.email.strip(),
        role=payload.role,
        facility_id=payload.facility_id,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_to_out(user, db)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    current_user: User = Depends(require_roles(ROLE_SYSTEM_ADMIN)),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.role is not None:
        if payload.role not in ALL_ROLES:
            raise HTTPException(status_code=400, detail="Unsupported role specified.")
        user.role = payload.role
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.facility_id is not None:
        if payload.facility_id == 0:
            user.facility_id = None
        else:
            if not db.get(Facility, payload.facility_id):
                raise HTTPException(status_code=404, detail="Facility not found.")
            user.facility_id = payload.facility_id
    if payload.is_active is not None:
        user.is_active = payload.is_active

    db.commit()
    db.refresh(user)
    return _user_to_out(user, db)
