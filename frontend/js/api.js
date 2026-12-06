/** Cliente REST para comunicarse con FastAPI en /api. */

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = await response.json();
      if (payload && payload.detail) {
        detail = typeof payload.detail === "string" ? payload.detail : JSON.stringify(payload.detail);
      }
    } catch {
      // Ignorar si no es JSON válido.
    }
    throw new Error(detail);
  }

  return response.json();
}

export function fetchHealth() {
  return requestJson("/api/health");
}

export function fetchFranchises() {
  return requestJson("/api/franchises");
}

export function fetchBosses() {
  return requestJson("/api/bosses");
}

export function fetchArchetypes() {
  return requestJson("/api/ml/archetypes");
}

export function spinDraft(payload) {
  return requestJson("/api/draft/spin", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function autocompleteDraft(payload) {
  return requestJson("/api/draft/autocomplete", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function evaluateChemistry(lineupIds, bossId = "gsw-2016") {
  return requestJson("/api/chemistry", {
    method: "POST",
    body: JSON.stringify({ lineup: lineupIds, boss_id: bossId }),
  });
}

export function simulateSeason(lineupIds, bossId = "gsw-2016", seed = null) {
  return requestJson("/api/season/simulate", {
    method: "POST",
    body: JSON.stringify({
      lineup: lineupIds,
      boss_id: bossId,
      ...(seed !== null ? { seed } : {}),
    }),
  });
}

export function simulateFinals(
  lineupIds,
  bossId = "gsw-2016",
  userHasHomeCourt = false,
  seed = null
) {
  return requestJson("/api/finals/simulate", {
    method: "POST",
    body: JSON.stringify({
      lineup: lineupIds,
      boss_id: bossId,
      user_has_home_court: Boolean(userHasHomeCourt),
      ...(seed !== null ? { seed } : {}),
    }),
  });
}

export function generateChronicle(payload) {
  return requestJson("/api/chronicle/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
