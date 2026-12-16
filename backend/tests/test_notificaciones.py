import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from app.auth.models import Usuario
from app.core.config import settings
from app.core.db import engine
from app.notificaciones import service as notification_service
from app.notificaciones.models import EstadoEntregaCorreo, Notificacion
from app.solicitudes.models import EventoSolicitud, Solicitud
from tests.conftest import login
from tests.test_solicitudes import create_as_student, take_as_coordinator


def test_migracion_creo_tabla_de_notificaciones() -> None:
    inspector = inspect(engine)
    assert "notificacion" in inspector.get_table_names()
    columns = {column["name"] for column in inspector.get_columns("notificacion")}
    assert {
        "usuario_id",
        "solicitud_id",
        "evento_id",
        "titulo",
        "mensaje",
        "leida_en",
        "email_estado",
        "email_intentos",
        "email_enviado_en",
        "email_ultimo_error",
        "creado_en",
    }.issubset(columns)


def test_creacion_notifica_a_coordinacion_y_no_al_estudiante(
    client: TestClient,
    db: Session,
) -> None:
    request_case = create_as_student(client, db)

    notification = db.scalar(select(Notificacion))
    assert notification is not None
    assert notification.usuario.email == "coord1@example.com"
    assert notification.solicitud_id == request_case["id"]
    assert notification.titulo == "Nueva solicitud recibida"
    assert "Caso SOL-" in notification.mensaje


def test_aclaracion_notifica_con_resumen_sin_copiar_el_detalle(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    detalle_interno = "Texto sensible que no debe copiarse al correo ni al aviso"

    response = client.post(
        f"/api/solicitudes/{request_case['id']}/aclaraciones",
        json={"version": request_case["version"], "detalle": detalle_interno},
    )

    assert response.status_code == 200, response.text
    notification = db.scalar(
        select(Notificacion).where(
            Notificacion.solicitud_id == request_case["id"],
            Notificacion.titulo == "Necesitamos una aclaración",
        )
    )
    assert notification is not None
    assert notification.usuario.email == "estudiante1@example.com"
    assert detalle_interno not in notification.mensaje


def test_gestion_interna_no_genera_aviso_para_el_estudiante(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    estudiante_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "estudiante1@example.com")
    )
    antes = db.scalar(
        select(func.count(Notificacion.id)).where(
            Notificacion.usuario_id == estudiante_id
        )
    )

    response = client.post(
        f"/api/solicitudes/{request_case['id']}/gestiones",
        json={
            "version": request_case["version"],
            "detalle": "Nota estrictamente interna de coordinación.",
        },
    )

    assert response.status_code == 200, response.text
    despues = db.scalar(
        select(func.count(Notificacion.id)).where(
            Notificacion.usuario_id == estudiante_id
        )
    )
    assert despues == antes


def test_api_lista_solo_avisos_propios_y_permite_marcar_lectura(
    client: TestClient,
    db: Session,
) -> None:
    create_as_student(client, db)
    login(client, "coord1@example.com", "clave-coord-1")

    inbox = client.get("/api/notificaciones")

    assert inbox.status_code == 200
    payload = inbox.json()
    assert payload["no_leidas"] == 1
    assert len(payload["items"]) == 1
    notification_id = payload["items"][0]["id"]

    marked = client.post(f"/api/notificaciones/{notification_id}/lectura")
    assert marked.status_code == 200
    assert marked.json()["leida_en"] is not None
    assert client.get("/api/notificaciones").json()["no_leidas"] == 0

    login(client, "coord2@example.com", "clave-coord-2")
    assert client.post(f"/api/notificaciones/{notification_id}/lectura").status_code == 404
    assert client.get("/api/notificaciones").json()["items"] == []


def test_fallo_smtp_no_revierte_solicitud_evento_ni_notificacion(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "email_mode", "mailpit")

    def fail_email(**kwargs) -> None:
        raise OSError("servidor SMTP de prueba no disponible")

    monkeypatch.setattr(notification_service, "enviar_correo", fail_email)
    request_case = create_as_student(client, db)

    assert db.get(Solicitud, request_case["id"]) is not None
    assert db.scalar(
        select(func.count(EventoSolicitud.id)).where(
            EventoSolicitud.solicitud_id == request_case["id"]
        )
    ) == 1
    notification = db.scalar(
        select(Notificacion).where(Notificacion.solicitud_id == request_case["id"])
    )
    assert notification is not None
    assert notification.email_estado == EstadoEntregaCorreo.ERROR
    assert notification.email_intentos == 1
    assert "SMTP de prueba" in (notification.email_ultimo_error or "")


def test_transportador_recibe_solo_el_resumen_seguro(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "email_mode", "mailpit")
    sent: list[dict] = []

    def fake_email(**kwargs) -> None:
        sent.append(kwargs)

    monkeypatch.setattr(notification_service, "enviar_correo", fake_email)
    create_as_student(client, db)

    assert len(sent) == 1
    assert sent[0]["destinatario"] == "coord1@example.com"
    assert sent[0]["asunto"] == "Nueva solicitud recibida"
    assert "Necesito esta materia" not in sent[0]["mensaje"]
    assert sent[0]["message_id"].startswith("<notificacion-")


def test_reintento_reutiliza_la_notificacion_y_no_duplica_el_envio(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "email_mode", "mailpit")

    def fail_email(**kwargs) -> None:
        raise OSError("fallo inicial")

    monkeypatch.setattr(notification_service, "enviar_correo", fail_email)
    request_case = create_as_student(client, db)
    notification = db.scalar(
        select(Notificacion).where(Notificacion.solicitud_id == request_case["id"])
    )
    assert notification.email_estado == EstadoEntregaCorreo.ERROR

    sent: list[dict] = []
    monkeypatch.setattr(
        notification_service,
        "enviar_correo",
        lambda **kwargs: sent.append(kwargs),
    )

    assert notification_service.reintentar_entregas_pendientes(db) == 1
    db.refresh(notification)
    assert notification.email_estado == EstadoEntregaCorreo.ENVIADO
    assert notification.email_intentos == 2
    assert len(sent) == 1
    assert db.scalar(select(func.count(Notificacion.id))) == 1
    assert notification_service.reintentar_entregas_pendientes(db) == 0
    assert len(sent) == 1


@pytest.mark.skipif(
    not settings.mailpit_api_url,
    reason="MAILPIT_API_URL no está configurado",
)
def test_integracion_smtp_mailpit_y_api(
    client: TestClient,
    db: Session,
) -> None:
    marker = uuid.uuid4().hex[:10]
    original_prefix = settings.email_subject_prefix
    settings.email_subject_prefix = f"[Mailpit {marker}]"
    try:
        create_as_student(client, db)
        response = httpx.get(
            f"{settings.mailpit_api_url.rstrip('/')}/api/v1/messages",
            timeout=5,
        )
    finally:
        settings.email_subject_prefix = original_prefix

    assert response.status_code == 200
    messages = response.json()["messages"]
    assert any(marker in message["Subject"] for message in messages)
