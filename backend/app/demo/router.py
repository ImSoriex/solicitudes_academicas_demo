from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.demo.schemas import DemoResetOut, ScenarioAdvanceIn, ScenarioAdvanceOut
from app.demo.security import require_internal_demo_key
from app.demo.service import (
    advance_scenario,
    reset_account,
    reset_full,
    reset_interactive,
)


router = APIRouter(
    prefix="/internal/demo",
    tags=["demo-interna"],
    dependencies=[Depends(require_internal_demo_key)],
)


@router.post("/accounts/{usuario_id}/reset", response_model=DemoResetOut)
def reset_demo_account(
    usuario_id: int,
    db: Session = Depends(get_db),
) -> DemoResetOut:
    return reset_account(db, usuario_id)


@router.post("/interactive/reset", response_model=DemoResetOut)
def reset_all_interactive_accounts(
    db: Session = Depends(get_db),
) -> DemoResetOut:
    return reset_interactive(db)


@router.post("/full/reset", response_model=DemoResetOut)
def reset_full_demo(db: Session = Depends(get_db)) -> DemoResetOut:
    return reset_full(db)


@router.post(
    "/runs/{demo_run_id}/advance",
    response_model=ScenarioAdvanceOut,
)
def advance_demo_scenario(
    demo_run_id: str,
    data: ScenarioAdvanceIn,
    db: Session = Depends(get_db),
) -> ScenarioAdvanceOut:
    return advance_scenario(db, demo_run_id, data.transition)
