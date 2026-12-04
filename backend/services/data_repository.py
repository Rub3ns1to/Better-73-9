"""Repositorio en memoria del dataset procesado NBA (carga única e índices rápidos)."""

from __future__ import annotations

import json
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

from backend.config import BASE_DIR, get_settings
from backend.schemas import (
    ArchetypeMeta,
    BossInfo,
    DatasetSummary,
    FranchiseInfo,
    PlayerStint,
    Position,
)
from ml.features import ARCHETYPE_CATALOG, ARCHETYPE_ORDER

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

    def __init__(
        self,
        processed_dir: Path,
        reports_dir: Path | None = None,
    ) -> None:
        self.processed_dir = processed_dir
        self.reports_dir = reports_dir or (BASE_DIR / "ml" / "reports")
        self._franchises: list[FranchiseInfo] = []
        self._bosses: list[BossInfo] = []
        self._stints: list[PlayerStint] = []
        self._summary: DatasetSummary | None = None
        self._archetype_counts: dict[str, int] = {name: 0 for name in ARCHETYPE_ORDER}
        self._ml_report: dict[str, Any] | None = None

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
        archetypes_path = self.processed_dir / "archetypes.json"
        archetypes_map: dict[str, dict[str, Any]] = {}
        if archetypes_path.is_file():
            archetypes_map = json.loads(archetypes_path.read_text(encoding="utf-8"))

        self._archetype_counts = {name: 0 for name in ARCHETYPE_ORDER}
        enriched_stints: list[PlayerStint] = []
        for item in stints_raw:
            arch_info = archetypes_map.get(item["id"])
            if arch_info:
                item = {
                    **item,
                    "archetype": arch_info.get("archetype"),
                    "archetype_confidence": arch_info.get("confidence"),
                    "archetype_probs": arch_info.get("probs"),
                    "pca": arch_info.get("pca"),
                }
                arch_key = item.get("archetype")
                if arch_key in self._archetype_counts:
                    self._archetype_counts[arch_key] += 1
            enriched_stints.append(PlayerStint.model_validate(item))

        self._stints = enriched_stints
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

        report_path = self.reports_dir / "ml_report.json"
        if report_path.is_file():
            self._ml_report = json.loads(report_path.read_text(encoding="utf-8"))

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

    def list_archetypes(self) -> list[ArchetypeMeta]:
        items: list[ArchetypeMeta] = []
        for arch_id in ARCHETYPE_ORDER:
            meta = ARCHETYPE_CATALOG[arch_id]
            items.append(
                ArchetypeMeta(
                    id=arch_id,
                    name_es=meta["name_es"],
                    name_en=meta["name_en"],
                    desc_es=meta["desc_es"],
                    desc_en=meta["desc_en"],
                    color=meta["color"],
                    stints_count=self._archetype_counts.get(arch_id, 0),
                )
            )
        return items

    def get_ml_report(self) -> dict[str, Any] | None:
        return self._ml_report

    def query_stints(
        self,
        franchise: str | None = None,
        decade: int | None = None,
        position: Position | None = None,
        archetype: str | None = None,
        q: str | None = None,
        limit: int = 50,
    ) -> tuple[int, list[PlayerStint]]:
        """Filtra stints por franquicia, década, posición, arquetipo y búsqueda sin tildes."""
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

        if archetype is not None:
            norm_arch = archetype.strip().lower()
            pool = [s for s in pool if s.archetype == norm_arch]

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
    return DataRepository(
        processed_dir=settings.resolved_processed_data_dir,
        reports_dir=BASE_DIR / "ml" / "reports",
    )


def clear_repository_cache() -> None:
    """Limpia la caché del repositorio (útil en tests tras regenerar datos)."""
    get_repository.cache_clear()
