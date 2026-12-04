"""Repositorio en memoria del dataset procesado NBA (carga única e índices rápidos)."""

from __future__ import annotations

import json
import unicodedata
from functools import lru_cache
from pathlib import Path

from backend.config import get_settings
from backend.schemas import (
    BossInfo,
    DatasetSummary,
    FranchiseInfo,
    PlayerStint,
    Position,
)

REQUIRED_DATA_FILES = (
    "players_decades.json",
    "franchises.json",
    "bosses.json",
)


def _normalize_text(text: str) -> str:
    """Normaliza a minúsculas y elimina tildes/diacríticos (ej. Jokić -> jokic)."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.lower().strip()


class DataRepository:
    """Carga y expone franquicias, jefes y stints jugador × franquicia × década."""

    def __init__(self, processed_dir: Path) -> None:
        self.processed_dir = processed_dir
        self._franchises: list[FranchiseInfo] = []
        self._bosses: list[BossInfo] = []
        self._stints: list[PlayerStint] = []
        self._summary: DatasetSummary | None = None

        self.franchises_by_id: dict[str, FranchiseInfo] = {}
        self.bosses_by_id: dict[str, BossInfo] = {}
        self.stints_by_id: dict[str, PlayerStint] = {}
        self.stints_by_combo: dict[tuple[str, int], list[PlayerStint]] = {}
        self.valid_combos: list[tuple[str, int]] = []
        self._normalized_names: dict[str, str] = {}

        if self.is_ready:
            self._load()

    @property
    def is_ready(self) -> bool:
        """True cuando los tres JSON principales existen en processed_dir."""
        if not self.processed_dir.exists():
            return False
        return all((self.processed_dir / name).is_file() for name in REQUIRED_DATA_FILES)

    def _load(self) -> None:
        franchises_raw = json.loads((self.processed_dir / "franchises.json").read_text(encoding="utf-8"))
        self._franchises = [FranchiseInfo.model_validate(item) for item in franchises_raw]
        self.franchises_by_id = {item.id: item for item in self._franchises}

        bosses_raw = json.loads((self.processed_dir / "bosses.json").read_text(encoding="utf-8"))
        self._bosses = [BossInfo.model_validate(item) for item in bosses_raw]
        self.bosses_by_id = {item.id: item for item in self._bosses}

        stints_raw = json.loads((self.processed_dir / "players_decades.json").read_text(encoding="utf-8"))
        self._stints = [PlayerStint.model_validate(item) for item in stints_raw]
        self._stints.sort(key=lambda s: (-s.impact_score, -s.games, s.name))

        self.stints_by_id = {}
        self.stints_by_combo = {}
        self._normalized_names = {}
        for stint in self._stints:
            self.stints_by_id[stint.id] = stint
            self._normalized_names[stint.id] = _normalize_text(stint.name)
            combo = (stint.franchise, stint.decade)
            self.stints_by_combo.setdefault(combo, []).append(stint)

        self.valid_combos = sorted(self.stints_by_combo.keys())

        summary_path = self.processed_dir / "dataset_summary.json"
        if summary_path.is_file():
            summary_raw = json.loads(summary_path.read_text(encoding="utf-8"))
            self._summary = DatasetSummary.model_validate(summary_raw)

    def list_franchises(self) -> list[FranchiseInfo]:
        return list(self._franchises)

    def list_bosses(self) -> list[BossInfo]:
        return list(self._bosses)

    def get_boss(self, boss_id: str) -> BossInfo | None:
        return self.bosses_by_id.get(boss_id)

    def get_stint(self, stint_id: str) -> PlayerStint | None:
        return self.stints_by_id.get(stint_id)

    def get_summary(self) -> DatasetSummary | None:
        return self._summary

    def query_stints(
        self,
        franchise: str | None = None,
        decade: int | None = None,
        position: Position | None = None,
        q: str | None = None,
        limit: int = 50,
    ) -> tuple[int, list[PlayerStint]]:
        """Filtra stints por franquicia, década, posición y búsqueda sin tildes."""
        norm_franchise = franchise.strip().upper() if franchise else None

        if norm_franchise is not None and decade is not None:
            pool = self.stints_by_combo.get((norm_franchise, decade), [])
        else:
            pool = self._stints
            if norm_franchise is not None:
                pool = [s for s in pool if s.franchise == norm_franchise]
            if decade is not None:
                pool = [s for s in pool if s.decade == decade]

        if position is not None:
            pool = [s for s in pool if position in s.positions]

        if q:
            norm_q = _normalize_text(q)
            if norm_q:
                pool = [s for s in pool if norm_q in self._normalized_names[s.id]]

        total = len(pool)
        return total, pool[:limit]


@lru_cache(maxsize=1)
def get_repository() -> DataRepository:
    """Devuelve el repositorio cacheado usando el directorio configurado."""
    settings = get_settings()
    return DataRepository(settings.resolved_processed_data_dir)


def clear_repository_cache() -> None:
    """Limpia la caché del repositorio (útil en tests tras regenerar datos)."""
    get_repository.cache_clear()
