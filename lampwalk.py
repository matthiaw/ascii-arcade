#!/usr/bin/env python3
# Copyright (c) 2026 Matthias Wegner
# SPDX-License-Identifier: MIT (see the LICENSE file)
"""LAMPWALK - a lamplighter crosses an old harbour town at dusk to light the lamps on the far side.

The town is dark. At the far side of it, along the promenade under the houses, stand five street lamps, and
the lamplighter with his pole and his can of oil has to reach every one of them. In between lie cobbled
streets full of handcarts, carriages, brewers' drays and bicycles, tram lines where the trams come fast with a
bell, pavements where the nightwatchman makes his rounds, and the canal: barges, rafts and drifting crates to
ride on (the water itself is the end of you), a lock whose gates swing open under your feet and a swing bridge
that turns away. Every lamp you light makes the town brighter and warmer; light all five and the next night
begins, faster, with new streets, and later nights bring fog, rain and ice. The oil in the can lasts for one
crossing. A lost coin or the harbour cat (carry her to a lamp) are worth a detour.

One lamplighter (W A S D or the arrow keys), or two at one keyboard racing for the lamps (W A S D against the
arrows). Easy / normal / hard. Esc / P pause, ? help, V view, M sound.

Part of the ASCII ARCADE. Pure Python 3, no dependencies (macOS / Linux, truecolor terminal recommended).
Run:        python3 lampwalk.py
Self-test:  python3 lampwalk.py --selftest
"""
import math
import random
import sys
import time

from arcadekit import (AUTO_LABEL, PAUSE_LINES, AutoMode, Canvas, Terminal, clamp, load_scores, mix, overlay, shade,
                       shared_key, submit, title_screen)
from arcadesound import Sound

GAME = "lampwalk"
GW, GH = 15, 14                    # the town: 15 columns, 14 rows (0 the houses, 1 the lamps, 13 the start)
LAMP_ROW, START_ROW = 1, 13
LAMP_COLS = (1, 4, 7, 10, 13)
HOP = 0.13                         # seconds for one hop
SINK_CYC = 7.6                     # sinking crates: up 5 s, wobbling 1 s, under 1.6 s
WAIT = -1
DIRS = ((0, -1), (-1, 0), (0, 1), (1, 0))      # up, left, down, right
P1_KEYS = {"w": 0, "a": 1, "s": 2, "d": 3}
P2_KEYS = {"up": 0, "left": 1, "down": 2, "right": 3}
DIFFS = ("easy", "normal", "hard")
DIFF = {"easy": dict(speed=0.8, lives=5, oil=48, gap=1.25),
        "normal": dict(speed=1.0, lives=4, oil=40, gap=1.0),
        "hard": dict(speed=1.2, lives=3, oil=33, gap=0.9)}
DIFF_TEXT = {"easy": "slow traffic, 5 lives, a full can", "normal": "4 lives, the usual traffic",
             "hard": "fast traffic, 3 lives, a small can"}
WEATHERS = ("dusk", "clear", "fog", "rain", "ice")
WEATHER_TEXT = {"dusk": "a calm dusk", "clear": "a clear, cold night", "fog": "fog over the canal",
                "rain": "rain on the cobbles", "ice": "the canal freezes"}
PLANS = (   # the lanes of a night from the bottom (row 12) to the top (row 2)
    ("street", "street", "street", "tram", "walk", "water", "water", "lock", "water", "walk", "street"),
    ("street", "tram", "street", "walk", "water", "bridge", "water", "water", "walk", "street", "street"),
    ("street", "street", "walk", "water", "lock", "water", "water", "walk", "tram", "street", "street"),
    ("street", "tram", "walk", "water", "water", "bridge", "walk", "street", "tram", "walk", "street"),
)
GROUND = ("street", "tram", "walk", "lock")
EXTRA_AT = 5000

HUD_BG, HUD_FG, HUD_DIM = (12, 10, 22), (228, 226, 236), (150, 150, 178)
GOLD = (250, 214, 120)
WARM = (255, 190, 110)
FLAME = (255, 240, 190)
SHADOW = (10, 10, 16)
WOOD, WOOD_D, WOOD_L = (130, 86, 50), (82, 54, 34), (176, 128, 80)
IRON = (38, 40, 48)
STEEL = (150, 156, 170)
LIT_WIN = (255, 214, 130)
SKIN = (228, 184, 148)
TROUSER = (44, 42, 56)
BOOT = (30, 24, 22)
COATS = ((72, 172, 112), (204, 98, 198))
CAPS = ((40, 108, 70), (122, 50, 132))
SCARF = ((210, 70, 60), (240, 200, 90))
PCOL = ((120, 220, 150), (240, 140, 230))        # the players' text colours
CAT = (232, 140, 60)
FOGC = (74, 80, 102)

SND = Sound(GAME, {
    "hop": [dict(w="square", f=520, f2=700, d=0.035, v=0.16, duty=0.25)],
    "bump": [dict(w="tri", f=180, f2=120, d=0.06, v=0.28)],
    "splash": [dict(w="noise", f=2600, f2=300, d=0.4, v=0.45), dict(w="sine", f=320, f2=110, d=0.3, v=0.3, at=0)],
    "crash": [dict(w="noise", f=1400, f2=140, d=0.3, v=0.55),
              dict(w="square", f=210, f2=70, d=0.26, v=0.32, at=0, duty=0.3)],
    "fizzle": [dict(w="noise", f=6000, f2=1200, d=0.45, v=0.28), dict(w="tri", f=420, f2=140, d=0.45, v=0.25, at=0)],
    "lamp": [dict(w="noise", f=4200, f2=900, d=0.12, v=0.22), dict(w="tri", f=784, d=0.08, v=0.32),
             dict(w="tri", f=1175, d=0.26, v=0.32, r="lin")],
    "night": [dict(w="tri", f=f, d=0.1, v=0.3) for f in (523, 659, 784, 1047, 1319)] +
             [dict(w="tri", f=1568, d=0.6, v=0.34, vib=(6, 0.2), r="lin")],
    "coin": [dict(w="square", f=1319, d=0.05, v=0.22, duty=0.25), dict(w="square", f=1760, d=0.12, v=0.22, duty=0.25)],
    "cat": [dict(w="sine", f=700, f2=1150, d=0.12, v=0.3, vib=(9, 0.4)), dict(w="sine", f=1100, f2=640, d=0.2, v=0.3)],
    "home": [dict(w="tri", f=988, d=0.07, v=0.3), dict(w="tri", f=1319, d=0.07, v=0.3),
             dict(w="sine", f=900, f2=1300, d=0.18, v=0.3, vib=(9, 0.3))],
    "tick": [dict(w="square", f=1250, d=0.02, v=0.12, duty=0.2)],
    "bell": [dict(w="tri", f=1568, d=0.22, v=0.26, vib=(14, 0.1)), dict(w="tri", f=1568, d=0.3, v=0.2, at=0.28)],
    "halt": [dict(w="square", f=440, f2=330, d=0.15, v=0.26, duty=0.3)],
    "extra": [dict(w="square", f=f, d=0.06, v=0.25, duty=0.25) for f in (784, 988, 1175, 1568)],
    "over": [dict(w="tri", f=392, d=0.18, v=0.32), dict(w="tri", f=330, d=0.18, v=0.32),
             dict(w="tri", f=262, d=0.5, v=0.32, r="lin")],
    "menu": [dict(w="tri", f=660, d=0.025, v=0.2)],
    "start": [dict(w="square", f=523, d=0.05, v=0.3, duty=0.25), dict(w="square", f=784, d=0.12, v=0.3, duty=0.25)],
    "pause": [dict(w="tri", f=523, f2=392, d=0.07, v=0.22)],
    "sound_on": [dict(w="tri", f=440, d=0.06, v=0.35), dict(w="tri", f=880, d=0.12, v=0.35)],
})

HELP = [
    "LAMPWALK - keys",
    "",
    "W A S D / arrows      hop (one lamplighter: either set)",
    "Two lamplighters      left W A S D, right the arrow keys",
    "Esc / P               pause     ? help     V view     M sound",
    "",
    "Hop to one of the five lamps on the promenade to light it.",
    "Streets and tram lines: keep out of the way of the traffic.",
    "The canal: ride barges, rafts and crates - the water drowns.",
    "Crates and cracked ice floes sink for a moment: watch them wobble.",
    "Lock gates open under your feet; the piers between them hold.",
    "The swing bridge turns away now and then.",
    "The nightwatchman stops you for a word: it costs time.",
    "The oil lasts one crossing. Coins +50, the cat to a lamp +200.",
]


def hsh(x, y, s=0):
    n = (x * 374761393 + y * 668265263 + s * 1442695041) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffff) / 65535.0


# =============================================================================================
# The town: lanes with things that move at a steady speed (so every moment can be computed ahead)
# =============================================================================================
class Mover:
    __slots__ = ("off", "len", "kind", "sink", "seed")

    def __init__(self, off, length, kind, sink=None, seed=0):
        self.off, self.len, self.kind, self.sink, self.seed = off, length, kind, sink, seed


class Lane:
    def __init__(self, kind, v=0.0, P=GW + 12.0):
        self.kind, self.v = kind, v
        self.P, self.pad = P, (P - GW) / 2.0
        self.movers = []
        self.gates = []            # (cols, phase, cycle, open seconds)
        self.gate_of = {}
        self.bridge = None         # (col, phase, cycle, open seconds)
        self.watch = None          # (x0, x1, speed, phase)
        self.vkind = ""

    def set_period(self, P):
        self.P, self.pad = P, (P - GW) / 2.0

    def at(self, m, t):
        return (m.off + self.v * t) % self.P - self.pad

    def sunk(self, m, t):
        """0 afloat, 1 wobbling (still safe), 2 under."""
        if m.sink is None:
            return 0
        u = (t + m.sink) % SINK_CYC
        return 0 if u < 5.0 else 1 if u < 6.0 else 2

    def sink_level(self, m, t):
        if m.sink is None:
            return 0.0
        u = (t + m.sink) % SINK_CYC
        if u < 5.0:
            return 0.0
        if u < 6.0:
            return (u - 5.0) * 0.45
        if u < 7.3:
            return 1.0
        return (SINK_CYC - u) / 0.3

    def gate_open(self, i, t):
        cols, ph, cyc, ol = self.gates[i]
        return (t + ph) % cyc < ol

    def gate_state(self, i, t):
        """How far the gate is open: 0 shut, 1 open (with a short swing between), and a warning flag."""
        cols, ph, cyc, ol = self.gates[i]
        u = (t + ph) % cyc
        if u < ol:
            return min(1.0, u / 0.3, (ol - u) / 0.3), False
        return 0.0, u > cyc - 0.9

    def bridge_closed(self, t):
        col, ph, cyc, ol = self.bridge
        return (t + ph) % cyc >= ol

    def bridge_swing(self, t):
        """0 = across the canal (walkable), 1 = turned away."""
        col, ph, cyc, ol = self.bridge
        u = (t + ph) % cyc
        if u < ol:
            return min(1.0, u / 0.45, (ol - u) / 0.45)
        return 0.0

    def watch_x(self, t):
        x0, x1, sp, ph = self.watch
        span = x1 - x0
        u = (t * sp + ph) % (2 * span)
        return (x0 + u, 1) if u < span else (x0 + 2 * span - u, -1)


STREET_KINDS = {  # lengths, speed range (tiles per second), gap range
    "cart": ((2,), (1.0, 1.3), (2.6, 6.0)),
    "carriage": ((3,), (1.5, 1.9), (3.0, 7.0)),
    "bike": ((1,), (2.2, 2.7), (2.4, 5.0)),
    "dray": ((3,), (0.8, 1.0), (2.6, 5.0)),
}
WATER_KINDS = {
    "barge": ((4, 5), (0.7, 1.0), (1.6, 3.0)),
    "raft": ((2, 3), (1.1, 1.45), (1.5, 2.8)),
    "crates": ((2, 3), (0.9, 1.2), (1.3, 2.4)),
}


def fill(lane, rnd, lens, kind, gap, sinkp=0.0):
    """Movers around the lane's loop, then the loop closed so the last gap is as random as the others."""
    need = GW + 2 * max(lens) + 3
    pos = rnd.uniform(0, 2)
    while True:
        L = rnd.choice(lens)
        sink = rnd.uniform(0, SINK_CYC) if rnd.random() < sinkp else None
        lane.movers.append(Mover(pos, L, kind, sink, rnd.randrange(1 << 16)))
        pos += L + rnd.uniform(*gap)
        if pos >= need:
            break
    lane.set_period(pos)


def make_night(n, diff, seed):
    """The eleven lanes of night n (rows 2 to 12) and its weather."""
    rnd = random.Random(seed * 7919 + n * 104729)
    weather = WEATHERS[(n - 1) % len(WEATHERS)]
    p = DIFF[diff]
    sp = p["speed"] * min(1.85, 1.0 + 0.09 * (n - 1))
    gk = p["gap"] * max(0.8, 1.0 - 0.02 * (n - 1))
    plan = PLANS[(n - 1) % len(PLANS)]
    lanes = [None] * GH
    street_kinds = ["cart", "bike", "carriage", "dray", "cart", "carriage", "bike"]
    rnd.shuffle(street_kinds)
    water_kinds = ["barge", "raft", "crates", "barge", "raft", "crates"]
    rnd.shuffle(water_kinds)
    d = rnd.choice((-1, 1))
    watch_done = False
    for i, kind in enumerate(plan):
        row = 12 - i
        d = -d
        if kind == "street":
            vk = street_kinds.pop()
            lens, sr, gap = STREET_KINDS[vk]
            ln = Lane("street", d * rnd.uniform(*sr) * sp)
            fill(ln, rnd, lens, vk, (gap[0] * gk, gap[1] * gk))
            ln.vkind = vk
        elif kind == "tram":
            L = rnd.choice((5, 6))
            ln = Lane("tram", d * rnd.uniform(3.0, 3.6) * sp)
            ln.movers.append(Mover(0.0, L, "tram", None, rnd.randrange(1 << 16)))
            ln.set_period(GW + 2 * L + rnd.uniform(26, 34))
        elif kind == "walk":
            ln = Lane("walk")
            if n >= 2 and not watch_done and rnd.random() < 0.8:
                x0 = rnd.randint(0, 5)
                ln.watch = (float(x0), float(min(GW - 1, x0 + rnd.randint(5, 9))), 0.55 * sp, rnd.uniform(0, 10))
                watch_done = True
        elif kind in ("water", "bridge"):
            vk = water_kinds.pop() if kind == "water" else "raft"
            lens, sr, gap = WATER_KINDS[vk]
            if kind == "bridge":
                gap = (gap[0] + 1.5, gap[1] + 3.0)
            ln = Lane(kind, d * rnd.uniform(*sr) * min(1.5, sp))
            fill(ln, rnd, lens, "floe" if weather == "ice" else vk, gap,
                 sinkp=0.5 if vk == "crates" else 0.35 if weather == "ice" and vk == "raft" else 0.0)
            ln.vkind = vk
            if kind == "bridge":
                ln.bridge = (rnd.randint(3, 11), rnd.uniform(0, 7), rnd.uniform(6.0, 7.5) / math.sqrt(sp), 2.6)
        else:          # lock: stone piers with gates between them
            ln = Lane("lock")
            for cols in ((0,), (2, 3, 4), (6, 7, 8), (10, 11, 12), (14,)):
                ln.gate_of.update({c: len(ln.gates) for c in cols})
                ln.gates.append((cols, rnd.uniform(0, 8), rnd.uniform(5.0, 6.6) / math.sqrt(sp), 2.3))
        lanes[row] = ln
    return lanes, weather


def make_houses(seed, n):
    rnd = random.Random(seed * 31 + n)
    out, x = [], -3.0
    tints = ((150, 104, 80), (176, 150, 110), (120, 130, 150), (160, 90, 76), (186, 170, 140), (110, 120, 104))
    while x < GW + 3:
        w = rnd.choice((2.0, 2.5, 3.0))
        out.append((x, w, rnd.choice(tints), rnd.randrange(1 << 16), rnd.uniform(0.45, 0.85)))
        x += w
    return out


def window_cells(house):
    """The windows of a house: (u0, u1, v0, v1, lit) in tile units (v within row 0)."""
    x0, w, col, s, roofh = house
    out = []
    n = max(1, int(w / 0.75))
    for i in range(n):
        u0 = x0 + (i + 0.5) * w / n - 0.14
        lit = hsh(s, i, 3) < 0.5
        out.append((u0, u0 + 0.28, 0.2, 0.5, lit))
        if hsh(s, i, 9) < 0.45:
            out.append((u0, u0 + 0.28, 0.62, 0.92, hsh(s, i, 4) < 0.55))
    return out


# =============================================================================================
# The game
# =============================================================================================
class Lighter:
    def __init__(self, idx, col, lives, oil):
        self.idx, self.col0, self.lives, self.oil_max = idx, col, lives, oil
        self.score, self.lamps, self.night_lamps = 0, 0, 0
        self.out = False
        self.next_extra = EXTRA_AT
        self.pilot = None
        self.think = 0.0
        self.hface = 1
        self.respawn()

    def respawn(self):
        self.row, self.x = START_ROW, float(self.col0)
        self.hop, self.queue, self.face = None, None, 0
        self.oil = self.oil_max
        self.best = START_ROW
        self.dead, self.cause = 0.0, None
        self.stun = self.stun_cool = 0.0
        self.cat = False
        self.light_t = 0.0
        self.tick = 99

    @property
    def alive(self):
        return not self.out and self.dead <= 0 and self.light_t <= 0

    def draw_pos(self):
        """(row as a float, x, lift) for drawing: hops move smoothly with a little arc."""
        if self.hop:
            fr, fx, tr, tx, p = self.hop
            p = min(1.0, p)
            return fr + (tr - fr) * p, fx + (tx - fx) * p, math.sin(p * math.pi) * 0.28
        return float(self.row), self.x, 0.0


class Game:
    def __init__(self, diff="normal", players=1, seed=None, demo=False, auto=False, night=1):
        self.diff = diff
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.rnd = random.Random(self.seed)
        self.demo, self.auto = demo, auto
        p = DIFF[diff]
        cols = (GW // 2,) if players == 1 else (5, 9)
        self.players = [Lighter(i, c, p["lives"], p["oil"]) for i, c in enumerate(cols)]
        self.night = night
        self.t = self.lt = 0.0
        self.state, self.state_t = "play", 0.0
        self.paused = self.help = False
        self.particles, self.pops = [], []
        self.coin, self.coin_t = None, 6.0
        self.cat, self.cat_t = None, 10.0
        self.best = 0
        self.setup_night()

    def sfx(self, name, vol=1.0):
        if not self.demo:
            SND.play(name, vol=vol)

    def setup_night(self):
        self.lanes, self.weather = make_night(self.night, self.diff, self.seed)
        self.houses = make_houses(self.seed, self.night)
        self.lamps = [False] * len(LAMP_COLS)
        self.lit_at = [-9.0] * len(LAMP_COLS)
        self.lt = 0.0
        self.banner_t = 3.0
        self.coin, self.cat = None, None
        self.coin_t, self.cat_t = 6.0, self.rnd.uniform(8, 16)
        for pl in self.players:
            pl.night_lamps = 0
            if not pl.out:
                pl.respawn()

    def kind(self, row):
        if row <= 0:
            return "house"
        if row == LAMP_ROW:
            return "prom"
        if row >= START_ROW:
            return "start"
        return self.lanes[row].kind

    def ground(self, row):
        return row <= LAMP_ROW or row >= START_ROW or self.lanes[row].kind in GROUND

    # --- what a place means at a moment (shared by the game and the pilot) ---------------------
    def status(self, row, x, t, strict=False):
        """('ok', drift speed) or ('hit' | 'drown' | 'swept' | 'watch', 0) for a lamplighter at (row, x)."""
        if row >= START_ROW or row <= LAMP_ROW:
            return "ok", 0.0
        ln = self.lanes[row]
        cx = x + 0.5
        k = ln.kind
        if k in ("street", "tram"):
            mg = 0.34 if strict else 0.2
            for m in ln.movers:
                mx = ln.at(m, t)
                if mx - mg < cx < mx + m.len + mg:
                    return "hit", 0.0
            return "ok", 0.0
        if k == "walk":
            if ln.watch:
                wx, _ = ln.watch_x(t)
                if abs(cx - wx - 0.5) < (0.95 if strict else 0.62):
                    return "watch", 0.0
            return "ok", 0.0
        if k == "lock":
            g = ln.gate_of.get(int(math.floor(cx)))
            if g is not None and (ln.gate_open(g, t) or strict and ln.gate_open(g, t + 0.25)):
                return "drown", 0.0
            return "ok", 0.0
        edge = 0.25 if strict else 0.05
        if cx < edge or cx > GW - edge:
            return "swept", 0.0
        if ln.bridge and ln.bridge_closed(t) and abs(cx - ln.bridge[0] - 0.5) < 0.55 and \
                (not strict or ln.bridge_closed(t + 0.3)):
            return "ok", 0.0
        e = 0.16 if strict else 0.08
        for m in ln.movers:
            mx = ln.at(m, t)
            if mx + e < cx < mx + m.len - e and ln.sunk(m, t) < 2 and (not strict or ln.sunk(m, t + 0.35) < 2):
                return "ok", ln.v
        return "drown", 0.0

    def hop_target(self, row, x, d):
        dx, dy = DIRS[d]
        if dy:
            tr = row + dy
            if tr > START_ROW or tr < LAMP_ROW:
                return None
            if tr == LAMP_ROW:
                c = int(round(x))
                if abs(c - x) > 0.3 or c not in LAMP_COLS or self.lamps[LAMP_COLS.index(c)]:
                    return None
                return tr, float(c)
            return tr, x
        tx = x + dx
        if self.ground(row):
            tx = float(round(tx))
            if tx < 0 or tx > GW - 1:
                return None
        elif tx < -0.3 or tx > GW - 0.7:
            return None
        return row, tx

    def landing(self, row, x, t):
        if self.ground(row):
            return row, float(clamp(round(x), 0, GW - 1))
        ln = self.lanes[row]
        if ln.bridge and ln.bridge_closed(t) and abs(x - ln.bridge[0]) < 0.55:
            return row, float(ln.bridge[0])
        return row, x

    def sim(self, row, x, t, a):
        """The pilot's look ahead: where an action leads, 'goal' for a lamp, None if it is unsafe."""
        if a == WAIT:
            st, v = self.status(row, x, t, True)
            if st != "ok":
                return None
            for f in (0.5, 1.0):
                if self.status(row, x + v * HOP * f, t + HOP * f, True)[0] != "ok":
                    return None
            return row, x + v * HOP
        tgt = self.hop_target(row, x, a)
        if tgt is None:
            return None
        tr, tx = self.landing(tgt[0], tgt[1], t + HOP)
        if tr == LAMP_ROW:
            return "goal"
        if self.lanes[tr] is not None and self.lanes[tr].kind in ("street", "tram"):
            if self.status(tr, tx, t + HOP * 0.5, True)[0] != "ok":
                return None
        for f in (1.0, 1.6):
            st, v = self.status(tr, tx + (f - 1.0) * HOP * self.status(tr, tx, t + HOP)[1], t + HOP * f, True)
            if st != "ok":
                return None
        return tr, tx

    # --- one frame -------------------------------------------------------------------------------
    def update(self, dt):
        if self.paused:
            return
        self.t += dt
        self.state_t += dt
        self.particles = [p for p in self.particles if p[4] > 0]
        for p in self.particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += p[7] * dt
            p[4] -= dt
        self.pops = [p for p in self.pops if p[3] > self.t]
        if self.state == "over":
            return
        prev = self.lt
        self.lt += dt
        self.banner_t -= dt
        if self.state == "clear":
            if self.state_t > 3.4:
                self.night += 1
                self.state, self.state_t = "play", 0.0
                self.setup_night()
            return
        self.bells(prev)
        self.items(dt)
        for pl in self.players:
            self.step_player(pl, dt)
            if self.state != "play":
                break
        if all(pl.out for pl in self.players):
            self.state, self.state_t = "over", 0.0
            self.sfx("over")

    def bells(self, prev):
        for ln in self.lanes:
            if ln is None or ln.kind != "tram":
                continue
            for m in ln.movers:
                a, b = ln.at(m, prev), ln.at(m, self.lt)
                if ln.v > 0 and b > a and a + m.len < -3.0 <= b + m.len or ln.v < 0 and b < a and a > GW + 3.0 >= b:
                    self.sfx("bell", 0.8)

    def items(self, dt):
        t = self.t
        if self.coin and self.coin[2] < t:
            self.coin = None
        if self.coin is None:
            self.coin_t -= dt
            if self.coin_t <= 0:
                rows = [r for r in range(2, START_ROW) if self.lanes[r].kind in ("street", "walk", "lock")]
                r = self.rnd.choice(rows)
                if self.lanes[r].kind == "lock":
                    c = self.rnd.choice((1, 5, 9, 13))
                else:
                    c = self.rnd.randrange(GW)
                self.coin = [r, c, t + 9.0]
                self.coin_t = self.rnd.uniform(8, 14)
        if self.cat and (self.cat[3] < t or self.cat_x() is None):
            self.cat = None
        if self.cat is None and not any(pl.cat for pl in self.players):
            self.cat_t -= dt
            if self.cat_t <= 0:
                self.cat_t = self.rnd.uniform(14, 24)
                opts = []
                for r in range(2, START_ROW):
                    ln = self.lanes[r]
                    if ln.kind in ("water", "bridge"):
                        for i, m in enumerate(ln.movers):
                            x = ln.at(m, self.lt)
                            if m.len >= 2 and m.sink is None and (x > GW + 0.5 or x + m.len < -0.5):
                                opts.append((r, i))
                if opts:
                    r, i = self.rnd.choice(opts)
                    m = self.lanes[r].movers[i]
                    self.cat = [r, i, self.rnd.uniform(0.3, m.len - 0.8), t + 32.0]

    def cat_x(self):
        r, i, off, _ = self.cat
        ln = self.lanes[r]
        if i >= len(ln.movers):
            return None
        return ln.at(ln.movers[i], self.lt) + off

    def step_player(self, pl, dt):
        if pl.out:
            return
        if pl.light_t > 0:
            pl.light_t -= dt
            if pl.light_t <= 0:
                pl.respawn()
            return
        if pl.dead > 0:
            pl.dead -= dt
            if pl.dead <= 0:
                if pl.lives > 0:
                    pl.respawn()
                else:
                    pl.out = True
            return
        pl.stun = max(0.0, pl.stun - dt)
        pl.stun_cool = max(0.0, pl.stun_cool - dt)
        pl.oil -= dt
        if not self.auto and pl.pilot is None and pl.oil < 8 and int(pl.oil) != pl.tick:
            pl.tick = int(pl.oil)
            self.sfx("tick", 0.7)
        if pl.oil <= 0:
            self.die(pl, "oil")
            return
        if pl.hop:
            h = pl.hop
            h[4] += dt / HOP
            p = min(1.0, h[4])
            pl.x = h[1] + (h[3] - h[1]) * p
            if p >= 1.0:
                self.land(pl)
                return
            if p >= 0.5 and self.status(h[2], pl.x, self.lt)[0] == "hit":
                pl.row = h[2]
                self.die(pl, "hit")
            return
        if pl.stun <= 0:
            d = None
            if pl.pilot is not None:
                pl.think -= dt
                if pl.think <= 0:
                    d = pl.pilot.decide(self, pl)
                    if d == WAIT:
                        pl.think = HOP * 0.5
                        d = None
            elif pl.queue is not None:
                d, pl.queue = pl.queue, None
            if d is not None and self.start_hop(pl, d):
                return
        st, v = self.status(pl.row, pl.x, self.lt)
        if v:
            pl.x += v * dt
            st, _ = self.status(pl.row, pl.x, self.lt)
        self.react(pl, st)
        if pl.alive:
            self.pickups(pl)

    def press(self, pl, d):
        """A key for a lamplighter: hop now, or remember it for the end of the hop under way."""
        if not pl.alive or self.state != "play":
            return
        if pl.hop or pl.stun > 0:
            pl.queue = d
            return
        self.start_hop(pl, d)

    def start_hop(self, pl, d):
        tgt = self.hop_target(pl.row, pl.x, d)
        pl.face = d
        if d in (1, 3):
            pl.hface = -1 if d == 1 else 1
        if tgt is None:
            if pl.pilot is None:
                self.sfx("bump", 0.6)
            return False
        pl.hop = [pl.row, pl.x, tgt[0], tgt[1], 0.0]
        if pl.pilot is None:
            self.sfx("hop", 0.6)
        return True

    def land(self, pl):
        fr, fx, tr, tx, _ = pl.hop
        pl.hop = None
        pl.row, pl.x = self.landing(tr, tx, self.lt)
        if pl.row == LAMP_ROW:
            self.light_lamp(pl)
            return
        if pl.row < pl.best:
            pl.best = pl.row
            self.add(pl, 10)
        self.react(pl, self.status(pl.row, pl.x, self.lt)[0])
        if pl.alive:
            self.pickups(pl)

    def react(self, pl, st):
        if st in ("hit", "drown", "swept"):
            self.die(pl, st)
        elif st == "watch" and pl.stun_cool <= 0:
            pl.stun, pl.stun_cool = 1.3, 3.2
            pl.queue = None
            self.pops.append(["Halt! A word...", pl.x + 0.5, pl.row - 0.3, self.t + 1.3, (220, 220, 255)])
            self.sfx("halt")

    def pickups(self, pl):
        if self.coin and self.coin[0] == pl.row and abs(self.coin[1] - pl.x) < 0.5:
            self.add(pl, 50)
            self.pops.append(["+50", self.coin[1] + 0.5, pl.row - 0.2, self.t + 1.0, GOLD])
            self.burst(self.coin[1] + 0.5, pl.row + 0.5, GOLD, 8)
            self.coin = None
            self.sfx("coin")
        if self.cat and self.cat[0] == pl.row:
            cx = self.cat_x()
            if cx is not None and abs(cx - 0.25 - pl.x) < 0.6:
                pl.cat = True
                self.cat = None
                self.pops.append(["the harbour cat!", pl.x + 0.5, pl.row - 0.3, self.t + 1.3, CAT])
                self.sfx("cat")

    def add(self, pl, pts):
        pl.score += pts
        while pl.score >= pl.next_extra:
            pl.lives += 1
            pl.next_extra += 10000
            self.pops.append(["+1 life", GW / 2, START_ROW - 0.5, self.t + 1.6, (255, 160, 160)])
            self.sfx("extra")

    def die(self, pl, cause):
        pl.dead, pl.cause = 1.5, cause
        pl.lives -= 1
        pl.hop, pl.queue = None, None
        pl.cat = False
        cx, cy = pl.x + 0.5, pl.row + 0.5
        if cause in ("drown", "swept"):
            self.burst(cx, cy, (170, 210, 240), 16, up=2.2)
            self.sfx("splash")
        elif cause == "hit":
            self.burst(cx, cy, (255, 220, 150), 14, up=2.6)
            self.sfx("crash")
        else:
            self.burst(cx, cy - 0.6, (150, 150, 160), 10, up=0.8, grav=-1.0)
            self.sfx("fizzle")

    def burst(self, x, y, c, n, up=2.0, grav=6.0):
        for _ in range(n):
            a = self.rnd.uniform(0, 2 * math.pi)
            s = self.rnd.uniform(0.6, 2.2)
            life = self.rnd.uniform(0.4, 0.9)
            self.particles.append([x, y, math.cos(a) * s, math.sin(a) * s - up, life, life, c, grav])

    def light_lamp(self, pl):
        i = LAMP_COLS.index(int(round(pl.x)))
        self.lamps[i] = True
        self.lit_at[i] = self.t
        pl.lamps += 1
        pl.night_lamps += 1
        pts = 50 + int(pl.oil) * 5
        self.pops.append(["+%d" % pts, pl.x + 0.5, 1.6, self.t + 1.4, GOLD])
        if pl.cat:
            pts += 200
            pl.cat = False
            self.pops.append(["the cat is home +200", pl.x + 0.5, 2.4, self.t + 1.8, CAT])
            self.sfx("home")
        self.add(pl, pts)
        self.burst(pl.x + 0.5, 0.95, FLAME, 18, up=1.6, grav=3.0)
        self.sfx("lamp")
        pl.light_t = 0.8
        pl.hop = pl.queue = None
        if all(self.lamps):
            self.state, self.state_t = "clear", 0.0
            bonus = 250 * self.night
            live = [p for p in self.players if not p.out]
            for p in live:
                self.add(p, bonus)
            if len(live) > 1:
                top = max(p.night_lamps for p in live)
                for p in live:
                    if p.night_lamps == top:
                        self.add(p, 250)
            self.sfx("night")


# =============================================================================================
# The pilot: looks a few hops ahead through the moving town (every lane is a clock) and takes the
# safest way towards the nearest dark lamp
# =============================================================================================
class Pilot:
    def __init__(self, depth=7, beam=26):
        self.depth, self.beam = depth, beam

    def decide(self, g, pl):
        unlit = [c for c, l in zip(LAMP_COLS, g.lamps) if not l]
        if not unlit:
            return WAIT
        others = [p.x for p in g.players if p is not pl and p.alive]
        tc = min(unlit, key=lambda c: abs(c - pl.x) + (2.5 if any(abs(c - o) < 1.5 for o in others) else 0) + 0.01 * c)
        t0 = g.lt
        frontier = [(pl.row, pl.x, None)]
        last = None
        for d in range(self.depth):
            t = t0 + d * HOP
            nxt = {}
            for row, x, first in frontier:
                for a in (0, 1, 3, WAIT, 2):
                    r = g.sim(row, x, t, a)
                    if r is None:
                        continue
                    f = a if first is None else first
                    if r == "goal":
                        return f
                    key = (r[0], int(round(r[1] * 3)))
                    if key not in nxt:
                        nxt[key] = (r[0], r[1], f)
            if not nxt:
                break

            def h(n):
                row, x, _ = n
                return row * 10 + abs(x - tc) * (1.8 if row <= 4 else 0.5)
            frontier = sorted(nxt.values(), key=h)[:self.beam]
            last = frontier
        if not last:
            return WAIT
        return last[0][2]


# =============================================================================================
# Drawing: a lit town at any size. The background (albedo times light) is built once per night and lamp;
# everything that moves is drawn in tile units, so a bigger window shows finer detail, never more town.
# =============================================================================================
def layout(cols, rows, hud=True):
    PW, PH = cols, rows * 2
    top = 2 if hud else 0
    T = min(PW // GW, (PH - top) // GH)
    if T < 2:
        raise ValueError("too small for the town")
    TX = min(PW // GW, int(T * 1.3 + 0.5))       # tiles a little wider than tall: the town fills the window better
    ox = (PW - GW * TX) // 2
    oy = top + (PH - top - GH * T) // 2
    return T, TX, ox, oy


def cobble(u, v, r, T, lo, hi, s=0):
    sv = v * 3.0
    sr = int(sv)
    fy = sv - sr
    su = u * 3.0 + (sr % 2) * 0.5 + r * 0.37
    sc = math.floor(su)
    fx = su - sc
    c = mix(lo, hi, hsh(int(sc), sr + r * 7, 3 + s))
    if T >= 6:
        if fx < 0.13 or fy < 0.15:
            return shade(lo, 0.55)
        if fy < 0.42 and fx < 0.62:
            return shade(c, 1.13)
        if fy > 0.8 or fx > 0.88:
            return shade(c, 0.8)
        return c
    return shade(c, 0.9 + 0.2 * hsh(int(u * T), int(v * T), r))


def flags(u, v, r, T, lo, hi):
    su, sv = u * 1.5 + (int(v * 1.5) % 2) * 0.5, v * 1.5
    fx, fy = su - math.floor(su), sv - math.floor(sv)
    c = mix(lo, hi, hsh(int(math.floor(su)), int(sv) + r * 5, 7))
    if T >= 5 and (fx < 0.06 or fy < 0.08):
        return shade(lo, 0.6)
    if T >= 8:
        c = shade(c, 0.94 + 0.12 * hsh(int(u * T * 2), int(v * T * 2), r))
    return c


def water(u, v, r, T, weather, t=0):
    if weather == "ice":
        base = mix((26, 46, 66), (38, 62, 84), v)
        n = hsh(int(u * T * 0.7), int(v * T), r)
        c = shade(base, 0.9 + 0.22 * n)
        if hsh(int(u * T), int(v * T), r + 11) > 0.97:
            c = mix(c, (200, 220, 240), 0.5)
        return c
    base = mix((16, 40, 62), (24, 58, 84), v)
    yy = int(v * T)
    n = hsh(int((u * T + yy * 7) / 4), yy, r + 9)
    return shade(base, 0.86 + 0.24 * n)


def build_albedo(g, W, H, T, TX, ox, oy):
    """What every pixel of the town is made of (lit fully): cobbles, flags, rails, water, piers, houses."""
    wet = g.weather == "rain"
    ice = g.weather == "ice"
    out = []
    us = [(X - ox) / TX for X in range(W)]
    house_of = []
    for u in us:
        h = None
        for hs in g.houses:
            if hs[0] <= u < hs[0] + hs[1]:
                h = hs
                break
        house_of.append(h)
    wins = {}
    for hs in g.houses:
        wins[hs[3]] = window_cells(hs)
    sky_rnd = random.Random(g.seed + g.night)
    for Y in range(H):
        rf = (Y - oy) / T
        r = int(math.floor(rf))
        v = rf - r
        line = []
        if r < 0:      # above the town: roofs against the dusk sky
            for X in range(W):
                u = us[X]
                h = house_of[X]
                c = mix((40, 36, 70), (18, 18, 40), clamp(-rf / 4, 0, 1))
                if sky_rnd.random() < 0.012:
                    c = mix(c, (220, 220, 255), sky_rnd.uniform(0.3, 0.8))
                if h:
                    hu = (u - h[0]) / h[1]
                    peak = h[4] * (1 - abs(hu - 0.5) * 2) + 0.15
                    if -rf < peak:
                        c = shade(mix(h[2], (60, 40, 40), 0.55), 0.8)
                        if T >= 6 and int((rf * T) % 3) == 0:
                            c = shade(c, 0.8)
                    elif -rf < peak + 0.35 and abs(hu - 0.72) < 0.06:
                        c = (52, 40, 38)        # a chimney
                line.append(c)
            out.append(line)
            continue
        if r >= GH:
            for X in range(W):
                line.append(cobble(us[X], v + r, r, T, (34, 30, 34), (58, 52, 54)))
            out.append(line)
            continue
        kind = g.kind(r)
        ln = g.lanes[r] if 2 <= r <= 12 else None
        up = g.kind(r - 1) if r > 0 else "house"
        down = g.kind(r + 1) if r < GH - 1 else "start"
        for X in range(W):
            u = us[X]
            if kind == "house":
                h = house_of[X]
                c = (60, 50, 60)
                if h:
                    c = h[2]
                    if T >= 6:
                        bx = (u * 4 + (int(v * 8) % 2) * 0.5)
                        if (v * 8) % 1 < 0.14 or bx % 1 < 0.06:
                            c = shade(c, 0.82)
                    c = shade(c, 0.92 + 0.12 * hsh(int(u * T), int(v * T), 5))
                    if v < 0.07:
                        c = shade(c, 1.25)                 # the cornice
                    for (u0, u1, v0, v1, lit) in wins[h[3]]:
                        if u0 <= u < u1 and v0 <= v < v1:
                            if T >= 7 and (abs(u - (u0 + u1) / 2) < 0.5 / T or abs(v - (v0 + v1) / 2) < 0.5 / T):
                                c = (60, 44, 34)           # the window cross
                            else:
                                c = LIT_WIN if lit else (34, 44, 66)
                            break
                    if abs(u - h[0]) < 0.6 / T:
                        c = shade(c, 0.6)
            elif kind == "prom":
                c = flags(u, v, r, T, (92, 84, 86), (124, 114, 110))
                cu = u - math.floor(u)
                col = int(math.floor(u))
                if v > 0.9:
                    c = (70, 66, 70)                          # the kerb
                if 0 <= col < GW and col in LAMP_COLS:
                    if abs(cu - 0.5) < max(0.06, 0.6 / T) and v > 0.1:
                        c = (30, 32, 40)                      # the lamp post
                    elif abs(cu - 0.5) < 0.2 and v > 0.8:
                        c = (44, 46, 56)                      # its foot
                elif 0.34 < v < 0.4 or 0.74 < v < 0.79 or (0.34 < v < 0.79 and (u * 4) % 1 < 0.18):
                    c = (30, 30, 38)                          # the iron railing
            elif kind == "start":
                c = cobble(u, v, r, T, (70, 60, 56), (104, 92, 84), 1)
                if v < 0.08:
                    c = (96, 90, 92)
            elif kind == "street":
                c = cobble(u, v, r, T, (56, 54, 62), (88, 84, 92))
                if T >= 5 and (v < 0.05 or v > 0.95):
                    c = shade(c, 0.7)
            elif kind == "tram":
                c = cobble(u, v, r, T, (60, 56, 60), (90, 84, 88))
                for rv in (0.36, 0.74):
                    if abs(v - rv) < max(0.04, 0.5 / T):
                        c = STEEL if v < rv or T < 6 else (110, 114, 124)
                    elif T >= 8 and 0 < v - rv < 1.5 / T:
                        c = (30, 28, 32)
            elif kind == "walk":
                c = flags(u, v, r, T, (96, 92, 98), (128, 122, 124))
                if v < 0.1 or v > 0.9:
                    c = (110, 106, 110) if T < 6 or (v < 0.1 and v > 0.03) or (v > 0.9 and v < 0.97) else (70, 68, 74)
            elif kind == "lock":
                col = int(math.floor(u))
                if 0 <= col < GW and col not in ln.gate_of:
                    sv = v * 2
                    su = u * 2 + (int(sv) % 2) * 0.5
                    c = mix((90, 86, 80), (120, 112, 100), hsh(int(su), int(sv) + r, 2))
                    if T >= 6 and ((su % 1) < 0.07 or (sv % 1) < 0.08):
                        c = (60, 56, 52)
                    if abs(u - col) < 0.6 / T or abs(u - col - 1) < 0.6 / T:
                        c = shade(c, 0.7)
                else:
                    c = water(u, v, r, T, g.weather)
            else:       # water, bridge
                c = water(u, v, r, T, g.weather)
            if kind in ("water", "bridge", "lock"):
                if up not in ("water", "bridge", "lock") and v < 0.13:
                    c = mix((70, 70, 66), (96, 92, 84), hsh(int(u * 2), r, 4)) if v < 0.09 else (48, 60, 46)
                elif down not in ("water", "bridge", "lock") and v > 0.9:
                    c = (52, 62, 58) if v < 0.94 else mix((70, 70, 66), (96, 92, 84), hsh(int(u * 2), r, 6))
            if wet and kind in ("street", "tram", "walk", "start", "prom"):
                c = shade(mix(c, (40, 50, 70), 0.25), 0.9)
            if ice and kind in ("street", "tram", "walk", "start", "prom", "lock"):
                c = mix(c, (200, 214, 236), 0.12 + 0.12 * hsh(int(u * T), int(v * T), 21))
            if u < 0 or u >= GW:
                dist = -u if u < 0 else u - GW
                c = shade(c, max(0.12, 0.42 - dist * 0.09))
            line.append(c)
        out.append(line)
    return out


def light_sources(g, T, TX, ox, oy):
    src = []
    for i, c in enumerate(LAMP_COLS):
        if g.lamps[i]:
            src.append((ox + (c + 0.5) * TX, oy + 1.0 * T, 3.8 * T, 1.15))
    for hs in g.houses:
        for (u0, u1, v0, v1, lit) in window_cells(hs):
            if lit and -1 < u0 < GW + 1:
                src.append((ox + (u0 + u1) / 2 * TX, oy + (v0 + v1) / 2 * T, 1.0 * T, 0.5))
    for r in range(2, START_ROW):
        if g.lanes[r].kind == "walk":
            src.append((ox - 0.4 * TX, oy + (r + 0.4) * T, 2.8 * T, 0.75))
            src.append((ox + (GW + 0.4) * TX, oy + (r + 0.4) * T, 2.8 * T, 0.75))
    src.append((ox + GW / 2 * TX, oy + (GH + 0.3) * T, 3.6 * T, 0.7))
    return src


_ALB, _BG = {}, {}


class Backdrop:
    __slots__ = ("px", "L", "amb")


def background(g, cols, rows, T, TX, ox, oy):
    W, H = cols, rows * 2
    akey = (g.seed, g.night, g.diff, W, H, T, TX, ox, oy)
    alb = _ALB.get(akey)
    if alb is None:
        if len(_ALB) > 6:
            _ALB.clear()
        alb = _ALB[akey] = build_albedo(g, W, H, T, TX, ox, oy)
    key = akey + (tuple(g.lamps),)
    bg = _BG.get(key)
    if bg is not None:
        return bg
    if len(_BG) > 10:
        _BG.clear()
    L = [[0.0] * W for _ in range(H)]
    ys = 0.55 if g.weather == "rain" else 1.0
    for sx, sy, R, s in light_sources(g, T, TX, ox, oy):
        x0, x1 = max(0, int(sx - R)), min(W, int(sx + R) + 1)
        y0, y1 = max(0, int(sy - R / ys)), min(H, int(sy + R / ys) + 1)
        for Y in range(y0, y1):
            dy = (Y + 0.5 - sy) * ys
            Lr = L[Y]
            for X in range(x0, x1):
                d = math.sqrt((X + 0.5 - sx) ** 2 + dy * dy)
                if d < R:
                    Lr[X] += s * (1 - d / R) ** 1.6
    lit = sum(g.lamps)
    amb = 0.4 + 0.07 * lit
    ar, ag, ab = amb * 0.78, amb * 0.86, amb * 1.2
    fog = g.weather == "fog"
    px = []
    for Y in range(H):
        a_row, Lr = alb[Y], L[Y]
        line = []
        for X in range(W):
            a, l = a_row[X], Lr[X]
            r = a[0] * (ar + l * 1.2)
            gg = a[1] * (ag + l * 0.95)
            b = a[2] * (ab + l * 0.62)
            c = (255 if r > 255 else int(r), 255 if gg > 255 else int(gg), 255 if b > 255 else int(b))
            if fog:
                f = 0.5 * (1 - (l if l < 1 else 1))
                c = (int(c[0] + (FOGC[0] - c[0]) * f), int(c[1] + (FOGC[1] - c[1]) * f), int(c[2] + (FOGC[2] - c[2]) * f))
            line.append(c)
        px.append(line)
    bg = Backdrop()
    bg.px, bg.L, bg.amb = px, L, amb
    _BG[key] = bg
    return bg


_GLOW = {}


def glow_table(R):
    R = max(1.0, round(R, 1))
    t = _GLOW.get(R)
    if t is None:
        t = []
        r = int(R) + 1
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                w = 1 - math.hypot(dx, dy) / R
                if w > 0.03:
                    t.append((dx, dy, w * w))
        _GLOW[R] = t
    return t


class Pen:
    """Draws in town tiles (x columns, y rows) onto the canvas, lit by the light where the thing stands."""

    def __init__(self, cv, T, TX, ox, oy, bg, fog=False):
        self.cv, self.P, self.T, self.TX, self.ox, self.oy = cv, cv.px, T, TX, ox, oy
        self.x0, self.x1 = ox, ox + GW * TX
        self.H = cv.H
        self.bg = bg
        self.k = 1.0
        self.fog = fog
        self.f = 0.0
        self.lights = []

    def lit_at(self, x, y):
        """Light the pen with what falls on (x, y) (tile units): ambient, lamps, windows."""
        X, Y = int(self.ox + x * self.TX), int(self.oy + y * self.T)
        l = self.bg.L[clamp(Y, 0, self.H - 1)][clamp(X, 0, self.cv.W - 1)]
        self.k = clamp(0.36 + self.bg.amb * 0.9 + l * 0.7, 0.5, 1.22)
        self.f = 0.45 * (1 - min(1.0, l)) if self.fog else 0.0

    def col(self, c):
        k = self.k
        c = (min(255, int(c[0] * k)), min(255, int(c[1] * k)), min(255, int(c[2] * k)))
        if self.f:
            c = mix(c, FOGC, self.f)
        return c

    def rect(self, x, y, w, h, c, raw=False):
        T, TX, ox, oy = self.T, self.TX, self.ox, self.oy
        a, b = int(ox + x * TX + 0.5), int(ox + (x + w) * TX + 0.5)
        if b <= a:
            if w * TX < 0.34:
                return
            b = a + 1
        c0, c1 = int(oy + y * T + 0.5), int(oy + (y + h) * T + 0.5)
        if c1 <= c0:
            if h * T < 0.34:
                return
            c1 = c0 + 1
        a, b = max(a, self.x0), min(b, self.x1)
        c0, c1 = max(c0, 0), min(c1, self.H)
        if b <= a or c1 <= c0:
            return
        seg = [c if raw else self.col(c)] * (b - a)
        P = self.P
        for yy in range(c0, c1):
            P[yy][a:b] = seg

    def disc(self, x, y, r, c, raw=False):
        T = self.T
        cx, cy, R = self.ox + x * self.TX, self.oy + y * T, max(0.5, r * T)
        ax = self.TX / T
        cc = c if raw else self.col(c)
        P = self.P
        for yy in range(int(cy - R), int(cy + R) + 1):
            if not 0 <= yy < self.H:
                continue
            dy = yy + 0.5 - cy
            w2 = R * R - dy * dy
            if w2 < 0:
                continue
            w = math.sqrt(w2) * ax
            a, b = int(cx - w + 0.5), int(cx + w + 0.5)
            if b <= a:
                if R > 1.0:
                    continue
                b = a + 1
            a, b = max(a, self.x0), min(b, self.x1)
            if b > a:
                P[yy][a:b] = [cc] * (b - a)

    def dot(self, x, y, c, raw=True):
        X, Y = int(self.ox + x * self.TX), int(self.oy + y * self.T)
        if self.x0 <= X < self.x1 and 0 <= Y < self.H:
            self.P[Y][X] = c if raw else self.col(c)

    def line(self, x0, y0, x1, y1, c, raw=False):
        T = self.T
        X0, Y0 = int(round(self.ox + x0 * self.TX)), int(round(self.oy + y0 * T))
        X1, Y1 = int(round(self.ox + x1 * self.TX)), int(round(self.oy + y1 * T))
        cc = c if raw else self.col(c)
        dx, dy = abs(X1 - X0), -abs(Y1 - Y0)
        sx, sy = (1 if X0 < X1 else -1), (1 if Y0 < Y1 else -1)
        err = dx + dy
        P, xa, xb, H = self.P, self.x0, self.x1, self.H
        for _ in range(dx - dy + 2):
            if xa <= X0 < xb and 0 <= Y0 < H:
                P[Y0][X0] = cc
            if X0 == X1 and Y0 == Y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                X0 += sx
            if e2 <= dx:
                err += dx
                Y0 += sy

    def light(self, x, y, r, s, c=WARM):
        if len(self.lights) < 40:
            self.lights.append((self.ox + x * self.TX, self.oy + y * self.T, r * self.T, s, c))

    def apply_lights(self):
        P, H, xa, xb = self.P, self.H, self.x0, self.x1
        for sx, sy, R, s, c in self.lights:
            ix, iy = int(sx), int(sy)
            cr, cg, cb = c[0] * s, c[1] * s, c[2] * s
            for dx, dy, w in glow_table(R):
                x, y = ix + dx, iy + dy
                if xa <= x < xb and 0 <= y < H:
                    p = P[y][x]
                    r, g, b = p[0] + int(cr * w), p[1] + int(cg * w), p[2] + int(cb * w)
                    P[y][x] = (255 if r > 255 else r, 255 if g > 255 else g, 255 if b > 255 else b)


class Local:
    """A sprite's own coordinates: u along the thing (mirrored when it faces left), v down from the lane top."""
    __slots__ = ("p", "x", "y", "L", "d")

    def __init__(self, pen, x, y, L, d):
        self.p, self.x, self.y, self.L, self.d = pen, x, y, L, d

    def X(self, u, w=0.0):
        return self.x + u if self.d > 0 else self.x + self.L - u - w

    def rect(self, u, v, w, h, c, raw=False):
        self.p.rect(self.X(u, w), self.y + v, w, h, c, raw)

    def disc(self, u, v, r, c, raw=False):
        self.p.disc(self.X(u), self.y + v, r, c, raw)

    def line(self, u0, v0, u1, v1, c, raw=False):
        self.p.line(self.X(u0), self.y + v0, self.X(u1), self.y + v1, c, raw)

    def dot(self, u, v, c, raw=True):
        self.p.dot(self.X(u), self.y + v, c, raw)

    def light(self, u, v, r, s, c=WARM):
        self.p.light(self.X(u), self.y + v, r, s, c)


def wheel(s, u, v, r, ang):
    T = s.p.T
    s.disc(u, v, r, IRON)
    s.disc(u, v, r * 0.74, WOOD_D)
    if r * T >= 2.4:
        n = 3 if r * T < 4 else 4
        for k in range(n):
            a = ang + k * math.pi / n
            ca, sa = math.cos(a) * r * 0.74, math.sin(a) * r * 0.74
            s.line(u - ca, v - sa, u + ca, v + sa, (150, 110, 70))
    s.disc(u, v, max(0.06, r * 0.22), IRON)


def lantern(s, u, v, t, seed, big=False):
    fl = 0.85 + 0.15 * math.sin(t * 13 + seed)
    s.rect(u - 0.04, v - 0.06, 0.08, 0.12, (255, 214, 140), raw=True)
    s.light(u, v, 0.9 if big else 0.75, 0.42 * fl)


def draw_cart(s, L, t, seed, spd):
    T = s.p.T
    s.rect(0.15, 0.86, L - 0.3, 0.08, SHADOW)
    step = math.sin(t * 9 + seed) * 0.05
    coat = ((92, 70, 60), (70, 84, 100), (100, 92, 60))[seed % 3]
    s.rect(0.2 + step, 0.64, 0.08, 0.24, TROUSER)
    s.rect(0.34 - step, 0.64, 0.08, 0.24, TROUSER)
    s.rect(0.16, 0.32, 0.28, 0.36, coat)
    s.disc(0.31, 0.23, 0.1, SKIN)
    s.rect(0.19, 0.1, 0.25, 0.07, (50, 46, 44))
    s.rect(0.4, 0.42, 0.34, 0.05, WOOD_D)
    s.rect(0.7, 0.42, 1.22, 0.22, WOOD)
    if T >= 7:
        s.rect(0.7, 0.52, 1.22, 0.03, WOOD_D)
        s.rect(0.7, 0.42, 1.22, 0.03, WOOD_L)
    s.rect(0.78, 0.17, 0.4, 0.26, (150, 112, 70))
    if T >= 8:
        s.line(0.78, 0.17, 1.18, 0.43, WOOD_D)
        s.line(0.78, 0.43, 1.18, 0.17, WOOD_D)
    s.disc(1.4, 0.32, 0.14, (190, 170, 130))
    s.rect(1.6, 0.18, 0.24, 0.25, (120, 80, 50))
    if T >= 9:
        s.rect(1.6, 0.23, 0.24, 0.025, IRON)
        s.rect(1.6, 0.37, 0.24, 0.025, IRON)
    wheel(s, 1.28, 0.7, 0.21, t * spd * 4 + seed)
    lantern(s, 1.94, 0.34, t, seed)


def draw_horse(s, u0, t, seed, spd):
    T = s.p.T
    hc = ((120, 80, 50), (70, 60, 56), (160, 150, 140))[seed % 3]
    dark = shade(hc, 0.7)
    for i, lu in enumerate((0.14, 0.26, 0.5, 0.62)):
        ph = math.sin(t * 11 * max(0.6, spd) + i * 1.7 + seed) * 0.05
        s.rect(u0 + lu + ph, 0.55, 0.07, 0.32, dark)
        if T >= 9:
            s.rect(u0 + lu + ph - 0.01, 0.84, 0.09, 0.04, (30, 26, 24))
    s.rect(u0 + 0.08, 0.3, 0.62, 0.28, hc)
    if T >= 8:
        s.rect(u0 + 0.1, 0.3, 0.58, 0.05, shade(hc, 1.15))
    s.rect(u0 + 0.6, 0.14, 0.15, 0.24, hc)
    s.rect(u0 + 0.66, 0.08, 0.28, 0.13, hc)
    s.rect(u0 + 0.86, 0.12, 0.08, 0.08, dark)
    s.rect(u0 + 0.62, 0.03, 0.05, 0.08, dark)
    s.rect(u0 + 0.56, 0.12, 0.07, 0.2, (40, 32, 28))           # mane
    s.rect(u0 + 0.0, 0.34, 0.1, 0.24, (40, 32, 28))            # tail
    if T >= 10:
        s.dot(u0 + 0.8, 0.13, (20, 16, 16), raw=False)
        s.rect(u0 + 0.3, 0.32, 0.2, 0.18, (90, 50, 40))       # harness


def draw_carriage(s, L, t, seed, spd):
    T = s.p.T
    body = ((70, 30, 40), (30, 60, 50), (40, 44, 80))[seed % 3]
    s.rect(0.15, 0.86, L - 0.3, 0.08, SHADOW)
    s.rect(0.12, 0.16, 1.76, 0.5, body)
    s.rect(0.06, 0.1, 1.86, 0.08, (34, 30, 34))
    s.rect(0.6, 0.24, 0.5, 0.24, LIT_WIN)
    if T >= 7:
        s.rect(0.84, 0.24, 0.03, 0.24, (70, 50, 40))
        s.rect(0.16, 0.6, 1.68, 0.03, (200, 170, 90))
    if T >= 10:
        s.disc(0.75, 0.33, 0.06, (60, 40, 40))           # a passenger
        s.rect(0.3, 0.26, 0.18, 0.3, shade(body, 1.2))
    s.rect(1.58, -0.12, 0.26, 0.26, (40, 40, 50))        # the coachman
    s.disc(1.7, -0.18, 0.08, SKIN)
    s.rect(1.6, -0.3, 0.2, 0.09, (24, 22, 26))
    wheel(s, 0.45, 0.68, 0.22, t * spd * 4 + seed)
    wheel(s, 1.55, 0.68, 0.22, t * spd * 4 + seed + 1)
    s.rect(1.86, 0.5, 0.3, 0.04, WOOD_D)
    draw_horse(s, 2.08, t, seed, spd)
    lantern(s, 1.95, 0.28, t, seed)


def draw_dray(s, L, t, seed, spd):
    T = s.p.T
    s.rect(0.15, 0.86, L - 0.3, 0.08, SHADOW)
    s.rect(0.1, 0.44, 1.8, 0.2, WOOD)
    if T >= 7:
        s.rect(0.1, 0.44, 1.8, 0.03, WOOD_L)
    for k in range(3):
        u = 0.22 + k * 0.52
        s.rect(u, 0.14, 0.42, 0.3, (126, 82, 48))
        if T >= 6:
            s.rect(u, 0.21, 0.42, 0.03, IRON)
            s.rect(u, 0.36, 0.42, 0.03, IRON)
        if T >= 10:
            s.rect(u + 0.04, 0.15, 0.06, 0.28, (150, 100, 60))
    s.rect(1.66, -0.06, 0.2, 0.22, (90, 40, 34))
    s.disc(1.76, -0.12, 0.08, SKIN)
    wheel(s, 0.4, 0.7, 0.2, t * spd * 4 + seed)
    wheel(s, 1.6, 0.7, 0.2, t * spd * 4 + seed + 2)
    s.rect(1.86, 0.5, 0.3, 0.04, WOOD_D)
    draw_horse(s, 2.08, t, seed + 1, spd)
    lantern(s, 1.95, 0.3, t, seed)


def draw_bike(s, L, t, seed, spd):
    T = s.p.T
    s.rect(0.1, 0.9, 0.8, 0.06, SHADOW)
    for u in (0.2, 0.8):
        R = 0.17
        if R * T < 2:
            s.disc(u, 0.74, R, IRON)
        else:
            n = max(10, int(R * T * 6))
            for k in range(n):
                a = k / n * 6.283
                s.dot(u + math.cos(a) * R, 0.74 + math.sin(a) * R, s.p.col((30, 30, 36)))
            a = t * spd * 6 + seed
            s.line(u - math.cos(a) * R, 0.74 - math.sin(a) * R, u + math.cos(a) * R, 0.74 + math.sin(a) * R,
                   (120, 120, 130))
    frame = ((170, 40, 40), (40, 90, 160), (40, 130, 80))[seed % 3]
    s.line(0.2, 0.74, 0.48, 0.52, frame)
    s.line(0.48, 0.52, 0.8, 0.74, frame)
    s.line(0.48, 0.52, 0.72, 0.42, frame)
    ped = math.sin(t * 14 + seed) * 0.07
    s.line(0.44, 0.46, 0.48 + ped, 0.7, TROUSER)
    s.line(0.44, 0.46, 0.48 - ped, 0.7, shade(TROUSER, 0.8))
    coat = ((90, 70, 110), (110, 80, 50), (60, 90, 90))[seed % 3]
    s.rect(0.36, 0.2, 0.18, 0.28, coat)
    s.line(0.5, 0.26, 0.72, 0.42, coat)
    s.disc(0.47, 0.13, 0.085, SKIN)
    s.rect(0.38, 0.03, 0.18, 0.06, (40, 36, 40))
    lantern(s, 0.86, 0.5, t, seed)


def draw_tram(s, L, t, seed, spd):
    T = s.p.T
    s.rect(0.08, 0.84, L - 0.16, 0.08, SHADOW)
    low, upc = (120, 34, 40), (226, 210, 170)
    s.rect(0.05, 0.08, L - 0.1, 0.68, low)
    s.rect(0.05, 0.08, L - 0.1, 0.33, upc)
    s.rect(0.15, 0.02, L - 0.3, 0.08, (60, 56, 60))
    s.line(L * 0.45, 0.02, L * 0.62, -0.42, (70, 70, 80))
    if T >= 8:
        s.rect(0.05, 0.42, L - 0.1, 0.03, (200, 170, 90))
        s.rect(0.05, 0.7, L - 0.1, 0.03, (60, 20, 24))
    n = int(L * 2) - 1
    for i in range(n):
        u = 0.3 + i * 0.49
        if u + 0.3 > L - 0.25:
            break
        s.rect(u, 0.13, 0.3, 0.22, LIT_WIN, raw=False)
        if T >= 10 and hsh(seed, i) < 0.6:
            s.disc(u + 0.15, 0.25, 0.06, (80, 60, 50))
    s.rect(L - 0.26, 0.13, 0.16, 0.5, (40, 40, 50))       # the driver's door
    s.rect(L - 0.1, 0.5, 0.06, 0.1, (255, 250, 220), raw=True)
    s.light(L - 0.05, 0.55, 1.2, 0.6, (255, 230, 170))
    for u in (0.5, L - 0.9):
        s.rect(u, 0.74, 0.4, 0.12, IRON)
    if T >= 9:
        s.rect(L * 0.3, 0.46, 0.5, 0.18, (240, 230, 200))
    s.light(L * 0.5, 0.25, 1.4, 0.22)


def draw_barge(s, L, t, seed, spd, lvl=0.0):
    T = s.p.T
    hull = ((40, 34, 32), (34, 44, 40), (52, 36, 30))[seed % 3]
    stripe = ((180, 60, 50), (60, 140, 110), (210, 170, 70))[seed % 3]
    s.rect(0.06, 0.82, L - 0.12, 0.05, (90, 130, 160))     # the wake on the water
    s.rect(0.15, 0.42, L - 0.45, 0.38, hull)
    s.rect(L - 0.32, 0.46, 0.2, 0.3, hull)
    s.rect(L - 0.14, 0.52, 0.09, 0.18, hull)
    s.rect(0.06, 0.48, 0.12, 0.28, hull)
    s.rect(0.1, 0.4, L - 0.3, 0.05, WOOD_L)
    s.rect(0.15, 0.6, L - 0.5, 0.05, stripe)
    s.rect(0.2, 0.13, 0.9, 0.29, (90, 70, 56))
    s.rect(0.15, 0.08, 1.0, 0.06, (50, 44, 44))
    s.rect(0.46, 0.2, 0.22, 0.13, LIT_WIN)
    s.light(0.57, 0.27, 0.7, 0.28)
    s.rect(0.95, -0.06, 0.08, 0.16, (40, 36, 36))
    if T >= 8:
        tt = (t * 1.3 + seed) % 1.0
        s.disc(0.99 + tt * 0.1, -0.12 - tt * 0.3, 0.05 + tt * 0.05, (90, 90, 100))
    u = 1.25
    k = 0
    while u < L - 0.6:
        kind = hsh(seed, k, 1)
        if kind < 0.4:
            s.rect(u, 0.2, 0.4, 0.22, (150, 110, 70))
            if T >= 9:
                s.line(u, 0.2, u + 0.4, 0.42, WOOD_D)
            u += 0.46
        elif kind < 0.75:
            s.disc(u + 0.17, 0.32, 0.13, (196, 176, 132))
            s.disc(u + 0.44, 0.33, 0.12, (180, 160, 120))
            u += 0.62
        else:
            s.rect(u, 0.22, 0.5, 0.2, (60, 90, 70))
            s.rect(u, 0.2, 0.5, 0.04, (80, 110, 90))
            u += 0.56
        k += 1
    s.rect(L - 0.55, -0.1, 0.04, 0.52, (60, 50, 40))
    lantern(s, L - 0.53, -0.1, t, seed)


def draw_raft(s, L, t, seed, spd, lvl=0.0):
    T = s.p.T
    s.rect(0.02, 0.8, L - 0.04, 0.05, (90, 130, 160))
    logs = ((120, 84, 52), (100, 70, 44), (136, 96, 60))
    for j, v in enumerate((0.36, 0.5, 0.64)):
        s.rect(0.05 + (j % 2) * 0.04, v, L - 0.14, 0.14, logs[j])
        if T >= 8:
            s.rect(0.05 + (j % 2) * 0.04, v + 0.02, L - 0.14, 0.02, shade(logs[j], 1.2))
            s.disc(0.05 + (j % 2) * 0.04 + L - 0.14, v + 0.07, 0.065, (170, 130, 90))
    for u in (0.35, L - 0.4):
        s.rect(u, 0.34, 0.05, 0.46, (60, 50, 36))


def draw_crates(s, L, t, seed, spd, lvl=0.0):
    T = s.p.T
    for i in range(L):
        u = i + 0.08 + hsh(seed, i) * 0.06
        dv = lvl * 0.36 + math.sin(t * 3 + i + seed) * 0.02
        c = (150, 108, 66) if hsh(seed, i, 2) < 0.6 else (120, 96, 72)
        if lvl > 0:
            c = mix(c, (40, 70, 96), lvl * 0.7)
        if lvl >= 0.95:
            ph = (t * 2 + i) % 1
            s.disc(u + 0.4, 0.62, 0.08 + ph * 0.12, (120, 160, 190))
            continue
        h = 0.5 - lvl * 0.3
        s.rect(u, 0.3 + dv, 0.84, h, c)
        if T >= 6:
            s.rect(u, 0.3 + dv, 0.84, 0.04, shade(c, 1.2))
            s.rect(u, 0.3 + dv + h * 0.5, 0.84, 0.03, shade(c, 0.7))
        if T >= 9:
            s.line(u + 0.05, 0.33 + dv, u + 0.79, 0.27 + dv + h, shade(c, 0.7))
        s.rect(u - 0.04, 0.78, 0.92, 0.04, (110, 150, 180))
        if lvl > 0.2 and T >= 6:
            s.dot(u + 0.2 + hsh(seed, i, int(t * 6)) * 0.4, 0.28 + dv, (200, 220, 240))


def draw_floe(s, L, t, seed, spd, lvl=0.0):
    T = s.p.T
    if lvl >= 0.95:
        for i in range(L * 3):
            s.dot(0.2 + hsh(seed, i) * (L - 0.4), 0.4 + hsh(seed, i, 2) * 0.4, (150, 180, 200))
        return
    c = mix((210, 228, 240), (90, 120, 150), lvl * 0.6)
    s.rect(0.08, 0.34 + lvl * 0.2, L - 0.16, 0.44 - lvl * 0.2, c)
    s.rect(0.18, 0.28 + lvl * 0.2, L - 0.4, 0.08, shade(c, 1.08))
    s.rect(0.08, 0.74, L - 0.16, 0.05, (120, 150, 180))
    if T >= 6:
        for i in range(L):
            u = 0.3 + i + hsh(seed, i) * 0.4
            s.line(u, 0.36, u + 0.2, 0.6, (150, 180, 210))
    if lvl > 0:
        s.line(0.3, 0.5, L - 0.3, 0.45, (60, 90, 120))


SPRITES = {"cart": draw_cart, "carriage": draw_carriage, "dray": draw_dray, "bike": draw_bike, "tram": draw_tram,
           "barge": draw_barge, "raft": draw_raft, "crates": draw_crates, "floe": draw_floe}


def draw_watch(pen, x, y, d, t):
    s = Local(pen, x, y, 1.0, d)
    pen.lit_at(x + 0.5, y + 0.5)
    step = math.sin(t * 6) * 0.05
    s.rect(0.25, 0.9, 0.5, 0.06, SHADOW)
    s.rect(0.36 + step, 0.66, 0.1, 0.26, TROUSER)
    s.rect(0.52 - step, 0.66, 0.1, 0.26, TROUSER)
    s.rect(0.3, 0.3, 0.4, 0.42, (34, 40, 70))
    if pen.T >= 8:
        for k in range(3):
            s.dot(0.5, 0.36 + k * 0.1, (200, 180, 100), raw=False)
    s.disc(0.5, 0.21, 0.11, SKIN)
    s.rect(0.37, 0.0, 0.26, 0.14, (24, 26, 40))
    s.rect(0.33, 0.12, 0.34, 0.04, (24, 26, 40))
    s.line(0.28, 0.4, 0.14, 0.8, (90, 70, 40))
    s.rect(0.7, 0.44, 0.06, 0.16, (40, 40, 40))
    s.rect(0.72, 0.6, 0.1, 0.12, (255, 214, 140), raw=True)
    s.light(0.77, 0.66, 1.0, 0.45)


def draw_lighter(pen, x, y, pl, t, lift=0.0, frozen=False):
    i = pl.idx
    s = Local(pen, x, y - lift, 1.0, pl.hface)
    pen.lit_at(x + 0.5, y + 0.4)
    pen.k = max(pen.k, 0.85)
    coat, cap = COATS[i], CAPS[i]
    if frozen:
        coat, cap = mix(coat, (120, 120, 130), 0.7), mix(cap, (110, 110, 120), 0.7)
    if lift:
        pen.rect(x + 0.25, y + 0.9, 0.5, 0.06, SHADOW)
    else:
        s.rect(0.25, 0.9, 0.5, 0.06, SHADOW)
    kick = 0.06 if lift else 0.0
    s.rect(0.36 - kick, 0.66, 0.1, 0.24, TROUSER)
    s.rect(0.54 + kick, 0.66, 0.1, 0.24, TROUSER)
    s.rect(0.33 - kick, 0.86, 0.15, 0.06, BOOT)
    s.rect(0.53 + kick, 0.86, 0.15, 0.06, BOOT)
    s.rect(0.3, 0.33, 0.4, 0.38, coat)
    s.rect(0.28, 0.6, 0.44, 0.1, shade(coat, 0.82))
    T = pen.T
    if T >= 7:
        s.rect(0.3, 0.52, 0.4, 0.04, (40, 30, 24))
    if T >= 10:
        s.dot(0.5, 0.42, (220, 200, 120), raw=False)
        s.dot(0.5, 0.6, (220, 200, 120), raw=False)
    s.rect(0.2, 0.48, 0.11, 0.15, (200, 160, 70))           # the oil can
    s.rect(0.37, 0.31, 0.26, 0.05, SCARF[i])
    s.disc(0.5, 0.23, 0.12, SKIN)
    s.rect(0.36, 0.08, 0.28, 0.08, cap)
    s.rect(0.5, 0.14, 0.2, 0.04, cap)
    if T >= 8:
        s.dot(0.58, 0.22, (30, 20, 20), raw=False)
    s.line(0.62, 0.62, 0.94, -0.4, (110, 84, 50))         # the pole
    s.rect(0.62, 0.44, 0.1, 0.06, coat)
    if T >= 9:
        s.line(0.94, -0.4, 0.86, -0.46, (150, 150, 160))   # its hook
    frac = clamp(pl.oil / pl.oil_max, 0, 1)
    if not frozen:
        fl = (0.05 + 0.04 * frac) * (0.85 + 0.15 * math.sin(t * 17 + i))
        s.disc(0.94, -0.46, fl * 1.6, (255, 170, 70), raw=True)
        s.disc(0.94, -0.47, fl, FLAME, raw=True)
        s.light(0.94, -0.46, 1.2 + 0.4 * frac, 0.55 + 0.35 * frac)
    if pl.cat:
        s.rect(0.22, 0.24, 0.16, 0.1, CAT)
        s.rect(0.22, 0.18, 0.04, 0.06, CAT)
        s.rect(0.31, 0.18, 0.04, 0.06, CAT)
        s.line(0.22, 0.32, 0.12, 0.5, CAT)


def draw_cat(pen, x, y, t):
    s = Local(pen, x, y, 0.6, 1)
    pen.lit_at(x, y + 0.5)
    pen.k = max(pen.k, 0.8)
    s.rect(0.05, 0.36, 0.34, 0.16, CAT)
    s.rect(0.34, 0.24, 0.16, 0.16, CAT)
    s.rect(0.34, 0.18, 0.04, 0.07, CAT)
    s.rect(0.46, 0.18, 0.04, 0.07, CAT)
    sw = math.sin(t * 3) * 0.08
    s.line(0.05, 0.4, -0.05, 0.2 + sw, CAT)
    if pen.T >= 8:
        s.rect(0.08, 0.38, 0.06, 0.12, shade(CAT, 0.7))
        s.rect(0.22, 0.38, 0.06, 0.12, shade(CAT, 0.7))
    s.dot(0.39, 0.3, (180, 255, 120))
    s.dot(0.46, 0.3, (180, 255, 120))


def draw_dead(pen, pl, t):
    x, y = pl.x, pl.row
    k = 1 - pl.dead / 1.5
    if pl.cause in ("drown", "swept"):
        for j in range(3):
            r = 0.1 + (k * 0.8 + j * 0.25) % 0.9
            n = max(8, int(r * pen.T * 5))
            for i in range(n):
                a = i / n * 6.283
                pen.dot(x + 0.5 + math.cos(a) * r, y + 0.55 + math.sin(a) * r * 0.45, (170, 210, 240))
        pen.lit_at(x + 0.5, y + 0.5)
        pen.rect(x + 0.35 + k * 0.3, y + 0.42, 0.3, 0.07, CAPS[pl.idx])
    elif pl.cause == "hit":
        pen.lit_at(x + 0.5, y + 0.5)
        pen.rect(x + 0.1, y + 0.62, 0.8, 0.18, COATS[pl.idx])
        pen.disc(x + 0.82, y + 0.66, 0.1, SKIN)
        pen.line(x + 0.05, y + 0.55, x + 0.95, y + 0.85, (110, 84, 50))
        for i in range(4):
            a = t * 6 + i * 1.57
            pen.dot(x + 0.5 + math.cos(a) * 0.35, y + 0.3 + math.sin(a) * 0.12, (255, 240, 140))
    else:
        draw_lighter(pen, x, y, pl, t, frozen=True)
        for i in range(3):
            ph = (t * 0.8 + i / 3) % 1
            pen.disc(x + 0.94 * (1 if pl.hface > 0 else 0.06 / 0.94) + ph * 0.1, y - 0.5 - ph * 0.6,
                     0.04 + ph * 0.08, mix((150, 150, 160), (60, 60, 70), ph), raw=True)


def draw_lamp_heads(pen, g):
    t = g.t
    for i, c in enumerate(LAMP_COLS):
        x, y = c + 0.5, 1.0
        pen.lit_at(x, y + 0.2)
        pen.rect(x - 0.24, y - 0.07, 0.48, 0.05, (30, 32, 40))
        if pen.T >= 8:
            pen.rect(x - 0.3, y + 0.12, 0.6, 0.03, (30, 32, 40))       # the ladder rest
        pen.rect(x - 0.15, y - 0.02, 0.3, 0.28, (30, 32, 40))
        if g.lamps[i]:
            age = t - g.lit_at[i]
            fl = 0.88 + 0.12 * math.sin(t * 9 + i * 2)
            pen.rect(x - 0.11, y + 0.01, 0.22, 0.22, (255, 220, 150), raw=True)
            pen.disc(x, y + 0.13, 0.07 * fl, (255, 255, 230), raw=True)
            if age < 1.2:
                pen.light(x, y + 0.1, 1.5 + age * 2, 1.0 - age / 1.2)
            pen.light(x, y + 0.12, 0.6, 0.35 * fl)
        else:
            pen.rect(x - 0.11, y + 0.01, 0.22, 0.22, (40, 52, 74))
            if pen.T >= 7:
                pen.dot(x - 0.06, y + 0.05, (90, 110, 140), raw=False)
        pen.rect(x - 0.08, y - 0.14, 0.16, 0.08, (30, 32, 40))
        pen.rect(x - 0.02, y - 0.2, 0.04, 0.07, (30, 32, 40))


def draw_lane_fixtures(pen, g, row):
    """What belongs to the lane itself but moves: ripples, lock gates, the swing bridge, tram signals."""
    ln = g.lanes[row]
    t, T = g.lt, pen.T
    if ln.kind in ("water", "bridge", "lock"):
        n = int(GW * pen.TX / 5)
        P = pen.P
        for i in range(n):
            u = (hsh(i, row, 3) * (GW + 2) + t * ln.v * 0.35 + math.sin(t * 0.7 + i) * 0.15) % (GW + 2) - 1
            v = 0.18 + hsh(i, row, 4) * 0.66
            if ln.kind == "lock" and int(math.floor(u + 0.5)) not in ln.gate_of:
                continue
            X, Y = int(pen.ox + u * pen.TX), int(pen.oy + (row + v) * T)
            w = max(1, int(pen.TX * 0.25))
            for xx in range(X, X + w):
                if pen.x0 <= xx < pen.x1 and 0 <= Y < pen.H:
                    p = P[Y][xx]
                    P[Y][xx] = (min(255, p[0] + 24), min(255, p[1] + 32), min(255, p[2] + 40))
    if ln.kind == "lock":
        for gi, (cols, ph, cyc, ol) in enumerate(ln.gates):
            k, warn = ln.gate_state(gi, t)
            x0, x1 = cols[0], cols[-1] + 1
            pen.lit_at((x0 + x1) / 2, row + 0.5)
            wob = math.sin(t * 30) * 0.02 if warn else 0.0
            if k < 0.99:
                w = (x1 - x0) * (1 - k) / 2
                for side, xs in ((0, x0), (1, x1 - w)):
                    pen.rect(xs, row + 0.16 + wob, w, 0.7, (96, 70, 48))
                    pen.rect(xs, row + 0.16 + wob, w, 0.06, (130, 100, 70))
                    pen.rect(xs, row + 0.44 + wob, w, 0.05, IRON)
                    if T >= 6:
                        for j in (1, 3):
                            pen.rect(xs, row + 0.16 + j * 0.17 + wob, w, 0.025, (64, 46, 32))
                    if T >= 8:
                        pen.line(xs, row + 0.84, xs + w, row + 0.2, (64, 46, 32))
                if k < 0.2:
                    pen.rect((x0 + x1) / 2 - 0.02, row + 0.16, 0.04, 0.7, IRON)
                pen.rect(x0, row + 0.13, x1 - x0, 0.04, (50, 44, 40))
            if k > 0:
                for xs in (x0, x1 - 0.1):
                    pen.rect(xs, row + 0.1, 0.1, 0.8, WOOD_D)
            if warn:
                pen.disc(x0 + 0.12, row + 0.1, 0.06, (255, 80, 60), raw=True)
                pen.light(x0 + 0.12, row + 0.1, 0.5, 0.3, (255, 80, 60))
    if ln.bridge:
        col = ln.bridge[0]
        k = ln.bridge_swing(t)
        pen.lit_at(col + 0.5, row + 0.5)
        pen.rect(col - 0.1, row + 0.02, 0.18, 0.2, (80, 76, 72))     # the pivot pier
        w = max(0.12, 1.0 * (1 - k))
        pen.rect(col, row + 0.06, w, 0.88, (120, 84, 52))
        if T >= 6 and w > 0.3:
            for j in range(1, 6):
                pen.rect(col, row + 0.06 + j * 0.15, w, 0.02, WOOD_D)
        pen.rect(col, row + 0.06, w, 0.05, IRON)
        pen.rect(col, row + 0.89, w, 0.05, IRON)
        if k > 0 and T >= 5:
            pen.disc(col + 0.05, row + 0.5, 0.06, (255, 80, 60), raw=True)
    if ln.kind == "tram":
        for m in ln.movers:
            x = ln.at(m, t)
            near = -6 < x + m.len < 1.5 if ln.v > 0 else GW - 1.5 < x < GW + 6
            side = 0.12 if ln.v > 0 else GW - 0.12
            on = near and int(t * 4) % 2 == 0
            pen.disc(side, row + 0.12, 0.07, (255, 70, 60) if on else (70, 30, 30), raw=True)
            if on:
                pen.light(side, row + 0.12, 0.8, 0.5, (255, 70, 60))


def lane_items(g, pen, row):
    t = g.lt
    if g.coin and g.coin[0] == row:
        c = g.coin[1]
        left = g.coin[2] - g.t
        if left > 2 or int(g.t * 6) % 2:
            spin = abs(math.sin(g.t * 4))
            pen.disc(c + 0.5, row + 0.55, 0.13, (180, 130, 40), raw=True)
            pen.rect(c + 0.5 - 0.12 * spin, row + 0.44, 0.24 * spin, 0.22, (255, 220, 110), raw=True)
            pen.light(c + 0.5, row + 0.55, 0.6, 0.25, (255, 220, 120))
    if g.cat and g.cat[0] == row:
        x = g.cat_x()
        if x is not None:
            draw_cat(pen, x - 0.3, row - 0.05, g.t)
    ln = g.lanes[row]
    if ln.watch:
        wx, d = ln.watch_x(t)
        draw_watch(pen, wx, row, d, t)


def draw_movers(g, pen, row):
    ln = g.lanes[row]
    t = g.lt
    d = 1 if ln.v >= 0 else -1
    spd = abs(ln.v)
    for m in ln.movers:
        x = ln.at(m, t)
        if x + m.len < -0.6 or x > GW + 0.6:
            continue
        pen.lit_at(x + m.len / 2, row + 0.5)
        pen.k = max(pen.k, 0.62)
        s = Local(pen, x, row, m.len, d)
        fn = SPRITES[m.kind]
        if m.kind in ("barge", "raft", "crates", "floe"):
            fn(s, m.len, t, m.seed, spd, ln.sink_level(m, t))
        else:
            fn(s, m.len, t, m.seed, spd)


def weather_fx(cv, g, ox, oy, T):
    W, H, P, t = cv.W, cv.H, cv.px, g.t
    if g.weather == "rain":
        n = W * H // 150
        drop = max(1, T // 4)                        # longer, thinner streaks in a finer window
        for i in range(n):
            x0 = int((hsh(i, 1, 7) * W + t * 6 * T) % W)
            y0 = int((hsh(i, 2, 7) * H + t * (16 + 6 * hsh(i, 3)) * T) % H)
            for j in range(drop + int(hsh(i, 4) * (drop + 1))):
                x, y = x0 - j // 3, y0 + j
                if 0 <= x < W and 0 <= y < H:
                    p = P[y][x]
                    P[y][x] = ((p[0] * 2 + 130) // 3, (p[1] * 2 + 150) // 3, (p[2] * 2 + 190) // 3)
    elif g.weather == "fog":
        n = max(6, W * H // 500)
        for i in range(n):
            y = int(hsh(i, 1, 8) * H)
            L = int(T * (1.5 + 3 * hsh(i, 2, 8)))
            x0 = int((hsh(i, 3, 8) * (W + L) + t * (3 + 4 * hsh(i, 4, 8)) * (1 if i % 2 else -1)) % (W + L)) - L
            for x in range(max(0, x0), min(W, x0 + L)):
                k = 0.3 * math.sin((x - x0) / L * math.pi)
                p = P[y][x]
                P[y][x] = (int(p[0] + (110 - p[0]) * k), int(p[1] + (116 - p[1]) * k), int(p[2] + (136 - p[2]) * k))
    elif g.weather == "ice":
        n = W * H // 260
        for i in range(n):
            x = int((hsh(i, 1, 9) * W + math.sin(t + i) * 3 + t * 3) % W)
            y = int((hsh(i, 2, 9) * H + t * (12 + 8 * hsh(i, 3, 9))) % H)
            P[y][x] = (220, 228, 240)


def render(g, cols, rows, hud=True):
    T, TX, ox, oy = layout(cols, rows, hud)
    cv = Canvas(cols, rows)
    bg = background(g, cols, rows, T, TX, ox, oy)
    cv.px = [r[:] for r in bg.px]
    pen = Pen(cv, T, TX, ox, oy, bg, fog=g.weather == "fog")
    if g.state == "clear":            # every lamp blazes for the cleared night
        k = min(1.0, g.state_t / 0.8)
        for i, c in enumerate(LAMP_COLS):
            pen.light(c + 0.5, 1.1, 2.5 + 1.5 * k, 0.3 * k)
    draw_lamp_heads(pen, g)
    by_row = {}
    for pl in g.players:
        if pl.out:
            continue
        if pl.light_t > 0:
            by_row.setdefault(LAMP_ROW, []).append(pl)
        elif pl.dead > 0:
            by_row.setdefault(pl.row, []).append(pl)
        else:
            rf, x, lift = pl.draw_pos()
            by_row.setdefault(int(math.ceil(rf - 0.01)), []).append(pl)
    for row in range(1, GH):
        if 2 <= row <= 12:
            draw_lane_fixtures(pen, g, row)
            lane_items(g, pen, row)
            draw_movers(g, pen, row)
        for pl in by_row.get(row, ()):
            if pl.dead > 0:
                draw_dead(pen, pl, g.t)
            elif pl.light_t > 0:
                draw_lighter(pen, pl.x, LAMP_ROW + 0.05, pl, g.t, lift=0.1 * math.sin(pl.light_t * 8))
            else:
                rf, x, lift = pl.draw_pos()
                if pl.stun > 0 and int(g.t * 8) % 2:
                    pen.k = 0.6
                draw_lighter(pen, x, rf, pl, g.t, lift)
    for p in g.particles:
        k = p[4] / p[5]
        pen.dot(p[0], p[1], mix((20, 20, 30), p[6], min(1.0, 0.3 + k)))
    pen.apply_lights()
    weather_fx(cv, g, ox, oy, T)
    for txt, x, y, until, c in (g.pops if hud else ()):
        col = int(ox + x * TX) - len(txt) // 2
        row = int((oy + y * T) / 2) - int((1.3 - (until - g.t)) * 2 if until - g.t < 1.3 else 0)
        cv.put(clamp(col, 0, cols - len(txt)), clamp(row, 1 if hud else 0, rows - 1), txt, c, (16, 14, 26))
    if hud:
        draw_hud(cv, g)
    if hud and g.banner_t > 0 and g.state == "play":
        msg = " NIGHT %d - %s " % (g.night, WEATHER_TEXT[g.weather])
        cv.center(rows // 2, msg, GOLD, (20, 16, 34))
    if hud and g.state == "clear":
        msg = " NIGHT %d IS LIT " % g.night
        cv.center(rows // 2 - 1, msg, (30, 20, 10), GOLD)
        cv.center(rows // 2 + 1, " +%d each " % (250 * g.night), GOLD, (20, 16, 34))
    if g.paused and hud:
        overlay(cv, HELP if g.help else PAUSE_LINES + ["", SND.label()])
    return cv


def oil_bar(pl, n):
    k = clamp(pl.oil / pl.oil_max, 0, 1)
    full = int(round(k * n))
    return "|" * full + "." * (n - full)


def draw_hud(cv, g):
    cols = cv.cols
    cv.put(0, 0, " " * cols, HUD_FG, HUD_BG)
    lamps = "".join("*" if l else "o" for l in g.lamps)
    mid = " NIGHT %d  %s " % (g.night, lamps)
    if len(g.players) == 1:
        pl = g.players[0]
        left = " SCORE %06d " % pl.score
        right = " %s  OIL %s " % ("+" * max(0, pl.lives) if pl.lives <= 6 else "+x%d" % pl.lives,
                                   oil_bar(pl, 8 if cols < 80 else 12))
        cv.put(0, 0, left, GOLD, HUD_BG)
        cv.put(cols - len(right), 0, right, HUD_FG, HUD_BG)
        if pl.oil < 8 and int(g.t * 4) % 2:
            cv.put(cols - len(right), 0, right, (255, 120, 90), HUD_BG)
        if cols >= 80:
            mid = " NIGHT %d  %s  lamps %s " % (g.night, g.weather, lamps)
        cv.put((cols - len(mid)) // 2, 0, mid, (255, 230, 170), (30, 24, 40))
    else:
        for pl in g.players:
            t = " P%d %05d %s %s " % (pl.idx + 1, pl.score, "+" * max(0, min(6, pl.lives)) if not pl.out else "out",
                                     oil_bar(pl, 6))
            x = 0 if pl.idx == 0 else cols - len(t)
            cv.put(x, 0, t, (14, 14, 20), PCOL[pl.idx])
        if cols - 2 * 28 > len(mid):
            cv.put((cols - len(mid)) // 2, 0, mid, (255, 230, 170), (30, 24, 40))


def render_over(g, cv, record, auto=False):
    if len(g.players) == 1:
        lines = ["THE LAMPS ARE OUT", "", "score %d" % g.players[0].score,
                 "night %d   %d lamps lit" % (g.night, g.players[0].lamps)]
    else:
        a, b = g.players
        win = "P1 WINS" if a.score > b.score else "P2 WINS" if b.score > a.score else "A DRAW"
        lines = [win, "", "P1  %d  (%d lamps)" % (a.score, a.lamps), "P2  %d  (%d lamps)" % (b.score, b.lamps),
                 "night %d" % g.night]
    if record:
        lines += ["", "** NEW RECORD **"]
    lines += ["", "auto mode: a new night starts" if auto else "Enter: again   Esc / Q: menu"]
    w = max(len(l) for l in lines) + 4
    x, y = max(0, (cv.cols - w) // 2), max(0, cv.rows // 2 - len(lines) // 2 - 1)
    cv.frame(x - 1, y * 2 - 1, w + 2, (len(lines) + 2) * 2 + 2, GOLD if record else (200, 120, 90))
    cv.box(x, y, [l.center(w - 4) for l in lines], (240, 240, 246), (24, 22, 44))


# =============================================================================================
# Title, auto mode, play
# =============================================================================================
class TitleDemo:
    """A piloted night behind the title (and in the launcher preview), without sound."""

    def __init__(self, seed=None):
        self.k = random.randrange(1000) if seed is None else seed
        self.new()

    def new(self):
        self.k += 1
        self.g = Game("normal", players=1, seed=self.k, demo=True, auto=True, night=1 + self.k % 5)
        self.g.banner_t = 0
        for pl in self.g.players:
            pl.pilot = Pilot()
            pl.oil_max = pl.oil = 99
        self.age = 0.0
        self.start = self.g.night

    def scene(self, cols, rows, dt):
        layout(cols, rows, hud=False)
        g = self.g
        n = max(1, int(math.ceil(min(0.1, max(0.0, dt)) / (1 / 60))))
        for _ in range(n):
            g.update(min(0.1, max(0.0, dt)) / n)
        self.age += dt
        if g.state == "over" or g.night > self.start or self.age > 90:
            self.new()
        return render(self.g, cols, rows, hud=False)


class AutoRun:
    """Auto mode: the real game, played by the pilot. Scores are never recorded."""
    STEP = 1 / 60
    OVER_SHOW = 3.5

    def __init__(self, diff, sound=True, seed=None):
        self.diff, self.sound, self.seed = diff, sound, seed
        self.auto = AutoMode()
        self.rounds = 0
        self.new()

    def new(self):
        self.rounds += 1
        seed = None if self.seed is None else self.seed + self.rounds
        self.g = Game(self.diff, players=1, seed=seed, demo=not self.sound, auto=True)
        for pl in self.g.players:
            pl.pilot = Pilot()
        self.over_t = 0.0

    def key(self, k):
        a = self.auto.key(k)
        if a == "sound" and SND.toggle():
            SND.play("sound_on")
        return a

    def frame(self, dt, cols, rows, draw=True):
        g = self.g
        if g.state == "over":
            self.over_t += self.auto.scale(dt) / max(1.0, self.auto.speed)
            if self.over_t >= self.OVER_SHOW:
                self.new()
                g = self.g
        else:
            for _ in range(self.auto.steps(dt, self.STEP)):
                g.update(self.STEP)
                if g.state == "over":
                    break
        if not draw:
            return None
        cv = render(g, cols, rows)
        if g.state == "over":
            render_over(g, cv, False, auto=True)
        self.auto.banner(cv, extra="%s, night %d" % (self.diff, g.night))
        return cv


ITEMS = ["Play             one lamplighter", "Two lamplighters race for the lamps", "%-16s the pilot walks" % AUTO_LABEL]


def best_line():
    rec = load_scores().get(GAME, {})
    parts = ["%s %d" % (d, rec[d]) for d in DIFFS if d in rec]
    if not parts:
        return None
    return "best: " + ", ".join(parts) + ("   furthest night %d" % rec["night"] if "night" in rec else "")


def render_menu(demo, cols, rows, dt, sel, diff, help_=False):
    cv = demo.scene(cols, rows, dt)
    title_screen(cv, "LAMPWALK", "light the harbour town's lamps at dusk", ITEMS, sel, best_line(),
                 extra=["", "difficulty  < %s >" % diff, "            %s" % DIFF_TEXT[diff]],
                 keys="Up/Down choose   Left/Right difficulty   Enter start   M %s   ? help   Esc back"
                      % SND.label().lower(), help_lines=HELP, show_help=help_, dim=0.45)
    return cv


def too_small(term):
    term.write("\x1b[0m\x1b[2J\x1b[HPlease make the window larger (60x22).")


def play(term, players, diff):
    """One game (and more with Enter after it). Returns when the player goes back to the title."""
    while True:
        g = Game(diff, players=players)
        g.best = load_scores().get(GAME, {}).get(diff, 0)
        last = time.time()
        record = None
        back = again = False
        while True:
            now = time.time()
            dt = min(0.1, now - last)
            last = now
            for k in term.keys(0):
                if g.state == "over":
                    if k in ("q", "esc"):
                        back = True
                    elif k in ("enter", " ") and g.state_t > 0.8:
                        again = True
                    continue
                a = shared_key(k, g.paused, pause_keys=("esc", "p", "q"))
                if a == "pause":
                    g.paused = True
                    SND.play("pause")
                elif a == "resume":
                    g.paused = g.help = False
                elif a == "quit":
                    back = True
                elif a == "help":
                    g.help = not g.help
                    g.paused = True
                elif a == "sound":
                    if SND.toggle():
                        SND.play("sound_on")
                elif a is None:
                    if players == 1:
                        d = P1_KEYS.get(k, P2_KEYS.get(k))
                        if d is not None:
                            g.press(g.players[0], d)
                    else:
                        if k in P1_KEYS:
                            g.press(g.players[0], P1_KEYS[k])
                        elif k in P2_KEYS:
                            g.press(g.players[1], P2_KEYS[k])
            if back or again:
                break
            g.update(dt)
            if g.state == "over" and record is None:
                record = False
                if players == 1:
                    record = submit(GAME, diff, g.players[0].score)
                    submit(GAME, "night", g.night)
            cols, rows = term.size()
            if cols < 60 or rows < 22:
                too_small(term)
                time.sleep(0.2)
                continue
            cv = render(g, cols, rows)
            if g.state == "over":
                render_over(g, cv, record)
            term.write(cv.emit())
            time.sleep(max(0, 1 / 60 - (time.time() - now)))
        if back:
            return


def run_auto(term, diff):
    run = AutoRun(diff)
    last = time.time()
    while True:
        now = time.time()
        dt, last = min(0.1, now - last), now
        for k in term.keys(0):
            if run.key(k) == "stop":
                return
        cols, rows = term.size()
        if cols < 60 or rows < 22:
            too_small(term)
            time.sleep(0.2)
            continue
        term.write(run.frame(dt, cols, rows).emit())
        time.sleep(max(0, 1 / 60 - (time.time() - now)))


def main():
    with Terminal() as term:
        demo = TitleDemo()
        sel, di, help_ = 0, 1, False
        last = time.time()
        while True:
            now = time.time()
            dt, last = min(0.1, now - last), now
            cols, rows = term.size()
            if cols < 60 or rows < 22:
                too_small(term)
                if any(k in ("q", "esc") for k in term.keys(0.3)):
                    return
                last = time.time()
                continue
            term.write(render_menu(demo, cols, rows, dt, sel, DIFFS[di], help_).emit())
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
                    sel = (sel - 1) % len(ITEMS)
                    SND.play("menu")
                elif k in ("down", "s"):
                    sel = (sel + 1) % len(ITEMS)
                    SND.play("menu")
                elif k in ("left", "a", "right", "d"):
                    di = (di + (1 if k in ("right", "d") else -1)) % len(DIFFS)
                    SND.play("menu")
                elif k == "m":
                    if SND.toggle():
                        SND.play("sound_on")
                elif k in ("enter", " "):
                    SND.play("start")
                    go = True
            if go:
                if sel == 2:
                    run_auto(term, DIFFS[di])
                else:
                    play(term, sel + 1, DIFFS[di])
                last = time.time()


# =============================================================================================
# Self-test:  python3 lampwalk.py --selftest
# =============================================================================================
class FakeTerm:
    def __init__(self, script, size=(100, 32)):
        self.script = sorted(script)
        self.t0 = time.time()
        self.cols_rows = size
        self.frames = 0

    def keys(self, timeout=0.0):
        now = time.time() - self.t0
        out = [k for t, k in self.script if t <= now]
        self.script = [(t, k) for t, k in self.script if t > now]
        return out

    def size(self):
        return self.cols_rows

    def write(self, s):
        self.frames += 1


def screenshot(cols=100, rows=32):
    quiet, SND.enabled = SND.enabled, False
    try:
        g = Game("normal", players=1, seed=11, auto=True)
        g.banner_t = 0
        pl = g.players[0]
        pl.pilot = Pilot()
        for _ in range(60 * 200):
            g.update(1 / 60)
            if g.state != "play":
                continue
            if sum(g.lamps) >= 2 and pl.alive and not pl.hop and 4 <= pl.row <= 8 and \
                    g.lanes[pl.row].kind in ("water", "bridge") and g.coin:
                break
        pl.pilot = None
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

    def fresh(**kw):
        g = Game("normal", seed=kw.pop("seed", 5), **kw)
        g.banner_t = 0
        return g

    # every night can be built, and the lanes keep their promises
    for n in range(1, 11):
        for d in DIFFS:
            lanes, weather = make_night(n, d, 3)
            for r in range(2, START_ROW):
                ln = lanes[r]
                assert ln is not None
                for m in ln.movers:
                    assert ln.pad >= m.len + 1 - 1e-9, (n, r, ln.kind)
    # riding a barge carries the lamplighter
    g = fresh()
    r = next(r for r in range(2, START_ROW) if g.lanes[r].kind == "water")
    ln = g.lanes[r]
    ln.v = 1.0
    ln.movers = [Mover(0.0, 5, "barge")]
    ln.set_period(GW + 14)
    g.lt = 3.0 + ln.pad                         # the barge's stern at x = 3
    m = ln.movers[0]
    pl = g.players[0]
    pl.row, pl.x = r, ln.at(m, g.lt) + 1.5
    x0 = pl.x
    for _ in range(60):
        g.update(1 / 60)
    assert pl.alive and abs(pl.x - (x0 + 1.0)) < 0.05, (pl.x, x0)
    # stepping off into the water drowns; the barge carried to the edge sweeps away
    g = fresh()
    pl = g.players[0]
    r = next(r for r in range(2, START_ROW) if g.lanes[r].kind == "water")
    g.lanes[r].movers = []
    pl.row, pl.x = r + 1, 7.0
    g.lanes[r + 1] = Lane("walk")
    lives = pl.lives
    g.press(pl, 0)
    for _ in range(20):
        g.update(1 / 60)
    assert pl.dead > 0 and pl.cause == "drown" and pl.lives == lives - 1, (pl.cause, pl.lives)
    g = fresh()
    pl = g.players[0]
    ln = g.lanes[r]
    ln.v = 2.0
    ln.movers = [Mover(0.0, 5, "barge")]
    ln.set_period(GW + 14)
    pl.row, pl.x = r, 12.0
    m = ln.movers[0]
    g.lt = (12.0 - 1.5 + ln.pad) / 2.0
    for _ in range(120):
        g.update(1 / 60)
        if pl.dead > 0:
            break
    assert pl.cause == "swept", pl.cause
    # traffic runs you down; the pause stops the world
    g = fresh()
    pl = g.players[0]
    r = next(r for r in range(2, START_ROW) if g.lanes[r].kind == "street")
    ln = g.lanes[r]
    ln.v = 2.0
    ln.movers = [Mover(0.0, 2, "cart")]
    ln.set_period(GW + 10)
    g.lt = (3.0 + ln.pad) / 2.0                 # the cart's nose is at x = 5
    pl.row, pl.x = r, 6.0
    lt = g.lt
    g.paused = True
    g.update(0.5)
    assert g.lt == lt and pl.alive
    g.paused = False
    for _ in range(60):
        g.update(1 / 60)
    assert pl.cause == "hit", pl.cause
    # a lamp: light it from the street below, a lit lamp cannot be lit twice, the lamplighter starts again
    g = fresh()
    pl = g.players[0]
    g.lanes[2] = Lane("walk")
    pl.row, pl.x = 2, 4.0
    g.press(pl, 0)
    for _ in range(20):
        g.update(1 / 60)
    assert g.lamps == [False, True, False, False, False] and pl.score >= 50 and pl.light_t > 0
    for _ in range(60):
        g.update(1 / 60)
    assert pl.row == START_ROW and pl.lives == DIFF["normal"]["lives"]
    assert g.hop_target(2, 4.0, 0) is None and g.hop_target(2, 5.0, 0) is None and g.hop_target(2, 7.0, 0)
    # all five lamps: the night is lit, then the next night, faster
    g = fresh()
    pl = g.players[0]
    v1 = max(abs(ln.v) for ln in g.lanes if ln is not None)
    g.lanes[2] = Lane("walk")
    for c in LAMP_COLS:
        pl.light_t = 0
        pl.row, pl.x = 2, float(c)
        g.press(pl, 0)
        for _ in range(12):
            g.update(1 / 60)
    assert g.state == "clear" and all(g.lamps), (g.state, g.lamps)
    sc = pl.score
    for _ in range(int(3.6 * 60)):
        g.update(1 / 60)
    assert g.night == 2 and g.state == "play" and not any(g.lamps) and pl.score >= sc
    assert make_night(5, "normal", 5)[1] == "ice"
    v2 = max(abs(ln.v) for ln in make_night(4, "normal", 5)[0] if ln is not None and ln.kind == "tram")
    v0 = max(abs(ln.v) for ln in make_night(1, "normal", 5)[0] if ln is not None and ln.kind == "tram")
    assert v2 > v0 and v1 > 0
    # the oil runs out: the flame dies with the lamplighter
    g = fresh()
    pl = g.players[0]
    for _ in range(int((DIFF["normal"]["oil"] + 0.5) * 60)):
        g.update(1 / 60)
    assert pl.cause == "oil" and pl.lives == DIFF["normal"]["lives"] - 1
    # game over when the lives are gone
    g = fresh()
    pl = g.players[0]
    pl.lives = 1
    g.die(pl, "hit")
    for _ in range(100):
        g.update(1 / 60)
    assert g.state == "over" and pl.out
    # lock gates and the swing bridge open and close; crates sink and come up
    g = fresh(night=1)
    lk = next(ln for ln in g.lanes if ln is not None and ln.kind == "lock")
    st = {lk.gate_open(0, t / 10) for t in range(200)}
    assert st == {True, False}
    assert lk.gate_of.get(1) is None and lk.gate_of.get(2) is not None
    br = next(ln for ln in make_night(2, "normal", 5)[0] if ln is not None and ln.bridge)
    assert {br.bridge_closed(t / 10) for t in range(200)} == {True, False}
    cr = Lane("water", 1.0)
    cr.movers = [Mover(0, 2, "crates", sink=0.0)]
    assert [cr.sunk(cr.movers[0], t) for t in (1.0, 5.5, 6.5)] == [0, 1, 2]
    # the watchman stops you for a word
    g = fresh()
    pl = g.players[0]
    w = Lane("walk")
    w.watch = (5.0, 9.0, 0.5, 0.0)
    g.lanes[11] = w
    pl.row, pl.x = 11, 5.0
    g.update(1 / 60)
    assert pl.stun > 0
    # coins and the cat
    g = fresh()
    pl = g.players[0]
    g.lanes[12] = Lane("walk")
    g.coin = [12, 7, 99.0]
    g.press(pl, 0)
    for _ in range(20):
        g.update(1 / 60)
    assert pl.score == 60 and g.coin is None, pl.score
    # the pilot crosses the town and lights lamps on every difficulty
    lit = {}
    for d in DIFFS:
        g = Game(d, seed=21, auto=True, demo=True)
        g.banner_t = 0
        g.players[0].pilot = Pilot()
        for _ in range(60 * 150):
            g.update(1 / 60)
            if g.state == "over" or g.night > 1:
                break
        lit[d] = sum(g.lamps) + 5 * (g.night - 1)
        assert lit[d] >= 2, (d, lit[d], g.players[0].lives)
    # two lamplighters at once
    g = Game("normal", players=2, seed=3, demo=True)
    for pl in g.players:
        pl.pilot = Pilot()
    for _ in range(60 * 40):
        g.update(1 / 60)
    assert sum(p.lamps for p in g.players) >= 1
    # renders: title, play, pause, help, over, clear, every weather, at several sizes
    for cols, rows in ((60, 22), (100, 32), (180, 50), (255, 80)):
        d = TitleDemo(seed=cols)
        for i in range(20):
            d.scene(cols, rows, 0.1)
        for sel in range(len(ITEMS)):
            render_menu(d, cols, rows, 0.05, sel, DIFFS[sel % 3], sel == 1).emit()
        for n in range(1, 6):
            g = Game("normal", players=1 + n % 2, seed=n, night=n)
            g.lamps[1] = True
            for i in range(30):
                g.update(1 / 30)
            render(g, cols, rows).emit()
        g.paused = True
        render(g, cols, rows).emit()
        g.help = True
        render(g, cols, rows).emit()
        g.paused = g.help = False
        g.state = "clear"
        render(g, cols, rows).emit()
        g.state = "over"
        cv = render(g, cols, rows)
        render_over(g, cv, True)
        cv.emit()
    try:
        TitleDemo().scene(20, 8, 0.1)
        raise AssertionError("a tiny scene should refuse")
    except ValueError:
        pass
    # speed of a frame in a big window
    g = Game("normal", seed=4, night=3)
    g.players[0].pilot = Pilot()
    render(g, 255, 80)
    t1 = time.time()
    for i in range(10):
        g.update(1 / 30)
        render(g, 255, 80).emit()
    ms = (time.time() - t1) * 100
    # auto mode and a play loop through a fake terminal
    term = FakeTerm([(0.1, "+"), (0.2, "+"), (0.5, " "), (0.6, "?"), (0.7, "x"), (0.8, " "), (1.4, "esc")])
    run_auto(term, "normal")
    assert term.frames > 5 and not term.script
    term = FakeTerm([(0.1, "w"), (0.3, "w"), (0.4, "a"), (0.6, "esc"), (0.7, "?"), (0.8, "esc"), (0.9, "esc"), (1.0, "q")])
    play(term, 1, "normal")
    assert term.frames > 5
    term = FakeTerm([(0.1, "w"), (0.15, "up"), (0.5, "esc"), (0.6, "q")])
    play(term, 2, "easy")
    assert not os.path.exists(tmp), "a score was written without a finished game"
    print("Self-test ok: ten nights x 3 levels built, riding, drowning, swept away, traffic, pause, lamps, a lit "
          "night and the next, oil, game over, gates, bridge, sinking crates, watchman, coins; pilot lit %s; two "
          "lamplighters; renders at four sizes; %.1f ms per frame at 255x80; auto mode, play loops (%.1fs)"
          % (", ".join("%s %d" % (d, lit[d]) for d in DIFFS), ms, time.time() - t0))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        main()
