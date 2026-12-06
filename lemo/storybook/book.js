// Storybook film: pages laid side by side on one long sheet of paper; the camera trucks from page to page.
// On each page the background, then every prop, is drawn live in crayon; the narration is printed at the bottom.
import { layer, clear, line, fill, text, CAM, BOIL, W, H } from './crayon.js';
import { group, clearGroup, knock } from './rig.js';
import { KIT, INK, K } from './props.js';
import { clamp, lerp, eio } from '/core/lib.js';

let D; const U = Math.min(W, H) / 1080;
const BG = group(), PG = group(), SUBK = layer(), SUBT = layer();
export function init(data) { D = data; }

const SKY = { day: [K.sky, 0.32], sunset: [K.orange, 0.34], night: [K.navy, 0.7], rain: [K.grey, 0.4] };
const GROUND = { grass: K.green, sand: K.ochre, snow: K.white, water: K.sky, flowers: K.lime };

function camAt(t) {
  const P = D.pages; let i = 0;
  while (i + 1 < P.length && t >= P[i + 1].t0) i++;
  const pg = P[i];
  const cx = (i + 0.5) * W, cy = H / 2;
  const prev = i > 0 ? (i - 0.5) * W : cx;
  const u = eio(clamp((t - pg.t0) / 0.9));
  const z = 1 + 0.05 * clamp((t - pg.t0) / Math.max(1, pg.t1 - pg.t0));
  return { x: lerp(prev, cx, i > 0 ? u : 1), y: cy, s: z, i };
}

function drawBackground(pg, i, t) {
  const x0 = i * W, gy = H * pg.groundY;
  const p = clamp((t - pg.t0 - 0.5) / 0.9);
  const [sc, sp] = SKY[pg.sky] || SKY.day;
  fill(BG.f, [[x0 - 30, -30], [x0 + W + 30, -30], [x0 + W + 30, gy + 20], [x0 - 30, gy + 20]], { col: sc, p: sp, draw: p, seed: 50 + i, gap: 16 * U, w: 15 * U, over: 0 });
  const gcol = GROUND[pg.ground] || K.green;
  const top = []; for (let k = 0; k <= 12; k++) top.push([x0 - 20 + k * (W + 40) / 12, gy + Math.sin(k * 1.3 + i) * 14 * U]);
  fill(BG.f, [...top, [x0 + W + 20, H + 30], [x0 - 20, H + 30]], { col: gcol, p: 0.55, draw: p, seed: 70 + i, gap: 14 * U, w: 14 * U });
  line(BG.l, top, { col: INK, w: 6, draw: clamp(p * 1.6), seed: 90 + i, boil: 0.6 });
}

function drawPage(pg, i, t) {
  const last = i === D.pages.length - 1;
  if (t < pg.t0 - 1.2 || (!last && t > pg.t1 + 1.2)) return;
  drawBackground(pg, i, t);
  const x0 = i * W;
  if (i === 0 && D.title) {
    const r = clamp((t - pg.t0 - 0.4) / 1.6);
    const words = D.title.split(' '); const lines = [];
    let cur = '';
    for (const w of words) { const s = (cur + ' ' + w).trim(); if (s.length > 16 && cur) { lines.push(cur); cur = w; } else cur = s; }
    lines.push(cur);
    lines.forEach((ln, k) => text(PG.l, ln, (x0 + W / 2 - CAM.x) * CAM.s + W / 2, (H * 0.12 + k * 100 * U - CAM.y) * CAM.s + H / 2,
      { size: 92 * U * CAM.s, font: 'Gaegu', weight: 700, col: INK, reveal: clamp(r * 1.4 - k * 0.3), seed: 300 + k }));
  }
  for (const pr of pg.props) {
    const prog = clamp((t - pr.t0) / Math.max(0.3, pr.t1 - pr.t0));
    if (prog <= 0) continue;
    const draw = KIT[pr.k]; if (!draw) continue;
    let yoff = 0;
    const on = t > pr.t1 && (t < pg.t1 || last);
    if (on && pr.act === 'hop') yoff = -46 * U * Math.abs(Math.sin(Math.PI * BOIL.step / 6));
    if (on && pr.act === 'happy') yoff = -14 * U * Math.abs(Math.sin(Math.PI * BOIL.step / 3));
    if (on && pr.act === 'fly') yoff = -18 * U * Math.sin(BOIL.step / 4);
    draw(PG, { x: x0 + pr.x * W, y: pr.y * H + yoff, s: pr.s, U, prog, seed: pr.seed, flip: pr.flip, col: pr.col,
      sleep: on && pr.act === 'sleep', sad: on && pr.act === 'sad', night: pg.sky === 'night' });
  }
}

function drawSubs(t) {
  for (const pg of D.pages) for (const L of pg.lines) {
    if (t < L.t0 || t > L.t1) continue;
    const r = clamp((t - L.t0) / 0.35);
    const g = SUBT.g; g.font = `400 ${58 * U}px "Patrick Hand"`;
    const words = L.text.split(' '); const rows = []; let cur = '';
    for (const w of words) { const s = (cur + ' ' + w).trim(); if (g.measureText(s).width > W * 0.84 && cur) { rows.push(cur); cur = w; } else cur = s; }
    rows.push(cur);
    const lh = 70 * U, y0 = H - 70 * U - (rows.length - 1) * lh;
    const kg = SUBK.g; kg.fillStyle = '#000';
    kg.beginPath();
    const pw = Math.max(...rows.map(s => g.measureText(s).width)) + 70 * U;
    const top = y0 - 60 * U, bot = y0 + (rows.length - 1) * lh + 26 * U;
    for (let k = 0; k <= 16; k++) { const x = W / 2 - pw / 2 + pw * k / 16; kg.lineTo(x, top + Math.sin(k * 2.1) * 6 * U); }
    for (let k = 16; k >= 0; k--) { const x = W / 2 - pw / 2 + pw * k / 16; kg.lineTo(x, bot + Math.sin(k * 1.7) * 6 * U); }
    kg.closePath(); kg.fill();
    rows.forEach((s, k) => text(SUBT, s, W / 2, y0 + k * lh, { size: 58 * U, col: INK, reveal: clamp(r * 1.2 - k * 0.2), seed: 500 + k }));
  }
}

function drawEnd(t) {
  const e = D.end; if (!e || t < e.t0) return;
  const r = clamp((t - e.t0) / 1.2);
  text(SUBT, e.text, W / 2, H * 0.14, { size: 120 * U, font: 'Gaegu', weight: 700, col: INK, reveal: r, seed: 777 });
}

export function frame(comp, t) {
  const cam = camAt(t);
  CAM.x = cam.x; CAM.y = cam.y; CAM.s = cam.s;
  clearGroup(BG); clearGroup(PG); clear(SUBK); clear(SUBT);
  D.pages.forEach((pg, i) => drawPage(pg, i, t));
  drawSubs(t); drawEnd(t);
  comp.paperCam(CAM.x * 0.6, CAM.y * 0.6, CAM.s / 0.6);
  comp.begin();
  comp.group(BG); comp.group(PG);
  comp.knock(SUBK.c); comp.crayon(SUBT.c);
  comp.finish({ vig: 0.28 });
}
