from fig import figure, arrow, ORANGE, SEA, SEA_L, NAVY
KID = dict(col=SEA, farcol='#9cc9e8')
import math

F = 126
C = F - 3


def floor():
    return (f'<rect x="10" y="{F-1}" width="280" height="5" rx="2.5" fill="{SEA_L}"/>'
            f'<line x1="2" y1="{F+1.5}" x2="298" y2="{F+1.5}" stroke="#9fb6cc" stroke-width="1.2"/>')


def bubble(x, y, text, w=None, tail=-1):
    w = w or (len(text) * 7 + 14)
    tx = x + (10 if tail < 0 else w - 10)
    return (f'<g><rect x="{x}" y="{y}" width="{w}" height="18" rx="9" fill="#fff" stroke="{NAVY}" stroke-width="1.4"/>'
            f'<path d="M{tx-4},{y+17.5} L{tx},{y+25} L{tx+4},{y+17.5}" fill="#fff" stroke="{NAVY}" stroke-width="1.4" stroke-linejoin="round"/>'
            f'<rect x="{tx-4.5}" y="{y+15}" width="9" height="3" fill="#fff"/>'
            f'<text x="{x+w/2}" y="{y+12.8}" text-anchor="middle" font-size="11" font-weight="800" fill="{NAVY}">{text}</text></g>')


def star(cx, cy, r=7, col=ORANGE):
    pts = []
    for i in range(16):
        rr = r if i % 2 == 0 else r * 0.45
        a = math.pi * 2 * i / 16
        pts.append(f"{cx + rr*math.cos(a):.1f},{cy + rr*math.sin(a):.1f}")
    return f'<polygon points="{" ".join(pts)}" fill="{col}"/>'


def klap():
    a = figure(neck=(110, C - 29 * 1.15), torso=-18.6, s=1.15, head=18, arm_behind=False,
               arms=(("t", (148, 99), 1), ("a", 90, 90)),
               legs=(("a", 161.4, 161.4), ("a", 160, 160)))
    b = figure(neck=(190, C - 29 * 0.85), torso=-18.7, s=0.85, face=-1, **KID, head=18,
               arms=(("t", (155, 99), 1), ("a", 90, 90)),
               legs=(("a", 161.3, 161.3), ("a", 160, 160)))
    return floor() + a + b + star(151.5, 97, 9)


def trillebor():
    # child first to get knee
    csvg, cp = figure(neck=(226, C - 29 * 0.8), torso=22, s=0.8, head=-10, **KID,
                      arms=(("a", 90, 90), ("a", 88, 88)),
                      legs=(("a", 202, 135), ("a", 200, 130)), ret=True)
    k = cp["knees"][0]
    asvg = figure(hip=(158, 80), torso=-55, s=1.1, head=25,
                  arms=(("t", (k[0] - 1, k[1] + 1), 1), ("t", (k[0] + 1, k[1] + 2), 1)),
                  legs=(("t", (163, C), -1), ("t", (148, C), -1)))
    return floor() + asvg + csvg + arrow(252, 50, 284, 50, w=2.5) + bubble(118, 8, "Klar?", tail=1) + bubble(238, 66, "JA!")


def rygmodryg():
    a = figure(hip=(143, C - 21 * 1.1), torso=-90, s=1.1, face=-1, head=12,
               arms=(("a", 20, -20), ("a", 25, -15)),
               legs=(("a", 0, 90), ("a", 4, 92)))
    b = figure(hip=(154.5, C - 21 * 0.85), torso=-90, s=0.85, face=1, **KID, head=12,
               arms=(("a", 20, -20), ("a", 25, -15)),
               legs=(("a", 0, 90), ("a", 4, 92)))
    return floor() + a + b


def tovtraek():
    asvg, ap = figure(hip=(86, C - 21 * 1.1 - 1), torso=-108, s=1.1, head=10,
                      arms=(("t", (160, 82), 1), ("t", (160, 84), 1)),
                      legs=(("a", 82, 180), ("a", 80, 180)), feet=(180, 180), ret=True)
    bsvg, bp = figure(hip=(214, 88), torso=-106, s=0.85, face=-1, **KID, head=8,
                      arms=(("t", (140, 80), 1), ("t", (140, 82), 1)),
                      legs=(("t", (190, C), -1), ("t", (196, C), -1)), ret=True)
    h1 = ap["hands"][0]
    h2 = bp["hands"][0]
    tw = (f'<path d="M{h1[0]:.1f},{h1[1]:.1f} Q{(h1[0]+h2[0])/2:.1f},{(h1[1]+h2[1])/2+6:.1f} {h2[0]:.1f},{h2[1]:.1f}" '
          f'fill="none" stroke="{ORANGE}" stroke-width="7" stroke-linecap="round"/>'
          f'<path d="M{h1[0]:.1f},{h1[1]:.1f} Q{(h1[0]+h2[0])/2:.1f},{(h1[1]+h2[1])/2+6:.1f} {h2[0]:.1f},{h2[1]:.1f}" '
          f'fill="none" stroke="#fff" stroke-width="1.4" stroke-dasharray="3 9" stroke-linecap="round"/>')
    return floor() + asvg + bsvg + tw + bubble(20, 20, "Klar?") + bubble(230, 30, "JA!", tail=1)


VB = {"klap": "20 42 260 92", "trillebor": "50 0 260 130", "rygmodryg": "45 22 210 108", "tovtraek": "10 12 280 118"}


def partner_svg(fn):
    return f'<svg viewBox="{VB[fn.__name__]}" xmlns="http://www.w3.org/2000/svg" class="pose">{fn()}</svg>'
