import { getCurrentLang, initI18n, setLang, t } from "/js/i18n.js";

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

async function fetchHealth() {
  try {
    const res = await fetch("/api/health", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    lastHealthPayload = await res.json();
    healthFailed = false;
  } catch {
    lastHealthPayload = null;
    healthFailed = true;
  }
  renderHealthState();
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
    });
  });

  await fetchHealth();
}

bootstrap();
