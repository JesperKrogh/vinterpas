"""Render the exercise animations (MP4) for "Træn nu" from the card poses.

Usage (normally via `make animations`, which runs this in Docker):
  python3 -I anim.py OUTDIR [key ...]          render clips (keys default: all)
  python3 -I anim.py --still OUTDIR key t      one PNG at time t
  python3 -I anim.py --sheet OUTDIR key [t ..] contact sheet PNG (default t = 0 3 8 13 18)

Clip rules (the web app restarts a clip at currentTime 0 for every step. Rep
exercises and warm-up loop if the step is longer than the clip (long/micro pas);
holds (traestamme, planke, sideplanke) and all stretches never loop: they stay on
the last frame):
  - stations and warm-up: 20 s; stretches: 15 s per side (hip flexor, thigh)
    or 30 s per side (World's Greatest Stretch). In the long pas the steps
    are 1.5x longer; a hold/stretch clip that ends simply stays on its last frame.
  - frame 0 is the start pose, so the switch screen can use it as a still.
  - rep exercises keep moving for the whole clip; holds go in and stay in.

TEMPO (spec: tracking in Jesper's test round, plan "Træn nu – runde 2"):
  exercise      tempo
  traestamme    get in over 1.5 s, then hold to the end, calm breathing
  planke        get in over 1.5 s, then hold to the end, calm breathing
  sideplanke    up, hold to ~9 s, down and over to the other side at 10 s, hold again
  superman      lift over 1.2 s, then small flutter kicks ~3 Hz, legs alternating
  birddog       stretch out 1 s, hold 2.5 s, back 1 s, other side (5 s per side)
  bro           up 1 s, hold 1 s, down 1 s (+ short rest) = 3.33 s per rep
  arm           2.5 s per push-up
  udfald        reverse lunge, alternating legs, 3.33 s per side
  tstand        10 s per leg: tip 1.5, hold ~7, up 1 (then the other leg)
  sidehop       0.62 s per hop (as fast as you can)
  sideskridt    shuffle across and back, 1.67 s per there-and-back
  bjorn         crawl forward 5 s, back 5 s
  warm-up       sprællemand 1 s/jump, høje knæ 0.8 s/pair, armcirkler 2 s/circle
                (10 s forward, 10 s backward), sidegalop 0.55 s/gallop,
                hofterotation 2.5 s/circle, skulderrotation 2 s/circle
  cool-down     slow in over ~2 s, hold with breathing; World's Greatest
                Stretch: 3 slow reps of 10 s (elbow down, arm up, hold, back)
"""
import math, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fig, poses
import cairosvg

W, H, FPS = 960, 720, 30
VIEW = "-12.5 2 160 120"
BG = "#f4f8fb"
F, C = poses.F, poses.C          # floor y, ankle y
STAND_HIP = C - 42

# ---- capture figure kwargs from the card pose functions ----
_rec = []
_real_figure = poses.figure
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

def resolve(kw):
    """figure kwargs -> pose dict with absolute angles (blendable)."""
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

def P(**kw):
    return resolve(kw)

def card(fn):
    return resolve(capture(fn)[1])

def lerp(a, b, u): return a + (b - a) * u
def alerp(a, b, u): return a + (((b - a + 180) % 360) - 180) * u

def ease(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)

def kw_of(p):
    """pose dict -> figure kwargs"""
    return dict(hip=p["hip"], torso=p["torso"], head=p["head"],
                arms=tuple(("a", a[0], a[1]) for a in p["arms"]),
                legs=tuple(("a", l[0], l[1]) for l in p["legs"]),
                feet=tuple(p["feet"]), front=p["front"], arm_behind=p["arm_behind"])

def blend(s, e, u, dx=0.0, dy=0.0):
    pick = e if u > 0.5 else s
    return dict(hip=(lerp(s["hip"][0], e["hip"][0], u) + dx, lerp(s["hip"][1], e["hip"][1], u) + dy),
                torso=alerp(s["torso"], e["torso"], u), head=alerp(s["head"], e["head"], u),
                arms=[(alerp(s["arms"][i][0], e["arms"][i][0], u), alerp(s["arms"][i][1], e["arms"][i][1], u)) for i in range(2)],
                legs=[(alerp(s["legs"][i][0], e["legs"][i][0], u), alerp(s["legs"][i][1], e["legs"][i][1], u)) for i in range(2)],
                feet=[alerp(s["feet"][i], e["feet"][i], u) for i in range(2)],
                front=pick["front"], arm_behind=pick["arm_behind"])

def swap(p):
    """Same pose with the other arm/leg doing the work (near <-> far limb)."""
    q = dict(p)
    q["arms"] = [p["arms"][1], p["arms"][0]]
    q["legs"] = [p["legs"][1], p["legs"][0]]
    q["feet"] = [p["feet"][1], p["feet"][0]]
    return q

def moved(p, dx=0.0, dy=0.0):
    q = dict(p); q["hip"] = (p["hip"][0] + dx, p["hip"][1] + dy); return q

def points(p):
    return fig.figure(**kw_of(p), ret=True)[1]

def bend_of(root, joint, end):
    """Signed bend of a 2-bone limb (radians); sign is the IK bend direction."""
    base = math.atan2(end[1] - root[1], end[0] - root[0])
    a = math.atan2(joint[1] - root[1], joint[0] - root[0])
    return (a - base + math.pi) % (2 * math.pi) - math.pi

def bend_sign(root, joint, end):
    return 1 if bend_of(root, joint, end) >= 0 else -1

LIMBS = (("arms", "neck", "elbows", "hands"), ("legs", "hip", "knees", "ankles"))

def plant(kw, ps, pe, tol=3.5, floor_only=False):
    """Limbs whose end point is the same in both poses (or, with floor_only,
    that rest on the floor in ps) stay planted via IK. The bend direction is
    taken from whichever pose has the more bent joint, so a straight leg in
    one pose does not make the knee flip backwards."""
    kw = dict(kw)
    for part, rootk, jk, ek in LIMBS:
        lst = list(kw[part])
        for i in range(2):
            a, b = ps[ek][i], pe[ek][i]
            if (floor_only and a[1] > F - 7) or (not floor_only and math.dist(a, b) < tol):
                da = bend_of(ps[rootk], ps[jk][i], a)
                db = bend_of(pe[rootk], pe[jk][i], b)
                if not floor_only and max(abs(da), abs(db)) < 0.12:
                    continue          # straight in both poses: let it stay straight
                d = da if abs(da) >= abs(db) else db
                lst[i] = ("t", a, 1 if d >= 0 else -1)
        kw[part] = tuple(lst)
    return kw

def keyed(keys, t, dy=0.0, hold_floor=True):
    """keys: [(time, pose)...]; eased blend between neighbours, feet/hands
    that do not move stay planted. Returns figure kwargs."""
    if t <= keys[0][0]:
        a = b = keys[0][1]; u = 0.0
    elif t >= keys[-1][0]:
        a = b = keys[-1][1]; u = 0.0
    else:
        for (t0, a), (t1, b) in zip(keys, keys[1:]):
            if t0 <= t < t1:
                u = ease((t - t0) / (t1 - t0)); break
    p = blend(a, b, u, 0.0, dy)
    kw = kw_of(p)
    pa, pb = points(a), points(b)
    if a is b:
        if dy and hold_floor:
            kw = plant(kw, pa, pa, floor_only=True)
    elif 0 < u < 1 or dy:
        kw = plant(kw, pa, pb)
    return kw

def breath(t, t0, amp=0.45, period=4.0):
    return 0.0 if t < t0 else -amp * math.sin(2 * math.pi * (t - t0) / period)

def body(kw):
    return fig.figure(**kw)

def mirror(svg):
    return f'<g transform="translate(135,0) scale(-1,1)">{svg}</g>'

def fade(svg, op):
    return f'<g opacity="{op:.3f}">{svg}</g>'

MAT = poses.mat()


# =============================== STATIONS ===============================
def clip_hold(start_fn, end_fn, intro=1.5):
    s, e = card(start_fn), card(end_fn)
    t1 = 0.3 + intro
    def f(t):
        return body(keyed([(0, s), (0.3, s), (t1, e)], t, dy=breath(t, t1 + 0.3)))
    return f

def clip_sideplanke():
    s, e = card(poses.sideplanke_start), card(poses.sideplanke_end)
    keys1 = [(0, s), (0.3, s), (1.5, e), (9.0, e), (9.6, s)]
    keys2 = [(10.4, s), (11.6, e)]
    def f(t):
        if t < 9.6:
            dy = breath(t, 1.8) if 1.8 < t < 9.0 else 0.0
            return body(keyed(keys1, t, dy=dy))
        if t < 10.4:   # lie down and turn over to the other side
            v = ease((t - 9.6) / 0.8)
            one = body(keyed(keys1, 9.6))
            return fade(one, 1 - v) + fade(mirror(one), v)
        dy = breath(t, 11.9)
        return mirror(body(keyed(keys2, t, dy=dy)))
    return f

def clip_superman():
    s, e = card(poses.superman_start), card(poses.superman_end)
    def f(t):
        kw = keyed([(0, s), (0.3, s), (1.5, e)], t)
        if t > 1.5:
            amp = 7.0 * ease((t - 1.5) / 0.5)
            w = amp * math.sin(2 * math.pi * 3.0 * (t - 1.5))
            legs = list(kw["legs"])
            for i, sg in ((0, 1), (1, -1)):
                legs[i] = ("a", legs[i][1] + sg * w, legs[i][2] + sg * w * 1.4)
            feet = (kw["feet"][0] + w * 1.4, kw["feet"][1] - w * 1.4)
            kw["legs"] = tuple(legs); kw["feet"] = feet
        return body(kw)
    return f

def clip_birddog():
    s, e = card(poses.birddog_start), card(poses.birddog_end)
    e2 = swap(e)
    keys = []
    for k in range(4):                      # 5 s per side: out 1, hold 2.5, back 1, rest .5
        t0 = k * 5.0; ee = e if k % 2 == 0 else e2
        keys += [(t0, s), (t0 + 0.5, s), (t0 + 1.5, ee), (t0 + 4.0, ee)]
    keys.append((20.0, s))
    return lambda t: body(keyed(keys, t))

def clip_bro():
    s, e = card(poses.bro_start), card(poses.bro_end)
    per = 20.0 / 6
    def f(t):
        tt = t % per
        if tt < 0.33: u = 0.0
        elif tt < 1.33: u = ease(tt - 0.33)
        elif tt < 2.33: u = 1.0
        else: u = 1 - ease(tt - 2.33)
        return body(keyed([(0, s), (1, e)], u if u < 1 else 0.9999))
    return f

def clip_reps(start_fn, end_fn, period):
    s, e = card(start_fn), card(end_fn)
    def f(t):
        u = (1 - math.cos(2 * math.pi * t / period)) / 2
        return body(keyed([(0, s), (1, e)], min(u, 0.9999)))
    return f

def udfald_poses():
    x = 82                                  # front foot stays where you stand
    arms = [(95, 100), (85, 90)]
    s = P(hip=(x, STAND_HIP), torso=-90, arms=(("a", 95, 100), ("a", 85, 80)),
          legs=(("a", 90, 90), ("a", 90, 90)))
    hip = (x - 21, C - 21)
    e = P(hip=hip, torso=-90, arms=tuple(("a",) + a for a in arms),
          legs=(("a", 0, 90), ("a", 113, 177)), feet=(0, 95))
    return s, e

def clip_udfald():
    s, e = udfald_poses()
    e2 = swap(e)
    per = 20.0 / 6                          # one lunge per 3.33 s, legs alternate
    keys = []
    for k in range(6):
        t0 = k * per; ee = e if k % 2 == 0 else e2
        keys += [(t0, s), (t0 + 0.2, s), (t0 + 1.4, ee), (t0 + 1.9, ee)]
    keys.append((20.0, s))
    return lambda t: body(keyed(keys, t))

def clip_tstand():
    s = card(poses.tstand_start)
    e = card(poses.tstand_end); e = moved(e, s["hip"][0] - e["hip"][0])
    s2, e2 = swap(s), swap(e)
    keys = []
    for k in range(2):                      # 10 s per leg: tip 1.5, hold ~7, up 1 (matches "Skift ben efter 10 sek.")
        t0 = k * 10.0
        a, b = (s, e) if k == 0 else (s2, e2)
        keys += [(t0, a), (t0 + 0.3, a), (t0 + 1.8, b), (t0 + 8.8, b), (t0 + 9.8, a)]
    keys.append((20.0, s2))
    return lambda t: body(keyed(keys, t))

SIDEHOP_PERIOD = 1.25                       # there and back = 2 hops

def sidehop_kw(t):
    s = card(poses.sidehop_start); e = card(poses.sidehop_end)
    u = (1 - math.cos(2 * math.pi * t / SIDEHOP_PERIOD)) / 2
    land = moved(s, 50)
    k = blend(s, land, ease(u), 0, -12 * math.sin(math.pi * u))
    air = math.sin(math.pi * u)
    mid = e
    k["arms"] = [(alerp(k["arms"][i][0], mid["arms"][i][0], air), alerp(k["arms"][i][1], mid["arms"][i][1], air)) for i in range(2)]
    k["legs"] = [(alerp(k["legs"][i][0], mid["legs"][i][0], air * .8), alerp(k["legs"][i][1], mid["legs"][i][1], air * .8)) for i in range(2)]
    return kw_of(k)

def sideskridt_kw(t, period=20.0 / 12):
    skw = capture(poses.sideskridt_start)[1]; ekw = capture(poses.sideskridt_end)[1]
    ps = fig.figure(**skw, ret=True)[1]
    ph = (t % period) / period
    go = ph < 0.5; v = ph * 2 if go else (ph - 0.5) * 2
    dx_tot = ekw["hip"][0] - skw["hip"][0]
    x0 = 0 if go else dx_tot; sgn = 1 if go else -1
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

def bjorn_kw(t, half=5.0):
    """Crawl forward 5 s, back 5 s; limbs step one at a time with a lift."""
    s, e = capture(poses.bjorn_start)[1], capture(poses.bjorn_end)[1]
    t = t % (2 * half)
    fwd = t < half
    tt = t if fwd else t - half
    prog = tt / half if fwd else 1 - tt / half
    hip = (lerp(s["hip"][0], e["hip"][0], ease(prog)), s["hip"][1])
    order = [("arms", 0), ("legs", 1), ("arms", 1), ("legs", 0)]   # diagonal gait
    out = {"arms": list(s["arms"]), "legs": list(s["legs"])}
    step = half / 4
    for k, (part, i) in enumerate(order):
        a = s[part][i][1]; b = e[part][i][1]
        seg = (tt - k * step) / step
        v = ease(seg)
        v = v if fwd else 1 - v
        lift = -5 * math.sin(math.pi * max(0, min(1, seg)))
        out[part][i] = ("t", (lerp(a[0], b[0], v), lerp(a[1], b[1], v) + lift), -1)
    kw = dict(s); kw["hip"] = hip; kw["arms"] = tuple(out["arms"]); kw["legs"] = tuple(out["legs"])
    return kw


# =============================== WARM-UP ===============================
def stand_front(x=67.5, dy=0.0, arms=((95, 95), (85, 85)), legs=((93, 90), (87, 90))):
    return P(hip=(x, STAND_HIP + dy), torso=-90, front=True,
             arms=tuple(("a",) + tuple(a) for a in arms),
             legs=tuple(("a",) + tuple(l) for l in legs), feet=(180, 0))

def clip_sprallemand():
    """Jumping jacks: closed -> open -> closed, 1 s per jump."""
    closed = stand_front(arms=((106, 100), (74, 80)), legs=((93, 90), (87, 90)))
    opened = stand_front(arms=((-140, -125), (-40, -55)), legs=((112, 108), (68, 72)), dy=-1.5)
    def f(t):
        ph = (t % 1.0)
        u = ease(ph / 0.45) if ph < 0.5 else 1 - ease((ph - 0.5) / 0.45)
        hop = -4.5 * abs(math.sin(2 * math.pi * ph)) if t > 0.05 else 0.0
        p = blend(closed, opened, u, 0, hop)
        return body(kw_of(p))
    return f

def side_stand(x=67.5, dy=0.0, arms=((95, 100), (85, 80)), legs=((90, 90), (90, 90)), torso=-90, head=0):
    return P(hip=(x, STAND_HIP + dy), torso=torso, head=head,
             arms=tuple(("a",) + tuple(a) for a in arms),
             legs=tuple(("a",) + tuple(l) for l in legs), feet=(0, 0))

def clip_hoejeknae():
    """Running on the spot with high knees; 0.8 s per pair of steps."""
    n = side_stand(arms=((80, 10), (100, 30)), legs=((92, 90), (88, 90)))
    a = side_stand(dy=-1.0, arms=((130, 70), (45, -40)), legs=((-5, 85), (90, 90)))   # near knee up, far arm fwd
    b = swap(a)
    per = 0.8
    def f(t):
        if t < 0.25:
            return body(kw_of(n))
        tt = (t - 0.25) % per
        q = tt / per * 2                           # 0..2: near up, far up
        side = a if q < 1 else b
        v = q % 1
        u = math.sin(math.pi * v)                   # 0 -> 1 -> 0 per step
        hop = -1.2 * abs(math.sin(math.pi * v))
        p = blend(n, side, u, 0, hop)
        kw = kw_of(p)
        # the standing foot stays on the floor
        pts = points(p)
        sup = 1 if side is a else 0
        legs = list(kw["legs"])
        tgt = (pts["hip"][0], C)
        legs[sup] = ("t", tgt, 1)
        kw["legs"] = tuple(legs)
        return body(kw)
    return f

def clip_armcirkler():
    """Straight arms, big circles: 10 s forward, then 10 s backward (2 s/circle)."""
    def f(t):
        if t < 10:
            g = t / 2.0
        else:
            g = (20 - t) / 2.0
        th = 90 - 360 * g                           # forward circle: down, front, up, back
        p = side_stand(arms=((th, th), (th + 6, th + 6)), head=0)
        return body(kw_of(p))
    return f

def clip_sidegalop():
    """Side gallop across the mat and back, legs apart -> together in the air."""
    x0, x1 = 36.0, 99.0
    per_trav = 20.0 / 6; n = 6                      # 6 gallops per traverse
    def f(t):
        k = int(t // per_trav); tt = t - k * per_trav
        go = k % 2 == 0
        g = tt / per_trav * n                       # gallops done
        gi = min(int(g), n - 1); p = g - gi if g < n else 1.0
        step = (x1 - x0) / n
        prog = (gi + ease(p)) * step
        cx = x0 + prog if go else x1 - prog
        d = 1 if go else -1
        air = math.sin(math.pi * min(1, p / 0.7)) if p < 0.7 else 0.0
        spread = 7 + 9 * (1 - air)                  # wide on the floor, together in the air
        h = 6 * air
        lead = (cx + d * spread / 2, C - h)
        trail = (cx - d * spread / 2, C - h)
        hip = (cx, STAND_HIP - h + 1.5)
        # index 0 drawn on screen-left, index 1 on screen-right
        L, R = (trail, lead) if go else (lead, trail)
        arm = 20 * air
        kw = dict(hip=hip, torso=-90, front=True, feet=(180, 0),
                  arms=(("a", 160 + arm, 175 + arm), ("a", 20 - arm, 5 - arm)),
                  legs=(("t", L, 1), ("t", R, -1)))
        return body(kw)
    return f

def clip_hofterotation():
    """Hands on hips, hip circles: 4 one way, 4 the other (2.5 s each)."""
    feetL, feetR = (58.0, C), (77.0, C)
    def f(t):
        if t < 10.3:
            ang = 2 * math.pi * max(0.0, t - 0.3) / 2.5
        else:
            ang = -2 * math.pi * (t - 10.3) / 2.5
        r = ease((t - 0.3) / 0.8)
        hx = 67.5 + 9.0 * math.sin(ang) * r
        hy = STAND_HIP + 3.0 + 1.0 * (1 - math.cos(ang)) * r
        torso = -90 - 15 * math.sin(ang) * r
        hip = (hx, hy)
        waist = fig.pt(hip, torso, 7.0)
        hl = fig.pt(waist, torso - 90, 4.5)          # screen-left side of the waist
        hr = fig.pt(waist, torso + 90, 4.5)
        if hl[0] > hr[0]:
            hl, hr = hr, hl
        kw = dict(hip=hip, torso=torso, front=True, feet=(180, 0), head=15 * math.sin(ang) * r,
                  arms=(("t", hl, 1), ("t", hr, -1)),
                  legs=(("t", feetL, 1), ("t", feetR, -1)))
        return body(kw)
    return f

def clip_skulderrotation():
    """Fingertips on shoulders, big elbow circles: 10 s forward, 10 s back."""
    def f(t):
        g = t / 2.0 if t < 10 else (20 - t) / 2.0
        th = 90 - 360 * g
        arms = ((th, th + 160), (th + 8, th + 168))
        p = side_stand(arms=arms)
        return body(kw_of(p))
    return f


# =============================== COOL-DOWN ===============================
def kneel_pose(push, arm_up):
    """Half-kneeling hip-flexor stretch, facing right; near (right) knee down.
    push 0..1 moves the hips forward; arm_up 0..1 raises the near arm."""
    knee_b = (52.0, F - 2.5)                       # back knee on the mat
    foot_f = (86.0, C)                             # front foot flat
    hip = (lerp(55.0, 63.0, push), lerp(F - 2.5 - 20.5, F - 2.5 - 18.5, push))
    th = fig.ang_of(hip, knee_b)
    back = ("a", th, 180)
    front = ("t", foot_f, -1)
    torso = -90 - 3 * push
    rest = (lerp(80, 75, push), lerp(20, 30, push))           # far arm on the front thigh
    up = (lerp(rest[0], -95, arm_up), lerp(rest[1], -95, arm_up))
    return dict(hip=hip, torso=torso, head=-4 * arm_up,
                arms=(("a",) + up, ("a",) + rest),
                legs=(back, front), feet=(178, 0))

def clip_hoftebojer():
    def f(t):
        push = ease((t - 0.4) / 2.0)
        arm = ease((t - 2.6) / 1.4)
        kw = kneel_pose(push, arm)
        kw["arm_behind"] = arm > 0.5
        b = breath(t, 4.2, amp=0.35)
        kw["hip"] = (kw["hip"][0], kw["hip"][1] + b)
        return body(kw)
    return f

def quad_pose(u, wob=0.0):
    """Standing on the far leg; the near (right) foot is pulled up behind to
    the bum by the near hand, knee pointing down. u 0..1 = into the stretch."""
    hip = (66.0 + wob, STAND_HIP)
    # Shin opens a clear V behind the thigh, so the heel shows behind the bum
    # (a shin lying on the thigh read as a knee lift). The torso leans back a
    # touch, so the short stick-figure arm can reach the ankle.
    thigh, shin = lerp(90, 112, u), lerp(90, 246, u)
    knee = fig.pt(hip, thigh, fig.BASE["thigh"])
    foot = fig.pt(knee, shin, fig.BASE["shin"])
    torso = lerp(-90, -99, u)
    neck = fig.pt(hip, torso, fig.BASE["torso"])
    hang = (neck[0] + 1, neck[1] + 28)
    g = ease((u - 0.35) / 0.65)                            # the hand catches the foot
    hand = (lerp(hang[0], foot[0], g), lerp(hang[1], foot[1], g))
    # the sole turns up towards the hand, so hand and foot meet
    sole = fig.ang_of(foot, neck)
    return dict(hip=hip, torso=torso, head=lerp(0, 6, u),
                arms=(("t", hand, 1), ("a", lerp(85, 5, u), lerp(80, 0, u))),
                legs=(("a", thigh, shin), ("t", (66.0, C), 1)),
                feet=(alerp(0, 165, u), 0))   # toes point back, so the held foot shows

def clip_forlaar():
    def f(t):
        u = ease((t - 0.4) / 1.8)
        wob = 0.5 * math.sin(2 * math.pi * (t - 2.2) / 5.0) if t > 2.2 else 0.0
        return body(quad_pose(u, wob))
    return f

def wgs_pose(dip, up):
    """World's Greatest Stretch, facing right: near (right) leg forward in a
    deep lunge, back leg long, far hand on the floor. dip = near elbow down
    to the front foot, up = near arm turns up to the sky (chest opens)."""
    foot_f = (90.0, C)
    hip = (62.0, C - 25 + 2 * dip - 3 * up)
    torso = lerp(lerp(-30, -18, dip), -42, up)
    neck = fig.pt(hip, torso, fig.BASE["torso"])
    hand_far = (neck[0] + 2, C + 0.5)
    rest = (95, 92)
    low = (lerp(rest[0], 112, dip), lerp(rest[1], 200, dip))   # elbow toward the instep
    arm = (lerp(low[0], 258, up), lerp(low[1], 258, up))       # opens back and up
    return dict(hip=hip, torso=torso, head=lerp(lerp(20, 30, dip), -25, up),
                arms=(("a",) + arm, ("t", hand_far, -1)),
                legs=(("t", foot_f, -1), ("t", (hip[0] - 33, C), 1)), feet=(0, 10))

def clip_wgs():
    def f(t):
        tt = t % 10.0
        dip = ease((tt - 1.0) / 1.5) - ease((tt - 3.0) / 1.0)
        up = ease((tt - 3.5) / 2.0) - ease((tt - 8.0) / 1.8)
        b = breath(tt, 5.5, amp=0.3) if 5.5 < tt < 8 else 0.0
        kw = wgs_pose(max(0, dip), max(0, up))
        kw["arm_behind"] = up > 0.55
        kw["hip"] = (kw["hip"][0], kw["hip"][1] + b)
        return body(kw)
    return f


# =============================== REGISTRY ===============================
BG_STATION = {k: capture(fn[0])[0] for k, fn in poses.POSES.items()}

def station(key, fn):
    return (20.0, BG_STATION[key], fn)

CLIPS = {
    # stations (pas A, B)
    "traestamme": station("traestamme", clip_hold(poses.traestamme_start, poses.traestamme_end)),
    "planke": station("planke", clip_hold(poses.planke_start, poses.planke_end)),
    "bro": station("bro", clip_bro()),
    "arm": station("arm", clip_reps(poses.arm_start, poses.arm_end, 2.5)),
    "sidehop": station("sidehop", lambda t: body(sidehop_kw(t))),
    "superman": station("superman", clip_superman()),
    "tstand": station("tstand", clip_tstand()),
    "udfald": station("udfald", clip_udfald()),
    "sideplanke": station("sideplanke", clip_sideplanke()),
    "birddog": station("birddog", clip_birddog()),
    "bjorn": station("bjorn", lambda t: body(bjorn_kw(t))),
    "sideskridt": station("sideskridt", lambda t: body(sideskridt_kw(t))),
    # warm-up
    "sprallemand": (20.0, MAT, clip_sprallemand()),
    "hoejeknae": (20.0, MAT, clip_hoejeknae()),
    "armcirkler": (20.0, MAT, clip_armcirkler()),
    "sidegalop": (20.0, MAT, clip_sidegalop()),
    "hofterotation": (20.0, MAT, clip_hofterotation()),
    "skulderrotation": (20.0, MAT, clip_skulderrotation()),
    # cool-down (right side = facing right, near limb; left side = mirrored)
    "hoftebojer_h": (15.0, MAT, clip_hoftebojer()),
    "hoftebojer_v": (15.0, MAT, clip_hoftebojer(), True),
    "forlaarsstraek_h": (15.0, MAT, clip_forlaar()),
    "forlaarsstraek_v": (15.0, MAT, clip_forlaar(), True),
    "worlds_greatest_h": (30.0, MAT, clip_wgs()),
    "worlds_greatest_v": (30.0, MAT, clip_wgs(), True),
}

def frame_svg(key, t):
    spec = CLIPS[key]
    dur, bg, fn = spec[:3]
    flip = len(spec) > 3 and spec[3]
    t = min(t, dur)
    fg = fn(t)
    if flip:
        fg = mirror(fg)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="{VIEW}">'
            f'<rect x="-50" y="-50" width="300" height="300" fill="{BG}"/>{bg}{fg}</svg>')

def png(key, t, w=W, h=H):
    return cairosvg.svg2png(bytestring=frame_svg(key, t).encode(), output_width=w, output_height=h)

# fast, whole-body moves cost more bits; a slightly higher CRF keeps them < 600 kB
CRF = {"sidehop": 28, "sideskridt": 27, "sprallemand": 28}

def render(key, outdir):
    tmp = os.path.join(outdir, f".{key}.tmp.mp4")
    out = os.path.join(outdir, f"{key}.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-crf", str(CRF.get(key, 24)), "-preset", "slow", "-tune", "animation",
                          "-g", str(FPS * 2), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                          "-fflags", "+bitexact", "-flags:v", "+bitexact", "-map_metadata", "-1", tmp],
                         stdin=subprocess.PIPE)
    n = int(round(CLIPS[key][0] * FPS))
    for i in range(n):
        p.stdin.write(png(key, i / FPS))
    p.stdin.close()
    if p.wait() == 0:
        os.replace(tmp, out)
        print(f"ok {key} {CLIPS[key][0]:.0f}s {os.path.getsize(out) // 1024} kB")
    else:
        print("FAIL", key); sys.exit(1)

def sheet(key, times, outdir):
    """Contact sheet: one row of frames with the time under each."""
    pw, ph = 320, 240
    cells = []
    for i, t in enumerate(times):
        inner = frame_svg(key, t).replace(f'width="{W}" height="{H}"', f'x="{i * pw}" y="0" width="{pw}" height="{ph}"', 1)
        cells.append(inner + f'<text x="{i * pw + 8}" y="{ph + 22}" font-family="sans-serif" font-size="18">{key} t={t:g}s</text>'
                     f'<rect x="{i * pw}" y="0" width="{pw}" height="{ph}" fill="none" stroke="#999"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{pw * len(times)}" height="{ph + 32}">'
           f'<rect width="100%" height="100%" fill="#fff"/>{"".join(cells)}</svg>')
    out = os.path.join(outdir, f"{key}-sheet.png")
    cairosvg.svg2png(bytestring=svg.encode(), write_to=out)
    print(out)

if __name__ == "__main__":
    if sys.argv[1] == "--still":
        outdir, key, t = sys.argv[2], sys.argv[3], float(sys.argv[4])
        open(os.path.join(outdir, f"{key}_{t:.2f}.png"), "wb").write(png(key, t))
    elif sys.argv[1] == "--sheet":
        outdir, key = sys.argv[2], sys.argv[3]
        times = [float(x) for x in sys.argv[4:]] or [0, 3, 8, 13, 18]
        os.makedirs(outdir, exist_ok=True)
        keys = list(CLIPS) if key == "all" else key.split(",")
        for k in keys:
            sheet(k, times, outdir)
    else:
        outdir = sys.argv[1]; os.makedirs(outdir, exist_ok=True)
        for k in (sys.argv[2:] or list(CLIPS)):
            render(k, outdir)
