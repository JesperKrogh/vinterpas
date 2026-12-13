"""Stylised sea charts for KØS Vinterpas: Ven Rundt and Sjælland Rundt (not for navigation).

Coastlines are hand-drawn approximations in lat/lon, projected with a simple
equirectangular projection (x scaled by cos(lat)). Good enough for a poster,
never for navigation.
"""
import math
from fig import NAVY, ORANGE, SEA

LAND = "#fbf4e4"
WATER = "#d9ecf7"
LANDTXT = "#b49a6a"
TOWN = "#5b6f88"


# ---------------------------------------------------------------- geometry helpers
def smooth_closed(pts, t=0.5):
    n = len(pts)
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f} "
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) * t / 3, p1[1] + (p2[1] - p0[1]) * t / 3)
        c2 = (p2[0] - (p3[0] - p1[0]) * t / 3, p2[1] - (p3[1] - p1[1]) * t / 3)
        d += f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f} "
    return d + "Z"


def catmull(pts, samples=24):
    out = []
    n = len(pts)
    for i in range(n - 1):
        p0 = pts[max(i - 1, 0)]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[min(i + 2, n - 1)]
        for s in range(samples):
            t = s / samples
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y, i))
    out.append((pts[-1][0], pts[-1][1], n - 1))
    return out


class Proj:
    def __init__(self, lat_min, lat_max, lon_min, lon_max, W):
        self.lat1, self.lon0 = lat_max, lon_min
        self.cx = math.cos(math.radians((lat_min + lat_max) / 2))
        self.K = W / ((lon_max - lon_min) * self.cx)
        self.W = W
        self.H = (lat_max - lat_min) * self.K

    def __call__(self, lat, lon):
        return ((lon - self.lon0) * self.cx * self.K, (self.lat1 - lat) * self.K)


# ---------------------------------------------------------------- drawing helpers
def poly(P, pts, fill=LAND, stroke=NAVY, sw=1.6, t=0.4):
    xy = [P(*p) for p in pts]
    return f'<path d="{smooth_closed(xy, t)}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"/>'


def grow(pp, f=1.35):
    la = sum(p[0] for p in pp) / len(pp)
    lo = sum(p[1] for p in pp) / len(pp)
    return [(la + (p[0] - la) * f, lo + (p[1] - lo) * f) for p in pp]


def flag(x, y, col=ORANGE, h=26):
    return (f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x:.1f}" y2="{y-h:.1f}" stroke="{NAVY}" stroke-width="2.2" stroke-linecap="round"/>'
            f'<path d="M{x:.1f},{y-h:.1f} L{x+17:.1f},{y-h+5:.1f} L{x:.1f},{y-h+10:.1f} Z" fill="{col}" stroke="{NAVY}" stroke-width="1"/>')


def compass(cx, cy, r=34):
    s = f'<g opacity="0.9"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="#fff" fill-opacity="0.55" stroke="{NAVY}" stroke-width="1"/>'
    s += f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r-6}" fill="none" stroke="{NAVY}" stroke-width="0.6" stroke-dasharray="2 3"/>'
    for i, (ang, L) in enumerate([(-90, r), (0, r * 0.7), (90, r * 0.7), (180, r * 0.7)]):
        a = math.radians(ang)
        tip = (cx + L * math.cos(a), cy + L * math.sin(a))
        l = (cx + 6 * math.cos(a - math.pi / 2), cy + 6 * math.sin(a - math.pi / 2))
        rr = (cx + 6 * math.cos(a + math.pi / 2), cy + 6 * math.sin(a + math.pi / 2))
        col = ORANGE if i == 0 else NAVY
        s += f'<path d="M{l[0]:.1f},{l[1]:.1f} L{tip[0]:.1f},{tip[1]:.1f} L{rr[0]:.1f},{rr[1]:.1f} Z" fill="{col}"/>'
    s += f'<text x="{cx:.1f}" y="{cy-r-5:.1f}" text-anchor="middle" font-size="13" font-weight="800" fill="{NAVY}">N</text></g>'
    return s


def boat(x, y, s=1.0):
    # generic small dinghy: hull + sprit sail
    return (f'<g transform="translate({x:.1f},{y:.1f}) scale({s})">'
            f'<path d="M-14,0 L14,0 L10,7 L-11,7 Z" fill="#fff" stroke="{NAVY}" stroke-width="1.6" stroke-linejoin="round"/>'
            f'<line x1="-2" y1="0" x2="-2" y2="-30" stroke="{NAVY}" stroke-width="1.8"/>'
            f'<path d="M0,-29 L15,-24 L12,-3 L0,-3 Z" fill="{ORANGE}" stroke="{NAVY}" stroke-width="1.2" stroke-linejoin="round"/>'
            f'</g>')


def waves(x, y, n=3, col="#9cc7e2"):
    d = ""
    for i in range(n):
        xx = x + i * 14
        d += f"M{xx:.1f},{y:.1f} q3.5,-4 7,0 t7,0 "
    return f'<path d="{d}" fill="none" stroke="{col}" stroke-width="1.4" stroke-linecap="round"/>'


def label(x, y, text, size=12, weight=700, anchor="middle", ls=0, italic=False, col=NAVY, op=1, rot=None):
    st = ' font-style="italic"' if italic else ''
    tr = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot is not None else ''
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" '
            f'letter-spacing="{ls}" fill="{col}" opacity="{op}"{st}{tr}>{text}</text>')


def town(P, lat, lon, name, anchor="start", dx=6, dy=4, size=10):
    x, y = P(lat, lon)
    return (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="{NAVY}"/>'
            + label(x + dx, y + dy, name, size, 600, anchor=anchor, col=TOWN))


def stamp(x, y, lines, w, col=ORANGE):
    h = 8 + 13 * len(lines)
    s = f'<g><rect x="{x:.1f}" y="{y:.1f}" width="{w}" height="{h}" rx="6" fill="#fff" fill-opacity="0.92" stroke="{col}" stroke-width="1.6" stroke-dasharray="5 3"/>'
    for i, (t, wt, c) in enumerate(lines):
        s += label(x + w / 2, y + 17 + 13 * i, t, 10, wt, col=c)
    return s + '</g>'


def route_fields(P, route, fields_per_leg):
    pts = [P(la, lo) for la, lo, _ in route]
    samp = catmull(pts, 30)
    cum = [0.0]
    for i in range(1, len(samp)):
        cum.append(cum[-1] + math.hypot(samp[i][0] - samp[i - 1][0], samp[i][1] - samp[i - 1][1]))
    port_idx = [i for i, r in enumerate(route) if r[2]]

    def s_at_wp(wi):
        for j, s in enumerate(samp):
            if s[2] == wi:
                return j
        return len(samp) - 1
    port_s = [cum[s_at_wp(wi)] for wi in port_idx]

    def at(L):
        for j in range(1, len(cum)):
            if cum[j] >= L:
                t = (L - cum[j - 1]) / ((cum[j] - cum[j - 1]) or 1)
                return (samp[j - 1][0] + t * (samp[j][0] - samp[j - 1][0]), samp[j - 1][1] + t * (samp[j][1] - samp[j - 1][1]))
        return samp[-1][:2]
    fields = []
    for leg, n in enumerate(fields_per_leg):
        a, b = port_s[leg], port_s[leg + 1]
        for k in range(1, n + 1):
            fields.append((at(a + (b - a) * k / n), k == n, route[port_idx[leg + 1]][2]))
    path = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y, _ in samp)
    return path, fields, pts[0]


def port_box(x, y, name, sub, fest=None, w=None):
    lines = [sub] + ([fest] if fest else [])
    if w is None:
        w = max(len(name) * 7.4, max(len(l) for l in lines) * 5.5) + 18
    h = 22 + 13 * len(lines)
    s = (f'<g><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h}" rx="7" fill="#fff" stroke="{NAVY}" stroke-width="1.4"/>'
         + label(x + 8, y + 16, name, 12.5, 800, anchor="start")
         + label(x + 8, y + 30, sub, 9.6, 600, anchor="start", col=TOWN))
    if fest:
        s += label(x + 8, y + 43, fest, 9.6, 700, anchor="start", col=ORANGE)
    return s + '</g>'


def draw_route(P, route, fpl, port_info, start_box, mini=False, s_off=(0, 0)):
    s = []
    path, fields, start = route_fields(P, route, fpl)
    s.append(f'<path d="{path}" fill="none" stroke="#fff" stroke-width="{7 if not mini else 9}" stroke-linecap="round" stroke-linejoin="round" opacity="0.9"/>')
    s.append(f'<path d="{path}" fill="none" stroke="{NAVY}" stroke-width="{2.2 if not mini else 5}" stroke-dasharray="{"6 6" if not mini else "12 10"}" stroke-linecap="round"/>')
    if mini:
        return "".join(s), fields
    sx, sy = start[0] + s_off[0], start[1] + s_off[1]
    num = 0
    total = len(fields)
    for (x, y), is_port, pname in fields:
        num += 1
        if is_port:
            final = num == total
            s.append(flag(x + 1, y - 10, NAVY if final else ORANGE))
            s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="12.5" fill="#fff" stroke="{ORANGE}" stroke-width="3"/>')
            s.append(label(x, y + 4.3, str(num), 11.5, 800))
            info = port_info.get(pname)
            if info:
                sub, fest, (dx, dy) = info
                s.append(port_box(x + dx, y + dy, pname, sub, fest))
        else:
            s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9.5" fill="#fff" stroke="{NAVY}" stroke-width="2"/>')
            s.append(label(x, y + 3.6, str(num), 9.5, 700))
    # start marker (on top, slightly offset so the final port circle stays readable)
    s.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="11" fill="{NAVY}" stroke="#fff" stroke-width="2"/>')
    s.append(label(sx, sy + 4, "S", 11, 800, col="#fff"))
    bx, by, title, sub = start_box
    bw = 196
    s.append(f'<g><rect x="{bx:.1f}" y="{by:.1f}" width="{bw}" height="40" rx="8" fill="{NAVY}" stroke="{NAVY}" stroke-width="1.4"/>'
             + label(bx + bw / 2, by + 17, title, 12, 800, col="#fff")
             + label(bx + bw / 2, by + 32, sub, 9.6, 600, col="#cfe3f2") + '</g>')
    return "".join(s), fields


# ================================================================ VEN RUNDT
VEN_P = Proj(55.655, 55.972, 12.40, 13.00, 700)

# Zealand + Amager seen from the Øresund (east coast only matters)
V_SJ = [(55.60, 12.30), (55.60, 12.55), (55.575, 12.570), (55.570, 12.630), (55.590, 12.680), (55.615, 12.668),
        (55.640, 12.655), (55.665, 12.640), (55.690, 12.622), (55.705, 12.628), (55.712, 12.605), (55.718, 12.592),
        (55.726, 12.582), (55.740, 12.582), (55.760, 12.598), (55.776, 12.602), (55.790, 12.600), (55.815, 12.588),
        (55.850, 12.575), (55.884, 12.548), (55.910, 12.530), (55.935, 12.522), (55.962, 12.540), (55.995, 12.572),
        (56.03, 12.60), (56.03, 12.30)]
V_SWE = [(55.60, 13.20), (55.60, 13.00), (55.650, 13.050), (55.700, 13.040), (55.725, 13.005), (55.745, 12.930),
         (55.757, 12.902), (55.775, 12.915), (55.800, 12.935), (55.830, 12.925), (55.850, 12.880), (55.862, 12.835),
         (55.872, 12.812), (55.888, 12.825), (55.910, 12.818), (55.940, 12.800), (55.970, 12.770), (56.000, 12.730),
         (56.03, 12.71), (56.03, 13.20)]
V_SALT = [(55.672, 12.765), (55.668, 12.792), (55.650, 12.805), (55.632, 12.790), (55.630, 12.760), (55.650, 12.745)]
VEN = [(55.926, 12.676), (55.923, 12.695), (55.917, 12.712), (55.910, 12.724), (55.900, 12.731), (55.893, 12.722),
       (55.891, 12.705), (55.895, 12.682), (55.901, 12.666), (55.912, 12.663), (55.921, 12.667)]

VEN_ROUTE = [(55.719, 12.596, "KØS"), (55.728, 12.625, None), (55.780, 12.632, None), (55.840, 12.626, None),
             (55.880, 12.640, None), (55.9005, 12.6575, "Ven – Kyrkbacken"),
             (55.915, 12.651, None), (55.931, 12.668, None), (55.930, 12.700, None), (55.912, 12.730, "Ven – Bäckviken"),
             (55.896, 12.742, None), (55.884, 12.727, None), (55.850, 12.705, None), (55.790, 12.686, None),
             (55.740, 12.660, None), (55.714, 12.632, "KØS · i mål")]
VEN_FIELDS = [4, 1, 4]
VEN_LEGS = [("KØS → forbi Tuborg Havn → Ven, Kyrkbacken", 14, 4),
            ("Kyrkbacken → nord om Ven → Bäckviken", 3, 1),
            ("Bäckviken → syd om Ven → KØS", 13, 4)]
VEN_PORTS = {
    "Ven – Kyrkbacken": ("ca. 14 sm fra KØS", "Havnefest: lær ottetalsknob", (-200, -64)),
    "Ven – Bäckviken": ("ca. 3 sm – nord om Ven", "Havnefest: lær råbåndsknob", (22, -58)),
}


def ven_svg(mini=False):
    P = VEN_P
    W, H = P.W, P.H
    s = [f'<svg viewBox="0 0 {W:.0f} {H:.0f}" xmlns="http://www.w3.org/2000/svg" class="chart">']
    s.append(f'<rect x="0" y="0" width="{W:.0f}" height="{H:.0f}" fill="{WATER}"/>')
    if not mini:
        for lat in [55.70, 55.80, 55.90]:
            y = P(lat, 12.5)[1]
            s.append(f'<line x1="0" y1="{y:.1f}" x2="{W:.0f}" y2="{y:.1f}" stroke="#b9d6ea" stroke-width="0.8" stroke-dasharray="4 6"/>')
        for lon in [12.5, 12.7, 12.9]:
            x = P(55.8, lon)[0]
            s.append(f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{H:.0f}" stroke="#b9d6ea" stroke-width="0.8" stroke-dasharray="4 6"/>')
    for p in (V_SJ, V_SWE):
        s.append(poly(P, p, t=0.35))
    s.append(poly(P, V_SALT, sw=1.2))
    s.append(poly(P, VEN, sw=2.0, t=0.5))
    if not mini:
        s.append(label(*P(55.80, 12.475), "SJÆLLAND", 17, 800, ls=3, col=LANDTXT, rot=-90))
        s.append(label(*P(55.84, 12.965), "SVERIGE", 17, 800, ls=3, col=LANDTXT, rot=-90))
        s.append(label(*P(55.672, 12.49), "KØBENHAVN", 12, 800, ls=2, col=LANDTXT))
        s.append(label(*P(55.612, 12.60), "Amager", 11, 700, col=LANDTXT, italic=True))
        s.append(label(*P(55.658, 12.828), "Saltholm", 10, 600, col="#8c7a55", italic=True, anchor="start"))
        x, y = P(55.83, 12.78)
        s.append(label(x, y, "Ø R E S U N D", 16, 800, col=SEA, op=0.5, rot=-72))
        s.append(label(*P(55.909, 12.697), "VEN", 12, 800, ls=1.5, col="#8c7a55"))
        s.append(town(P, 55.870, 12.830, "Landskrona", "start", 7, 4))
        s.append(town(P, 55.757, 12.905, "Barsebäck", "start", 7, 4, 9.5))
        s.append(town(P, 55.884, 12.548, "Rungsted", "end", -7, 4, 9.5))
        s.append(town(P, 55.776, 12.602, "Klampenborg", "end", -7, 4, 9.5))
        s.append(town(P, 55.962, 12.540, "Humlebæk", "end", -7, 4, 9.5))
        # Tuborg Havn passage flag (no field: it lies right next to KØS)
        tx, ty = P(55.7265, 12.5835)
        s.append(flag(tx, ty, ORANGE, 20))
        s.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="3" fill="{NAVY}"/>')
        s.append(f'<g><rect x="{tx-148:.1f}" y="{ty-44:.1f}" width="128" height="34" rx="7" fill="#fff" stroke="{NAVY}" stroke-width="1.2"/>'
                 + label(tx - 140, ty - 29, "Tuborg Havn", 11.5, 800, anchor="start")
                 + label(tx - 140, ty - 16, "første flag – vink!", 9.4, 700, anchor="start", col=ORANGE) + '</g>')
        for la, lo in [(55.70, 12.80), (55.77, 12.74), (55.95, 12.64), (55.82, 12.86), (55.69, 12.71)]:
            s.append(waves(*P(la, lo)))
        s.append(compass(*P(55.935, 12.455), 28))
    r, fields = draw_route(P, VEN_ROUTE, VEN_FIELDS, VEN_PORTS,
                           (P(55.719, 12.596)[0] - 200, P(55.719, 12.596)[1] + 40, "START og MÅL: KØS Sejlsport", "Svaneknoppen, København Ø"),
                           mini=mini, s_off=(-12, 6))
    s.append(r)
    if not mini:
        s.append(boat(*P(55.69, 12.665), 1.1))
        s.append(stamp(W - 196, 12, [("IKKE TIL NAVIGATION", 800, NAVY), ("Distancer er ca. – måles på", 700, ORANGE),
                                         ("søkort før tryk", 700, ORANGE)], 184))
    s.append('</svg>')
    return "".join(s)


# ================================================================ SJÆLLAND RUNDT
SJ_P = Proj(54.86, 56.27, 10.45, 13.05, 700)

ZEA = [
    # København -> nord langs Øresund
    (55.718, 12.592), (55.726, 12.582), (55.760, 12.598), (55.790, 12.600), (55.850, 12.575), (55.884, 12.548),
    (55.935, 12.522), (55.962, 12.540), (55.995, 12.572), (56.020, 12.600), (56.040, 12.622),
    # nordkysten
    (56.062, 12.585), (56.090, 12.470), (56.105, 12.390), (56.126, 12.310), (56.110, 12.200), (56.098, 12.140),
    (56.058, 12.065), (56.020, 11.965), (55.992, 11.885), (55.978, 11.848),
    # Roskilde Fjord, østbred ned
    (55.955, 11.868), (55.925, 11.945), (55.885, 11.995), (55.840, 12.060), (55.780, 12.075), (55.720, 12.062),
    (55.655, 12.092),
    # vestbred op (Hornsherred)
    (55.695, 12.030), (55.765, 12.020), (55.830, 12.012), (55.872, 11.958), (55.912, 11.912), (55.938, 11.890),
    # Isefjord, østbred ned
    (55.905, 11.868), (55.840, 11.880), (55.770, 11.875), (55.700, 11.848), (55.662, 11.800),
    # bunden af Isefjord / Holbæk Fjord
    (55.690, 11.745), (55.712, 11.712), (55.715, 11.655),
    # Isefjord, vestbred op (Odsherred)
    (55.770, 11.665), (55.830, 11.682), (55.885, 11.665), (55.925, 11.682), (55.948, 11.740), (55.960, 11.778),
    # Odsherreds nordkyst og Sjællands Odde
    (55.970, 11.700), (55.973, 11.600), (55.975, 11.500), (55.979, 11.420), (55.985, 11.335), (55.993, 11.288),
    (55.986, 11.268), (55.970, 11.300), (55.960, 11.380), (55.946, 11.460), (55.928, 11.515),
    # Sejerø Bugt
    (55.880, 11.480), (55.840, 11.420), (55.800, 11.380), (55.757, 11.330), (55.745, 11.250), (55.738, 11.150),
    # Røsnæs
    (55.748, 11.050), (55.753, 10.950), (55.746, 10.868), (55.730, 10.872), (55.716, 10.960), (55.700, 11.040),
    (55.686, 11.092),
    # Kalundborg Fjord sydside / Asnæs
    (55.671, 11.060), (55.668, 11.000), (55.664, 10.930), (55.646, 10.948), (55.628, 11.020), (55.598, 11.080),
    # Reersø og ned til Korsør
    (55.555, 11.120), (55.527, 11.088), (55.505, 11.118), (55.470, 11.168), (55.410, 11.160), (55.365, 11.118),
    (55.335, 11.132),
    # Korsør -> Skælskør -> Karrebæksminde
    (55.290, 11.168), (55.240, 11.212), (55.198, 11.248), (55.215, 11.330), (55.200, 11.420), (55.195, 11.510),
    (55.180, 11.600), (55.172, 11.660),
    # Karrebæk -> Knudshoved -> Vordingborg
    (55.130, 11.720), (55.080, 11.742), (55.042, 11.690), (55.030, 11.735), (55.034, 11.820), (55.010, 11.880),
    (55.003, 11.920), (54.990, 12.000), (54.990, 12.090), (54.995, 12.162),
    # op mod Præstø, Feddet, Fakse Bugt
    (55.050, 12.168), (55.100, 12.120), (55.120, 12.052), (55.150, 12.062), (55.165, 12.120), (55.190, 12.160),
    (55.225, 12.175), (55.240, 12.250), (55.255, 12.360),
    # Stevns Klint
    (55.275, 12.432), (55.300, 12.455), (55.340, 12.442), (55.380, 12.420), (55.400, 12.360), (55.415, 12.280),
    (55.440, 12.212), (55.458, 12.190),
    # Køge Bugt nord
    (55.500, 12.200), (55.550, 12.240), (55.585, 12.300), (55.610, 12.380), (55.620, 12.460), (55.610, 12.540),
    # Amager
    (55.575, 12.570), (55.570, 12.630), (55.590, 12.680), (55.630, 12.660), (55.665, 12.640), (55.700, 12.625),
    (55.712, 12.602),
]
FYN = [(55.75, 10.30), (55.66, 10.52), (55.622, 10.600), (55.580, 10.598), (55.520, 10.615), (55.455, 10.660),
       (55.400, 10.705), (55.335, 10.790), (55.296, 10.858), (55.276, 10.800), (55.210, 10.820), (55.140, 10.800),
       (55.080, 10.705), (55.050, 10.620), (54.95, 10.40), (54.95, 10.30)]
LANGELAND = [(55.140, 10.905), (55.090, 10.940), (55.000, 10.955), (54.900, 10.900), (54.80, 10.85), (54.80, 10.72),
             (54.900, 10.700), (54.970, 10.730), (55.050, 10.800), (55.115, 10.860)]
LOLLAND = [(54.80, 10.95), (54.850, 11.000), (54.880, 11.100), (54.905, 11.250), (54.918, 11.380), (54.885, 11.500),
           (54.865, 11.650), (54.885, 11.790), (54.860, 11.850), (54.78, 11.85)]
FALSTER = [(54.78, 11.88), (54.900, 11.830), (54.955, 11.862), (54.945, 11.950), (54.900, 12.035), (54.860, 12.090),
           (54.78, 12.12)]
MOEN = [(54.990, 12.190), (55.020, 12.240), (55.058, 12.268), (55.040, 12.310), (55.020, 12.400), (55.010, 12.500),
        (54.980, 12.552), (54.948, 12.530), (54.930, 12.450), (54.940, 12.330), (54.955, 12.250)]
SWE = [(55.50, 13.30), (55.55, 13.00), (55.600, 12.980), (55.650, 13.050), (55.700, 13.040), (55.745, 12.930),
       (55.757, 12.902), (55.800, 12.935), (55.850, 12.880), (55.872, 12.812), (55.910, 12.818), (55.970, 12.770),
       (56.030, 12.705), (56.080, 12.660), (56.150, 12.580), (56.200, 12.550), (56.255, 12.540), (56.290, 12.470),
       (56.305, 12.440), (56.40, 12.50), (56.40, 13.30)]
SEJERO = [(55.925, 11.200), (55.900, 11.180), (55.870, 11.115), (55.858, 11.085), (55.875, 11.095), (55.905, 11.150)]
SALT = [(55.672, 12.765), (55.668, 12.792), (55.650, 12.805), (55.632, 12.790), (55.630, 12.760), (55.650, 12.745)]
VEN_S = [(55.926, 12.676), (55.910, 12.724), (55.893, 12.722), (55.901, 12.666)]
SMALL = [  # Omø, Agersø, Sprogø, Fejø, Femø (small, slightly enlarged)
    [(55.170, 11.120), (55.160, 11.160), (55.145, 11.150), (55.150, 11.115)],
    [(55.225, 11.180), (55.215, 11.215), (55.195, 11.205), (55.200, 11.175)],
    [(55.340, 10.955), (55.335, 10.985), (55.322, 10.975), (55.326, 10.950)],
    [(54.960, 11.370), (54.955, 11.430), (54.935, 11.430), (54.940, 11.370)],
    [(54.985, 11.520), (54.975, 11.560), (54.960, 11.545), (54.968, 11.510)],
]

SJ_ROUTE = [
    (55.719, 12.596, "KØS"), (55.730, 12.630, None), (55.830, 12.630, None), (55.960, 12.620, None),
    (56.035, 12.640, "Helsingør"),
    (56.090, 12.600, None), (56.140, 12.450, None), (56.142, 12.312, "Gilleleje"),
    (56.140, 12.140, None), (56.085, 11.990, None), (55.988, 11.825, "Hundested"),
    (55.995, 11.660, None), (55.998, 11.500, None), (55.990, 11.380, "Odden"),
    (56.008, 11.270, None), (55.960, 11.245, None), (55.860, 11.250, None), (55.775, 11.100, None),
    (55.762, 10.850, None), (55.712, 10.845, None), (55.696, 10.960, None), (55.678, 11.070, "Kalundborg"),
    (55.684, 10.960, None), (55.672, 10.885, None), (55.630, 10.940, None), (55.520, 11.020, None),
    (55.420, 11.080, None), (55.335, 11.100, "Korsør"),
    (55.270, 11.100, None), (55.190, 11.200, None), (55.120, 11.420, None), (55.070, 11.600, None),
    (55.012, 11.760, None), (54.995, 11.905, "Vordingborg"),
    (54.978, 12.040, None), (54.985, 12.178, None), (55.050, 12.200, None), (55.110, 12.230, None),
    (55.190, 12.290, None), (55.250, 12.385, "Rødvig"),
    (55.285, 12.485, None), (55.345, 12.480, None), (55.410, 12.390, None), (55.455, 12.215, "Køge"),
    (55.500, 12.330, None), (55.540, 12.560, None), (55.585, 12.720, None), (55.660, 12.705, None),
    (55.700, 12.668, "KØS · i mål"),
]
SJ_FIELDS = [3, 2, 3, 2, 4, 4, 5, 4, 2, 4]
SJ_LEGS = [("KØS → Helsingør", 20), ("Helsingør → Gilleleje", 13), ("Gilleleje → Hundested", 17),
           ("Hundested → Odden", 15), ("Odden → Kalundborg", 28), ("Kalundborg → Korsør", 26),
           ("Korsør → Vordingborg", 32), ("Vordingborg → Rødvig", 26), ("Rødvig → Køge", 17), ("Køge → KØS", 26)]
SJ_PORTS = {  # sub, fest, box offset
    "Helsingør": ("ca. 20 sm", None, (-100, 12)),
    "Gilleleje": ("ca. 13 sm", None, (-100, -52)),
    "Hundested": ("ca. 17 sm", None, (-95, -58)),
    "Odden": ("ca. 15 sm", None, (-104, -58)),
    "Kalundborg": ("ca. 28 sm", None, (20, 8)),
    "Korsør": ("ca. 26 sm", None, (-84, 10)),
    "Vordingborg": ("ca. 32 sm", None, (-118, -8)),
    "Rødvig": ("ca. 26 sm", None, (20, -10)),
    "Køge": ("ca. 17 sm", None, (-80, -48)),
}


def sjaelland_svg(mini=False):
    P = SJ_P
    W, H = P.W, P.H
    s = [f'<svg viewBox="0 0 {W:.0f} {H:.0f}" xmlns="http://www.w3.org/2000/svg" class="chart">']
    s.append(f'<rect x="0" y="0" width="{W:.0f}" height="{H:.0f}" fill="{WATER}"/>')
    if not mini:
        for lat in [55.0, 55.5, 56.0]:
            y = P(lat, 11)[1]
            s.append(f'<line x1="0" y1="{y:.1f}" x2="{W:.0f}" y2="{y:.1f}" stroke="#b9d6ea" stroke-width="0.8" stroke-dasharray="4 6"/>')
        for lon in [11.0, 11.5, 12.0, 12.5]:
            x = P(55.5, lon)[0]
            s.append(f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{H:.0f}" stroke="#b9d6ea" stroke-width="0.8" stroke-dasharray="4 6"/>')
    for p in (FYN, LANGELAND, LOLLAND, FALSTER, MOEN, SWE):
        s.append(poly(P, p, t=0.4))
    s.append(poly(P, ZEA, sw=1.8, t=0.32))
    for p in [SEJERO, SALT, VEN_S] + SMALL:
        s.append(poly(P, grow(p, 1.25), sw=1.1, t=0.5))
    if not mini:
        s.append(label(*P(55.47, 11.55), "S J Æ L L A N D", 22, 800, col=LANDTXT))
        s.append(label(*P(55.42, 10.62), "FYN", 15, 800, ls=2, col=LANDTXT))
        s.append(label(*P(54.875, 11.30), "Lolland", 11, 700, col=LANDTXT, italic=True))
        s.append(label(*P(54.89, 11.97), "Falster", 11, 700, col=LANDTXT, italic=True))
        s.append(label(*P(54.985, 12.40), "Møn", 12, 700, col=LANDTXT, italic=True))
        s.append(label(*P(56.17, 12.80), "SVERIGE", 15, 800, ls=2, col=LANDTXT))
        s.append(label(*P(55.88, 11.82), "Isefjord", 9.5, 700, col=SEA, italic=True, rot=-80))
        s.append(label(*P(55.80, 12.04), "Roskilde Fjord", 9.5, 700, col=SEA, italic=True, rot=-82))
        s.append(label(*P(55.86, 11.55), "Odsherred", 10.5, 700, col=LANDTXT, italic=True))
        s.append(label(*P(56.20, 11.45), "K A T T E G A T", 16, 800, col=SEA, op=0.55))
        s.append(label(*P(55.44, 10.87), "STOREBÆLT", 10, 800, ls=2, col=SEA, op=0.7, rot=-80))
        s.append(label(*P(55.04, 11.27), "Smålandsfarvandet", 10.5, 700, col=SEA, op=0.75, italic=True))
        s.append(label(*P(55.567, 12.45), "Køge Bugt", 9.5, 700, col=SEA, op=0.8, italic=True))
        s.append(label(*P(55.15, 12.70), "ØSTERSØEN", 12, 800, ls=2, col=SEA, op=0.55))
        s.append(label(*P(55.86, 12.69), "Øresund", 10, 700, col=SEA, op=0.8, italic=True, rot=-80))
        s.append(town(P, 55.715, 11.72, "Holbæk", "end", -6, 13, 9.5))
        s.append(town(P, 55.23, 11.76, "Næstved", "start", 6, 4, 9.5))
        s.append(town(P, 55.31, 10.79, "Nyborg", "end", -6, 4, 9.5))
        s.append(town(P, 56.045, 12.695, "Helsingborg", "start", 7, 4, 9.5))
        s.append(label(*P(55.90, 11.13), "Sejerø", 9, 600, col="#8c7a55", italic=True, anchor="end"))
        for la, lo in [(56.20, 12.10), (55.60, 10.92), (55.00, 12.70), (55.42, 12.70), (56.22, 10.90), (55.13, 11.05)]:
            s.append(waves(*P(la, lo)))
        s.append(compass(*P(56.10, 10.78), 30))
    k = P(55.719, 12.596)
    r, fields = draw_route(P, SJ_ROUTE, SJ_FIELDS, SJ_PORTS,
                           (k[0] - 200, k[1] + 24, "START og MÅL: KØS Sejlsport", "Svaneknoppen, København Ø"), mini=mini, s_off=(-10, -2))
    s.append(r)
    if not mini:
        s.append(boat(*P(55.37, 12.82), 1.1))
        s.append(stamp(12, H - 70, [("IKKE TIL NAVIGATION", 800, NAVY), ("Distancer er ca. – måles på", 700, ORANGE),
                                         ("søkort før tryk", 700, ORANGE)], 184))
    s.append('</svg>')
    return "".join(s)


def chart_svg(mini=False):
    """Mini map for the app wireframe: the active tour (Ven Rundt)."""
    return ven_svg(mini=mini)
