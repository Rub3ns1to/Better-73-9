/** Controlador del Acto 1 (El Draft): ruleta, cartas, slots y química ML en vivo. */

import { autocompleteDraft, evaluateChemistry, spinDraft } from "/js/api.js";
import { getCurrentLang, t } from "/js/i18n.js";
import {
  POSITIONS,
  getLineupIds,
  getOpenPositions,
  getSelectedBoss,
  getTakenPlayerIds,
  getTakenStintIds,
  isLineupComplete,
  resetDraft,
  state,
} from "/js/state.js";
import { escapeHtml, renderTeamPlate } from "/js/team_plates.js";
import { FranchiseWheel, animateDecadeReel } from "/js/wheel.js";

let wheel = null;
let dom = {};
let initialized = false;
let errorMessage = "";
let draftCallbacks = {};

function normalizeSearch(text) {
  return String(text || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function formatPct(val) {
  const num = Number(val || 0) * 100;
  return `${num.toFixed(1)}%`;
}

function formatSigned(val, decimals = 1) {
  const num = Number(val || 0);
  const sign = num > 0 ? "+" : "";
  return `${sign}${num.toFixed(decimals)}`;
}

function renderControls() {
  const complete = isLineupComplete();
  const hasPendingPick = state.currentSpin !== null;
  const busy = state.isSpinning;

  if (dom.btnSpin) {
    dom.btnSpin.disabled = busy || hasPendingPick || complete;
  }
  if (dom.btnAutocomplete) {
    dom.btnAutocomplete.disabled = busy || complete;
  }
  if (dom.btnReset) {
    dom.btnReset.disabled = busy;
  }

  if (dom.activeStage) {
    dom.activeStage.classList.toggle("hidden", complete);
  }

  if (dom.spinStatusHint) {
    if (busy) {
      dom.spinStatusHint.textContent = t("draft.wheel_spinning");
    } else if (complete) {
      dom.spinStatusHint.textContent = t("draft.lineup_complete_hint");
    } else if (hasPendingPick) {
      dom.spinStatusHint.textContent = t("draft.pick_required_hint");
    } else {
      dom.spinStatusHint.textContent = t("draft.ready_to_spin_hint");
    }
  }

  if (dom.errorBanner) {
    if (errorMessage) {
      dom.errorBanner.textContent = errorMessage;
      dom.errorBanner.classList.remove("hidden");
    } else {
      dom.errorBanner.classList.add("hidden");
    }
  }
}

function renderSpinResultCard() {
  if (!dom.spinResultCard) return;
  if (!state.currentSpin) {
    dom.spinResultCard.innerHTML = `
      <div class="text-center text-xs font-medium text-[#09203f]/70 py-2">
        ${escapeHtml(t("draft.no_spin_yet"))}
      </div>
    `;
    return;
  }

  const { franchise, decade, candidates, auto_respins } = state.currentSpin;
  const oldNames = (franchise.lineage || []).filter((n) => n !== franchise.name);
  const lineageLine =
    oldNames.length > 0
      ? `<p class="mt-1 text-[11px] font-medium text-[#09203f]/70">${escapeHtml(t("draft.lineage_prefix"))}: ${escapeHtml(oldNames.join(" · "))}</p>`
      : "";
  const respinBadge =
    auto_respins > 0
      ? `<span class="mt-1 inline-block rounded bg-[#f5a60b]/25 px-2 py-0.5 text-[10px] font-bold text-[#925d00]">${escapeHtml(t("draft.auto_respin_note"))}</span>`
      : "";

  dom.spinResultCard.innerHTML = `
    <div class="flex flex-wrap items-center gap-4">
      ${renderTeamPlate(franchise.id, `${decade}s`, "lg")}
      <div class="min-w-0 flex-1">
        <p class="font-display text-xl font-bold text-[#09203f] uppercase leading-tight">${escapeHtml(franchise.name)}</p>
        <p class="mt-0.5 text-xs font-semibold text-[#c9362b]">${escapeHtml(t("draft.decade_label"))}: ${decade}s · ${candidates.length} ${escapeHtml(t("draft.eligible_suffix"))}</p>
        ${lineageLine}
        ${respinBadge}
      </div>
    </div>
  `;
}

function getFilteredCandidates() {
  if (!state.currentSpin) return [];
  const qNorm = normalizeSearch(state.filters.q);
  const posFilter = state.filters.pos;
  const sortKey = state.filters.sort;

  const filtered = state.currentSpin.candidates.filter((cand) => {
    if (posFilter !== "ALL" && !cand.eligible_positions.includes(posFilter)) {
      return false;
    }
    if (qNorm && !normalizeSearch(cand.stint.name).includes(qNorm)) {
      return false;
    }
    return true;
  });

  const sorted = [...filtered];
  sorted.sort((a, b) => {
    const sa = a.stint;
    const sb = b.stint;
    if (sortKey === "pts") return sb.stats.pts - sa.stats.pts;
    if (sortKey === "ast") return sb.stats.ast - sa.stats.ast;
    if (sortKey === "reb") return sb.stats.reb - sa.stats.reb;
    if (sortKey === "fg3_pct") return sb.stats.fg3_pct - sa.stats.fg3_pct;
    return sb.impact_score - sa.impact_score;
  });
  return sorted;
}

function renderCandidatesPanel() {
  if (!dom.candidatesContainer) return;

  if (isLineupComplete() && !state.currentSpin) {
    dom.candidatesContainer.innerHTML = `
      <div class="court-card rounded-2xl p-6 text-center">
        <div class="mx-auto mb-3 inline-flex h-12 w-12 items-center justify-center rounded-full bg-[#09203f] font-display text-lg font-bold text-[#f5a60b]">
          5/5
        </div>
        <h3 class="font-display text-2xl font-bold text-[#09203f] uppercase">${escapeHtml(t("draft.complete_title"))}</h3>
        <p class="mx-auto mt-2 max-w-md text-sm text-[#1e334f]">${escapeHtml(t("draft.complete_desc"))}</p>
      </div>
    `;
    return;
  }

  if (state.isSpinning) {
    dom.candidatesContainer.innerHTML = `
      <div class="court-card flex h-full min-h-[340px] flex-col items-center justify-center rounded-2xl p-6 text-center sm:p-8">
        <div class="mb-3 inline-flex h-12 w-12 animate-spin items-center justify-center rounded-full border-4 border-[#09203f]/15 border-t-[#c9362b]"></div>
        <p class="font-display text-2xl font-bold text-[#09203f] uppercase">${escapeHtml(t("draft.spinning_candidates_title"))}</p>
        <p class="mx-auto mt-2 max-w-md text-sm leading-relaxed text-[#1e334f]">${escapeHtml(t("draft.spinning_candidates_desc"))}</p>
      </div>
    `;
    return;
  }

  if (!state.currentSpin) {
    dom.candidatesContainer.innerHTML = `
      <div class="court-card flex h-full min-h-[340px] flex-col items-center justify-center rounded-2xl p-6 text-center sm:p-8">
        <p class="font-display text-2xl font-bold text-[#09203f] uppercase">${escapeHtml(t("draft.idle_title"))}</p>
        <p class="mx-auto mt-2 max-w-lg text-sm leading-relaxed text-[#1e334f]">${escapeHtml(t("draft.idle_desc"))}</p>
        <div class="mt-4 flex flex-wrap items-center justify-center gap-2">
          <span class="inline-flex items-center gap-2 rounded-full border border-[#c9362b]/30 bg-[#c9362b]/10 px-3 py-1 text-xs font-bold text-[#a6281f]">
            ${escapeHtml(t("draft.no_wildcard_rule"))}
          </span>
          <span class="inline-flex items-center gap-2 rounded-full border border-[#09203f]/20 bg-[#09203f]/5 px-3 py-1 text-xs font-bold text-[#09203f]">
            ${escapeHtml(t("draft.auto_spin_note"))}
          </span>
        </div>
      </div>
    `;
    return;
  }

  const { franchise, decade, candidates } = state.currentSpin;
  const openPos = getOpenPositions();
  const availablePosTabs = openPos.filter((pos) =>
    candidates.some((c) => c.eligible_positions.includes(pos))
  );
  if (state.filters.pos !== "ALL" && !availablePosTabs.includes(state.filters.pos)) {
    state.filters.pos = "ALL";
  }

  const shown = getFilteredCandidates();
  const gamesAbbr = t("draft.games_abbr");

  const posButtonsHtml = [
    `<button type="button" data-pos-filter="ALL" class="pos-filter-btn ${state.filters.pos === "ALL" ? "active" : ""}">${escapeHtml(t("draft.filter_all"))}</button>`,
    ...availablePosTabs.map(
      (pos) =>
        `<button type="button" data-pos-filter="${pos}" class="pos-filter-btn ${state.filters.pos === pos ? "active" : ""}">${pos}</button>`
    ),
  ].join("");

  const cardsHtml =
    shown.length === 0
      ? `<div class="rounded-xl border border-[#09203f]/15 bg-white/80 p-6 text-center text-sm text-[#09203f]/75">${escapeHtml(t("draft.no_matches"))}</div>`
      : shown
          .map((cand) => {
            const s = cand.stint;
            const st = s.stats;
            const histNames = (s.team_names_then || []).filter((n) => n !== franchise.name);
            const histBadge =
              histNames.length > 0
                ? `<span class="text-[11px] font-medium text-[#09203f]/65">· ${escapeHtml(histNames.join(" / "))}</span>`
                : "";
            const pickButtons = cand.eligible_positions
              .map(
                (pos) => `
                  <button
                    type="button"
                    data-pick-stint="${escapeHtml(s.id)}"
                    data-pick-pos="${pos}"
                    class="btn-pick-pos"
                  >
                    ${escapeHtml(t("draft.pick_for"))} ${pos}
                  </button>
                `
              )
              .join("");

            return `
              <article class="player-card rounded-xl p-4">
                <div class="flex flex-wrap items-start justify-between gap-3">
                  <div class="min-w-0 flex-1">
                    <h4 class="font-display text-lg font-bold text-[#09203f] uppercase">${escapeHtml(s.name)}</h4>
                    <p class="mt-0.5 text-xs font-semibold text-[#09203f]/70">
                      ${escapeHtml(s.season_span)} · ${s.games} ${escapeHtml(gamesAbbr)} · ${escapeHtml(s.positions.join("/"))} ${histBadge}
                    </p>
                  </div>
                  <div class="flex flex-wrap items-center gap-1.5">
                    ${pickButtons}
                  </div>
                </div>

                <div class="mt-3 grid grid-cols-4 gap-2 sm:grid-cols-8">
                  <div class="stat-mini"><span class="stat-mini__lbl">PTS</span><span class="stat-mini__val">${st.pts.toFixed(1)}</span></div>
                  <div class="stat-mini"><span class="stat-mini__lbl">REB</span><span class="stat-mini__val">${st.reb.toFixed(1)}</span></div>
                  <div class="stat-mini"><span class="stat-mini__lbl">AST</span><span class="stat-mini__val">${st.ast.toFixed(1)}</span></div>
                  <div class="stat-mini"><span class="stat-mini__lbl">STL</span><span class="stat-mini__val">${st.stl.toFixed(1)}</span></div>
                  <div class="stat-mini"><span class="stat-mini__lbl">BLK</span><span class="stat-mini__val">${st.blk.toFixed(1)}</span></div>
                  <div class="stat-mini"><span class="stat-mini__lbl">3P%</span><span class="stat-mini__val">${formatPct(st.fg3_pct)}</span></div>
                  <div class="stat-mini"><span class="stat-mini__lbl">TS%</span><span class="stat-mini__val">${formatPct(st.ts_pct)}</span></div>
                  <div class="stat-mini"><span class="stat-mini__lbl">USG%</span><span class="stat-mini__val">${st.usg_pct.toFixed(1)}%</span></div>
                </div>
              </article>
            `;
          })
          .join("");

  dom.candidatesContainer.innerHTML = `
    <div class="court-card rounded-2xl p-4 sm:p-5">
      <div class="flex flex-wrap items-center justify-between gap-2 border-b border-[#09203f]/15 pb-3">
        <div>
          <h3 class="font-display text-xl font-bold text-[#09203f] uppercase">
            ${escapeHtml(franchise.name)} (${decade}s)
          </h3>
          <p class="text-xs font-semibold text-[#c9362b]">
            ${shown.length} / ${candidates.length} ${escapeHtml(t("draft.candidates_count"))}
          </p>
        </div>
        <div class="flex items-center gap-2">
          <label for="candidate-sort" class="text-[11px] font-bold uppercase text-[#09203f]/70">${escapeHtml(t("draft.sort_label"))}</label>
          <select id="candidate-sort" class="rounded-lg border border-[#09203f]/25 bg-white px-2.5 py-1.5 text-xs font-semibold text-[#09203f]">
            <option value="impact" ${state.filters.sort === "impact" ? "selected" : ""}>${escapeHtml(t("draft.sort_impact"))}</option>
            <option value="pts" ${state.filters.sort === "pts" ? "selected" : ""}>PTS</option>
            <option value="ast" ${state.filters.sort === "ast" ? "selected" : ""}>AST</option>
            <option value="reb" ${state.filters.sort === "reb" ? "selected" : ""}>REB</option>
            <option value="fg3_pct" ${state.filters.sort === "fg3_pct" ? "selected" : ""}>3P%</option>
          </select>
        </div>
      </div>

      <div class="mt-3 flex flex-wrap items-center gap-2">
        <input
          id="candidate-search"
          type="search"
          value="${escapeHtml(state.filters.q)}"
          placeholder="${escapeHtml(t("draft.search_placeholder"))}"
          class="min-w-[180px] flex-1 rounded-lg border border-[#09203f]/25 bg-white px-3 py-1.5 text-xs font-medium text-[#09203f] placeholder:text-slate-400 focus:border-[#c9362b] focus:outline-none"
        />
        <div class="flex flex-wrap gap-1.5">${posButtonsHtml}</div>
      </div>

      <div class="mt-4 max-h-[430px] space-y-2.5 overflow-y-auto pr-1">
        ${cardsHtml}
      </div>
    </div>
  `;

  const searchInput = document.getElementById("candidate-search");
  if (searchInput) {
    searchInput.addEventListener("input", (e) => {
      state.filters.q = e.target.value;
      const caret = e.target.selectionStart;
      renderCandidatesPanel();
      const refocused = document.getElementById("candidate-search");
      if (refocused) {
        refocused.focus();
        if (typeof caret === "number") {
          refocused.setSelectionRange(caret, caret);
        }
      }
    });
  }

  const sortSelect = document.getElementById("candidate-sort");
  if (sortSelect) {
    sortSelect.addEventListener("change", (e) => {
      state.filters.sort = e.target.value;
      renderCandidatesPanel();
    });
  }

  dom.candidatesContainer.querySelectorAll("[data-pos-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.filters.pos = btn.getAttribute("data-pos-filter") || "ALL";
      renderCandidatesPanel();
    });
  });

  dom.candidatesContainer.querySelectorAll("[data-pick-stint]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const stintId = btn.getAttribute("data-pick-stint");
      const pos = btn.getAttribute("data-pick-pos");
      if (stintId && pos) {
        selectCandidate(stintId, pos);
      }
    });
  });
}

function renderLineupSlots() {
  if (!dom.lineupSlots) return;
  const filledCount = POSITIONS.length - getOpenPositions().length;
  if (dom.lineupProgress) {
    dom.lineupProgress.textContent = `${filledCount} / 5`;
  }

  dom.lineupSlots.innerHTML = POSITIONS.map((pos) => {
    const entry = state.lineup[pos];
    if (!entry) {
      return `
        <div class="slot-card slot-card--empty flex flex-col justify-between gap-2 rounded-xl px-3 py-2.5">
          <div class="flex items-center justify-between gap-2">
            <span class="slot-pos-badge">${pos}</span>
            <span class="text-[11px] font-semibold text-[#09203f]/55 uppercase">${escapeHtml(t("draft.slot_open"))}</span>
          </div>
          <p class="text-[11px] font-medium text-[#09203f]/40">—</p>
        </div>
      `;
    }

    const s = entry.stint;
    const st = s.stats;
    return `
      <div class="slot-card slot-card--filled flex flex-col justify-between gap-2 rounded-xl px-3 py-2.5">
        <div class="flex items-center justify-between gap-2">
          <span class="slot-pos-badge slot-pos-badge--filled">${pos}</span>
          ${renderTeamPlate(s.franchise, `${s.decade}s`, "sm")}
        </div>
        <div class="min-w-0">
          <p class="truncate font-display text-sm font-bold text-[#09203f] uppercase">${escapeHtml(s.name)}</p>
          <p class="mt-0.5 text-[11px] font-semibold text-[#09203f]/70">${st.pts.toFixed(1)} PTS · ${st.reb.toFixed(1)} REB · ${st.ast.toFixed(1)} AST</p>
        </div>
      </div>
    `;
  }).join("");
}

function renderChemistryPanel() {
  if (!dom.chemistryPanel) return;
  const lang = getCurrentLang();
  const ev = state.evaluation;

  if (dom.chemMiniPill) {
    if (ev) {
      dom.chemMiniPill.classList.remove("hidden");
      dom.chemMiniPill.classList.add("inline-flex");
      dom.chemMiniPill.textContent = `${t("draft.chemistry_score_label")}: ${ev.chemistry_score.toFixed(1)} (${ev.chemistry_grade})`;
    } else {
      dom.chemMiniPill.classList.add("hidden");
      dom.chemMiniPill.classList.remove("inline-flex");
      dom.chemMiniPill.textContent = "";
    }
  }

  if (!ev) {
    dom.chemistryPanel.innerHTML = `
      <div class="rounded-xl border border-dashed border-[#09203f]/25 bg-white/75 p-4 text-center text-xs font-medium text-[#09203f]/70">
        ${escapeHtml(t("draft.chemistry_empty"))}
      </div>
    `;
    return;
  }

  const gradeClass = `grade-badge--${String(ev.chemistry_grade || "B").toLowerCase()}`;
  const fitTotal = ev.ml_fit_delta + ev.structural_adjustment;
  const complete = Boolean(ev.matchup && isLineupComplete());

  const pillarsHtml = (ev.pillars || [])
    .map((p) => {
      const label = lang === "en" ? p.label_en : p.label_es;
      const isPositive = p.delta_nr >= 0;
      const deltaClass = isPositive ? "text-emerald-700" : "text-[#c9362b]";
      const barColor = p.score >= 65 ? "#15803d" : p.score >= 45 ? "#d97706" : "#c9362b";
      return `
        <div class="space-y-1">
          <div class="flex items-center justify-between gap-2 text-[11px]">
            <span class="font-semibold text-[#09203f]">${escapeHtml(label)}</span>
            <span class="shrink-0 font-bold ${deltaClass}">${formatSigned(p.delta_nr, 2)} NR</span>
          </div>
          <div class="h-2 w-full overflow-hidden rounded-full bg-[#09203f]/10">
            <div class="h-full rounded-full transition-all duration-300" style="width:${Math.round(p.score)}%;background-color:${barColor}"></div>
          </div>
        </div>
      `;
    })
    .join("");

  const virtuesHtml = (ev.virtues || [])
    .map((v) => {
      const title = lang === "en" ? v.title_en : v.title_es;
      const detail = lang === "en" ? v.detail_en : v.detail_es;
      return `
        <div class="rounded-lg border border-emerald-700/25 bg-emerald-50/90 px-2.5 py-1.5 text-[11px]" title="${escapeHtml(detail)}">
          <span class="font-bold text-emerald-800">+ ${escapeHtml(title)}</span>
          <p class="text-[10px] text-emerald-900/80">${escapeHtml(detail)}</p>
        </div>
      `;
    })
    .join("");

  const weaknessesHtml = (ev.weaknesses || [])
    .map((w) => {
      const title = lang === "en" ? w.title_en : w.title_es;
      const detail = lang === "en" ? w.detail_en : w.detail_es;
      return `
        <div class="rounded-lg border border-[#c9362b]/30 bg-red-50/90 px-2.5 py-1.5 text-[11px]" title="${escapeHtml(detail)}">
          <span class="font-bold text-[#a6281f]">- ${escapeHtml(title)}</span>
          <p class="text-[10px] text-[#7f1d1d]/85">${escapeHtml(detail)}</p>
        </div>
      `;
    })
    .join("");

  const scoreHeaderHtml = `
    <div class="flex items-center justify-between gap-3 rounded-xl border border-[#09203f]/15 bg-white/90 p-3.5">
      <div class="min-w-0 flex-1">
        <div class="flex items-center justify-between">
          <span class="text-xs font-bold tracking-wider text-[#09203f]/70 uppercase">${escapeHtml(t("draft.chemistry_score_label"))}</span>
          <span class="font-display text-2xl font-bold text-[#09203f]">${ev.chemistry_score.toFixed(1)}<span class="text-xs text-[#09203f]/60">/100</span></span>
        </div>
        <div class="mt-2 h-3 w-full overflow-hidden rounded-full bg-[#09203f]/12">
          <div class="chem-bar-fill h-full rounded-full transition-all duration-300" style="width:${Math.round(ev.chemistry_score)}%"></div>
        </div>
      </div>
      <div class="grade-badge ${gradeClass}" title="${escapeHtml(t("draft.grade_label"))}">
        ${escapeHtml(ev.chemistry_grade)}
      </div>
    </div>

    <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
      <div class="stat-mini">
        <span class="stat-mini__lbl">${escapeHtml(t("draft.net_rating"))}</span>
        <span class="stat-mini__val text-[#09203f]">${formatSigned(ev.projected_nr, 1)}</span>
      </div>
      <div class="stat-mini">
        <span class="stat-mini__lbl">${escapeHtml(t("draft.fit_delta"))}</span>
        <span class="stat-mini__val ${fitTotal >= 0 ? "text-emerald-700" : "text-[#c9362b]"}">${formatSigned(fitTotal, 1)}</span>
      </div>
      <div class="stat-mini">
        <span class="stat-mini__lbl">${escapeHtml(t("draft.total_usage"))}</span>
        <span class="stat-mini__val">${ev.total_usage.toFixed(0)}%</span>
      </div>
      <div class="stat-mini">
        <span class="stat-mini__lbl">${escapeHtml(t("draft.shooters"))}</span>
        <span class="stat-mini__val">${ev.effective_shooters.toFixed(1)}</span>
      </div>
    </div>
  `;

  const pillarsBlockHtml = `
    <div class="rounded-xl border border-[#09203f]/15 bg-white/85 p-3.5">
      <p class="mb-2.5 text-[11px] font-bold tracking-wider text-[#09203f]/70 uppercase">${escapeHtml(t("draft.pillars_title"))}</p>
      <div class="grid gap-x-5 gap-y-2.5 sm:grid-cols-2">
        ${pillarsHtml}
      </div>
    </div>
  `;

  const traitsBlockHtml =
    virtuesHtml || weaknessesHtml
      ? `<div class="grid gap-2 ${complete ? "sm:grid-cols-2" : ""}">${virtuesHtml}${weaknessesHtml}</div>`
      : "";

  if (complete) {
    dom.chemistryPanel.innerHTML = `
      <div class="grid items-start gap-5 lg:grid-cols-12">
        <div class="space-y-4 lg:col-span-7">
          ${scoreHeaderHtml}
          ${pillarsBlockHtml}
          ${traitsBlockHtml}
        </div>
        <div class="lg:col-span-5">
          ${renderMatchupBlock(ev.matchup, lang)}
        </div>
      </div>
    `;
  } else {
    dom.chemistryPanel.innerHTML = `
      <div class="grid items-start gap-5 lg:grid-cols-12">
        <div class="space-y-3 lg:col-span-5">
          ${scoreHeaderHtml}
          ${traitsBlockHtml}
        </div>
        <div class="lg:col-span-7">
          ${pillarsBlockHtml}
        </div>
      </div>
    `;
  }

  const goSeasonBtn = document.getElementById("btn-go-season");
  if (goSeasonBtn) {
    goSeasonBtn.addEventListener("click", () => {
      if (isLineupComplete()) {
        draftCallbacks.onStartSeason?.();
      }
    });
  }

  const resetCompleteBtn = dom.chemistryPanel.querySelector("[data-reset-complete]");
  if (resetCompleteBtn) {
    resetCompleteBtn.addEventListener("click", handleResetClick);
  }
}

function renderMatchupBlock(matchup, lang) {
  const summary = lang === "en" ? matchup.summary_en : matchup.summary_es;
  const boss = getSelectedBoss();
  const isNightmare = boss?.tier === "nightmare";
  const bossRec = boss ? `${boss.record.wins}-${boss.record.losses}` : "73-9";
  const cardCls = isNightmare
    ? "rounded-xl border-2 border-[#ef4444] bg-[#09203f] p-4 text-white shadow-lg"
    : "rounded-xl border-2 border-[#09203f] bg-[#09203f] p-4 text-white shadow-md";
  const nightmarePill = isNightmare
    ? `<span class="nightmare-pill">${escapeHtml(t("draft.nightmare_badge"))}</span>`
    : "";

  const factorsHtml = (matchup.factors || [])
    .map((f) => {
      const label = lang === "en" ? f.label_en : f.label_es;
      const badgeCls =
        f.status === "advantage"
          ? "border-emerald-700/30 bg-emerald-50 text-emerald-800"
          : f.status === "danger"
          ? "border-[#c9362b]/35 bg-red-50 text-[#a6281f]"
          : "border-[#09203f]/20 bg-slate-50 text-[#09203f]";
      return `
        <div class="flex items-center justify-between rounded-lg border px-2.5 py-1.5 text-[11px] ${badgeCls}">
          <span class="font-semibold">${escapeHtml(label)}</span>
          <span class="font-bold">${formatSigned(f.delta_nr, 2)}</span>
        </div>
      `;
    })
    .join("");

  return `
    <div class="${cardCls}">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-2">
          <span class="text-[11px] font-bold tracking-wider text-[#fde68a] uppercase">${escapeHtml(t("draft.matchup_title"))}</span>
          ${nightmarePill}
        </div>
        <span class="rounded bg-[#f5a60b] px-2 py-0.5 font-display text-xs font-bold text-[#09203f]">
          ${formatSigned(matchup.matchup_nr_delta, 2)} NR
        </span>
      </div>
      <p class="mt-1 font-display text-lg font-bold uppercase">${escapeHtml(matchup.boss_name)} (${escapeHtml(bossRec)})</p>
      <p class="mt-1 text-xs text-slate-200">${escapeHtml(summary)}</p>

      <div class="mt-3 space-y-1.5">${factorsHtml}</div>

      <button
        id="btn-go-season"
        type="button"
        class="btn-oakland mt-4 flex w-full items-center justify-center gap-2 whitespace-nowrap rounded-xl px-4 py-3 text-sm font-bold tracking-wide uppercase"
      >
        <span>${escapeHtml(t("draft.simulate_season_cta"))}</span>
        <span aria-hidden="true">&rarr;</span>
      </button>

      <button
        type="button"
        data-reset-complete
        class="mt-2 w-full rounded-xl border border-white/25 bg-[#06152b] px-4 py-2 text-xs font-bold tracking-wider text-[#fde68a] uppercase transition hover:border-[#f5a60b] hover:text-white"
      >
        ${escapeHtml(t("draft.new_draft"))}
      </button>
    </div>
  `;
}

async function refreshChemistry() {
  const lineupIds = getLineupIds();
  if (Object.keys(lineupIds).length === 0) {
    state.evaluation = null;
    renderChemistryPanel();
    draftCallbacks.onDraftUpdated?.();
    return;
  }
  try {
    state.evaluation = await evaluateChemistry(lineupIds, state.selectedBossId);
    errorMessage = "";
  } catch (err) {
    errorMessage = err.message || t("draft.error_generic");
  }
  renderControls();
  renderChemistryPanel();
  draftCallbacks.onDraftUpdated?.();
}

async function handleSpinClick() {
  if (state.isSpinning || state.currentSpin !== null || isLineupComplete()) return;
  errorMessage = "";
  state.isSpinning = true;
  renderControls();
  renderCandidatesPanel();

  try {
    const outcome = await spinDraft({
      taken_stint_ids: getTakenStintIds(),
      taken_player_ids: getTakenPlayerIds(),
      open_positions: getOpenPositions(),
      used_combos: state.usedCombos,
    });

    await Promise.all([
      wheel.spinToFranchise(outcome.franchise.id, 2100),
      animateDecadeReel(dom.decadeReel, outcome.franchise.decades, outcome.decade, 1650),
    ]);

    state.currentSpin = outcome;
    state.filters = { q: "", pos: "ALL", sort: "impact" };
  } catch (err) {
    errorMessage = err.message || t("draft.error_generic");
  } finally {
    state.isSpinning = false;
    renderControls();
    renderSpinResultCard();
    renderCandidatesPanel();
  }
}

async function handleAutocompleteClick() {
  if (state.isSpinning || isLineupComplete()) return;
  errorMessage = "";
  state.isSpinning = true;
  renderControls();

  try {
    const res = await autocompleteDraft({
      current_slots: getLineupIds(),
    });
    for (const pos of POSITIONS) {
      const stint = res.lineup[pos];
      if (!stint) continue;
      if (!state.lineup[pos]) {
        state.lineup[pos] = {
          stint,
          franchise: stint.franchise,
          decade: stint.decade,
        };
        state.usedCombos.push([stint.franchise, stint.decade]);
      }
    }
    state.currentSpin = null;
    if (dom.decadeReel) {
      dom.decadeReel.textContent = "5/5";
      dom.decadeReel.classList.add("decade-reel--locked");
    }
    renderLineupSlots();
    renderSpinResultCard();
    renderCandidatesPanel();
    await refreshChemistry();
  } catch (err) {
    errorMessage = err.message || t("draft.error_generic");
  } finally {
    state.isSpinning = false;
    renderControls();
  }
}

export function resetDraftAndUi() {
  if (state.isSpinning) return;
  errorMessage = "";
  resetDraft();
  if (dom.decadeReel) {
    dom.decadeReel.textContent = "----";
    dom.decadeReel.classList.remove("decade-reel--locked", "decade-reel--rolling");
  }
  if (wheel) wheel.draw();
  renderAll();
  draftCallbacks.onDraftReset?.();
  draftCallbacks.onDraftUpdated?.();
}

function handleResetClick() {
  resetDraftAndUi();
}

async function selectCandidate(stintId, pos) {
  if (!state.currentSpin) return;
  const cand = state.currentSpin.candidates.find((c) => c.stint.id === stintId);
  if (!cand || state.lineup[pos] !== null) return;

  state.lineup[pos] = {
    stint: cand.stint,
    franchise: state.currentSpin.franchise.id,
    decade: state.currentSpin.decade,
  };
  state.usedCombos.push([state.currentSpin.franchise.id, state.currentSpin.decade]);
  state.currentSpin = null;
  state.filters = { q: "", pos: "ALL", sort: "impact" };

  renderAll();
  await refreshChemistry();

  if (!isLineupComplete()) {
    setTimeout(() => {
      handleSpinClick();
    }, 260);
  }
}

function renderAll() {
  renderControls();
  renderSpinResultCard();
  renderCandidatesPanel();
  renderLineupSlots();
  renderChemistryPanel();
}

export function initDraftView(callbacks = {}) {
  draftCallbacks = callbacks;
  dom = {
    activeStage: document.getElementById("draft-active-stage"),
    wheelCanvas: document.getElementById("draft-wheel"),
    decadeReel: document.getElementById("decade-reel"),
    btnSpin: document.getElementById("btn-spin-wheel"),
    btnAutocomplete: document.getElementById("btn-autocomplete"),
    btnReset: document.getElementById("btn-reset-draft"),
    spinStatusHint: document.getElementById("spin-status-hint"),
    spinResultCard: document.getElementById("spin-result-card"),
    candidatesContainer: document.getElementById("draft-candidates"),
    lineupSlots: document.getElementById("lineup-slots"),
    lineupProgress: document.getElementById("lineup-progress"),
    chemMiniPill: document.getElementById("chemistry-mini-pill"),
    chemistryPanel: document.getElementById("chemistry-panel"),
    errorBanner: document.getElementById("draft-error"),
  };

  wheel = new FranchiseWheel(dom.wheelCanvas, "/img/basketball.png");
  wheel.setFranchises(state.franchises);

  if (!initialized) {
    dom.btnSpin?.addEventListener("click", handleSpinClick);
    dom.btnAutocomplete?.addEventListener("click", handleAutocompleteClick);
    dom.btnReset?.addEventListener("click", handleResetClick);
    initialized = true;
  }

  renderAll();
}

export function enterDraft() {
  if (wheel && state.franchises.length > 0) {
    wheel.setFranchises(state.franchises);
  }
  renderAll();
}

export function rerenderDraftForLang() {
  if (!initialized) return;
  renderAll();
}

export async function refreshDraftForBossChange() {
  if (!initialized) return;
  if (Object.keys(getLineupIds()).length > 0) {
    await refreshChemistry();
  } else {
    renderAll();
  }
}
