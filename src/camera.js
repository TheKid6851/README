// The camera: a real pinhole on a 36 mm wide sensor. World units are film pixels at the hero's depth (z = 0).
// It looks straight ahead and never crosses the line, so left to right in the world is left to right on screen.
export const W = 1920, H = 1080;
const mm = f => f / 36 * W;                       // focal length in px
const APERTURE = 1.5;                             // iris width in world units per mm of lens: same f-number for all

// Three lenses, no others. size = scale of the hero; the distance follows from the lens.
const RIG = {
  35: { size: 1.0,  aim: () => [W / 2, H / 2] },                                    // the place: locked off
  50: { size: 1.25, aim: h => [W / 2 + (h.x - W / 2) * .7, 447 + (h.cy - 318) * .46] },   // the action: follows him
  85: { size: 2.0,  aim: h => [h.x + 90 * h.look[0], h.cy + 10] },                  // the face: stays with it
};

const wrap = (t, d) => ((t % d) + d) % d;
// Cuts sit half a frame before their beat, so the open shutter never mixes two shots.
export function shotAt(t, T) {
  const at = s => wrap(t - (s.t - .5 / T.fps), T.duration);
  return T.shots.reduce((a, b) => at(b) < at(a) ? b : a);
}
// hero(t) gives his pose. The operator's hand is an average over a window around t: smooth, and still made of t alone.
export function cameraAt(t, T, hero) {
  const shot = shotAt(t, T), rig = RIG[shot.lens];
  if (!rig) throw Error(`no ${shot.lens} mm lens: use 35, 50 or 85`);
  const F = mm(shot.lens), D = F / rig.size, n = 12, half = .15;
  let x = 0, y = 0, sum = 0;
  for (let k = -n; k <= n; k++) {
    const w = 1 + Math.cos(Math.PI * k / (n + 1)), [ax, ay] = rig.aim(hero(t + half * k / n));
    x += w * ax; y += w * ay; sum += w;
  }
  const eye = Math.max(...hero(t).eyes.map(e => e.near));      // the eye closest to the lens
  return { shot, F, D, x: x / sum, y: y / sum, focus: D - eye, iris: APERTURE * shot.lens };
}
export const scaleAt = (c, z) => c.F / (c.D + z);
// Width in px of the blur a point at depth z gets. The hero and the string are the subject and stay sharp.
export const blurAt = (c, z) => c.iris * c.F / c.focus * Math.abs(c.D + z - c.focus) / (c.D + z);
export function enter(g, c) {                                  // draw at z = 0 in world units
  const s = scaleAt(c, 0); g.setTransform(s, 0, 0, s, W / 2 - c.x * s, H / 2 - c.y * s);
}
