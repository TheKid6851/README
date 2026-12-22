import { W, H, scaleAt, blurAt } from './camera.js';
// x right, y up, z towards the lens.
const unit = v => { const l = Math.hypot(...v); return v.map(x => x / l); };
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const lin = c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4;
const enc = c => 255 * (c <= .0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - .055);
const rgb = h => [1, 3, 5].map(i => lin(parseInt(h.slice(i, i + 2), 16) / 255));

const Q = Math.SQRT1_2;
const KEY  = { dir: [-Q * Q, Q, Q * Q], power: 1, tint: [1, .93, .84] };        // 45 to the side, 45 above, warm
const FILL = { dir: unit([.75, .1, .65]), power: 1 / 6, tint: [.8, .98, 1.12] };  // 1/6 of the key, cooler
const RIM  = { dir: unit([.7, -.3, -.55]), power: 2.6, tint: [1, .95, .86] };    // behind him, small and bright
const SOFT = .3;                                                               // the key is a big soft lamp
const BG = '#0F6E66', INK = '43,23,18', DEEP = '3,28,27';

// A lit ball as a picture. Everything round is painted with it, so everything has the same lamps.
export function litBall(hex, r, rim) {
  const c = document.createElement('canvas'); c.width = c.height = 2 * r + 4;
  const g = c.getContext('2d'), im = g.createImageData(c.width, c.width), base = rgb(hex);
  for (let j = 0, o = 0; j < c.width; j++) for (let i = 0; i < c.width; i++, o += 4) {
    let x = (i + .5 - c.width / 2) / r, y = -(j + .5 - c.width / 2) / r; const d = Math.hypot(x, y);
    if (d > 1 + 1 / r) continue;
    if (d > .9999) { x *= .9999 / d; y *= .9999 / d; }
    const n = [x, y, Math.sqrt(1 - x * x - y * y)];
    const k = Math.max(0, (dot(n, KEY.dir) + SOFT) / (1 + SOFT)) * KEY.power;
    const f = (.5 + .5 * dot(n, FILL.dir)) * FILL.power;
    const e = Math.max(0, dot(n, RIM.dir) - .2) / .61, m = rim * RIM.power * e ** 3.5;
    for (let q = 0; q < 3; q++)                         // the hex is the colour where the key falls well
      im.data[o + q] = enc(Math.min(1, base[q] * (k * KEY.tint[q] / .78 + f * FILL.tint[q]) + m * RIM.tint[q] * .6));
    im.data[o + 3] = 255 * Math.min(1, Math.max(0, (1 - d) * r + .5));
  }
  g.putImageData(im, 0, 0);
  return { c, r };
}
// Paint a lit ball as an ellipse leaning by lean. The shading stays with the lamps, not with the body.
export function paintBall(g, ball, x, y, a, b, lean) {
  g.save(); g.translate(x, y); g.rotate(lean); g.scale(a / ball.r, b / ball.r); g.rotate(-lean);
  g.drawImage(ball.c, -ball.c.width / 2, -ball.c.width / 2); g.restore();
}

// ---- the place: round bushes on a ground plane, three depths ------------------------------
const GROUND = 1500, MID = [W / 2, 700], LW = 3400, LH = 1700;
const LAYERS = [
  { z: 7500, hex: '#0E655E', items: [[-2300, 950], [-900, 620], [350, 1150], [1900, 760], [3200, 1050], [4500, 700]] },
  { z: 3600, hex: '#0C5751', items: [[-1150, 560], [-150, 330], [980, 420], [2150, 620], [2950, 380]] },
  { z: 1700, hex: '#0A4742', items: [[-420, 400], [60, 210], [1720, 260], [2230, 440]] },
];
const balls = {}, memo = new Map();
function layer(l, cam) {                                // same inputs, same picture: kept only for speed
  const s = scaleAt(cam, l.z), blur = Math.round(blurAt(cam, l.z) * 4) / 4, key = [l.z, s, blur].join();
  if (memo.has(key)) return memo.get(key);
  const raw = document.createElement('canvas'), out = document.createElement('canvas');
  raw.width = out.width = LW; raw.height = out.height = LH;
  const g = raw.getContext('2d'), ball = balls[l.hex] ??= litBall(l.hex, 500, 0);
  g.setTransform(s, 0, 0, s, LW / 2 - MID[0] * s, LH / 2 - MID[1] * s);
  for (const [x, r] of l.items) {                       // contact shadow first, then the bush
    g.save(); g.translate(x + r * .25, GROUND); g.scale(1, .16);
    const d = g.createRadialGradient(0, 0, r * .3, 0, 0, r * 1.35);
    d.addColorStop(0, `rgba(${DEEP},.7)`); d.addColorStop(1, `rgba(${DEEP},0)`);
    g.fillStyle = d; g.beginPath(); g.arc(0, 0, r * 1.35, 0, 7); g.fill(); g.restore();
    paintBall(g, ball, x, GROUND - r * .82, r, r * .84, 0);
  }
  const o = out.getContext('2d'); o.filter = `blur(${blur / 2}px)`; o.drawImage(raw, 0, 0);
  if (memo.size > 40) memo.clear();
  memo.set(key, out); return out;
}
export function drawPlace(g, cam) {
  g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = BG; g.fillRect(0, 0, W, H);
  const b = blurAt(cam, 9000), q = g.createLinearGradient(0, H / 2 - b, 0, H);     // horizon, already soft
  q.addColorStop(0, 'rgba(9,68,63,0)'); q.addColorStop(.25, 'rgba(9,68,63,.55)'); q.addColorStop(1, 'rgba(9,68,63,1)');
  g.fillStyle = q; g.fillRect(0, H / 2 - b, W, H);
  for (const l of LAYERS) {
    const s = scaleAt(cam, l.z);
    g.drawImage(layer(l, cam), W / 2 + (MID[0] - cam.x) * s - LW / 2, H / 2 + (MID[1] - cam.y) * s - LH / 2);
  }
}

// ---- the string and what falls on it ----------------------------------------------------
export function drawString(g, sagAt, floor, rope, h) {
  const path = off => { g.beginPath(); for (let X = -400; X <= W + 400; X += 8) g.lineTo(X, floor + rope / 2 + off + sagAt(X)); };
  const stroke = (style, width, off) => { g.strokeStyle = style; g.lineWidth = width; path(off); g.stroke(); };
  const pool = (x, r, k) => {
    const s = g.createLinearGradient(x - r, 0, x + r, 0);
    for (const [o, m] of [[0, 0], [.25, .6], [.5, 1], [.75, .6], [1, 0]]) s.addColorStop(o, `rgba(${INK},${k * m})`);
    stroke(s, rope, 0);
  };
  g.lineCap = 'butt'; g.lineJoin = 'round';
  stroke('#2C7F76', rope, 0); stroke('#1C5F58', rope * .34, rope * .33); stroke('#5DA79D', rope * .14, -rope * .36);
  // key shadow: slides away from the lamp as he rises. Contact shadow: stays under him and shrinks.
  const up = h.height * -KEY.dir[0] / KEY.dir[1];
  pool(h.x + up, h.a * (1 - .3 * h.rise), .6 * (1 - .75 * h.rise));
  pool(h.x, h.a * (.9 - .5 * h.rise), .7 * (1 - h.rise) ** 2);
}
