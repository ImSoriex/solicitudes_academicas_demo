from collections.abc import Iterable

from app.catalogo.models import Seccion


def ligaduras_faltantes(secciones: Iterable[Seccion]) -> list[str]:
    seleccionadas = list(secciones)
    codigos_disponibles = {
        seccion.liga_nrc for seccion in seleccionadas if seccion.liga_nrc
    }
    return sorted(
        {
            seccion.liga_rel
            for seccion in seleccionadas
            if seccion.liga_rel and seccion.liga_rel not in codigos_disponibles
        }
    )
