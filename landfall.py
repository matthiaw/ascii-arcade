#!/usr/bin/env python3
# Copyright (c) 2026 Matthias Wegner
# SPDX-License-Identifier: MIT (see the LICENSE file)
"""LANDFALL - set a small descent craft down on hostile moons and planets.

Turn the craft and work its main engine against gravity and inertia, on a limited tank of fuel. Touch down upright
and slowly on a flat pad: the narrow pads pay more (x2 to x5). The camera closes in as the ground comes up. Five
worlds: the Grey Moon, Rime (an icy moon with steady wind), Rustmere (a red planet with thin air and dust storms),
Cinderholm (a volcanic moon with ash plumes and lava lakes) and Skyhaven (floating platforms above the cloud deck
of a gas giant).

Campaign: twenty missions - land on a pad, fetch cargo and fly it to another pad, pick up a stranded crew and
bring them home, refuel at a depot on the way. Three stars each: fuel left, soft touchdowns, time. Free Flight:
endless descents on new ground, three craft, every landing scores pad x softness.

Keys: Left / Right (A / D) turn, Up / Down (W / S) throttle, Space full thrust, X engine off, L level the craft,
Esc / P pause, ? help, V view, M sound.

Part of the ASCII ARCADE. Pure Python 3, no dependencies (macOS / Linux, truecolor terminal recommended).
Run:        python3 landfall.py
Self-test:  python3 landfall.py --selftest
"""
import math
import random
import sys
import time

from arcadekit import (AUTO_LABEL, PAUSE_LINES, AutoMode, Canvas, HeldKeys, KeyTerminal, clamp, draw_title, load_scores,
                       mix, overlay, shade, shared_key, submit, title_screen, title_width)
from arcadesound import Sound

GAME = "landfall"
MISSIONS_KEY = "landfall-missions"      # stars per mission (0..3); a key that is there means the mission is done
TAU = 2 * math.pi
STEP = 1 / 60                           # fixed physics step
PERIOD = 2400.0                         # every world wraps round after this many metres
RES = 0.25                              # metres between height samples
N = int(PERIOD / RES)
DRY, FUEL_MAX, CARGO_KG, CREW_KG = 1000.0, 700.0, 260.0, 160.0
THRUST = 9500.0                         # newtons at full throttle
BURN = 10.0                             # kg of fuel per second at full throttle
ROT_RCS = math.radians(160)             # how fast the thrusters turn the craft to the wanted attitude
ROT_HELD = math.radians(110)            # how fast a held key moves the wanted attitude
TAP_ROT = math.radians(7.5)             # one press (or key repeat) in a classic terminal
TILT_MAX = math.radians(95)
FOOT_Y = 2.4                            # from the centre of mass down to the foot pads
FEET = ((-2.9, -2.4), (2.9, -2.4))
HULL = ((-2.0, -1.0), (2.0, -1.0), (-1.9, 1.8), (1.9, 1.8), (0.0, 3.0), (0.0, -1.85), (-1.2, 3.0), (1.2, 3.0))
VIEW_FAR, VIEW_NEAR = 300.0, 92.0       # metres across the window, high up and close to the ground
ASPECT = 0.6                            # the play area's height / width in pixels the camera plans for
PAD_W = {1: 24.0, 2: 16.0, 3: 12.0, 4: 9.5, 5: 8.0}
DECO = ("cargo", "crew", "base", "depot")
DIFFS = ["easy", "normal", "hard"]
DIFF = {  # fuel tank, gravity, touchdown limits (vertical m/s, sideways m/s, tilt degrees)
    "easy": dict(fuel=1.4, g=0.85, vy=3.0, vx=1.8, ang=14),
    "normal": dict(fuel=1.0, g=1.0, vy=2.2, vx=1.3, ang=10),
    "hard": dict(fuel=0.8, g=1.0, vy=1.6, vx=1.0, ang=7),
}
SOFT = 1.0                              # a touchdown slower than this (m/s down) counts as soft

WORLDS = [
    dict(name="Grey Moon", g=1.62, drag=0.0, wind=0.0, gust=0.0, storm=0.0, style="craters",
         sky=((1, 1, 6), (12, 12, 26)), stars=1.0, sun=(-0.55, 0.83), haze=(30, 30, 40),
         surface=(176, 176, 182), boulder=(132, 132, 140), dust=(190, 190, 196), far=(58, 58, 70),
         strata=[(128, 128, 134), (112, 112, 120), (138, 134, 132), (96, 96, 106), (120, 118, 126), (84, 84, 96)],
         body=("giant", 0.78, 0.2, 0.13, (90, 140, 220), (200, 220, 250)), flame=(255, 170, 90)),
    dict(name="Rime", g=1.25, drag=0.0025, wind=7.0, gust=2.0, storm=0.0, style="ridges",
         sky=((4, 10, 30), (40, 70, 110)), stars=0.6, sun=(0.5, 0.86), haze=(150, 186, 220),
         surface=(232, 244, 255), boulder=(170, 200, 226), dust=(236, 246, 255), far=(96, 128, 170),
         strata=[(186, 214, 240), (150, 190, 228), (206, 228, 246), (120, 160, 206), (170, 204, 236), (100, 140, 190)],
         body=("ringed", 0.22, 0.18, 0.09, (230, 200, 160), (250, 236, 210)), flame=(170, 210, 255)),
    dict(name="Rustmere", g=2.3, drag=0.004, wind=4.0, gust=4.0, storm=1.0, style="mesas",
         sky=((150, 96, 70), (232, 176, 124)), stars=0.0, sun=(-0.4, 0.92), haze=(214, 150, 104),
         surface=(214, 120, 70), boulder=(150, 74, 46), dust=(226, 150, 100), far=(170, 100, 72),
         strata=[(186, 96, 58), (160, 82, 52), (204, 128, 80), (140, 70, 46), (196, 112, 66), (118, 60, 42)],
         body=("sun", 0.3, 0.16, 0.035, (255, 236, 200), (255, 250, 236)), flame=(255, 190, 110)),
    dict(name="Cinderholm", g=1.9, drag=0.0015, wind=1.5, gust=1.0, storm=0.0, style="cones",
         sky=((8, 2, 4), (60, 18, 14)), stars=0.5, sun=(0.6, 0.8), haze=(70, 30, 24),
         surface=(82, 76, 78), boulder=(48, 44, 48), dust=(110, 100, 100), far=(44, 22, 22),
         strata=[(62, 56, 60), (48, 42, 48), (74, 62, 60), (40, 34, 40), (58, 50, 54), (34, 28, 34)],
         body=("giant", 0.2, 0.22, 0.16, (230, 120, 60), (255, 200, 140)), flame=(255, 200, 120)),
    dict(name="Skyhaven", g=2.7, drag=0.006, wind=5.0, gust=3.5, storm=0.0, style="platforms",
         sky=((40, 40, 110), (236, 170, 150)), stars=0.15, sun=(-0.6, 0.8), haze=(200, 160, 170),
         surface=(196, 202, 214), boulder=(150, 156, 170), dust=(236, 236, 246), far=(150, 120, 160),
         strata=[(150, 156, 170)], body=("sun", 0.74, 0.3, 0.05, (255, 230, 190), (255, 250, 230)),
         flame=(255, 180, 110)),
]


class M:
    def __init__(self, world, name, brief, pads, objs, fuel, alt=170.0, vx=3.0):
        self.world, self.name, self.brief = world, name, brief
        self.pads, self.objs, self.fuel, self.alt, self.vx = pads, objs, fuel, alt, vx


MISSIONS = [
    M(0, "First Light", "land on the marked pad", [(180, 1, "pad"), (-260, 2, "pad"), (520, 3, "pad")],
      [("land", 0)], 0.32),
    M(0, "Core Samples", "fetch the cores, fly them to the drop", [(240, 2, "cargo"), (-380, 1, "drop"), (700, 3, "pad")],
      [("load", 0), ("unload", 1)], 0.62),
    M(0, "Lost Surveyor", "pick up the survey crew, bring them home", [(-80, 1, "base"), (560, 2, "crew"), (300, 4, "pad")],
      [("board", 1), ("home", 0)], 0.64),
    M(0, "Dry Tanks", "almost empty: refuel, then the narrow pad", [(200, 2, "depot"), (-420, 4, "pad"), (650, 3, "pad")],
      [("fuel", 0), ("land", 1)], 0.22),
    M(1, "Frost Line", "the wind pushes: land on the x2 pad", [(300, 2, "pad"), (-200, 1, "pad"), (700, 4, "pad")],
      [("land", 0)], 0.34, vx=0.0),
    M(1, "Ice Cores", "load the ice cores, deliver them", [(-300, 2, "cargo"), (450, 2, "drop"), (120, 1, "pad")],
      [("load", 0), ("unload", 1)], 0.64, vx=0.0),
    M(1, "Whiteout", "a crew waits far out on the ice", [(60, 1, "base"), (-620, 3, "crew")],
      [("board", 1), ("home", 0)], 0.66, vx=0.0),
    M(1, "Long Glide", "refuel at the depot, then the far x4 pad", [(400, 1, "depot"), (1000, 4, "pad")],
      [("fuel", 0), ("land", 1)], 0.22, vx=0.0),
    M(2, "Red Dust", "thin air, heavy gravity: land on x2", [(260, 2, "pad"), (-300, 3, "pad"), (600, 1, "pad")],
      [("land", 0)], 0.5),
    M(2, "Mesa Supply", "carry supplies up to the mesa", [(-150, 1, "cargo"), (500, 3, "drop")],
      [("load", 0), ("unload", 1)], 0.8),
    M(2, "Storm Rescue", "a storm is coming: fetch the crew", [(120, 1, "base"), (-420, 2, "crew")],
      [("board", 1), ("home", 0)], 0.86),
    M(2, "Canyon Hop", "refuel, then the x5 pad across the canyon", [(-350, 1, "depot"), (450, 5, "pad")],
      [("fuel", 0), ("land", 1)], 0.36),
    M(3, "Ash Fall", "mind the plumes: land on x2", [(220, 2, "pad"), (-360, 1, "pad"), (560, 4, "pad")],
      [("land", 0)], 0.42),
    M(3, "Hot Freight", "freight across the lava fields", [(320, 1, "cargo"), (-420, 3, "drop")],
      [("load", 0), ("unload", 1)], 0.72),
    M(3, "Lava Field Crew", "a crew cut off by the lava", [(-100, 1, "base"), (600, 3, "crew")],
      [("board", 1), ("home", 0)], 0.8),
    M(3, "Last Ember", "refuel, then the x5 pad by the vents", [(380, 2, "depot"), (-450, 5, "pad")],
      [("fuel", 0), ("land", 1)], 0.36),
    M(4, "Cloud Deck", "land on a platform above the clouds", [(200, 1, "pad"), (-300, 2, "pad")],
      [("land", 0)], 0.6, vx=0.0),
    M(4, "Sky Freight", "freight from one platform to another", [(-260, 2, "cargo"), (340, 3, "drop")],
      [("load", 0), ("unload", 1)], 0.95, vx=0.0),
    M(4, "Drifting Crew", "a crew on a drifting platform", [(150, 1, "base"), (-380, 3, "crew")],
      [("board", 1), ("home", 0)], 0.95, vx=0.0),
    M(4, "Landfall", "load, refuel, deliver to the x5 platform", [(300, 1, "depot"), (-120, 2, "cargo"), (700, 5, "drop")],
      [("load", 1), ("fuel", 0), ("unload", 2)], 0.7, vx=0.0),
]
ACTION = {"land": "LAND", "load": "LOAD", "unload": "DROP", "board": "CREW", "home": "HOME", "fuel": "FUEL"}
ACTION_TEXT = {"land": "land on the %s pad", "load": "load the cargo at the %s pad", "unload": "deliver the cargo to the %s pad",
               "board": "pick up the crew at the %s pad", "home": "bring the crew home to the %s pad",
               "fuel": "refuel at the %s depot"}
WORK = {"land": 0.8, "load": 2.4, "unload": 2.0, "board": 3.0, "home": 0.8}

SND = Sound(GAME, {
    "engine": [dict(w="noise", f=300, f2=220, d=0.27, v=0.34, r="hold")],
    "engine_lo": [dict(w="noise", f=170, d=0.27, v=0.2, r="hold")],
    "rcs": [dict(w="noise", f=5000, f2=3000, d=0.05, v=0.1)],
    "touch": [dict(w="tri", f=190, f2=90, d=0.14, v=0.5), dict(w="noise", f=900, f2=200, d=0.2, v=0.25, at=0)],
    "landed": [dict(w="square", f=523, d=0.06, v=0.24, duty=0.25), dict(w="square", f=784, d=0.06, v=0.24, duty=0.25),
               dict(w="tri", f=1047, d=0.3, v=0.3)],
    "crash": [dict(w="noise", f=1400, f2=60, d=1.0, v=0.75, r="lin"), dict(w="square", f=110, f2=40, d=0.5, v=0.35, at=0)],
    "alarm": [dict(w="square", f=880, d=0.08, v=0.2, duty=0.5), dict(w="square", f=660, d=0.08, v=0.2, duty=0.5)],
    "fuel_low": [dict(w="tri", f=1250, d=0.05, v=0.2), dict(w="tri", f=1250, d=0.05, v=0.2, at=0.11)],
    "load": [dict(w="tri", f=440, d=0.05, v=0.3), dict(w="tri", f=660, d=0.05, v=0.3), dict(w="tri", f=880, d=0.12, v=0.3)],
    "tick": [dict(w="tri", f=1500, d=0.02, v=0.12)],
    "objective": [dict(w="square", f=f, d=0.07, v=0.24, duty=0.25) for f in (659, 784, 988)],
    "done": [dict(w="square", f=f, d=0.09, v=0.26, duty=0.25) for f in (523, 659, 784, 1047, 784)] +
            [dict(w="tri", f=1047, d=0.5, v=0.4, vib=(6, 0.25), r="lin")],
    "fail": [dict(w="tri", f=392, d=0.18, v=0.34), dict(w="tri", f=330, d=0.18, v=0.34),
             dict(w="tri", f=262, d=0.45, v=0.34, r="lin")],
    "menu": [dict(w="tri", f=660, d=0.025, v=0.2)],
    "start": [dict(w="square", f=523, d=0.05, v=0.3, duty=0.25), dict(w="square", f=784, d=0.12, v=0.3, duty=0.25)],
    "pause": [dict(w="tri", f=523, f2=392, d=0.07, v=0.22)],
    "sound_on": [dict(w="tri", f=440, d=0.06, v=0.35), dict(w="tri", f=880, d=0.12, v=0.35)],
})


def help_lines(kitty=True):
    return [
        "LANDFALL - keys",
        "",
        "Left / Right  A / D     turn the craft",
        "Up / Down     W / S     throttle up / down",
        "Space                   full thrust (while held)" if kitty else "Space                   a burst of full thrust",
        "X                       engine off      L   level the craft",
        "Esc / P                 pause     ? help     V view",
        "",
        "Land upright on a flat pad, slower than the limits in",
        "the bottom bar (they turn red when you are too fast).",
        "The engine cuts at touchdown; throttle up to take off.",
        "Narrow pads pay more: x1 to x5. The craft gets heavier",
        "with cargo or crew aboard. Mind wind, plumes and lava.",
        "" if kitty else "Classic terminal: every press is one step - tap often.",
    ]


# =============================================================================================
# Little helpers
# =============================================================================================
def hsh(i, k=0):
    n = (i * 374761393 + k * 668265263 + 1013904223) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffff) / 65535.0


def wrapdiff(d):
    return (d + PERIOD / 2) % PERIOD - PERIOD / 2


def smooth(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def octave(rnd, n, cells, amp, soft=True):
    """One octave of periodic value noise: n samples over the whole world."""
    vals = [rnd.uniform(-1, 1) * amp for _ in range(cells)]
    out = []
    for i in range(n):
        u = i * cells / n
        k = int(u)
        f = u - k
        if soft:
            f = f * f * (3 - 2 * f)
        a, b = vals[k % cells], vals[(k + 1) % cells]
        out.append(a + (b - a) * f)
    return out


# =============================================================================================
# The ground: a height for every quarter metre, pads, lava, platforms
# =============================================================================================
class Pad:
    def __init__(self, cx, mult, kind, h):
        self.cx, self.mult, self.kind, self.h = cx % PERIOD, mult, kind, h
        self.w = PAD_W[mult]
        self.cargo = kind == "cargo"
        self.crew = 3 if kind == "crew" else 0
        self.scored = False

    def holds(self, x0, x1):
        """Are both feet (x0, x1) on the deck?"""
        a, b = wrapdiff(x0 - self.cx), wrapdiff(x1 - self.cx)
        return -self.w / 2 <= min(a, b) and max(a, b) <= self.w / 2


class Terrain:
    def __init__(self, wi, seed, pads):
        self.wi = wi
        w = WORLDS[wi]
        style = w["style"]
        rnd = random.Random(seed * 7919 + wi * 104729 + 17)
        n = int(PERIOD / 2)                    # the coarse shape: one sample every two metres
        self.sky = style == "platforms"
        base = [0.0] * n
        for lam, amp, soft in ((600, 80, True), (300, 46, True), (150, 26, True), (60, 13, True), (24, 6, False),
                               (8, 2.2, False)):
            o = octave(rnd, n, int(PERIOD / lam), amp, soft)
            base = [a + b for a, b in zip(base, o)]
        if style == "craters":
            for _ in range(16):
                cx, r = rnd.uniform(0, PERIOD), rnd.uniform(14, 70)
                depth, rim = r * rnd.uniform(0.18, 0.3), r * rnd.uniform(0.05, 0.1)
                for i in range(n):
                    d = abs(wrapdiff(i * 2 - cx))
                    if d < r:
                        base[i] += rim - (depth + rim) * (1 - (d / r) ** 2)
                    elif d < r * 1.5:
                        base[i] += rim * (1 - (d - r) / (r * 0.5)) ** 2
        elif style == "ridges":
            base = [70 - abs(v) * 1.3 for v in base]
            for _ in range(10):                # ice cliffs: sudden steps
                cx, hgt, wd = rnd.uniform(0, PERIOD), rnd.uniform(-16, 16), rnd.uniform(60, 200)
                for i in range(n):
                    d = wrapdiff(i * 2 - cx)
                    if 0 <= d < wd:
                        base[i] += hgt * min(1.0, d / 3.0) * min(1.0, (wd - d) / 3.0)
        elif style == "mesas":
            out = []
            for v in base:
                q = 26.0
                k = math.floor(v / q)
                f = v / q - k
                out.append((k + f ** 5) * q)
            base = out
        elif style == "cones":
            self.vents = []
            for _ in range(7):
                cx, hgt, r = rnd.uniform(0, PERIOD), rnd.uniform(60, 130), rnd.uniform(60, 120)
                self.vents.append([cx, 0.0])
                for i in range(n):
                    d = abs(wrapdiff(i * 2 - cx))
                    if d < r:
                        k = 1 - d / r
                        bowl = max(0.0, 1 - d / (r * 0.12))
                        base[i] += hgt * k ** 1.4 - hgt * 0.22 * bowl
        lo = min(base)
        base = [v - lo + 8 for v in base]
        self.lava = bytearray(N)
        self.flat = bytearray(N)
        self.plat = bytearray(N)
        lava_level = None
        if style == "cones":
            lava_level = sorted(base)[int(n * 0.24)]
        h = []
        for i in range(N):
            u = i * RES / 2
            k = int(u)
            f = u - k
            a, b = base[k % n], base[(k + 1) % n]
            v = a + (b - a) * f
            if lava_level is not None and v < lava_level:
                v = lava_level
                self.lava[i] = 1
            h.append(v)
        self.lava_level = lava_level
        if self.sky:
            h = [3.0] * N
        self.pads = []
        for k, (dx, mult, kind) in enumerate(pads):
            wdt = PAD_W[mult]
            margin = 1.5 + (6.0 if kind in DECO else 0.0)
            i0, i1 = int((dx - wdt / 2 - margin) / RES), int((dx + wdt / 2 + margin) / RES)
            if self.sky:
                ph = rnd.uniform(70, 170)
                if k == 0:
                    ph = rnd.uniform(70, 110)
                extra = rnd.uniform(4, 22)
                for i in range(int(i0 - extra / RES), int(i1 + extra / RES)):
                    h[i % N] = ph
                    self.plat[i % N] = 1
                    self.flat[i % N] = 1
                self.pads.append(Pad(dx, mult, kind, ph))
                continue
            vals = [h[i % N] for i in range(i0, i1)]
            ph = sum(vals) / len(vals)
            if lava_level is not None:
                ph = max(ph, lava_level + 5)
            blend = int(10 / RES)
            for i in range(i0 - blend, i1 + blend):
                j = i % N
                if i0 <= i < i1:
                    h[j] = ph
                    self.flat[j] = 1
                    self.lava[j] = 0
                else:
                    t = smooth(1 - ((i0 - i) if i < i0 else (i - i1 + 1)) / blend)
                    h[j] += (ph - h[j]) * t
                    if t > 0.3:
                        self.lava[j] = 0
                        h[j] = max(h[j], (lava_level or -1e9) + 1.2)
            self.pads.append(Pad(dx, mult, kind, ph))
        if self.sky:                         # more platforms without pads, to land on roughly or to dodge
            for _ in range(7):
                cx, wd, ph = rnd.uniform(0, PERIOD), rnd.uniform(18, 50), rnd.uniform(50, 190)
                if any(abs(wrapdiff(cx - p.cx)) < wd / 2 + p.w + 40 for p in self.pads):
                    continue
                for i in range(int((cx - wd / 2) / RES), int((cx + wd / 2) / RES)):
                    if not self.plat[i % N]:
                        h[i % N] = ph
                        self.plat[i % N] = 1
                        self.flat[i % N] = 1
        else:                                # the fine grain: visible only close up or in a big window
            m1 = octave(rnd, N, int(PERIOD / 0.75), 0.32, True)
            m2 = octave(rnd, N, int(PERIOD / 0.25), 0.09, False)
            fine = 0.5 if style == "ridges" else 1.0
            for i in range(N):
                if not self.flat[i] and not self.lava[i]:
                    h[i] += (m1[i] + m2[i]) * fine
        self.h = h
        self.mean = sum(h[::16]) / len(h[::16])
        self.wave = [int((3.2 * math.sin(i * 0.021 + seed) + 2.0 * math.sin(i * 0.067 + 1.3) +
                          rnd.uniform(-0.4, 0.4)) / RES) + 40 for i in range(int(PERIOD))]
        far = octave(rnd, int(PERIOD), int(PERIOD / 400), 1.0)
        far2 = octave(rnd, int(PERIOD), int(PERIOD / 90), 0.35)
        far3 = octave(rnd, int(PERIOD), int(PERIOD / 20), 0.08, False)
        self.far = [abs(a) + b + c for a, b, c in zip(far, far2, far3)]
        if style == "cones":
            self.vents = [v for v in self.vents if all(abs(wrapdiff(v[0] - p.cx)) > 70 for p in self.pads)]
            for v in self.vents:
                v[1] = self.height(v[0])
        else:
            self.vents = []
        self.build_strata(w, seed)
        self._hazed = {}

    def build_strata(self, w, seed):
        """Rock colour by depth (one entry per quarter metre): bands, grain and darkening with depth."""
        pal = w["strata"]
        out = []
        rnd = random.Random(seed + 5)
        bands, depth = [], 0.0
        while depth < 520:
            th = rnd.uniform(1.5, 6.0)
            bands.append((depth + th, pal[rnd.randrange(len(pal))]))
            depth += th
        j = 0
        for k in range(int(520 / RES)):
            d = k * RES
            while bands[j][0] < d:
                j += 1
            c = bands[j][1]
            if bands[j][0] - d < 0.5:        # a dark seam at the foot of every band
                c = shade(c, 0.8)
            c = shade(c, (1 - min(0.5, d / 260)) * (0.93 + 0.14 * hsh(k, 11)))
            out.append(c)
        self.strata = out

    def strata_for(self, hz, haze):
        key = round(hz, 2)
        s = self._hazed.get(key)
        if s is None:
            s = self.strata if hz <= 0 else [mix(c, haze, hz) for c in self.strata]
            if len(self._hazed) > 8:
                self._hazed.clear()
            self._hazed[key] = s
        return s

    def height(self, x):
        u = (x % PERIOD) / RES
        i = int(u)
        f = u - i
        h = self.h
        i %= N
        return h[i] + (h[(i + 1) % N] - h[i]) * f

    def idx(self, x):
        return int((x % PERIOD) / RES) % N

    def kind_at(self, x):
        i = self.idx(x)
        if self.lava[i]:
            return "lava"
        if self.sky and not self.plat[i]:
            return "cloud"
        return "rock"

    def pad_under(self, x0, x1):
        for p in self.pads:
            if p.holds(x0, x1):
                return p
        return None

    def max_height(self, xa, xb, margin=14.0):
        d = wrapdiff(xb - xa)
        sgn = 1 if d >= 0 else -1
        a = xa - sgn * margin
        span = abs(d) + 2 * margin
        n = int(span / 3) + 2
        best = -1e9
        for k in range(n):
            best = max(best, self.height(a + sgn * span * k / (n - 1)))
        return best


# =============================================================================================
# The craft and the game
# =============================================================================================
class Craft:
    def __init__(self, x, y, fuel, cap):
        self.x, self.y = x, y
        self.vx = self.vy = 0.0
        self.a = self.ta = 0.0
        self.throttle = 0.0
        self.boosting = False
        self.thr = 0.0                       # what the engine actually gives this step
        self.fuel, self.cap = fuel, cap
        self.load = 0.0                      # kg of cargo or crew aboard
        self.cargo = False
        self.crew = 0
        self.state = "fly"                   # fly, landed, crashed
        self.rcs = 0.0

    @property
    def mass(self):
        return DRY + self.fuel + self.load

    def point(self, lx, ly):
        ca, sa = math.cos(self.a), math.sin(self.a)
        return self.x + lx * ca + ly * sa, self.y - lx * sa + ly * ca


class Game:
    def __init__(self, mission=None, free=False, diff="normal", seed=None, demo=False, pilot=False):
        self.mi = mission
        self.free = free
        self.diff = diff
        self.D = DIFF[diff]
        self.demo = demo
        self.rnd = random.Random(seed)
        self.t = 0.0
        self.acc = 0.0
        self.paused = self.help = False
        self.score = 0
        self.craft_left = 3
        self.landings = 0
        self.descent = 0
        self.particles = []
        self.debris = []
        self.pops = []
        self.events = []
        self.engine_t = self.alarm_t = self.fuel_t = 0.0
        self.state, self.state_t = "fly", 0.0
        self.reason = ""
        self.on_pad = None
        self.work = 0.0
        self.touch_max = 0.0
        self.touches = 0
        self.stars = None
        self.result_lines = []
        self.pilot = Autopilot(self) if pilot else None
        self.cap = FUEL_MAX * self.D["fuel"]
        if free:
            self.objs = []
            self.obj_i = 0
            self.new_descent(self.cap, first=True)
        else:
            self.load_mission()

    # --- setting up ----------------------------------------------------------------------------
    def set_world(self, wi):
        self.wi = wi
        self.W = WORLDS[wi]
        self.g = self.W["g"] * self.D["g"]
        self.wseed = self.rnd.uniform(0, 100)
        self.storm = 0.0

    def place(self, alt, vx):
        T = self.T
        x = 0.0
        y = max(T.height(x) + alt, T.max_height(-40, 40) + 60)
        self.craft = Craft(x, y, self.craft.fuel if hasattr(self, "craft") else 0, self.cap)
        self.craft.vx = vx
        self.cam_x, self.cam_y, self.view_w = x, y - 40, VIEW_FAR
        self.snap = True

    def load_mission(self):
        m = MISSIONS[self.mi]
        self.set_world(m.world)
        self.T = Terrain(m.world, self.mi * 31 + 5, m.pads)
        self.objs = list(m.objs)
        self.obj_i = 0
        self.place(m.alt, m.vx)
        self.craft.fuel = min(self.cap, FUEL_MAX * m.fuel * self.D["fuel"])
        self.fuel_start = self.craft.fuel
        self.par = 50 + 35 * len(self.objs) + sum(abs(dx) for dx, _, _ in m.pads[:2]) / 7
        self.fuel_ref = self.cap if any(o[0] == "fuel" for o in self.objs) else self.fuel_start

    def new_descent(self, fuel, first=False):
        if not first:
            self.descent += 1
        self.set_world((self.descent // 2) % len(WORLDS))
        rnd = self.rnd
        xs = []
        while len(xs) < 6:
            x = rnd.uniform(-900, 900)
            if all(abs(x - o) > 110 for o in xs) and abs(x) > 60:
                xs.append(x)
        pads = [(x, rnd.choice((1, 1, 2, 2, 3, 3, 4, 5)), "pad") for x in xs]
        self.T = Terrain(self.wi, rnd.randrange(1 << 30), pads)
        self.place(rnd.uniform(170, 240), rnd.uniform(-7, 7))
        self.craft.fuel = fuel
        self.state, self.state_t = "fly", 0.0
        self.on_pad = None
        self.particles, self.debris = [], []
        if self.pilot:
            self.pilot.pad = None

    def objective(self):
        return self.objs[self.obj_i] if self.obj_i < len(self.objs) else None

    def target_pad(self):
        ob = self.objective()
        return self.T.pads[ob[1]] if ob else None

    def sfx(self, name, vol=1.0, gap=0.04):
        self.events.append(name)
        if not self.demo:
            SND.play(name, vol=vol, gap=gap)

    def pop(self, text, col, secs=1.6):
        self.pops.append([text, col, self.t + secs])

    # --- the environment -----------------------------------------------------------------------
    def wind_at(self, x, y):
        w = self.W
        base = w["wind"] * (0.75 + 0.25 * math.sin(self.t * 0.11 + self.wseed))
        gust = w["gust"] * (math.sin(self.t * 0.9 + x * 0.004) * 0.6 + math.sin(self.t * 2.3 + 1.7 + self.wseed) * 0.4)
        return base + gust * (1 + 2 * self.storm)

    def plume(self, x, y):
        """Upward push (m/s^2) of the ash plumes at (x, y), and a sideways shove."""
        up = side = 0.0
        for k, (vx, vh) in enumerate(self.T.vents):
            dx = wrapdiff(x - vx)
            if abs(dx) < 16:
                s = 0.55 + 0.45 * math.sin(self.t * 0.4 + k * 2.1)
                fall = max(0.0, 1 - (y - vh) / 380)
                k2 = 1 - (dx / 16) ** 2
                up += 3.0 * k2 * s * fall
                side += math.sin(self.t * 3.1 + k) * 1.2 * k2 * fall
        return up, side

    # --- one frame -----------------------------------------------------------------------------
    def update(self, dt):
        if self.paused:
            return
        self.acc += dt
        n = 0
        while self.acc >= STEP and n < 12:
            self.acc -= STEP
            self.step(STEP)
            n += 1
        if n == 12:
            self.acc = 0.0
        self.particles_step(dt)
        self.camera(dt)
        self.pops = [p for p in self.pops if p[2] > self.t]

    def step(self, h):
        self.t += h
        self.state_t += h
        if self.W["storm"]:
            self.storm = self.W["storm"] * max(0.0, math.sin(self.t * 0.05 + self.wseed)) ** 2
        c = self.craft
        if self.state == "crash":
            self.debris_step(h)
            if self.state_t > 2.8:
                if self.free:
                    self.craft_left -= 1
                    if self.craft_left <= 0 or c.fuel <= 1:
                        self.finish("over", "no craft left" if self.craft_left <= 0 else "the tank is empty")
                    else:
                        self.new_descent(c.fuel)
                else:
                    self.finish("failed", self.reason)
            return
        if self.state == "next":
            if self.state_t > 2.4:
                self.new_descent(c.fuel)
            return
        if self.state in ("done", "failed", "over"):
            return
        if self.pilot:
            self.pilot.control(h)
        self.fly(h)
        if c.state == "landed":
            self.on_ground(h)

    def fly(self, h):
        c = self.craft
        c.ta = clamp(c.ta, -TILT_MAX, TILT_MAX)
        if c.state == "landed":
            c.a = 0.0
        else:
            da = clamp(c.ta - c.a, -ROT_RCS * h, ROT_RCS * h)
            c.a += da
            c.rcs = max(c.rcs - h * 4, 1.0 if abs(da) > 1e-4 else 0.0)
        thr = 1.0 if c.boosting else clamp(c.throttle, 0.0, 1.0)
        if c.fuel <= 0:
            thr = 0.0
        c.thr = thr
        c.fuel = max(0.0, c.fuel - BURN * thr * h)
        acc = THRUST * thr / c.mass
        ax, ay = acc * math.sin(c.a), acc * math.cos(c.a) - self.g
        w = self.W
        if w["drag"]:
            rvx, rvy = c.vx - self.wind_at(c.x, c.y), c.vy
            sp = math.hypot(rvx, rvy)
            ax -= w["drag"] * rvx * sp
            ay -= w["drag"] * rvy * sp
        if self.T.vents:
            up, side = self.plume(c.x, c.y)
            ay += up
            ax += side
        if c.state == "landed":
            if ay > 0.05 * self.g and thr > 0:
                c.state = "fly"
                self.on_pad = None
                self.work = 0.0
            else:
                c.vx = c.vy = 0.0
                return
        c.vx += ax * h
        c.vy += ay * h
        c.x += c.vx * h
        c.y += c.vy * h
        if c.y - self.T.height(c.x) > 2600:
            self.crash("drifted off into space", quiet=True)
            return
        self.contact()

    def contact(self):
        c = self.craft
        T = self.T
        for lx, ly in HULL:
            x, y = c.point(lx, ly)
            if y <= T.height(x) - (0.3 if c.vy > 0 else 0.0):
                k = T.kind_at(x)
                self.crash("into the lava" if k == "lava" else "lost in the cloud deck" if k == "cloud" else
                           "hit the ground hull first")
                return
        feet = [c.point(lx, ly) for lx, ly in FEET]
        hits = [y - T.height(x) for x, y in feet]
        if min(hits) > 0 or c.vy > 0:
            return
        kinds = [T.kind_at(x) for x, _ in feet]
        if "lava" in kinds:
            self.crash("into the lava")
            return
        if "cloud" in kinds:
            self.crash("lost in the cloud deck")
            return
        D = self.D
        down, side, tilt = -c.vy, abs(c.vx), abs(math.degrees(c.a))
        if down > D["vy"]:
            self.crash("came down too hard (%.1f m/s)" % down)
            return
        if side > D["vx"]:
            self.crash("too fast sideways (%.1f m/s)" % side)
            return
        if tilt > D["ang"]:
            self.crash("not upright (%d degrees)" % tilt)
            return
        pad = T.pad_under(feet[0][0], feet[1][0])
        if pad is None:
            gl, gr = T.height(feet[0][0]), T.height(feet[1][0])
            if abs(gl - gr) > 0.9:
                self.crash("tipped over on rough ground")
                return
            ground = max(gl, gr)
        else:
            ground = pad.h
        c.state = "landed"
        c.y = ground + FOOT_Y
        c.vx = c.vy = 0.0
        c.a = 0.0
        c.ta = 0.0
        c.throttle = 0.0
        c.boosting = False
        self.on_pad = pad
        self.work = 0.0
        self.touch_max = max(self.touch_max, down)
        self.touches += 1
        self.last_touch = down
        self.sfx("touch", 0.5 + min(0.5, down / 3))
        for _ in range(30):
            self.dust(c.x + self.rnd.uniform(-3, 3), ground, 0.6 + down)
        if pad is None:
            self.pop("ROUGH", (230, 200, 140), 1.2)
        elif self.free:
            self.score_landing(pad, down)
        else:
            self.sfx("landed", 0.7)

    def on_ground(self, h):
        c = self.craft
        ob = self.objective()
        p = self.on_pad
        if ob and p is not None and self.T.pads[ob[1]] is p:
            act = ob[0]
            self.work += h
            if act == "fuel":
                before = c.fuel
                c.fuel = min(c.cap, c.fuel + c.cap * 0.3 * h)
                if int(before / 25) != int(c.fuel / 25):
                    self.sfx("tick", 0.6)
                if c.fuel >= c.cap - 0.01:
                    self.objective_done(act, p)
            elif act == "home" and not c.crew:
                pass
            elif act == "unload" and not c.cargo:
                pass
            elif self.work >= WORK[act]:
                self.objective_done(act, p)
        if c.fuel <= 0 and self.state == "fly" and not (ob and ob[0] == "fuel" and p is not None and
                                                        self.T.pads[ob[1]] is p):
            if self.state_t > 0 and self.work > 2.5:
                if self.free:
                    self.finish("over", "stranded with an empty tank")
                else:
                    self.finish("failed", "stranded with an empty tank")

    def objective_done(self, act, p):
        c = self.craft
        if act == "load":
            c.cargo, c.load, p.cargo = True, c.load + CARGO_KG, False
            self.pop("LOADED", (255, 210, 120))
            self.sfx("load")
        elif act == "unload":
            c.cargo, c.load = False, max(0.0, c.load - CARGO_KG)
            self.pop("DELIVERED", (140, 255, 170))
            self.sfx("load")
        elif act == "board":
            c.crew, c.load, p.crew = 3, c.load + CREW_KG, 0
            self.pop("ABOARD", (255, 210, 120))
            self.sfx("load")
        elif act == "home":
            c.crew, c.load = 0, max(0.0, c.load - CREW_KG)
            self.pop("HOME SAFE", (140, 255, 170))
        elif act == "fuel":
            self.pop("FUELLED", (140, 210, 255))
        self.obj_i += 1
        self.work = 0.0
        if self.obj_i >= len(self.objs):
            self.complete()
        else:
            self.sfx("objective")

    def complete(self):
        c = self.craft
        fuel_ok = c.fuel >= 0.2 * self.fuel_ref
        soft_ok = self.touch_max < SOFT
        time_ok = self.t <= self.par
        self.stars = (fuel_ok, soft_ok, time_ok)
        self.result_lines = ["fuel left %3d%%   %s" % (100 * c.fuel / max(1, self.fuel_ref), "*" if fuel_ok else "-"),
                             "hardest touchdown %.1f m/s   %s" % (self.touch_max, "*" if soft_ok else "-"),
                             "time %d:%02d (par %d:%02d)   %s" % (self.t // 60, self.t % 60, self.par // 60,
                                                                  self.par % 60, "*" if time_ok else "-")]
        self.finish("done", "")
        self.sfx("done")

    def score_landing(self, pad, down):
        soft = clamp(1 - down / self.D["vy"], 0.0, 1.0)
        pts = int(pad.mult * (60 + 90 * soft))
        self.score += pts
        self.landings += 1
        bonus = 20 * pad.mult
        self.craft.fuel = min(self.cap, self.craft.fuel + bonus)
        self.pop("%d" % pts, (255, 220, 120), 2.2)
        self.sfx("landed", 0.8)
        self.state, self.state_t = "next", 0.0

    def crash(self, reason, quiet=False):
        c = self.craft
        c.state = "crashed"
        self.reason = reason
        self.state, self.state_t = "crash", 0.0
        self.sfx("crash")
        if quiet:
            return
        rnd = self.rnd
        for poly, col in PARTS:
            cx = sum(p[0] for p in poly) / len(poly)
            cy = sum(p[1] for p in poly) / len(poly)
            wx, wy = c.point(cx, cy)
            local = [(px - cx, py - cy) for px, py in poly]
            self.debris.append(dict(x=wx, y=wy + 0.3, vx=c.vx * 0.4 + rnd.uniform(-7, 7), vy=abs(c.vy) * 0.25 +
                                    rnd.uniform(2, 9), a=c.a, va=rnd.uniform(-7, 7), poly=local, col=col))
        for _ in range(90):
            a = rnd.uniform(0, TAU)
            sp = rnd.uniform(3, 18)
            self.particles.append([c.x, c.y, math.cos(a) * sp, abs(math.sin(a)) * sp + 2, rnd.uniform(0.4, 1.4), 0.0,
                                   "spark"])
        for _ in range(60):
            self.dust(c.x + rnd.uniform(-4, 4), self.T.height(c.x), 4.0)
        self.flash = 1.0

    def finish(self, state, reason):
        self.state, self.state_t = state, 0.0
        if reason:
            self.reason = reason
        if state in ("failed", "over"):
            self.sfx("fail")

    # --- particles: dust, sparks, ash, snow, storm streaks ------------------------------------
    def dust(self, x, y, power):
        r = self.rnd
        side = 1 if r.random() < 0.5 else -1
        self.particles.append([x, y + 0.2, side * r.uniform(2, 6 + 6 * power), r.uniform(0.4, 1.5 + power),
                               r.uniform(0.8, 1.8), 0.0, "dust"])

    def particles_step(self, dt):
        c = self.craft
        T = self.T
        r = self.rnd
        P = self.particles
        if self.state == "fly" and c.state == "fly" and c.thr > 0.05:     # exhaust kicks up the ground
            ex, ey = c.point(0, -1.9)
            dx, dy = -math.sin(c.a), -math.cos(c.a)
            if dy < -0.2:
                dist = (ey - T.height(ex)) / -dy
                if 0 < dist < 22:
                    gx = ex + dx * dist
                    n = c.thr * (1 - dist / 22) * 140 * dt
                    n = int(n) + (1 if r.random() < n - int(n) else 0)
                    for _ in range(n):
                        self.dust(gx + r.uniform(-1, 1), T.height(gx), c.thr * (1 - dist / 22) * 2)
        style = self.W["style"]
        if T.vents:
            for k, (vx, vh) in enumerate(T.vents):
                if abs(wrapdiff(vx - self.cam_x)) < 260 and r.random() < dt * 30:
                    P.append([vx + r.uniform(-5, 5), vh, r.uniform(-1, 1), r.uniform(8, 16), r.uniform(3, 6), 0.0, "ash"])
        if style == "ridges" and r.random() < dt * 40:
            P.append([self.cam_x + r.uniform(-200, 200), self.cam_y + r.uniform(60, 120), 0.0, -r.uniform(1, 2.5),
                      r.uniform(5, 9), 0.0, "snow"])
        if self.storm > 0.05 and r.random() < dt * 120 * self.storm:
            P.append([self.cam_x + r.uniform(-220, 220), self.cam_y + r.uniform(-90, 90), 0.0, 0.0,
                      r.uniform(1, 2.2), 0.0, "streak"])
        keep = []
        g = self.g
        for p in P:
            p[5] += dt
            if p[5] >= p[4]:
                continue
            kind = p[6]
            if kind == "dust":
                p[3] -= g * dt
                if self.W["drag"]:
                    p[2] *= 1 - 1.5 * dt
                    p[3] *= 1 - 0.5 * dt
                if p[1] < T.height(p[0]):
                    if p[3] < 0:
                        p[3] *= -0.2
                        p[2] *= 0.5
                    p[1] = T.height(p[0])
            elif kind == "spark":
                p[3] -= g * dt
            elif kind == "ash":
                p[2] += math.sin(self.t + p[1] * 0.05) * dt * 2
                p[3] *= 1 - 0.15 * dt
            elif kind in ("snow", "streak"):
                p[2] += (self.wind_at(p[0], p[1]) * (3 if kind == "streak" else 1) - p[2]) * dt * 2
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            keep.append(p)
        self.particles = keep[-700:]

    def debris_step(self, h):
        T = self.T
        for d in self.debris:
            d["vy"] -= self.g * h
            d["x"] += d["vx"] * h
            d["y"] += d["vy"] * h
            d["a"] += d["va"] * h
            gh = T.height(d["x"])
            if d["y"] < gh + 0.2:
                if T.kind_at(d["x"]) == "cloud":
                    d["vy"] = -1.0
                    continue
                d["y"] = gh + 0.2
                if d["vy"] < 0:
                    d["vy"] *= -0.3
                d["vx"] *= 0.6
                d["va"] *= 0.5

    # --- the camera ----------------------------------------------------------------------------
    def camera(self, dt):
        c = self.craft
        if self.state == "crash" and self.debris:
            x, y = self.debris[0]["x"], self.debris[0]["y"]
        else:
            x, y = c.x, c.y
        ground = self.T.height(x)
        if self.T.sky:
            ground = max(ground, self.T.max_height(x - 40, x + 40, 0))
        agl = y - FOOT_Y - ground
        f = smooth((125 - agl) / 100)
        tw = VIEW_FAR + (VIEW_NEAR - VIEW_FAR) * f
        k = 1.0 if getattr(self, "snap", False) else 1 - math.exp(-dt * 1.6)
        self.view_w += (tw - self.view_w) * k
        vh = self.view_w * ASPECT
        bottom = ground - 0.16 * vh
        cy = bottom + vh / 2
        if y > cy + 0.28 * vh:
            cy = y - 0.28 * vh
        cx = x + clamp(c.vx, -25, 25) * 1.5
        k2 = 1.0 if getattr(self, "snap", False) else 1 - math.exp(-dt * 2.5)
        self.cam_x += wrapdiff(cx - self.cam_x) * k2
        self.cam_y += (cy - self.cam_y) * k2
        self.snap = False

    def agl(self):
        c = self.craft
        return c.y - FOOT_Y - self.T.height(c.x)

    def sounds(self, dt):
        """The engine as short pulses, the alarms now and then (called by the play loop)."""
        c = self.craft
        if self.demo or self.paused:
            return
        self.engine_t -= dt
        self.alarm_t -= dt
        self.fuel_t -= dt
        if self.state != "fly" or c.state != "fly":
            return
        if c.thr > 0.05 and self.engine_t <= 0:
            SND.play("engine" if c.thr > 0.4 else "engine_lo", vol=0.35 + 0.65 * c.thr, gap=0.2)
            self.engine_t = 0.25
        if 0 < c.fuel < 0.12 * c.cap and self.fuel_t <= 0:
            SND.play("fuel_low")
            self.fuel_t = 1.6
        if self.agl() < 25 and -c.vy > self.D["vy"] * 1.4 and self.alarm_t <= 0:
            SND.play("alarm")
            self.alarm_t = 0.9


# the craft's parts (local metres, y up): for the debris
PARTS = [
    ([(-2.0, -1.0), (2.0, -1.0), (2.1, 0.8), (-2.1, 0.8)], (210, 168, 70)),
    ([(-1.6, 0.8), (1.6, 0.8), (1.9, 1.8), (1.2, 3.0), (-1.2, 3.0), (-1.9, 1.8)], (206, 210, 220)),
    ([(-0.7, -1.0), (0.7, -1.0), (1.0, -1.9), (-1.0, -1.9)], (80, 80, 90)),
    ([(-1.8, -0.6), (-2.9, -2.4), (-2.6, -2.4), (-1.6, -0.7)], (150, 150, 160)),
    ([(1.8, -0.6), (2.9, -2.4), (2.6, -2.4), (1.6, -0.7)], (150, 150, 160)),
]


# =============================================================================================
# The autopilot: picks a pad, holds a safe height on the way, brakes over the pad and lets itself down
# =============================================================================================
class Autopilot:
    def __init__(self, g):
        self.g = g
        self.pad = None
        self.clear_t = -1.0
        self.clear = 0.0
        self.key = None
        self.descending = False

    def choose(self):
        g = self.g
        c = g.craft
        best, bv = None, -1
        for p in g.T.pads:
            d = abs(wrapdiff(p.cx - c.x))
            v = p.mult / (1 + d / 350)
            if v > bv:
                best, bv = p, v
        return best

    def control(self, h):
        g = self.g
        c = g.craft
        if g.free:
            if self.pad is None:
                self.pad = self.choose()
            p = self.pad
        else:
            p = g.target_pad()
        if p is None:
            c.throttle = 0.0
            return
        if c.state == "landed" and g.on_pad is p:
            c.throttle, c.ta = 0.0, 0.0
            return
        T = g.T
        mass = c.mass
        amax = THRUST / mass
        grav = g.g
        dx = wrapdiff(p.cx - c.x)
        dist = abs(dx)
        hh = c.y - FOOT_Y - p.h
        if g.t >= self.clear_t or self.key is not p:
            self.clear = T.max_height(c.x, p.cx) - p.h
            self.clear_t = g.t + 0.25
            self.key = p
        obstacle = self.clear
        net = max(0.4, amax * 0.75 - grav)
        ah = clamp(0.4 * grav, 0.45, 1.3)
        if dist > 30:
            alt = max(obstacle + 35, 30)
            vy_des = clamp((alt - hh) * 0.5, -9, 7)
            if alt - hh > 6:
                vy_des = max(vy_des, 2.0)
            low = hh < obstacle + 14
            vmax = 4.0 if low else 26.0
            vx_des = math.copysign(min(vmax, math.sqrt(2 * ah * max(0.0, dist - 8)) + 1.0), dx)
        else:
            ah_low = clamp(grav * 0.12, 0.12, 0.5)
            vx_des = math.copysign(min(math.sqrt(2 * ah_low * dist) * 0.8, dist * 0.3), dx)
            over = dist < 1.2 and abs(c.vx) < 0.35 or self.descending and dist < 2.2 and abs(c.vx) < 0.7
            self.descending = over
            if over:
                vy_des = -min(9.0, 0.5 + 0.3 * max(0.0, hh), math.sqrt(2 * 0.4 * net * max(0.0, hh)) + 0.5)
            else:
                hold = max(obstacle + 6, 9.0)
                vy_des = clamp((hold - hh) * 0.6, -min(9.0, math.sqrt(2 * 0.45 * net * max(0.0, hh - hold)) + 0.5), 4.0)
        if c.state == "landed":
            vy_des = 3.0
        w = g.W
        rvx = c.vx - (g.wind_at(c.x, c.y) if w["drag"] else 0.0)
        sp = math.hypot(rvx, c.vy)
        ax = 1.1 * (vx_des - c.vx) + w["drag"] * rvx * sp
        ay = grav + 1.6 * (vy_des - c.vy) + w["drag"] * c.vy * sp
        if T.vents:
            up, side = g.plume(c.x, c.y)
            ay -= up
            ax -= side
        lim = math.radians(50 if hh > 40 else 28 if hh > 7 else 10 if hh > 2.5 else 5)
        ang = clamp(math.atan2(ax, max(ay, grav * 0.5)), -lim, lim)
        c.ta = ang
        c.boosting = False
        thr = ay / (amax * max(0.3, math.cos(c.a)))
        c.throttle = clamp(thr, 0.0, 1.0)


# =============================================================================================
# Drawing
# =============================================================================================
_BG = {}


def background(W, H, wi, hq):
    """Sky, stars and the big body in the sky, cached per size (the world's sky never moves)."""
    key = (W, H, wi, hq)
    bg = _BG.get(key)
    if bg is not None:
        return bg
    if len(_BG) > 30:
        _BG.clear()
    w = WORLDS[wi]
    top, bot = w["sky"]
    rows = [[mix(top, bot, (y / max(1, H - 1)) ** 1.5)] * W for y in range(H)]
    rows = [list(r) for r in rows]
    rnd = random.Random(wi * 977 + W * 7 + H)
    if w["stars"]:
        for _ in range(int(W * H * 0.014 * w["stars"])):
            x, y = rnd.randrange(W), rnd.randrange(max(1, int(H * 0.8)))
            b = rnd.random() ** 2.4 * w["stars"] * (1 - y / H)
            rows[y][x] = mix(rows[y][x], (230, 236, 255), b)
    kind, fx, fy, fr, c1, c2 = w["body"]
    cx, cy, R = fx * W, fy * H, fr * W
    if kind == "sun":
        G = R * 6
        for y in range(max(0, int(cy - G)), min(H, int(cy + G) + 1)):
            row = rows[y]
            for x in range(max(0, int(cx - G)), min(W, int(cx + G) + 1)):
                d = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
                if d < R:
                    row[x] = mix(c2, c1, (d / R) ** 3)
                elif d < G:
                    row[x] = mix(row[x], c1, 0.5 * (1 - (d - R) / (G - R)) ** 2.5)
    else:
        lx, ly = -0.6, -0.45
        for y in range(max(0, int(cy - R * 2.3)), min(H, int(cy + R * 2.3) + 1)):
            row = rows[y]
            for x in range(max(0, int(cx - R * 2.3)), min(W, int(cx + R * 2.3) + 1)):
                u, v = (x + 0.5 - cx) / R, (y + 0.5 - cy) / R
                d2 = u * u + v * v
                if d2 < 1:
                    z = math.sqrt(1 - d2)
                    lum = clamp(u * lx + v * ly + z * 0.55, 0.0, 1.0) ** 0.8
                    band = 0.5 + 0.5 * math.sin(v * 13 + math.sin(u * 3 + v * 6) * 1.4)
                    col = mix(c1, c2, band * 0.6)
                    row[x] = mix(row[x], shade(col, 0.08 + 0.95 * lum), 0.97)
                elif kind == "ringed":
                    ru, rv = u * 0.95 + v * 0.3, (v * 0.95 - u * 0.3) * 4.0
                    rr = ru * ru + rv * rv
                    if 1.6 < rr < 4.6 and not (rv < 0 and d2 < 1):
                        k = 0.35 + 0.3 * math.sin(rr * 9)
                        row[x] = mix(row[x], c2, k * 0.7)
                elif d2 < 1.25:
                    row[x] = mix(row[x], c1, 0.18 * (1.25 - d2) / 0.25)
    if w["style"] == "ridges":                # an aurora over the ice
        for x in range(W):
            yc = H * (0.18 + 0.06 * math.sin(x * 9.0 / W + 1.2) + 0.03 * math.sin(x * 31.0 / W))
            ln = H * 0.16
            for y in range(max(0, int(yc - ln)), min(H, int(yc + 2))):
                k = (1 - (yc - y) / ln) * (0.35 + 0.25 * math.sin(x * 47.0 / W + y * 0.2))
                rows[y][x] = mix(rows[y][x], (110, 255, 190), clamp(k, 0, 1) * 0.45)
    if hq:
        hz = hq * 0.14
        hc = w["haze"]
        rows = [[mix(c, hc, hz) for c in r] for r in rows]
    _BG[key] = rows
    return rows


class View:
    def __init__(self, g, W, H):
        self.s = W / g.view_w
        self.top = g.cam_y + (H / 2) / self.s
        self.cx = g.cam_x
        self.W, self.H = W, H

    def sx(self, x):
        return self.W / 2 + wrapdiff(x - self.cx) * self.s

    def sy(self, y):
        return (self.top - y) * self.s


def draw_ground(cv, g, v):
    T, w = g.T, g.W
    W, H, s, top = cv.W, cv.H, v.s, v.top
    px = cv.px
    hq = int(g.storm * 4 + 0.5) if w["storm"] else 0
    hz = hq * 0.14
    haze = w["haze"]
    strata = T.strata_for(hz, haze)
    S = len(strata)
    inv = 1.0 / (s * RES)
    LD = 2 * H + 8
    didx = [min(S - 90, int(d * inv)) for d in range(LD)]
    rim = max(1, int(0.4 * s + 0.5))
    sunx, suny = w["sun"]
    surf = w["surface"]
    boulder = w["boulder"]
    far_c = mix(w["far"], haze, hz)
    far_lit = mix(far_c, w["sky"][1], 0.35)
    heights, lava, flat, plat = T.h, T.lava, T.flat, T.plat
    left = v.cx - (W / 2) / s
    far_s = s * 0.5
    far_base = (top - T.height(v.cx)) * s * 0.5 + H * 0.42
    far_amp = H * 0.13
    far_dark = shade(far_c, 0.55)
    far_grad = [mix(mix(far_c, w["sky"][1], 0.3), far_dark, min(1.0, d / (H * 0.45)) ** 0.8) for d in range(2 * H + 4)]
    detail_b, detail_p = s > 1.05, s > 1.6
    t = g.t
    ys_list = [H] * W
    cloud = None
    for col in range(W):
        wx = left + (col + 0.5) / s
        u = (wx % PERIOD) / RES
        i = int(u) % N
        f = u - int(u)
        hgt = heights[i] + (heights[(i + 1) % N] - heights[i]) * f
        ys = (top - hgt) * s
        y0 = int(ys)
        ys_list[col] = ys
        # the far range behind, with parallax
        fx = (v.cx * 0.5 + (col + 0.5 - W / 2) / far_s) % PERIOD
        yf = int(far_base - T.far[int(fx) % int(PERIOD)] * far_amp)
        yl = H if T.sky else min(y0, H)
        if yf < yl:
            yy = max(0, yf)
            if yy < H:
                px[yy][col] = far_lit
            for y in range(yy + 1, yl):
                px[y][col] = far_grad[y - yf]
        if y0 >= H:
            continue
        if T.sky:
            if cloud is None:
                cloud = cloud_list(w, s, H, hz)
            sky_column(px, col, wx, i, ys, plat[i], top, s, H, t, cloud, haze, hz)
            continue
        if lava[i]:
            lava_column(px, col, wx, y0, s, H, t)
            continue
        hl, hr = T.height(wx - 0.6), T.height(wx + 0.6)
        slope = (hr - hl) / 1.2
        nl = 1 / math.sqrt(1 + slope * slope)
        L = clamp(0.55 + 0.75 * ((-slope) * sunx + suny) * nl, 0.3, 1.35)
        sc = shade(surf, L * (0.94 + 0.12 * hsh(int(wx * 3), 2)))
        if hz:
            sc = mix(sc, haze, hz)
        off = T.wave[int(wx % PERIOD) % int(PERIOD)]
        ya = max(0, y0)
        yr = min(H, y0 + rim)
        for y in range(ya, yr):
            px[y][col] = sc
        yb = max(ya, yr)
        base = -y0
        if base > LD - H - 2:
            base = LD - H - 2
            y0e = -base
        else:
            y0e = y0
        if L < 0.72:
            sh = min(H, yb + int(1.4 * s) + 1)
            for y in range(yb, sh):
                px[y][col] = shade(strata[didx[y - y0e] + off], 0.78)
            yb = sh
        for y in range(yb, H):
            px[y][col] = strata[didx[y - y0e] + off]
        if not flat[i]:
            cell = int(wx / 0.8)
            if detail_b and hsh(cell, 3) < 0.16:
                bh = (0.25 + 0.95 * hsh(cell, 4)) * math.sin(math.pi * (wx / 0.8 - cell)) * s
                if bh >= 0.6:
                    lit = shade(boulder, 1.15 if (wx / 0.8 - cell) < 0.5 else 0.8)
                    if hz:
                        lit = mix(lit, haze, hz)
                    for y in range(max(0, int(ys - bh)), min(H, y0 + 1)):
                        px[y][col] = lit
            if detail_p and hsh(cell, 5) < 0.3:
                py = y0 + int((0.8 + hsh(cell, 6) * 14) * s)
                if 0 <= py < H:
                    px[py][col] = shade(px[py][col], 0.65 if hsh(cell, 7) < 0.5 else 1.25)
    return ys_list


def cloud_list(w, s, H, hz):
    top, deep = (246, 240, 250), (120, 96, 150)
    out = []
    for d in range(2 * H + 4):
        m = d / s
        c = mix(top, deep, min(1.0, (m / 40) ** 0.6))
        out.append(mix(c, w["haze"], hz) if hz else c)
    return out


def sky_column(px, col, wx, i, ys, on_plat, top, s, H, t, cloud, haze, hz):
    ch = 1.5 + 2.2 * math.sin(wx * 0.045 + t * 0.25) + 1.3 * math.sin(wx * 0.13 - t * 0.4) + 0.4 * math.sin(wx * 0.9 + t)
    yc = int((top - ch) * s)
    if on_plat:
        y0 = int(ys)
        th = max(2, int(4.5 * s))
        for y in range(max(0, y0), min(H, y0 + th)):
            dm = (y - y0) / s
            if dm < 0.35:
                c = (226, 232, 242)
            elif dm < 0.8 and int(wx * 1.2) % 2:
                c = (232, 190, 70)
            else:
                c = (132, 138, 156) if int(dm * 2) % 2 else (112, 116, 134)
                if dm > 3.6:
                    c = (78, 80, 100)
            px[y][col] = mix(c, haze, hz) if hz else c
        if (wx % 9.0) < 0.5 or s > 2.5 and (wx % 9.0) < 0.8:
            for y in range(max(0, y0 + th), min(H, yc)):
                px[y][col] = (60, 58, 86)
    for y in range(max(0, yc), H):
        px[y][col] = cloud[y - yc] if y - yc < len(cloud) else cloud[-1]


def lava_column(px, col, wx, y0, s, H, t):
    glow = 0.5 + 0.3 * math.sin(t * 2.2 + wx * 0.35) + 0.2 * math.sin(t * 3.1 - wx * 1.3)
    hot = mix((255, 110, 30), (255, 220, 110), glow)
    for y in range(max(0, y0 - int(6 * s)), min(H, y0)):
        k = 1 - (y0 - y) / (6 * s)
        px[y][col] = mix(px[y][col], (255, 90, 30), 0.4 * k * k * (0.6 + 0.4 * glow))
    rim = max(1, int(0.5 * s))
    for y in range(max(0, y0), H):
        d = (y - y0)
        if d < rim:
            c = hot
        else:
            m = d / s
            c = mix((230, 70, 20), (50, 10, 8), min(1.0, m / 6))
            if s > 1.2 and hsh(int(wx * 1.5), int(m * 1.5)) < 0.18:
                c = mix(c, (255, 160, 60), 0.5)
        px[y][col] = c


def draw_pads(cv, g, v):
    T = g.T
    s = v.s
    target = g.target_pad() if not g.free else None
    for k, p in enumerate(T.pads):
        cx = v.sx(p.cx)
        half = p.w / 2 * s
        if cx + half + 8 * s < 0 or cx - half - 8 * s > cv.W:
            continue
        y = v.sy(p.h)
        x0, x1 = cx - half, cx + half
        if not T.sky:
            cv.rect(x0, y, x1 - x0, max(1, 0.9 * s), (120, 124, 138))
        cv.rect(x0, y, x1 - x0, max(1, 0.3 * s), (214, 218, 228))
        if s > 1.4:                            # deck markings
            n = int(p.w / 1.2)
            for j in range(n):
                if j % 2:
                    xx = x0 + j * 1.2 * s
                    cv.rect(xx, y, 1.2 * s, max(1, 0.25 * s), (240, 200, 80) if p is target else (170, 176, 190))
        blink = (g.t * 2 + k * 0.3) % 1 < 0.55
        lamp = (110, 255, 140) if p is target else (255, 210, 110) if g.free else (190, 196, 210)
        for xx in (x0, x1 - max(1, 0.3 * s)):
            cv.rect(xx, y - 1.0 * s, max(1, 0.3 * s), 1.0 * s, (150, 154, 168))
            cv.rect(xx, y - 1.2 * s, max(1, 0.35 * s), max(1, 0.35 * s), lamp if blink else shade(lamp, 0.4))
        draw_deco(cv, g, p, v, x0, x1, y)


def draw_deco(cv, g, p, v, x0, x1, y):
    s = v.s
    if p.kind == "depot":
        for j in range(2):
            tx = x1 + (1.2 + j * 2.0) * s
            tw, th = 1.6 * s, 3.2 * s
            for i in range(int(tw) + 1):
                k = i / max(1, tw)
                c = shade((200, 210, 230), 0.55 + 0.6 * math.sin(k * math.pi) ** 0.5 - 0.25 * k)
                cv.rect(tx + i, y - th, 1, th, c)
            cv.rect(tx, y - th * 0.55, tw + 1, max(1, 0.3 * s), (80, 160, 240))
        cv.rect(x1, y - 0.5 * s, 1.4 * s, max(1, 0.2 * s), (110, 110, 120))
    elif p.kind == "cargo" and p.cargo:
        for (cx_, cy_) in ((-4.2, 0), (-2.8, 0), (-3.5, 1.25)):
            bx, by = x0 + cx_ * s, y - (cy_ + 1.2) * s
            cv.rect(bx, by, 1.2 * s, 1.2 * s, (200, 140, 60))
            if s > 1.5:
                cv.frame(bx, by, 1.2 * s, 1.2 * s, (120, 80, 34))
                cv.line(bx, by, bx + 1.2 * s - 1, by + 1.2 * s - 1, (150, 100, 44))
    elif p.kind == "crew" and p.crew:
        prog = g.work / WORK["board"] if g.on_pad is p and g.objective() and g.objective()[0] == "board" else 0.0
        for j in range(p.crew):
            fx = x0 - (1.2 + j * 1.3) * s + prog * (2.5 + j * 1.3 + p.w / 2) * s
            wave_ = math.sin(g.t * 6 + j) > 0
            figure(cv, fx, y, s, wave_)
    elif p.kind == "base":
        r = 3.0 * s
        cxb = x1 + 4.2 * s
        for yy in range(int(-r), 1):
            hw = math.sqrt(max(0.0, r * r - yy * yy))
            c = shade((200, 206, 220), 0.7 + 0.4 * (-yy / r))
            cv.rect(cxb - hw, y + yy, 2 * hw, 1, c)
        cv.rect(cxb - 0.4 * s, y - 1.1 * s, 0.8 * s, 1.1 * s, (60, 70, 100))
        if (g.t % 1.2) < 0.6:
            cv.set(cxb, y - r - 1, (255, 90, 80))
    elif p.kind == "drop":
        cxm = (x0 + x1) / 2
        cv.rect(cxm - 1.5 * s, y, 3 * s, max(1, 0.3 * s), (255, 140, 60))


def figure(cv, x, y, s, wave_):
    h = 1.8 * s
    if h < 3:
        cv.set(x, y - 1, (255, 150, 60))
        cv.set(x, y - 2, (240, 240, 250))
        return
    cv.rect(x - 0.3 * s, y - h * 0.55, 0.6 * s, h * 0.35, (255, 150, 60))
    cv.rect(x - 0.3 * s, y - h * 0.2, 0.22 * s, h * 0.2, (200, 110, 50))
    cv.rect(x + 0.08 * s, y - h * 0.2, 0.22 * s, h * 0.2, (200, 110, 50))
    cv.rect(x - 0.28 * s, y - h, 0.56 * s, h * 0.38, (240, 240, 250))
    if s > 3:
        cv.rect(x - 0.12 * s, y - h * 0.86, 0.3 * s, h * 0.14, (90, 140, 220))
    ax = x + 0.35 * s
    cv.line(ax, y - h * 0.5, ax + 0.4 * s, y - h * (1.05 if wave_ else 0.75), (255, 170, 80))


def craft_point(c, sx, sy, s):
    ca, sa = math.cos(c.a), math.sin(c.a)

    def P(x, y):
        return sx + (x * ca + y * sa) * s, sy - (-x * sa + y * ca) * s
    return P


def draw_craft(cv, g, v):
    c = g.craft
    s = v.s
    sx, sy = v.sx(c.x), v.sy(c.y)
    sun = g.W["sun"]
    P = craft_point(c, sx, sy, s)
    if s * 6 < 5:                            # far away in a small window: a little sprite that still tilts
        for lx, ly, col in ((0, 2.2, (236, 238, 246)), (-0.9, 1.4, (214, 218, 228)), (0.9, 1.4, (190, 194, 206)),
                            (-1.2, 0.0, (214, 170, 66)), (0, 0.0, (214, 170, 66)), (1.2, 0.0, (176, 140, 56)),
                            (-2.6, -2.2, (190, 192, 202)), (2.6, -2.2, (190, 192, 202))):
            q = P(lx, ly)
            cv.set(q[0], q[1], col)
        if c.thr > 0.05 and c.state == "fly":
            for k in range(1 + int(c.thr * 2.5)):
                q = P(0, -2.4 - k * 1.6)
                cv.set(q[0], q[1], mix(g.W["flame"], (255, 255, 230), 0.5 - k * 0.2))
        return
    lit = 0.75 + 0.35 * clamp(-math.sin(c.a) * sun[0] * -1 + sun[1] * 0.2, -1, 1)
    leg = shade((168, 170, 180), lit)
    for side in (-1, 1):
        a = P(side * 1.8, -0.6)
        b = P(side * 2.9, -2.4)
        cv.line(a[0], a[1], b[0], b[1], leg)
        a2 = P(side * 1.1, -1.0)
        b2 = P(side * 2.65, -2.05)
        cv.line(a2[0], a2[1], b2[0], b2[1], shade(leg, 0.8))
        if s > 3.5:
            a3 = P(side * 1.85, -0.5)
            b3 = P(side * 2.95, -2.3)
            cv.line(a3[0], a3[1], b3[0], b3[1], leg)
        f0, f1 = P(side * 2.45, -2.4), P(side * 3.35, -2.4)
        cv.line(f0[0], f0[1], f1[0], f1[1], (210, 212, 222))
    cv.poly([P(-0.7, -1.0), P(0.7, -1.0), P(1.0, -1.9), P(-1.0, -1.9)], (70, 70, 82))
    if s > 2.2:
        cv.poly([P(-0.55, -1.05), P(0.0, -1.05), P(0.0, -1.8), P(-0.8, -1.8)], (98, 98, 112))
    gold = (214, 170, 66)
    cv.poly([P(-2.1, -1.0), P(2.1, -1.0), P(2.2, 0.8), P(-2.2, 0.8)], shade(gold, lit))
    cv.poly([P(0.4, -1.0), P(2.1, -1.0), P(2.2, 0.8), P(0.5, 0.8)], shade(gold, lit * 0.78))
    if s > 1.5:                               # foil wrinkles
        for k in range(1, 6):
            yy = -1.0 + k * 0.3
            a, b = P(-2.1, yy), P(2.15, yy + 0.05 * math.sin(k * 3.1))
            cv.line(a[0], a[1], b[0], b[1], shade(gold, lit * (0.72 if k % 2 else 1.12)))
    if c.cargo:
        cv.poly([P(2.2, -0.8), P(3.0, -0.8), P(3.0, 0.6), P(2.2, 0.6)], (220, 130, 50))
    silver = (214, 218, 228)
    cv.poly([P(-1.6, 0.8), P(0.0, 0.8), P(0.0, 3.0), P(-1.2, 3.0), P(-1.9, 1.8)], shade(silver, lit * 1.05))
    cv.poly([P(0.0, 0.8), P(1.6, 0.8), P(1.9, 1.8), P(1.2, 3.0), P(0.0, 3.0)], shade(silver, lit * 0.78))
    win = (255, 220, 140) if c.crew else (40, 60, 110)
    cv.poly([P(-1.0, 1.7), P(-0.2, 1.7), P(-0.25, 2.55), P(-0.85, 2.45)], win)
    if s > 2.0:
        cv.poly([P(0.25, 1.7), P(1.0, 1.7), P(0.85, 2.45), P(0.3, 2.55)], win)
        a = P(-0.85, 2.35)
        cv.set(a[0], a[1], (230, 240, 255))
    if s > 1.2:
        for side in (-1, 1):
            cv.poly([P(side * 1.85, 2.0), P(side * 2.25, 2.0), P(side * 2.25, 2.4), P(side * 1.85, 2.4)], (120, 120, 132))
    a, b = P(0.8, 3.0), P(1.3, 3.9)
    cv.line(a[0], a[1], b[0], b[1], (200, 200, 210))
    if s > 2.4:
        for k in range(6):
            q = P(1.15 + k * 0.08, 4.05 - k * 0.05)
            cv.set(q[0], q[1], (236, 236, 244))
    if c.rcs > 0.2 and c.state == "fly":
        side = 1 if c.ta < c.a else -1
        for k in range(3):
            q = P(side * (2.4 + k * 0.35), 2.3 + k * 0.1)
            cv.set(q[0], q[1], (236, 240, 255))
    if c.thr > 0.02 and c.state == "fly":
        fl = math.sin(g.t * 47) * 0.5 + math.sin(g.t * 31) * 0.5
        L = 1.0 + 5.0 * c.thr * (0.85 + 0.15 * fl)
        fc = g.W["flame"]
        cv.poly([P(-0.85, -1.9), P(0.85, -1.9), P(0.0, -1.9 - L)], fc)
        cv.poly([P(-0.5, -1.9), P(0.5, -1.9), P(0.0, -1.9 - L * 0.6)], mix(fc, (255, 255, 230), 0.6))
        if s > 2:
            cv.poly([P(-0.25, -1.9), P(0.25, -1.9), P(0.0, -1.9 - L * 0.3)], (255, 255, 250))


def engine_light(cv, g, v, ys_list):
    c = g.craft
    if c.thr < 0.05 or c.state != "fly":
        return
    agl = g.agl()
    if agl > 26:
        return
    s = v.s
    k0 = c.thr * (1 - agl / 26) * 0.55
    R = 14 * s
    cx = v.sx(c.x)
    warm = g.W["flame"]
    px = cv.px
    for col in range(max(0, int(cx - R)), min(cv.W, int(cx + R) + 1)):
        dx = min(1.0, abs(col - cx) / R)
        k = k0 * (1 - dx) ** 1.5
        if k <= 0.01:
            continue
        y0 = max(0, int(ys_list[col]))
        for y in range(y0, min(cv.H, y0 + int(2.5 * s) + 1)):
            px[y][col] = mix(px[y][col], warm, k * (1 - (y - y0) / (2.5 * s + 1)))


def draw_particles(cv, g, v):
    W = g.W
    for p in g.particles:
        x, y = v.sx(p[0]), v.sy(p[1])
        if not (0 <= x < cv.W and 0 <= y < cv.H):
            continue
        k = 1 - p[5] / p[4]
        kind = p[6]
        if kind == "dust":
            c = mix(cv.px[int(y)][int(x)], W["dust"], 0.75 * k)
        elif kind == "spark":
            c = mix((255, 80, 30), (255, 240, 170), k)
        elif kind == "ash":
            c = mix(cv.px[int(y)][int(x)], mix((70, 64, 66), (255, 120, 50), max(0.0, 1 - p[5] * 0.8)), 0.8 * k)
        elif kind == "snow":
            c = mix(cv.px[int(y)][int(x)], (240, 248, 255), 0.8)
        else:
            c = mix(cv.px[int(y)][int(x)], W["dust"], 0.5 * k)
            cv.set(x - 1, y, mix(cv.px[int(y)][max(0, int(x) - 1)], W["dust"], 0.3 * k))
        cv.px[int(y)][int(x)] = c
        if v.s > 3 and kind in ("spark", "ash"):
            cv.set(x + 1, y, c)


def draw_debris(cv, g, v):
    s = v.s
    for d in g.debris:
        ca, sa = math.cos(d["a"]), math.sin(d["a"])
        sx, sy = v.sx(d["x"]), v.sy(d["y"])
        pts = [(sx + (x * ca + y * sa) * s, sy - (-x * sa + y * ca) * s) for x, y in d["poly"]]
        if s < 1.2:
            cv.set(sx, sy, d["col"])
        else:
            cv.poly(pts, d["col"])
    if g.state == "crash" and g.state_t < 0.6:
        c = g.craft
        cx, cy = v.sx(c.x), v.sy(c.y)
        R = (2 + g.state_t * 20) * s
        k = 1 - g.state_t / 0.6
        for y in range(max(0, int(cy - R)), min(cv.H, int(cy + R) + 1)):
            row = cv.px[y]
            for x in range(max(0, int(cx - R)), min(cv.W, int(cx + R) + 1)):
                d = math.hypot(x - cx, y - cy) / R
                if d < 1:
                    row[x] = mix(row[x], (255, 220, 150), k * (1 - d) ** 1.5)


def render(g, cols, rows, hud=True, kitty=True):
    if cols < 60 or rows < 22:
        raise ValueError("too small for LANDFALL")
    cv = Canvas(cols, rows)
    hq = int(g.storm * 4 + 0.5) if g.W["storm"] else 0
    cv.px = [list(r) for r in background(cv.W, cv.H, g.wi, hq)]
    v = View(g, cv.W, cv.H)
    ys = draw_ground(cv, g, v)
    engine_light(cv, g, v, ys)
    draw_pads(cv, g, v)
    if g.state != "crash":
        draw_craft(cv, g, v)
    draw_debris(cv, g, v)
    draw_particles(cv, g, v)
    labels(cv, g, v)
    for txt, col, until in g.pops:
        k = 2 if cols >= 110 else 1
        w = title_width(txt, k)
        draw_title(cv, txt, (cols - w) // 2, 6 if hud else 4, k, [col])
    if hud:
        draw_hud(cv, g)
        if g.state in ("done", "failed", "over"):
            draw_over(cv, g)
        if g.paused:
            overlay(cv, help_lines(kitty) if g.help else PAUSE_LINES + ["", SND.label()])
    return cv


def labels(cv, g, v):
    """Pad labels (multiplier, what to do there) and an arrow to the target when it is off the screen."""
    target = g.target_pad() if not g.free else None
    ob = g.objective()
    W = cv.cols
    for p in g.T.pads:
        x = v.sx(p.cx)
        row = int(v.sy(p.h) / 2)
        tag = "x%d" % p.mult
        if 0 <= x < cv.W:
            if 0 <= row + 1 < cv.rows:
                cv.put(int(x) - len(tag) // 2, row + 1, tag, (255, 236, 160) if p.mult > 1 else (220, 220, 230))
            if p is target and ob and (g.t % 1.0) < 0.7:
                t = "v %s" % ACTION[ob[0]]
                r = row - max(3, int(5 * v.s / 2))
                if 1 <= r < cv.rows - 1:
                    cv.put(int(x) - 1, r, t, (120, 255, 150))
        elif p is target or (g.free and p.mult >= 3):
            d = wrapdiff(p.cx - g.craft.x)
            arrow = ("< %s %dm" % (ACTION[ob[0]] if p is target and ob else tag, abs(d))) if x < 0 else \
                ("%s %dm >" % (ACTION[ob[0]] if p is target and ob else tag, abs(d)))
            r = clamp(row, 2, cv.rows - 3)
            cv.put(1 if x < 0 else W - len(arrow) - 1, r, arrow, (120, 255, 150) if p is target else (255, 220, 140),
                   (16, 16, 30))


HUD_BG, HUD_FG, HUD_DIM = (12, 12, 22), (226, 226, 236), (132, 138, 168)
OK_C, WARN_C, BAD_C = (140, 240, 160), (255, 210, 100), (255, 96, 86)


def level_col(v, lim):
    return BAD_C if v > lim else WARN_C if v > lim * 0.7 else OK_C


def draw_hud(cv, g):
    c = g.craft
    cols, r = cv.cols, cv.rows - 1
    D = g.D
    cv.put(0, 0, " " * cols, HUD_FG, HUD_BG)
    if g.free:
        top = " FREE FLIGHT  %s   score %d   craft %s   landings %d" % (g.W["name"].upper(), g.score,
                                                                        "A" * g.craft_left, g.landings)
    else:
        m = MISSIONS[g.mi]
        ob = g.objective()
        what = ""
        if ob:
            p = g.T.pads[ob[1]]
            what = ACTION_TEXT[ob[0]] % ("x%d" % p.mult)
            if g.on_pad is p and ob[0] in WORK and c.state == "landed":
                prog = min(1.0, g.work / WORK[ob[0]])
                what += "  [%s%s]" % ("#" * int(prog * 8), "." * (8 - int(prog * 8)))
        top = " %s  %d/%d %s  -  %s" % (g.W["name"].upper(), g.mi + 1, len(MISSIONS), m.name, what)
    cv.put(0, 0, top[:cols], HUD_FG, HUD_BG)
    tm = " %d:%02d " % (g.t // 60, g.t % 60)
    if len(top) + len(tm) + 1 < cols:
        cv.put(cols - len(tm), 0, tm, HUD_DIM, HUD_BG)
    cv.put(0, r, " " * cols, HUD_FG, HUD_BG)
    x = 1

    def item(label, val, col):
        nonlocal x
        if x + len(label) + len(val) + 2 > cols:
            return
        cv.put(x, r, label, HUD_DIM, HUD_BG)
        cv.put(x + len(label), r, val, col, HUD_BG)
        x += len(label) + len(val) + 2
    agl = max(0.0, g.agl())
    item("ALT ", "%4dm" % agl if agl >= 10 else "%4.1fm" % agl, HUD_FG)
    item("VS ", "%+5.1f" % c.vy, level_col(-c.vy, D["vy"]) if c.vy < 0 else OK_C)
    item("HS ", "%+5.1f" % c.vx, level_col(abs(c.vx), D["vx"]))
    item("TILT ", "%3d" % round(math.degrees(c.a)), level_col(abs(math.degrees(c.a)), D["ang"]))
    item("THR ", "%3d%%" % round(100 * c.thr), (255, 200, 120) if c.thr > 0 else HUD_DIM)
    fr = c.fuel / max(1.0, c.cap)
    n = 10 if cols >= 80 else 6
    bar = "#" * int(round(fr * n)) + "." * (n - int(round(fr * n)))
    item("FUEL ", "%s %3d%%" % (bar, round(fr * 100)), BAD_C if fr < 0.12 else WARN_C if fr < 0.3 else OK_C)
    if c.load and x + 12 < cols:
        item("", "+%dkg" % c.load, (255, 200, 120))
    if g.W["drag"] and g.W["wind"] + g.W["gust"] > 0:
        wv = g.wind_at(c.x, c.y)
        item("WIND ", "%s%d" % ("<" if wv < 0 else ">", abs(wv)), HUD_DIM)


def draw_over(cv, g):
    if g.state == "done":
        st = sum(g.stars)
        lines = ["MISSION COMPLETE", "", "stars  %s" % " ".join("*" if s else "-" for s in g.stars), ""] + g.result_lines
        lines += ["", "Enter: next mission   R: again   Esc: menu"]
        col = (140, 240, 160) if st else (255, 210, 120)
    elif g.state == "failed":
        lines = ["MISSION FAILED", "", "the craft %s" % g.reason if not g.reason.startswith("stranded") else g.reason, "",
                 "Enter / R: try again   Esc: menu"]
        col = (255, 110, 90)
    else:
        lines = ["FLIGHT OVER", "", g.reason, "", "score %d   landings %d" % (g.score, g.landings), "",
                 "Enter: fly again   Esc: menu"]
        col = (255, 210, 120)
    bw = max(len(l) for l in lines) + 4
    x, y = max(0, (cv.cols - bw) // 2), max(1, cv.rows // 2 - len(lines) // 2 - 1)
    cv.frame(x - 1, y * 2 - 1, bw + 2, (len(lines) + 2) * 2 + 2, col)
    cv.box(x, y, [l.center(bw - 4) for l in lines], (240, 240, 246), (24, 22, 44))


# =============================================================================================
# Input
# =============================================================================================
LEFT, RIGHT, UP, DOWN = ("left", "a"), ("right", "d"), ("up", "w"), ("down", "s")


class Controls:
    """Held keys (kitty protocol): turning and throttle follow the keys smoothly. Classic terminals: every press
    or key repeat is one step (7.5 degrees, 5 % throttle), Space gives a short burst of full thrust."""

    def __init__(self, kitty):
        self.kitty = kitty
        self.held = HeldKeys(kitty, first=0.3, repeat=0.1)
        self.boost_until = 0.0

    def feed(self, name, kind, now, c):
        self.held.feed(name, kind, now)
        self.held.take_hits()
        if kind == "release":
            return
        if name == "x":
            c.throttle = 0.0
            c.boosting = False
            self.boost_until = 0.0
        elif name == "l":
            c.ta = 0.0
        if not self.kitty:
            if name in LEFT:
                c.ta -= TAP_ROT
            elif name in RIGHT:
                c.ta += TAP_ROT
            elif name in UP:
                c.throttle += 0.05
            elif name in DOWN:
                c.throttle -= 0.05
            elif name == " ":
                self.boost_until = now + 0.32
        elif kind == "press":
            if name in UP:
                c.throttle += 0.05
            elif name in DOWN:
                c.throttle -= 0.05
        c.ta = clamp(c.ta, -TILT_MAX, TILT_MAX)
        c.throttle = clamp(c.throttle, 0.0, 1.0)

    def apply(self, c, now, dt):
        self.held.tick(now)
        if self.kitty:
            if self.held.down(*LEFT):
                c.ta -= ROT_HELD * dt
            if self.held.down(*RIGHT):
                c.ta += ROT_HELD * dt
            if self.held.down(*UP):
                c.throttle += 0.7 * dt
            if self.held.down(*DOWN):
                c.throttle -= 0.7 * dt
            c.boosting = self.held.down(" ")
        else:
            c.boosting = now < self.boost_until
        c.ta = clamp(c.ta, -TILT_MAX, TILT_MAX)
        c.throttle = clamp(c.throttle, 0.0, 1.0)
        if c.state == "crashed":
            c.boosting = False


# =============================================================================================
# Progress, title, auto mode, play
# =============================================================================================
def progress():
    return load_scores().get(MISSIONS_KEY, {})


def unlocked():
    done = progress()
    n = 1
    while n < len(MISSIONS) and MISSIONS[n - 1].name in done:
        n += 1
    return n


def record(g):
    """Store a finished game's result (never for auto mode or the title demo)."""
    if g.demo or g.pilot:
        return
    if g.state == "done":
        m = MISSIONS[g.mi]
        submit(MISSIONS_KEY, m.name, sum(g.stars))
        prog = progress()
        submit(GAME, "missions", len(prog))
        submit(GAME, "stars", sum(prog.values()))
    elif g.free and g.state == "over" and g.score > 0:
        submit(GAME, "free " + g.diff, g.score)


class TitleDemo:
    def __init__(self):
        self.k = 0
        self.new()

    def new(self):
        mi = [0, 4, 8, 12, 16, 1, 5, 9, 13, 17, 2, 6, 10, 14, 18][self.k % 15]
        self.g = Game(mission=mi, seed=self.k, demo=True, pilot=True)
        self.k += 1

    def scene(self, cols, rows, dt):
        if cols < 60 or rows < 22:
            raise ValueError("too small for LANDFALL")
        self.g.update(min(dt, 0.1))
        if self.g.state in ("done", "failed", "over") and self.g.state_t > 2.5 or self.g.t > 150:
            self.new()
        return render(self.g, cols, rows, hud=False)


MENU = ["campaign", "free", "diff", "auto"]


def render_menu(demo, cols, rows, sel, dt, help_, kitty, mi, diff):
    cv = demo.scene(cols, rows, dt)
    prog = progress()
    m = MISSIONS[mi]
    items = ["Campaign     < %2d  %-15s >" % (mi + 1, m.name),
             "Free Flight  endless descents, three craft",
             "Difficulty   < %s >" % diff,
             "%-12s the autopilot flies the missions" % AUTO_LABEL]
    st = prog.get(m.name)
    extra = ["", "%s: %s" % (WORLDS[m.world]["name"], m.brief),
             ("stars  %s   (fuel, soft, time)" % ("* " * st + "- " * (3 - st)).strip()) if st is not None else
             "not flown yet",
             "keys: %s" % ("held keys exact (kitty protocol)" if kitty else "classic terminal - every press is a step")]
    rec = load_scores().get(GAME, {})
    best = None
    if rec:
        free = ", ".join("%s %d" % (d, rec["free " + d]) for d in DIFFS if "free " + d in rec)
        best = "campaign %d of %d, %d stars%s" % (rec.get("missions", 0), len(MISSIONS), rec.get("stars", 0),
                                                 ("   free flight: " + free) if free else "")
    title_screen(cv, "LANDFALL", "set a lander down on hostile worlds", items, sel, best, extra=extra,
                 keys="Up/Down choose   Left/Right change   Enter start   M %s   ? help   Esc back" % SND.label().lower(),
                 help_lines=help_lines(kitty), show_help=help_)
    return cv


def too_small(term):
    term.write("\x1b[0m\x1b[2J\x1b[HPlease make the window larger (60x22).")


def run_auto(term, diff):
    auto = AutoMode()
    k = 0
    while True:
        g = Game(mission=k % len(MISSIONS), diff=diff, pilot=True, demo=True)
        k += 1
        last = time.time()
        end_at = None
        while True:
            now = time.time()
            dt = min(0.1, now - last)
            last = now
            for name in term.keys(0):
                a = auto.key(name)
                if a == "stop":
                    return
                if a == "sound" and SND.toggle():
                    SND.play("sound_on")
            g.update(auto.scale(dt))
            if g.state in ("done", "failed", "over") and end_at is None:
                end_at = now
            if end_at is not None:
                if auto.paused:
                    end_at += dt
                elif now - end_at > 3:
                    break
            if g.t > 400:
                break
            cols, rows = term.size()
            if cols < 60 or rows < 22:
                too_small(term)
                time.sleep(0.2)
                continue
            cv = render(g, cols, rows)
            auto.banner(cv, extra="%d/%d %s" % (g.mi + 1, len(MISSIONS), MISSIONS[g.mi].name))
            term.write(cv.emit())
            time.sleep(max(0, 1 / 60 - (time.time() - now)))


def play(term, mode, mi, diff):
    """One campaign run (mission after mission) or a Free Flight. Returns the mission to show in the menu."""
    kitty = getattr(term, "kitty", False)
    ctl = Controls(kitty)
    while True:
        g = Game(mission=mi, diff=diff) if mode == "campaign" else Game(free=True, diff=diff)
        last = time.time()
        recorded = False
        nxt = None
        while nxt is None:
            now = time.time()
            dt = min(0.1, now - last)
            last = now
            events = term.events(0) if hasattr(term, "events") else [(k, "press") for k in term.keys(0)]
            for name, kind in events:
                if g.state in ("done", "failed", "over"):
                    if kind != "press" or g.state_t < 0.6:
                        continue
                    if name in ("q", "esc"):
                        return mi
                    if name in ("enter", " "):
                        nxt = "next" if g.state == "done" else "again"
                    elif name == "r":
                        nxt = "again"
                    continue
                if kind != "press":
                    ctl.feed(name, kind, now, g.craft)
                    continue
                a = shared_key(name, g.paused, pause_keys=("esc", "p"))
                if a == "pause":
                    g.paused = True
                    SND.play("pause")
                elif a == "resume":
                    g.paused = g.help = False
                    ctl.held.clear()
                elif a == "quit":
                    return mi
                elif a == "help":
                    g.help = not g.help
                    g.paused = True
                elif a == "sound":
                    if SND.toggle():
                        SND.play("sound_on")
                elif a is None:
                    ctl.feed(name, kind, now, g.craft)
            if nxt:
                break
            if not g.paused and g.state == "fly":
                ctl.apply(g.craft, now, dt)
            g.update(dt)
            g.sounds(dt)
            if g.state in ("done", "failed", "over") and not recorded:
                recorded = True
                record(g)
            cols, rows = term.size()
            if cols < 60 or rows < 22:
                too_small(term)
                time.sleep(0.2)
                continue
            term.write(render(g, cols, rows, kitty=kitty).emit())
            time.sleep(max(0, 1 / 60 - (time.time() - now)))
        if nxt == "next":
            if mi + 1 >= len(MISSIONS):
                return mi
            mi += 1


def main():
    with KeyTerminal() as term:
        demo = TitleDemo()
        sel, help_ = 0, False
        mi = min(unlocked(), len(MISSIONS)) - 1
        di = 1
        last = time.time()
        while True:
            now = time.time()
            cols, rows = term.size()
            if cols < 60 or rows < 22:
                too_small(term)
                if any(k in ("q", "esc") for k in term.keys(0.3)):
                    return
                last = time.time()
                continue
            term.write(render_menu(demo, cols, rows, sel, min(0.1, now - last), help_, term.kitty, mi, DIFFS[di]).emit())
            last = now
            go = False
            for k in term.keys(max(0.0, 1 / 30 - (time.time() - now))):
                if help_:
                    help_ = False
                    continue
                if k == "?":
                    help_ = True
                elif k in ("q", "esc"):
                    return
                elif k in ("up", "w"):
                    sel = (sel - 1) % len(MENU)
                    SND.play("menu")
                elif k in ("down", "s"):
                    sel = (sel + 1) % len(MENU)
                    SND.play("menu")
                elif k in ("left", "a", "right", "d"):
                    step = 1 if k in ("right", "d") else -1
                    if MENU[sel] == "campaign":
                        mi = (mi + step) % unlocked()
                    elif MENU[sel] == "diff":
                        di = (di + step) % len(DIFFS)
                    SND.play("menu")
                elif k == "m":
                    if SND.toggle():
                        SND.play("sound_on")
                elif k in ("enter", " "):
                    if MENU[sel] == "diff":
                        di = (di + 1) % len(DIFFS)
                        SND.play("menu")
                    else:
                        SND.play("start")
                        go = True
            if go:
                if MENU[sel] == "auto":
                    run_auto(term, DIFFS[di])
                elif MENU[sel] == "free":
                    play(term, "free", mi, DIFFS[di])
                else:
                    mi = play(term, "campaign", mi, DIFFS[di])
                    mi = min(mi, unlocked() - 1) if mi >= unlocked() else mi
                last = time.time()


# =============================================================================================
# Self-test:  python3 landfall.py --selftest
# =============================================================================================
class FakeTerm:
    def __init__(self, script, size=(100, 32)):
        self.script = sorted(script)
        self.t0 = time.time()
        self.cols_rows = size
        self.frames = 0
        self.kitty = False

    def keys(self, timeout=0.0):
        now = time.time() - self.t0
        out = [k for t, k in self.script if t <= now]
        self.script = [(t, k) for t, k in self.script if t > now]
        return out

    def events(self, timeout=0.0):
        return [(k, "press") for k in self.keys(timeout)]

    def size(self):
        return self.cols_rows

    def write(self, s):
        self.frames += 1


def fly_auto(mi, diff="normal", limit=400.0):
    g = Game(mission=mi, diff=diff, pilot=True, demo=True, seed=1)
    while g.state not in ("done", "failed", "over") and g.t < limit:
        g.update(1 / 30)
    return g


def screenshot(cols=100, rows=32):
    quiet, SND.enabled = SND.enabled, False
    try:
        g = Game(mission=1, pilot=True, demo=True, seed=3)
        while g.t < 200:
            g.update(1 / 30)
            if g.obj_i == 1 and g.craft.state == "fly" and 6 < g.agl() < 16 and g.craft.thr > 0.3 and \
                    abs(wrapdiff(g.target_pad().cx - g.craft.x)) < 30:
                break
        g.demo = False
        cv = render(g, cols, rows)
    finally:
        SND.enabled = quiet
    return cv


def selftest():
    import os
    import tempfile
    import arcadekit
    t0 = time.time()
    tmp = os.path.join(tempfile.mkdtemp(), "scores.json")
    arcadekit.SCORES_PATH = tmp
    SND.enabled = False
    # free fall and thrust: gravity pulls, the engine pushes and burns fuel, heavier means slower
    g = Game(mission=0, demo=True, seed=1)
    c = g.craft
    c.y += 500
    y0, f0 = c.y, c.fuel
    for _ in range(60):
        g.step(STEP)
    assert abs(c.vy + g.g) < 0.05 and abs((y0 - c.y) - 0.5 * g.g) < 0.1, (c.vy, y0 - c.y)
    assert c.fuel == f0
    c.vy = 0.0
    c.throttle = 1.0
    for _ in range(60):
        g.step(STEP)
    assert c.vy > 1.5 and abs((f0 - c.fuel) - BURN) < 0.3, (c.vy, f0 - c.fuel)
    light_vy = c.vy
    g2 = Game(mission=0, demo=True, seed=1)
    g2.craft.y += 500
    g2.craft.load = 600
    g2.craft.throttle = 1.0
    for _ in range(60):
        g2.step(STEP)
    assert g2.craft.vy < light_vy - 0.3, "cargo should make the craft heavier"
    # turning: the thrust leans with the craft
    g = Game(mission=0, demo=True, seed=1)
    c = g.craft
    c.y += 500
    c.ta = math.radians(30)
    c.throttle = 1.0
    for _ in range(90):
        g.step(STEP)
    assert abs(c.a - math.radians(30)) < 1e-6 and c.vx > 4, (c.a, c.vx)
    # drag: in thin air a falling craft is slower than on an airless moon
    vys = []
    for wi_m in (0, 8):
        g = Game(mission=wi_m, demo=True, seed=1)
        g.craft.y += 1500
        g.g = 2.0
        for _ in range(600):
            g.step(STEP)
        vys.append(g.craft.vy)
    assert vys[1] > vys[0] + 3, vys
    # the empty tank: no thrust
    g = Game(mission=0, demo=True, seed=1)
    g.craft.y += 500
    g.craft.fuel = 0.0
    g.craft.throttle = 1.0
    for _ in range(30):
        g.step(STEP)
    assert g.craft.vy < -0.4 and g.craft.thr == 0
    # landing judgement on a pad: soft and upright lands, too fast / tilted / sideways crashes, rock is rough
    def drop(vy, vx=0.0, a=0.0, on_pad=True, diff="normal"):
        g = Game(mission=0, diff=diff, demo=True, seed=1)
        p = g.T.pads[0]
        c = g.craft
        c.x = p.cx if on_pad else p.cx + 80
        ground = g.T.height(c.x) if not on_pad else p.h
        c.y = ground + FOOT_Y + 3.2 + abs(math.sin(a)) * 3
        c.a = c.ta = a
        for _ in range(240):
            c.vx, c.vy = vx, vy
            g.step(STEP)
            if c.state != "fly":
                break
        return g
    g = drop(-1.0)
    assert g.craft.state == "landed" and g.on_pad is g.T.pads[0] and g.state == "fly", (g.craft.state, g.reason)
    assert drop(-3.5).state == "crash" and "hard" in drop(-3.5).reason
    assert drop(-1.0, vx=2.5).state == "crash"
    assert drop(-1.0, a=math.radians(20)).state == "crash"
    assert drop(-2.6, diff="easy").craft.state == "landed"
    assert drop(-1.9, diff="hard").state == "crash"
    # a mission goal: land and hold on the target pad completes it
    g = drop(-0.8)
    for _ in range(120):
        g.step(STEP)
    assert g.state == "done" and g.stars[1], (g.state, g.stars)
    # crash makes debris that settles on the ground
    g = drop(-6.0)
    for _ in range(400):
        g.step(STEP)
    assert g.state == "failed" and g.debris and all(d["y"] >= g.T.height(d["x"]) for d in g.debris)
    # cargo: load at one pad (heavier), take off, deliver at the other
    g = Game(mission=1, demo=True, seed=1)
    p0, p1 = g.T.pads[0], g.T.pads[1]
    c = g.craft
    c.x, c.y, c.vx, c.vy = p0.cx, p0.h + FOOT_Y + 0.5, 0.0, -0.5
    for _ in range(200):
        g.step(STEP)
    assert c.cargo and c.load == CARGO_KG and g.obj_i == 1 and c.state == "landed"
    c.throttle = 1.0
    for _ in range(60):
        g.step(STEP)
    assert c.state == "fly" and c.y > p0.h + FOOT_Y + 2, "no take-off"
    c.x, c.y, c.vx, c.vy, c.throttle = p1.cx, p1.h + FOOT_Y + 0.5, 0.0, -0.5, 0.0
    for _ in range(200):
        g.step(STEP)
    assert g.state == "done" and not c.cargo
    # lava kills, clouds kill
    g = Game(mission=12, demo=True, seed=1)
    lx = next(i * RES for i in range(N) if g.T.lava[i])
    g.craft.x, g.craft.y, g.craft.vx, g.craft.vy = lx, g.T.height(lx) + FOOT_Y + 0.3, 0.0, -0.5
    for _ in range(60):
        g.step(STEP)
    assert g.state == "crash" and "lava" in g.reason, g.reason
    g = Game(mission=16, demo=True, seed=1)
    cx = next(i * RES for i in range(N) if not g.T.plat[i])
    g.craft.x, g.craft.y, g.craft.vx, g.craft.vy = cx, 6.5 + FOOT_Y, 0.0, -0.5
    for _ in range(200):
        g.step(STEP)
    assert g.state == "crash" and "cloud" in g.reason, g.reason
    # the autopilot finishes every mission on normal
    flown = []
    for mi in range(len(MISSIONS)):
        g = fly_auto(mi)
        assert g.state == "done", "autopilot: mission %d %s: %s %s (t %.0f, obj %d)" % (
            mi + 1, MISSIONS[mi].name, g.state, g.reason, g.t, g.obj_i)
        flown.append(g.t)
    # free flight: the autopilot lands, scores and gets a new descent
    g = Game(free=True, demo=True, pilot=True, seed=4)
    while g.landings < 3 and g.t < 600 and g.state not in ("over",):
        g.update(1 / 30)
    assert g.landings >= 3 and g.score > 0, (g.landings, g.reason)
    # controls: classic presses step, kitty holds glide
    c = Craft(0, 100, 100, 100)
    ctl = Controls(False)
    ctl.feed("right", "press", 0.0, c)
    ctl.feed("up", "press", 0.0, c)
    ctl.feed(" ", "press", 0.0, c)
    ctl.apply(c, 0.1, 0.1)
    assert abs(c.ta - TAP_ROT) < 1e-9 and abs(c.throttle - 0.05) < 1e-9 and c.boosting
    ctl.apply(c, 0.5, 0.1)
    assert not c.boosting
    ctl = Controls(True)
    ctl.feed("left", "press", 0.0, c)
    ctl.apply(c, 0.5, 0.5)
    assert c.ta < 0
    ctl.feed("left", "release", 0.6, c)
    ta = c.ta
    ctl.apply(c, 0.7, 0.5)
    assert c.ta == ta
    ctl.feed("x", "press", 0.8, c)
    assert c.throttle == 0
    # pictures at every size, all worlds, every screen
    for cols, rows in ((60, 22), (100, 32), (180, 50), (255, 80)):
        d = TitleDemo()
        for i in range(6):
            d.scene(cols, rows, 0.1)
        for sel in range(len(MENU)):
            render_menu(d, cols, rows, sel, 0.05, sel == 2, sel % 2 == 0, sel, DIFFS[sel % 3]).emit()
        for mi in (0, 5, 10, 13, 18):
            g = Game(mission=mi, pilot=True, demo=True, seed=2)
            for _ in range(150):
                g.update(1 / 20)
            render(g, cols, rows).emit()
            g.paused = True
            render(g, cols, rows).emit()
            g.help = True
            render(g, cols, rows).emit()
            g.paused = g.help = False
        g = drop(-6.0)
        g.update(0.1)
        render(g, cols, rows).emit()
        for st in ("done", "failed"):
            g = drop(-0.8)
            for _ in range(120):
                g.step(STEP)
            if st == "failed":
                g.state, g.reason = "failed", "came down too hard"
            render(g, cols, rows).emit()
        g = Game(free=True, demo=True, seed=1)
        g.state, g.reason = "over", "no craft left"
        render(g, cols, rows).emit()
    try:
        TitleDemo().scene(40, 12, 0.1)
        raise AssertionError("a tiny scene should refuse")
    except ValueError:
        pass
    # finer pixels: the same view in metres at every size, more pixels per metre in a big window
    g = Game(mission=0, demo=True, seed=1)
    g.update(0.1)
    va, vb = View(g, 140, 88), View(g, 255, 160)
    assert abs(140 / va.s - 255 / vb.s) < 1e-6 and vb.s > va.s * 1.7
    # speed of one frame in a big window
    g = Game(mission=13, pilot=True, demo=True, seed=2)
    for _ in range(300):
        g.update(1 / 20)
    t1 = time.time()
    for _ in range(5):
        render(g, 255, 80)
    ms = (time.time() - t1) / 5 * 1000
    # auto mode and a play loop through a fake terminal
    term = FakeTerm([(0.1, "+"), (0.2, "+"), (0.5, " "), (0.6, "?"), (0.7, "x"), (0.8, " "), (1.2, "esc")])
    run_auto(term, "normal")
    assert term.frames > 5 and not term.script
    term = FakeTerm([(0.1, "up"), (0.2, "up"), (0.3, "left"), (0.4, " "), (0.6, "esc"), (0.7, "?"), (0.8, "q")])
    play(term, "campaign", 0, "normal")
    assert term.frames > 5
    term = FakeTerm([(0.1, "up"), (0.5, "esc"), (0.6, "q")])
    play(term, "free", 0, "hard")
    assert not os.path.exists(tmp), "a score was written without a game"
    # a finished mission is recorded and unlocks the next one
    g = drop(-0.8)
    for _ in range(120):
        g.step(STEP)
    g.demo = False
    record(g)
    assert MISSIONS[0].name in progress() and unlocked() == 2
    print("Self-test ok: gravity, thrust, fuel, mass, drag, attitude, landing limits on three difficulties, crash debris, "
          "cargo and take-off, lava and clouds, autopilot finished all %d missions (%d-%ds), free flight scores, "
          "classic and held controls, pictures at four sizes, auto mode, play loop; frame at 255x80 %.1f ms (%.1fs)"
          % (len(MISSIONS), min(flown), max(flown), ms, time.time() - t0))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        main()
