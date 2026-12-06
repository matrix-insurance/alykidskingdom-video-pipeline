// Aly Kids Kingdom storybook kit: everything a story can put on the page, drawn in wax crayon.
// Every prop is drawn live: outline first (prog 0 → 0.55), then coloured in (0.35 → 1).
// Coordinates are screen-space world units; U scales the kit to the frame (1 at 1080 px short side).
import { line, fill, dab, handCircle, ellipse, smooth, xf, BOIL } from './crayon.js';
import { part } from './rig.js';
import { clamp, hash } from '/core/lib.js';

export const INK = '#2d3263';
export const K = {
  yellow: '#f5c63c', orange: '#ec8a3c', red: '#d4483c', pink: '#ee8ea4', peach: '#f4c7a4', brown: '#7a4b31',
  ochre: '#e7b867', green: '#62a24c', sky: '#79acd9', violet: '#6a5aa6', white: '#fbfaf4', grey: '#9aa0ad',
  teal: '#3fa7a0', lime: '#a6cf4a', navy: '#2d3a7a',
};
const pr = (p, a, b) => clamp((p - a) / (b - a));
const LD = p => pr(p, 0, 0.55), FD = p => pr(p, 0.35, 1);
const lo = (o, k = 1, w = 7) => ({ col: INK, w: w * k, draw: LD(o.prog), seed: o.seed, p: 0.9 });
const fo = (o, col, extra = {}) => ({ col, draw: FD(o.prog), seed: o.seed + 3, p: 0.62, ...extra });

function T(o) { return pts => xf(pts, { x: o.x, y: o.y, s: o.s * (o.U || 1), sx: o.flip ? -1 : 1 }); }

// ——— faces (child-logic: dot eyes with a white catchlight, pink cheeks) ———
function face(C, P, o, ex, ey, er, mouthY, opts = {}) {
  if (FD(o.prog) < 0.6) return;
  const sc = o.s * (o.U || 1);
  const blink = opts.sleep || ((BOIL.step + Math.floor(hash(o.seed) * 40)) % 52 < 2);
  for (const sx of [-1, 1]) {
    const [cx, cy] = P([[ex * sx, ey]])[0];
    if (blink) line(C.l, [[cx - er * sc, cy], [cx + er * sc, cy + 2]], { col: INK, w: 5, seed: o.seed + sx });
    else { dab(C.l, cx, cy, er * sc, { col: INK, seed: o.seed + sx, p: 0.95 }); dab(C.l, cx - er * sc * 0.35, cy - er * sc * 0.35, er * sc * 0.32, { col: K.white, seed: o.seed + 7 + sx, p: 1 }); }
    const [kx, ky] = P([[ex * sx * 1.55, ey + er * 2.2]])[0];
    dab(C.f, kx, ky, er * sc * 1.1, { col: K.pink, seed: o.seed + 11 + sx, p: 0.55 });
  }
  const m = opts.sad ? -1 : 1;
  const mp = P([[-ex * 0.45, mouthY], [0, mouthY + 9 * m], [ex * 0.45, mouthY]]);
  line(C.l, smooth(mp, 6, false), { col: INK, w: 5, seed: o.seed + 21 });
  if (opts.sleep) {
    const [zx, zy] = P([[ex * 2.5, ey - 70]])[0];
    const k = (BOIL.step % 24) / 24;
    line(C.l, [[zx, zy - k * 30], [zx + 26 * sc, zy - k * 30], [zx, zy + 26 * sc - k * 30], [zx + 26 * sc, zy + 26 * sc - k * 30]], { col: K.navy, w: 5, seed: o.seed + 31 });
  }
}

// ——— characters ———
function bunny(C, o) {
  const P = T(o), col = o.col || K.white;
  const ear = sx => smooth([[sx * 30, -150], [sx * 52, -250], [sx * 70, -330], [sx * 88, -248], [sx * 70, -150]], 6);
  part(C, P(ear(-1)), fo(o, col), lo(o)); part(C, P(ear(1)), fo(o, col), lo(o));
  part(C, P(smooth([[-34, -210], [-48, -280], [-62, -160]], 6, false).concat([[-38, -170]])), fo(o, K.pink, { p: 0.5 }), null, { occ: false, kn: false });
  part(C, P(ellipse(0, 40, 105, 120, 40)), fo(o, col), lo(o));
  part(C, P(ellipse(0, -110, 95, 85, 40)), fo(o, col), lo(o));
  part(C, P(ellipse(-60, 150, 50, 22, 20)), fo(o, col), lo(o)); part(C, P(ellipse(60, 150, 50, 22, 20)), fo(o, col), lo(o));
  if (FD(o.prog) > 0.5) { const [nx, ny] = P([[0, -92]])[0]; dab(C.l, nx, ny, 9 * o.s * (o.U || 1), { col: K.pink, seed: o.seed + 5 }); }
  face(C, P, o, 36, -118, 10, -70, o);
}
function cat(C, o) {
  const P = T(o), col = o.col || K.orange;
  part(C, P(smooth([[95, 120], [150, 60], [165, -30], [140, -60]], 6, false).concat([[150, -40], [178, 40], [120, 140]])), fo(o, col), lo(o));
  part(C, P(ellipse(0, 50, 100, 110, 40)), fo(o, col), lo(o));
  part(C, P([[-95, -120], [-80, -230], [-25, -175]]), fo(o, col), lo(o)); part(C, P([[95, -120], [80, -230], [25, -175]]), fo(o, col), lo(o));
  part(C, P(ellipse(0, -110, 100, 82, 40)), fo(o, col), lo(o));
  if (LD(o.prog) > 0.8) for (const s of [-1, 1]) for (const k of [-1, 1]) line(C.l, P([[s * 40, -88 + k * 6], [s * 105, -95 + k * 16]]), { col: INK, w: 3, seed: o.seed + s * 3 + k });
  face(C, P, o, 36, -122, 10, -78, o);
}
function puppy(C, o) {
  const P = T(o), col = o.col || K.ochre;
  part(C, P(ellipse(0, 50, 100, 110, 40)), fo(o, col), lo(o));
  part(C, P(ellipse(0, -105, 98, 88, 40)), fo(o, col), lo(o));
  part(C, P(ellipse(-100, -95, 32, 70, 24, 0, Math.PI * 2, 0.35)), fo(o, K.brown), lo(o));
  part(C, P(ellipse(100, -95, 32, 70, 24, 0, Math.PI * 2, -0.35)), fo(o, K.brown), lo(o));
  part(C, P(ellipse(0, -72, 42, 30, 24)), fo(o, K.white), lo(o, 0.7));
  if (FD(o.prog) > 0.5) { const [nx, ny] = P([[0, -86]])[0]; dab(C.l, nx, ny, 12 * o.s * (o.U || 1), { col: INK, seed: o.seed + 5 }); }
  face(C, P, o, 38, -122, 10, -60, o);
}
function bear(C, o) {
  const P = T(o), col = o.col || K.brown;
  part(C, P(handCircle(-78, -175, 36, o.seed + 1, 0)), fo(o, col), lo(o)); part(C, P(handCircle(78, -175, 36, o.seed + 2, 0)), fo(o, col), lo(o));
  part(C, P(ellipse(0, 50, 110, 115, 40)), fo(o, col), lo(o));
  part(C, P(ellipse(0, 60, 60, 66, 30)), fo(o, K.ochre), lo(o, 0.6));
  part(C, P(ellipse(0, -110, 102, 90, 40)), fo(o, col), lo(o));
  part(C, P(ellipse(0, -78, 40, 28, 24)), fo(o, K.ochre), lo(o, 0.7));
  if (FD(o.prog) > 0.5) { const [nx, ny] = P([[0, -90]])[0]; dab(C.l, nx, ny, 12 * o.s * (o.U || 1), { col: INK, seed: o.seed + 5 }); }
  face(C, P, o, 40, -126, 10, -62, o);
}
function duck(C, o) {
  const P = T(o), col = o.col || K.yellow;
  part(C, P(smooth([[-120, 40], [-60, -10], [60, -10], [130, 30], [170, 0], [140, 90], [40, 140], [-90, 120]], 8)), fo(o, col), lo(o));
  part(C, P(ellipse(-40, -95, 80, 76, 36)), fo(o, col), lo(o));
  part(C, P(smooth([[-125, -88], [-185, -80], [-122, -62]], 6)), fo(o, K.orange), lo(o, 0.8));
  part(C, P(smooth([[-10, 40], [60, 10], [110, 50], [40, 80]], 6)), fo(o, K.orange, { p: 0.45 }), lo(o, 0.6));
  face(C, P, { ...o, x: o.x }, 28, -112, 9, -60, { ...o, sad: o.sad });
}
const CHARS = { bunny, cat, puppy, bear, duck };

// ——— things ———
function sun(C, o) {
  const P = T(o);
  for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2 + (BOIL.step % 48) / 48 * 0.2; line(C.l, P([[Math.cos(a) * 140, Math.sin(a) * 140], [Math.cos(a) * 200, Math.sin(a) * 200]]), { col: K.orange, w: 9, draw: LD(o.prog), seed: o.seed + i }); }
  part(C, P(handCircle(0, 0, 115, o.seed)), fo(o, K.yellow, { p: 0.75 }), { ...lo(o), col: K.orange });
  face(C, P, o, 38, -10, 9, 40, o);
}
function moon(C, o) {
  const P = T(o);
  const cres = [...ellipse(0, 0, 120, 120, 40, -1.9, 1.9)].concat(ellipse(-55, 0, 92, 100, 30, 1.6, -1.6).slice(0));
  part(C, P(smooth(cres.filter((_, i) => i % 2 === 0), 4)), fo(o, K.yellow, { p: 0.7 }), lo(o));
  if (FD(o.prog) > 0.6) { const [ex, ey] = P([[70, -20]])[0]; line(C.l, [[ex - 10, ey], [ex + 10, ey + 2]], { col: INK, w: 5, seed: o.seed + 2 }); }
}
function star(C, o) {
  const P = T(o), pts = [];
  for (let i = 0; i < 10; i++) { const a = -Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 26 : 62; pts.push([Math.cos(a) * r, Math.sin(a) * r]); }
  part(C, P(pts), fo(o, K.yellow, { p: 0.8, gap: 6, w: 8 }), { ...lo(o, 0.7), col: K.orange });
}
function cloud(C, o) {
  const P = T(o);
  const pts = []; const bumps = [[-110, 10, 60], [-50, -40, 75], [30, -50, 80], [100, -5, 62], [40, 30, 60], [-40, 32, 60]];
  for (let i = 0; i < 64; i++) { const a = i / 64 * Math.PI * 2; let best = 0; for (const [bx, by, r] of bumps) { const c = Math.cos(a), s = Math.sin(a); const t = bx * c + by * s + Math.sqrt(Math.max(0, r * r - (bx * s - by * c) ** 2)); best = Math.max(best, t); } pts.push([Math.cos(a) * best, Math.sin(a) * best]); }
  part(C, P(pts), fo(o, K.white, { p: 0.85 }), { ...lo(o, 0.8), col: K.sky });
}
function tree(C, o) {
  const P = T(o);
  part(C, P([[-28, 260], [-22, 40], [22, 40], [30, 260]]), fo(o, K.brown), lo(o));
  const crown = []; for (let i = 0; i < 14; i++) { const a = i / 14 * Math.PI * 2; const r = 150 + (i % 2 ? 22 : -8); crown.push([Math.cos(a) * r * 1.05, -40 + Math.sin(a) * r * 0.9]); }
  part(C, P(smooth(crown, 5)), fo(o, K.green, { cross: true }), lo(o));
  if (FD(o.prog) > 0.8 && o.fruit !== false) for (let i = 0; i < 5; i++) { const [ax, ay] = P([[-90 + i * 45 + hash(o.seed + i) * 20, -80 + hash(o.seed + i * 3) * 110]])[0]; dab(C.l, ax, ay, 15 * o.s * (o.U || 1), { col: K.red, seed: o.seed + i }); }
}
function flower(C, o) {
  const P = T(o), col = o.col || [K.pink, K.violet, K.red, K.orange][Math.floor(hash(o.seed) * 4)];
  line(C.l, P([[0, 200], [4, 120], [-4, 40]]), { col: K.green, w: 9, draw: LD(o.prog), seed: o.seed });
  part(C, P(ellipse(-30, 140, 34, 14, 16, 0, Math.PI * 2, -0.5)), fo(o, K.green), lo(o, 0.6));
  for (let i = 0; i < 6; i++) { const a = i / 6 * Math.PI * 2; part(C, P(handCircle(Math.cos(a) * 46, Math.sin(a) * 46, 32, o.seed + i, 0, 24)), fo(o, col), lo(o, 0.7)); }
  part(C, P(handCircle(0, 0, 30, o.seed + 9, 0, 24)), fo(o, K.yellow, { p: 0.8 }), lo(o, 0.7));
}
function house(C, o) {
  const P = T(o);
  part(C, P([[-170, 210], [-170, -30], [170, -30], [170, 210]]), fo(o, K.ochre), lo(o));
  part(C, P([[-205, -20], [0, -215], [205, -20]]), fo(o, K.red, { cross: true }), lo(o));
  part(C, P([[-40, 210], [-40, 70], [40, 70], [40, 210]]), fo(o, K.brown), lo(o));
  part(C, P([[75, 20], [140, 20], [140, 85], [75, 85]]), fo(o, o.night ? K.yellow : K.sky, { p: 0.75 }), lo(o, 0.8));
  part(C, P([[-140, 20], [-75, 20], [-75, 85], [-140, 85]]), fo(o, o.night ? K.yellow : K.sky, { p: 0.75 }), lo(o, 0.8));
}
function rainbow(C, o) {
  const P = T(o), cols = [K.red, K.orange, K.yellow, K.green, K.sky, K.violet];
  cols.forEach((col, i) => { const r = 300 - i * 30; line(C.l, P(ellipse(0, 120, r, r * 0.9, 40, Math.PI, Math.PI * 2)), { col, w: 26, draw: pr(o.prog, i * 0.1, 0.5 + i * 0.1), seed: o.seed + i, p: 0.85 }); });
}
function balloon(C, o) {
  const P = T(o), col = o.col || K.red;
  line(C.l, P(smooth([[0, 95], [12, 160], [-10, 230], [6, 300]], 6, false)), { col: INK, w: 4, draw: LD(o.prog), seed: o.seed });
  part(C, P(ellipse(0, 0, 80, 98, 36)), fo(o, col, { p: 0.75 }), lo(o));
  if (FD(o.prog) > 0.7) { const [hx, hy] = P([[-28, -40]])[0]; dab(C.l, hx, hy, 12 * o.s * (o.U || 1), { col: K.white, seed: o.seed + 4 }); }
}
function apple(C, o) {
  const P = T(o);
  part(C, P(smooth([[0, -40], [55, -60], [80, 0], [45, 70], [0, 55], [-45, 70], [-80, 0], [-55, -60]], 6)), fo(o, K.red, { p: 0.75 }), lo(o));
  line(C.l, P([[0, -40], [6, -78]]), { col: K.brown, w: 8, draw: LD(o.prog), seed: o.seed });
  part(C, P(ellipse(30, -70, 28, 12, 16, 0, Math.PI * 2, -0.4)), fo(o, K.green), lo(o, 0.6));
}
function boat(C, o) {
  const P = T(o);
  part(C, P([[-190, 40], [190, 40], [130, 120], [-130, 120]]), fo(o, K.red), lo(o));
  line(C.l, P([[0, 40], [0, -210]]), { col: K.brown, w: 9, draw: LD(o.prog), seed: o.seed });
  part(C, P([[8, -200], [8, 20], [150, 20]]), fo(o, K.white, { p: 0.85 }), lo(o));
  for (let i = 0; i < 3; i++) line(C.l, P(smooth([[-240, 135 + i * 24], [-120, 120 + i * 24], [0, 140 + i * 24], [120, 120 + i * 24], [240, 138 + i * 24]], 6, false)), { col: K.sky, w: 8, draw: LD(o.prog), seed: o.seed + i });
}
function cake(C, o) {
  const P = T(o);
  part(C, P([[-140, 120], [-140, 0], [140, 0], [140, 120]]), fo(o, K.pink), lo(o));
  part(C, P(smooth([[-150, 10], [-150, -40], [150, -40], [150, 10], [100, 30], [60, 5], [0, 30], [-60, 5], [-100, 30]], 4)), fo(o, K.white, { p: 0.85 }), lo(o));
  for (let i = -1; i <= 1; i++) { part(C, P([[i * 70 - 10, -40], [i * 70 - 10, -110], [i * 70 + 10, -110], [i * 70 + 10, -40]]), fo(o, K.sky), lo(o, 0.6)); if (FD(o.prog) > 0.8) { const [fx, fy] = P([[i * 70, -130 - (BOIL.step % 2) * 4]])[0]; dab(C.l, fx, fy, 13 * o.s * (o.U || 1), { col: K.orange, seed: o.seed + i, sq: 1.5 }); } }
}
function butterfly(C, o) {
  const P = T(o), col = o.col || K.violet;
  const flap = 0.75 + 0.25 * Math.abs(Math.sin(BOIL.step * 0.9));
  for (const s of [-1, 1]) { part(C, xf(P(handCircle(s * 55, -30, 50, o.seed + s, 0, 24)), { x: 0 }).map(([x, y]) => [o.x + (x - o.x) * flap, y]), fo(o, col), lo(o, 0.7)); part(C, P(handCircle(s * 45, 40, 34, o.seed + s * 2, 0, 20)).map(([x, y]) => [o.x + (x - o.x) * flap, y]), fo(o, K.pink), lo(o, 0.7)); }
  part(C, P(ellipse(0, 0, 12, 60, 16)), fo(o, INK), lo(o, 0.6));
}
function mountain(C, o) {
  const P = T(o);
  part(C, P([[-320, 200], [-120, -170], [10, 10], [140, -230], [330, 200]]), fo(o, K.violet, { p: 0.45, cross: true }), lo(o));
  part(C, P([[140, -230], [95, -150], [130, -165], [160, -140], [180, -160]]), fo(o, K.white), lo(o, 0.6));
}
const THINGS = { sun, moon, star, cloud, tree, flower, house, rainbow, balloon, apple, boat, cake, butterfly, mountain };
export const KIT = { ...CHARS, ...THINGS };
export const CHARACTERS = Object.keys(CHARS);
export const OBJECTS = Object.keys(THINGS);
