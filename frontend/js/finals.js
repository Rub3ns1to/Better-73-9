/** Controlador del Acto 3: Finales al mejor de 7 (2-2-1-1-1), partido a partido, boxscores y MVP. */

import { simulateFinals } from "/js/api.js";
import { getCurrentLang, t } from "/js/i18n.js";
import {
  getLineupIds,
  getSelectedBoss,
  isLineupComplete,
  markBossDefeated,
  state,
  unlockBoss,
} from "/js/state.js";
import { escapeHtml, renderTeamPlate } from "/js/team_plates.js";

const HOME_COURTS_WHEN_USER_HCA = [true, true, false, false, true, false, true];
const OUTCOME_KEYS = ["4-0", "4-1", "4-2", "4-3", "3-4", "2-4", "1-4", "0-4"];

let dom = {};
let initialized = false;
let errorMessage = "";
let callbacks = {};
let autoplayTimer = null;
let boxscoreMode = "game"; // "game" | "series"

function formatSigned(val, decimals = 1) {
  const num = Number(val || 0);
  const sign = num > 0 ? "+" : "";
  return `${sign}${num.toFixed(decimals)}`;
}

export function stopFinalsAutoplay() {
  if (autoplayTimer) {
    clearInterval(autoplayTimer);
    autoplayTimer = null;
  }
  state.finalsAutoPlaying = false;
}

function checkUnlockAfterReveal() {
  const f = state.finalsResult;
  if (!f) return;
  if (state.finalsRevealedGames >= f.games.length) {
    if (f.winner === "user") {
      markBossDefeated(f.boss_id);
    }
    if (f.unlocked_boss_id) {
      unlockBoss(f.unlocked_boss_id);
    }
  }
}

function getRevealedScore() {
  const f = state.finalsResult;
  if (!f) return { userWins: 0, bossWins: 0 };
  if (state.finalsRevealedGames <= 0) return { userWins: 0, bossWins: 0 };
  const lastGame = f.games[Math.min(state.finalsRevealedGames, f.games.length) - 1];
  return {
    userWins: lastGame.series_user_wins,
    bossWins: lastGame.series_boss_wins,
  };
}

function renderErrorBanner() {
  if (!dom.errorBanner) return;
  if (errorMessage) {
    dom.errorBanner.textContent = errorMessage;
    dom.errorBanner.classList.remove("hidden");
  } else {
    dom.errorBanner.classList.add("hidden");
  }
}

function renderScoreboardAndActions(f) {
  const revealed = state.finalsRevealedGames;
  const totalGames = f.games.length;
  const isComplete = revealed >= totalGames && totalGames > 0;
  const { userWins, bossWins } = getRevealedScore();
  const boss = getSelectedBoss();
  const bossSub = boss ? boss.season_label : "2015-16";

  let statusText = t("finals.series_tipoff_ready");
  if (isComplete) {
    statusText =
      f.winner === "user"
        ? `${t("finals.series_champ_win")} (${userWins}-${bossWins})`
        : `${t("finals.series_champ_loss")} (${bossWins}-${userWins})`;
  } else if (revealed > 0) {
    if (userWins === bossWins) {
      statusText = `${t("finals.series_tied")} (${userWins}-${bossWins})`;
    } else if (userWins > bossWins) {
      statusText = `${t("finals.user_team_name")} ${t("finals.series_leads")} ${userWins}-${bossWins}`;
    } else {
      statusText = `${f.boss_name} ${t("finals.series_leads")} ${bossWins}-${userWins}`;
    }
  }

  const hcaBadge = f.user_has_home_court
    ? `<span class="rounded-full border border-emerald-400/50 bg-emerald-950/60 px-2.5 py-0.5 text-[11px] font-bold text-emerald-200">${escapeHtml(t("finals.hca_user"))}</span>`
    : `<span class="rounded-full border border-amber-400/40 bg-[#06152b] px-2.5 py-0.5 text-[11px] font-bold text-[#fde68a]">${escapeHtml(t("finals.hca_boss"))}</span>`;

  let actionBarHtml = "";
  if (!isComplete) {
    const nextNum = revealed + 1;
    actionBarHtml = `
      <div class="mt-4 flex flex-wrap items-center justify-center gap-2.5 border-t border-white/15 pt-4">
        <button
          id="btn-finals-next-game"
          type="button"
          class="btn-oakland rounded-xl px-5 py-2.5 font-display text-sm font-bold tracking-wider uppercase"
        >
          ${escapeHtml(t("finals.btn_play_game"))} ${nextNum}
        </button>
        <button
          id="btn-finals-autoplay"
          type="button"
          class="rounded-xl border border-[#f5a60b] bg-[#06152b] px-4 py-2.5 text-xs font-bold tracking-wider text-[#fde68a] uppercase transition hover:bg-[#f5a60b] hover:text-[#09203f]"
        >
          ${escapeHtml(state.finalsAutoPlaying ? t("finals.btn_pause") : t("finals.btn_autoplay"))}
        </button>
        <button
          id="btn-finals-sim-all"
          type="button"
          class="rounded-xl border border-white/25 bg-[#06152b] px-4 py-2.5 text-xs font-bold tracking-wider text-white uppercase transition hover:border-white"
        >
          ${escapeHtml(t("finals.btn_sim_all"))}
        </button>
      </div>
    `;
  } else {
    const mvp = f.mvp;
    const mvpTeamLabel = mvp.team === "user" ? t("finals.user_team_name") : f.boss_name;
    const unlockBadge =
      f.unlocked_boss_id === "gsw-2017"
        ? `<span class="mt-2 inline-block rounded-full border border-amber-300/60 bg-[#c9362b] px-3 py-0.5 text-[11px] font-bold text-white">${escapeHtml(t("finals.unlocked_nightmare"))}</span>`
        : f.boss_id === "gsw-2017" && f.winner === "user"
        ? `<span class="mt-2 inline-block rounded-full border border-amber-300/60 bg-emerald-700 px-3 py-0.5 text-[11px] font-bold text-white">${escapeHtml(t("finals.nightmare_conquered"))}</span>`
        : "";

    const challengeNightmareBtn =
      f.boss_id === "gsw-2016" && f.winner === "user"
        ? `
          <button
            id="btn-challenge-nightmare"
            type="button"
            class="btn-nightmare rounded-xl px-4 py-2.5 text-xs font-bold tracking-wider uppercase"
          >
            ${escapeHtml(t("finals.btn_challenge_nightmare"))}
          </button>
        `
        : "";

    actionBarHtml = `
      <div class="mvp-banner mt-4 rounded-xl border border-[#f5a60b]/60 bg-[#06152b] p-4">
        <div class="flex flex-wrap items-center justify-between gap-4">
          <div>
            <span class="text-[10px] font-bold tracking-widest text-[#f5a60b] uppercase">${escapeHtml(t("finals.mvp_label"))}</span>
            <p class="font-display text-2xl font-bold text-white uppercase">${escapeHtml(mvp.name)}</p>
            <p class="text-xs font-semibold text-[#fde68a]">
              ${escapeHtml(mvpTeamLabel)} · ${mvp.ppg.toFixed(1)} PTS · ${mvp.rpg.toFixed(1)} REB · ${mvp.apg.toFixed(1)} AST
            </p>
            ${unlockBadge}
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <button
              id="btn-open-chronicle"
              type="button"
              class="btn-oakland inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-xs font-bold tracking-wider uppercase"
            >
              <span>${escapeHtml(t("finals.btn_chronicle"))}</span>
              <span aria-hidden="true">&rarr;</span>
            </button>
            ${challengeNightmareBtn}
            <button
              id="btn-finals-rematch"
              type="button"
              class="rounded-xl border border-[#f5a60b] bg-[#09203f] px-4 py-2.5 text-xs font-bold tracking-wider text-[#fde68a] uppercase transition hover:bg-[#f5a60b] hover:text-[#09203f]"
            >
              ${escapeHtml(t("finals.btn_rematch"))}
            </button>
            <button
              id="btn-finals-new-draft"
              type="button"
              class="rounded-xl border border-white/25 bg-[#09203f] px-4 py-2.5 text-xs font-bold tracking-wider text-white uppercase transition hover:border-white"
            >
              ${escapeHtml(t("finals.btn_new_draft"))}
            </button>
          </div>
        </div>
      </div>
    `;
  }

  return `
    <div class="rounded-2xl border-2 border-[#f5a60b] bg-[#09203f] p-5 text-white shadow-xl">
      <div class="grid items-center gap-4 md:grid-cols-12">
        <div class="flex items-center justify-between md:col-span-4 md:justify-start md:gap-4">
          <div>
            <span class="block text-[10px] font-bold tracking-widest text-[#fde68a] uppercase">OAKLAND CHALLENGER</span>
            <p class="font-display text-2xl font-bold uppercase">${escapeHtml(t("finals.user_team_name"))}</p>
            <p class="text-xs text-slate-300">Eff. NR: ${formatSigned(f.user_effective_nr, 1)}</p>
          </div>
          <span class="font-display text-5xl font-bold text-[#f5a60b]">${userWins}</span>
        </div>

        <div class="text-center md:col-span-4">
          <div class="inline-flex flex-wrap items-center justify-center gap-2">
            <span class="rounded bg-white/10 px-2.5 py-0.5 text-[11px] font-bold tracking-wider text-slate-200 uppercase">${escapeHtml(t("finals.format_badge"))}</span>
            ${hcaBadge}
          </div>
          <p class="mt-2 font-display text-lg font-bold tracking-wide text-white uppercase">${escapeHtml(statusText)}</p>
        </div>

        <div class="flex items-center justify-between md:col-span-4 md:justify-end md:gap-4">
          <span class="font-display text-5xl font-bold text-white">${bossWins}</span>
          <div class="text-right">
            <div class="inline-flex items-center gap-2.5">
              <div>
                <span class="block text-[10px] font-bold tracking-widest text-slate-300 uppercase">NBA FINAL BOSS</span>
                <p class="font-display text-xl font-bold uppercase">${escapeHtml(f.boss_name)}</p>
                <p class="text-xs text-slate-300">NR: ${formatSigned(f.boss_nr, 1)}</p>
              </div>
              ${renderTeamPlate("GSW", bossSub, "sm")}
            </div>
          </div>
        </div>
      </div>

      ${actionBarHtml}
    </div>
  `;
}

function renderScheduleStrip(f) {
  const revealed = state.finalsRevealedGames;
  const totalGames = f.games.length;
  const seriesEnded = revealed >= totalGames && totalGames > 0;

  const slotsHtml = Array.from({ length: 7 }, (_, idx) => {
    const gameNum = idx + 1;
    const isUserHome = f.user_has_home_court
      ? HOME_COURTS_WHEN_USER_HCA[idx]
      : !HOME_COURTS_WHEN_USER_HCA[idx];
    const venueLabel = isUserHome ? t("finals.venue_home") : t("finals.venue_away");
    const game = f.games[idx];
    const isRevealed = Boolean(game) && idx < revealed;
    const isSelected = idx === state.finalsActiveGameIndex;

    if (isRevealed) {
      const won = game.winner === "user";
      const cls = won ? "game-slot--win" : "game-slot--loss";
      const activeCls = isSelected ? "game-slot--active" : "";
      const otBadge =
        game.ot_periods > 0
          ? `<span class="rounded bg-[#f5a60b] px-1.5 py-0.5 text-[9px] font-bold text-[#09203f]">${game.ot_periods > 1 ? game.ot_periods : ""}${escapeHtml(t("finals.ot_badge"))}</span>`
          : "";

      return `
        <button
          type="button"
          data-select-game="${idx}"
          class="game-slot ${cls} ${activeCls} rounded-xl p-3 text-left transition"
        >
          <div class="flex items-center justify-between gap-1">
            <span class="font-display text-xs font-bold uppercase">${escapeHtml(t("finals.game_prefix"))} ${gameNum}</span>
            ${otBadge}
          </div>
          <p class="mt-1 font-display text-xl font-bold">${game.user_score}-${game.boss_score}</p>
          <p class="text-[10px] font-bold tracking-wider opacity-75 uppercase">${escapeHtml(venueLabel)}</p>
        </button>
      `;
    }

    const notNeeded = seriesEnded && idx >= totalGames;
    return `
      <div class="game-slot ${notNeeded ? "game-slot--muted" : "game-slot--pending"} rounded-xl p-3 text-left">
        <span class="font-display text-xs font-bold uppercase">${escapeHtml(t("finals.game_prefix"))} ${gameNum}</span>
        <p class="mt-1 font-display text-sm font-bold uppercase opacity-70">${escapeHtml(t(notNeeded ? "finals.not_needed" : "finals.upcoming"))}</p>
        <p class="text-[10px] font-semibold tracking-wider opacity-60 uppercase">${escapeHtml(venueLabel)}</p>
      </div>
    `;
  }).join("");

  return `
    <div class="court-card rounded-2xl p-4">
      <div class="mb-3 flex items-center justify-between">
        <h3 class="font-display text-sm font-bold tracking-wider text-[#09203f] uppercase">${escapeHtml(t("finals.schedule_title"))}</h3>
        <button
          id="btn-finals-back-season"
          type="button"
          class="text-xs font-bold text-[#09203f] underline decoration-[#f5a60b] decoration-2 underline-offset-4 hover:text-[#c9362b]"
        >
          &larr; ${escapeHtml(t("finals.btn_back_season"))}
        </button>
      </div>
      <div class="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
        ${slotsHtml}
      </div>
    </div>
  `;
}

function renderBoxscoreTable(title, rows, isDecimal = false) {
  const topPts = Math.max(...rows.map((r) => Number(r.pts)), 0);
  const rowsHtml = rows
    .map((r) => {
      const isTop = Number(r.pts) === topPts && topPts > 0;
      const ptsVal = isDecimal ? Number(r.pts).toFixed(1) : r.pts;
      const rebVal = isDecimal ? Number(r.reb).toFixed(1) : r.reb;
      const astVal = isDecimal ? Number(r.ast).toFixed(1) : r.ast;
      return `
        <tr class="${isTop ? "bg-[#f5a60b]/15 font-bold" : ""}">
          <td class="py-1.5 pr-2 font-display text-xs font-bold text-[#09203f]/75">${escapeHtml(r.position)}</td>
          <td class="py-1.5 pr-2 text-xs font-semibold text-[#09203f]">${escapeHtml(r.name)}</td>
          <td class="py-1.5 text-right font-display text-xs font-bold text-[#09203f]">${ptsVal}</td>
          <td class="py-1.5 text-right text-xs text-[#09203f]/80">${rebVal}</td>
          <td class="py-1.5 text-right text-xs text-[#09203f]/80">${astVal}</td>
        </tr>
      `;
    })
    .join("");

  return `
    <div class="rounded-xl border border-[#09203f]/15 bg-white/90 p-3.5">
      <p class="mb-2 border-b border-[#09203f]/15 pb-1.5 font-display text-sm font-bold text-[#09203f] uppercase">${escapeHtml(title)}</p>
      <table class="boxscore-table w-full text-left">
        <thead>
          <tr class="border-b border-[#09203f]/15 text-[10px] font-bold tracking-wider text-[#09203f]/65 uppercase">
            <th class="pb-1 pr-2">${escapeHtml(t("finals.box_pos"))}</th>
            <th class="pb-1 pr-2">${escapeHtml(t("finals.box_player"))}</th>
            <th class="pb-1 text-right">${escapeHtml(t("finals.box_pts"))}</th>
            <th class="pb-1 text-right">${escapeHtml(t("finals.box_reb"))}</th>
            <th class="pb-1 text-right">${escapeHtml(t("finals.box_ast"))}</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-[#09203f]/10">
          ${rowsHtml}
        </tbody>
      </table>
    </div>
  `;
}

function renderGameDetailsPanel(f) {
  const lang = getCurrentLang();
  const revealed = state.finalsRevealedGames;
  const isComplete = revealed >= f.games.length && f.games.length > 0;
  const boss = getSelectedBoss();
  const bossNarrative = boss?.narrative?.[lang] || boss?.narrative?.es;

  if (revealed === 0 || state.finalsActiveGameIndex < 0) {
    return `
      <div class="court-card flex h-full flex-col justify-between rounded-2xl p-5">
        <div>
          <h3 class="font-display text-xl font-bold text-[#09203f] uppercase">${escapeHtml(t("finals.pre_series_title"))}</h3>
          <p class="mt-2 text-sm leading-relaxed text-[#1e334f]">${escapeHtml(t("finals.pre_series_desc"))}</p>

          ${
            bossNarrative
              ? `
                <div class="mt-4 space-y-2.5 rounded-xl border border-[#09203f]/15 bg-white/85 p-4">
                  <div>
                    <span class="text-[10px] font-bold tracking-wider text-[#09203f]/65 uppercase">${escapeHtml(t("finals.scouting_style"))}</span>
                    <p class="text-xs font-semibold text-[#09203f]">${escapeHtml(bossNarrative.style)}</p>
                  </div>
                  <div>
                    <span class="text-[10px] font-bold tracking-wider text-[#c9362b] uppercase">${escapeHtml(t("finals.scouting_weakness"))}</span>
                    <p class="text-xs font-semibold text-[#09203f]">${escapeHtml(bossNarrative.weakness_hint)}</p>
                  </div>
                </div>
              `
              : ""
          }
        </div>
      </div>
    `;
  }

  const game = f.games[Math.min(state.finalsActiveGameIndex, revealed - 1)];
  const summary = lang === "en" ? game.summary_en : game.summary_es;
  const venueLabel = game.home_team === "user" ? t("finals.venue_home") : t("finals.venue_away");
  const showSeriesAvg = isComplete && boxscoreMode === "series";

  const tabsHtml = isComplete
    ? `
      <div class="inline-flex rounded-lg border border-[#09203f]/20 bg-white p-0.5">
        <button type="button" data-box-mode="game" class="pos-filter-btn ${!showSeriesAvg ? "active" : ""}">
          ${escapeHtml(t("finals.tab_game_boxscore"))}
        </button>
        <button type="button" data-box-mode="series" class="pos-filter-btn ${showSeriesAvg ? "active" : ""}">
          ${escapeHtml(t("finals.tab_series_averages"))}
        </button>
      </div>
    `
    : "";

  const userRows = showSeriesAvg ? f.series_user_boxscore : game.user_boxscore;
  const bossRows = showSeriesAvg ? f.series_boss_boxscore : game.boss_boxscore;

  return `
    <div class="court-card rounded-2xl p-5">
      <div class="flex flex-wrap items-center justify-between gap-2 border-b border-[#09203f]/15 pb-3">
        <div>
          <div class="flex items-center gap-2">
            <h3 class="font-display text-xl font-bold text-[#09203f] uppercase">
              ${escapeHtml(t("finals.game_prefix"))} ${game.game_number} · ${game.user_score}-${game.boss_score}
            </h3>
            <span class="rounded bg-[#09203f]/10 px-2 py-0.5 text-[10px] font-bold text-[#09203f] uppercase">${escapeHtml(venueLabel)}</span>
          </div>
          <p class="mt-1 text-xs font-medium text-[#1e334f]">${escapeHtml(summary)}</p>
        </div>
        ${tabsHtml}
      </div>

      <div class="mt-4 grid gap-4 md:grid-cols-2">
        ${renderBoxscoreTable(t("finals.user_team_name"), userRows, showSeriesAvg)}
        ${renderBoxscoreTable(f.boss_name, bossRows, showSeriesAvg)}
      </div>
    </div>
  `;
}

function renderLasVegasOddsCard(f) {
  const userProbPct = (f.user_series_win_prob * 100).toFixed(1);
  const bossProbPct = ((1 - f.user_series_win_prob) * 100).toFixed(1);
  const edge = f.user_effective_nr - f.boss_nr;
  const actualOutcome = `${f.user_wins}-${f.boss_wins}`;
  const isComplete = state.finalsRevealedGames >= f.games.length && f.games.length > 0;
  const maxOutcomeProb = Math.max(...Object.values(f.outcome_probs || {}), 0.05);

  const outcomeRowsHtml = OUTCOME_KEYS.map((key) => {
    const prob = Number(f.outcome_probs?.[key] || 0);
    const pct = (prob * 100).toFixed(1);
    const barPct = Math.round((prob / maxOutcomeProb) * 100);
    const isUserOutcome = key.startsWith("4-");
    const isActual = isComplete && key === actualOutcome;
    const barColor = isActual ? "#c9362b" : isUserOutcome ? "#15803d" : "#09203f";

    return `
      <div class="flex items-center gap-2.5 rounded-lg px-2 py-1 ${isActual ? "border border-[#c9362b]/45 bg-red-50/90" : ""}">
        <span class="w-10 shrink-0 font-display text-xs font-bold ${isUserOutcome ? "text-emerald-800" : "text-[#09203f]"}">${key}</span>
        <div class="prob-bar-track h-2.5 flex-1 overflow-hidden rounded-full bg-[#09203f]/10">
          <div class="h-full rounded-full transition-all duration-300" style="width:${barPct}%;background-color:${barColor}"></div>
        </div>
        <span class="w-12 shrink-0 text-right text-xs font-bold ${isActual ? "text-[#c9362b]" : "text-[#09203f]"}">${pct}%</span>
      </div>
    `;
  }).join("");

  return `
    <div class="court-card rounded-2xl p-5">
      <div class="border-b border-[#09203f]/15 pb-3">
        <h3 class="font-display text-xl font-bold text-[#09203f] uppercase">${escapeHtml(t("finals.odds_title"))}</h3>
        <p class="text-xs text-[#09203f]/75">${escapeHtml(t("finals.odds_subtitle"))}</p>
      </div>

      <div class="mt-4 rounded-xl border border-[#09203f]/15 bg-white/90 p-3.5">
        <div class="flex items-center justify-between gap-2 text-xs font-bold">
          <span class="text-emerald-800">${escapeHtml(t("finals.user_team_name"))}: ${userProbPct}%</span>
          <span class="text-right text-[#09203f]">${escapeHtml(f.boss_name)}: ${bossProbPct}%</span>
        </div>
        <div class="mt-2 flex h-3 w-full overflow-hidden rounded-full bg-[#09203f]/15">
          <div class="h-full bg-emerald-600 transition-all duration-300" style="width:${Math.max(2, Math.min(98, f.user_series_win_prob * 100))}%"></div>
          <div class="h-full flex-1 bg-[#09203f]"></div>
        </div>

        <div class="mt-3 grid grid-cols-2 gap-2">
          <div class="stat-mini">
            <span class="stat-mini__lbl">${escapeHtml(t("finals.odds_exp_len"))}</span>
            <span class="stat-mini__val">${f.expected_series_length.toFixed(2)} G</span>
          </div>
          <div class="stat-mini">
            <span class="stat-mini__lbl">${escapeHtml(t("finals.odds_nr_edge"))}</span>
            <span class="stat-mini__val ${edge >= 0 ? "text-emerald-700" : "text-[#c9362b]"}">${formatSigned(edge, 1)} NR</span>
          </div>
        </div>
      </div>

      <div class="mt-4 rounded-xl border border-[#09203f]/15 bg-white/85 p-3.5">
        <p class="mb-2 text-[11px] font-bold tracking-wider text-[#09203f]/70 uppercase">${escapeHtml(t("finals.odds_scenarios_title"))}</p>
        <div class="space-y-1">
          ${outcomeRowsHtml}
        </div>
      </div>
    </div>
  `;
}

function renderFinalsView() {
  if (!dom.content) return;
  renderErrorBanner();

  if (state.isSimulatingFinals) {
    dom.content.innerHTML = `
      <div class="court-card flex min-h-[300px] flex-col items-center justify-center rounded-2xl p-8 text-center">
        <div class="mb-3 inline-flex h-12 w-12 animate-spin items-center justify-center rounded-full border-4 border-[#09203f]/15 border-t-[#c9362b]"></div>
        <h3 class="font-display text-2xl font-bold text-[#09203f] uppercase">${escapeHtml(t("finals.loading_title"))}</h3>
        <p class="mt-2 max-w-md text-sm text-[#1e334f]">${escapeHtml(t("finals.loading_desc"))}</p>
      </div>
    `;
    return;
  }

  const f = state.finalsResult;
  if (!f) return;

  dom.content.innerHTML = `
    ${renderScoreboardAndActions(f)}
    ${renderScheduleStrip(f)}
    <div class="grid items-start gap-5 lg:grid-cols-12">
      <div class="lg:col-span-7">
        ${renderGameDetailsPanel(f)}
      </div>
      <div class="lg:col-span-5">
        ${renderLasVegasOddsCard(f)}
      </div>
    </div>
  `;

  document.getElementById("btn-finals-next-game")?.addEventListener("click", () => {
    if (state.finalsRevealedGames < f.games.length) {
      state.finalsRevealedGames += 1;
      state.finalsActiveGameIndex = state.finalsRevealedGames - 1;
      checkUnlockAfterReveal();
      renderFinalsView();
      callbacks.onFinalsProgress?.();
    }
  });

  document.getElementById("btn-finals-autoplay")?.addEventListener("click", () => {
    if (state.finalsAutoPlaying) {
      stopFinalsAutoplay();
      renderFinalsView();
      return;
    }
    state.finalsAutoPlaying = true;
    renderFinalsView();
    autoplayTimer = setInterval(() => {
      const current = state.finalsResult;
      if (!current || state.finalsRevealedGames >= current.games.length) {
        stopFinalsAutoplay();
        checkUnlockAfterReveal();
        renderFinalsView();
        callbacks.onFinalsProgress?.();
        return;
      }
      state.finalsRevealedGames += 1;
      state.finalsActiveGameIndex = state.finalsRevealedGames - 1;
      if (state.finalsRevealedGames >= current.games.length) {
        stopFinalsAutoplay();
        checkUnlockAfterReveal();
      }
      renderFinalsView();
      callbacks.onFinalsProgress?.();
    }, 900);
  });

  document.getElementById("btn-finals-sim-all")?.addEventListener("click", () => {
    stopFinalsAutoplay();
    state.finalsRevealedGames = f.games.length;
    state.finalsActiveGameIndex = f.games.length - 1;
    checkUnlockAfterReveal();
    renderFinalsView();
    callbacks.onFinalsProgress?.();
  });

  document.getElementById("btn-open-chronicle")?.addEventListener("click", () => {
    callbacks.onOpenChronicle?.();
  });

  document.getElementById("btn-challenge-nightmare")?.addEventListener("click", () => {
    stopFinalsAutoplay();
    callbacks.onChallengeNightmare?.();
  });

  document.getElementById("btn-finals-rematch")?.addEventListener("click", () => {
    runFinalsSimulation();
  });

  document.getElementById("btn-finals-new-draft")?.addEventListener("click", () => {
    stopFinalsAutoplay();
    callbacks.onNewDraft?.();
  });

  document.getElementById("btn-finals-back-season")?.addEventListener("click", () => {
    stopFinalsAutoplay();
    callbacks.onBackToSeason?.();
  });

  dom.content.querySelectorAll("[data-select-game]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.getAttribute("data-select-game"));
      if (Number.isInteger(idx) && idx >= 0 && idx < state.finalsRevealedGames) {
        state.finalsActiveGameIndex = idx;
        boxscoreMode = "game";
        renderFinalsView();
      }
    });
  });

  dom.content.querySelectorAll("[data-box-mode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.getAttribute("data-box-mode");
      if (mode === "game" || mode === "series") {
        boxscoreMode = mode;
        renderFinalsView();
      }
    });
  });
}

export async function runFinalsSimulation() {
  if (!isLineupComplete() || state.isSimulatingFinals) return;
  stopFinalsAutoplay();
  errorMessage = "";
  boxscoreMode = "game";
  state.isSimulatingFinals = true;
  state.finalsRevealedGames = 0;
  state.finalsActiveGameIndex = -1;
  state.chronicleResult = null;
  state.chronicleLang = null;
  renderFinalsView();

  try {
    const hasHca = Boolean(state.seasonResult?.home_court_advantage);
    state.finalsResult = await simulateFinals(getLineupIds(), state.selectedBossId, hasHca);
  } catch (err) {
    errorMessage = err.message || t("finals.error_generic");
  } finally {
    state.isSimulatingFinals = false;
    renderFinalsView();
    callbacks.onFinalsReady?.();
  }
}

export function initFinalsView(cbs = {}) {
  callbacks = cbs;
  dom = {
    content: document.getElementById("finals-content"),
    errorBanner: document.getElementById("finals-error"),
  };
  initialized = true;
  renderFinalsView();
}

export function enterFinals(autoRun = false) {
  if (!initialized) return;
  if (autoRun || !state.finalsResult) {
    runFinalsSimulation();
  } else {
    renderFinalsView();
  }
}

export function rerenderFinalsForLang() {
  if (!initialized) return;
  renderFinalsView();
}
