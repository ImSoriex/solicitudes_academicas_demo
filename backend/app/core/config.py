from typing import Literal, Self

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


LOCAL_STUDENT_PASSWORD = "EstudianteDemoLocal2026#"
LOCAL_COORDINATOR_PASSWORD = "CoordinacionDemoLocal2026#"
LOCAL_ASSISTANT_PASSWORD = "AsistenciaDemoLocal2026#"


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://solicitudes:solicitudes_local@db:5432/solicitudes"
    session_secret: str = "desarrollo-local-cambiar"
    session_cookie_secure: bool = False
    app_public_url: str = "http://localhost:5173"
    railway_environment_name: str | None = None

    email_mode: Literal["disabled", "mailpit", "smtp"] = "disabled"
    email_from: str = "Solicitudes académicas <no-reply@example.com>"
    email_subject_prefix: str = "[Solicitudes]"
    email_recipient_allowlist: str = ""
    email_max_attempts: int = 3
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = False
    smtp_use_ssl: bool = False
    smtp_timeout_seconds: float = 10.0
    mailpit_api_url: str | None = None
    academic_data_max_age_hours: int = 24
    export_pseudonym_secret: str = "desarrollo-local-pseudonimos-cambiar"

    demo_mode: bool = False
    banner_provider: Literal["simulator", "real"] = "simulator"
    simulation_id: str = "tesis-demo-2026"
    synthetic_data_seed: int = 2026
    synthetic_student_count: int = 300
    seeded_request_count: int = 36
    demo_account_seed_enabled: bool = True
    demo_student_password: str = LOCAL_STUDENT_PASSWORD
    demo_coordinator_password: str = LOCAL_COORDINATOR_PASSWORD
    demo_assistant_password: str = LOCAL_ASSISTANT_PASSWORD
    simulation_manifest_path: str = "/config/simulation-manifest.yaml"

    banner_simulator_base_url: str = "http://banner-simulator:8080"
    banner_simulator_api_key: str = "simulator-local-service-key"
    banner_simulator_admin_key: str = "simulator-local-admin-key"
    banner_cache_ttl_seconds: int = 120
    banner_stale_fallback_seconds: int = 24 * 60 * 60
    banner_request_timeout_ms: int = 2500
    banner_max_retries: int = 1
    banner_circuit_failure_threshold: int = 3
    banner_circuit_open_seconds: int = 30
    internal_demo_api_key: str = "demo-local-internal-key"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgresql_driver(cls, value: object) -> object:
        """Use Psycopg 3 with URLs supplied by managed PostgreSQL services."""
        if not isinstance(value, str):
            return value
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @model_validator(mode="after")
    def reject_local_secrets_in_public_demo(self) -> Self:
        public_demo = self.demo_mode and (
            self.railway_environment_name is not None
            or self.session_cookie_secure
            or self.app_public_url.lower().startswith("https://")
        )
        if not public_demo:
            return self

        if not self.session_cookie_secure:
            raise ValueError("SESSION_COOKIE_SECURE debe ser true en la demo pública")
        if not self.app_public_url.lower().startswith("https://"):
            raise ValueError("APP_PUBLIC_URL debe utilizar HTTPS en la demo pública")

        role_passwords = {
            "DEMO_STUDENT_PASSWORD": self.demo_student_password,
            "DEMO_COORDINATOR_PASSWORD": self.demo_coordinator_password,
            "DEMO_ASSISTANT_PASSWORD": self.demo_assistant_password,
        }
        if len(set(role_passwords.values())) != len(role_passwords):
            raise ValueError("Las contraseñas demo deben ser distintas por rol")
        local_passwords = {
            LOCAL_STUDENT_PASSWORD,
            LOCAL_COORDINATOR_PASSWORD,
            LOCAL_ASSISTANT_PASSWORD,
        }
        for name, value in role_passwords.items():
            if value in local_passwords or len(value) < 16:
                raise ValueError(
                    f"{name} debe reemplazarse por un secreto de al menos 16 caracteres"
                )

        protected_values = {
            "SESSION_SECRET": (
                self.session_secret,
                "desarrollo-local-cambiar",
            ),
            "EXPORT_PSEUDONYM_SECRET": (
                self.export_pseudonym_secret,
                "desarrollo-local-pseudonimos-cambiar",
            ),
            "BANNER_SIMULATOR_API_KEY": (
                self.banner_simulator_api_key,
                "simulator-local-service-key",
            ),
            "BANNER_SIMULATOR_ADMIN_KEY": (
                self.banner_simulator_admin_key,
                "simulator-local-admin-key",
            ),
            "INTERNAL_DEMO_API_KEY": (
                self.internal_demo_api_key,
                "demo-local-internal-key",
            ),
        }
        for name, (value, local_value) in protected_values.items():
            if value == local_value or len(value) < 32:
                raise ValueError(
                    f"{name} debe reemplazarse por un secreto de al menos 32 caracteres"
                )
        return self


settings = Settings()
