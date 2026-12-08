"""Servicio cronista retro para The Courtside Chronicle (OpenRouter estricto + fallback local)."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Literal

import httpx

from backend.config import Settings, get_settings
from backend.schemas import (
    BossInfo,
    ChronicleArticle,
    ChronicleGameRecap,
    ChronicleRequest,
    ChronicleResponse,
    ChronicleStarterLine,
    FinalsGameResult,
    LineupEvaluation,
    MatchupAnalysis,
    PlayerStint,
    Position,
)

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
ALL_POSITIONS: tuple[Position, ...] = ("PG", "SG", "SF", "PF", "C")


def _stable_seed(req: ChronicleRequest, lineup: dict[Position, PlayerStint]) -> int:
    if req.seed is not None:
        return int(req.seed)
    raw = "|".join(
        [
            f"{req.season_wins}-{req.season_losses}",
            f"{req.finals_user_wins}-{req.finals_boss_wins}",
            req.mvp.player_id,
            *(lineup[pos].id for pos in ALL_POSITIONS),
        ]
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def _pick_dramatic_game(games: list[FinalsGameResult]) -> FinalsGameResult | None:
    if not games:
        return None
    ot_games = [g for g in games if g.ot_periods > 0]
    if ot_games:
        return min(ot_games, key=lambda g: abs(g.user_score - g.boss_score))
    return min(games, key=lambda g: (abs(g.user_score - g.boss_score), -g.game_number))


def _build_starters(
    req: ChronicleRequest,
    lineup: dict[Position, PlayerStint],
) -> list[ChronicleStarterLine]:
    by_pid = {row.player_id: row for row in req.series_user_boxscore}
    starters: list[ChronicleStarterLine] = []
    for pos in ALL_POSITIONS:
        stint = lineup[pos]
        box = by_pid.get(stint.id)
        starters.append(
            ChronicleStarterLine(
                position=pos,
                name=stint.name,
                franchise=stint.franchise,
                decade=stint.decade,
                series_ppg=float(box.pts) if box else float(stint.stats.pts),
                series_rpg=float(box.reb) if box else float(stint.stats.reb),
                series_apg=float(box.ast) if box else float(stint.stats.ast),
            )
        )
    return starters


def _build_games_recap(games: list[FinalsGameResult]) -> list[ChronicleGameRecap]:
    recaps: list[ChronicleGameRecap] = []
    for g in games:
        top = g.top_user_player if g.winner == "user" else g.top_boss_player
        recaps.append(
            ChronicleGameRecap(
                game_number=g.game_number,
                home_team=g.home_team,
                user_score=g.user_score,
                boss_score=g.boss_score,
                winner=g.winner,
                ot_periods=g.ot_periods,
                top_scorer=top,
            )
        )
    return recaps


def build_fallback_article(
    req: ChronicleRequest,
    lineup: dict[Position, PlayerStint],
    evaluation: LineupEvaluation,
    matchup: MatchupAnalysis,
    boss: BossInfo,
    seed: int,
) -> ChronicleArticle:
    """Genera una crónica retro bilingüe rica sin llamadas externas."""
    lang: Literal["es", "en"] = req.lang
    user_won = req.finals_winner == "user"
    is_nightmare = boss.tier == "nightmare"
    target_wins = boss.record.wins + 1
    beat_boss_record = req.season_wins >= target_wins or req.home_court_advantage
    double_crown = beat_boss_record and user_won
    record_str = f"{req.season_wins}-{req.season_losses}"
    boss_record_str = f"{boss.record.wins}-{boss.record.losses}"
    series_str = f"{req.finals_user_wins}-{req.finals_boss_wins}"
    games_played = max(len(req.games), req.finals_user_wins + req.finals_boss_wins)
    clinch = req.games[-1] if req.games else None
    dramatic = _pick_dramatic_game(req.games)

    anchor = max(ALL_POSITIONS, key=lambda p: lineup[p].impact_score)
    anchor_player = lineup[anchor]
    top_pillar = max(evaluation.pillars, key=lambda p: p.delta_nr)
    weak_pillar = min(evaluation.pillars, key=lambda p: p.delta_nr)
    top_factor = max(matchup.factors, key=lambda f: f.delta_nr)

    if lang == "es":
        bylines = [
            "Por Redacción Central · Enviado especial a Oakland",
            "Por Crónica Histórica · Mesa de Análisis NBA",
            "Por El Observador de la Bahía · Edición Nocturna",
        ]
        byline = bylines[seed % len(bylines)]

        if is_nightmare:
            if double_crown:
                kicker = "MODO PESADILLA · ¡HAZANA INMORTAL!"
                headline = f"¡TUMBAN A LOS HAMPTONS FIVE EN {games_played} PARTIDOS!"
                subheadline = (
                    f"Tras alcanzar un {record_str} (por encima del {boss_record_str}), "
                    f"tu quinteto derrota a Curry, Kevin Durant y {boss.name} {boss.season_label} por {series_str}."
                )
                lead = (
                    f"Parecía imposible doblegar al bloque de los cuatro All-Stars con Kevin Durant y el 16-1 de Playoffs. "
                    f"Sin embargo, tras firmar un {record_str} para amarrar el factor cancha, tu quinteto impuso su ley y cerró el {series_str}"
                    + (
                        f" con un {clinch.user_score}-{clinch.boss_score} en el Partido {clinch.game_number}."
                        if clinch
                        else "."
                    )
                )
                quote = f"«Ni con Kevin Durant ni con la muerte táctica de los Hamptons Five cedió nuestra química de {evaluation.chemistry_score:.1f}.»"
            elif user_won:
                kicker = "MODO PESADILLA · ¡ASALTO EN EL ORACLE!"
                headline = f"¡CAEN LOS WARRIORS DE DURANT ({series_str})!"
                subheadline = (
                    f"Aunque cerraron en {record_str} sin ventaja de campo, tus leyendas asaltan "
                    f"el trono de {boss.name} {boss.season_label} en {games_played} duelos."
                )
                lead = (
                    f"Sin la ventaja de campo ({record_str} frente al {boss_record_str}), el reto ante los Hamptons Five exigía perfección. "
                    f"Con {anchor_player.name} al mando, tu equipo resistió cada ráfaga de Curry y Durant para sellar el {series_str}"
                    + (
                        f" tras el {clinch.user_score}-{clinch.boss_score} del Partido {clinch.game_number}."
                        if clinch
                        else "."
                    )
                )
                quote = "«Ganar sin factor cancha en la era de los Hamptons Five vale por dos campeonatos.»"
            elif beat_boss_record:
                kicker = "MODO PESADILLA · CRÓNICA FINAL"
                headline = f"BRILLANTE {record_str}, PERO LOS HAMPTONS FIVE REINAN ({req.finals_boss_wins}-{req.finals_user_wins})"
                subheadline = (
                    f"Pese a asegurar ventaja de pista en 82 partidos, {boss.name} {boss.season_label} "
                    f"sobrevivió en {games_played} duelos con su arsenal exterior."
                )
                lead = (
                    f"Alcanzar el {record_str} dio el factor cancha ante el gigante del {boss_record_str}, "
                    f"pero el poder ofensivo de Curry, Klay Thompson y Kevin Durant terminó inclinando la serie "
                    f"por {req.finals_boss_wins}-{req.finals_user_wins}."
                )
                quote = f"«El {record_str} fue titánico, pero la versión {boss.season_label} de Oakland apenas concede margen.»"
            else:
                kicker = "MODO PESADILLA · DINASTÍA IMPLACABLE"
                headline = f"LOS WARRIORS DE DURANT IMPONEN SU LEY ({req.finals_boss_wins}-{req.finals_user_wins})"
                subheadline = (
                    f"Tras un {record_str} insuficiente ante el umbral del {target_wins}W, "
                    f"{boss.name} {boss.season_label} defiende su corona en {games_played} partidos."
                )
                lead = (
                    f"Enfrentar a los Hamptons Five sin factor cancha fue escalar el Everest sin oxígeno. "
                    f"Tu quinteto compitió tras su {record_str} regular, pero Oakland cerró el pulso {req.finals_boss_wins}-{req.finals_user_wins}."
                )
                quote = f"«Con {evaluation.chemistry_score:.1f} de química plantamos cara al proyecto más letal de la década.»"
        elif double_crown:
            kicker = "EDICIÓN HISTÓRICA · DOBLETE HISTÓRICO"
            headline = (
                "INMORTALES: ¡EL QUINTETO DE LEYENDA FIRMA EL DOBLETE HISTÓRICO!"
                if games_played <= 5
                else f"¡DINASTÍA DERROCADA EN {games_played} ASALTOS!"
            )
            subheadline = (
                f"Tras pulverizar el {boss_record_str} con un {record_str} en fase regular, "
                f"tu quinteto sella las Finales por {series_str} ante {boss.name}."
            )
            lead = (
                f"Primero cayó la marca de las {boss.record.wins} victorias ({record_str}) y anoche se completó la obra en Oakland. "
                f"Con el factor cancha ganado a pulso durante 82 partidos, tu quinteto dominó el pulso definitivo "
                f"para cerrar la serie {series_str}"
                + (
                    f" tras un definitivo {clinch.user_score}-{clinch.boss_score} en el Partido {clinch.game_number}."
                    if clinch
                    else "."
                )
            )
            quote = f"«Vinimos a discutir un récord imposible y nos llevamos también el anillo con {evaluation.chemistry_score:.1f} de química.»"
        elif user_won:
            kicker = "EDICIÓN EXTRA · REBELIÓN EN LAS FINALES"
            headline = (
                f"¡GOLPE EN EL ORACLE! TUMBAN AL {boss_record_str} EN {games_played} PARTIDOS"
            )
            subheadline = (
                f"Pese a terminar {record_str} y arrancar sin ventaja de campo, "
                f"tu quinteto asalta la serie {series_str} frente a {boss.name}."
            )
            lead = (
                f"No hizo falta alcanzar las {target_wins} victorias en invierno para reinar en junio. "
                f"Pese al {record_str} y a abrir la eliminatoria en territorio hostil, el quinteto encabezado por "
                f"{anchor_player.name} ({anchor_player.franchise} {anchor_player.decade}s) impuso su ley y selló el {series_str}"
                + (
                    f" con un {clinch.user_score}-{clinch.boss_score} en el Partido {clinch.game_number}."
                    if clinch
                    else "."
                )
            )
            quote = "«Sin el factor cancha a favor, cada partido en el Oracle fue una prueba de carácter para el vestuario.»"
        elif beat_boss_record:
            kicker = "CRÓNICA DE UN ASALTO FRUSTRADO"
            headline = f"RÉCORD EN ENERO ({record_str}), CORONA PARA OAKLAND ({series_str})"
            subheadline = (
                f"Aunque superaron el {boss_record_str} en 82 partidos, {boss.name} resistió en las Finales "
                f"y retuvo el título en {games_played} duelos."
            )
            lead = (
                f"La temporada regular quedará grabada para siempre con un imponente {record_str}, "
                f"pero las Finales exigen sobrevivir al último minuto. Golden State encontró respuestas en la serie "
                f"para voltear la desventaja de campo y llevarse el trofeo por {req.finals_boss_wins}-{req.finals_user_wins}."
            )
            quote = f"«Firmamos un histórico {record_str}, pero el small-ball de {boss.name} nos cobró cada desajuste.»"
        else:
            kicker = "FINAL DE DINASTÍA · CRÓNICA ESPECIAL"
            headline = f"EL {boss_record_str} DE OAKLAND VUELVE A IMPONER SU LEY ({req.finals_boss_wins}-{req.finals_user_wins})"
            subheadline = (
                f"Tu quinteto cerró un {record_str} insuficiente para el factor cancha y cedió "
                f"en {games_played} partidos ante {boss.name}."
            )
            lead = (
                f"Sin la ventaja de campo que otorga superar las {boss.record.wins} victorias, el reto en el Oracle Arena fue cuesta arriba. "
                f"Tu bloque peleó cada posesión tras el {record_str} de temporada regular, pero {boss.name} "
                f"impuso su ritmo hasta cerrar la serie {req.finals_boss_wins}-{req.finals_user_wins}."
            )
            quote = f"«Con {evaluation.chemistry_score:.1f} de química dimos batalla, pero faltó un punto más de acierto para tumbar al campeón.»"

        dramatic_sentence = ""
        if dramatic:
            ot_note = (
                f" con {dramatic.ot_periods} prórroga{'s' if dramatic.ot_periods > 1 else ''}"
                if dramatic.ot_periods > 0
                else ""
            )
            dramatic_sentence = (
                f" El punto de inflexión llegó en el Partido {dramatic.game_number}{ot_note} "
                f"({dramatic.user_score}-{dramatic.boss_score}), donde la serie terminó de inclinarse."
            )

        tactical = (
            f"La pizarra dejó claro dónde estuvo la clave: la química del quinteto alcanzó un {evaluation.chemistry_score:.1f}/100 "
            f"(nota {evaluation.chemistry_grade}, Net Rating proyectado {evaluation.projected_nr:+.1f}). "
            f"Brilló especialmente en {top_pillar.label_es.lower()} ({top_pillar.delta_nr:+.2f} NR) y en "
            f"{top_factor.label_es.lower()} frente a los Warriors ({top_factor.delta_nr:+.2f}), "
            f"aunque {weak_pillar.label_es.lower()} ({weak_pillar.delta_nr:+.2f} NR) marcó las fases de sufrimiento.{dramatic_sentence}"
        )

        mvp_team_es = "tu quinteto" if req.mvp.team == "user" else boss.name
        mvp_para = (
            f"{req.mvp.name} fue coronado MVP de las Finales defendiendo a {mvp_team_es} tras promediar "
            f"{req.mvp.ppg:.1f} puntos, {req.mvp.rpg:.1f} rebotes y {req.mvp.apg:.1f} asistencias por noche. "
            f"En un cruce de máxima exigencia entre épocas, su regularidad sostuvo al campeón en cada cuarto decisivo."
        )

        sidebar_title = "Apuntes de pizarra"
        bullets = [
            f"Temporada 82P: {record_str} (esperado Montecarlo: {req.expected_wins:.1f}W)",
            f"Química ML: {evaluation.chemistry_score:.1f}/100 ({evaluation.chemistry_grade}) · Uso total {evaluation.total_usage:.0f}%",
            f"Factor diferencial: {top_factor.label_es} ({top_factor.delta_nr:+.2f} NR)",
        ]
        return ChronicleArticle(
            kicker=kicker,
            headline=headline,
            subheadline=subheadline,
            byline=byline,
            lead_paragraph=lead,
            tactical_paragraph=tactical,
            mvp_paragraph=mvp_para,
            pull_quote=quote,
            sidebar_title=sidebar_title,
            sidebar_bullets=bullets,
        )

    # English fallback edition
    bylines_en = [
        "By Courtside Desk · Special Dispatch from Oakland",
        "By Historical Wire · NBA Analytics Bureau",
        "By Bay Arena Correspondent · Late Edition",
    ]
    byline = bylines_en[seed % len(bylines_en)]

    if is_nightmare:
        if double_crown:
            kicker = "NIGHTMARE MODE · IMMORTAL CONQUEST"
            headline = f"HAMPTONS FIVE TOPPLED IN {games_played} AFTER {record_str} SEASON!"
            subheadline = (
                f"After beating {boss_record_str} over 82 games, your legends take down Curry, "
                f"Kevin Durant, and {boss.name} {boss.season_label} {series_str}."
            )
            lead = (
                f"Stopping four All-Stars fresh off a 16-1 playoff run looked impossible. "
                f"Yet after posting a {record_str} record for home court, your drafted squad controlled the tempo "
                f"to win {series_str}"
                + (
                    f" behind a {clinch.user_score}-{clinch.boss_score} Game {clinch.game_number} triumph."
                    if clinch
                    else "."
                )
            )
            quote = f"\"Even Kevin Durant's Hamptons Five could not crack our {evaluation.chemistry_score:.1f} chemistry.\""
        elif user_won:
            kicker = "NIGHTMARE UPSET · MIRACLE IN OAKLAND"
            headline = f"DURANT'S WARRIORS DETHRONED IN {games_played} GAMES ({series_str})!"
            subheadline = (
                f"Despite finishing {record_str} without home court, your unit shocks "
                f"{boss.name} {boss.season_label} on the Finals stage."
            )
            lead = (
                f"Facing the Hamptons Five on the road demanded flawless execution. "
                f"Anchored by {anchor_player.name} ({anchor_player.franchise} {anchor_player.decade}s), "
                f"your roster weathered Golden State's barrages to clinch {series_str}"
                + (
                    f" with a {clinch.user_score}-{clinch.boss_score} Game {clinch.game_number} win."
                    if clinch
                    else "."
                )
            )
            quote = "\"Stealing the series from the Hamptons Five without home court defies basketball gravity.\""
        elif beat_boss_record:
            kicker = "NIGHTMARE FINALS · DYNASTY SURVIVES"
            headline = f"{record_str} IN WINTER, HAMPTONS FIVE TAKE JUNE ({req.finals_boss_wins}-{req.finals_user_wins})"
            subheadline = (
                f"Though your squad locked up home court beyond {boss_record_str}, {boss.name} {boss.season_label} "
                f"prevailed in {games_played} Finals battles."
            )
            lead = (
                f"Carrying a {record_str} mark gave you Game 1 at home, yet the two-way firepower of Stephen Curry, "
                f"Klay Thompson, and Kevin Durant proved too heavy across {games_played} games ({req.finals_boss_wins}-{req.finals_user_wins})."
            )
            quote = f"\"A {record_str} sprint earned home court, but the {boss.season_label} juggernaut punished every slip.\""
        else:
            kicker = "NIGHTMARE MODE · UNTOUCHABLE JUGGERNAUT"
            headline = f"HAMPTONS FIVE REIGN IN OAKLAND ({req.finals_boss_wins}-{req.finals_user_wins})"
            subheadline = (
                f"Short of the {target_wins}-win home-court bar ({record_str}), your five fell in {games_played} "
                f"to {boss.name} {boss.season_label}."
            )
            lead = (
                f"Entering Oracle Arena without home-floor edge against the {boss.season_label} Warriors left no margin. "
                f"Your squad battled after a {record_str} campaign, but Golden State closed out {req.finals_boss_wins}-{req.finals_user_wins}."
            )
            quote = f"\"With {evaluation.chemistry_score:.1f} chemistry we threw our best punch at basketball's ultimate Nightmare.\""
    elif double_crown:
        kicker = "HISTORIC DOUBLE · COLLECTOR'S EDITION"
        headline = (
            "IMMORTAL FIVE: RECORD SHATTERED AND RING CLAIMED IN OAKLAND!"
            if games_played <= 5
            else f"DYNASTY DETHRONED IN {games_played} GAMES AFTER {target_wins}+ WIN SEASON!"
        )
        subheadline = (
            f"After topping {boss_record_str} with a {record_str} regular season, "
            f"your drafted squad finishes off {boss.name} {series_str} in the Finals."
        )
        lead = (
            f"First went the regular-season Everest ({record_str}); last night fell the Larry O'Brien trophy. "
            f"Backed by home-court advantage earned across 82 grueling games, your five-man unit dictated the pace "
            f"to lock up a {series_str} championship"
            + (
                f" with a {clinch.user_score}-{clinch.boss_score} Game {clinch.game_number} clincher."
                if clinch
                else "."
            )
        )
        quote = f"\"We came for an unbreakable record and walked away with the ring on {evaluation.chemistry_score:.1f} chemistry.\""
    elif user_won:
        kicker = "FINALS UPSET · ROAD WARRIORS"
        headline = f"ORACLE STUNNED! YOUR SQUAD TOPPLES {boss_record_str} IN {games_played}"
        subheadline = (
            f"Despite a {record_str} regular season without home-court advantage, "
            f"your starters conquer {boss.name} {series_str} on the championship stage."
        )
        lead = (
            f"You do not need {target_wins} winter wins to rule June. Even after finishing {record_str} and starting the Finals "
            f"on the road, a unit anchored by {anchor_player.name} ({anchor_player.franchise} {anchor_player.decade}s) "
            f"stormed Oakland to seal the {series_str} upset"
            + (
                f" behind a {clinch.user_score}-{clinch.boss_score} triumph in Game {clinch.game_number}."
                if clinch
                else "."
            )
        )
        quote = "\"Starting without home court only sharpened our locker-room resolve when every possession counted.\""
    elif beat_boss_record:
        kicker = "HEARTBREAK IN JUNE · SPLIT VERDICT"
        headline = f"REGULAR-SEASON KINGS ({record_str}), OAKLAND KEEPS CROWN ({req.finals_boss_wins}-{req.finals_user_wins})"
        subheadline = (
            f"After breaking {boss_record_str} over 82 games, your roster fell short in {games_played} Finals "
            f"battles against {boss.name}."
        )
        lead = (
            f"The {record_str} marathon will echo forever in the record books, yet playoff basketball bends to ruthless "
            f"execution. Golden State weathered the road atmosphere and flipped the series to retain its crown "
            f"{req.finals_boss_wins}-{req.finals_user_wins}."
        )
        quote = f"\"A historic {record_str} campaign was not quite enough to survive {boss.name}'s championship surge.\""
    else:
        kicker = "FINALS DISPATCH · DYNASTY HOLDS"
        headline = f"GOLDEN STATE'S {boss_record_str} MACHINE PREVAILS ({req.finals_boss_wins}-{req.finals_user_wins})"
        subheadline = (
            f"Following a {record_str} finish short of home court, your legends fell in {games_played} games "
            f"to {boss.name}."
        )
        lead = (
            f"Without the home-floor cushion of {target_wins} regular-season victories, the climb at Oracle Arena proved steep. "
            f"Your five traded punches from start to finish, yet {boss.name} closed out the Best-of-7 series "
            f"{req.finals_boss_wins}-{req.finals_user_wins}."
        )
        quote = f"\"Our {evaluation.chemistry_score:.1f} chemistry kept us fighting, even if the defending champions held the edge.\""

    dramatic_en = ""
    if dramatic:
        ot_en = f" in {dramatic.ot_periods}OT" if dramatic.ot_periods > 0 else ""
        dramatic_en = (
            f" The hinge moment arrived in Game {dramatic.game_number}{ot_en} "
            f"({dramatic.user_score}-{dramatic.boss_score}), which swung the series momentum."
        )

    tactical = (
        f"On the chalkboard, the lineup posted a {evaluation.chemistry_score:.1f}/100 chemistry index "
        f"(Grade {evaluation.chemistry_grade}, {evaluation.projected_nr:+.1f} projected Net Rating). "
        f"Its sharpest edge came from {top_pillar.label_en.lower()} ({top_pillar.delta_nr:+.2f} NR) and "
        f"{top_factor.label_en.lower()} ({top_factor.delta_nr:+.2f} NR vs. Warriors), "
        f"while {weak_pillar.label_en.lower()} ({weak_pillar.delta_nr:+.2f} NR) remained the main pressure point.{dramatic_en}"
    )

    mvp_team_en = "your squad" if req.mvp.team == "user" else boss.name
    mvp_para = (
        f"{req.mvp.name} earned Finals MVP honors representing {mvp_team_en} after averaging "
        f"{req.mvp.ppg:.1f} PPG, {req.mvp.rpg:.1f} RPG, and {req.mvp.apg:.1f} APG across the series, "
        f"delivering the defining plays whenever the title hung in the balance."
    )

    sidebar_title = "Chalkboard Notes"
    bullets = [
        f"82-Game Record: {record_str} (Monte Carlo mean: {req.expected_wins:.1f}W)",
        f"ML Chemistry: {evaluation.chemistry_score:.1f}/100 ({evaluation.chemistry_grade}) · Usage {evaluation.total_usage:.0f}%",
        f"Key Series Edge: {top_factor.label_en} ({top_factor.delta_nr:+.2f} NR)",
    ]
    return ChronicleArticle(
        kicker=kicker,
        headline=headline,
        subheadline=subheadline,
        byline=byline,
        lead_paragraph=lead,
        tactical_paragraph=tactical,
        mvp_paragraph=mvp_para,
        pull_quote=quote,
        sidebar_title=sidebar_title,
        sidebar_bullets=bullets,
    )


def _extract_json_object(raw_text: str) -> dict[str, object]:
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()
    elif not text.startswith("{"):
        brace_match = re.search(r"(\{.*\})", text, flags=re.DOTALL)
        if brace_match:
            text = brace_match.group(1).strip()
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("JSON root must be an object")
    return parsed


async def _call_openrouter_article(
    settings: Settings,
    facts: dict[str, object],
    lang: Literal["es", "en"],
) -> tuple[ChronicleArticle | None, str | None]:
    lang_name = "Spanish (es)" if lang == "es" else "English (en)"
    system_prompt = (
        "You are the lead beat writer for a classic 1946-style NBA newspaper called "
        "'The Courtside Chronicle'. Write ONLY a single valid JSON object (no markdown, no commentary) "
        f"in {lang_name}. Ground every statistic, player name, and score strictly in the provided JSON facts."
    )
    user_prompt = (
        "Return a JSON object with exact keys: "
        "kicker, headline, subheadline, byline, lead_paragraph, tactical_paragraph, "
        "mvp_paragraph, pull_quote, sidebar_title, sidebar_bullets (array of 3 short strings). "
        f"Facts:\n{json.dumps(facts, ensure_ascii=False)}"
    )

    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "X-Title": "Better than 73-9",
    }
    body = {
        "model": settings.openrouter_model,
        "temperature": 0.7,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as client:
            resp = await client.post(OPENROUTER_CHAT_URL, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
    except httpx.TimeoutException:
        return None, "timeout"
    except (httpx.HTTPError, ValueError):
        return None, "api_error"

    try:
        content = data["choices"][0]["message"]["content"]
        parsed = _extract_json_object(str(content))
        article = ChronicleArticle.model_validate(parsed)
        if any(not b.strip() for b in article.sidebar_bullets):
            return None, "validation_error"
        return article, None
    except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValueError):
        return None, "invalid_json"
    except Exception:
        return None, "validation_error"


async def generate_chronicle(
    req: ChronicleRequest,
    lineup: dict[Position, PlayerStint],
    evaluation: LineupEvaluation,
    matchup: MatchupAnalysis,
    boss: BossInfo,
    settings: Settings | None = None,
) -> ChronicleResponse:
    """Genera la portada completa de The Courtside Chronicle (OpenRouter + fallback)."""
    cfg = settings or get_settings()
    seed = _stable_seed(req, lineup)
    edition_num = 1946 + (seed % 900)

    edition_date = (
        "EDICIÓN EXTRA · JUNIO DE LEYENDA"
        if req.lang == "es"
        else "EXTRA EDITION · FINALS DISPATCH"
    )
    price_label = "PRECIO: $0.50" if req.lang == "es" else "PRICE: $0.50"

    starters = _build_starters(req, lineup)
    games_recap = _build_games_recap(req.games)

    article: ChronicleArticle | None = None
    source: Literal["openrouter", "fallback"] = "fallback"
    model_used: str | None = None
    fallback_reason: str | None = "no_api_key"

    if cfg.has_openrouter_api_key:
        facts = {
            "boss": f"{boss.name} {boss.season_label} ({boss.record.wins}-{boss.record.losses})",
            "season_record": f"{req.season_wins}-{req.season_losses}",
            "beat_73_9": req.beat_73_9,
            "home_court_advantage": req.home_court_advantage,
            "expected_wins": req.expected_wins,
            "chemistry_score": evaluation.chemistry_score,
            "chemistry_grade": evaluation.chemistry_grade,
            "projected_nr": evaluation.projected_nr,
            "finals_winner": req.finals_winner,
            "series_score": f"{req.finals_user_wins}-{req.finals_boss_wins}",
            "mvp": req.mvp.model_dump(),
            "starters": [s.model_dump() for s in starters],
            "games": [g.model_dump() for g in games_recap],
            "top_virtues": [v.title_es if req.lang == "es" else v.title_en for v in evaluation.virtues[:2]],
            "top_weaknesses": [w.title_es if req.lang == "es" else w.title_en for w in evaluation.weaknesses[:2]],
        }
        ai_article, err_reason = await _call_openrouter_article(cfg, facts, req.lang)
        if ai_article is not None:
            article = ai_article
            source = "openrouter"
            model_used = cfg.openrouter_model
            fallback_reason = None
        else:
            fallback_reason = err_reason or "fallback"

    if article is None:
        article = build_fallback_article(req, lineup, evaluation, matchup, boss, seed)

    return ChronicleResponse(
        source=source,
        model=model_used,
        fallback_reason=fallback_reason,
        lang=req.lang,
        edition_number=edition_num,
        edition_date_label=edition_date,
        price_label=price_label,
        boss_id=boss.id,
        boss_name=f"{boss.name} {boss.season_label}",
        season_record=f"{req.season_wins}-{req.season_losses}",
        beat_73_9=req.beat_73_9,
        finals_winner=req.finals_winner,
        series_score=f"{req.finals_user_wins}-{req.finals_boss_wins}",
        chemistry_score=evaluation.chemistry_score,
        chemistry_grade=evaluation.chemistry_grade,
        mvp=req.mvp,
        article=article,
        starters=starters,
        games_recap=games_recap,
    )
