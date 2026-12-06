#!/usr/bin/env python3
# Copyright (c) 2026 Matthias Wegner
# SPDX-License-Identifier: MIT (see the LICENSE file)
"""COILREEF - glowing sea serpents in a coral reef at night: eat, grow, and never bite a coil.

A serpent swims on and on through the reef; its body follows its head cell by cell. Every plankton mote it eats
makes it one segment longer. A pearl in its clam gives four segments and many points, a shrimp darts away from
the nearest head, a pufferfish makes the one who eats it three segments shorter, and a jellyfish glow lets a
serpent pass through its own coils for a few seconds. Coral, your own body or another serpent's ends the swim.
Some reefs have currents: swimming with one is fast, against it slow, and they carry the plankton along. Gaps in
the reef's rim lead through caves to the other side.

  * Solo reefs: eight reefs one after the other. Eat enough plankton and the gate at the top of the reef opens;
    swim through it into the next reef. Three lives, a best score per difficulty.
  * Party: one or two at one keyboard (W A S D against the arrow keys) with computer serpents (easy, normal,
    hard) up to four. The last serpent swimming takes the round; when the clock runs out, the longest one does.
  * LAN game: two to four people at their own computers, computer serpents in the empty places.

Keys: W A S D / arrows swim, Esc / P pause, ? help, V view, M sound.

Part of the ASCII ARCADE. Pure Python 3, no dependencies (macOS / Linux, truecolor terminal recommended).
Run:        python3 coilreef.py
Self-test:  python3 coilreef.py --selftest
"""
import math
import random
import sys
import time
from collections import deque

import arcadekit
import arcadenet
from arcadekit import (AUTO_LABEL, PAUSE_LINES, AutoMode, Canvas, KeyTerminal, clamp, draw_title, load_scores,
                       mix, overlay, shade, shared_key, submit, title_screen, title_width)
from arcadesound import Sound, load_settings, save_settings

GAME = "coilreef"
NAME = "COILREEF"
TAGLINE = "glowing sea serpents in a reef at night"
MIN_COLS, MIN_ROWS = 60, 22

GW, GH = 40, 24                  # the reef in cells
NCELL = GW * GH
DIRS = ((1, 0), (0, 1), (-1, 0), (0, -1))      # east, south, west, north
DT = 1 / 60                      # simulation step
INTRO = 2.4                      # countdown before a round
END_T = 3.0                      # a round's result on screen
ROUND_T = 100.0                  # party rounds: then the longest serpent wins
START_LEN = 4
GHOST_T = 6.0
CUR_WITH, CUR_AGAINST = 1.6, 0.62
SPEED = {"easy": 7.5, "normal": 9.0, "hard": 10.5}
PARTY_SPEED = 9.0
DIFFS = ("easy", "normal", "hard")
TARGETS = (1, 2, 3, 5)
LIVES = 3
GATE = (GW // 2 - 1, GW // 2)    # the solo gate: these two cells of the top rim
FOOD_LIFE = {"pearl": 12.0, "shrimp": 15.0, "puffer": 14.0, "jelly": 12.0}
FOOD_POINTS = {"mote": 10, "pearl": 50, "shrimp": 30, "puffer": 20, "jelly": 15}
FOOD_COL = {"mote": (120, 255, 220), "pearl": (250, 246, 240), "shrimp": (255, 140, 100), "puffer": (250, 220, 110),
            "jelly": (200, 140, 255)}
SERPENTS = [("AMBER", (255, 168, 56), (255, 240, 160)), ("JADE", (50, 220, 160), (200, 255, 230)),
            ("IRIS", (138, 128, 255), (226, 216, 255)), ("ROSE", (255, 86, 146), (255, 206, 226))]
P1_DIRS = {"d": 0, "s": 1, "a": 2, "w": 3}
P2_DIRS = {"right": 0, "down": 1, "left": 2, "up": 3}
WHITE = (255, 255, 255)
HUD_BG, HUD_FG, HUD_DIM = (8, 14, 26), (214, 226, 236), (130, 150, 176)
GOLD = (250, 214, 120)


def _arp(fs, d=0.05, v=0.3, w="tri", last=0.2):
    return [dict(w=w, f=f, d=d, v=v) for f in fs[:-1]] + [dict(w=w, f=fs[-1], d=last, v=v, r="lin")]


SND = Sound(GAME, {
    "eat": [dict(w="tri", f=880, f2=1320, d=0.05, v=0.22), dict(w="sine", f=1760, d=0.05, v=0.1)],
    "pearl": _arp([988, 1319, 1568, 1976], 0.045, 0.26, "tri", 0.25),
    "shrimp": [dict(w="square", f=740, f2=1100, d=0.06, v=0.2, duty=0.25), dict(w="tri", f=1480, d=0.08, v=0.2)],
    "puffer": [dict(w="saw", f=520, f2=180, d=0.22, v=0.2), dict(w="noise", f=2000, f2=400, d=0.15, v=0.12, at=0)],
    "jelly": [dict(w="sine", f=660, f2=990, d=0.3, v=0.24, vib=(9, 0.4)), dict(w="tri", f=1320, d=0.25, v=0.12, at=0.05)],
    "spawn": [dict(w="sine", f=1200, f2=1600, d=0.08, v=0.1)],
    "gate": _arp([523, 659, 784, 1047, 1319], 0.07, 0.3, "square", 0.35),
    "clear": [dict(w="tri", f=f, d=0.09, v=0.3) for f in (659, 784, 988, 1319)] +
             [dict(w="tri", f=1568, d=0.5, v=0.3, vib=(6, 0.2), r="lin")],
    "crash": [dict(w="noise", f=1200, f2=80, d=0.5, v=0.5), dict(w="tri", f=660, f2=110, d=0.35, v=0.25, at=0)],
    "wrap": [dict(w="noise", f=600, f2=2400, d=0.14, v=0.12)],
    "tick": [dict(w="square", f=660, d=0.07, v=0.22, duty=0.3)],
    "go": [dict(w="square", f=1320, d=0.05, v=0.24, duty=0.3), dict(w="tri", f=1760, d=0.22, v=0.26, vib=(7, 0.2))],
    "round": _arp([659, 784, 988, 1319], 0.06, 0.28, "square", 0.3),
    "draw": [dict(w="tri", f=440, f2=415, d=0.2, v=0.26), dict(w="tri", f=330, f2=311, d=0.3, v=0.26)],
    "win": [dict(w="tri", f=f, d=0.11, v=0.32) for f in (523, 659, 784, 1047, 784, 1047, 1319)] +
           [dict(w="tri", f=1568, d=0.8, v=0.34, vib=(6, 0.25), r="lin")],
    "over": [dict(w="tri", f=523, d=0.18, v=0.34), dict(w="tri", f=466, d=0.18, v=0.34), dict(w="tri", f=392, d=0.18, v=0.34),
             dict(w="tri", f=330, f2=262, d=0.7, v=0.36, r="lin")],
    "menu": [dict(w="tri", f=660, d=0.025, v=0.2)],
    "start": [dict(w="tri", f=523, d=0.06, v=0.3), dict(w="tri", f=784, d=0.06, v=0.3), dict(w="tri", f=1047, d=0.16, v=0.3)],
    "pause": [dict(w="tri", f=523, f2=392, d=0.07, v=0.22)],
    "sound_on": [dict(w="tri", f=440, d=0.06, v=0.35), dict(w="tri", f=880, d=0.12, v=0.35)],
})


def help_lines(kitty=True):
    return ["COILREEF - keys", "",
            "W A S D    serpent 1 (Amber) swims",
            "arrows     serpent 2 (Jade) swims",
            "           alone at the keyboard: either set",
            "           LAN game: every serpent at its own computer",
            "Esc / P    pause menu (Q there: quit, M sound, V view)",
            "?          this help", "",
            "Tap a direction to turn; two quick taps make two turns.",
            "Eat plankton motes to grow. Coral, your own coils or",
            "another serpent end the swim; head to head, both go.",
            "Pearl     +4 segments, 50 points     Shrimp  darts away",
            "Puffer    3 segments shorter         Jelly   swim through",
            "                                     your own coils (6 s)",
            "Currents: fast with them, slow against them; they carry",
            "the plankton. Gaps in the rim lead to the other side.",
            "Solo: eat enough to open the gate at the top, swim out.",
            "Party: last one swimming takes the round; when the",
            "clock runs out, the longest serpent does.", "",
            "Auto mode: computer serpents swim on their own",
            "(Space pause, +/- speed, Esc stop)."]


# =============================================================================================
# The reefs: a quarter is drawn by hand and mirrored into the other three, so every corner is fair
# =============================================================================================
REEFS = [
    dict(name="LAGOON", floor=((14, 34, 52), (30, 64, 74)), rock=(30, 26, 48),
         coral=[(236, 96, 140), (250, 146, 86), (150, 108, 232)], polyp=(255, 232, 176), cur=None, q=[
             "####################",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#.........##........",
             "#.........##........",
             "#...................",
             "#...................",
             "#..................."]),
    dict(name="BRAIN SHELF", floor=((16, 30, 50), (40, 58, 70)), rock=(34, 28, 44),
         coral=[(240, 170, 90), (230, 110, 120), (120, 200, 170)], polyp=(255, 246, 190), cur=None, q=[
             "####################",
             "#...................",
             "#...................",
             "#..............##...",
             "#..............###..",
             "#...............#...",
             "#...................",
             "#.....###.........##",
             "#....#####..........",
             "#.....###...........",
             "....................",
             "...................."]),
    dict(name="CURRENT RUN", floor=((10, 30, 56), (26, 56, 86)), rock=(24, 28, 52),
         coral=[(90, 200, 240), (230, 120, 200), (250, 190, 90)], polyp=(220, 250, 255), cur="lanes", q=[
             "####################",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#.........#.........",
             "####......###.......",
             "....................",
             "####.....#####......",
             "#...................",
             "#...........##......",
             "#...........##......"]),
    dict(name="FOUR ATOLLS", floor=((18, 38, 48), (44, 70, 70)), rock=(36, 30, 40),
         coral=[(250, 120, 100), (240, 210, 110), (110, 220, 140)], polyp=(255, 240, 200), cur=None, q=[
             "####################",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#.........#####.....",
             "#........##...##....",
             "#........#.....#....",
             "#........#.....#....",
             "#........##...##....",
             "#..........#.#......",
             "#..................."]),
    dict(name="STAGHORN", floor=((20, 28, 46), (46, 52, 66)), rock=(40, 30, 40),
         coral=[(250, 200, 150), (236, 136, 96), (200, 110, 220)], polyp=(255, 250, 220), cur=None, q=[
             "####################",
             "#............#...#..",
             "#............#...#..",
             "#............#...#..",
             "#............#...#..",
             "#............#...#..",
             "#............#......",
             "#...................",
             "#....#####..........",
             "#........#..........",
             "#........#........#.",
             "#........#........#."]),
    dict(name="WHIRLPOOL", floor=((8, 26, 54), (22, 50, 90)), rock=(22, 24, 56),
         coral=[(110, 160, 255), (180, 120, 255), (90, 230, 220)], polyp=(230, 240, 255), cur="whirl", q=[
             "####################",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#................###",
             "#...............####",
             "#...............####"]),
    dict(name="GROTTO", floor=((16, 24, 40), (36, 44, 60)), rock=(30, 24, 38),
         coral=[(200, 120, 230), (240, 100, 120), (240, 180, 110)], polyp=(250, 220, 255), cur=None, q=[
             "#######.....########",
             "#.....#.....#.......",
             "#.....#.....#.......",
             "#.....#.....#....###",
             "#...................",
             "#...................",
             "####...####...####..",
             "#.........#.........",
             "#.........#.........",
             "......#...#....##...",
             "......#........#....",
             "......#............."]),
    dict(name="ABYSS GATE", floor=((8, 18, 40), (22, 36, 66)), rock=(20, 18, 42),
         coral=[(120, 90, 240), (60, 200, 230), (236, 90, 170)], polyp=(200, 255, 250), cur="abyss", q=[
             "##########......####",
             "#...................",
             "#...................",
             "#...................",
             "#...................",
             "#...........##......",
             "#...........##......",
             "#.......##..........",
             "#.......##..........",
             "#..................#",
             "#..................#",
             "#....#####.........#"]),
]
SPAWNS = [((5, 4), 0), ((GW - 6, GH - 5), 2), ((GW - 6, 4), 2), ((5, GH - 5), 0)]


def cell(x, y):
    return (y % GH) * GW + (x % GW)


def cxy(c):
    return c % GW, c // GW


NB = [[cell(c % GW + dx, c // GW + dy) for dx, dy in DIRS] for c in range(NCELL)]


def _currents(kind, wall):
    cur = bytearray(NCELL)
    if not kind:
        return cur
    for c in range(NCELL):
        if wall[c]:
            continue
        x, y = cxy(c)
        d = None
        if kind == "lanes":
            d = 0 if y == 7 else 2 if y == GH - 8 else None
        elif kind == "whirl":
            dx, dy = x + 0.5 - GW / 2, (y + 0.5 - GH / 2) * 1.5
            r = math.hypot(dx, dy)
            if 5.0 < r < 10.5:
                tx, ty = -dy, dx                # clockwise on screen
                d = (0 if tx > 0 else 2) if abs(tx) > abs(ty) else (1 if ty > 0 else 3)
        elif kind == "abyss":
            d = 1 if x in (14, 15) else 3 if x in (GW - 16, GW - 15) else None
        if d is not None:
            cur[c] = d + 1
    return cur


def build_reef(i):
    r = REEFS[i]
    q = r["q"]
    assert len(q) == GH // 2 and all(len(row) == GW // 2 for row in q), r["name"]
    wall = bytearray(NCELL)
    for y in range(GH):
        qy = y if y < GH // 2 else GH - 1 - y
        for x in range(GW):
            qx = x if x < GW // 2 else GW - 1 - x
            wall[cell(x, y)] = q[qy][qx] == "#"
    for (x, y), d in SPAWNS:                   # the spawn lanes are always clear
        dx, dy = DIRS[d]
        for k in range(-START_LEN, 8):
            wall[cell(x + dx * k, y + dy * k)] = 0
    return wall, _currents(r["cur"], wall)


REEF_DATA = [build_reef(i) for i in range(len(REEFS))]


# =============================================================================================
# Serpents, food and the match
# =============================================================================================
class Serpent:
    def __init__(self, k, ctl, skill, name=None):
        self.k, self.ctl, self.skill = k, ctl, skill
        self.name = name or SERPENTS[k][0]
        self.col, self.glow = SERPENTS[k][1], SERPENTS[k][2]
        self.brain = Brain(skill, random.Random(k * 7919 + 3)) if ctl == "cpu" else None
        self.wins = 0
        self.score = 0
        self.body = []
        self.alive = False

    @property
    def human(self):
        return self.ctl != "cpu"

    def place(self, k, speed):
        (x, y), d = SPAWNS[k]
        dx, dy = DIRS[d]
        self.body = [cell(x - dx * i, y - dy * i) for i in range(START_LEN)]
        self.dir, self.queue = d, []
        self.acc, self.speed, self.grow = 0.0, speed, 0
        self.alive, self.ghost, self.old_tail = True, 0.0, None
        self.fresh, self.steps, self.wrapped = True, 0, False
        self.corpse, self.died_at, self.bubble = None, None, 0.0
        self.length_at_death = 0

    @property
    def head(self):
        return self.body[0]


class Food:
    def __init__(self, kind, c, t):
        self.kind, self.c, self.prev = kind, c, c
        self.mv = 1.0                     # 0..1: drift from prev to c
        self.mt = 0.5                     # time to the next move
        self.life = FOOD_LIFE.get(kind)
        self.born = t
        self.face = 0                     # direction of the last move (the shrimp's heading)


class Game:
    """mode: 'solo' (one serpent, reef after reef), 'party', 'lan', 'auto' or 'demo'. players: [(k, ctl, skill,
    name)], ctl 'p1'..'p4' for people, 'cpu' for the computer."""

    def __init__(self, players, mode="party", diff="normal", reef=-1, target=3, seed=None, quiet=False):
        self.rnd = random.Random(seed)
        self.mode, self.diff, self.reef_sel, self.target, self.quiet = mode, diff, reef, target, quiet
        self.serpents = [Serpent(k, ctl, skill, name) for k, ctl, skill, name in players]
        for sp in self.serpents:
            if sp.brain:
                sp.brain.rnd = random.Random(self.rnd.random())
        self.t = 0.0
        self.acc = 0.0
        self.round_no = 0
        self.reef_base = self.rnd.randrange(len(REEFS)) if reef < 0 and mode in ("auto", "demo") else 0
        self.parts, self.pops = [], []
        self.paused = self.help = False
        self.winner = self.round_winner = None
        self.lives = LIVES
        self.reef_i = max(0, reef) if mode == "solo" else 0
        self.won = False
        self.record = False
        self.events = []
        self.new_round()

    @property
    def solo(self):
        return self.mode == "solo" or (self.mode == "auto" and len(self.serpents) == 1)

    def sfx(self, name, vol=1.0):
        self.events.append(name)
        if not self.quiet:
            SND.play(name, vol=vol)

    # --- rounds and reefs ------------------------------------------------------------------
    def new_round(self):
        if not self.solo:
            self.reef_i = self.reef_sel if self.reef_sel >= 0 else (self.reef_base + self.round_no) % len(REEFS)
        w, cur = REEF_DATA[self.reef_i]
        self.wall, self.cur = bytearray(w), cur
        self.cur_cells = [c for c in range(NCELL) if cur[c]]
        self.gate_open = False
        self.eaten = 0
        self.need = 10 + 2 * self.reef_i
        self.foods = {}
        self.round_t = 0.0
        self.next_special = self.rnd.uniform(5, 9)
        speed = SPEED[self.diff] + 0.3 * self.reef_i if self.solo else PARTY_SPEED
        for i, sp in enumerate(self.serpents):
            sp.place(i % 4, speed)
            if self.solo:
                sp.grow = 2 * self.reef_i          # deeper reefs: a longer serpent from the start
        self.fill_motes()
        self.state, self.state_t = "intro", 0.0
        self.round_winner = None
        self.tick_shown = 4

    def respawn(self):
        sp = self.serpents[0]
        sp.place(0, SPEED[self.diff] + 0.3 * self.reef_i)
        sp.grow = 2 * self.reef_i
        for c in sp.body + [NB[sp.head][sp.dir], NB[NB[sp.head][sp.dir]][sp.dir]]:
            self.foods.pop(c, None)
        self.state, self.state_t = "intro", INTRO - 1.0
        self.tick_shown = 2

    # --- food --------------------------------------------------------------------------------
    def occupied(self):
        occ = set()
        for sp in self.serpents:
            if sp.alive:
                occ.update(sp.body)
        return occ

    def free_cell(self, near_heads=2):
        occ = self.occupied()
        heads = [cxy(sp.head) for sp in self.serpents if sp.alive]
        for _ in range(300):
            c = self.rnd.randrange(NCELL)
            if self.wall[c] or c in occ or c in self.foods:
                continue
            x, y = cxy(c)
            if y == 0 or y == GH - 1 or x == 0 or x == GW - 1:
                continue                        # never in a tunnel mouth
            if any(abs(x - hx) + abs(y - hy) <= near_heads for hx, hy in heads):
                continue
            return c
        return None

    def motes_wanted(self):
        return 3 + (self.reef_i // 3) if self.solo else 2 + len(self.serpents)

    def fill_motes(self):
        while sum(1 for f in self.foods.values() if f.kind == "mote") < self.motes_wanted():
            c = self.free_cell()
            if c is None:
                return
            self.foods[c] = Food("mote", c, self.t)

    def spawn_special(self):
        have = {f.kind for f in self.foods.values()}
        kinds = [k for k, w in (("pearl", 3), ("shrimp", 3), ("puffer", 2), ("jelly", 2)) for _ in range(w) if k not in have]
        if not kinds:
            return
        c = self.free_cell(3)
        if c is not None:
            kind = self.rnd.choice(kinds)
            self.foods[c] = Food(kind, c, self.t)
            self.sfx("spawn", 0.5)

    def food_free(self, c, occ):
        return not self.wall[c] and c not in occ and c not in self.foods

    def move_food(self, f, c):
        x0, y0 = cxy(f.c)
        x1, y1 = cxy(c)
        for d, (dx, dy) in enumerate(DIRS):
            if cell(x0 + dx, y0 + dy) == c:
                f.face = d
        del self.foods[f.c]
        f.prev, f.c, f.mv = f.c, c, 0.0
        if abs(x1 - x0) + abs(y1 - y0) != 1:
            f.prev = c                          # through a tunnel: no glide across the reef
        self.foods[c] = f

    def drift_food(self):
        occ = None
        heads = [sp.head for sp in self.serpents if sp.alive]
        for f in list(self.foods.values()):
            f.mv = min(1.0, f.mv + DT / 0.22)
            if f.life is not None:
                f.life -= DT
                if f.life <= 0:
                    del self.foods[f.c]
                    self.burst(f.c, FOOD_COL[f.kind], 6, 0.6)
                    continue
            f.mt -= DT
            if f.mt > 0:
                continue
            if occ is None:
                occ = self.occupied()
            c = f.c
            cur = self.cur[c]
            nxt = None
            if f.kind == "shrimp":
                f.mt = 0.26
                hx = [(cxy(h), h) for h in heads]
                x, y = cxy(c)
                near = min((abs(x - a) + abs(y - b) for (a, b), _ in hx), default=99)
                if near <= 6:
                    best = None
                    for n in NB[c]:
                        if not self.food_free(n, occ):
                            continue
                        nx, ny = cxy(n)
                        dd = min(abs(nx - a) + abs(ny - b) for (a, b), _ in hx)
                        free = sum(1 for m in NB[n] if not self.wall[m] and m not in occ)
                        sc = dd * 2 + free + self.rnd.random()
                        if best is None or sc > best[0]:
                            best = (sc, n)
                    if best and best[0] > near * 2 + 1:
                        nxt = best[1]
                elif self.rnd.random() < 0.3:
                    nxt = self.rnd.choice(NB[c])
                    f.mt = 0.5
            elif f.kind == "pearl":
                f.mt = 9.0
            elif cur:
                nxt = NB[c][cur - 1]
                f.mt = 0.55
            elif f.kind in ("puffer", "jelly"):
                f.mt = 0.9 if f.kind == "puffer" else 1.2
                if self.rnd.random() < 0.45:
                    nxt = NB[c][self.rnd.randrange(4) if f.kind == "puffer" else self.rnd.choice((3, 3, 0, 2))]
            else:
                f.mt = 0.5
            if nxt is not None and self.food_free(nxt, occ) and nxt not in heads:
                self.move_food(f, nxt)

    def eat(self, sp, f):
        del self.foods[f.c]
        mult = 1.0 + 0.25 * self.reef_i if self.solo else 1.0
        sp.score += int(FOOD_POINTS[f.kind] * mult)
        x, y = cxy(f.c)
        col = FOOD_COL[f.kind]
        if f.kind == "mote":
            sp.grow += 1
            self.sfx("eat", 0.7)
            self.burst(f.c, col, 5, 0.5)
        elif f.kind == "pearl":
            sp.grow += 4
            self.sfx("pearl")
            self.burst(f.c, col, 14, 0.9)
            self.pop(f.c, "+4", col)
        elif f.kind == "shrimp":
            sp.grow += 2
            self.sfx("shrimp")
            self.burst(f.c, col, 9, 0.7)
            self.pop(f.c, "+2", col)
        elif f.kind == "puffer":
            cut = min(3, len(sp.body) - 3)
            for _ in range(max(0, cut)):
                t = sp.body.pop()
                self.burst(t, sp.col, 3, 0.5)
            sp.grow = 0
            sp.old_tail = None
            self.sfx("puffer")
            self.burst(f.c, col, 12, 0.8)
            self.pop(f.c, "-3", col)
        elif f.kind == "jelly":
            sp.ghost = GHOST_T
            self.sfx("jelly")
            self.burst(f.c, col, 14, 1.0)
            self.pop(f.c, "GLOW", col)
        if self.solo and f.kind != "puffer" and f.kind != "jelly":
            self.eaten += 1
            if not self.gate_open and self.eaten >= self.need:
                self.gate_open = True
                for gx in GATE:
                    self.wall[cell(gx, 0)] = 0
                self.sfx("gate")
                self.pop(cell(GW // 2, 1), "GATE OPEN", GOLD)

    # --- effects ------------------------------------------------------------------------------
    def burst(self, c, col, n, spd):
        if self.mode == "demo" and len(self.parts) > 200:
            return
        x, y = cxy(c)
        for _ in range(n):
            a = self.rnd.uniform(0, 6.283)
            v = self.rnd.uniform(0.3, 1.0) * spd * 3
            life = self.rnd.uniform(0.35, 0.8)
            self.parts.append([x + 0.5, y + 0.5, math.cos(a) * v, math.sin(a) * v, life, life, col])

    def pop(self, c, text, col):
        x, y = cxy(c)
        self.pops.append([x + 0.5, y + 0.5, text, col, 1.1])

    # --- the clock ------------------------------------------------------------------------------
    def update(self, dt, ctl=None):
        if self.paused:
            return
        self.acc += dt
        n = 0
        while self.acc >= DT and n < 8:
            self.acc -= DT
            self.step(ctl)
            n += 1
        if n == 8:
            self.acc = 0.0

    def step(self, ctl=None):
        self.t += DT
        self.state_t += DT
        for p in self.parts:
            p[0] += p[2] * DT
            p[1] += p[3] * DT
            p[2] *= 0.96
            p[3] *= 0.96
            p[4] -= DT
        self.parts = [p for p in self.parts if p[4] > 0]
        for p in self.pops:
            p[1] -= 0.8 * DT
            p[4] -= DT
        self.pops = [p for p in self.pops if p[4] > 0]
        if ctl is not None:
            for sp in self.serpents:
                if sp.human and sp.alive:
                    for d in ctl.turns(sp.ctl):
                        if len(sp.queue) < 3:
                            sp.queue.append(d)
        st = self.state
        if st == "intro":
            left = int(math.ceil((INTRO - self.state_t) / 0.8))
            if 0 < left < self.tick_shown:
                self.tick_shown = left
                self.sfx("tick", 0.6)
            if self.state_t >= INTRO:
                self.state, self.state_t = "play", 0.0
                self.sfx("go", 0.7)
            return
        if st == "roundend":
            if self.state_t >= END_T:
                best = max(self.serpents, key=lambda s: s.wins)
                if best.wins >= self.target:
                    self.state, self.state_t, self.winner = "over", 0.0, best
                    humans = [s for s in self.serpents if s.human]
                    self.sfx("over" if humans and not best.human and self.mode == "party" else "win")
                else:
                    self.round_no += 1
                    self.new_round()
            return
        if st == "dead":
            if self.state_t >= 1.8:
                if self.lives > 0:
                    self.respawn()
                else:
                    self.state, self.state_t = "over", 0.0
                    self.sfx("over")
            return
        if st == "cleared":
            if self.state_t >= 2.6:
                if self.reef_i >= len(REEFS) - 1:
                    self.won = True
                    self.state, self.state_t = "over", 0.0
                    self.sfx("win")
                else:
                    self.reef_i += 1
                    sc = self.serpents[0].score
                    self.new_round()
                    self.serpents[0].score = sc
            return
        if st != "play":
            return
        self.round_t += DT
        self.move_serpents()
        if self.state != "play":
            return
        self.drift_food()
        self.next_special -= DT
        if self.next_special <= 0:
            self.next_special = self.rnd.uniform(6, 12)
            self.spawn_special()
        self.fill_motes()
        for sp in self.serpents:
            if sp.alive:
                sp.ghost = max(0.0, sp.ghost - DT)
                sp.bubble -= DT
                if sp.bubble <= 0:
                    sp.bubble = self.rnd.uniform(0.25, 0.7)
                    x, y = cxy(sp.head)
                    self.parts.append([x + 0.5 + self.rnd.uniform(-0.3, 0.3), y + 0.5, self.rnd.uniform(-0.2, 0.2),
                                       -self.rnd.uniform(0.3, 0.7), 1.2, 1.2, None])
        if not self.solo:
            alive = [s for s in self.serpents if s.alive]
            if len(self.serpents) >= 2 and len(alive) <= 1:
                self.end_round(alive[0] if alive else None)
            elif self.round_t >= ROUND_T:
                alive.sort(key=lambda s: -len(s.body))
                w = alive[0] if len(alive) == 1 or len(alive[0].body) > len(alive[1].body) else None
                self.end_round(w)

    def end_round(self, w):
        self.state, self.state_t, self.round_winner = "roundend", 0.0, w
        if w:
            w.wins += 1
            self.sfx("round")
        else:
            self.sfx("draw")

    def factor(self, sp):
        cu = self.cur[sp.head]
        if not cu:
            return 1.0
        if cu - 1 == sp.dir:
            return CUR_WITH
        if (cu + 1) % 4 == sp.dir:
            return CUR_AGAINST
        return 1.0

    def move_serpents(self):
        movers = []
        for sp in self.serpents:
            if not sp.alive:
                continue
            sp.acc += sp.speed * self.factor(sp) * DT
            if sp.acc >= 1.0:
                sp.acc -= 1.0
                movers.append(sp)
        if not movers:
            return
        for sp in movers:
            if sp.brain:
                sp.dir = sp.brain.decide(self, sp)
            else:
                while sp.queue:
                    d = sp.queue.pop(0)
                    if d == sp.dir or d == (sp.dir + 2) % 4:
                        continue
                    sp.dir = d
                    break
            sp.nh = NB[sp.head][sp.dir]
            hx, hy = cxy(sp.head)
            nx, ny = cxy(sp.nh)
            sp.wrapped = abs(nx - hx) + abs(ny - hy) != 1
        for sp in movers:
            if sp.grow > 0:
                sp.grow -= 1
                sp.old_tail = None
            else:
                sp.old_tail = sp.body.pop()
        occ = {}
        for sp in self.serpents:
            if sp.alive:
                for i, c in enumerate(sp.body):
                    occ[c] = sp
        count = {}
        for sp in movers:
            count[sp.nh] = count.get(sp.nh, 0) + 1
        dead = []
        for sp in movers:
            nh = sp.nh
            if self.wall[nh]:
                dead.append(sp)
            elif count[nh] > 1:
                dead.append(sp)
            elif nh in occ and not (occ[nh] is sp and sp.ghost > 0):
                dead.append(sp)
        for sp in movers:
            if sp in dead:
                if sp.old_tail is not None:
                    sp.body.append(sp.old_tail)
                    sp.old_tail = None
                continue
            sp.body.insert(0, sp.nh)
            sp.steps += 1
            sp.fresh = False
            if sp.wrapped:
                self.sfx("wrap", 0.4)
            if self.solo and self.gate_open and cxy(sp.nh)[1] == 0 and cxy(sp.nh)[0] in GATE:
                self.clear_reef(sp)
                return
            f = self.foods.get(sp.nh)
            if f:
                self.eat(sp, f)
        for sp in dead:
            self.kill(sp)

    def kill(self, sp):
        sp.alive = False
        sp.died_at = self.t
        sp.corpse = list(sp.body)
        sp.length_at_death = len(sp.body)
        self.sfx("crash")
        for i, c in enumerate(sp.body):
            if i % 2 == 0:
                self.burst(c, sp.col, 3, 0.6)
        if self.solo:
            self.lives -= 1
            self.state, self.state_t = "dead", 0.0
            return
        dropped = 0
        for i, c in enumerate(sp.body):        # a lost serpent leaves plankton behind
            if i % 2 == 1 and dropped < 10 and not self.wall[c] and c not in self.foods:
                if not any(o.alive and c in o.body for o in self.serpents):
                    self.foods[c] = Food("mote", c, self.t)
                    dropped += 1

    def clear_reef(self, sp):
        bonus = 100 * (self.reef_i + 1) + 5 * len(sp.body)
        sp.score += bonus
        self.state, self.state_t = "cleared", 0.0
        self.clear_bonus = bonus
        self.sfx("clear")
        self.burst(sp.head, GOLD, 20, 1.2)


# =============================================================================================
# The computer: a breadth-first search to the food, a flood fill so it never swims into a pocket it cannot
# leave, and a wary eye on the other heads
# =============================================================================================
def bfs_dist(blocked, sources):
    dist = [-1] * NCELL
    dq = deque()
    for s in sources:
        if dist[s] < 0:
            dist[s] = 0
            dq.append(s)
    while dq:
        c = dq.popleft()
        d = dist[c] + 1
        for n in NB[c]:
            if dist[n] < 0 and not blocked[n]:
                dist[n] = d
                dq.append(n)
    return dist


def flood(blocked, start, cap):
    seen = {start}
    dq = deque([start])
    while dq and len(seen) < cap:
        c = dq.popleft()
        for n in NB[c]:
            if n not in seen and not blocked[n]:
                seen.add(n)
                dq.append(n)
    return len(seen)


def tflood(wait, start, cap):
    """Like flood, but a body cell counts as open once the body has slid off it: wait[c] is the number of
    moves until c is free (0 open, 255 coral). Returns how many cells can be reached."""
    seen = {start}
    dq = deque([(start, 1)])
    while dq and len(seen) < cap:
        c, d = dq.popleft()
        for n in NB[c]:
            if n not in seen and wait[n] <= d:
                seen.add(n)
                dq.append((n, d + 1))
    return len(seen)


class Brain:
    PARAMS = {"easy": dict(noise=5.0, wander=0.1, space=0.4, wary=0.0),
              "normal": dict(noise=1.5, wander=0.02, space=1.4, wary=6.0),
              "hard": dict(noise=0.3, wander=0.0, space=2.2, wary=25.0)}

    def __init__(self, skill, rnd):
        self.p = self.PARAMS.get(skill, self.PARAMS["normal"])
        self.rnd = rnd

    def decide(self, g, sp):
        blocked = bytearray(g.wall)
        for o in g.serpents:
            if not o.alive:
                continue
            body = o.body if o.grow > 0 or o is not sp and o.acc < 0.5 else o.body[:-1]
            for c in body:
                blocked[c] = 1
        if g.solo and g.gate_open:
            targets = [cell(x, 0) for x in GATE]
        else:
            targets = [c for c, f in g.foods.items() if f.kind != "puffer" or len(sp.body) > 16]
        danger = set()
        for o in g.serpents:
            if o.alive and o is not sp:
                danger.update(NB[o.head])
        dist = bfs_dist(blocked, targets) if targets else None
        timed = self.p["space"] >= 0.9
        if timed:
            wait = bytearray(255 if w else 0 for w in g.wall)
            for o in g.serpents:
                if o.alive:
                    n = len(o.body)
                    for i, c in enumerate(o.body):
                        wait[c] = min(254, n - i + o.grow)
        need = int(len(sp.body) * self.p["space"]) + 2
        options = []
        for d in range(4):
            if d == (sp.dir + 2) % 4:
                continue
            nc = NB[sp.head][d]
            own = nc in sp.body and sp.ghost > 0.3
            if blocked[nc] and not own:
                continue
            if timed:
                w2 = bytearray(wait)
                w2[nc] = 255
                space = tflood(w2, nc, need + 4)
            else:
                b2 = bytearray(blocked)
                b2[nc] = 1
                space = flood(b2, nc, need + 4) if need > 2 else 50
            sc = 0.0
            if dist is not None:
                dd = dist[nc]
                sc -= dd if dd >= 0 else 60
            if space < need:
                sc -= 400 + (need - space) * 8
            if nc in danger:
                sc -= self.p["wary"]
            cu = g.cur[nc]
            if cu and cu - 1 == d:
                sc += 0.4
            if d == sp.dir:
                sc += 0.2
            sc += self.rnd.uniform(0, self.p["noise"])
            options.append((sc, d))
        if not options:
            return sp.dir
        if self.p["wander"] and self.rnd.random() < self.p["wander"]:
            safe = [o for o in options if o[0] > -300]
            if safe:
                return self.rnd.choice(safe)[1]
        options.sort(reverse=True)
        return options[0][1]


# =============================================================================================
# Drawing: a fixed reef mapped onto the window; more pixels per cell give more detail (coral ridges and polyps,
# sand ripples, scales and fins), never more reef
# =============================================================================================
def hsh(x, y, s=0):
    h = (x * 374761393 + y * 668265263 + s * 2246822519) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return (h ^ (h >> 16)) / 4294967296.0


def layout(cols, play_rows):
    W, H = cols, play_rows * 2
    s = min(W / GW, H / GH)
    return s, (W - GW * s) / 2, (H - GH * s) / 2, W, H


_BASE = {}
_PHASE = {}
PHASES = 6


def _edge_dist(wall, cx, cy, fu, fv, want):
    """How far (in cells) a point inside cell (cx, cy) is from the nearest neighbouring cell whose wall flag is
    want (0: water, 1: coral); 9 when there is none next to it."""
    d = 9.0
    for k, (dx, dy) in enumerate(DIRS):
        n = cell(cx + dx, cy + dy)
        if (0 <= cx + dx < GW and 0 <= cy + dy < GH) and wall[n] == want:
            e = (1 - fu, 1 - fv, fu, fv)[k]
            if e < d:
                d = e
    for dx in (-1, 1):
        for dy in (-1, 1):
            if 0 <= cx + dx < GW and 0 <= cy + dy < GH and wall[cell(cx + dx, cy + dy)] == want:
                ex = (1 - fu) if dx > 0 else fu
                ey = (1 - fv) if dy > 0 else fv
                e = math.hypot(ex, ey)
                if e < d:
                    d = e
    return d


def build_base(geo, ri, wall):
    s, ox, oy, W, H = geo
    reef = REEFS[ri]
    cur = REEF_DATA[ri][1]
    f0, f1 = reef["floor"]
    rock, corals, polyp = reef["rock"], reef["coral"], reef["polyp"]
    df = clamp((s - 1.6) / 3.0, 0.0, 1.0)            # detail: 0 in the smallest window, 1 from ~4.6 px per cell
    us = [(x + 0.5 - ox) / s for x in range(W)]
    vs = [(y + 0.5 - oy) / s for y in range(H)]
    rows, floor = [], []
    for y in range(H):
        v = vs[y]
        cy = int(math.floor(v))
        fv = v - cy
        row = []
        fl = bytearray(W)
        for x in range(W):
            u = us[x]
            cx = int(math.floor(u))
            if not (0 <= cx < GW and 0 <= cy < GH):
                k = y / max(1, H)
                c = mix((6, 14, 28), (2, 4, 12), k)
                if hsh(x, y, 7) < 0.004:
                    c = (40, 80, 100)
                row.append(c)
                continue
            fu = u - cx
            ci = cy * GW + cx
            if wall[ci]:
                ed = _edge_dist(wall, cx, cy, fu, fv, 0)
                deep = clamp(ed / (0.45 * min(1.0, s / 4.0)), 0.0, 1.0)     # a rim a few pixels wide
                coral = corals[int(hsh(cx // 2, cy // 2, ri) * len(corals))]
                ridge = math.sin(u * 7.5 + 2.2 * math.sin(v * 4.3 + u * 0.7))
                tex = 0.84 + 0.2 * ridge * df
                c = shade(mix(rock, coral, 0.25 + 0.75 * deep), tex * (0.55 + 0.45 * deep))
                if fv < 0.22 and cy > 0 and not wall[ci - GW] and ed < 0.25:
                    c = mix(c, (255, 255, 255), 0.18 * (1 - ed / 0.25))          # moonlit rim
                if ed < 0.12 and (fv > 0.8 and cy < GH - 1 and not wall[ci + GW]):
                    c = shade(c, 0.6)
                if df > 0.15 and deep > 0.5:                                      # polyps
                    gx, gy = int(u * 3.2), int(v * 3.2)
                    if hsh(gx, gy, 11) < 0.32:
                        px, py = (gx + 0.5) / 3.2, (gy + 0.5) / 3.2
                        dd = math.hypot(u - px, v - py) * s
                        rr = max(0.55, 0.09 * s)
                        if dd < rr:
                            c = mix(polyp, coral, dd / rr * 0.6)
                        elif dd < rr * 2.0:
                            c = mix(c, polyp, 0.25 * (1 - (dd - rr) / rr))
                row.append(c)
                continue
            fl[x] = 1
            ripple = math.sin((u * 2.3 + 0.9 * math.sin(v * 0.9 + u * 0.35)) * 3.1)
            k = 0.45 + 0.18 * ripple * df + (0.05 if (cx + cy) & 1 else 0.0)
            c = mix(f0, f1, clamp(k, 0, 1))
            ed = _edge_dist(wall, cx, cy, fu, fv, 1)
            if ed < 0.7:
                c = shade(c, 0.5 + 0.5 * ed / 0.7)                               # shade at the coral's foot
            cu = cur[ci]
            if cu:
                c = mix(c, (60, 120, 170), 0.16)
                d = cu - 1
                a, b = ((fu, fv), (fv, fu), (-fu, fv), (-fv, fu))[d]
                k = (a - abs(b - 0.5) * 1.2) % 1.0
                k = max(0.0, 1.0 - abs(k - 0.3) / 0.25)
                if k > 0:
                    c = mix(c, (130, 200, 230), 0.2 * k * (0.4 + 0.6 * df))
            if df > 0.35:                                                      # shell grit, glints
                gx, gy = int(u * 4), int(v * 4)
                hv = hsh(gx, gy, 5)
                if hv < 0.02:
                    px, py = (gx + 0.5) / 4, (gy + 0.5) / 4
                    if math.hypot(u - px, v - py) * s < 0.6:
                        c = mix(c, (200, 190, 170) if hv < 0.014 else (90, 200, 200), 0.3 * df)
            row.append(c)
        rows.append(row)
        floor.append(fl)
    return rows, floor, us, vs


def backdrop(geo, ri, wall, t):
    s, ox, oy, W, H = geo
    key = (W, H, round(s, 4), ri)
    if key not in _BASE:
        if len(_BASE) > 6:
            _BASE.clear()
            _PHASE.clear()
        _BASE[key] = build_base(geo, ri, wall)
    ph = int(t * 3) % PHASES
    pk = key + (ph,)
    rows = _PHASE.get(pk)
    if rows is None:
        base, floor, us, vs = _BASE[key]
        a = ph / PHASES * 6.283
        fx = [math.sin(u * 1.3 + a) for u in us]
        gy = [math.sin(v * 1.1 - a) for v in vs]
        hq = [math.sin(q / 8.0 * 0.8 + a) for q in range(-8 * 60, 8 * 60)]
        off = 8 * 60
        rows = []
        for y in range(H):
            b, fl = base[y], floor[y]
            g, v = gy[y], vs[y]
            out = list(b)
            for x in range(W):
                if fl[x]:
                    val = (fx[x] + g + hq[int((us[x] - v) * 8) + off]) * 0.333
                    if val > 0.4:
                        k = (val - 0.4) * 0.45
                        c = out[x]
                        out[x] = (min(255, int(c[0] + 90 * k)), min(255, int(c[1] + 150 * k)), min(255, int(c[2] + 140 * k)))
            rows.append(out)
        _PHASE[pk] = rows
    return rows


def blend(px, x, y, c, a):
    if 0 <= y < len(px) and 0 <= x < len(px[0]):
        o = px[y][x]
        px[y][x] = (int(o[0] + (c[0] - o[0]) * a), int(o[1] + (c[1] - o[1]) * a), int(o[2] + (c[2] - o[2]) * a))


def add_glow(px, W, H, cx, cy, R, c, k):
    if R < 1:
        return
    y0, y1 = max(0, int(cy - R)), min(H, int(cy + R) + 1)
    x0, x1 = max(0, int(cx - R)), min(W, int(cx + R) + 1)
    for y in range(y0, y1):
        row = px[y]
        dy = (y + 0.5 - cy) ** 2
        for x in range(x0, x1):
            d2 = (x + 0.5 - cx) ** 2 + dy
            if d2 < R * R:
                a = (1 - math.sqrt(d2) / R) ** 2 * k
                o = row[x]
                row[x] = (min(255, int(o[0] + c[0] * a)), min(255, int(o[1] + c[1] * a)), min(255, int(o[2] + c[2] * a)))


_SHADES = {}


def shades(k, ghost=False):
    """The serpent's cross-section colours: [o bucket][scale alt][dorsal glow], lit from the upper left."""
    key = (k, ghost)
    if key in _SHADES:
        return _SHADES[key]
    col, glow = SERPENTS[k][1], SERPENTS[k][2]
    if ghost:
        col, glow = mix(col, (200, 150, 255), 0.5), (240, 220, 255)
    dark = shade(col, 0.22)
    tab = []
    for q in range(17):
        o = q / 8.0 - 1.0
        lit = math.sqrt(max(0.0, 1 - o * o)) * (1 - 0.32 * o)
        base = mix(dark, col, clamp(lit, 0, 1))
        if lit > 0.95:
            base = mix(base, WHITE, (lit - 0.95) * 4)
        alt = shade(base, 0.86)
        g0 = mix(base, glow, 0.55)
        g1 = mix(alt, glow, 0.35)
        tab.append(((base, g0), (alt, g1)))
    _SHADES[key] = tab
    return tab


def body_path(g, sp):
    """The serpent as polyline pieces of world points (cell centres), head first, and the head's progress."""
    if sp.alive:
        f = 1.0 if sp.fresh or g.state != "play" else clamp(sp.acc, 0.0, 1.0)
        body = sp.body
    else:
        f = 1.0
        body = sp.corpse or []
    if len(body) < 2:
        return [], f
    pts = [(cxy(c)[0] + 0.5, cxy(c)[1] + 0.5) for c in body]
    pieces, cur = [], []
    hx, hy = pts[1]
    if sp.alive and getattr(sp, "wrapped", False):
        dx, dy = DIRS[sp.dir]
        tx, ty = hx + dx, hy + dy
    else:
        tx, ty = pts[0]
    head = (hx + (tx - hx) * f, hy + (ty - hy) * f)
    cur = [head]
    for i in range(1, len(pts)):
        a, b = pts[i - 1], pts[i]
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) > 1.01:
            if len(cur) > 1:
                pieces.append(cur)
            cur = []
        cur.append(b)
    if sp.alive and sp.old_tail is not None and f < 1.0:
        ox_, oy_ = cxy(sp.old_tail)
        ot = (ox_ + 0.5, oy_ + 0.5)
        b = pts[-1]
        if abs(ot[0] - b[0]) + abs(ot[1] - b[1]) <= 1.01:
            cur.append((ot[0] + (b[0] - ot[0]) * f, ot[1] + (b[1] - ot[1]) * f))
    if cur:
        pieces.append(cur)
    return pieces, f


def draw_serpent(cv, g, sp, geo, alpha=1.0):
    s, ox, oy, W, H = geo
    px = cv.px
    pieces, f = body_path(g, sp)
    if not pieces:
        return
    ghost = sp.ghost > 0 and sp.alive
    tab = shades(sp.k, ghost)
    total = 0.0
    for pc in pieces:
        for i in range(1, len(pc)):
            total += abs(pc[i][0] - pc[i - 1][0]) + abs(pc[i][1] - pc[i - 1][1])
    total = max(1.0, total)
    R0, R1 = 0.42, 0.2
    t = g.t
    a_ghost = 0.6 if ghost else 1.0
    a_all = alpha * a_ghost

    def rad(u):
        return max(0.55, s * (R0 - R1 * (u / total) ** 1.3))

    def put(x, y, c):
        if a_all >= 0.999:
            px[y][x] = c
        else:
            o = px[y][x]
            px[y][x] = (int(o[0] + (c[0] - o[0]) * a_all), int(o[1] + (c[1] - o[1]) * a_all),
                        int(o[2] + (c[2] - o[2]) * a_all))

    sc_k = 3.0 if s >= 3 else 1.5
    segs = []
    u = 0.0
    for pc in pieces:
        for i in range(1, len(pc)):
            a, b = pc[i - 1], pc[i]
            ln = abs(b[0] - a[0]) + abs(b[1] - a[1])
            segs.append((a, b, u, u + ln))
            u += ln
    # the joints first (they round the corners and the tail tip), then the straight pieces over them, tail
    # first, so the head lies on top
    for a, b, ua, ub in reversed(segs):
        jx, jy, jr = ox + b[0] * s, oy + b[1] * s, rad(ub)
        for y in range(max(0, int(jy - jr)), min(H, int(jy + jr) + 1)):
            for x in range(max(0, int(jx - jr)), min(W, int(jx + jr) + 1)):
                dx, dy = x + 0.5 - jx, y + 0.5 - jy
                d = math.hypot(dx, dy)
                if d < jr:
                    o = d / jr * (-1 if dx + dy < 0 else 1)
                    put(x, y, tab[min(16, int((o + 1) * 8))][int(ub * sc_k) & 1][0])
    for a, b, ua, ub in reversed(segs):
        r = rad((ua + ub) / 2)
        ax, ay = ox + a[0] * s, oy + a[1] * s
        bx, by = ox + b[0] * s, oy + b[1] * s
        horiz = abs(a[1] - b[1]) < 1e-6
        if horiz:
            lo, hi = min(ax, bx), max(ax, bx)
            y0, y1 = max(0, int(ay - r)), min(H - 1, int(ay + r) + 1)
            x0, x1 = max(0, int(math.ceil(lo - 0.5))), min(W - 1, int(math.floor(hi - 0.5)))
            for y in range(y0, y1 + 1):
                o = (y + 0.5 - ay) / r
                if o <= -1 or o >= 1:
                    continue
                q = int((o + 1) * 8)
                dors = abs(o) < 0.24
                row = tab[q]
                for x in range(x0, x1 + 1):
                    uu = ua + abs(x + 0.5 - ax) / s
                    alt = int(uu * sc_k + (0.5 if o > 0 else 0)) & 1
                    glow = dors and ((uu * 1.4 - t * 1.8) % 1.0) < 0.35
                    put(x, y, row[alt][1 if glow else 0])
        else:
            lo, hi = min(ay, by), max(ay, by)
            x0, x1 = max(0, int(ax - r)), min(W - 1, int(ax + r) + 1)
            y0, y1 = max(0, int(math.ceil(lo - 0.5))), min(H - 1, int(math.floor(hi - 0.5)))
            for x in range(x0, x1 + 1):
                o = (x + 0.5 - ax) / r
                if o <= -1 or o >= 1:
                    continue
                q = int((o + 1) * 8)
                dors = abs(o) < 0.24
                row = tab[q]
                for y in range(y0, y1 + 1):
                    uu = ua + abs(y + 0.5 - ay) / s
                    alt = int(uu * sc_k + (0.5 if o > 0 else 0)) & 1
                    glow = dors and ((uu * 1.4 - t * 1.8) % 1.0) < 0.35
                    put(x, y, row[alt][1 if glow else 0])
    # the tail fin
    if segs and s >= 3:
        a, b, ua, ub = segs[-1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1
        dx, dy = dx / n, dy / n
        wag = math.sin(t * 7 + sp.k) * 0.25
        fin = mix(sp.col, sp.glow, 0.4)
        for side in (-1, 1):
            for k in range(int(s * 0.55) + 1):
                tt = k / max(1, s * 0.55)
                ex = b[0] + dx * tt * 0.45 + (-dy) * side * tt * (0.32 + wag * side)
                ey = b[1] + dy * tt * 0.45 + dx * side * tt * (0.32 + wag * side)
                X, Y = int(ox + ex * s), int(oy + ey * s)
                if 0 <= X < W and 0 <= Y < H:
                    blend(px, X, Y, fin, 0.75 * a_all)
    draw_head(cv, g, sp, pieces[0], geo, tab, a_all, put)


def draw_head(cv, g, sp, piece, geo, tab, a_all, put):
    s, ox, oy, W, H = geo
    px = cv.px
    hx, hy = piece[0]
    if len(piece) > 1:
        fx, fy = hx - piece[1][0], hy - piece[1][1]
        n = math.hypot(fx, fy)
        if n < 1e-6:
            fx, fy = DIRS[sp.dir]
        else:
            fx, fy = fx / n, fy / n
    else:
        fx, fy = DIRS[sp.dir]
    cx, cy = ox + hx * s, oy + hy * s
    rh = max(0.7, s * 0.47)
    if sp.alive:                                # fins at the neck, beating
        if s >= 3.5:
            flap = math.sin(g.t * 9 + sp.k * 2) * 0.3
            fin = mix(sp.col, sp.glow, 0.5)
            for side in (-1, 1):
                for k in range(int(s * 0.7) + 1):
                    tt = k / max(1, s * 0.7)
                    ex = hx - fx * (0.25 + 0.35 * tt) + (-fy) * side * (0.35 + tt * (0.35 + flap))
                    ey = hy - fy * (0.25 + 0.35 * tt) + fx * side * (0.35 + tt * (0.35 + flap))
                    X, Y = int(ox + ex * s), int(oy + ey * s)
                    if 0 <= X < W and 0 <= Y < H:
                        blend(px, X, Y, fin, 0.8 * a_all)
    R = rh * 1.3
    for y in range(max(0, int(cy - R)), min(H, int(cy + R) + 1)):
        for x in range(max(0, int(cx - R)), min(W, int(cx + R) + 1)):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            a = dx * fx + dy * fy            # forward
            b = -dx * fy + dy * fx           # sideways
            e = (a / (rh * 1.22)) ** 2 + (b / rh) ** 2
            if e < 1:
                o = clamp((dy + dx) / (rh * 1.4), -0.99, 0.99)
                c = tab[int((o + 1) * 8)][0][0]
                if a > rh * 0.5:
                    c = shade(c, 1.08)
                put(x, y, c)
    if not sp.alive:
        return
    er = max(0.45, s * 0.12)
    for side in (-1, 1):
        ex = cx + fx * rh * 0.42 + (-fy) * side * rh * 0.52
        ey = cy + fy * rh * 0.42 + fx * side * rh * 0.52
        if s < 3:
            X, Y = int(ex), int(ey)
            if 0 <= X < W and 0 <= Y < H:
                px[Y][X] = sp.glow
            continue
        for y in range(max(0, int(ey - er) - 1), min(H, int(ey + er) + 2)):
            for x in range(max(0, int(ex - er) - 1), min(W, int(ex + er) + 2)):
                d = math.hypot(x + 0.5 - ex, y + 0.5 - ey)
                if d < er:
                    c = (250, 250, 220)
                    if s >= 5 and d < er * 0.55:
                        c = (20, 16, 30)
                    px[y][x] = c


def food_pos(f):
    a, b = cxy(f.prev), cxy(f.c)
    k = f.mv
    return a[0] + (b[0] - a[0]) * k + 0.5, a[1] + (b[1] - a[1]) * k + 0.5


def draw_food(cv, g, f, geo):
    s, ox, oy, W, H = geo
    px = cv.px
    u, v = food_pos(f)
    cx, cy = ox + u * s, oy + v * s
    t = g.t + f.born * 3.1
    col = FOOD_COL[f.kind]
    blink = f.life is not None and f.life < 2.0 and int(g.t * 8) % 2 == 0
    if blink:
        return
    add_glow(px, W, H, cx, cy, s * (1.1 if f.kind == "mote" else 1.4), shade(col, 0.55), 0.7)
    R = s * 0.5 + 1
    k = f.kind
    for y in range(max(0, int(cy - R)), min(H, int(cy + R) + 1)):
        row = px[y]
        for x in range(max(0, int(cx - R)), min(W, int(cx + R) + 1)):
            dx, dy = (x + 0.5 - cx) / s, (y + 0.5 - cy) / s
            d = math.hypot(dx, dy)
            c = None
            if k == "mote":
                r = 0.21 + 0.03 * math.sin(t * 5)
                if d < r:
                    c = mix(WHITE, col, d / r)
            elif k == "pearl":
                if dy > 0.0 and (dx / 0.44) ** 2 + ((dy - 0.05) / 0.3) ** 2 < 1:
                    c = mix((90, 70, 120), (170, 140, 190), 0.5 + 0.5 * math.sin(math.atan2(dy, dx) * 9))
                pd = math.hypot(dx, dy + 0.04)
                if pd < 0.21:
                    c = mix(WHITE, (210, 200, 220), pd / 0.21)
                    if math.hypot(dx + 0.07, dy + 0.11) < 0.06:
                        c = WHITE
            elif k == "shrimp":
                fx, fy = DIRS[f.face]
                a = dx * fx + dy * fy
                b = -dx * fy + dy * fx
                bb = b - 0.18 * (a / 0.36) ** 2 + 0.06
                if (a / 0.36) ** 2 + (bb / 0.13) ** 2 < 1:
                    c = mix(col, (255, 220, 190), 0.5 + 0.5 * math.sin(a * 28))
                    if a > 0.22 and abs(bb) < 0.04:
                        c = (20, 20, 20)
                elif a > 0.2 and a < 0.48 and abs(abs(b + 0.04) - (a - 0.2) * 0.8) < max(0.5 / s, 0.025):
                    c = (255, 190, 160)             # the feelers
                elif a < -0.3 and a > -0.46 and abs(b) < (-0.3 - a) * 1.4:
                    c = shade(col, 0.85)            # the tail fan
            elif k == "puffer":
                puff = 0.27 + 0.03 * math.sin(t * 3)
                if d < puff:
                    c = mix((250, 230, 150), (200, 160, 70), d / puff)
                    if hsh(int((dx + 1) * 14), int((dy + 1) * 14), 3) < 0.18:
                        c = shade(c, 0.6)
                    if abs(dx - 0.1) < 0.06 and abs(dy + 0.08) < 0.06 or abs(dx + 0.1) < 0.06 and abs(dy + 0.08) < 0.06:
                        c = (30, 20, 20)
                elif d < puff + 0.13:
                    ang = math.atan2(dy, dx)
                    if math.cos(ang * 10) > 0.86:
                        c = (236, 210, 140)
            elif k == "jelly":
                if dy < 0.04 and (dx / 0.32) ** 2 + ((dy + 0.04) / 0.27) ** 2 < 1:
                    e = (dx / 0.32) ** 2 + ((dy + 0.04) / 0.27) ** 2
                    c = mix((240, 220, 255), col, 1 - e) if e > 0.6 else mix(col, (255, 240, 255), 0.3)
                elif 0.04 <= dy < 0.46:
                    for xi in (-0.2, -0.07, 0.07, 0.2):
                        w = math.sin(dy * 12 - t * 5 + xi * 9) * 0.05
                        if abs(dx - xi - w) < max(0.5 / s, 0.03):
                            c = mix(col, (255, 255, 255), 0.3)
                            break
            if c is not None:
                row[x] = c
    X, Y = int(cx), int(cy)
    if s < 2.6 and 0 <= X < W and 0 <= Y < H:
        px[Y][X] = mix(col, WHITE, 0.4)


def draw_gate(cv, g, geo):
    s, ox, oy, W, H = geo
    px = cv.px
    x0, x1 = int(ox + GATE[0] * s), int(ox + (GATE[1] + 1) * s)
    y0, y1 = int(oy), int(oy + s)
    for y in range(max(0, y0), min(H, y1 + 1)):
        for x in range(max(0, x0), min(W, x1 + 1)):
            u = (x + 0.5 - ox) / s - GATE[0]
            if g.gate_open:
                k = 0.55 + 0.45 * math.sin(g.t * 4 + u * 3 - (y - y0) * 0.6)
                px[y][x] = mix((120, 90, 30), GOLD, k)
            elif (int(u * 4) & 1) == 0:
                px[y][x] = mix(px[y][x], (180, 150, 70), 0.55)
    if g.gate_open:
        add_glow(px, W, H, ox + GW / 2 * s, oy + s * 0.5, s * 3.5, (110, 90, 30), 0.6)


def draw_currents(cv, g, geo):
    s, ox, oy, W, H = geo
    px = cv.px
    ln = max(1, int(s * 0.35))
    for c in g.cur_cells:
        if g.wall[c]:
            continue
        x, y = cxy(c)
        h = hsh(x, y, 9)
        d = g.cur[c] - 1
        dx, dy = DIRS[d]
        a = (g.t * 1.4 + h) % 1.0
        side = (hsh(x, y, 13) - 0.5) * 0.7
        bx = x + 0.5 + dx * (a - 0.5) + (-dy) * side
        by = y + 0.5 + dy * (a - 0.5) + dx * side
        fade = math.sin(a * 3.14159)
        for k in range(ln):
            X, Y = int(ox + bx * s - dx * k), int(oy + by * s - dy * k)
            if 0 <= X < W and 0 <= Y < H:
                blend(px, X, Y, (170, 230, 255), 0.45 * fade * (1 - k / (ln + 1)))


def draw_parts(cv, g, geo):
    s, ox, oy, W, H = geo
    px = cv.px
    for x, y, vx, vy, life, mx, col in g.parts:
        X, Y = int(ox + x * s), int(oy + y * s)
        if not (0 <= X < W and 0 <= Y < H):
            continue
        k = life / mx
        if col is None:                         # a bubble: a little ring of light
            r = max(0.5, s * 0.12 * (1.5 - k))
            if r < 1.2:
                blend(px, X, Y, (180, 230, 255), 0.5 * k)
            else:
                for i in range(10):
                    an = i / 10 * 6.283
                    blend(px, int(X + math.cos(an) * r), int(Y + math.sin(an) * r), (190, 235, 255), 0.5 * k)
        else:
            blend(px, X, Y, mix(col, WHITE, 0.3 * k), min(1.0, 0.4 + k))
            if s >= 4:
                blend(px, X + 1, Y, col, 0.4 * k)


DIGITS = {"3": ["###", "..#", "###", "..#", "###"], "2": ["###", "..#", "###", "#..", "###"],
          "1": [".#.", "##.", ".#.", ".#.", "###"]}


def big_digit(cv, ch, cx, cy, k, col):
    rows = DIGITS[ch]
    x0, y0 = int(cx - 1.5 * k), int(cy - 2.5 * k)
    for j, r in enumerate(rows):
        for i, b in enumerate(r):
            if b == "#":
                cv.rect(x0 + i * k + 1, y0 + j * k + 1, k, k, (0, 0, 0))
                cv.rect(x0 + i * k, y0 + j * k, k, k, col)


def render(g, cols, rows, hud=True):
    play = rows - 1 if hud else rows
    if cols < 40 or play * 2 < 24:
        raise ValueError("too small for the reef")
    geo = layout(cols, play)
    s, ox, oy, W, H = geo
    cv = Canvas(cols, rows)
    back = backdrop(geo, g.reef_i, REEF_DATA[g.reef_i][0], g.t)
    for y in range(H):
        cv.px[y] = list(back[y])
    for y in range(H, cv.H):
        cv.px[y] = [HUD_BG] * cols
    if g.solo:
        draw_gate(cv, g, geo)
    draw_currents(cv, g, geo)
    for f in g.foods.values():
        draw_food(cv, g, f, geo)
    for sp in g.serpents:
        if sp.alive and sp.body:
            u, v = cxy(sp.head)
            add_glow(cv.px, W, H, ox + (u + 0.5) * s, oy + (v + 0.5) * s, s * 1.9, shade(sp.col, 0.35), 0.55)
    for sp in g.serpents:
        if sp.alive:
            draw_serpent(cv, g, sp, geo)
        elif sp.corpse and sp.died_at is not None and g.t - sp.died_at < 0.7:
            draw_serpent(cv, g, sp, geo, alpha=1 - (g.t - sp.died_at) / 0.7)
    draw_parts(cv, g, geo)
    for x, y, text, col, life in g.pops:
        cv.put(int((ox + x * s) - len(text) / 2), int((oy + y * s) / 2), text, col)
    g.last_geo = geo
    if hud:
        draw_banners(cv, g, geo, play)
        draw_hud(cv, g)
    return cv


def draw_banners(cv, g, geo, play):
    s, ox, oy, W, H = geo
    if g.state == "intro":
        left = int(math.ceil((INTRO - g.state_t) / 0.8))
        k = max(2, min(5, int(play * 2 / 16)))
        if left in (1, 2, 3):
            big_digit(cv, str(left), W / 2, H / 2, k, GOLD)
        name = REEFS[g.reef_i]["name"]
        line = ("REEF %d OF %d - %s" % (g.reef_i + 1, len(REEFS), name)) if g.solo else (
            "ROUND %d - %s" % (g.round_no + 1, name))
        top = int((H / 2 - 2.5 * k) / 2) - 2
        bot = int((H / 2 + 2.5 * k) / 2) + 2
        cv.center(max(0, top), " %s " % line, (236, 240, 250), (14, 24, 44))
        if g.solo:
            cv.center(min(play - 1, bot), " eat %d to open the gate at the top " % g.need, HUD_DIM, (14, 24, 44))
    elif g.state == "play" and g.state_t < 0.7:
        k = 2 if cols_ok(cv, "SWIM", 2) else 1
        w = title_width("SWIM", k)
        draw_title(cv, "SWIM", (cv.cols - w) // 2, play - 5 * k // 2, k, [GOLD, (140, 255, 220)])
    elif g.state == "roundend":
        w = g.round_winner
        lines = ["%s TAKES THE ROUND" % w.name if w else "A DRAW - nobody wins it", ""]
        for sp in sorted(g.serpents, key=lambda x: -x.wins):
            lines.append("%-8s %s" % (sp.name, pips(sp.wins, g.target)))
        banner(cv, lines, w.col if w else HUD_DIM)
    elif g.state == "dead":
        banner(cv, ["BITTEN BY THE REEF", "", ("%d %s left" % (g.lives, "life" if g.lives == 1 else "lives"))
                    if g.lives else "no lives left"], (255, 120, 120))
    elif g.state == "cleared":
        banner(cv, ["REEF CLEARED", "", "bonus +%d" % getattr(g, "clear_bonus", 0)], GOLD)


def cols_ok(cv, text, k):
    return title_width(text, k) < cv.cols - 4


def banner(cv, lines, col):
    bw = max(len(l) for l in lines) + 4
    x, y = max(0, (cv.cols - bw) // 2), max(0, cv.rows // 2 - len(lines) // 2 - 1)
    cv.frame(x - 1, y * 2 - 1, bw + 2, (len(lines) + 2) * 2 + 2, col)
    cv.box(x, y, [l.center(bw - 4) for l in lines], (240, 240, 246), (14, 22, 42))


def pips(n, target):
    return "".join("*" if i < n else "." for i in range(target)) if target <= 8 else "%d/%d" % (n, target)


def draw_hud(cv, g):
    r = cv.rows - 1
    cv.put(0, r, " " * cv.cols, HUD_FG, HUD_BG)
    if g.solo:
        sp = g.serpents[0]
        parts = [(" REEF %d %s " % (g.reef_i + 1, REEFS[g.reef_i]["name"]), (14, 20, 30), (120, 220, 230)),
                 (" SCORE %d " % sp.score, (255, 255, 255), (30, 40, 60)),
                 (" GATE %s " % ("OPEN" if g.gate_open else "%d/%d" % (g.eaten, g.need)), (20, 16, 6) if g.gate_open
                  else HUD_FG, GOLD if g.gate_open else HUD_BG),
                 (" LIVES %s " % ("*" * g.lives), (255, 160, 170), HUD_BG),
                 (" %s " % g.diff, HUD_DIM, HUD_BG)]
        if sp.ghost > 0:
            parts.insert(3, (" GLOW %d " % math.ceil(sp.ghost), (20, 10, 30), FOOD_COL["jelly"]))
        x = 0
        for text, fg, bg in parts:
            if x + len(text) > cv.cols:
                break
            cv.put(x, r, text, fg, bg)
            x += len(text) + 1
        return
    short = sum(len(sp.name) + 8 + g.target for sp in g.serpents) + 8 > cv.cols
    x = 0
    for sp in g.serpents:
        name = sp.name[:1] if short else sp.name
        ln = str(len(sp.body)) if sp.alive else "x"
        text = " %s %s %s " % (name, ln, pips(sp.wins, g.target))
        fg, bg = ((16, 14, 20), sp.col) if sp.alive else (sp.col, (24, 26, 40))
        if sp.ghost > 0 and sp.alive:
            bg = mix(sp.col, FOOD_COL["jelly"], 0.5)
        if x + len(text) > cv.cols - 7:
            break
        cv.put(x, r, text, fg, bg)
        x += len(text) + 1
    left = max(0, ROUND_T - g.round_t)
    tm = " %d:%02d " % (left // 60, left % 60)
    cv.put(cv.cols - len(tm), r, tm, (255, 255, 255) if left > 10 else (255, 150, 120), (30, 40, 60))


def render_over(g, cv, hint=None):
    if g.solo:
        sp = g.serpents[0]
        lines = ["ALL EIGHT REEFS SWUM!" if g.won else "THE REEF KEEPS YOU", "",
                 "score %d" % sp.score, "reached reef %d of %d" % (g.reef_i + 1, len(REEFS))]
        if g.record:
            lines.append("a new best for %s!" % g.diff)
        col = GOLD if g.won else (255, 130, 130)
    else:
        w = g.winner
        lines = ["%s WINS THE MATCH" % w.name if w else "THE MATCH IS OVER", ""]
        for sp in sorted(g.serpents, key=lambda x: -x.wins):
            lines.append("%-8s %d %s" % (sp.name, sp.wins, "round" if sp.wins == 1 else "rounds"))
        col = w.col if w else HUD_DIM
    if hint:
        lines += ["", hint]
    banner(cv, lines, col)


# =============================================================================================
# Title, controls, auto mode
# =============================================================================================
class TitleDemo:
    def __init__(self):
        self.k = 0
        self.new()

    def new(self):
        sk = ("hard", "normal", "normal", "easy")
        self.g = Game([(i, "cpu", sk[(i + self.k) % 4], None) for i in range(4)], mode="demo", target=99,
                      seed=self.k * 31 + 5, quiet=True)
        self.g.state, self.g.state_t = "play", 0.0
        self.k += 1

    def scene(self, cols, rows, dt):
        g = self.g
        g.update(min(dt, 0.1))
        if g.state == "roundend" or g.state == "intro":
            self.new()
        return render(self.g, cols, rows, hud=False)


class Controls:
    """Turn presses go into a short queue per serpent (so a quick double turn works)."""

    def __init__(self, kitty, solo=False):
        self.kitty, self.solo = kitty, solo
        self.q = {"p1": [], "p2": []}

    def reset(self):
        self.q = {"p1": [], "p2": []}

    def feed(self, name, kind, now=0.0):
        if kind != "press":
            return
        if name in P1_DIRS:
            self.q["p1"].append(P1_DIRS[name])
        elif name in P2_DIRS:
            self.q["p1" if self.solo else "p2"].append(P2_DIRS[name])

    def turns(self, who):
        t = self.q.get(who, [])
        self.q[who] = []
        return t


class LanControls:
    def __init__(self):
        self.of = {}

    def turns(self, who):
        c = self.of.get(who)
        return c.turns("p1") if c else []


def too_small(term):
    term.write("\x1b[0m\x1b[2J\x1b[HPlease make the window larger (%dx%d)." % (MIN_COLS, MIN_ROWS))


def run_auto(term, st):
    auto = AutoMode()
    k = 0
    while True:
        if k % 2 == 0:
            sk = ("hard", "normal", "normal", "easy")
            g = Game([(i, "cpu", sk[(i + k // 2) % 4], None) for i in range(4)], mode="auto", target=2,
                     reef=st["reef"], seed=None)
        else:
            g = Game([(0, "cpu", "hard", None)], mode="auto", diff=st["diff"], seed=None)
        k += 1
        last = time.time()
        over_at = None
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
            sim = auto.scale(dt)
            steps = max(1, int(math.ceil(sim / (1 / 30)))) if sim else 0
            for _ in range(min(steps, 16)):
                g.update(sim / steps)
            if g.state == "over" and over_at is None:
                over_at = now
            if over_at is not None:
                if auto.paused:
                    over_at += dt
                elif now - over_at > 4:
                    break
            cols, rows = term.size()
            if cols < MIN_COLS or rows < MIN_ROWS:
                too_small(term)
                time.sleep(0.2)
                continue
            cv = render(g, cols, rows)
            if g.state == "over":
                render_over(g, cv)
            auto.banner(cv, extra="solo reefs" if g.solo else "first to %d" % g.target)
            term.write(cv.emit())
            time.sleep(max(0, 1 / 60 - (time.time() - now)))


# =============================================================================================
# The menu, a match, records
# =============================================================================================
DEFAULT_SETUP = dict(diff="normal", local=1, total=4, reef=-1, target=3)


def load_setup():
    st = dict(DEFAULT_SETUP)
    got = load_settings().get("coilreef_setup")
    if isinstance(got, dict):
        for k, v in got.items():
            if k in st and type(v) is type(st[k]):
                st[k] = v
    st["diff"] = st["diff"] if st["diff"] in DIFFS else "normal"
    st["local"] = clamp(st["local"], 1, 2)
    st["total"] = clamp(st["total"], 2, 4)
    st["reef"] = st["reef"] if -1 <= st["reef"] < len(REEFS) else -1
    st["target"] = st["target"] if st["target"] in TARGETS else 3
    return st


def reef_label(i):
    return "rotate" if i < 0 else REEFS[i]["name"].title()


def menu_items(st):
    humans = st["local"]
    bots = max(0, max(2, st["total"]) - humans)
    return ["Solo reefs     eight reefs, open each gate",
            "Party          %d here%s" % (humans, " + %d computer" % bots if bots else ""),
            "LAN game       host or join, 2 to 4",
            "%-14s computer serpents swim" % AUTO_LABEL,
            "Difficulty     < %s >" % st["diff"],
            "Players here   < %d >" % humans,
            "Serpents       < %d >" % max(st["total"], humans),
            "Reef           < %s >" % reef_label(st["reef"]),
            "Wins needed    < %d >" % st["target"]]


SETTING0 = 4


def change(st, sel, d):
    if sel < SETTING0:
        return False
    k = sel - SETTING0
    if k == 0:
        st["diff"] = DIFFS[(DIFFS.index(st["diff"]) + d) % len(DIFFS)]
    elif k == 1:
        st["local"] = 2 if st["local"] == 1 else 1
        st["total"] = max(st["total"], st["local"])
    elif k == 2:
        st["total"] = 2 + (st["total"] - 2 + d) % 3
        st["total"] = max(st["total"], st["local"])
    elif k == 3:
        st["reef"] = (st["reef"] + 1 + d) % (len(REEFS) + 1) - 1
    elif k == 4:
        st["target"] = TARGETS[(TARGETS.index(st["target"]) + d) % len(TARGETS)]
    return True


def record_text():
    rec = load_scores().get(GAME, {})
    if not rec:
        return None
    parts = ["%s %d" % (d, rec[d]) for d in DIFFS if d in rec]
    wins = sum(v for k, v in rec.items() if k.startswith("wins "))
    out = ("best: " + ", ".join(parts)) if parts else ""
    if wins:
        out += ("   " if out else "") + "party wins vs computer: %d" % wins
    return out or None


def render_menu(demo, cols, rows, sel, st, dt, help_):
    cv = demo.scene(cols, rows, dt)
    title_screen(cv, NAME, TAGLINE, menu_items(st), sel, record_text(),
                 extra=["", "Solo: eat plankton, open the gate, swim on.",
                        "Party: last serpent swimming takes the round."],
                 keys="Up/Down choose   Left/Right change   Enter start   M %s   ? help   Esc back" % SND.label().lower(),
                 help_lines=help_lines(), show_help=help_)
    return cv


def make_game(mode, st, seed=None, quiet=False):
    if mode == "solo":
        return Game([(0, "p1", st["diff"], None)], mode="solo", diff=st["diff"], seed=seed, quiet=quiet)
    humans = st["local"]
    total = max(2, st["total"], humans)
    players = [(i, "p%d" % (i + 1), st["diff"], None) for i in range(humans)]
    players += [(i, "cpu", st["diff"], None) for i in range(humans, total)]
    return Game(players, mode="party", diff=st["diff"], reef=st["reef"], target=st["target"], seed=seed, quiet=quiet)


def finish(g):
    """Records at the end of a game played by people at this keyboard (never auto mode or the LAN)."""
    if g.mode == "solo":
        g.record = submit(GAME, g.diff, g.serpents[0].score) and g.serpents[0].score > 0
    elif g.mode == "party" and g.winner is not None and g.winner.human and any(not s.human for s in g.serpents):
        key = "wins " + g.diff
        submit(GAME, key, load_scores().get(GAME, {}).get(key, 0) + 1)


def play(term, ctl, mode, st):
    kitty = getattr(term, "kitty", False)
    ctl.solo = mode == "solo" or st["local"] == 1
    ctl.reset()
    g = make_game(mode, st)
    last = time.time()
    recorded = False
    while True:
        now = time.time()
        dt = min(0.1, now - last)
        last = now
        for name, kind in term.events(0):
            if kind != "press":
                continue
            if g.state == "over":
                if name in ("q", "esc"):
                    return None
                if name in ("enter", " ") and g.state_t > 0.6:
                    SND.play("start")
                    return "again"
                continue
            a = shared_key(name, g.paused, pause_keys=("esc", "p"))
            if a == "pause":
                g.paused = True
                ctl.reset()
                SND.play("pause")
            elif a == "resume":
                g.paused = g.help = False
                ctl.reset()
            elif a == "quit":
                return None
            elif a == "help":
                g.help = not g.help
                g.paused = True
            elif a == "sound":
                if SND.toggle():
                    SND.play("sound_on")
            elif a is None:
                ctl.feed(name, kind, now)
        g.update(dt, ctl)
        if g.state == "over" and not recorded:
            recorded = True
            finish(g)
        cols, rows = term.size()
        if cols < MIN_COLS or rows < MIN_ROWS:
            too_small(term)
            time.sleep(0.2)
            continue
        cv = render(g, cols, rows)
        if g.paused:
            overlay(cv, help_lines(kitty) if g.help else PAUSE_LINES + ["", SND.label()])
        elif g.state == "over":
            render_over(g, cv, "Enter: again   Esc / Q: menu")
        term.write(cv.emit())
        time.sleep(max(0, 1 / 60 - (time.time() - now)))


# =============================================================================================
# The LAN game: everyone at their own computer, computer serpents in the empty places (see arcadenet)
# =============================================================================================
LAN_PAUSE = ["P A U S E D", "", "Esc / P / Enter   continue", "?                 help", "M                 sound on / off",
             "V                 view", "R                 font size", "Q                 end the match for everyone", "",
             "(the others wait)"]


def lan_spec(demo, st):
    def info():
        return "first to %d   reef: %s   serpents: %d" % (st["target"], reef_label(st["reef"]), max(2, st["total"]))
    return arcadenet.LanGame(GAME, NAME, match=lambda term, srv: lan_match(term, srv, st),
                             backdrop=lambda cols, rows, dt: demo.scene(cols, rows, dt), help=help_lines, info=info,
                             players=(2, 4), size=(MIN_COLS, MIN_ROWS), sound=SND)


def lan_frame(g, cols, rows):
    cv = render(g, cols, rows)
    if g.paused:
        overlay(cv, ["P A U S E D", "", "the host paused the game"])
    elif g.state == "over":
        render_over(g, cv, "the host starts the next match")
    return cv


def lan_match(term, srv, st):
    """The host's match. Returns 'lobby' (Enter after the match) or 'quit'."""
    kitty = getattr(term, "kitty", False)
    seats = srv.seats[:4]
    total = min(4, max(2, st["total"], len(seats)))
    players = [(i, "p%d" % (i + 1), "normal", seats[i]["name"]) for i in range(len(seats))]
    players += [(i, "cpu", st["diff"], None) for i in range(len(seats), total)]
    g = Game(players, mode="lan", diff=st["diff"], reef=st["reef"], target=st["target"])
    srv.game = g
    mine = Controls(kitty, solo=True)
    lc = LanControls()
    lc.of["p1"] = mine
    far = {}
    last = time.time()
    while True:
        now = time.time()
        dt = min(0.1, now - last)
        last = now
        srv.poll(now)
        arcadenet.play_sound(srv.spec, srv.sounds)
        srv.sounds = []
        for name, kind in arcadenet.term_events(term):
            if kind != "press":
                continue
            if g.state == "over":
                if name in ("q", "esc"):
                    return "quit"
                if name in ("enter", " ") and g.state_t > 0.6:
                    SND.play("start")
                    return "lobby"
                continue
            a = shared_key(name, g.paused, pause_keys=("esc", "p"))
            if a == "pause":
                g.paused = True
                mine.reset()
                SND.play("pause")
            elif a == "resume":
                g.paused = g.help = False
                mine.reset()
            elif a == "quit":
                return "quit"
            elif a == "help":
                g.help = not g.help
                g.paused = True
            elif a == "sound":
                if SND.toggle():
                    SND.play("sound_on")
            elif a is None:
                mine.feed(name, kind, now)
        for r, idx, events, cleared in srv.inputs():
            c = far.get(r)
            if c is None:
                c = far[r] = Controls(r.kitty, solo=True)
                for i in idx:
                    lc.of["p%d" % (i + 1)] = c
            if cleared:
                c.reset()
            for name, kind in events:
                if not g.paused:
                    c.feed(name, kind, now)
        for i in srv.take_left():
            if i < len(g.serpents):
                sp = g.serpents[i]
                lc.of.pop(sp.ctl, None)
                sp.ctl, sp.skill = "cpu", "normal"
                sp.brain = Brain("normal", random.Random(i))
                sp.queue = []
        g.update(dt, lc)
        srv.send_frames(now, lambda cols, rows, seats_: lan_frame(g, cols, rows))
        cols, rows = term.size()
        if cols < MIN_COLS or rows < MIN_ROWS:
            too_small(term)
            time.sleep(0.2)
            continue
        cv = render(g, cols, rows)
        if g.paused:
            overlay(cv, help_lines(kitty) if g.help else LAN_PAUSE)
        elif g.state == "over":
            render_over(g, cv, "Enter: back to the lobby   Esc / Q: end")
        elif srv.recent():
            cv.put(0, 0, " %s " % srv.recent(), (230, 230, 240), (30, 30, 50))
        term.write(cv.emit())
        time.sleep(max(0.0, 1 / 30 - (time.time() - now)))


def main():
    with KeyTerminal() as term:
        ctl = Controls(term.kitty)
        demo = TitleDemo()
        st = load_setup()
        sel, help_ = 0, False
        n_items = len(menu_items(st))
        last = time.time()
        while True:
            now = time.time()
            cols, rows = term.size()
            if cols < MIN_COLS or rows < MIN_ROWS:
                too_small(term)
                if any(k in ("q", "esc") for k, kind in term.events(0.3) if kind == "press"):
                    return
                last = time.time()
                continue
            term.write(render_menu(demo, cols, rows, sel, st, min(0.1, now - last), help_).emit())
            last = now
            go = False
            for k, kind in term.events(max(0.0, 1 / 30 - (time.time() - now))):
                if kind != "press":
                    continue
                if help_:
                    help_ = False
                elif k == "?":
                    help_ = True
                elif k in ("q", "esc"):
                    return
                elif k in ("down", "s", "tab"):
                    sel = (sel + 1) % n_items
                    SND.play("menu")
                elif k in ("up", "w"):
                    sel = (sel - 1) % n_items
                    SND.play("menu")
                elif k in ("left", "a", "right", "d"):
                    if change(st, sel, -1 if k in ("left", "a") else 1):
                        SND.play("menu")
                elif k == "m":
                    if SND.toggle():
                        SND.play("sound_on")
                elif k == "v":
                    arcadekit.cycle_view()
                elif k in ("enter", " "):
                    if change(st, sel, 1):
                        SND.play("menu")
                        continue
                    SND.play("start")
                    go = True
            if not go:
                continue
            save_settings(coilreef_setup=dict(st))
            if sel == 3:
                run_auto(term, st)
            elif sel == 2:
                arcadenet.lan_menu(term, lan_spec(demo, st))
            else:
                while play(term, ctl, "solo" if sel == 0 else "party", st) == "again":
                    pass
            ctl.reset()
            last = time.time()


# =============================================================================================
# Screenshot and self-test
# =============================================================================================
def screenshot(cols=100, rows=32):
    quiet, SND.enabled = SND.enabled, False
    try:
        g = Game([(0, "cpu", "hard", None), (1, "cpu", "normal", None), (2, "cpu", "hard", None),
                  (3, "cpu", "normal", None)], mode="party", reef=5, target=3, seed=8, quiet=True)
        g.serpents[0].wins, g.serpents[2].wins = 1, 1
        g.round_no = 2
        g.state, g.state_t = "play", 1.0
        for _ in range(int(60 * 9)):
            g.step()
            if g.state != "play":
                break
        for _ in range(3):
            g.spawn_special()
        for _ in range(20):
            g.step()
        cv = render(g, cols, rows)
    finally:
        SND.enabled = quiet
    return cv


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


def _solo(reef=0, diff="normal", seed=1):
    g = Game([(0, "p1", diff, None)], mode="solo", diff=diff, reef=reef, seed=seed, quiet=True)
    g.foods.clear()
    g.state, g.state_t = "play", 0.0
    return g


def _steps_until_move(g, sp, limit=200):
    n0 = sp.steps
    for _ in range(limit):
        g.step()
        if sp.steps != n0 or not sp.alive:
            return
    raise AssertionError("no move")


def selftest():
    import os
    import tempfile
    t0 = time.time()
    tmp = tempfile.mkdtemp()
    arcadekit.SCORES_PATH = os.path.join(tmp, "scores.json")
    arcadekit.SETTINGS_PATH = os.path.join(tmp, "settings.json")
    view0 = arcadekit.VIEW_MODE
    SND.enabled = False
    # the reefs: right size, spawn lanes clear, tunnels lead somewhere open
    for i in range(len(REEFS)):
        wall, cur = REEF_DATA[i]
        for (x, y), d in SPAWNS:
            assert not wall[cell(x, y)]
        for gx in GATE:
            assert wall[cell(gx, 0)] and not wall[cell(gx, 1)], REEFS[i]["name"]
        for c in range(NCELL):
            if cur[c]:
                assert not wall[c]
    # movement and the turn queue
    g = _solo()
    sp = g.serpents[0]
    h0 = sp.head
    _steps_until_move(g, sp)
    assert sp.head == NB[h0][0] and len(sp.body) == START_LEN
    ctl = Controls(False, solo=True)
    ctl.feed("w", "press")
    ctl.feed("a", "press")              # two quick turns: up, then left
    hx, hy = cxy(sp.head)
    sp.acc = 0.0
    for _ in range(2):
        n0 = sp.steps
        while sp.steps == n0:
            g.step(ctl)
    assert cxy(sp.head) == (hx - 1, hy - 1), (cxy(sp.head), hx, hy)
    sp.queue = [0]                      # straight back is never taken
    d0 = sp.dir
    _steps_until_move(g, sp)
    assert sp.dir == d0
    # growth: a mote right ahead
    g = _solo()
    sp = g.serpents[0]
    ahead = NB[sp.head][0]
    g.foods[ahead] = Food("mote", ahead, 0)
    _steps_until_move(g, sp)
    assert sp.grow == 1 and sp.score == 10
    _steps_until_move(g, sp)
    assert len(sp.body) == START_LEN + 1
    # coral ends the swim
    g = _solo()
    sp = g.serpents[0]
    sp.dir = 3
    for _ in range(400):
        g.step()
        if not sp.alive:
            break
    assert not sp.alive and g.state == "dead" and g.lives == LIVES - 1
    for _ in range(int(2.2 / DT)):
        g.step()
    assert sp.alive and g.state == "intro"
    # biting your own coils; the jelly glow lets you through
    for ghost in (0.0, 5.0):
        g = _solo()
        sp = g.serpents[0]
        x, y = 10, 10
        sp.body = [cell(x, y), cell(x + 1, y), cell(x + 1, y + 1), cell(x, y + 1), cell(x - 1, y + 1), cell(x - 2, y + 1)]
        sp.dir = 1                     # down into its own body
        sp.ghost = ghost
        sp.fresh = False
        _steps_until_move(g, sp)
        assert sp.alive == (ghost > 0), ghost
    # another serpent's body; head to head in the same cell; swapping heads
    def party2():
        g = Game([(0, "p1", "normal", None), (1, "p2", "normal", None)], mode="party", target=2, seed=3, quiet=True)
        g.foods.clear()
        g.state = "play"
        return g
    g = party2()
    a, b = g.serpents
    a.body = [cell(10, 10), cell(9, 10), cell(8, 10)]
    a.dir = 0
    b.body = [cell(11, 6), cell(11, 7), cell(11, 8), cell(11, 9), cell(11, 10), cell(11, 11), cell(11, 12)]
    b.dir = 3
    a.acc, b.acc = 0.99, 0.0
    b.speed = 0.0
    g.move_serpents()
    assert not a.alive and b.alive
    g = party2()
    a, b = g.serpents
    a.body, a.dir = [cell(10, 10), cell(9, 10), cell(8, 10)], 0
    b.body, b.dir = [cell(12, 10), cell(13, 10), cell(14, 10)], 2
    a.acc = b.acc = 0.99
    g.move_serpents()
    assert not a.alive and not b.alive, "head to head: both go"
    g = party2()
    a, b = g.serpents
    a.body, a.dir = [cell(10, 10), cell(9, 10), cell(8, 10)], 0
    b.body, b.dir = [cell(11, 10), cell(12, 10), cell(13, 10)], 2
    a.acc = b.acc = 0.99
    g.move_serpents()
    assert not a.alive and not b.alive, "swapping heads: both go"
    # a serpent may follow right behind another's tail
    g = party2()
    a, b = g.serpents
    a.body, a.dir = [cell(10, 10), cell(9, 10), cell(8, 10)], 0
    b.body, b.dir = [cell(13, 10), cell(12, 10), cell(11, 10)], 0
    a.acc = b.acc = 0.99
    g.move_serpents()
    assert a.alive and b.alive
    # food: pearl, shrimp flees, puffer shrinks (never below three), jelly glows
    g = _solo()
    sp = g.serpents[0]
    ahead = NB[sp.head][0]
    g.foods[ahead] = Food("pearl", ahead, 0)
    _steps_until_move(g, sp)
    assert sp.grow == 4 and sp.score == 50
    g = _solo()
    sp = g.serpents[0]
    sp.body = [cell(10 - i, 10) for i in range(8)]
    sp.dir = 0
    ahead = NB[sp.head][0]
    g.foods[ahead] = Food("puffer", ahead, 0)
    _steps_until_move(g, sp)
    assert len(sp.body) == 5, len(sp.body)
    g = _solo()
    sp = g.serpents[0]
    ahead = NB[sp.head][0]
    g.foods[ahead] = Food("puffer", ahead, 0)
    sp.body = sp.body[:3]
    _steps_until_move(g, sp)
    assert len(sp.body) == 3
    g = _solo()
    sp = g.serpents[0]
    ahead = NB[sp.head][0]
    g.foods[ahead] = Food("jelly", ahead, 0)
    _steps_until_move(g, sp)
    assert sp.ghost > 5
    g = _solo()
    sp = g.serpents[0]
    hx, hy = cxy(sp.head)
    sc = cell(hx + 3, hy)
    g.foods[sc] = Food("shrimp", sc, 0)
    g.foods[sc].mt = 0
    sp.speed = 0.0
    for _ in range(30):
        g.drift_food()
    fx = [cxy(c) for c, f in g.foods.items() if f.kind == "shrimp"][0]
    assert abs(fx[0] - hx) + abs(fx[1] - hy) > 3, fx
    # currents: fast with them, slow against them, and they carry the plankton
    ri = 2
    wall, cur = REEF_DATA[ri]
    def steps_in(dirn, y):
        g = Game([(0, "p1", "normal", None)], mode="solo", reef=ri, seed=4, quiet=True)
        g.foods.clear()
        g.state = "play"
        sp = g.serpents[0]
        x0 = 20 - (6 if dirn == 0 else -6)
        sp.body = [cell(x0 - (1 if dirn == 0 else -1) * i, y) for i in range(3)]
        sp.dir, sp.fresh = dirn, False
        for _ in range(60):
            g.step()
        return sp.steps
    fast, slow = steps_in(0, 7), steps_in(2, 7)
    assert fast > slow * 2, (fast, slow)
    g = Game([(0, "p1", "normal", None)], mode="solo", reef=ri, seed=4, quiet=True)
    g.foods.clear()
    mc = cell(20, 7)
    g.foods[mc] = Food("mote", mc, 0)
    g.foods[mc].mt = 0
    for _ in range(100):
        g.drift_food()
    assert [cxy(c) for c in g.foods][0][0] > 20
    # tunnels: out one side, in at the other
    g = Game([(0, "p1", "normal", None)], mode="solo", reef=2, seed=4, quiet=True)
    g.foods.clear()
    g.state = "play"
    sp = g.serpents[0]
    sp.body, sp.dir, sp.fresh = [cell(1, 7), cell(2, 7), cell(3, 7)], 2, False
    for _ in range(3):
        _steps_until_move(g, sp)
    assert sp.alive and cxy(sp.head)[0] >= GW - 2, cxy(sp.head)
    # the solo gate: eat enough, it opens, swim through, the next reef
    g = _solo()
    sp = g.serpents[0]
    g.eaten = g.need - 1
    ahead = NB[sp.head][0]
    g.foods[ahead] = Food("mote", ahead, 0)
    _steps_until_move(g, sp)
    assert g.gate_open and not g.wall[cell(GATE[0], 0)]
    sp.body = [cell(GATE[0], 1), cell(GATE[0], 2), cell(GATE[0], 3)]
    sp.dir = 3
    _steps_until_move(g, sp)
    assert g.state == "cleared"
    for _ in range(int(2.8 / DT)):
        g.step()
    assert g.reef_i == 1 and g.state == "intro" and sp.score > 0
    # rounds and the match: last one swimming; the clock gives it to the longest
    g = party2()
    g.target = 2
    a, b = g.serpents
    g.kill(b)
    g.step()
    assert g.state == "roundend" and g.round_winner is a and a.wins == 1
    for _ in range(int((END_T + 0.1) / DT)):
        g.step()
    assert g.state == "intro" and g.round_no == 1 and a.alive and b.alive
    g.state = "play"
    g.kill(b)
    g.step()
    for _ in range(int((END_T + 0.1) / DT)):
        g.step()
    assert g.state == "over" and g.winner is a
    g = party2()
    a, b = g.serpents
    a.speed = b.speed = 0.0
    b.grow = 0
    a.body.append(a.body[-1])
    g.round_t = ROUND_T
    g.step()
    assert g.state == "roundend" and g.round_winner is a
    # the computer: it keeps swimming
    surv = []
    for seed in range(3):
        g = Game([(0, "cpu", "hard", None)], mode="auto", seed=seed, quiet=True)
        g.state = "play"
        t = 0.0
        while t < 40 and g.serpents[0].alive and g.state == "play":
            g.step()
            t += DT
        surv.append((t, len(g.serpents[0].body), g.state))
    assert sum(1 for t, n, s_ in surv if t >= 40 or s_ == "cleared") >= 2, surv
    assert max(n for t, n, s_ in surv) > START_LEN + 5, surv
    g = Game([(i, "cpu", ("hard", "normal", "normal", "easy")[i], None) for i in range(4)], mode="auto", target=1, seed=9,
             quiet=True)
    t = 0.0
    while g.state != "over" and t < 400:
        g.step()
        t += DT
    assert g.state == "over", "a party match did not finish"
    # the LAN game: the guest steers its serpent, the host ends it; a guest who leaves becomes the computer
    st = dict(DEFAULT_SETUP, total=2, reef=0)
    spec = lan_spec(TitleDemo(), st)
    res, frames, sounds, srv = arcadenet.try_match(spec, [(2.9, "esc"), (3.0, "q")],
                                                   [(0.3, "w", "press")], seconds=3.2)
    assert res == "quit" and frames >= 5, (res, frames)
    gg = srv.game
    assert gg.serpents[1].ctl == "p2" and (gg.serpents[1].dir == 3 or not gg.serpents[1].alive), gg.serpents[1].dir
    res, frames, sounds, srv = arcadenet.try_match(spec, [(1.6, "esc"), (1.7, "q")], [(0.1, "a", "press")], leave=True)
    assert res == "quit" and srv.game.serpents[1].ctl == "cpu", srv.game.serpents[1].ctl
    # pictures at every size; the frame time in a big window
    st = dict(DEFAULT_SETUP)
    for cols, rows in ((60, 22), (100, 32), (180, 50), (255, 80)):
        d = TitleDemo()
        for i in range(20):
            d.scene(cols, rows, 0.1)
        for sel in range(len(menu_items(st))):
            render_menu(d, cols, rows, sel, st, 0.05, sel == 1).emit()
        for mode in ("solo", "party"):
            g = make_game(mode, st, seed=2, quiet=True)
            for _ in range(200):
                g.step()
            g.spawn_special()
            g.spawn_special()
            render(g, cols, rows).emit()
            g.paused = True
            cv = render(g, cols, rows)
            overlay(cv, PAUSE_LINES)
            cv.emit()
            g.paused = False
            g.state = "over"
            g.winner = g.serpents[0]
            cv = render(g, cols, rows)
            render_over(g, cv, "Enter: again")
            cv.emit()
    try:
        TitleDemo().scene(20, 8, 0.1)
        raise AssertionError("a tiny scene should refuse")
    except ValueError:
        pass
    g = make_game("party", st, seed=5, quiet=True)
    g.state = "play"
    for _ in range(300):
        g.step()
    render(g, 255, 80)
    tt = time.time()
    for _ in range(10):
        g.step()
        render(g, 255, 80).emit()
    frame_ms = (time.time() - tt) * 100
    # auto mode and a real play loop
    term = FakeTerm([(0.1, "+"), (0.2, "+"), (0.5, " "), (0.6, "?"), (0.7, "x"), (0.8, " "), (1.2, "esc")])
    run_auto(term, st)
    assert term.frames > 5 and not term.script
    term = FakeTerm([(0.1, "d"), (0.2, "s"), (0.3, "w"), (0.5, "esc"), (0.6, "v"), (0.7, "q")])
    play(term, Controls(False), "party", st)
    assert term.frames > 5
    arcadekit.set_view(view0)
    assert not os.path.exists(arcadekit.SCORES_PATH), "a score was written without a game"
    g = _solo()
    g.serpents[0].score = 123
    g.state = "over"
    finish(g)
    assert load_scores()[GAME]["normal"] == 123
    print("Self-test ok: reefs, movement and double turns, growth, coral, own coils and the jelly glow, bodies, "
          "head to head, swapped heads, tail chasing, pearl / shrimp / puffer / jelly, currents (%d vs %d steps), "
          "drifting plankton, tunnels, the solo gate, rounds, the clock, the computer (%s), LAN, four window sizes, "
          "%.1f ms a frame at 255x80, auto mode, play loop (%.1fs)" % (
              fast, slow, ", ".join("%.0fs/%d" % s_[:2] for s_ in surv), frame_ms, time.time() - t0))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        main()
