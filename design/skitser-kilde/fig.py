"""Stick-figure helper: forward kinematics + 2-bone IK, output inline SVG."""
import math

NAVY = "#14304f"
FAR = "#8ea3bf"
ORANGE = "#f26b21"
SEA = "#1f78b4"
SEA_L = "#d6ebf6"

BASE = dict(torso=30, thigh=21, shin=21, upper=15, fore=14, neck=3, head=8, foot=6)


def d2r(a):
    return math.radians(a)


def pt(p, ang, l):
    return (p[0] + l * math.cos(d2r(ang)), p[1] + l * math.sin(d2r(ang)))


def ang_of(a, b):
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def ik(root, target, l1, l2, bend):
    dx, dy = target[0] - root[0], target[1] - root[1]
    d = math.hypot(dx, dy)
    d = max(min(d, l1 + l2 - 0.01), abs(l1 - l2) + 0.01)
    base = math.atan2(dy, dx)
    c = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    c = max(-1, min(1, c))
    a = math.acos(c)
    a1 = base + bend * a
    j = (root[0] + l1 * math.cos(a1), root[1] + l1 * math.sin(a1))
    a2 = math.atan2(target[1] - j[1], target[0] - j[0])
    e = (j[0] + l2 * math.cos(a2), j[1] + l2 * math.sin(a2))
    return j, e


def f(v):
    return f"{v:.1f}"


def line(a, b, w, col):
    return (f'<line x1="{f(a[0])}" y1="{f(a[1])}" x2="{f(b[0])}" y2="{f(b[1])}" '
            f'stroke="{col}" stroke-width="{w:.2f}" stroke-linecap="round"/>')


def figure(hip=None, neck=None, torso=-90, s=1.0, face=1, front=False,
           arms=(("a", 95, 100), ("a", 85, 80)), legs=(("a", 92, 92), ("a", 88, 88)),
           head=0, feet=(None, None), col=NAVY, farcol=FAR, smile=True, ret=False, arm_behind=False):
    """Pose in local 'facing right' coords; mirrored if face=-1.
    Limb spec: ('a', a1, a2) absolute angles (0=forward, 90=down, -90=up, 180=back)
               ('t', (x,y), bend) IK to absolute target.
    index 0 = near limb (dark), index 1 = far limb (light)."""
    L = {k: v * s for k, v in BASE.items()}
    if hip is None:
        # anchor by neck
        hip0 = pt(neck, torso + 180, L["torso"])
        dx = hip0[0] - neck[0]
        hip = (neck[0] - dx, hip0[1]) if face == -1 else hip0
    hx = hip[0]

    def loc(p):  # absolute -> local (mirror is involutive)
        return (hx + (p[0] - hx) * face, p[1])

    hipL = hip
    neckL = pt(hipL, torso, L["torso"])

    def limb(root, spec, l1, l2):
        if spec[0] == "a":
            j = pt(root, spec[1], l1)
            e = pt(j, spec[2], l2)
        else:
            j, e = ik(root, loc(spec[1]), l1, l2, spec[2])
        return j, e

    armP = [limb(neckL, sp, L["upper"], L["fore"]) for sp in arms]
    legP = [limb(hipL, sp, L["thigh"], L["shin"]) for sp in legs]
    hd = torso + head
    hc = pt(neckL, hd, L["neck"] + L["head"])

    def M(p):
        return (hx - (p[0] - hx), p[1]) if face == -1 else p

    lw = 5.0 * s
    tw = 6.5 * s
    out = []
    order = [1, 0]
    cols = {0: col, 1: (col if front else farcol)}

    def draw_leg(i):
        k, a = legP[i]
        fa = feet[i]
        if fa is None:
            fa = ang_of(k, a) - 90
        ft = pt(a, fa, L["foot"])
        out.append(line(M(hipL), M(k), lw, cols[i]))
        out.append(line(M(k), M(a), lw, cols[i]))
        out.append(line(M(a), M(ft), lw * 0.9, cols[i]))

    def draw_arm(i):
        e, h = armP[i]
        out.append(line(M(neckL), M(e), lw, cols[i]))
        out.append(line(M(e), M(h), lw, cols[i]))
        hh = M(h)
        out.append(f'<circle cx="{f(hh[0])}" cy="{f(hh[1])}" r="{2.9*s:.2f}" fill="{cols[i]}"/>')

    if not front:
        draw_leg(1)
        draw_arm(1)
        if arm_behind:
            draw_arm(0)
    else:
        draw_leg(1); draw_leg(0)
    out.append(line(M(hipL), M(neckL), tw, col))
    # head
    c = M(hc)
    r = L["head"]
    out.append(f'<circle cx="{f(c[0])}" cy="{f(c[1])}" r="{r:.2f}" fill="#fff" stroke="{col}" stroke-width="{lw*0.8:.2f}"/>')
    up = hd  # direction away from neck
    if front:
        perp = up + 90
        for sgn in (1, -1):
            e = pt(pt(hc, perp, sgn * 0.36 * r), up, 0.12 * r)
            e = M(e)
            out.append(f'<circle cx="{f(e[0])}" cy="{f(e[1])}" r="{1.15*s:.2f}" fill="{col}"/>')
        if smile:
            a = M(pt(pt(hc, perp, 0.33 * r), up, -0.28 * r))
            b = M(pt(pt(hc, perp, -0.33 * r), up, -0.28 * r))
            cc = M(pt(hc, up, -0.62 * r))
            out.append(f'<path d="M{f(a[0])},{f(a[1])} Q{f(cc[0])},{f(cc[1])} {f(b[0])},{f(b[1])}" fill="none" stroke="{col}" stroke-width="{1.1*s:.2f}" stroke-linecap="round"/>')
    else:
        fd = up + 90  # face direction (local)
        e = M(pt(pt(hc, fd, 0.42 * r), up, 0.18 * r))
        out.append(f'<circle cx="{f(e[0])}" cy="{f(e[1])}" r="{1.2*s:.2f}" fill="{col}"/>')
        if smile:
            a = M(pt(pt(hc, fd, 0.25 * r), up, -0.32 * r))
            b = M(pt(pt(hc, fd, 0.70 * r), up, -0.22 * r))
            cc = M(pt(pt(hc, fd, 0.50 * r), up, -0.55 * r))
            out.append(f'<path d="M{f(a[0])},{f(a[1])} Q{f(cc[0])},{f(cc[1])} {f(b[0])},{f(b[1])}" fill="none" stroke="{col}" stroke-width="{1.1*s:.2f}" stroke-linecap="round"/>')
    if front:
        draw_arm(1); draw_arm(0)
    else:
        draw_leg(0)
        if not arm_behind:
            draw_arm(0)
    svg = "\n".join(out)
    if ret:
        pts = {"neck": M(neckL), "hip": M(hipL), "hands": [M(a[1]) for a in armP],
               "elbows": [M(a[0]) for a in armP], "knees": [M(l[0]) for l in legP],
               "ankles": [M(l[1]) for l in legP], "head": c}
        return svg, pts
    return svg


def arrow(x1, y1, x2, y2, col=ORANGE, w=3, curve=0, both=False, dash=False):
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    dx, dy = x2 - x1, y2 - y1
    n = math.hypot(dx, dy) or 1
    cx, cy = mx - dy / n * curve, my + dx / n * curve
    da = ' stroke-dasharray="5 4"' if dash else ''
    s = f'<path d="M{f(x1)},{f(y1)} Q{f(cx)},{f(cy)} {f(x2)},{f(y2)}" fill="none" stroke="{col}" stroke-width="{w}" stroke-linecap="round"{da}/>'

    def head(px, py, qx, qy):
        a = math.atan2(py - qy, px - qx)
        h = 4 + w * 1.6
        p1 = (px - h * math.cos(a - 0.5), py - h * math.sin(a - 0.5))
        p2 = (px - h * math.cos(a + 0.5), py - h * math.sin(a + 0.5))
        return f'<path d="M{f(p1[0])},{f(p1[1])} L{f(px)},{f(py)} L{f(p2[0])},{f(p2[1])}" fill="none" stroke="{col}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'
    s += head(x2, y2, cx, cy)
    if both:
        s += head(x1, y1, cx, cy)
    return s
