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
import { isLineupComplete, setCatalogData, state } from "/js/state.js";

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

function updateGameNavBar() {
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
      rerenderDraftForLang();
      rerenderSeasonForLang();
      rerenderFinalsForLang();
      rerenderChronicleForLang();
    });
  });

  await loadInitialData();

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
    onFinalsReady: () => updateGameNavBar(),
    onFinalsProgress: () => updateGameNavBar(),
    onBackToSeason: () => switchView("season", { autoRun: false }),
    onOpenChronicle: () =>
      switchView("chronicle", { forceRegenerate: !state.chronicleResult }),
    onNewDraft: () => {
      resetDraftAndUi();
      switchView("draft");
    },
  });

  initChronicleView({
    onChronicleReady: () => updateGameNavBar(),
    onBackToFinals: () => switchView("finals", { autoRun: false }),
    onNewDraft: () => {
      resetDraftAndUi();
      switchView("draft");
    },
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
