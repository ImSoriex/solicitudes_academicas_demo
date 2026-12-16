import pytest
from pydantic import ValidationError

from app.core.config import LOCAL_STUDENT_PASSWORD, Settings


def test_managed_postgresql_url_uses_psycopg3() -> None:
    configured = Settings(
        database_url="postgresql://demo:secret@postgres.internal:5432/solicitudes"
    )

    assert configured.database_url == (
        "postgresql+psycopg://demo:secret@postgres.internal:5432/solicitudes"
    )


def test_public_demo_rejects_local_passwords_and_secrets() -> None:
    with pytest.raises(ValidationError, match="DEMO_STUDENT_PASSWORD"):
        Settings(
            demo_mode=True,
            session_cookie_secure=True,
            app_public_url="https://demo.example.com",
            demo_student_password=LOCAL_STUDENT_PASSWORD,
            demo_coordinator_password="CoordinacionPublicaSegura2026#",
            demo_assistant_password="AsistenciaPublicaSegura2026#",
            session_secret="s" * 48,
            export_pseudonym_secret="p" * 48,
            banner_simulator_api_key="a" * 48,
            banner_simulator_admin_key="b" * 48,
            internal_demo_api_key="i" * 48,
        )


def test_railway_demo_requires_https_cookie_configuration() -> None:
    with pytest.raises(ValidationError, match="SESSION_COOKIE_SECURE"):
        Settings(
            demo_mode=True,
            railway_environment_name="production",
            session_cookie_secure=False,
            app_public_url="http://localhost:5173",
        )


def test_railway_demo_accepts_distinct_deployment_secrets() -> None:
    configured = Settings(
        demo_mode=True,
        railway_environment_name="production",
        session_cookie_secure=True,
        app_public_url="https://demo.example.com",
        demo_student_password="EstudiantesPublicosSeguros2026#",
        demo_coordinator_password="CoordinacionPublicaSegura2026#",
        demo_assistant_password="AsistenciaPublicaSegura2026#",
        session_secret="s" * 48,
        export_pseudonym_secret="p" * 48,
        banner_simulator_api_key="a" * 48,
        banner_simulator_admin_key="b" * 48,
        internal_demo_api_key="i" * 48,
    )

    assert configured.session_cookie_secure is True
    assert configured.railway_environment_name == "production"
