from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import AIQuestionRequest
from app.security import ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR, get_current_user
from app.services.ai_insights import answer_supply_question, generate_structured_insights

router = APIRouter(prefix="/api/insights", tags=["AI Decision Intelligence"])


@router.get("")
def list_insights(
    facility_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = (
        current_user.facility_id
        if current_user.role in (ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR)
        and current_user.facility_id
        else facility_id
    )
    insights = generate_structured_insights(db, facility_id=eff_fac)
    return {"count": len(insights), "insights": insights}


@router.post("/ask")
def ask_ai_assistant(
    payload: AIQuestionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = (
        current_user.facility_id
        if current_user.role in (ROLE_FACILITY_ADMIN, ROLE_INVENTORY_OPERATOR)
        and current_user.facility_id
        else payload.facility_id
    )
    return answer_supply_question(db, payload.question, facility_id=eff_fac)
