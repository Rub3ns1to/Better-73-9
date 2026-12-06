/** Estado en memoria de la partida y persistencia de desbloqueos en localStorage. */

export const POSITIONS = ["PG", "SG", "SF", "PF", "C"];
const UNLOCKED_KEY = "bt739.unlocked";

function loadUnlockedBosses() {
  try {
    const raw = localStorage.getItem(UNLOCKED_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export const state = {
  view: "landing",
  franchises: [],
  franchisesById: {},
  archetypes: [],
  archetypesById: {},
  bosses: [],
  selectedBossId: "gsw-2016",
  unlockedBossIds: loadUnlockedBosses(),
  lineup: {
    PG: null,
    SG: null,
    SF: null,
    PF: null,
    C: null,
  },
  usedCombos: [],
  currentSpin: null,
  isSpinning: false,
  evaluation: null,
  seasonResult: null,
  isSimulatingSeason: false,
  finalsResult: null,
  isSimulatingFinals: false,
  finalsRevealedGames: 0,
  finalsActiveGameIndex: -1,
  finalsAutoPlaying: false,
  chronicleResult: null,
  chronicleLang: null,
  isGeneratingChronicle: false,
  filters: {
    q: "",
    pos: "ALL",
    sort: "impact",
  },
};

export function setCatalogData({ franchises, archetypes, bosses }) {
  state.franchises = franchises || [];
  state.franchisesById = Object.fromEntries(state.franchises.map((f) => [f.id, f]));

  state.archetypes = archetypes || [];
  state.archetypesById = Object.fromEntries(state.archetypes.map((a) => [a.id, a]));

  state.bosses = bosses || [];
}

export function resetDraft() {
  state.lineup = { PG: null, SG: null, SF: null, PF: null, C: null };
  state.usedCombos = [];
  state.currentSpin = null;
  state.isSpinning = false;
  state.evaluation = null;
  state.seasonResult = null;
  state.isSimulatingSeason = false;
  state.finalsResult = null;
  state.isSimulatingFinals = false;
  state.finalsRevealedGames = 0;
  state.finalsActiveGameIndex = -1;
  state.finalsAutoPlaying = false;
  state.chronicleResult = null;
  state.chronicleLang = null;
  state.isGeneratingChronicle = false;
  state.filters = { q: "", pos: "ALL", sort: "impact" };
}

export function getSelectedBoss() {
  return (
    state.bosses.find((b) => b.id === state.selectedBossId) ||
    state.bosses[0] ||
    null
  );
}

export function getOpenPositions() {
  return POSITIONS.filter((pos) => state.lineup[pos] === null);
}

export function getLineupIds() {
  const result = {};
  for (const pos of POSITIONS) {
    if (state.lineup[pos] && state.lineup[pos].stint) {
      result[pos] = state.lineup[pos].stint.id;
    }
  }
  return result;
}

export function getTakenStintIds() {
  return POSITIONS
    .map((pos) => state.lineup[pos]?.stint?.id)
    .filter(Boolean);
}

export function getTakenPlayerIds() {
  return POSITIONS
    .map((pos) => state.lineup[pos]?.stint?.player_id)
    .filter(Boolean);
}

export function isLineupComplete() {
  return getOpenPositions().length === 0;
}

export function unlockBoss(bossId) {
  if (!bossId || state.unlockedBossIds.includes(bossId)) return;
  state.unlockedBossIds = [...state.unlockedBossIds, bossId];
  try {
    localStorage.setItem(UNLOCKED_KEY, JSON.stringify(state.unlockedBossIds));
  } catch {
    // Ignorar si localStorage no está disponible.
  }
}
