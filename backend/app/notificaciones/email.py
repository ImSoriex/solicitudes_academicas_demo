from __future__ import annotations

import smtplib
from email.message import EmailMessage
from email.utils import parseaddr
from html import escape

from app.core.config import settings


class ConfiguracionCorreoError(RuntimeError):
    pass


def destinatarios_permitidos() -> set[str]:
    raw = settings.email_recipient_allowlist.replace(";", ",")
    return {
        address.strip().lower()
        for address in raw.split(",")
        if address.strip()
    }


def destinatario_permitido(destinatario: str) -> bool:
    if settings.email_mode == "mailpit":
        return True
    if settings.email_mode != "smtp":
        return False
    return destinatario.lower() in destinatarios_permitidos()


def _validar_configuracion() -> None:
    if settings.email_mode == "disabled":
        raise ConfiguracionCorreoError("La entrega por correo está deshabilitada")
    if not settings.smtp_host or not settings.smtp_port:
        raise ConfiguracionCorreoError("Falta configurar el servidor SMTP")
    if settings.smtp_starttls and settings.smtp_use_ssl:
        raise ConfiguracionCorreoError(
            "SMTP_STARTTLS y SMTP_USE_SSL no pueden habilitarse a la vez"
        )
    if settings.email_mode == "smtp" and not destinatarios_permitidos():
        raise ConfiguracionCorreoError(
            "EMAIL_RECIPIENT_ALLOWLIST está vacío en modo smtp"
        )
    if settings.smtp_username and not settings.smtp_password:
        raise ConfiguracionCorreoError(
            "SMTP_PASSWORD es obligatorio cuando se configura SMTP_USERNAME"
        )


def enviar_correo(
    *,
    destinatario: str,
    asunto: str,
    mensaje: str,
    enlace: str | None = None,
    message_id: str | None = None,
) -> None:
    _validar_configuracion()
    if not destinatario_permitido(destinatario):
        raise ConfiguracionCorreoError(
            "El destinatario no está incluido en EMAIL_RECIPIENT_ALLOWLIST"
        )

    email = EmailMessage()
    email["From"] = settings.email_from
    email["To"] = destinatario
    email["Subject"] = f"{settings.email_subject_prefix} {asunto}".strip()
    if message_id:
        email["Message-ID"] = message_id

    texto = mensaje
    if enlace:
        texto = f"{mensaje}\n\nAbrir caso: {enlace}"
    email.set_content(texto)

    enlace_html = ""
    if enlace:
        enlace_seguro = escape(enlace, quote=True)
        enlace_html = (
            f'<p><a href="{enlace_seguro}">Abrir el caso en la aplicación</a></p>'
        )
    email.add_alternative(
        (
            "<html><body>"
            f"<p>{escape(mensaje)}</p>"
            f"{enlace_html}"
            "<p><small>Mensaje automático del prototipo de solicitudes "
            "académicas.</small></p>"
            "</body></html>"
        ),
        subtype="html",
    )

    smtp_class = smtplib.SMTP_SSL if settings.smtp_use_ssl else smtplib.SMTP
    with smtp_class(
        settings.smtp_host,
        settings.smtp_port,
        timeout=settings.smtp_timeout_seconds,
    ) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password or "")
        smtp.send_message(email)


def dominio_message_id() -> str:
    address = parseaddr(settings.email_from)[1]
    if "@" in address:
        return address.rsplit("@", 1)[1]
    return "solicitudes.local"
