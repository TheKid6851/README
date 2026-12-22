"""film.html -> video.mp4. Needs: pip install playwright imageio-ffmpeg ; playwright install chromium
python render.py [start] [end] [--sub 16] [--shutter 0.5] [--still 1.25]"""
import argparse, functools, http.server, json, pathlib, queue, subprocess, sys, threading, time
import imageio_ffmpeg
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
T = json.loads((HERE / "timing.json").read_text())
ap = argparse.ArgumentParser()
ap.add_argument("start", nargs="?", type=float, default=0)
ap.add_argument("end", nargs="?", type=float, default=T["duration"])
ap.add_argument("--sub", type=int, default=16, help="pictures averaged into one frame")
ap.add_argument("--shutter", type=float, default=0.5, help="0.5 = 180 degree shutter")
ap.add_argument("--still", type=float, help="save this second as an image in qa/ and stop")
ap.add_argument("--out", default="video.mp4")
a = ap.parse_args()

# GPU flag per system. Without it headless Chromium may draw on the CPU.
GPU = {"win32": ["--use-angle=d3d11"], "darwin": ["--use-angle=metal"]}.get(
    sys.platform, ["--use-gl=angle", "--use-angle=vulkan", "--enable-features=Vulkan"])

# In the page: add N pictures as linear light in a float buffer, then encode back to sRGB.
JS = """
() => { const c = document.getElementById('film'), W = c.width, H = c.height;
const o = new OffscreenCanvas(W, H), g = o.getContext('webgl2', {antialias: false});
g.getExtension('EXT_color_buffer_float'); g.getExtension('EXT_float_blend');
const prog = fs => { const p = g.createProgram();
  for (const [k, s] of [[g.VERTEX_SHADER, `#version 300 es
    out vec2 v; void main(){ v = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 2.; gl_Position = vec4(v*2.-1., 0, 1); }`],
    [g.FRAGMENT_SHADER, `#version 300 es
    precision highp float; in vec2 v; uniform sampler2D s; uniform float n; out vec4 c; void main(){ ` + fs + '}']]) {
    const h = g.createShader(k); g.shaderSource(h, s); g.compileShader(h); g.attachShader(p, h); }
  g.linkProgram(p); return p; };
const add = prog('vec3 x = texture(s, v).rgb; c = vec4(mix(x/12.92, pow((x+.055)/1.055, vec3(2.4)), step(.04045, x)), 1) / n;');
const enc = prog('vec3 x = texture(s, v).rgb; c = vec4(mix(x*12.92, 1.055*pow(x, vec3(1./2.4))-.055, step(.0031308, x)), 1);');
const tex = () => { const t = g.createTexture(); g.bindTexture(g.TEXTURE_2D, t);
  for (const f of [g.TEXTURE_MIN_FILTER, g.TEXTURE_MAG_FILTER]) g.texParameteri(g.TEXTURE_2D, f, g.NEAREST); return t; };
const sum = tex(); g.texImage2D(g.TEXTURE_2D, 0, g.RGBA32F, W, H, 0, g.RGBA, g.FLOAT, null);
const fb = g.createFramebuffer(); g.bindFramebuffer(g.FRAMEBUFFER, fb);
g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, sum, 0);
const src = tex(); g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL, true); g.viewport(0, 0, W, H); g.blendFunc(g.ONE, g.ONE);
const info = g.getExtension('WEBGL_debug_renderer_info');
window.shoot = async times => {
  g.bindFramebuffer(g.FRAMEBUFFER, fb); g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT);
  g.enable(g.BLEND); g.useProgram(add); g.uniform1f(g.getUniformLocation(add, 'n'), times.length);
  g.bindTexture(g.TEXTURE_2D, src);
  for (const [k, t] of times.entries()) { renderAt(t, k, times.length);
    g.texImage2D(g.TEXTURE_2D, 0, g.RGBA8, g.RGBA, g.UNSIGNED_BYTE, c); g.drawArrays(g.TRIANGLES, 0, 3); }
  g.bindFramebuffer(g.FRAMEBUFFER, null); g.disable(g.BLEND); g.useProgram(enc);
  g.bindTexture(g.TEXTURE_2D, sum); g.drawArrays(g.TRIANGLES, 0, 3);
  await fetch('/frame', {method: 'POST', body: await o.convertToBlob({type: 'image/png'})}); };
return [W, H, info ? g.getParameter(info.UNMASKED_RENDERER_WEBGL) : 'unknown']; }"""

frames = queue.Queue()
class Server(http.server.SimpleHTTPRequestHandler):       # serves the folder, receives PNG frames
    def log_message(self, *_): pass
    def do_POST(self):
        frames.put(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(204); self.end_headers()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Server, directory=str(HERE)))
threading.Thread(target=srv.serve_forever, daemon=True).start()

fps, d = T["fps"], T["duration"]
with sync_playwright() as p:
    page = p.chromium.launch(args=GPU + ["--ignore-gpu-blocklist"]).new_page()
    page.on("pageerror", lambda e: sys.exit(f"page error: {e}"))
    page.goto(f"http://127.0.0.1:{srv.server_port}/film.html?render")
    page.wait_for_function("window.READY === true", timeout=300000)
    W, H, gpu = page.evaluate(JS)
    print(f"{W}x{H} on {gpu}")
    def frame(f):                                         # the shutter is centred on the frame time
        page.evaluate("ts => shoot(ts)", [((f + a.shutter * ((k + .5) / a.sub - .5)) / fps) % d for k in range(a.sub)])
        return frames.get()
    if a.still is not None:
        (HERE / "qa").mkdir(exist_ok=True)
        (HERE / f"qa/still_{a.still:05.2f}.png").write_bytes(frame(round(a.still * fps))); sys.exit()
    first, last = round(a.start * fps), round(a.end * fps)
    ff = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "png",
        "-r", str(fps), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,"
        "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709", "-c:v", "libx264", "-preset", "slow",
        "-crf", "14", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", str(HERE / a.out)], stdin=subprocess.PIPE)
    t0 = time.time()
    for f in range(first, last): ff.stdin.write(frame(f))
    ff.stdin.close(); ff.wait()
    s = time.time() - t0
    print(f"{last - first} frames x {a.sub} subframes in {s:.1f} s, {s / (last - first) * 1000:.0f} ms per frame")
