from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./banner-simulator.db"
    manifest_path: Path = Path("config/simulation-manifest.yaml")
    api_key: str = "simulator-local-service-key"
    admin_key: str = "simulator-local-admin-key"
    demo_mode: bool = True
    provider: str = "simulator"

    model_config = SettingsConfigDict(
        env_prefix="BANNER_SIMULATOR_",
        env_file=".env",
        extra="ignore",
    )


settings = Settings()

