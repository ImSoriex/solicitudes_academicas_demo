from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import Usuario
from app.catalogo.models import Curso, Periodo, Seccion, UnidadAcademica
from app.notificaciones.models import Notificacion
from app.solicitudes.models import EventoSolicitud
from app.solicitudes.models import EstadoSolicitud, Solicitud
from tests.conftest import login


FECHA_COMUN = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)


def iniciar_coordinacion(client: TestClient, coordinator: int = 1) -> None:
    login(client, f"coord{coordinator}@example.com", f"clave-coord-{coordinator}")


def crear_caso(
    db: Session,
    *,
    codigo_publico: str,
    curso_codigo: str,
    unidad_codigo: str = "CMP",
    estudiante_email: str = "estudiante1@example.com",
    estado: EstadoSolicitud = EstadoSolicitud.RECIBIDA,
    actualizado_en: datetime = FECHA_COMUN,
) -> Solicitud:
    unidad = db.scalar(
        select(UnidadAcademica).where(UnidadAcademica.codigo == unidad_codigo)
    )
    estudiante_id = db.scalar(
        select(Usuario.id).where(Usuario.email == estudiante_email)
    )
    periodo_id = db.scalar(select(Periodo.id))
    curso = db.scalar(select(Curso).where(Curso.codigo == curso_codigo))
    if curso is None:
        curso = Curso(
            codigo=curso_codigo,
            nombre=f"Materia {curso_codigo}",
            unidad_id=unidad.id,
        )
        db.add(curso)
        db.flush()

    solicitud = Solicitud(
        codigo_publico=codigo_publico,
        estudiante_id=estudiante_id,
        periodo_id=periodo_id,
        curso_id=curso.id,
        unidad_id=unidad.id,
        explicacion=f"Explicación de prueba para {codigo_publico}.",
        estado=estado,
        actualizado_en=actualizado_en,
    )
    db.add(solicitud)
    db.commit()
    db.refresh(solicitud)
    return solicitud


def test_bandeja_devuelve_primera_pagina_total_y_numero_de_paginas(
    client: TestClient,
    db: Session,
) -> None:
    casos = [
        crear_caso(
            db,
            codigo_publico=f"SOL-PAG-{index}",
            curso_codigo=f"CMP-PAG-{index}",
        )
        for index in range(1, 4)
    ]
    iniciar_coordinacion(client)

    response = client.get("/api/coordinacion/solicitudes?page=1&page_size=2")

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["page"] == 1
    assert data["page_size"] == 2
    assert data["total"] == 3
    assert data["pages"] == 2
    assert [item["id"] for item in data["items"]] == [casos[2].id, casos[1].id]


def test_bandeja_filtra_ordena_y_marca_novedad_por_caso(
    client: TestClient,
    db: Session,
) -> None:
    first = crear_caso(
        db,
        codigo_publico="SOL-NOV-1",
        curso_codigo="CMP-NOV-1",
    )
    second = crear_caso(
        db,
        codigo_publico="SOL-NOV-2",
        curso_codigo="CMP-NOV-2",
    )
    coordinator_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "coord1@example.com")
    )
    for request_case, event_type, minute in (
        (first, "ACLARACION_RESPONDIDA", 1),
        (second, "PROBLEMA_INSCRIPCION_REPORTADO", 2),
    ):
        created = FECHA_COMUN.replace(minute=minute)
        event = EventoSolicitud(
            solicitud_id=request_case.id,
            autor_id=db.scalar(
                select(Usuario.id).where(
                    Usuario.email == "estudiante1@example.com"
                )
            ),
            tipo=event_type,
            estado_anterior=EstadoSolicitud.ESPERA_ESTUDIANTE,
            estado_nuevo=EstadoSolicitud.EN_REVISION,
            detalle="Novedad sintética",
            creado_en=created,
        )
        db.add(event)
        db.flush()
        db.add(
            Notificacion(
                usuario_id=coordinator_id,
                solicitud_id=request_case.id,
                evento_id=event.id,
                titulo="Novedad",
                mensaje="Novedad sintética",
                creado_en=created,
            )
        )
    db.commit()
    iniciar_coordinacion(client)

    response = client.get(
        "/api/coordinacion/solicitudes",
        params={"con_novedades": True, "orden": "NOVEDAD_RECIENTE"},
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [item["id"] for item in items] == [second.id, first.id]
    assert items[0]["novedad"]["etiqueta"] == "Problema reportado"
    assert items[1]["novedad"]["etiqueta"] == "Aclaración respondida"

    marked = client.post(
        f"/api/notificaciones/solicitudes/{second.id}/lectura"
    )
    assert marked.status_code == 200
    assert marked.json()["marcadas"] == 1
    remaining = client.get(
        "/api/coordinacion/solicitudes",
        params={"con_novedades": True, "orden": "NOVEDAD_RECIENTE"},
    )
    assert [item["id"] for item in remaining.json()["items"]] == [first.id]


def test_bandeja_devuelve_paginas_siguientes(
    client: TestClient,
    db: Session,
) -> None:
    casos = [
        crear_caso(
            db,
            codigo_publico=f"SOL-SIG-{index}",
            curso_codigo=f"CMP-SIG-{index}",
        )
        for index in range(1, 4)
    ]
    iniciar_coordinacion(client)

    response = client.get("/api/coordinacion/solicitudes?page=2&page_size=2")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [casos[0].id]


def test_bandeja_respeta_page_size(
    client: TestClient,
    db: Session,
) -> None:
    for index in range(1, 5):
        crear_caso(
            db,
            codigo_publico=f"SOL-TAM-{index}",
            curso_codigo=f"CMP-TAM-{index}",
        )
    iniciar_coordinacion(client)

    response = client.get("/api/coordinacion/solicitudes?page_size=3")

    assert response.status_code == 200
    assert len(response.json()["items"]) == 3
    assert response.json()["page_size"] == 3


def test_bandeja_devuelve_pagina_vacia_fuera_de_rango(
    client: TestClient,
    db: Session,
) -> None:
    crear_caso(
        db,
        codigo_publico="SOL-FUERA",
        curso_codigo="CMP-FUERA",
    )
    iniciar_coordinacion(client)

    response = client.get("/api/coordinacion/solicitudes?page=8&page_size=2")

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 1
    assert response.json()["pages"] == 1


def test_bandeja_filtra_por_estado(
    client: TestClient,
    db: Session,
) -> None:
    crear_caso(
        db,
        codigo_publico="SOL-ABIERTA",
        curso_codigo="CMP-ABIERTA",
    )
    cerrada = crear_caso(
        db,
        codigo_publico="SOL-CERRADA",
        curso_codigo="CMP-CERRADA",
        estado=EstadoSolicitud.CERRADA,
    )
    iniciar_coordinacion(client)

    response = client.get("/api/coordinacion/solicitudes?estado=CERRADA")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [cerrada.id]


def test_bandeja_filtra_por_responsable_actual_o_sin_asignar(
    client: TestClient,
    db: Session,
) -> None:
    propio = crear_caso(
        db,
        codigo_publico="SOL-MIO",
        curso_codigo="CMP-MIO",
    )
    libre = crear_caso(
        db,
        codigo_publico="SOL-LIBRE",
        curso_codigo="CMP-LIBRE",
    )
    coordinador_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "coord1@example.com")
    )
    propio.responsable_id = coordinador_id
    db.commit()
    iniciar_coordinacion(client)

    mios = client.get("/api/coordinacion/solicitudes?asignacion=MIOS")
    sin_asignar = client.get(
        "/api/coordinacion/solicitudes?asignacion=SIN_ASIGNAR"
    )
    todos = client.get("/api/coordinacion/solicitudes?asignacion=TODOS")

    assert [item["id"] for item in mios.json()["items"]] == [propio.id]
    assert [item["id"] for item in sin_asignar.json()["items"]] == [libre.id]
    assert {item["id"] for item in todos.json()["items"]} == {
        propio.id,
        libre.id,
    }


def test_bandeja_filtra_por_materia(
    client: TestClient,
    db: Session,
) -> None:
    esperado = crear_caso(
        db,
        codigo_publico="SOL-MATERIA",
        curso_codigo="CMP-MATERIA",
    )
    crear_caso(
        db,
        codigo_publico="SOL-OTRA",
        curso_codigo="CMP-OTRA",
    )
    iniciar_coordinacion(client)

    response = client.get(
        f"/api/coordinacion/solicitudes?curso_id={esperado.curso_id}"
    )

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [esperado.id]


@pytest.mark.parametrize(
    "query",
    [
        "estudiante uno",
        "ESTUDIANTE1@EXAMPLE.COM",
        "demo-1",
        "sol-buscar",
    ],
)
def test_bandeja_busca_nombre_correo_codigo_y_codigo_publico(
    client: TestClient,
    db: Session,
    query: str,
) -> None:
    esperado = crear_caso(
        db,
        codigo_publico="SOL-BUSCAR",
        curso_codigo="CMP-BUSCAR",
    )
    iniciar_coordinacion(client)

    response = client.get("/api/coordinacion/solicitudes", params={"q": query})

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [esperado.id]


def test_bandeja_busca_por_nrc_de_una_seccion_preferida(
    client: TestClient,
    db: Session,
) -> None:
    esperado = crear_caso(
        db,
        codigo_publico="SOL-NRC",
        curso_codigo="CMP-NRC",
    )
    seccion = Seccion(
        periodo_id=esperado.periodo_id,
        curso_id=esperado.curso_id,
        nrc="NRC-77881",
        componente="TEORIA",
    )
    esperado.secciones_preferidas.append(seccion)
    db.add(esperado)
    db.commit()
    iniciar_coordinacion(client)

    response = client.get(
        "/api/coordinacion/solicitudes",
        params={"q": "77881"},
    )

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [esperado.id]


def test_bandeja_combina_filtros_antes_de_paginar(
    client: TestClient,
    db: Session,
) -> None:
    esperado = crear_caso(
        db,
        codigo_publico="SOL-COMBINADA",
        curso_codigo="CMP-COMBINADA",
        estado=EstadoSolicitud.CERRADA,
    )
    crear_caso(
        db,
        codigo_publico="SOL-COMB-ABIERTA",
        curso_codigo="CMP-COMBINADA-ABIERTA",
    )
    iniciar_coordinacion(client)

    response = client.get(
        "/api/coordinacion/solicitudes",
        params={
            "estado": "CERRADA",
            "curso_id": esperado.curso_id,
            "q": "estudiante uno",
            "page": 1,
            "page_size": 1,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["pages"] == 1
    assert data["items"][0]["id"] == esperado.id


def test_bandeja_ordena_establemente_por_fecha_e_id_descendente(
    client: TestClient,
    db: Session,
) -> None:
    primero = crear_caso(
        db,
        codigo_publico="SOL-ORDEN-1",
        curso_codigo="CMP-ORDEN-1",
    )
    segundo = crear_caso(
        db,
        codigo_publico="SOL-ORDEN-2",
        curso_codigo="CMP-ORDEN-2",
    )
    iniciar_coordinacion(client)

    response = client.get("/api/coordinacion/solicitudes")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [
        segundo.id,
        primero.id,
    ]


def test_bandeja_solo_muestra_unidades_coordinadas(
    client: TestClient,
    db: Session,
) -> None:
    visible = crear_caso(
        db,
        codigo_publico="SOL-CMP",
        curso_codigo="CMP-VISIBLE",
    )
    crear_caso(
        db,
        codigo_publico="SOL-EXT",
        curso_codigo="EXT-OCULTA",
        unidad_codigo="EXT",
        estudiante_email="estudiante2@example.com",
    )
    iniciar_coordinacion(client)

    response = client.get("/api/coordinacion/solicitudes")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [visible.id]


def test_filtros_manipulados_no_exponen_otra_unidad(
    client: TestClient,
    db: Session,
) -> None:
    externa = crear_caso(
        db,
        codigo_publico="SOL-EXT-FILTRO",
        curso_codigo="EXT-FILTRO",
        unidad_codigo="EXT",
        estudiante_email="estudiante2@example.com",
    )
    iniciar_coordinacion(client)

    por_curso = client.get(
        "/api/coordinacion/solicitudes",
        params={"curso_id": externa.curso_id},
    )
    por_busqueda = client.get(
        "/api/coordinacion/solicitudes",
        params={"q": "Estudiante Dos"},
    )

    assert por_curso.status_code == 200
    assert por_curso.json()["items"] == []
    assert por_busqueda.status_code == 200
    assert por_busqueda.json()["items"] == []


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page_size": 101},
        {"curso_id": 0},
        {"estado": "NO_EXISTE"},
    ],
)
def test_bandeja_valida_parametros(
    client: TestClient,
    db: Session,
    params: dict,
) -> None:
    iniciar_coordinacion(client)

    response = client.get("/api/coordinacion/solicitudes", params=params)

    assert response.status_code == 422
