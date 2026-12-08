/** Controlador del Acto 2: Temporada regular de 82 partidos y distribución Montecarlo. */

import { simulateSeason } from "/js/api.js";
import { t } from "/js/i18n.js";
import {
  POSITIONS,
  getLineupIds,
  getSelectedBoss,
  isLineupComplete,
  state,
} from "/js/state.js";
import { escapeHtml, renderTeamPlate } from "/js/team_plates.js";

let dom = {};
let initialized = false;
let errorMessage = "";
let callbacks = {};
let countUpRaf = null;

function formatTemplate(template, vars) {
  let out = String(template || "");
  for (const [k, v] of Object.entries(vars)) {
    out = out.replaceAll(`{${k}}`, String(v));
  }
  return out;
}

function formatSigned(val, decimals = 1) {
  const num = Number(val || 0);
  const sign = num > 0 ? "+" : "";
  return `${sign}${num.toFixed(decimals)}`;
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

function renderStartingFiveStrip() {
  const ev = state.evaluation;
  const chemPill = ev
    ? `<span class="inline-flex items-center gap-1.5 rounded-md border border-[#09203f]/15 bg-[#09203f]/5 px-2.5 py-1 text-xs font-bold text-[#09203f]">
        ${escapeHtml(t("season.chem_pill_prefix"))}: ${ev.chemistry_score.toFixed(1)} (${escapeHtml(ev.chemistry_grade)})
       </span>`
    : "";

  const cardsHtml = POSITIONS.map((pos) => {
    const entry = state.lineup[pos];
    if (!entry) return "";
    const s = entry.stint;
    return `
      <div class="flex items-center gap-2 rounded-xl border border-[#09203f]/15 bg-white/90 px-2.5 py-2 shadow-sm">
        <span class="slot-pos-badge slot-pos-badge--filled">${pos}</span>
        ${renderTeamPlate(s.franchise, `${s.decade}s`, "sm")}
        <div class="min-w-0 flex-1">
          <p class="truncate font-display text-xs font-bold text-[#09203f] uppercase">${escapeHtml(s.name)}</p>
          <p class="text-[10px] font-semibold text-[#09203f]/65">${s.stats.pts.toFixed(1)} PTS · ${s.stats.ast.toFixed(1)} AST</p>
        </div>
      </div>
    `;
  }).join("");

  return `
    <div class="court-card rounded-2xl p-4">
      <div class="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[#09203f]/15 pb-2.5">
        <h2 class="font-display text-lg font-bold text-[#09203f] uppercase">${escapeHtml(t("season.starting_five_label"))}</h2>
        ${chemPill}
      </div>
      <div class="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
        ${cardsHtml}
      </div>
    </div>
  `;
}

function renderHistogramSvg(season) {
  const bins = season.histogram || [];
  if (bins.length === 0) return "";

  const width = 640;
  const height = 240;
  const padLeft = 36;
  const padRight = 18;
  const padTop = 30;
  const padBottom = 34;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const minHistW = bins[0].wins;
  const maxHistW = bins[bins.length - 1].wins;
  const minW = Math.max(0, Math.min(minHistW, season.wins, season.target_wins_for_hca) - 1);
  const maxW = Math.min(82, Math.max(maxHistW, season.wins, season.target_wins_for_hca) + 1);
  const span = Math.max(1, maxW - minW + 1);
  const barStep = plotW / span;
  const barW = Math.max(4, Math.min(18, barStep * 0.78));

  const countByWins = new Map(bins.map((b) => [b.wins, b.count]));
  const maxCount = Math.max(...bins.map((b) => b.count), 1);

  const bars = [];
  for (let w = minW; w <= maxW; w += 1) {
    const cnt = countByWins.get(w) || 0;
    const xCenter = padLeft + (w - minW + 0.5) * barStep;
    const x = xCenter - barW / 2;
    const barH = cnt > 0 ? Math.max(3, (cnt / maxCount) * plotH) : 0;
    const y = padTop + plotH - barH;
    const isUser = w === season.wins;
    const isTarget = w >= season.target_wins_for_hca;
    const fill = isUser ? "#c9362b" : isTarget ? "#f5a60b" : "#1d3b66";
    const opacity = isUser ? "1" : isTarget ? "0.92" : "0.78";

    if (cnt > 0 || isUser) {
      const drawH = isUser ? Math.max(barH, 8) : barH;
      const drawY = padTop + plotH - drawH;
      bars.push(`
        <rect x="${x.toFixed(1)}" y="${drawY.toFixed(1)}" width="${barW.toFixed(1)}" height="${drawH.toFixed(1)}" rx="2" fill="${fill}" fill-opacity="${opacity}">
          <title>${w} ${escapeHtml(t("season.mc_wins_unit"))}: ${cnt} ${escapeHtml(t("season.mc_sims_unit"))}</title>
        </rect>
      `);
    }
  }

  // Línea de corte 74 victorias (factor cancha)
  const targetX = padLeft + (season.target_wins_for_hca - minW) * barStep;
  const userX = padLeft + (season.wins - minW + 0.5) * barStep;
  const userCnt = countByWins.get(season.wins) || 0;
  const userH = userCnt > 0 ? Math.max(3, (userCnt / maxCount) * plotH) : 8;
  const userTop = padTop + plotH - userH;

  // Etiquetas eje X cada ~5-10 victorias
  const tickStep = span > 35 ? 10 : 5;
  const firstTick = Math.ceil(minW / tickStep) * tickStep;
  const xTicks = [];
  for (let w = firstTick; w <= maxW; w += tickStep) {
    const tx = padLeft + (w - minW + 0.5) * barStep;
    xTicks.push(`
      <text x="${tx.toFixed(1)}" y="${height - 10}" text-anchor="middle" font-size="10" font-weight="700" fill="#09203f" fill-opacity="0.7">${w}</text>
    `);
  }

  const labelAnchor = targetX > width - 110 ? "end" : "start";
  const labelOffset = labelAnchor === "end" ? -4 : 4;

  return `
    <svg viewBox="0 0 ${width} ${height}" class="w-full h-auto select-none" role="img" aria-label="${escapeHtml(t("season.mc_title"))}">
      <line x1="${padLeft}" y1="${padTop + plotH}" x2="${width - padRight}" y2="${padTop + plotH}" stroke="#09203f" stroke-opacity="0.2" stroke-width="1.5" />
      <line x1="${padLeft}" y1="${padTop + plotH * 0.5}" x2="${width - padRight}" y2="${padTop + plotH * 0.5}" stroke="#09203f" stroke-opacity="0.08" stroke-dasharray="4 4" />
      ${bars.join("")}
      <line x1="${targetX.toFixed(1)}" y1="${padTop - 8}" x2="${targetX.toFixed(1)}" y2="${padTop + plotH}" stroke="#b45309" stroke-width="2" stroke-dasharray="5 4" />
      <text x="${(targetX + labelOffset).toFixed(1)}" y="${padTop - 11}" text-anchor="${labelAnchor}" font-size="10" font-weight="700" fill="#92400e">
        ${escapeHtml(t("season.mc_target_label"))} (${season.target_wins_for_hca}W)
      </text>
      <circle cx="${userX.toFixed(1)}" cy="${Math.max(padTop + 6, userTop - 6).toFixed(1)}" r="4" fill="#c9362b" stroke="#ffffff" stroke-width="1.5" />
      <text x="${userX.toFixed(1)}" y="${Math.max(14, userTop - 13).toFixed(1)}" text-anchor="middle" font-size="10" font-weight="800" fill="#c9362b">
        ${season.wins}-${season.losses}
      </text>
      ${xTicks.join("")}
    </svg>
  `;
}

function animateRecordCounter(targetWins, targetLosses) {
  if (countUpRaf) {
    cancelAnimationFrame(countUpRaf);
    countUpRaf = null;
  }
  const el = document.getElementById("season-record-counter");
  if (!el) return;

  const duration = 700;
  const start = performance.now();

  const tick = (now) => {
    const progress = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - progress, 3);
    const curW = Math.round(targetWins * eased);
    const curL = Math.round(targetLosses * eased);
    el.textContent = `${curW}-${curL}`;
    if (progress < 1) {
      countUpRaf = requestAnimationFrame(tick);
    } else {
      el.textContent = `${targetWins}-${targetLosses}`;
      countUpRaf = null;
    }
  };

  countUpRaf = requestAnimationFrame(tick);
}

function renderSeasonView(animateCounter = false) {
  if (!dom.content) return;
  renderErrorBanner();

  if (state.isSimulatingSeason) {
    dom.content.innerHTML = `
      ${renderStartingFiveStrip()}
      <div class="court-card mt-5 flex min-h-[280px] flex-col items-center justify-center rounded-2xl p-8 text-center">
        <div class="mb-3 inline-flex h-12 w-12 animate-spin items-center justify-center rounded-full border-4 border-[#09203f]/15 border-t-[#c9362b]"></div>
        <h3 class="font-display text-2xl font-bold text-[#09203f] uppercase">${escapeHtml(t("season.loading_title"))}</h3>
        <p class="mt-2 max-w-md text-sm text-[#1e334f]">${escapeHtml(t("season.loading_desc"))}</p>
      </div>
    `;
    return;
  }

  const s = state.seasonResult;
  if (!s) {
    dom.content.innerHTML = renderStartingFiveStrip();
    return;
  }

  const boss = getSelectedBoss();
  const isNightmare = boss?.tier === "nightmare";
  const bossRecStr = `${s.boss_record_wins}-${82 - s.boss_record_wins}`;
  const bossLabel = boss ? `${boss.name} (${bossRecStr})` : `GSW (${bossRecStr})`;
  const hasHca = Boolean(s.home_court_advantage);
  const milestoneCls = hasHca
    ? "border-[#f5a60b] bg-emerald-950/60 text-emerald-200"
    : "border-[#c9362b]/60 bg-[#06152b] text-[#fde68a]";
  const scoreboardBorder = isNightmare ? "border-[#ef4444]" : "border-[#f5a60b]";
  const tplVars = { record: bossRecStr, target: s.target_wins_for_hca };

  dom.content.innerHTML = `
    ${renderStartingFiveStrip()}

    <div class="mt-5 grid items-stretch gap-5 lg:grid-cols-12">
      <!-- Marcador oficial 82 partidos -->
      <div class="lg:col-span-5">
        <div class="flex h-full flex-col justify-between rounded-2xl border-2 ${scoreboardBorder} bg-[#09203f] p-5 text-white shadow-xl">
          <div>
            <div class="flex items-center justify-between gap-2 border-b border-white/15 pb-3">
              <span class="text-xs font-bold tracking-wider text-[#fde68a] uppercase">${escapeHtml(t("season.scoreboard_title"))}</span>
              <span class="rounded bg-white/10 px-2.5 py-0.5 text-[11px] font-semibold text-slate-200">${escapeHtml(bossLabel)}</span>
            </div>

            <div class="mt-4 flex items-end justify-between gap-3">
              <div>
                <p id="season-record-counter" class="font-display text-5xl font-bold tracking-tight text-white sm:text-6xl">${s.wins}-${s.losses}</p>
                <p class="mt-1 text-xs font-semibold text-[#fde68a]">
                  ${escapeHtml(t("season.win_pct"))}: ${(s.win_pct * 100).toFixed(1)}% · ${escapeHtml(t("season.projected_nr"))}: ${formatSigned(s.projected_nr, 1)}
                </p>
              </div>
              <div class="rounded-xl border border-[#f5a60b]/45 bg-[#06152b] px-3 py-2 text-center">
                <span class="block text-[10px] font-bold tracking-wider text-[#fde68a] uppercase">${escapeHtml(t("season.vs_target"))}</span>
                <span class="font-display text-xl font-bold text-white">&ge; ${s.target_wins_for_hca}-${82 - s.target_wins_for_hca}</span>
              </div>
            </div>

            <div class="mt-4 grid grid-cols-2 gap-2.5">
              <div class="rounded-xl border border-white/15 bg-[#06152b] px-3 py-2.5">
                <span class="block text-[10px] font-bold tracking-wider text-slate-300 uppercase">${escapeHtml(t("season.home_record"))}</span>
                <span class="font-display text-lg font-bold text-white">${s.home_wins}-${s.home_losses}</span>
              </div>
              <div class="rounded-xl border border-white/15 bg-[#06152b] px-3 py-2.5">
                <span class="block text-[10px] font-bold tracking-wider text-slate-300 uppercase">${escapeHtml(t("season.away_record"))}</span>
                <span class="font-display text-lg font-bold text-white">${s.away_wins}-${s.away_losses}</span>
              </div>
              <div class="rounded-xl border border-white/15 bg-[#06152b] px-3 py-2.5">
                <span class="block text-[10px] font-bold tracking-wider text-slate-300 uppercase">${escapeHtml(t("season.ppg_for"))}</span>
                <span class="font-display text-lg font-bold text-[#fde68a]">${s.avg_pts_for.toFixed(1)}</span>
              </div>
              <div class="rounded-xl border border-white/15 bg-[#06152b] px-3 py-2.5">
                <span class="block text-[10px] font-bold tracking-wider text-slate-300 uppercase">${escapeHtml(t("season.ppg_against"))}</span>
                <span class="font-display text-lg font-bold text-slate-200">${s.avg_pts_against.toFixed(1)}</span>
              </div>
            </div>

            <div class="mt-4 rounded-xl border px-3.5 py-3 ${milestoneCls}">
              <p class="font-display text-sm font-bold uppercase">
                ${escapeHtml(t(hasHca ? "season.hca_unlocked_title" : "season.hca_missed_title"))}
              </p>
              <p class="mt-1 text-xs leading-relaxed opacity-90">
                ${escapeHtml(formatTemplate(t(hasHca ? "season.hca_unlocked_desc" : "season.hca_missed_desc"), tplVars))}
              </p>
            </div>
          </div>

          <div class="mt-5 space-y-2.5">
            <button
              id="btn-go-finals"
              type="button"
              class="btn-oakland flex w-full items-center justify-center gap-2 whitespace-nowrap rounded-xl px-4 py-3 font-display text-base font-bold tracking-wider uppercase"
            >
              <span>${escapeHtml(t("season.btn_go_finals"))}</span>
              <span aria-hidden="true">&rarr;</span>
            </button>

            <div class="grid grid-cols-2 gap-2">
              <button
                id="btn-resim-season"
                type="button"
                class="rounded-xl border border-white/25 bg-[#06152b] px-3 py-2 text-xs font-bold text-[#fde68a] uppercase transition hover:border-[#f5a60b] hover:text-white"
              >
                ${escapeHtml(t("season.btn_resim"))}
              </button>
              <button
                id="btn-season-back-draft"
                type="button"
                class="rounded-xl border border-white/25 bg-[#06152b] px-3 py-2 text-xs font-bold text-slate-200 uppercase transition hover:border-white hover:text-white"
              >
                ${escapeHtml(t("season.btn_back_draft"))}
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Distribución Montecarlo (N temporadas) -->
      <div class="lg:col-span-7">
        <div class="court-card flex h-full flex-col justify-between rounded-2xl p-5">
          <div>
            <div class="flex flex-wrap items-center justify-between gap-2 border-b border-[#09203f]/15 pb-3">
              <div>
                <h3 class="font-display text-xl font-bold text-[#09203f] uppercase">${escapeHtml(t("season.mc_title"))}</h3>
                <p class="text-xs text-[#09203f]/75">${escapeHtml(t("season.mc_subtitle"))}</p>
              </div>
              <span class="rounded-full border border-[#c9362b]/35 bg-[#c9362b]/10 px-3 py-1 text-xs font-bold text-[#a6281f]">
                ${escapeHtml(t("season.mc_your_season"))}: ${s.wins}-${s.losses}
              </span>
            </div>

            <div class="mt-4 rounded-xl border border-[#09203f]/12 bg-white/90 p-3">
              ${renderHistogramSvg(s)}
            </div>
          </div>

          <div class="mt-4 space-y-3">
            <div class="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              <div class="stat-mini">
                <span class="stat-mini__lbl">${escapeHtml(t("season.mc_expected_wins"))}</span>
                <span class="stat-mini__val">${s.expected_wins.toFixed(1)} <span class="text-[11px] font-semibold text-[#09203f]/65">±${s.wins_std.toFixed(1)}</span></span>
              </div>
              <div class="stat-mini">
                <span class="stat-mini__lbl">${escapeHtml(formatTemplate(t("season.mc_prob_beat"), tplVars))}</span>
                <span class="stat-mini__val text-[#c9362b]">${(s.p_beat_boss_record * 100).toFixed(1)}%</span>
              </div>
              <div class="stat-mini">
                <span class="stat-mini__lbl">${escapeHtml(t("season.mc_prob_70"))}</span>
                <span class="stat-mini__val text-emerald-700">${(s.p_70_plus * 100).toFixed(1)}%</span>
              </div>
              <div class="stat-mini">
                <span class="stat-mini__lbl">${escapeHtml(t("season.mc_percentiles"))}</span>
                <span class="stat-mini__val">${s.p10} / ${s.p50} / ${s.p90}</span>
              </div>
            </div>

            <p class="text-right text-[11px] font-medium text-[#09203f]/65">
              ${escapeHtml(t("season.mc_footer"))} · ${s.n_simulations.toLocaleString()} ${escapeHtml(t("season.mc_sims_unit"))} · Seed #${s.seed}
            </p>
          </div>
        </div>
      </div>
    </div>
  `;

  document.getElementById("btn-go-finals")?.addEventListener("click", () => {
    callbacks.onGoFinals?.();
  });
  document.getElementById("btn-resim-season")?.addEventListener("click", () => {
    runSeasonSimulation();
  });
  document.getElementById("btn-season-back-draft")?.addEventListener("click", () => {
    callbacks.onBackToDraft?.();
  });

  if (animateCounter) {
    animateRecordCounter(s.wins, s.losses);
  }
}

export async function runSeasonSimulation() {
  if (!isLineupComplete() || state.isSimulatingSeason) return;
  errorMessage = "";
  state.isSimulatingSeason = true;
  state.finalsResult = null;
  state.finalsRevealedGames = 0;
  state.finalsActiveGameIndex = -1;
  state.chronicleResult = null;
  state.chronicleLang = null;
  renderSeasonView(false);

  try {
    const result = await simulateSeason(getLineupIds(), state.selectedBossId);
    state.seasonResult = result;
  } catch (err) {
    errorMessage = err.message || t("season.error_generic");
  } finally {
    state.isSimulatingSeason = false;
    renderSeasonView(true);
    callbacks.onSeasonSimulated?.();
  }
}

export function initSeasonView(cbs = {}) {
  callbacks = cbs;
  dom = {
    content: document.getElementById("season-content"),
    errorBanner: document.getElementById("season-error"),
  };
  initialized = true;
  renderSeasonView(false);
}

export function enterSeason(autoRun = false) {
  if (!initialized) return;
  if (autoRun || !state.seasonResult) {
    runSeasonSimulation();
  } else {
    renderSeasonView(false);
  }
}

export function rerenderSeasonForLang() {
  if (!initialized) return;
  renderSeasonView(false);
}
