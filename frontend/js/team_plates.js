/** Paletas 3D estilo placa retro para las 30 franquicias NBA. */

export const TEAM_PLATES = {
  ATL: { bg: "#E03A3E", border: "#C1D32F", shadow: "#26282A", text: "#FFFFFF", label: "#C1D32F" },
  BOS: { bg: "#007A33", border: "#BA9653", shadow: "#111111", text: "#FFFFFF", label: "#F5E1B7" },
  BKN: { bg: "#111111", border: "#FFFFFF", shadow: "#64748B", text: "#FFFFFF", label: "#CBD5E1" },
  CHA: { bg: "#1D1160", border: "#00788C", shadow: "#00788C", text: "#FFFFFF", label: "#7DD3FC" },
  CHI: { bg: "#CE1141", border: "#111111", shadow: "#111111", text: "#FFFFFF", label: "#FDE68A" },
  CLE: { bg: "#860038", border: "#FDBB30", shadow: "#041E42", text: "#FDBB30", label: "#FFFFFF" },
  DAL: { bg: "#00538C", border: "#B8C4CA", shadow: "#002B5E", text: "#FFFFFF", label: "#B8C4CA" },
  DEN: { bg: "#0E2240", border: "#FEC524", shadow: "#8B2131", text: "#FEC524", label: "#FFFFFF" },
  DET: { bg: "#1D42BA", border: "#C8102E", shadow: "#C8102E", text: "#FFFFFF", label: "#FDE68A" },
  GSW: { bg: "#1D428A", border: "#FFC72C", shadow: "#C9362B", text: "#FFC72C", label: "#FFFFFF" },
  HOU: { bg: "#CE1141", border: "#C4CED4", shadow: "#111111", text: "#FFFFFF", label: "#E2E8F0" },
  IND: { bg: "#002D62", border: "#FDBB30", shadow: "#FDBB30", text: "#FDBB30", label: "#FFFFFF" },
  LAC: { bg: "#FFFFFF", border: "#C8102E", shadow: "#1D428A", text: "#1D428A", label: "#C8102E" },
  LAL: { bg: "#552583", border: "#FDB927", shadow: "#FDB927", text: "#FDB927", label: "#FFFFFF" },
  MEM: { bg: "#12173F", border: "#5D76A9", shadow: "#F5B112", text: "#FFFFFF", label: "#93C5FD" },
  MIA: { bg: "#98002E", border: "#F9A01B", shadow: "#111111", text: "#FFFFFF", label: "#F9A01B" },
  MIL: { bg: "#00471B", border: "#EEE1C6", shadow: "#0077C0", text: "#EEE1C6", label: "#FFFFFF" },
  MIN: { bg: "#0C2340", border: "#78BE20", shadow: "#236192", text: "#FFFFFF", label: "#78BE20" },
  NOP: { bg: "#0C2340", border: "#B4975A", shadow: "#C8102E", text: "#FFFFFF", label: "#B4975A" },
  NYK: { bg: "#006BB6", border: "#F58426", shadow: "#F58426", text: "#FFFFFF", label: "#FED7AA" },
  OKC: { bg: "#FFFFFF", border: "#007AC1", shadow: "#EF3B24", text: "#002D62", label: "#EF3B24" },
  ORL: { bg: "#0077C0", border: "#000000", shadow: "#C4CED4", text: "#FFFFFF", label: "#E2E8F0" },
  PHI: { bg: "#006BB6", border: "#ED174C", shadow: "#002B5C", text: "#FFFFFF", label: "#FDE68A" },
  PHX: { bg: "#1D1160", border: "#E56020", shadow: "#F9AD1B", text: "#F9AD1B", label: "#FFFFFF" },
  POR: { bg: "#111111", border: "#E03A3E", shadow: "#E03A3E", text: "#FFFFFF", label: "#FCA5A5" },
  SAC: { bg: "#5A2D81", border: "#63727A", shadow: "#111111", text: "#FFFFFF", label: "#E2E8F0" },
  SAS: { bg: "#F8FAFC", border: "#111111", shadow: "#8A99A8", text: "#111111", label: "#475569" },
  TOR: { bg: "#CE1141", border: "#A1A1AA", shadow: "#111111", text: "#FFFFFF", label: "#F4F4F5" },
  UTA: { bg: "#002B5C", border: "#F9A01B", shadow: "#00471B", text: "#F9A01B", label: "#FFFFFF" },
  WAS: { bg: "#002B5C", border: "#E31837", shadow: "#C4CED4", text: "#FFFFFF", label: "#FCA5A5" },
};

const DEFAULT_PLATE = {
  bg: "#FFFFFF",
  border: "#09203F",
  shadow: "#C9362B",
  text: "#09203F",
  label: "#C9362B",
};

export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function getTeamPlate(franchiseId) {
  return TEAM_PLATES[String(franchiseId || "").toUpperCase()] || DEFAULT_PLATE;
}

export function renderTeamPlate(franchiseId, subtitleText = "TEAM", size = "md") {
  const plate = getTeamPlate(franchiseId);
  const safeId = escapeHtml(String(franchiseId || "").toUpperCase());
  const safeSub = escapeHtml(subtitleText);
  const sizeClass =
    size === "lg"
      ? "team-plate--lg"
      : size === "sm"
      ? "team-plate--sm"
      : "team-plate--md";

  const style = [
    `--plate-bg:${plate.bg}`,
    `--plate-border:${plate.border}`,
    `--plate-shadow:${plate.shadow}`,
    `--plate-text:${plate.text}`,
    `--plate-label:${plate.label}`,
  ].join(";");

  return `
    <div class="team-plate ${sizeClass}" style="${style}">
      <span class="team-plate__label">${safeSub}</span>
      <span class="team-plate__code">${safeId}</span>
    </div>
  `;
}
