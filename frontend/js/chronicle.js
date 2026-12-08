/** Controlador de The Courtside Chronicle: portada retro, edición OpenRouter/fallback y descarga PNG. */

import { generateChronicle } from "/js/api.js";
import { getCurrentLang, t } from "/js/i18n.js";
import { getLineupIds, isLineupComplete, state } from "/js/state.js";
import { escapeHtml } from "/js/team_plates.js";

let dom = {};
let initialized = false;
let errorMessage = "";
let downloadStatus = "";
let callbacks = {};

function renderErrorBanner() {
  if (!dom.errorBanner) return;
  if (errorMessage) {
    dom.errorBanner.textContent = errorMessage;
    dom.errorBanner.classList.remove("hidden");
  } else {
    dom.errorBanner.classList.add("hidden");
  }
}

function renderDownloadStatus() {
  const el = document.getElementById("chronicle-export-status");
  if (!el) return;
  if (downloadStatus) {
    el.textContent = downloadStatus;
    el.classList.remove("hidden");
  } else {
    el.classList.add("hidden");
  }
}

function buildPayload(seed = null) {
  const s = state.seasonResult;
  const f = state.finalsResult;
  if (!s || !f) return null;

  return {
    lineup: getLineupIds(),
    boss_id: state.selectedBossId,
    lang: getCurrentLang(),
    season_wins: s.wins,
    season_losses: s.losses,
    beat_73_9: Boolean(s.beat_73_9),
    home_court_advantage: Boolean(s.home_court_advantage),
    expected_wins: Number(s.expected_wins),
    finals_winner: f.winner,
    finals_user_wins: f.user_wins,
    finals_boss_wins: f.boss_wins,
    mvp: f.mvp,
    games: f.games,
    series_user_boxscore: f.series_user_boxscore,
    series_boss_boxscore: f.series_boss_boxscore,
    ...(seed !== null ? { seed } : {}),
  };
}

function triggerPngDownload(dataUrl, filename) {
  const link = document.createElement("a");
  link.href = dataUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

async function handleDownloadPng() {
  const c = state.chronicleResult;
  const captureEl = document.getElementById("chronicle-capture-root");
  if (!c || !captureEl) return;

  if (typeof window.html2canvas !== "function") {
    downloadStatus = t("chronicle.export_unavailable");
    renderDownloadStatus();
    window.print();
    return;
  }

  const btn = document.getElementById("btn-download-chronicle");
  if (btn) btn.disabled = true;
  downloadStatus = t("chronicle.exporting");
  renderDownloadStatus();

  try {
    const canvas = await window.html2canvas(captureEl, {
      scale: 2,
      useCORS: true,
      backgroundColor: "#f2e5cb",
      logging: false,
    });
    const filename = `the-courtside-chronicle-${c.season_record}-${c.series_score}.png`;
    triggerPngDownload(canvas.toDataURL("image/png"), filename);
    downloadStatus = `${t("chronicle.export_done")} (${filename})`;
  } catch {
    downloadStatus = t("chronicle.export_error");
  } finally {
    if (btn) btn.disabled = false;
    renderDownloadStatus();
  }
}

function renderChronicleView() {
  if (!dom.content) return;
  renderErrorBanner();

  if (state.isGeneratingChronicle) {
    dom.content.innerHTML = `
      <div class="court-card flex min-h-[320px] flex-col items-center justify-center rounded-2xl p-8 text-center">
        <div class="mb-3 inline-flex h-12 w-12 animate-spin items-center justify-center rounded-full border-4 border-[#09203f]/15 border-t-[#c9362b]"></div>
        <h3 class="font-display text-2xl font-bold text-[#09203f] uppercase">${escapeHtml(t("chronicle.loading_title"))}</h3>
        <p class="mt-2 max-w-md text-sm text-[#1e334f]">${escapeHtml(t("chronicle.loading_desc"))}</p>
      </div>
    `;
    return;
  }

  const c = state.chronicleResult;
  if (!c) return;

  const art = c.article;
  const isOpenRouter = c.source === "openrouter";
  const sourceLabel = isOpenRouter
    ? `${t("chronicle.source_openrouter")}${c.model ? ` (${c.model})` : ""}`
    : t("chronicle.source_fallback");

  const outcomeBadge =
    c.finals_winner === "user"
      ? t("chronicle.stamp_champions")
      : t("chronicle.stamp_dynasty");

  const startersRows = (c.starters || [])
    .map(
      (st) => `
        <tr>
          <td class="py-1.5 pr-1.5 font-display text-[11px] font-bold">${escapeHtml(st.position)}</td>
          <td class="py-1.5 pr-2">
            <span class="block text-xs font-bold leading-tight text-[#17120e]">${escapeHtml(st.name)}</span>
            <span class="block text-[10px] text-[#524536]">${escapeHtml(st.franchise)} '${String(st.decade).slice(2)}s</span>
          </td>
          <td class="py-1.5 text-right font-mono text-[11px] font-bold text-[#17120e]">
            ${st.series_ppg.toFixed(1)} / ${st.series_rpg.toFixed(1)} / ${st.series_apg.toFixed(1)}
          </td>
        </tr>
      `
    )
    .join("");

  const gamesRows = (c.games_recap || [])
    .map((g) => {
      const tag = g.winner === "user" ? "W" : "L";
      const otText = g.ot_periods > 0 ? ` (${g.ot_periods > 1 ? g.ot_periods : ""}OT)` : "";
      return `
        <div class="flex items-center justify-between gap-2 border-b border-[#231d17]/20 py-1 text-[11px]">
          <span class="font-bold text-[#17120e]">${escapeHtml(t("chronicle.game_label"))} ${g.game_number}${otText}</span>
          <span class="font-mono font-bold ${g.winner === "user" ? "text-[#14532d]" : "text-[#7f1d1d]"}">
            ${g.user_score}-${g.boss_score} (${tag})
          </span>
          <span class="truncate text-right text-[10px] text-[#463b2f]">${escapeHtml(g.top_scorer)}</span>
        </div>
      `;
    })
    .join("");

  const bulletsHtml = (art.sidebar_bullets || [])
    .map(
      (b) => `
        <li class="flex items-start gap-2 text-xs leading-snug text-[#2c251d]">
          <span class="mt-1 h-1.5 w-1.5 shrink-0 bg-[#17120e]"></span>
          <span>${escapeHtml(b)}</span>
        </li>
      `
    )
    .join("");

  const nightmareActionBtn =
    c.boss_id === "gsw-2016" && c.finals_winner === "user"
      ? `
        <button
          id="btn-chronicle-nightmare"
          type="button"
          class="btn-nightmare rounded-xl px-3.5 py-2 text-xs font-bold uppercase"
        >
          ${escapeHtml(t("chronicle.btn_challenge_nightmare"))}
        </button>
      `
      : "";

  dom.content.innerHTML = `
    <!-- Barra de herramientas fuera del área exportable -->
    <div class="no-print court-card flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
      <div class="flex flex-wrap items-center gap-2.5">
        <span class="rounded-full border border-[#09203f]/20 bg-[#09203f] px-3 py-1 text-xs font-bold text-[#fde68a]">
          ${escapeHtml(sourceLabel)}
        </span>
        <span class="text-xs font-bold text-[#09203f]">
          ${escapeHtml(t("chronicle.edition_label"))} #${c.edition_number}
        </span>
        <span id="chronicle-export-status" class="${downloadStatus ? "" : "hidden "}text-xs font-semibold text-emerald-800">
          ${escapeHtml(downloadStatus)}
        </span>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          id="btn-download-chronicle"
          type="button"
          class="btn-oakland rounded-xl px-4 py-2 text-xs font-bold tracking-wider uppercase"
        >
          ${escapeHtml(t("chronicle.btn_download_png"))}
        </button>
        <button
          id="btn-print-chronicle"
          type="button"
          class="btn-navy-outline rounded-xl px-3.5 py-2 text-xs font-bold uppercase"
        >
          ${escapeHtml(t("chronicle.btn_print"))}
        </button>
        <button
          id="btn-regenerate-chronicle"
          type="button"
          class="btn-navy-outline rounded-xl px-3.5 py-2 text-xs font-bold uppercase"
        >
          ${escapeHtml(t("chronicle.btn_regenerate"))}
        </button>
        <button
          id="btn-chronicle-back-finals"
          type="button"
          class="btn-navy-outline rounded-xl px-3.5 py-2 text-xs font-bold uppercase"
        >
          ${escapeHtml(t("chronicle.btn_back_finals"))}
        </button>
        ${nightmareActionBtn}
        <button
          id="btn-chronicle-new-draft"
          type="button"
          class="btn-navy-outline rounded-xl px-3.5 py-2 text-xs font-bold uppercase"
        >
          ${escapeHtml(t("chronicle.btn_new_draft"))}
        </button>
      </div>
    </div>

    <!-- Portada capturable de The Courtside Chronicle -->
    <div id="chronicle-capture-root" class="chronicle-stack mx-auto max-w-5xl">
      <article class="chronicle-sheet chronicle-broadsheet p-6 sm:p-9">
        <!-- Cabecera histórica siempre en inglés -->
        <header class="chronicle-masthead text-center">
          <p class="font-gothic text-4xl leading-none tracking-wide text-[#17120e] sm:text-6xl">
            The Courtside Chronicle
          </p>
          <p class="mt-2 font-serif-body text-[11px] tracking-[0.22em] text-[#463b2f] uppercase">
            Est. 1946 &middot; All the Hoops That's Fit to Print
          </p>
        </header>

        <!-- Barra de edición -->
        <div class="chronicle-meta-bar mt-2.5 flex flex-wrap items-center justify-between gap-2 pb-2 font-serif-body text-[11px] font-bold tracking-wider uppercase">
          <span>NO. ${c.edition_number} &middot; ${escapeHtml(c.edition_date_label)}</span>
          <span>OAKLAND, CALIFORNIA</span>
          <span>${escapeHtml(c.price_label)}</span>
        </div>

        <!-- Titular principal -->
        <div class="mt-5 border-b-2 border-[#231d17] pb-4 text-center sm:text-left">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <span class="font-display text-xs font-bold tracking-[0.18em] text-[#8f241c] uppercase">
              ${escapeHtml(art.kicker)}
            </span>
            <span class="chronicle-stamp">${escapeHtml(outcomeBadge)}</span>
          </div>
          <h1 class="mt-2 font-headline text-3xl leading-[1.06] font-black tracking-tight text-[#14100c] sm:text-5xl">
            ${escapeHtml(art.headline)}
          </h1>
          <p class="mt-2.5 font-serif-body text-sm leading-relaxed font-bold text-[#2f271e] sm:text-base">
            ${escapeHtml(art.subheadline)}
          </p>
          <p class="mt-2 font-serif-body text-xs italic text-[#4c4033]">
            ${escapeHtml(art.byline)}
          </p>
        </div>

        <!-- Franja resumen en tinta vintage -->
        <div class="chronicle-ink-box mt-4 grid grid-cols-2 gap-3 p-3 sm:grid-cols-4">
          <div class="border-r border-[#231d17]/25 pr-2">
            <span class="block font-serif-body text-[10px] tracking-wider text-[#4c4033] uppercase">${escapeHtml(t("chronicle.stat_record"))}</span>
            <span class="font-headline text-xl font-black text-[#17120e]">${escapeHtml(c.season_record)}</span>
          </div>
          <div class="sm:border-r sm:border-[#231d17]/25 sm:pr-2">
            <span class="block font-serif-body text-[10px] tracking-wider text-[#4c4033] uppercase">${escapeHtml(t("chronicle.stat_series"))}</span>
            <span class="font-headline text-xl font-black text-[#17120e]">${escapeHtml(c.series_score)}</span>
          </div>
          <div class="border-r border-[#231d17]/25 pr-2">
            <span class="block font-serif-body text-[10px] tracking-wider text-[#4c4033] uppercase">${escapeHtml(t("chronicle.stat_chemistry"))}</span>
            <span class="font-headline text-xl font-black text-[#17120e]">${c.chemistry_score.toFixed(1)} (${escapeHtml(c.chemistry_grade)})</span>
          </div>
          <div>
            <span class="block font-serif-body text-[10px] tracking-wider text-[#4c4033] uppercase">${escapeHtml(t("chronicle.stat_mvp"))}</span>
            <span class="block truncate font-headline text-base font-black text-[#17120e]">${escapeHtml(c.mvp.name)}</span>
            <span class="block font-mono text-[10px] text-[#463b2f]">${c.mvp.ppg.toFixed(1)}P · ${c.mvp.rpg.toFixed(1)}R · ${c.mvp.apg.toFixed(1)}A</span>
          </div>
        </div>

        <!-- Cuerpo de periódico a columnas explícitas (100% compatible con html2canvas) -->
        <div class="mt-6 grid items-start gap-6 md:grid-cols-12">
          <!-- Crónica principal (8 cols = 2 subcolumnas editoriales) -->
          <div class="md:col-span-8">
            <div class="grid gap-5 sm:grid-cols-2">
              <div class="space-y-3.5 font-serif-body text-[13px] leading-relaxed text-[#221c16] sm:border-r sm:border-[#231d17]/30 sm:pr-5">
                <p class="chronicle-dropcap">${escapeHtml(art.lead_paragraph)}</p>
                <p>${escapeHtml(art.tactical_paragraph)}</p>
              </div>

              <div class="space-y-4 font-serif-body text-[13px] leading-relaxed text-[#221c16]">
                <p>${escapeHtml(art.mvp_paragraph)}</p>

                <blockquote class="chronicle-quote-box p-3.5 font-headline text-base leading-snug font-bold italic text-[#17120e]">
                  ${escapeHtml(art.pull_quote)}
                </blockquote>

                <div>
                  <p class="mb-1.5 border-b border-[#231d17] pb-1 font-display text-xs font-bold tracking-wider text-[#17120e] uppercase">
                    ${escapeHtml(t("chronicle.games_log_title"))} · ${escapeHtml(c.boss_name)}
                  </p>
                  <div>${gamesRows}</div>
                </div>
              </div>
            </div>
          </div>

          <!-- Barra derecha de imprenta: Quinteto titular + Apuntes -->
          <aside class="space-y-4 md:col-span-4 md:border-l md:border-[#231d17]/35 md:pl-5">
            <div class="border border-[#231d17]/40 bg-[#efe2c4]/70 p-3">
              <p class="border-b border-[#231d17] pb-1 font-display text-xs font-bold tracking-wider text-[#17120e] uppercase">
                ${escapeHtml(t("chronicle.roster_title"))}
              </p>
              <table class="chronicle-roster-table mt-2 w-full text-left font-serif-body">
                <thead>
                  <tr class="border-b border-[#231d17]/30 text-[9px] tracking-wider text-[#463b2f] uppercase">
                    <th class="pb-1 pr-1.5">POS</th>
                    <th class="pb-1 pr-2">${escapeHtml(t("chronicle.roster_player"))}</th>
                    <th class="pb-1 text-right">P / R / A</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-[#231d17]/20">
                  ${startersRows}
                </tbody>
              </table>
            </div>

            <div class="border border-[#231d17]/40 bg-[#efe2c4]/70 p-3.5">
              <p class="border-b border-[#231d17] pb-1 font-display text-xs font-bold tracking-wider text-[#17120e] uppercase">
                ${escapeHtml(art.sidebar_title)}
              </p>
              <ul class="mt-2.5 space-y-2 font-serif-body">
                ${bulletsHtml}
              </ul>
            </div>

            <p class="border-t border-[#231d17]/30 pt-2 text-center font-serif-body text-[10px] tracking-widest text-[#463b2f] uppercase">
              Better than 73-9 &middot; Official Finals Print
            </p>
          </aside>
        </div>
      </article>
      <div class="chronicle-torn-edge" aria-hidden="true"></div>
    </div>
  `;

  document.getElementById("btn-download-chronicle")?.addEventListener("click", handleDownloadPng);
  document.getElementById("btn-print-chronicle")?.addEventListener("click", () => window.print());
  document.getElementById("btn-regenerate-chronicle")?.addEventListener("click", () => {
    runChronicleGeneration(Math.floor(Math.random() * 900000) + 1);
  });
  document.getElementById("btn-chronicle-back-finals")?.addEventListener("click", () => {
    callbacks.onBackToFinals?.();
  });
  document.getElementById("btn-chronicle-nightmare")?.addEventListener("click", () => {
    callbacks.onChallengeNightmare?.();
  });
  document.getElementById("btn-chronicle-new-draft")?.addEventListener("click", () => {
    callbacks.onNewDraft?.();
  });
}

export async function runChronicleGeneration(seed = null) {
  if (!isLineupComplete() || state.isGeneratingChronicle) return;
  const payload = buildPayload(seed);
  if (!payload) return;

  errorMessage = "";
  downloadStatus = "";
  state.isGeneratingChronicle = true;
  renderChronicleView();

  try {
    const result = await generateChronicle(payload);
    state.chronicleResult = result;
    state.chronicleLang = payload.lang;
  } catch (err) {
    errorMessage = err.message || t("chronicle.error_generic");
  } finally {
    state.isGeneratingChronicle = false;
    renderChronicleView();
    callbacks.onChronicleReady?.();
  }
}

export function initChronicleView(cbs = {}) {
  callbacks = cbs;
  dom = {
    content: document.getElementById("chronicle-content"),
    errorBanner: document.getElementById("chronicle-error"),
  };
  initialized = true;
  renderChronicleView();
}

export function enterChronicle(forceRegenerate = false) {
  if (!initialized) return;
  const currentLang = getCurrentLang();
  if (
    forceRegenerate ||
    !state.chronicleResult ||
    state.chronicleLang !== currentLang
  ) {
    runChronicleGeneration(null);
  } else {
    renderChronicleView();
  }
}

export function rerenderChronicleForLang() {
  if (!initialized) return;
  if (
    state.view === "chronicle" &&
    state.chronicleResult &&
    state.chronicleLang !== getCurrentLang()
  ) {
    runChronicleGeneration(null);
    return;
  }
  renderChronicleView();
}
