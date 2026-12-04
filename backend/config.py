"""Configuración tipada de la aplicación cargada desde variables de entorno y .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = BASE_DIR / "backend"
FRONTEND_DIR = BASE_DIR / "frontend"

_PLACEHOLDER_MARKERS = (
    "your_",
    "tu_",
    "placeholder",
    "changeme",
    "sk-or-xxxx",
)


def _is_valid_secret(value: str | None) -> bool:
    """Devuelve True si la clave API existe y no es un texto de ejemplo."""
    if not value:
        return False
    cleaned = value.strip()
    if len(cleaned) < 8:
        return False
    lowered = cleaned.lower()
    return not any(marker in lowered for marker in _PLACEHOLDER_MARKERS)


class Settings(BaseSettings):
    """Ajustes de ejecución para Better than 73-9."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Better than 73-9"
    app_version: str = "0.1.0"
    app_host: str = "0.0.0.0"
    app_port: int = 8003

    openrouter_api_key: str = ""
    openrouter_model: str = "openrouter/free"
    openrouter_timeout_seconds: int = 30

    default_lang: Literal["es", "en"] = "es"

    raw_data_dir: Path = Path("data/raw")
    processed_data_dir: Path = Path("data/processed")
    models_dir: Path = Path("ml/models")

    sim_seasons: int = 5000
    sim_series: int = 10000

    def _resolve_path(self, path: Path) -> Path:
        return path if path.is_absolute() else BASE_DIR / path

    @property
    def resolved_raw_data_dir(self) -> Path:
        """Ruta absoluta al directorio de CSV crudos."""
        return self._resolve_path(self.raw_data_dir)

    @property
    def resolved_processed_data_dir(self) -> Path:
        """Ruta absoluta al directorio de datos procesados."""
        return self._resolve_path(self.processed_data_dir)

    @property
    def resolved_models_dir(self) -> Path:
        """Ruta absoluta al directorio de modelos ML."""
        return self._resolve_path(self.models_dir)

    @property
    def has_openrouter_api_key(self) -> bool:
        """Indica si hay una clave de OpenRouter utilizable."""
        return _is_valid_secret(self.openrouter_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Instancia en caché de la configuración."""
    return Settings()
