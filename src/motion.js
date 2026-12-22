// How he and the string move. Same maths as film.html, with no drawing in it: 2D and 3D can both use it.
const W = 1920;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const mix = (a, b, k) => a + (b - a) * k;
const easeInOut = x => x < .5 ? 4 * x ** 3 : 1 - (2 - 2 * x) ** 3 / 2;
let T = null;
export const useTiming = timing => { T = timing; };

export const R = 264;                 // body radius at rest: 487 px wide even at full stretch (25% = 480)
export const FLOOR = 912, ROPE = 40;  // top edge of the string at rest, and its thickness
const JUMP = 330, SPAN = 880;  // height of the parabola, pan -0.5..0.5 -> left..right
const HZ = 4, DAMP = 5;        // the string's ring
const DIP_W = 330;             // half-width of the dip
const HOLD = 1 / (2 * HZ);     // he rides the string for the first half swing, down and back up
const STRETCH = 1.16, SQUASH = .6, LEAN = .2;

const spotX = e => W / 2 + e.pan * SPAN;
export const wrap = s => ((s % T.duration) + T.duration) % T.duration;

// Every landing, with the air time that follows it. The dip is as deep as the speed demands,
// so he meets and leaves the string without a jump in velocity.
export function landings() {
  const h = T.events.filter(e => e.name === 'bounce').sort((a, b) => a.t - b.t);
  return h.map((e, i) => {
    const next = h[(i + 1) % h.length], gap = wrap(next.t - e.t) || T.duration, air = gap - HOLD;
    return { t: e.t, x: spotX(e), next: spotX(next), air, dip: 4 * JUMP / air / (2 * Math.PI * HZ) };
  });
}
// How far the string hangs below rest at X. Every landing still rings, so nothing ever pops.
export function sag(X, t, hits) {
  let y = 0;
  for (const h of hits) {
    const s = wrap(t - h.t), swing = Math.sin(2 * Math.PI * HZ * s) * Math.exp(-DAMP * Math.max(0, s - HOLD));
    y += h.dip * swing * Math.exp(-(((X - h.x) / DIP_W) ** 2));
  }
  return y;
}
// The whole pose for second t.
export function pose(t, hits) {
  const h = hits.reduce((a, b) => wrap(t - b.t) < wrap(t - a.t) ? b : a);
  const s = wrap(t - h.t), dir = Math.sign(h.next - h.x);
  const q = clamp(s / HOLD), p = clamp((s - HOLD) / h.air);       // on the string, then in the air
  const press = s < HOLD ? Math.min(1, 1.03 * Math.sin(Math.PI * q) ** 2) : 0;   // 1.03: a real frame reaches full squash
  const v = Math.abs(1 - 2 * p);
  const st = mix(1 + (STRETCH - 1) * v * v, SQUASH, press);       // height; width keeps the volume
  const x = mix(h.x, h.next, p), rise = 4 * p * (1 - p);
  const foot = s < HOLD ? FLOOR + sag(h.x, t, hits) : FLOOR - JUMP * rise;
  const a = R / Math.sqrt(st), b = R * st;
  const lean = dir * LEAN * (1 - 2 * p) * (1 - press);
  const cy = foot - Math.hypot(a * Math.sin(lean), b * Math.cos(lean));   // lowest point = foot
  // he looks at the next landing spot; the gaze swings over while he is on the string
  const tx = mix(h.x, h.next, easeInOut(q)), dx = tx - x, dy = FLOOR - cy, d = Math.hypot(dx, dy);
  const look = [dx / d, dy / d];
  // the face slides over the round body towards the gaze; near = how far the eye sits in front of his centre
  const fx = look[0] * R * .34, fy = -R * .2 + look[1] * R * .3;
  const eyes = [-1, 1].map(k => {
    const ex = fx + k * R * .3; return { ex, fy, near: a * Math.sqrt(1 - (ex / R) ** 2 - (fy / R) ** 2) };
  });
  return { x, cy, a, b, st, press, lean, rise, look, eyes, height: Math.max(0, FLOOR - foot),
           width: 2 * Math.hypot(a * Math.cos(lean), b * Math.sin(lean)) };
}
