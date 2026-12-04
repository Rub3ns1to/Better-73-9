"""Tests de fase 3: draft, química explicable ML, matchup y simulación Montecarlo."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient

from backend.main import app
from backend.services.chemistry import evaluate_lineup
from backend.services.data_repository import get_repository
from backend.services.draft_service import ALL_POSITIONS, autocomplete_lineup, spin_wheel
from backend.services.matchup import evaluate_matchup
from backend.services.montecarlo import simulate_finals_series, simulate_regular_season

client = TestClient(app)

BALANCED_ALL_TIME = {
    "PG": "curryst01_GSW_2010s",
    "SG": "jordami01_CHI_1990s",
    "SF": "leonaka01_TOR_2010s",
    "PF": "greendr01_GSW_2010s",
    "C": "olajuha01_HOU_1990s",
}

OKC_2020S = {
    "PG": "gilgesh01_OKC_2020s",
    "SG": "willija06_OKC_2020s",
    "SF": "dortlu01_OKC_2020s",
    "PF": "holmgch01_OKC_2020s",
    "C": "harteis01_OKC_2020s",
}

HIGH_USG_ISO = {
    "PG": "westbru01_OKC_2010s",
    "SG": "iversal01_PHI_2000s",
    "SF": "bryanko01_LAL_2000s",
    "PF": "anthoca01_NYK_2010s",
    "C": "onealsh01_LAL_2000s",
}

NON_SHOOTERS = {
    "PG": "simmobe01_PHI_2010s",
    "SG": "derozde01_TOR_2010s",
    "SF": "butleji01_MIA_2020s",
    "PF": "antetgi01_MIL_2020s",
    "C": "goberru01_UTA_2010s",
}


def _resolve(id_map: dict[str, str]):
    repo = get_repository()
    return {pos: repo.get_stint(sid) for pos, sid in id_map.items()}


def test_draft_spin_and_autocomplete() -> None:
    repo = get_repository()
    outcome = spin_wheel(
        repo=repo,
        taken_stint_ids={"jordami01_CHI_1990s"},
        taken_player_ids={"jordami01"},
        open_positions=["PG", "SG"],
        seed=123,
    )
    assert outcome.candidates
    for cand in outcome.candidates:
        assert cand.stint.player_id != "jordami01"
        assert set(cand.eligible_positions) <= {"PG", "SG"}

    lineup, meta, _ = autocomplete_lineup(
        repo=repo,
        current_slots={"PG": "curryst01_GSW_2010s"},
        seed=99,
    )
    assert list(lineup.keys()) == list(ALL_POSITIONS)
    assert lineup["PG"].id == "curryst01_GSW_2010s"
    assert meta["PG"]["source"] == "kept"
    assert len({s.player_id for s in lineup.values()}) == 5


def test_chemistry_partial_and_calibration() -> None:
    repo = get_repository()
    boss16 = repo.get_boss("gsw-2016")
    assert boss16 is not None

    # Quinteto parcial (1 y 3 jugadores)
    p1 = evaluate_lineup({"PG": repo.get_stint("curryst01_GSW_2010s")})
    assert p1.filled_slots == 1
    assert p1.is_complete is False
    assert len(p1.pillars) == 7

    p3 = evaluate_lineup(
        {
            "PG": repo.get_stint("curryst01_GSW_2010s"),
            "SG": repo.get_stint("thompkl01_GSW_2010s"),
            "PF": repo.get_stint("greendr01_GSW_2010s"),
        }
    )
    assert p3.filled_slots == 3
    assert all(math.isfinite(pl.delta_nr) and math.isfinite(pl.score) for pl in p3.pillars)

    # Calibración comparativa
    ev_okc = evaluate_lineup(_resolve(OKC_2020S))
    ev_bal = evaluate_lineup(_resolve(BALANCED_ALL_TIME))
    ev_iso = evaluate_lineup(_resolve(HIGH_USG_ISO))
    ev_ns = evaluate_lineup(_resolve(NON_SHOOTERS))

    assert ev_okc.chemistry_score > ev_iso.chemistry_score
    assert ev_okc.chemistry_score > ev_ns.chemistry_score
    assert ev_bal.chemistry_score > ev_iso.chemistry_score
    assert ev_bal.chemistry_score > ev_ns.chemistry_score

    s_okc = simulate_regular_season(ev_okc, boss16, n_sims=600, seed=7)
    s_bal = simulate_regular_season(ev_bal, boss16, n_sims=600, seed=7)
    s_iso = simulate_regular_season(ev_iso, boss16, n_sims=600, seed=7)
    s_ns = simulate_regular_season(ev_ns, boss16, n_sims=600, seed=7)

    assert s_okc.expected_wins > s_iso.expected_wins
    assert s_okc.expected_wins > s_ns.expected_wins
    assert s_bal.expected_wins > s_iso.expected_wins
    assert s_bal.expected_wins > s_ns.expected_wins
    assert 69.0 <= s_bal.expected_wins <= 78.0

    rand_lineup, _, _ = autocomplete_lineup(repo, {}, seed=42)
    s_rand = simulate_regular_season(evaluate_lineup(rand_lineup), boss16, n_sims=600, seed=42)
    assert s_rand.expected_wins < 65.0


def test_matchup_differentiates_defensive_fit() -> None:
    repo = get_repository()
    boss16 = repo.get_boss("gsw-2016")
    assert boss16 is not None

    bal_lineup = _resolve(BALANCED_ALL_TIME)
    ev_bal = evaluate_lineup(bal_lineup)
    mu_bal = evaluate_matchup(ev_bal, bal_lineup, boss16)

    weak_perim = _resolve(
        {
            "PG": "nashst01_PHX_2000s",
            "SG": "hardeja01_HOU_2010s",
            "SF": "korveky01_ATL_2010s",
            "PF": "nowitdi01_DAL_2000s",
            "C": "jokicni01_DEN_2020s",
        }
    )
    ev_weak = evaluate_lineup(weak_perim)
    mu_weak = evaluate_matchup(ev_weak, weak_perim, boss16)

    assert mu_bal.matchup_nr_delta > mu_weak.matchup_nr_delta


def test_montecarlo_reproducibility_and_finals_rules() -> None:
    repo = get_repository()
    boss16 = repo.get_boss("gsw-2016")
    assert boss16 is not None

    bal_lineup = _resolve(BALANCED_ALL_TIME)
    ev = evaluate_lineup(bal_lineup)
    mu = evaluate_matchup(ev, bal_lineup, boss16)

    s1 = simulate_regular_season(ev, boss16, n_sims=500, seed=2025)
    s2 = simulate_regular_season(ev, boss16, n_sims=500, seed=2025)
    assert s1.wins == s2.wins
    assert s1.home_wins == s2.home_wins
    assert s1.expected_wins == s2.expected_wins

    f1 = simulate_finals_series(bal_lineup, ev, mu, boss16, user_has_home_court=True, n_sims=500, seed=555)
    f2 = simulate_finals_series(bal_lineup, ev, mu, boss16, user_has_home_court=True, n_sims=500, seed=555)
    assert [(g.user_score, g.boss_score) for g in f1.games] == [
        (g.user_score, g.boss_score) for g in f2.games
    ]
    assert f1.mvp.name == f2.mvp.name
    assert 4 <= len(f1.games) <= 7
    assert max(f1.user_wins, f1.boss_wins) == 4
    assert all(g.user_score != g.boss_score for g in f1.games)

    expected_home = ["user", "user", "boss", "boss", "user", "boss", "user"]
    for idx, game in enumerate(f1.games):
        assert game.home_team == expected_home[idx]

    # Buscar una semilla donde gane el usuario frente a gsw-2016 para validar desbloqueo
    unlocked_seen = False
    for sd in range(1, 30):
        res = simulate_finals_series(bal_lineup, ev, mu, boss16, user_has_home_court=True, n_sims=200, seed=sd)
        if res.winner == "user":
            assert res.unlocked_boss_id == "gsw-2017"
            unlocked_seen = True
            break
    assert unlocked_seen


def test_phase3_api_endpoints_and_visual_redesign() -> None:
    landing = client.get("/")
    assert landing.status_code == 200
    assert "hardwood-court" in landing.text
    assert "/css/newspaper.css" in landing.text

    es_dict = client.get("/i18n/es.json").json()
    assert "mítico 73-9 de los Golden State Warriors" in es_dict["teaser"]["headline"]

    spin = client.post("/api/draft/spin", json={"open_positions": ["PG", "SG"], "seed": 42})
    assert spin.status_code == 200
    assert len(spin.json()["candidates"]) > 0

    auto = client.post("/api/draft/autocomplete", json={"current_slots": {}, "seed": 42})
    assert auto.status_code == 200
    assert set(auto.json()["lineup"].keys()) == set(ALL_POSITIONS)

    chem = client.post(
        "/api/chemistry",
        json={"lineup": BALANCED_ALL_TIME, "boss_id": "gsw-2016"},
    )
    assert chem.status_code == 200
    chem_data = chem.json()
    assert len(chem_data["pillars"]) == 7
    assert chem_data["matchup"]["boss_id"] == "gsw-2016"

    seas = client.post(
        "/api/season/simulate",
        json={"lineup": BALANCED_ALL_TIME, "boss_id": "gsw-2016", "seed": 101},
    )
    assert seas.status_code == 200
    assert seas.json()["wins"] + seas.json()["losses"] == 82

    fin = client.post(
        "/api/finals/simulate",
        json={
            "lineup": BALANCED_ALL_TIME,
            "boss_id": "gsw-2016",
            "user_has_home_court": True,
            "seed": 101,
        },
    )
    assert fin.status_code == 200
    assert max(fin.json()["user_wins"], fin.json()["boss_wins"]) == 4
