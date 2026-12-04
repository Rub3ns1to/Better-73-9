"""Servicio de draft por ruleta (franquicia -> década, sin comodines)."""

from __future__ import annotations

import random
from dataclasses import dataclass

from backend.schemas import FranchiseInfo, PlayerStint, Position
from backend.services.data_repository import DataRepository

ALL_POSITIONS: tuple[Position, ...] = ("PG", "SG", "SF", "PF", "C")


@dataclass(frozen=True)
class SpinCandidateItem:
    stint: PlayerStint
    eligible_positions: list[Position]


@dataclass(frozen=True)
class SpinOutcome:
    franchise: FranchiseInfo
    decade: int
    candidates: list[SpinCandidateItem]
    auto_respins: int
    seed: int


def _resolve_seed(seed: int | None) -> int:
    if seed is not None:
        return int(seed)
    return random.SystemRandom().randint(1, 2_147_483_647)


def spin_wheel(
    repo: DataRepository,
    taken_stint_ids: set[str] | list[str] | None = None,
    taken_player_ids: set[str] | list[str] | None = None,
    open_positions: list[Position] | None = None,
    used_combos: list[tuple[str, int]] | set[tuple[str, int]] | None = None,
    seed: int | None = None,
) -> SpinOutcome:
    """Gira la ruleta de franquicia y década sin comodines; re-gira si no hay válidos."""
    resolved_seed = _resolve_seed(seed)
    rng = random.Random(resolved_seed)

    taken_stints = set(taken_stint_ids or ())
    taken_players = set(taken_player_ids or ())
    open_pos_list: list[Position] = list(open_positions) if open_positions else list(ALL_POSITIONS)
    used_set = set(used_combos or ())

    franchises = [f for f in repo.list_franchises() if f.decades]
    if not franchises:
        raise ValueError("No hay franquicias con décadas disponibles en el repositorio.")

    max_attempts = 40
    for attempt in range(max_attempts):
        # Intentar evitar repetir combinación (franquicia, década) si aún quedan libres
        unused_franchises = [
            f for f in franchises if any((f.id, d) not in used_set for d in f.decades)
        ]
        pool_franchises = unused_franchises if unused_franchises else franchises
        franchise = rng.choice(pool_franchises)

        unused_decades = [d for d in franchise.decades if (franchise.id, d) not in used_set]
        pool_decades = unused_decades if unused_decades else franchise.decades
        decade = rng.choice(pool_decades)

        pool = repo.stints_by_combo.get((franchise.id, decade), [])
        candidates: list[SpinCandidateItem] = []
        for stint in pool:
            if stint.id in taken_stints or stint.player_id in taken_players:
                continue
            eligible = [pos for pos in open_pos_list if pos in stint.positions]
            if eligible:
                candidates.append(SpinCandidateItem(stint=stint, eligible_positions=eligible))

        if candidates:
            return SpinOutcome(
                franchise=franchise,
                decade=decade,
                candidates=candidates,
                auto_respins=attempt,
                seed=resolved_seed,
            )

    raise ValueError("No se encontraron candidatos elegibles tras 40 giros de ruleta.")


def autocomplete_lineup(
    repo: DataRepository,
    current_slots: dict[Position, str] | None = None,
    seed: int | None = None,
) -> tuple[dict[Position, PlayerStint], dict[str, dict[str, object]], int]:
    """Completa automáticamente los huecos libres girando la ruleta por turno."""
    resolved_seed = _resolve_seed(seed)
    rng = random.Random(resolved_seed)

    lineup: dict[Position, PlayerStint] = {}
    picks_meta: dict[str, dict[str, object]] = {}
    taken_stints: set[str] = set()
    taken_players: set[str] = set()
    used_combos: set[tuple[str, int]] = set()

    for pos, stint_id in (current_slots or {}).items():
        stint = repo.get_stint(stint_id)
        if stint is None:
            raise ValueError(f"Jugador no encontrado: {stint_id}")
        if pos not in stint.positions:
            raise ValueError(f"{stint.name} no es elegible para la posición {pos}")
        if stint.player_id in taken_players:
            raise ValueError(f"Jugador duplicado en el quinteto: {stint.name}")
        lineup[pos] = stint
        taken_stints.add(stint.id)
        taken_players.add(stint.player_id)
        used_combos.add((stint.franchise, stint.decade))
        picks_meta[pos] = {
            "source": "kept",
            "franchise": stint.franchise,
            "decade": stint.decade,
            "auto_respins": 0,
        }

    open_positions = [pos for pos in ALL_POSITIONS if pos not in lineup]
    for pos in open_positions:
        spin_seed = rng.randint(1, 2_147_483_647)
        outcome = spin_wheel(
            repo=repo,
            taken_stint_ids=taken_stints,
            taken_player_ids=taken_players,
            open_positions=[pos],
            used_combos=used_combos,
            seed=spin_seed,
        )
        eligible_for_pos = outcome.candidates[:8]
        weights = [1.0 / ((idx + 1) ** 0.7) for idx in range(len(eligible_for_pos))]
        chosen = rng.choices(eligible_for_pos, weights=weights, k=1)[0].stint

        lineup[pos] = chosen
        taken_stints.add(chosen.id)
        taken_players.add(chosen.player_id)
        used_combos.add((outcome.franchise.id, outcome.decade))
        picks_meta[pos] = {
            "source": "autocompleted",
            "franchise": outcome.franchise.id,
            "decade": outcome.decade,
            "auto_respins": outcome.auto_respins,
        }

    ordered_lineup = {pos: lineup[pos] for pos in ALL_POSITIONS}
    return ordered_lineup, picks_meta, resolved_seed
