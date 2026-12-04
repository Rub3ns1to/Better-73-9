const STORAGE_KEY = "bt739.lang";
const SUPPORTED_LANGS = ["es", "en"];

let currentLang = "es";
let dictionary = {};

function resolveNestedKey(obj, key) {
  return key.split(".").reduce((acc, part) => {
    if (acc && typeof acc === "object" && part in acc) {
      return acc[part];
    }
    return undefined;
  }, obj);
}

function detectInitialLang() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved && SUPPORTED_LANGS.includes(saved)) {
      return saved;
    }
  } catch {
    // localStorage puede estar deshabilitado en navegación restringida.
  }
  const browserLang = (navigator.language || "").toLowerCase();
  return browserLang.startsWith("es") ? "es" : "en";
}

async function loadDictionary(lang) {
  const response = await fetch(`/i18n/${lang}.json`, { cache: "no-cache" });
  if (!response.ok) {
    throw new Error(`No se pudo cargar /i18n/${lang}.json`);
  }
  return response.json();
}

function applyTranslations() {
  document.documentElement.lang = currentLang;
  const elements = document.querySelectorAll("[data-i18n]");
  elements.forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (!key) return;
    const value = t(key);
    if (value !== key) {
      el.textContent = value;
    }
  });
}

export function t(key) {
  const value = resolveNestedKey(dictionary, key);
  return typeof value === "string" ? value : key;
}

export function getCurrentLang() {
  return currentLang;
}

export async function setLang(lang) {
  const target = SUPPORTED_LANGS.includes(lang) ? lang : "es";
  dictionary = await loadDictionary(target);
  currentLang = target;
  try {
    localStorage.setItem(STORAGE_KEY, target);
  } catch {
    // Ignorar si no se puede persistir.
  }
  applyTranslations();
  return currentLang;
}

export async function initI18n() {
  const initial = detectInitialLang();
  return setLang(initial);
}
