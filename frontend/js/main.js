import {
  fetchArchetypes,
  fetchBosses,
  fetchFranchises,
  fetchHealth,
} from "/js/api.js";
import {
  enterChronicle,
  initChronicleView,
  rerenderChronicleForLang,
} from "/js/chronicle.js";
import {
  enterDraft,
  initDraftView,
  refreshDraftForBossChange,
  rerenderDraftForLang,
  resetDraftAndUi,
} from "/js/draft.js";
import {
  enterFinals,
  initFinalsView,
  rerenderFinalsForLang,
  stopFinalsAutoplay,
} from "/js/finals.js";
import { getCurrentLang, initI18n, setLang, t } from "/js/i18n.js";
import {
  enterSeason,
  initSeasonView,
  rerenderSeasonForLang,
} from "/js/season.js";
import {
  getSelectedBoss,
  isBossDefeated,
  isBossUnlocked,
  isLineupComplete,
  selectBoss,
  setCatalogData,
  state,
  unlockBoss,
} from "/js/state.js";
import { escapeHtml, renderTeamPlate } from "/js/team_plates.js";

let lastHealthPayload = null;
let healthFailed = false;

function updateLangButtons() {
  const activeLang = getCurrentLang();
  document.querySelectorAll("[data-lang-btn]").forEach((btn) => {
    const isSelected = btn.getAttribute("data-lang-btn") === activeLang;
    btn.classList.toggle("active", isSelected);
    btn.setAttribute("aria-pressed", String(isSelected));
  });
}

function renderHealthState() {
  const dot = document.getElementById("health-dot");
  const badgeText = document.getElementById("health-text");
  const serverEl = document.getElementById("status-server");
  const dataEl = document.getElementById("status-data");
  const chroniclerEl = document.getElementById("status-chronicler");

  if (healthFailed || !lastHealthPayload) {
    dot.className = "h-2.5 w-2.5 rounded-full bg-rose-500";
    badgeText.textContent = t("health.offline");
    serverEl.textContent = t("status.offline");
    dataEl.textContent = "—";
    chroniclerEl.textContent = "—";
    return;
  }

  dot.className = "h-2.5 w-2.5 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]";
  badgeText.textContent = t("health.online");
  serverEl.textContent = t("status.server_value");
  dataEl.textContent = lastHealthPayload.data_ready
    ? t("status.data_ready")
    : t("status.data_pending");
  chroniclerEl.textContent =
    lastHealthPayload.chronicler === "openrouter"
      ? t("status.chronicler_openrouter")
      : t("status.chronicler_fallback");
}

function renderLandingBossSelector() {
  const container = document.getElementById("boss-selector-landing");
  if (!container) return;
  if (!state.bosses || state.bosses.length === 0) {
    container.innerHTML = "";
    return;
  }

  const lang = getCurrentLang();
  const cardsHtml = state.bosses
    .map((boss) => {
      const unlocked = isBossUnlocked(boss.id);
      const defeated = isBossDefeated(boss.id);
      const selected = state.selectedBossId === boss.id;
      const isNightmare = boss.tier === "nightmare";
      const nar = boss.narrative?.[lang] || boss.narrative?.es || {};
      const recordText = `${boss.record.wins}-${boss.record.losses}`;
      const startersText = (boss.starters || []).map((p) => p.name).join(" · ");

      const statusBadge = defeated
        ? `<span class="rounded-full bg-emerald-600 px-2.5 py-0.5 text-[10px] font-bold text-white uppercase">${escapeHtml(t("bosses.status_defeated"))}</span>`
        : unlocked
        ? `<span class="rounded-full ${isNightmare ? "bg-[#c9362b] text-white" : "bg-[#f5a60b] text-[#09203f]"} px-2.5 py-0.5 text-[10px] font-bold uppercase">${escapeHtml(t(isNightmare ? "bosses.tier_nightmare" : "bosses.tier_standard"))}</span>`
        : `<span class="rounded-full border border-slate-400/50 bg-slate-200 px-2.5 py-0.5 text-[10px] font-bold text-slate-700 uppercase">${escapeHtml(t("bosses.status_locked"))}</span>`;

      const actionHtml = unlocked
        ? `<button
            type="button"
            data-select-boss="${escapeHtml(boss.id)}"
            class="${selected ? "btn-oakland" : "btn-navy-outline"} rounded-xl px-4 py-2 text-xs font-bold uppercase"
          >
            ${escapeHtml(selected ? t("bosses.btn_selected") : t("bosses.btn_select"))}
          </button>`
        : `<button
            type="button"
            data-demo-unlock="${escapeHtml(boss.id)}"
            class="btn-navy-outline rounded-xl px-3.5 py-2 text-xs font-bold uppercase"
          >
            ${escapeHtml(t("bosses.btn_demo_unlock"))}
          </button>`;

      return `
        <article class="boss-card ${selected ? "boss-card--selected" : ""} ${isNightmare ? "boss-card--nightmare" : ""} ${!unlocked ? "opacity-85" : ""} flex flex-col justify-between rounded-2xl p-5">
          <div>
            <div class="flex flex-wrap items-start justify-between gap-3">
              <div class="flex items-center gap-3">
                ${renderTeamPlate("GSW", boss.season_label, "sm")}
                <div>
                  <h3 class="font-display text-lg font-bold text-[#09203f] uppercase">${escapeHtml(boss.name)} (${escapeHtml(recordText)})</h3>
                  <p class="text-xs font-semibold text-[#c9362b]">${escapeHtml(nar.nickname || "")}</p>
                </div>
              </div>
              ${statusBadge}
            </div>

            <p class="mt-3 text-xs leading-relaxed text-[#1e334f]">${escapeHtml(nar.style || "")}</p>
            <p class="mt-2 text-[11px] font-semibold text-[#09203f]/80">${escapeHtml(startersText)}</p>
          </div>

          <div class="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[#09203f]/15 pt-3">
            <div class="flex flex-wrap items-center gap-3 text-[11px] font-bold text-[#09203f]/80">
              <span>NR +${boss.team_stats.n_rtg.toFixed(1)}</span>
              <span>HCA &ge; ${boss.record.wins + 1}W</span>
              ${!unlocked ? `<span class="text-[#a6281f]">${escapeHtml(t("bosses.unlock_rule"))}</span>` : ""}
            </div>
            ${actionHtml}
          </div>
        </article>
      `;
    })
    .join("");

  container.innerHTML = `
    <div class="arena-banner mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl px-5 py-3.5 text-white">
      <div>
        <h2 class="font-display text-xl font-bold tracking-wide text-white uppercase">${escapeHtml(t("bosses.section_title"))}</h2>
        <p class="text-xs text-[#fde68a]">${escapeHtml(t("bosses.section_subtitle"))}</p>
      </div>
    </div>
    <div class="grid gap-4 md:grid-cols-2">
      ${cardsHtml}
    </div>
  `;

  container.querySelectorAll("[data-select-boss]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const bossId = btn.getAttribute("data-select-boss");
      if (!bossId || !isBossUnlocked(bossId)) return;
      selectBoss(bossId);
      renderLandingBossSelector();
      updateGameNavBar();
      await refreshDraftForBossChange();
    });
  });

  container.querySelectorAll("[data-demo-unlock]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const bossId = btn.getAttribute("data-demo-unlock");
      if (!bossId) return;
      unlockBoss(bossId);
      selectBoss(bossId);
      renderLandingBossSelector();
      updateGameNavBar();
      await refreshDraftForBossChange();
    });
  });
}

function renderNavBossPill() {
  const pillBox = document.getElementById("nav-boss-pill");
  if (!pillBox) return;
  const boss = getSelectedBoss();
  if (!boss) {
    pillBox.innerHTML = "";
    return;
  }

  const isNightmare = boss.tier === "nightmare";
  const otherId = isNightmare ? "gsw-2016" : "gsw-2017";
  const canSwitch = isBossUnlocked(otherId);
  const badgeCls = isNightmare
    ? "nightmare-pill"
    : "rounded-full border border-[#f5a60b]/50 bg-[#06152b] px-2.5 py-1 text-[11px] font-bold text-[#fde68a]";

  const switchBtn = canSwitch
    ? `<button
        type="button"
        data-quick-switch-boss="${otherId}"
        class="rounded-lg border border-white/25 bg-[#06152b] px-2.5 py-1 text-[11px] font-bold text-white transition hover:border-[#f5a60b] hover:text-[#fde68a]"
      >
        ${escapeHtml(t(isNightmare ? "bosses.switch_standard" : "bosses.switch_nightmare"))}
      </button>`
    : "";

  pillBox.innerHTML = `
    <span class="${badgeCls}">VS GSW ${escapeHtml(boss.season_label)} (${boss.record.wins}-${boss.record.losses})</span>
    ${switchBtn}
  `;

  pillBox.querySelector("[data-quick-switch-boss]")?.addEventListener("click", async () => {
    await applyBossSelection(otherId, false);
  });
}

async function applyBossSelection(bossId, jumpToDraft = false) {
  unlockBoss(bossId);
  selectBoss(bossId);
  renderLandingBossSelector();
  updateGameNavBar();
  await refreshDraftForBossChange();
  if (jumpToDraft) {
    switchView("draft");
  }
}

function updateGameNavBar() {
  renderNavBossPill();
  const navBar = document.getElementById("game-nav-bar");
  if (!navBar) return;

  const showNav = state.view !== "landing";
  navBar.classList.toggle("hidden", !showNav);
  navBar.classList.toggle("flex", showNav);

  const lineupReady = isLineupComplete();
  const seasonReady = Boolean(state.seasonResult);
  const finalsDone =
    Boolean(state.finalsResult) &&
    state.finalsRevealedGames >= (state.finalsResult?.games?.length || 99);
  const unlocked = {
    draft: true,
    season: lineupReady,
    finals: lineupReady && seasonReady,
    chronicle: lineupReady && seasonReady && finalsDone,
  };
  const done = {
    draft: lineupReady && state.view !== "draft",
    season: seasonReady && (state.view === "finals" || state.view === "chronicle"),
    finals: finalsDone && state.view === "chronicle",
    chronicle: false,
  };

  navBar.querySelectorAll("[data-nav-act]").forEach((btn) => {
    const act = btn.getAttribute("data-nav-act");
    const isCurrent = state.view === act;
    const isAllowed = Boolean(unlocked[act]);

    btn.disabled = !isAllowed;
    btn.classList.toggle("act-step--active", isCurrent);
    btn.classList.toggle("act-step--done", !isCurrent && Boolean(done[act]));
    btn.classList.toggle("act-step--locked", !isAllowed);
  });
}

function switchView(target, options = {}) {
  if (state.view === "finals" && target !== "finals") {
    stopFinalsAutoplay();
  }

  state.view = target;
  const landing = document.getElementById("view-landing");
  const draft = document.getElementById("view-draft");
  const season = document.getElementById("view-season");
  const finals = document.getElementById("view-finals");
  const chronicle = document.getElementById("view-chronicle");
  if (!landing || !draft || !season || !finals || !chronicle) return;

  landing.classList.toggle("hidden", target !== "landing");
  draft.classList.toggle("hidden", target !== "draft");
  season.classList.toggle("hidden", target !== "season");
  finals.classList.toggle("hidden", target !== "finals");
  chronicle.classList.toggle("hidden", target !== "chronicle");

  updateGameNavBar();

  if (target === "draft") {
    enterDraft();
  } else if (target === "season") {
    enterSeason(Boolean(options.autoRun));
  } else if (target === "finals") {
    enterFinals(Boolean(options.autoRun));
  } else if (target === "chronicle") {
    enterChronicle(Boolean(options.forceRegenerate));
  }

  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function loadInitialData() {
  try {
    lastHealthPayload = await fetchHealth();
    healthFailed = false;
  } catch {
    lastHealthPayload = null;
    healthFailed = true;
  }
  renderHealthState();

  try {
    const [franchises, bosses, archetypes] = await Promise.all([
      fetchFranchises(),
      fetchBosses(),
      fetchArchetypes(),
    ]);
    setCatalogData({ franchises, bosses, archetypes });
  } catch (err) {
    console.error("Error cargando catálogo inicial:", err);
  }
}

async function bootstrap() {
  await initI18n();
  updateLangButtons();

  document.querySelectorAll("[data-lang-btn]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const target = btn.getAttribute("data-lang-btn");
      if (!target || target === getCurrentLang()) return;
      await setLang(target);
      updateLangButtons();
      renderHealthState();
      renderLandingBossSelector();
      updateGameNavBar();
      rerenderDraftForLang();
      rerenderSeasonForLang();
      rerenderFinalsForLang();
      rerenderChronicleForLang();
    });
  });

  await loadInitialData();
  selectBoss(state.selectedBossId);
  renderLandingBossSelector();

  initDraftView({
    onDraftUpdated: () => updateGameNavBar(),
    onDraftReset: () => {
      stopFinalsAutoplay();
      updateGameNavBar();
    },
    onStartSeason: () => switchView("season", { autoRun: true }),
  });

  initSeasonView({
    onSeasonSimulated: () => updateGameNavBar(),
    onGoFinals: () => switchView("finals", { autoRun: true }),
    onBackToDraft: () => switchView("draft"),
  });

  initFinalsView({
    onFinalsReady: () => {
      renderLandingBossSelector();
      updateGameNavBar();
    },
    onFinalsProgress: () => {
      renderLandingBossSelector();
      updateGameNavBar();
    },
    onBackToSeason: () => switchView("season", { autoRun: false }),
    onOpenChronicle: () =>
      switchView("chronicle", { forceRegenerate: !state.chronicleResult }),
    onChallengeNightmare: () => applyBossSelection("gsw-2017", true),
    onNewDraft: () => {
      resetDraftAndUi();
      switchView("draft");
    },
  });

  initChronicleView({
    onChronicleReady: () => updateGameNavBar(),
    onBackToFinals: () => switchView("finals", { autoRun: false }),
    onChallengeNightmare: () => applyBossSelection("gsw-2017", true),
    onNewDraft: () => {
      resetDraftAndUi();
      switchView("draft");
    },
  });

  document.getElementById("btn-header-home")?.addEventListener("click", () => {
    switchView("landing");
  });
  document.getElementById("btn-start-draft")?.addEventListener("click", () => {
    switchView("draft");
  });
  document.getElementById("btn-back-landing")?.addEventListener("click", () => {
    switchView("landing");
  });
  document.querySelectorAll("[data-nav-act]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const act = btn.getAttribute("data-nav-act");
      if (!act || btn.disabled) return;
      switchView(act, { autoRun: false });
    });
  });
}

bootstrap();
