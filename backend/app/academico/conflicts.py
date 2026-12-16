from dataclasses import dataclass
from datetime import date, time


@dataclass(frozen=True)
class BloqueComparable:
    dia_semana: int
    hora_inicio: time
    hora_fin: time
    fecha_desde: date
    fecha_hasta: date
    seccion_id: int | None = None


def bloques_se_cruzan(a: BloqueComparable, b: BloqueComparable) -> bool:
    if a.dia_semana != b.dia_semana:
        return False
    vigencias_se_superponen = (
        a.fecha_desde <= b.fecha_hasta and b.fecha_desde <= a.fecha_hasta
    )
    if not vigencias_se_superponen:
        return False
    return a.hora_inicio < b.hora_fin and b.hora_inicio < a.hora_fin


def detectar_cruces(
    candidatos: list[BloqueComparable],
    existentes: list[BloqueComparable],
) -> list[tuple[BloqueComparable, BloqueComparable]]:
    return [
        (candidato, existente)
        for candidato in candidatos
        for existente in existentes
        if bloques_se_cruzan(candidato, existente)
    ]
