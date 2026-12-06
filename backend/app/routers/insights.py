from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import AIQuestionRequest
from app.security import get_current_user, resolve_scoped_facility_id
from app.services.ai_insights import answer_supply_question, generate_structured_insights

router = APIRouter(prefix="/api/insights", tags=["AI Decision Intelligence"])


@router.get("")
def list_insights(
    facility_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = resolve_scoped_facility_id(current_user, facility_id)
    insights = generate_structured_insights(db, facility_id=eff_fac)
    return {"count": len(insights), "insights": insights}


@router.post("/ask")
def ask_ai_assistant(
    payload: AIQuestionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eff_fac = resolve_scoped_facility_id(current_user, payload.facility_id)
    return answer_supply_question(db, payload.question, facility_id=eff_fac)
