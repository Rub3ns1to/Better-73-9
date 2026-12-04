import {
  fetchArchetypes,
  fetchBosses,
  fetchFranchises,
  fetchHealth,
} from "/js/api.js";
import { enterDraft, initDraftView, rerenderDraftForLang } from "/js/draft.js";
import { getCurrentLang, initI18n, setLang, t } from "/js/i18n.js";
import { setCatalogData, state } from "/js/state.js";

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
  badgeText.textContent = `${t("health.online")} · :${lastHealthPayload.port}`;
  serverEl.textContent = `OK (:${lastHealthPayload.port})`;
  dataEl.textContent = lastHealthPayload.data_ready
    ? t("status.data_ready")
    : t("status.data_pending");
  chroniclerEl.textContent =
    lastHealthPayload.chronicler === "openrouter"
      ? t("status.chronicler_openrouter")
      : t("status.chronicler_fallback");
}

function switchView(target) {
  state.view = target;
  const landing = document.getElementById("view-landing");
  const draft = document.getElementById("view-draft");
  if (!landing || !draft) return;

  if (target === "draft") {
    landing.classList.add("hidden");
    draft.classList.remove("hidden");
    enterDraft();
    window.scrollTo({ top: 0, behavior: "smooth" });
  } else {
    draft.classList.add("hidden");
    landing.classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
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
    });
  });

  await loadInitialData();
  initDraftView();

  document.getElementById("btn-start-draft")?.addEventListener("click", () => {
    switchView("draft");
  });
  document.getElementById("btn-back-landing")?.addEventListener("click", () => {
    switchView("landing");
  });
}

bootstrap();
