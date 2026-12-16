from datetime import datetime

from pydantic import BaseModel, Field


class DemoRunOut(BaseModel):
    id: str
    usuario_id: int
    estudiante_id: int
    banner_student_id: str
    estado: str
    iniciado_en: datetime


class DemoResetOut(BaseModel):
    scope: str
    reset_run_ids: list[str] = Field(default_factory=list)
    active_runs: list[DemoRunOut] = Field(default_factory=list)
    removed_requests: int = 0


class ScenarioAdvanceIn(BaseModel):
    transition: str = "OCCUPY_LINKED_LAST_SEAT"


class ScenarioAdvanceOut(BaseModel):
    demo_run_id: str
    transition: str
    applied: bool
    result: dict
