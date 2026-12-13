"""Render looping exercise animations (MP4) from the card poses.
Usage: python3 -I anim.py OUTDIR [key ...]   (keys default: all 12)
       python3 -I anim.py --still OUTDIR key t   -> PNG at time t
"""
import math, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fig, poses
import cairosvg

W, H, FPS, DUR = 960, 720, 30, 8.0
VIEW = "-12.5 2 160 120"
BG = "#f4f8fb"

# ---- capture figure kwargs from pose functions ----
_rec = []
def _fake_figure(**kw):
    _rec.append(kw)
    return "§FIG§"
poses.figure = _fake_figure
poses.arrow = lambda *a, **k: ""
poses.stand = lambda x=67, arms=(("a", 95, 100), ("a", 85, 80)): _fake_figure(
    hip=(x, poses.C - 42), torso=-90, arms=arms, legs=(("a", 92, 90), ("a", 88, 90)))

def capture(fn):
    _rec.clear()
    s = fn()
    assert len(_rec) == 1, fn.__name__
    return s.replace("§FIG§", ""), dict(_rec[0])

def endpoints(kw):
    _, p = fig.figure(**kw, ret=True)
    return p

def resolve(kw):
    _, p = fig.figure(**kw, ret=True)
    A = fig.ang_of
    arms = [(A(p["neck"], p["elbows"][i]), A(p["elbows"][i], p["hands"][i])) for i in range(2)]
    legs = [(A(p["hip"], p["knees"][i]), A(p["knees"][i], p["ankles"][i])) for i in range(2)]
    feet = list(kw.get("feet", (None, None)))
    for i in range(2):
        if feet[i] is None:
            feet[i] = A(p["knees"][i], p["ankles"][i]) - 90
    return dict(hip=p["hip"], torso=kw.get("torso", -90), head=kw.get("head", 0),
                arms=arms, legs=legs, feet=feet, front=kw.get("front", False),
                arm_behind=kw.get("arm_behind", False))

def lerp(a, b, u): return a + (b - a) * u
def alerp(a, b, u): return a + (((b - a + 180) % 360) - 180) * u

def blend(s, e, u, dx=0.0, dy=0.0):
    pick = e if u > 0.5 else s
    return dict(hip=(lerp(s["hip"][0], e["hip"][0], u) + dx, lerp(s["hip"][1], e["hip"][1], u) + dy),
                torso=alerp(s["torso"], e["torso"], u), head=alerp(s["head"], e["head"], u),
                arms=tuple(("a", alerp(s["arms"][i][0], e["arms"][i][0], u), alerp(s["arms"][i][1], e["arms"][i][1], u)) for i in range(2)),
                legs=tuple(("a", alerp(s["legs"][i][0], e["legs"][i][0], u), alerp(s["legs"][i][1], e["legs"][i][1], u)) for i in range(2)),
                feet=tuple(alerp(s["feet"][i], e["feet"][i], u) for i in range(2)),
                front=pick["front"], arm_behind=pick["arm_behind"])

def ease(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)

# ---- timelines: t (s) -> u in [0,1] ----
def hold(t):            # start 1s, go 1s, hold 4.5s, back 1s, rest .5s
    if t < 1: return 0.0
    if t < 2: return ease(t - 1)
    if t < 6.5: return 1.0
    if t < 7.5: return 1 - ease(t - 6.5)
    return 0.0
def reps(period):
    return lambda t: (1 - math.cos(2 * math.pi * t / period)) / 2

TIMELINE = {
    "traestamme": hold, "planke": hold, "sideplanke": hold, "superman": hold,
    "bro": reps(2.0), "arm": reps(2.0), "udfald": reps(2.0), "tstand": reps(4.0),
    "birddog": reps(2.0), "sidehop": reps(1.0), "sideskridt": reps(2.0 / 1.25), "bjorn": None,
}
# breathing / hop extras
def extra(key, t, u):
    if key == "sidehop":
        return 0.0, -11 * math.sin(math.pi * u)
    if key == "sideskridt":
        return 0.0, -2.5 * abs(math.sin(2 * math.pi * u))
    if key in ("planke", "sideplanke", "traestamme") and 2 < t < 6.5:
        return 0.0, 0.35 * math.sin(2 * math.pi * (t - 2) / 1.5)   # tiny "alive" wobble
    return 0.0, 0.0

def bjorn_kw(t):
    """Crawl forward 4s, back 4s; limbs step one at a time with a lift."""
    s, e = capture(poses.bjorn_start)[1], capture(poses.bjorn_end)[1]
    fwd = t < 4
    tt = t if fwd else t - 4
    prog = tt / 4.0 if fwd else 1 - tt / 4.0
    hip = (lerp(s["hip"][0], e["hip"][0], ease(prog)), s["hip"][1])
    order = [("arms", 0), ("legs", 1), ("arms", 1), ("legs", 0)]   # diagonal gait
    out = {"arms": list(s["arms"]), "legs": list(s["legs"])}
    for k, (part, i) in enumerate(order):
        a = s[part][i][1]; b = e[part][i][1]
        seg = (tt * 4 / 4.0 - k * 1.0)          # each limb moves during its own 1 s
        v = ease(seg)
        v = v if fwd else 1 - v
        lift = -5 * math.sin(math.pi * max(0, min(1, seg)))
        out[part][i] = ("t", (lerp(a[0], b[0], v), lerp(a[1], b[1], v) + lift), -1)
    kw = dict(s); kw["hip"] = hip; kw["arms"] = tuple(out["arms"]); kw["legs"] = tuple(out["legs"])
    return kw

def bend_sign(root, joint, end):
    base = math.atan2(end[1] - root[1], end[0] - root[0])
    a = math.atan2(joint[1] - root[1], joint[0] - root[0])
    d = (a - base + math.pi) % (2 * math.pi) - math.pi
    return 1 if d >= 0 else -1

def plant(kw, ps, pe, tol=3.5):
    """Limbs whose end point is the same in start and end stay planted (IK)."""
    arms, legs = list(kw["arms"]), list(kw["legs"])
    for i in range(2):
        for part, lst, rootk, jk, ek in (("arms", arms, "neck", "elbows", "hands"), ("legs", legs, "hip", "knees", "ankles")):
            a, b = ps[ek][i], pe[ek][i]
            if math.dist(a, b) < tol:
                lst[i] = ("t", a, bend_sign(ps[rootk], ps[jk][i], a))
    kw = dict(kw); kw["arms"] = tuple(arms); kw["legs"] = tuple(legs)
    return kw

def sidehop_kw(t):
    s = resolve(capture(poses.sidehop_start)[1]); e = resolve(capture(poses.sidehop_end)[1])
    u = TIMELINE["sidehop"](t)
    land = dict(s); land["hip"] = (s["hip"][0] + 50, s["hip"][1])
    k = blend(s, land, ease(u), 0, -12 * math.sin(math.pi * u))
    air = math.sin(math.pi * u)
    mid = blend(s, e, 1.0)
    k["arms"] = tuple(("a", alerp(k["arms"][i][1], mid["arms"][i][1], air), alerp(k["arms"][i][2], mid["arms"][i][2], air)) for i in range(2))
    k["legs"] = tuple(("a", alerp(k["legs"][i][1], mid["legs"][i][1], air * .8), alerp(k["legs"][i][2], mid["legs"][i][2], air * .8)) for i in range(2))
    return k

def sideskridt_kw(t):
    skw = capture(poses.sideskridt_start)[1]; ekw = capture(poses.sideskridt_end)[1]
    ps, pe = endpoints(skw), endpoints(ekw)
    period = 1.6; ph = (t % period) / period
    go = ph < 0.5; v = ph * 2 if go else (ph - 0.5) * 2
    dx_tot = ekw["hip"][0] - skw["hip"][0]
    x0 = 0 if go else dx_tot; sgn = 1 if go else -1
    hipx = skw["hip"][0] + x0 + sgn * dx_tot * ease(v)
    # lead foot = the one in direction of travel; ankles[0] is right-side? pick by x
    ank = ps["ankles"]
    lead = 0 if (ank[0][0] > ank[1][0]) == go else 1
    legs = []
    n = 4  # shuffle steps per traverse
    def prog(v, delay):
        x = max(0.0, min(float(n), v * n - delay))
        k = math.floor(x) if x < n else n - 1
        fr = min(1.0, (x - k) * 1.6)
        return (k + ease(fr)) / n, math.sin(math.pi * fr) if x < n else 0.0
    for i in range(2):
        st = (ank[i][0] + x0, ank[i][1])
        pr, lf = prog(v * (n + 0.5) / n, 0.0 if i == lead else 0.5)
        tgt = (st[0] + sgn * dx_tot * pr, st[1] - 4 * lf)
        legs.append(("t", tgt, bend_sign(ps["hip"], ps["knees"][i], ank[i])))
    mid0 = (ank[0][0] + ank[1][0]) / 2
    midx = (legs[0][1][0] + legs[1][1][0]) / 2 - x0
    hipx = skw["hip"][0] + x0 + (midx - mid0)
    kw = dict(skw); kw["hip"] = (hipx, skw["hip"][1] - 1.5 * abs(math.sin(math.pi * v * n)))
    kw["legs"] = tuple(legs)
    return kw

def frame_svg(key, t):
    sfn, efn = poses.POSES[key]
    bg, skw = capture(sfn)
    if key == "bjorn":
        body = fig.figure(**bjorn_kw(t))
    elif key == "sidehop":
        body = fig.figure(**sidehop_kw(t))
    elif key == "sideskridt":
        body = fig.figure(**sideskridt_kw(t))
    else:
        ekw = capture(efn)[1]
        s, e = resolve(skw), resolve(ekw)
        u = TIMELINE[key](t)
        dx, dy = extra(key, t, u)
        kw = blend(s, e, u, dx, dy)
        if 0 < u < 1:
            kw = plant(kw, endpoints(skw), endpoints(ekw))
        body = fig.figure(**kw)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="{VIEW}">'
            f'<rect x="-50" y="-50" width="300" height="300" fill="{BG}"/>{bg}{body}</svg>')

def png(key, t):
    return cairosvg.svg2png(bytestring=frame_svg(key, t).encode(), output_width=W, output_height=H)

def render(key, outdir):
    tmp = os.path.join(outdir, f".{key}.tmp.mp4")
    out = os.path.join(outdir, f"{key}.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                          "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp], stdin=subprocess.PIPE)
    n = int(DUR * FPS)
    for i in range(n):
        p.stdin.write(png(key, i / FPS))
    p.stdin.close()
    if p.wait() == 0:
        os.replace(tmp, out)
        print("ok", key)
    else:
        print("FAIL", key)

if __name__ == "__main__":
    if sys.argv[1] == "--still":
        outdir, key, t = sys.argv[2], sys.argv[3], float(sys.argv[4])
        open(os.path.join(outdir, f"{key}_{t:.2f}.png"), "wb").write(png(key, t))
    else:
        outdir = sys.argv[1]; os.makedirs(outdir, exist_ok=True)
        for k in (sys.argv[2:] or list(poses.POSES)):
            render(k, outdir)
