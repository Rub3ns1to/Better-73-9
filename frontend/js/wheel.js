/** Ruleta animada de 30 franquicias en Canvas + visor de década. */

import { getTeamPlate } from "/js/team_plates.js";

function easeOutQuart(t) {
  return 1 - (1 - t) ** 4;
}

function getContrastText(hex) {
  const clean = String(hex || "").replace("#", "");
  if (clean.length !== 6) return "#ffffff";
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  const lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return lum > 0.62 ? "#09203f" : "#ffffff";
}

export class FranchiseWheel {
  constructor(canvasEl, ballImgSrc = "/img/basketball.png") {
    this.canvas = canvasEl;
    this.ctx = canvasEl ? canvasEl.getContext("2d") : null;
    this.franchises = [];
    this.angle = 0;
    this.animFrame = null;

    this.ballImage = new Image();
    this.ballLoaded = false;
    this.ballImage.onload = () => {
      this.ballLoaded = true;
      this.draw();
    };
    this.ballImage.src = ballImgSrc;
  }

  setFranchises(franchises) {
    this.franchises = Array.isArray(franchises) ? franchises : [];
    this.draw();
  }

  draw() {
    if (!this.canvas || !this.ctx) return;
    const ctx = this.ctx;
    const w = this.canvas.width;
    const h = this.canvas.height;
    const cx = w / 2;
    const cy = h / 2;
    const outerRadius = Math.min(cx, cy) - 10;

    ctx.clearRect(0, 0, w, h);

    // Aro exterior retro (rojo -> dorado -> azul marino)
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, outerRadius + 6, 0, Math.PI * 2);
    ctx.fillStyle = "#c9362b";
    ctx.fill();

    ctx.beginPath();
    ctx.arc(cx, cy, outerRadius + 2, 0, Math.PI * 2);
    ctx.fillStyle = "#f5a60b";
    ctx.fill();

    ctx.beginPath();
    ctx.arc(cx, cy, outerRadius - 2, 0, Math.PI * 2);
    ctx.fillStyle = "#09203f";
    ctx.fill();
    ctx.restore();

    const sectors = this.franchises.length > 0 ? this.franchises : [{ id: "NBA", colors: { primary: "#09203f" } }];
    const count = sectors.length;
    const slice = (Math.PI * 2) / count;
    const innerRadius = outerRadius - 5;

    for (let i = 0; i < count; i++) {
      const f = sectors[i];
      const start = this.angle + i * slice;
      const end = start + slice;
      const plate = getTeamPlate(f.id);
      const fillColor = f.colors?.primary || plate.bg || "#09203f";

      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, innerRadius, start, end);
      ctx.closePath();
      ctx.fillStyle = fillColor;
      ctx.fill();

      ctx.lineWidth = 1.5;
      ctx.strokeStyle = "rgba(255, 250, 240, 0.72)";
      ctx.stroke();

      // Siglas radiales
      const mid = start + slice / 2;
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(mid);
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      ctx.font = '700 11px "Oswald", sans-serif';
      ctx.fillStyle = getContrastText(fillColor);
      ctx.fillText(f.id, innerRadius - 8, 0);
      ctx.restore();
    }

    // Centro con el balón texturizado girando con la ruleta
    const hubRadius = Math.max(36, Math.round(innerRadius * 0.30));
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, hubRadius + 4, 0, Math.PI * 2);
    ctx.fillStyle = "#09203f";
    ctx.fill();

    ctx.beginPath();
    ctx.arc(cx, cy, hubRadius + 2, 0, Math.PI * 2);
    ctx.fillStyle = "#f5a60b";
    ctx.fill();

    ctx.beginPath();
    ctx.arc(cx, cy, hubRadius - 1, 0, Math.PI * 2);
    ctx.clip();
    ctx.translate(cx, cy);
    ctx.rotate(this.angle);

    if (this.ballLoaded) {
      const drawSize = (hubRadius - 1) * 2.24;
      ctx.drawImage(this.ballImage, -drawSize / 2, -drawSize / 2, drawSize, drawSize);
    } else {
      ctx.fillStyle = "#e85d22";
      ctx.fillRect(-hubRadius, -hubRadius, hubRadius * 2, hubRadius * 2);
    }
    ctx.restore();
  }

  spinToFranchise(franchiseId, durationMs = 2200) {
    if (this.animFrame) {
      cancelAnimationFrame(this.animFrame);
      this.animFrame = null;
    }

    const idx = this.franchises.findIndex((f) => f.id === franchiseId);
    if (idx < 0 || this.franchises.length === 0) {
      this.draw();
      return Promise.resolve();
    }

    const count = this.franchises.length;
    const slice = (Math.PI * 2) / count;
    const pointerAngle = -Math.PI / 2;
    const jitter = (Math.random() - 0.5) * slice * 0.45;
    const desiredMod = pointerAngle - (idx + 0.5) * slice + jitter;

    const twoPi = Math.PI * 2;
    const currentMod = ((this.angle % twoPi) + twoPi) % twoPi;
    const targetMod = ((desiredMod % twoPi) + twoPi) % twoPi;
    let deltaMod = targetMod - currentMod;
    if (deltaMod <= 0) deltaMod += twoPi;

    const extraTurns = 5 * twoPi;
    const startAngle = this.angle;
    const targetAngle = startAngle + extraTurns + deltaMod;
    const startTime = performance.now();

    return new Promise((resolve) => {
      const step = (now) => {
        const elapsed = now - startTime;
        const t = Math.min(1, elapsed / durationMs);
        this.angle = startAngle + (targetAngle - startAngle) * easeOutQuart(t);
        this.draw();

        if (t < 1) {
          this.animFrame = requestAnimationFrame(step);
        } else {
          this.angle = targetAngle;
          this.animFrame = null;
          this.draw();
          resolve();
        }
      };
      this.animFrame = requestAnimationFrame(step);
    });
  }
}

export function animateDecadeReel(el, validDecades, targetDecade, durationMs = 750) {
  if (!el) return Promise.resolve();
  const pool = validDecades && validDecades.length > 0 ? validDecades : [1980, 1990, 2000, 2010, 2020];
  el.classList.remove("decade-reel--locked");
  el.classList.add("decade-reel--rolling");

  const steps = 11;
  const stepMs = Math.max(45, Math.floor(durationMs / steps));

  return new Promise((resolve) => {
    let tick = 0;
    const timer = setInterval(() => {
      tick += 1;
      if (tick < steps) {
        const dec = pool[tick % pool.length];
        el.textContent = `${dec}s`;
      } else {
        clearInterval(timer);
        el.textContent = `${targetDecade}s`;
        el.classList.remove("decade-reel--rolling");
        el.classList.add("decade-reel--locked");
        resolve();
      }
    }, stepMs);
  });
}
