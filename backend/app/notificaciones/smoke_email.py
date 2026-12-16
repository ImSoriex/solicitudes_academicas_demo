import argparse

from email_validator import EmailNotValidError, validate_email

from app.core.config import settings
from app.notificaciones.email import destinatario_permitido, enviar_correo


def run() -> None:
    parser = argparse.ArgumentParser(
        description="Envía un correo de prueba usando la configuración activa.",
    )
    parser.add_argument("--to", required=True, help="Destinatario de prueba")
    args = parser.parse_args()

    try:
        destinatario = validate_email(
            args.to,
            check_deliverability=False,
        ).normalized
    except EmailNotValidError as error:
        raise SystemExit(f"Destinatario inválido: {error}") from error

    if settings.email_mode == "disabled":
        raise SystemExit("EMAIL_MODE está en disabled")
    if not destinatario_permitido(destinatario):
        raise SystemExit(
            "El destinatario no está permitido por EMAIL_RECIPIENT_ALLOWLIST"
        )

    enviar_correo(
        destinatario=destinatario,
        asunto="Prueba de configuración",
        mensaje=(
            "Este correo confirma que el canal configurado puede entregar "
            "mensajes del prototipo."
        ),
    )
    print("Correo de prueba aceptado por el servidor SMTP.")


if __name__ == "__main__":
    run()
