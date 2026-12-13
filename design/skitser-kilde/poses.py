"""Poses for exercise cards. Each pose fn returns svg for one panel (local coords, panel 135 x 120, floor y=112)."""
from fig import figure, arrow, ang_of, ORANGE, SEA, SEA_L, NAVY
import math

F = 112
C = F - 3


def mat(x1=8, x2=127):
    return (f'<rect x="{x1}" y="{F-1}" width="{x2-x1}" height="5" rx="2.5" fill="{SEA_L}"/>'
            f'<line x1="2" y1="{F+1.5}" x2="133" y2="{F+1.5}" stroke="#9fb6cc" stroke-width="1.2"/>')


def floor_only():
    return f'<line x1="2" y1="{F+1.5}" x2="133" y2="{F+1.5}" stroke="#9fb6cc" stroke-width="1.2"/>'


def stand(x=67, arms=(("a", 95, 100), ("a", 85, 80))):
    return figure(hip=(x, C - 42), torso=-90, arms=arms,
                  legs=(("a", 92, 90), ("a", 88, 90)))


# ---------- PAS A ----------
def traestamme_start():
    return mat() + stand(60)


def traestamme_end():
    return mat() + figure(hip=(48, C - 21), torso=-78,
                          arms=(("a", -4, -4), ("a", 3, 3)),
                          legs=(("a", 1, 90), ("a", 4, 92))) + arrow(26, 50, 26, 80, w=2.5)


def planke_start():
    return mat() + figure(hip=(62, 105.5), torso=-23,
                          arms=(("a", 90, 0), ("a", 88, -2)),
                          legs=(("a", 180, 180), ("a", 178, 178)), feet=(186, 184), head=-8)


def planke_end():
    return mat() + figure(neck=(90, 94), torso=-7.2,
                          arms=(("a", 90, 0), ("a", 88, -2)),
                          legs=(("a", 172.8, 172.8), ("a", 171, 171)), head=8) + arrow(57, 106, 57, 84, w=2.5)


def bro_start():
    return mat() + figure(hip=(62, 104), torso=180, head=16,
                          arms=(("a", 10, 0), ("a", 8, 0)),
                          legs=(("t", (86, 106), -1), ("t", (89, 106), -1)), feet=(0, 0))


def bro_end():
    return mat() + figure(hip=(60, 93), torso=160, head=36,
                          arms=(("a", 10, 0), ("a", 8, 0)),
                          legs=(("t", (86, 106), -1), ("t", (89, 106), -1)), feet=(0, 0)) + arrow(60, 82, 60, 58, w=2.5)


def arm_start():
    return mat() + figure(neck=(94.9, 80), torso=-30.6, head=12,
                          arms=(("a", 90, 90), ("a", 88, 90)),
                          legs=(("a", 149.4, 205), ("a", 150, 200)), feet=(205, 200))


def arm_end():
    return mat() + figure(neck=(101, 96), torso=-11.3, head=22,
                          arms=(("t", (93, 109), 1), ("t", (91, 109), 1)),
                          legs=(("a", 168.7, 215), ("a", 169, 210)), feet=(215, 210)) + arrow(124, 62, 124, 86, w=2.5, both=True)


def tape(x=67):
    return f'<rect x="{x-3}" y="{F-2}" width="6" height="6" rx="1" fill="{ORANGE}"/>'


def sidehop_start():
    return mat() + tape() + figure(hip=(42, 67), torso=-90, front=True,
                                   arms=(("a", 140, 115), ("a", 40, 65)),
                                   legs=(("a", 97, 88), ("a", 83, 92)), feet=(180, 0))


def sidehop_end():
    return (mat() + tape() + figure(hip=(95, 58), torso=-90, front=True,
                                    arms=(("a", 200, 230), ("a", -20, -50)),
                                    legs=(("a", 110, 78), ("a", 70, 102)), feet=(180, 0))
            + arrow(28, 104, 80, 104, curve=-22, w=2.5, dash=True))


def superman_start():
    return mat() + figure(hip=(52, 105), torso=0, head=-48,
                          arms=(("a", 3, 0), ("a", 2, -1)),
                          legs=(("a", 180, 180), ("a", 179, 179)), feet=(185, 183))


def superman_end():
    return (mat() + figure(hip=(52, 105), torso=-12, head=4, arm_behind=True,
                           arms=(("a", -30, -30), ("a", -26, -26)),
                           legs=(("a", 190, 190), ("a", 187, 187)), feet=(195, 192))
            + arrow(118, 100, 118, 82, w=2.5) + arrow(14, 108, 14, 88, w=2.5))


# ---------- PAS B ----------
def tstand_start():
    return mat() + figure(hip=(66, C - 42), torso=-90,
                          arms=(("a", 95, 100), ("a", 85, 80)),
                          legs=(("a", 90, 90), ("a", 110, 165)))


def tstand_end():
    return (mat() + figure(hip=(52, C - 42), torso=0, head=0,
                           arms=(("a", 28, 20), ("a", 34, 26)),
                           legs=(("a", 90, 90), ("a", 180, 180)))
            + arrow(70, 18, 112, 52, w=2.5, curve=-14))


def udfald_start():
    return mat() + stand(70)


def udfald_end():
    return mat() + figure(hip=(66, C - 21), torso=-90,
                          arms=(("a", 95, 100), ("a", 85, 90)),
                          legs=(("a", 0, 90), ("a", 130.4, 190)), feet=(None, 100)) + arrow(30, 60, 30, 88, w=2.5)


def sideplanke_start():
    return mat() + figure(hip=(71.7, 104), torso=-19.5, front=True,
                          arms=(("a", 90, 0), ("a", 168, 168)),
                          legs=(("a", 180, 180), ("a", 178, 178)), feet=(180, 178))


def sideplanke_end():
    return (mat() + figure(neck=(100, 94), torso=-9.6, front=True,
                           arms=(("a", 90, 0), ("a", -90, -90)),
                           legs=(("a", 170.4, 170.4), ("a", 168.5, 168.5)), feet=(170, 168))
            + arrow(64, 107, 64, 86, w=2.5))


def birddog_start():
    return mat() + figure(hip=(45, 84), torso=-10, head=55,
                          arms=(("t", (76, 109), -1), ("t", (73, 109), -1)),
                          legs=(("a", 90, 180), ("a", 88, 180)), feet=(180, 180))


def birddog_end():
    return (mat() + figure(hip=(45, 84), torso=-10, head=55,
                           arms=(("a", -16, -14), ("t", (73, 109), -1)),
                           legs=(("a", 90, 180), ("a", 183, 183)), feet=(180, 183)))


def bjorn_start():
    return mat() + figure(hip=(46, 79), torso=-4, head=30,
                          arms=(("t", (78, 109), -1), ("t", (74, 109), -1)),
                          legs=(("t", (36, 104), -1), ("t", (31, 104), -1)))


def bjorn_end():
    return (mat() + figure(hip=(66, 79), torso=-4, head=30,
                           arms=(("t", (104, 109), -1), ("t", (95, 109), -1)),
                           legs=(("t", (50, 104), -1), ("t", (58, 101), -1)))
            + arrow(20, 50, 52, 50, w=2.5))


def puder():
    return (f'<rect x="3" y="{F-5}" width="22" height="8" rx="4" fill="{SEA}"/>'
            f'<rect x="110" y="{F-5}" width="22" height="8" rx="4" fill="{SEA}"/>')


def sideskridt_start():
    return (floor_only() + puder() + figure(hip=(34, 74), torso=-90, front=True,
                                             arms=(("a", 125, 60), ("a", 55, 120)),
                                             legs=(("a", 140, 100), ("a", 40, 80)), feet=(180, 0)))


def sideskridt_end():
    return (floor_only() + puder() + figure(hip=(101, 74), torso=-90, front=True,
                                             arms=(("a", 125, 60), ("a", 55, 120)),
                                             legs=(("a", 140, 100), ("a", 40, 80)), feet=(180, 0))
            + arrow(40, 22, 95, 22, w=2.5, both=True))


POSES = {
    "traestamme": (traestamme_start, traestamme_end),
    "planke": (planke_start, planke_end),
    "bro": (bro_start, bro_end),
    "arm": (arm_start, arm_end),
    "sidehop": (sidehop_start, sidehop_end),
    "superman": (superman_start, superman_end),
    "tstand": (tstand_start, tstand_end),
    "udfald": (udfald_start, udfald_end),
    "sideplanke": (sideplanke_start, sideplanke_end),
    "birddog": (birddog_start, birddog_end),
    "bjorn": (bjorn_start, bjorn_end),
    "sideskridt": (sideskridt_start, sideskridt_end),
}


def card_svg(key):
    s, e = POSES[key]
    return (f'<svg viewBox="0 10 300 112" xmlns="http://www.w3.org/2000/svg" class="pose">'
            f'<g>{s()}</g>'
            f'<g transform="translate(150,60)">{arrow(-9, 0, 9, 0, w=3.5)}</g>'
            f'<g transform="translate(165,0)">{e()}</g></svg>')
