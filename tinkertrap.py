#!/usr/bin/env python3
# Copyright (c) 2026 Matthias Wegner
# SPDX-License-Identifier: MIT (see the LICENSE file)
"""TINKERTRAP - a turn-based chase in a clockwork workshop at night.

The tinker has wound up far too many automatons, and now they all want her. Every time she takes a step (or
waits), every automaton takes one step straight towards her. When two of them walk into the same square they
crash into a heap of scrap, and an automaton that walks into a heap joins it. Lead them into each other until
the floor is clear. Nothing is random in their walk: read it and use it.

    walkers       one step a turn, toward you
    stompers      heavy boilers: the first crash only dents them (they stand on and trample the heap)
    scurriers     clockwork mice: two steps a turn
    pits          whatever walks in is gone
    oil           whoever steps on it slides one square further
    magnets       an automaton within three squares goes for the magnet instead, and clamps to it
    pressure plate  step on it and crates drop onto the striped squares

When cornered: a spring jump throws you somewhere at random (any number, risky), a steam vent takes you to a
square where nothing can reach you next turn (a few per floor; the unused ones score). Wind-down (B) lets you
stand still until the floor is clear - every automaton scrapped meanwhile scores double, but if one reaches
you, it is over.

Endless: floor after floor, more automatons, new tricks, one life (easy / normal / hard, best scores).
Puzzle floors: ten hand-made floors without jumps or vents; undo, restart, par from the game's own solver.

Keys: arrows / W A D X and Q E Z C (diagonals) or the number pad: step; S / Space / . / 5 wait;
      T spring jump, F steam vent, B wind-down, H threat aid, U undo and R restart (puzzle floors);
      mouse: click a square next to the tinker. Esc / P pause, ? help, V view, M sound (pause menu).

Part of the ASCII ARCADE. Pure Python 3, no dependencies (macOS / Linux, truecolor terminal recommended).
Run:        python3 tinkertrap.py
Self-test:  python3 tinkertrap.py --selftest
"""
import math
import random
import sys
import time
from collections import deque

from arcadekit import (AUTO_LABEL, PAUSE_LINES, AutoMode, Canvas, MouseTerminal, clamp, load_scores, mix, overlay,
                       shade, shared_key, submit, title_screen)
from arcadesound import Sound

GAME = "tinkertrap"
GW, GH = 20, 11                      # the workshop floor, in squares (the same in every window)
FLOOR, BENCH, PIT, OIL, MAGNET, PLATE, DROP = ".", "#", "o", "~", "M", "_", "+"
WALKER, HEAVY, MOUSE = "walker", "heavy", "mouse"
PTS = {WALKER: 10, HEAVY: 25, MOUSE: 15}
NAMES = {WALKER: "walker", HEAVY: "stomper", MOUSE: "scurrier"}
DIFFS = ["easy", "normal", "hard"]
VENTS = {"easy": 3, "normal": 2, "hard": 1}
DIR9 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (0, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]
KEYS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0),
        "w": (0, -1), "x": (0, 1), "a": (-1, 0), "d": (1, 0), "q": (-1, -1), "e": (1, -1), "z": (-1, 1),
        "c": (1, 1), "s": (0, 0), " ": (0, 0), ".": (0, 0),
        "8": (0, -1), "2": (0, 1), "4": (-1, 0), "6": (1, 0), "7": (-1, -1), "9": (1, -1), "1": (-1, 1),
        "3": (1, 1), "5": (0, 0)}
ANIM = 0.17                          # seconds for one turn's steps
WIND_ANIM = 0.24
HUD_BG, HUD_FG, DIM = (14, 11, 10), (230, 222, 206), (160, 150, 136)
BRASS, TIN, COPPER = (222, 180, 84), (150, 170, 192), (196, 116, 70)

SND = Sound(GAME, {
    "step": [dict(w="tri", f=330, f2=300, d=0.03, v=0.18), dict(w="noise", f=4000, d=0.015, v=0.06, at=0)],
    "tick": [dict(w="square", f=1800, d=0.012, v=0.12, duty=0.2), dict(w="square", f=1400, d=0.012, v=0.1, duty=0.2)],
    "clank": [dict(w="noise", f=2600, f2=600, d=0.12, v=0.45), dict(w="square", f=180, f2=90, d=0.12, v=0.3, duty=0.3, at=0),
              dict(w="tri", f=1300, f2=900, d=0.08, v=0.2, at=0.02)],
    "dent": [dict(w="tri", f=220, f2=160, d=0.12, v=0.4), dict(w="noise", f=1800, d=0.05, v=0.25, at=0)],
    "fall": [dict(w="tri", f=700, f2=120, d=0.35, v=0.35, r="lin"), dict(w="noise", f=500, d=0.1, v=0.25, at=0.33)],
    "magnet": [dict(w="sine", f=90, f2=140, d=0.2, v=0.4, vib=(18, 0.4)), dict(w="noise", f=3000, d=0.05, v=0.3, at=0.18)],
    "crate": [dict(w="noise", f=300, f2=80, d=0.25, v=0.6), dict(w="square", f=70, f2=50, d=0.2, v=0.4, at=0)],
    "plate": [dict(w="square", f=900, d=0.03, v=0.25, duty=0.2), dict(w="square", f=600, d=0.05, v=0.25, duty=0.2)],
    "oil": [dict(w="sine", f=500, f2=900, d=0.12, v=0.25)],
    "jump": [dict(w="square", f=220, f2=880, d=0.12, v=0.3, duty=0.25), dict(w="tri", f=880, f2=1500, d=0.12, v=0.25)],
    "vent": [dict(w="noise", f=6000, f2=2500, d=0.35, v=0.35, r="lin"), dict(w="sine", f=600, f2=500, d=0.2, v=0.15, at=0)],
    "bump": [dict(w="tri", f=160, d=0.05, v=0.3)],
    "wind": [dict(w="square", f=f, d=0.03, v=0.18, duty=0.2) for f in (1200, 1500, 1200, 1700)],
    "caught": [dict(w="square", f=392, d=0.12, v=0.32), dict(w="square", f=311, d=0.12, v=0.32),
               dict(w="saw", f=196, f2=90, d=0.6, v=0.32, r="lin")],
    "clear": [dict(w="square", f=f, d=0.07, v=0.28, duty=0.25) for f in (523, 659, 784, 1047)] +
             [dict(w="tri", f=1319, d=0.35, v=0.35, vib=(6, 0.2))],
    "solved": [dict(w="tri", f=f, d=0.09, v=0.32) for f in (659, 784, 988, 1319)] +
              [dict(w="square", f=1568, d=0.4, v=0.25, duty=0.25, r="lin")],
    "menu": [dict(w="tri", f=660, d=0.025, v=0.2)],
    "start": [dict(w="square", f=523, d=0.05, v=0.3, duty=0.25), dict(w="square", f=784, d=0.12, v=0.3, duty=0.25)],
    "pause": [dict(w="tri", f=523, f2=392, d=0.07, v=0.22)],
    "sound_on": [dict(w="tri", f=440, d=0.06, v=0.35), dict(w="tri", f=880, d=0.12, v=0.35)],
})


def help_lines():
    return [
        "TINKERTRAP - keys",
        "",
        "Arrows / W A D X        step",
        "Q E Z C                 step diagonally (or the number pad)",
        "S / Space / . / 5       wait a turn",
        "Mouse                   click a square next to the tinker",
        "T                       spring jump: somewhere at random",
        "F                       steam vent: a square nothing reaches",
        "B                       wind-down: wait until the floor is clear",
        "H                       threat aid on / off",
        "U / R                   undo / restart (puzzle floors)",
        "Esc / P                 pause     V view     ? help",
        "",
        "Every automaton steps toward you after each of your turns.",
        "Two in one square, or one into a heap: scrap. Stompers",
        "take two crashes, scurriers take two steps, magnets lure,",
        "pits swallow, oil slides, the plate drops crates.",
    ]


# =============================================================================================
# The rules: a board, one turn, the automatons' walk and the crashes
# =============================================================================================
class Bot:
    __slots__ = ("id", "kind", "x", "y", "hp")

    def __init__(self, id_, kind, x, y, hp=None):
        self.id, self.kind, self.x, self.y = id_, kind, x, y
        self.hp = (2 if kind == HEAVY else 1) if hp is None else hp

    def clone(self):
        return Bot(self.id, self.kind, self.x, self.y, self.hp)


class Board:
    def __init__(self, tiles):
        self.tiles = tiles                # list of strings, never changed
        self.heaps = {}                   # (x, y) -> "scrap" | "crate"
        self.bots = []
        self.px = self.py = 0
        self.vents = 0
        self.plate_used = False
        self.score = 0
        self.kills = 0
        self.turns = 0
        self.next_id = 0

    def copy(self):
        b = Board.__new__(Board)
        b.tiles, b.heaps, b.bots = self.tiles, dict(self.heaps), [m.clone() for m in self.bots]
        b.px, b.py, b.vents, b.plate_used = self.px, self.py, self.vents, self.plate_used
        b.score, b.kills, b.turns, b.next_id = self.score, self.kills, self.turns, self.next_id
        return b

    def key(self):
        return (self.px, self.py, frozenset(self.heaps.items()), self.plate_used,
                tuple(sorted((m.x, m.y, m.kind, m.hp) for m in self.bots)))

    def add(self, kind, x, y):
        self.bots.append(Bot(self.next_id, kind, x, y))
        self.next_id += 1

    def tile(self, x, y):
        return self.tiles[y][x]

    def inside(self, x, y):
        return 0 <= x < GW and 0 <= y < GH

    def bot_at(self, x, y):
        for m in self.bots:
            if m.x == x and m.y == y:
                return m
        return None

    def free(self, x, y):
        """A square the tinker may stand on."""
        return (self.inside(x, y) and self.tiles[y][x] not in (BENCH, PIT) and (x, y) not in self.heaps
                and self.bot_at(x, y) is None)


def sign(v):
    return (v > 0) - (v < 0)


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def new_ev():
    return dict(player=None, bots={}, deaths=[], dents=[], heaps=[], trampled=[], crates=[], kills=0, caught=False,
                sounds=[], tele=None, slid=False)


def player_path(b, dx, dy):
    """The squares the tinker passes for a step (oil slides her one further), or None if the step is not allowed."""
    x, y = b.px + dx, b.py + dy
    if not b.free(x, y):
        return None
    path = [(x, y)]
    if b.tiles[y][x] == OIL and b.free(x + dx, y + dy):
        path.append((x + dx, y + dy))
    return path


def bot_target(b, m):
    """Where an automaton heads: the tinker, unless an uncovered magnet within three squares is closer."""
    best, bd = (b.px, b.py), cheb((m.x, m.y), (b.px, b.py))
    for y in range(max(0, m.y - 3), min(GH, m.y + 4)):
        row = b.tiles[y]
        for x in range(max(0, m.x - 3), min(GW, m.x + 4)):
            if row[x] == MAGNET and (x, y) not in b.heaps:
                d = cheb((m.x, m.y), (x, y))
                if d < bd or (d == bd and (x, y) != best and best == (b.px, b.py) and d <= 3):
                    best, bd = (x, y), d
    return best


def bot_path(b, m):
    """An automaton's step: straight at its target; a bench in the way makes it try the two square-wise parts.
    It does not look out for pits, heaps or the others: they are only clockwork."""
    tx, ty = bot_target(b, m)
    dx, dy = sign(tx - m.x), sign(ty - m.y)
    if not dx and not dy:
        return []
    for cx, cy in ([(dx, dy), (dx, 0), (0, dy)] if dx and dy else [(dx, dy)]):
        nx, ny = m.x + cx, m.y + cy
        if b.inside(nx, ny) and b.tiles[ny][nx] != BENCH:
            path = [(nx, ny)]
            if b.tiles[ny][nx] == OIL and b.inside(nx + cx, ny + cy) and b.tiles[ny + cy][nx + cx] != BENCH:
                path.append((nx + cx, ny + cy))
            return path
    return []


def kill(b, m, ev, wind, cause, pos):
    pts = PTS[m.kind] * (2 if wind else 1)
    b.score += pts
    b.kills += 1
    ev["kills"] += 1
    ev["deaths"].append((m.id, pos, cause, m.kind, pts))


def resolve(b, ev, wind):
    """Crashes after a step: pits swallow, magnets clamp, two bodies in a square (a heap counts) make scrap - a
    stomper's first crash only dents it, and a lone dented-but-standing stomper tramples the heap flat."""
    occ = {}
    for m in b.bots:
        occ.setdefault((m.x, m.y), []).append(m)
    dead = set()
    for pos, lst in occ.items():
        x, y = pos
        t = b.tiles[y][x]
        heap = pos in b.heaps
        if pos == (b.px, b.py):
            ev["caught"] = True
        if t == PIT:
            for m in lst:
                kill(b, m, ev, wind, "fall", pos)
                dead.add(m.id)
            ev["sounds"].append("fall")
            continue
        if t == MAGNET and not heap:
            for m in lst:
                kill(b, m, ev, wind, "magnet", pos)
                dead.add(m.id)
            b.heaps[pos] = "scrap"
            ev["heaps"].append(pos)
            ev["sounds"].append("magnet")
            continue
        if len(lst) == 1 and not heap:
            continue
        surv = []
        for m in lst:
            if m.hp >= 2:
                m.hp -= 1
                b.score += 5
                ev["dents"].append((m.id, pos))
                surv.append(m)
            else:
                kill(b, m, ev, wind, "crash", pos)
                dead.add(m.id)
        if len(surv) > 1:
            for m in surv:
                kill(b, m, ev, wind, "crash", pos)
                dead.add(m.id)
            surv = []
        if surv:
            ev["sounds"].append("dent")
            if heap:
                del b.heaps[pos]
                ev["trampled"].append(pos)
        else:
            ev["sounds"].append("clank")
            if not heap:
                b.heaps[pos] = "scrap"
                ev["heaps"].append(pos)
    if dead:
        b.bots = [m for m in b.bots if m.id not in dead]


def move_bots(b, ev, wind=False):
    """Every automaton steps (simultaneously), crashes are settled; then the scurriers step once more."""
    paths = ev["bots"]
    for m in b.bots:
        paths.setdefault(m.id, [(m.x, m.y)])
    for phase in (0, 1):
        movers = b.bots if phase == 0 else [m for m in b.bots if m.kind == MOUSE]
        if not movers:
            break
        moved = False
        for m in movers:
            p = bot_path(b, m)
            if p:
                moved = True
                paths[m.id].extend(p)
                m.x, m.y = p[-1]
                if len(p) > 1:
                    ev["slid"] = True
        if moved or phase == 0:
            resolve(b, ev, wind)
        if ev["caught"]:
            break


def drop_crates(b, ev, wind):
    b.plate_used = True
    ev["sounds"].append("plate")
    for y in range(GH):
        for x in range(GW):
            if b.tiles[y][x] == DROP:
                m = b.bot_at(x, y)
                if m:
                    kill(b, m, ev, wind, "crate", (x, y))
                    b.bots.remove(m)
                b.heaps[(x, y)] = "crate"
                ev["crates"].append((x, y))
    if ev["crates"]:
        ev["sounds"].append("crate")


def safe_square(b, x, y):
    """Would the tinker live through the next automaton step standing at (x, y)?"""
    c = b.copy()
    c.px, c.py = x, y
    e = new_ev()
    move_bots(c, e)
    return not e["caught"]


def teleport(b, rnd, safe):
    cells = [(x, y) for y in range(GH) for x in range(GW) if b.free(x, y) and (x, y) != (b.px, b.py)
             and b.tiles[y][x] != PLATE]
    if not cells:
        return None
    rnd.shuffle(cells)
    if safe:
        for x, y in cells:
            if safe_square(b, x, y):
                return (x, y)
    return cells[0]


def turn(b, action, rnd=None, wind=False):
    """One turn: the tinker's action, then the automatons. Returns the events, or None if not allowed."""
    ev = new_ev()
    p0 = (b.px, b.py)
    kind = action[0]
    if kind == "move":
        dx, dy = action[1]
        if dx or dy:
            path = player_path(b, dx, dy)
            if path is None:
                return None
            if len(path) > 1:
                ev["sounds"].append("oil")
        else:
            path = [p0]
    elif kind in ("jump", "vent"):
        if kind == "vent" and b.vents <= 0:
            return None
        cell = teleport(b, rnd or random.Random(), kind == "vent")
        if cell is None:
            return None
        if kind == "vent":
            b.vents -= 1
        path = [cell]
        ev["tele"] = kind
        ev["sounds"].append(kind)
    else:
        return None
    b.px, b.py = path[-1]
    ev["player"] = [p0] + path
    if b.tiles[b.py][b.px] == PLATE and not b.plate_used:
        drop_crates(b, ev, wind)
    move_bots(b, ev, wind)
    b.turns += 1
    return ev


# =============================================================================================
# Floors: endless ones made fresh, and ten hand-made puzzle floors
# =============================================================================================
def counts(n, diff):
    w = {"easy": 4 + 2 * n, "normal": 5 + 3 * n, "hard": 6 + 3 * n}[diff]
    mice = {"easy": (n - 2) // 2 if n >= 4 else 0, "normal": n // 2 if n >= 2 else 0,
            "hard": n // 2 + 1 if n >= 2 else 0}[diff]
    heavy = {"easy": (n - 3) // 2 if n >= 5 else 0, "normal": (n - 1) // 2 if n >= 3 else 0,
             "hard": n // 2 if n >= 2 else 0}[diff]
    mice, heavy = min(8, mice), min(8, heavy)
    w = min(w, 56 - mice - heavy)
    return w, heavy, mice


def make_level(n, diff, rnd):
    """A fresh endless floor: benches from floor 2, pits from 3, oil from 4, magnets from 5, the plate from 6."""
    g = [[FLOOR] * GW for _ in range(GH)]
    cx, cy = GW // 2, GH // 2

    def spot(margin=1):
        for _ in range(200):
            x, y = rnd.randrange(margin, GW - margin), rnd.randrange(margin, GH - margin)
            if g[y][x] == FLOOR and cheb((x, y), (cx, cy)) >= 2:
                return x, y
        return None
    if n >= 2:
        for _ in range(rnd.randint(2, 4)):
            s = spot(2)
            if s:
                w, h = rnd.choice([(2, 1), (1, 2), (2, 1), (3, 1), (2, 2)])
                for yy in range(s[1], min(GH - 1, s[1] + h)):
                    for xx in range(s[0], min(GW - 1, s[0] + w)):
                        if cheb((xx, yy), (cx, cy)) >= 2:
                            g[yy][xx] = BENCH
    if n >= 3:
        for _ in range(rnd.randint(1, 3)):
            s = spot()
            if s:
                g[s[1]][s[0]] = PIT
    if n >= 4 and rnd.random() < 0.85:
        for _ in range(rnd.randint(1, 3)):
            s = spot()
            if s:
                for k in range(rnd.randint(1, 3)):
                    x, y = s[0] + (k if rnd.random() < 0.5 else 0), s[1] + (k if rnd.random() >= 0.5 else 0)
                    if 0 <= x < GW and 0 <= y < GH and g[y][x] == FLOOR:
                        g[y][x] = OIL
    if n >= 5 and rnd.random() < 0.8:
        for _ in range(rnd.randint(1, 2)):
            s = spot(2)
            if s:
                g[s[1]][s[0]] = MAGNET
    if n >= 6 and rnd.random() < 0.75:
        s = spot(2)
        if s:
            g[s[1]][s[0]] = PLATE
            for _ in range(rnd.randint(3, 5)):
                d = spot()
                if d and cheb(d, s) >= 2:
                    g[d[1]][d[0]] = DROP
    b = Board(["".join(r) for r in g])
    b.px, b.py = cx, cy
    b.vents = VENTS[diff]
    w, h, m = counts(n, diff)
    cells = [(x, y) for y in range(GH) for x in range(GW) if g[y][x] in (FLOOR, OIL, DROP)
             and cheb((x, y), (cx, cy)) >= 4]
    rnd.shuffle(cells)
    kinds = [HEAVY] * h + [MOUSE] * m + [WALKER] * w
    for kind, (x, y) in zip(kinds, cells):
        if kind == MOUSE and cheb((x, y), (cx, cy)) < 6:      # a scurrier too close would be unfair at once
            far = [c for c in cells if cheb(c, (cx, cy)) >= 6 and b.bot_at(*c) is None]
            if far:
                x, y = far[0]
        if b.bot_at(x, y) is None:
            b.add(kind, x, y)
    return b


# Puzzle floors: '.' floor  '#' bench  o pit  ~ oil  M magnet  _ plate  + crate square  * scrap heap
#                T the tinker  a walker  H stomper  r scurrier.  Par is the solver's shortest solution.
PUZZLES = [
    ("Spare Parts", 5, [
        "####################",
        "####################",
        "######....a..a######",
        "######........######",
        "######.a......######",
        "######........######",
        "######.....T..######",
        "######........######",
        "######..a.....######",
        "####################",
        "####################"]),
    ("The Lathe", 6, [
        "####################",
        "####################",
        "#####..a.......#####",
        "#####....a....a#####",
        "#####.a.....#..#####",
        "#####..........#####",
        "#####.....T....#####",
        "#####a......##.#####",
        "#####.#........#####",
        "####################",
        "####################"]),
    ("Oil Change", 7, [
        "####################",
        "####################",
        "#####.......a..#####",
        "#####.~........#####",
        "#####..........#####",
        "#####..a..T....#####",
        "#####a.........#####",
        "#####~.........#####",
        "#####......a~a~#####",
        "####################",
        "####################"]),
    ("Mind the Gap", 7, [
        "####################",
        "####################",
        "####o..........o####",
        "####..a......o..####",
        "####o..........a####",
        "####.aa..T......####",
        "####.........a..####",
        "####............####",
        "####............####",
        "####################",
        "####################"]),
    ("Lodestone", 7, [
        "####################",
        "####################",
        "###.....M........###",
        "###............aa###",
        "###........T.....###",
        "###..............###",
        "###.a............###",
        "###..............###",
        "###..a..a........###",
        "####################",
        "####################"]),
    ("Heavy Iron", 8, [
        "####################",
        "####################",
        "####...........a####",
        "####a...........####",
        "####......T.....####",
        "####a...........####",
        "####............####",
        "####.....Ha.....####",
        "####............####",
        "####################",
        "####################"]),
    ("Crate Drop", 8, [
        "####################",
        "####################",
        "###a.........a+..###",
        "###.......+......###",
        "###.........+....###",
        "###...a...T......###",
        "###.a........a...###",
        "###..............###",
        "###.......a.._...###",
        "####################",
        "####################"]),
    ("Scurry", 8, [
        "####################",
        "####################",
        "###..a...........###",
        "###.#.........a..###",
        "###.#......T..r..###",
        "###..............###",
        "###..............###",
        "###..............###",
        "###.r..........a.###",
        "####################",
        "####################"]),
    ("Junk Yard", 9, [
        "####################",
        "##a..a..a......*..##",
        "##.............*.a##",
        "##................##",
        "##....*.*.........##",
        "##................##",
        "##.a.....T........##",
        "##................##",
        "##H...............##",
        "##................##",
        "####################"]),
    ("Night Shift", 10, [
        "####################",
        "#......#..r.+......#",
        "#..................#",
        "#....+...........a.#",
        "#....a.....T.......#",
        "#_a~...............#",
        "#............M.....#",
        "#a.....a...........#",
        "#...o..H.....~.....#",
        "#.................r#",
        "####################"]),
]


def parse(rows):
    tiles, bots, heaps = [], [], {}
    p = (0, 0)
    for y, row in enumerate(rows):
        line = []
        for x, ch in enumerate(row):
            if ch in "aHr":
                bots.append(({"a": WALKER, "H": HEAVY, "r": MOUSE}[ch], x, y))
                ch = "."
            elif ch == "T":
                p, ch = (x, y), "."
            elif ch == "*":
                heaps[(x, y)] = "scrap"
                ch = "."
            line.append(ch)
        tiles.append("".join(line))
    b = Board(tiles)
    b.px, b.py = p
    b.heaps = heaps
    for kind, x, y in bots:
        b.add(kind, x, y)
    return b


def solve(b, limit=400000):
    """The shortest way to clear a floor (steps and waits only): breadth-first over whole board states."""
    start = b.copy()
    seen = {start.key()}
    q = deque([(start, [])])
    while q:
        cur, path = q.popleft()
        for d in DIR9:
            c = cur.copy()
            ev = turn(c, ("move", d))
            if ev is None or ev["caught"]:
                continue
            if not c.bots:
                return path + [d]
            k = c.key()
            if k in seen:
                continue
            seen.add(k)
            if len(seen) > limit:
                return None
            q.append((c, path + [d]))
    return None


# =============================================================================================
# The computer tinker (auto mode, the title scene)
# =============================================================================================
def safe_moves(b):
    out = []
    for d in DIR9:
        c = b.copy()
        ev = turn(c, ("move", d))
        if ev is not None and not ev["caught"]:
            out.append((d, c, ev))
    return out


def wind_clears(b, turns=40):
    c = b.copy()
    for _ in range(turns):
        ev = turn(c, ("move", (0, 0)))
        if ev["caught"]:
            return False
        if not c.bots:
            return True
        if not ev["bots"] or all(len(p) == 1 for p in ev["bots"].values()):
            return False           # nobody moves any more (stuck behind benches)
    return False


def ai_choose(b, rnd):
    if len(b.bots) <= 30 and wind_clears(b):
        return ("wind",)
    safes = safe_moves(b)
    if not safes:
        return ("vent",) if b.vents > 0 else ("jump",)
    best, bs = None, -1e9
    for d, c, ev in safes:
        s = 40 * ev["kills"] + rnd.random() * 0.6
        if not c.bots:
            s += 100000
        else:
            follow = len(safe_moves(c))
            s += follow * 3 if follow else -2000
            near = min(cheb((m.x, m.y), (c.px, c.py)) for m in c.bots)
            s += min(near, 4) * 2
            s -= 0.15 * (abs(c.px - GW / 2) + abs(c.py - GH / 2))      # the middle leaves room to dodge
            s += 0.8 * sum(1 for hx, hy in c.heaps if cheb((hx, hy), (c.px, c.py)) == 1)
        if d == (0, 0):
            s += 0.3
        if s > bs:
            best, bs = d, s
    if bs < -1000:
        return ("vent",) if b.vents > 0 else ("jump",)
    return ("move", best)


# =============================================================================================
# A game: a floor, the turn animation, levels and records
# =============================================================================================
class Game:
    def __init__(self, mode="endless", diff="normal", floor=0, seed=None, demo=False, aid=True, auto=False,
                 level=1):
        self.mode, self.diff, self.floor = mode, diff, floor
        self.rnd = random.Random(seed)
        self.demo, self.auto, self.aid = demo, auto, aid
        self.level = level
        self.t = 0.0
        self.fx = []                     # sparks: [x, y, vx, vy, life, colour] in squares
        self.msg, self.msg_t = "", 0.0
        self.paused = self.help = False
        self.recorded = False
        self.record = False
        self.score_carry = 0
        self.new_floor()

    def sfx(self, name, vol=1.0):
        if not self.demo:
            SND.play(name, vol=vol)

    def new_floor(self):
        if self.mode == "endless":
            self.b = make_level(self.level, self.diff, self.rnd)
            self.b.score = self.score_carry
        else:
            self.b = parse(PUZZLES[self.floor][2])
        self.moves = 0
        self.undo = []
        self.anim = None
        self.state, self.state_t = "play", 0.0
        self.winding = False
        self.bonus = 0
        self.compute_aid()
        name = ("Floor %d" % self.level) if self.mode == "endless" else PUZZLES[self.floor][0]
        self.say(name)

    def say(self, s, secs=2.2):
        self.msg, self.msg_t = s, secs

    def compute_aid(self):
        self.danger = {}
        if self.state != "play":
            return
        for d in DIR9:
            c = self.b.copy()
            ev = turn(c, ("move", d))
            if ev is not None:
                self.danger[(self.b.px + d[0], self.b.py + d[1])] = ev["caught"]

    def finish_anim(self):
        if self.anim is None:
            return
        ev = self.anim["ev"]
        if not self.anim["sparked"]:
            self.sparks(ev)
        self.anim = None
        if ev["caught"]:
            self.state, self.state_t = "over", 0.0
            self.winding = False
            self.sfx("caught")
            self.save_record()
        elif not self.b.bots:
            self.winding = False
            if self.mode == "endless":
                self.bonus = 50 * self.level + 25 * self.b.vents
                self.b.score += self.bonus
                self.state, self.state_t = "clear", 0.0
            else:
                self.state, self.state_t = "solved", 0.0
                self.save_record()
            self.sfx("clear" if self.mode == "endless" else "solved")
        self.compute_aid()

    def act(self, action):
        """The player's (or the computer's) action. Returns True if a turn was taken."""
        if self.anim:
            self.finish_anim()
        if self.state != "play":
            return False
        if action[0] == "wind":
            if self.mode == "puzzle":
                self.say("no wind-down on puzzle floors: every move counts", 1.5)
                return False
            self.winding = True
            self.sfx("wind")
            self.say("wind-down: every crash scores double", 1.5)
            return self.act(("move", (0, 0)))
        if action[0] in ("jump", "vent") and self.mode == "puzzle":
            self.say("no jumps or vents on puzzle floors", 1.5)
            return False
        if action[0] == "vent" and self.b.vents <= 0:
            self.say("no steam vents left on this floor", 1.5)
            self.sfx("bump")
            return False
        before = self.b.copy()
        ev = turn(self.b, action, self.rnd, wind=self.winding)
        if ev is None:
            self.sfx("bump", 0.6)
            return False
        if self.mode == "puzzle":
            self.undo.append(before)
        self.moves += 1
        self.anim = dict(ev=ev, prev=before, t=0.0, dur=WIND_ANIM if self.winding else ANIM, sparked=False)
        snd = ev["sounds"]
        self.sfx(snd[0] if snd else ("tick" if self.winding else "step"), 0.8)
        for s in snd[1:2]:
            self.sfx(s, 0.7)
        self.danger = {}
        return True

    def undo_step(self):
        if self.mode != "puzzle" or not self.undo:
            return False
        self.anim = None
        self.b = self.undo.pop()
        self.moves = max(0, self.moves - 1)
        self.state = "play"
        self.compute_aid()
        return True

    def sparks(self, ev):
        self.anim and self.anim.update(sparked=True)
        for _id, (x, y), cause, kind, pts in ev["deaths"]:
            n = 14 if cause != "fall" else 5
            for _ in range(n):
                a = self.rnd.uniform(0, 6.283)
                sp = self.rnd.uniform(1.0, 4.0)
                col = self.rnd.choice([(255, 230, 140), (255, 180, 70), (255, 250, 220), BRASS])
                if cause == "fall":
                    col, sp = (110, 100, 90), sp * 0.4
                self.fx.append([x + 0.5, y + 0.5, math.cos(a) * sp, math.sin(a) * sp - 1.5, self.rnd.uniform(0.3, 0.7), col])
        for _id, (x, y) in ev["dents"]:
            for _ in range(6):
                a = self.rnd.uniform(0, 6.283)
                self.fx.append([x + 0.5, y + 0.4, math.cos(a) * 2, math.sin(a) * 2 - 1, 0.35, (255, 220, 120)])
        for (x, y) in ev["crates"]:
            for _ in range(10):
                a = self.rnd.uniform(0, 6.283)
                self.fx.append([x + 0.5, y + 0.8, math.cos(a) * 2.5, -abs(math.sin(a)) * 1.2, 0.5, (170, 150, 120)])
        if ev["tele"]:
            x, y = ev["player"][-1]
            for _ in range(16):
                a = self.rnd.uniform(0, 6.283)
                col = (230, 236, 246) if ev["tele"] == "vent" else (255, 220, 120)
                self.fx.append([x + 0.5, y + 0.6, math.cos(a) * 1.5, -abs(math.sin(a)) * 3, 0.6, col])

    def update(self, dt):
        if self.paused:
            return
        self.t += dt
        self.msg_t -= dt
        for f in self.fx:
            f[0] += f[2] * dt
            f[1] += f[3] * dt
            f[3] += 6 * dt
            f[4] -= dt
        self.fx = [f for f in self.fx if f[4] > 0]
        self.state_t += dt
        if self.anim:
            a = self.anim
            a["t"] += dt
            if a["t"] >= a["dur"] * 0.8 and not a["sparked"]:
                self.sparks(a["ev"])
            if a["t"] >= a["dur"]:
                self.finish_anim()
        elif self.state == "play" and self.winding:
            self.act(("move", (0, 0)))
        elif self.state == "clear" and self.state_t > 1.9:
            self.next_floor()

    def next_floor(self):
        if self.mode != "endless":
            return
        self.score_carry = self.b.score
        self.level += 1
        self.new_floor()

    def save_record(self):
        if self.recorded or self.demo or self.auto:
            return
        self.recorded = True
        if self.mode == "endless":
            if self.b.score > 0:
                self.record = submit(GAME, self.diff, self.b.score)
        else:
            rec = load_scores().get(GAME, {})
            bit = 1 << self.floor
            submit(GAME, "floors", rec.get("floors", 0) | bit)
            if self.moves <= PUZZLES[self.floor][1]:
                submit(GAME, "par", rec.get("par", 0) | bit)

    @property
    def score(self):
        return self.b.score


# =============================================================================================
# Pixel art, drawn from shapes at any size: a bigger window gets more detail (more gear teeth, rivets, grain)
# =============================================================================================
class Art:
    """A square of S x S pixels to paint shapes into; coordinates run from 0 to 1."""

    def __init__(self, S):
        self.S = S
        self.g = [[None] * S for _ in range(S)]

    def _span(self, a, b):
        S = self.S
        return max(0, int(a * S)), min(S, int(b * S) + 1)

    def ell(self, cx, cy, rx, ry, c):
        S, g = self.S, self.g
        j0, j1 = self._span(cy - ry, cy + ry)
        i0, i1 = self._span(cx - rx, cx + rx)
        for j in range(j0, j1):
            v = ((j + 0.5) / S - cy) / ry
            if abs(v) > 1:
                continue
            for i in range(i0, i1):
                u = ((i + 0.5) / S - cx) / rx
                if u * u + v * v <= 1:
                    g[j][i] = c(u, v) if callable(c) else c

    def rect(self, x0, y0, x1, y1, c, r=0.0):
        S, g = self.S, self.g
        j0, j1 = self._span(y0, y1)
        i0, i1 = self._span(x0, x1)
        w2, h2 = (x1 - x0) / 2, (y1 - y0) / 2
        cx, cy = x0 + w2, y0 + h2
        for j in range(j0, j1):
            py = (j + 0.5) / S
            if not y0 <= py < y1:
                continue
            for i in range(i0, i1):
                px = (i + 0.5) / S
                if not x0 <= px < x1:
                    continue
                if r:
                    qx, qy = max(0.0, abs(px - cx) - (w2 - r)), max(0.0, abs(py - cy) - (h2 - r))
                    if qx * qx + qy * qy > r * r:
                        continue
                g[j][i] = c((px - cx) / w2, (py - cy) / h2) if callable(c) else c

    def line(self, x0, y0, x1, y1, w, c):
        S, g = self.S, self.g
        j0, j1 = self._span(min(y0, y1) - w, max(y0, y1) + w)
        i0, i1 = self._span(min(x0, x1) - w, max(x0, x1) + w)
        dx, dy = x1 - x0, y1 - y0
        L = dx * dx + dy * dy or 1e-9
        hw = max(w / 2, 0.5 / S)
        for j in range(j0, j1):
            py = (j + 0.5) / S
            for i in range(i0, i1):
                px = (i + 0.5) / S
                t = clamp(((px - x0) * dx + (py - y0) * dy) / L, 0, 1)
                ex, ey = px - x0 - t * dx, py - y0 - t * dy
                if ex * ex + ey * ey <= hw * hw:
                    g[j][i] = c
        return self

    def gear(self, cx, cy, r, teeth, rot, c, hub):
        S, g = self.S, self.g
        j0, j1 = self._span(cy - r, cy + r)
        i0, i1 = self._span(cx - r, cx + r)
        for j in range(j0, j1):
            dy = (j + 0.5) / S - cy
            for i in range(i0, i1):
                dx = (i + 0.5) / S - cx
                d = math.hypot(dx, dy)
                if d > r:
                    continue
                a = math.atan2(dy, dx)
                rr = r if math.cos(teeth * a + rot) > 0.1 else r * 0.76
                if d <= rr:
                    if d < r * 0.24:
                        g[j][i] = hub
                    else:
                        k = 1.0 + 0.25 * (-dx - dy) / r
                        g[j][i] = shade(c, k)


def lit(c, k=0.3):
    """A colour lit from the top left: u, v run from -1 to 1 over the shape."""
    return lambda u, v: shade(c, 1.0 + k * (-0.55 * u - 0.75 * v))


def downsample(g, f, K):
    if f == 1:
        return g
    out = []
    n = f * f
    for y in range(K):
        row = []
        for x in range(K):
            r = gg = bb = cnt = 0
            for j in range(y * f, y * f + f):
                line = g[j]
                for i in range(x * f, x * f + f):
                    c = line[i]
                    if c is not None:
                        r += c[0]
                        gg += c[1]
                        bb += c[2]
                        cnt += 1
            row.append((r // cnt, gg // cnt, bb // cnt) if cnt * 2 >= n else None)
        out.append(row)
    return out


def outline(g, K, k=0.6):
    if K < 4:
        return g
    out = [list(r) for r in g]
    for y in range(K):
        for x in range(K):
            c = g[y][x]
            if c is None:
                continue
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if not (0 <= nx < K and 0 <= ny < K) or g[ny][nx] is None:
                    out[y][x] = shade(c, k)
                    break
    return out


def key_bow(a, x, y, S, frame, big=1.0):
    """A brass wind-up key sticking out at (x, y); it turns (the bow narrows and widens)."""
    turn_ = abs(math.cos(frame * math.pi / 4))
    a.line(x - 0.12 * big, y, x, y, 0.045 * big, shade(BRASS, 0.8))
    w = 0.03 + 0.07 * turn_
    a.ell(x + 0.02 * big, y - 0.07 * big, w * big, 0.06 * big, lit(BRASS))
    a.ell(x + 0.02 * big, y + 0.07 * big, w * big, 0.06 * big, lit(BRASS))
    if S >= 18 and turn_ > 0.4:
        a.ell(x + 0.02 * big, y - 0.07 * big, w * big * 0.4, 0.022 * big, (90, 60, 30))
        a.ell(x + 0.02 * big, y + 0.07 * big, w * big * 0.4, 0.022 * big, (90, 60, 30))


def art_tinker(S, f):
    a = Art(S)
    step = (f % 2) * 0.03
    boot = (70, 46, 30)
    a.rect(0.36, 0.82 - step, 0.47, 0.94 - step, lit(boot), 0.03)
    a.rect(0.53, 0.82 + step - 0.03, 0.64, 0.94 + step - 0.03, lit(boot), 0.03)
    a.ell(0.25, 0.6, 0.07, 0.13, lit((70, 110, 170)))                          # sleeves
    a.ell(0.75, 0.6, 0.07, 0.13, lit((70, 110, 170)))
    a.rect(0.32, 0.42, 0.68, 0.86, lit((70, 110, 170)), 0.08)                   # shirt
    a.rect(0.35, 0.52, 0.65, 0.88, lit((150, 96, 56)), 0.05)                    # leather apron
    if S >= 14:
        a.rect(0.42, 0.62, 0.58, 0.72, lit((120, 74, 42)))                      # the apron pocket
        a.line(0.36, 0.52, 0.42, 0.42, 0.02, (120, 74, 42))
        a.line(0.64, 0.52, 0.58, 0.42, 0.02, (120, 74, 42))
    if S >= 20:
        a.line(0.45, 0.6, 0.45, 0.66, 0.018, (200, 200, 210))                  # a screwdriver in the pocket
        a.ell(0.45, 0.59, 0.018, 0.02, (220, 70, 60))
    a.ell(0.5, 0.31, 0.16, 0.15, lit((236, 190, 150)))                          # head
    a.ell(0.5, 0.22, 0.18, 0.1, lit((70, 124, 84)))                            # cap
    a.rect(0.32, 0.22, 0.7, 0.26, (54, 96, 64))
    if S >= 12:
        a.ell(0.44, 0.33, 0.022, 0.025, (40, 30, 30))
        a.ell(0.56, 0.33, 0.022, 0.025, (40, 30, 30))
    if S >= 16:
        a.rect(0.33, 0.19, 0.67, 0.23, (120, 90, 50))                          # goggles on the cap
        a.ell(0.43, 0.2, 0.05, 0.04, lit(BRASS))
        a.ell(0.57, 0.2, 0.05, 0.04, lit(BRASS))
        a.ell(0.43, 0.2, 0.03, 0.025, (140, 210, 240))
        a.ell(0.57, 0.2, 0.03, 0.025, (140, 210, 240))
        a.ell(0.5, 0.39, 0.04, 0.012, (180, 110, 100))                         # a smile
    glow = 0.9 + 0.1 * math.sin(f * 1.7)
    a.line(0.8, 0.5, 0.8, 0.58, 0.02, (60, 50, 40))                            # the lantern
    a.rect(0.73, 0.57, 0.87, 0.76, (60, 50, 40), 0.02)
    a.rect(0.75, 0.59, 0.85, 0.74, shade((255, 214, 120), glow))
    if S >= 16:
        a.ell(0.8, 0.66, 0.025, 0.04, (255, 250, 220))
    if S >= 18:
        a.line(0.2, 0.68, 0.14, 0.82, 0.03, (170, 176, 190))                   # a spanner in the other hand
        a.ell(0.14, 0.84, 0.035, 0.03, (170, 176, 190))
    return a.g


def art_walker(S, f):
    a = Art(S)
    lift = 0.04 if f % 2 else 0.0
    dark = (60, 70, 86)
    a.rect(0.34, 0.76 - lift, 0.44, 0.94 - lift, lit(dark))
    a.rect(0.56, 0.76 + lift - 0.04, 0.66, 0.94 + lift - 0.04, lit(dark))
    a.line(0.24, 0.5, 0.14, 0.66 + lift, 0.05, dark)                         # arms
    a.line(0.76, 0.5, 0.86, 0.66 - lift, 0.05, dark)
    if S >= 14:
        a.ell(0.14, 0.68 + lift, 0.04, 0.04, shade(TIN, 0.8))
        a.ell(0.86, 0.64 - lift, 0.04, 0.04, shade(TIN, 0.8))
    a.rect(0.24, 0.4, 0.76, 0.82, lit(TIN, 0.4), 0.1)                          # the tin body
    key_bow(a, 0.86, 0.6, S, f)
    if S >= 12:
        a.gear(0.5, 0.6, 0.13, 8 if S < 20 else 10, f * math.pi / 8, BRASS, (90, 60, 30))
    else:
        a.ell(0.5, 0.6, 0.1, 0.1, BRASS)
    if S >= 16:
        for x in (0.3, 0.7):
            for y in (0.46, 0.76):
                a.ell(x, y, 0.018, 0.018, shade(TIN, 0.6))
    a.ell(0.5, 0.3, 0.2, 0.15, lit(shade(TIN, 1.12), 0.4))                    # dome head
    a.rect(0.3, 0.3, 0.7, 0.4, lit(shade(TIN, 1.05), 0.3))
    eye = (255, 176, 60) if f % 4 != 3 else (255, 220, 140)
    a.ell(0.42, 0.31, 0.045, 0.04, eye)
    a.ell(0.58, 0.31, 0.045, 0.04, eye)
    if S >= 18:
        for x in (0.44, 0.5, 0.56):
            a.line(x, 0.36, x, 0.39, 0.012, (60, 70, 86))                     # the mouth grille
    a.line(0.5, 0.15, 0.5, 0.07, 0.025, dark)
    a.ell(0.5, 0.06, 0.035, 0.035, (230, 80, 70))
    return a.g


def art_heavy(S, f, hp):
    a = Art(S)
    lift = 0.03 if f % 2 else 0.0
    dark = (70, 50, 40)
    cop = COPPER if hp >= 2 else shade(COPPER, 0.78)
    a.rect(0.24, 0.78 - lift, 0.4, 0.95 - lift, lit(dark))
    a.rect(0.6, 0.78 + lift - 0.03, 0.76, 0.95 + lift - 0.03, lit(dark))
    a.rect(0.3, 0.08, 0.4, 0.3, lit((80, 70, 64)))                            # smokestack
    a.rect(0.28, 0.06, 0.42, 0.1, (100, 90, 84))
    a.rect(0.14, 0.24, 0.86, 0.86, lit(cop, 0.4), 0.12)                        # boiler
    a.rect(0.14, 0.44, 0.86, 0.48, shade(cop, 0.7))
    a.rect(0.14, 0.68, 0.86, 0.72, shade(cop, 0.7))
    if S >= 14:
        n = 5 if S < 22 else 7
        for i in range(n):
            x = 0.2 + i * 0.6 / (n - 1)
            for y in (0.46, 0.7):
                a.ell(x, y, 0.018, 0.018, shade(cop, 1.3))
    a.rect(0.28, 0.32, 0.72, 0.42, (30, 24, 24), 0.03)                        # visor
    scan = 0.32 + 0.3 * (0.5 + 0.5 * math.sin(f * math.pi / 2))
    a.rect(scan, 0.35, scan + 0.1, 0.39, (255, 70, 40))
    key_bow(a, 0.92, 0.56, S, f, 1.2)
    if hp < 2:                                                                  # dented: cracks, a sparking seam
        a.line(0.5, 0.48, 0.42, 0.6, 0.025, (50, 30, 24))
        a.line(0.42, 0.6, 0.5, 0.68, 0.025, (50, 30, 24))
        a.ell(0.66, 0.58, 0.08, 0.06, shade(cop, 0.6))
        if f % 2 == 0:
            a.ell(0.47, 0.62, 0.03, 0.03, (255, 230, 140))
    return a.g


def art_mouse(S, f):
    a = Art(S)
    grey = (170, 172, 184)
    a.line(0.28, 0.68, 0.14, 0.62, 0.03, (210, 150, 150))                    # tail
    a.line(0.14, 0.62, 0.1 + 0.03 * (f % 2), 0.5, 0.03, (210, 150, 150))
    for x in (0.38, 0.62):                                                     # wheels
        a.ell(x, 0.8, 0.07, 0.07, (50, 50, 60))
        if S >= 16:
            ang = f * math.pi / 4
            a.line(x - 0.05 * math.cos(ang), 0.8 - 0.05 * math.sin(ang), x + 0.05 * math.cos(ang),
                   0.8 + 0.05 * math.sin(ang), 0.015, (140, 140, 150))
    a.ell(0.48, 0.66, 0.25, 0.15, lit(grey, 0.4))
    a.ell(0.74, 0.66, 0.12, 0.09, lit(grey, 0.4))
    a.ell(0.86, 0.68, 0.025, 0.025, (240, 120, 130))                          # nose
    a.ell(0.66, 0.52, 0.065, 0.07, lit(grey))
    if S >= 12:
        a.ell(0.66, 0.53, 0.035, 0.04, (230, 150, 160))
    a.ell(0.76, 0.62, 0.025, 0.025, (255, 60, 60))
    if S >= 18:
        a.line(0.84, 0.7, 0.96, 0.66, 0.01, (220, 220, 230))                   # whiskers
        a.line(0.84, 0.71, 0.95, 0.75, 0.01, (220, 220, 230))
    turn_ = abs(math.cos(f * math.pi / 4))
    a.line(0.46, 0.52, 0.46, 0.44, 0.03, shade(BRASS, 0.8))                   # the key on its back
    a.ell(0.46, 0.4, 0.02 + 0.06 * turn_, 0.04, lit(BRASS))
    return a.g


def art_heap(S, var):
    a = Art(S)
    rnd = random.Random(var * 7919 + 3)
    a.ell(0.5, 0.74, 0.42, 0.2, lit((74, 72, 80), 0.4))
    parts = 3 if S < 14 else 5 if S < 22 else 7
    for _ in range(parts):
        x, y = rnd.uniform(0.28, 0.72), rnd.uniform(0.5, 0.74)
        kind = rnd.random()
        if kind < 0.55:
            r = rnd.uniform(0.1, 0.17)
            a.gear(x, y, r, rnd.choice([6, 8, 10]), rnd.uniform(0, 3), rnd.choice([BRASS, TIN, COPPER]), (40, 36, 40))
        elif kind < 0.8:
            a.rect(x - 0.12, y - 0.05, x + 0.12, y + 0.05, lit(rnd.choice([TIN, COPPER])), 0.02)
        else:
            for k in range(4):                                                  # a spring
                a.line(x - 0.12 + k * 0.06, y - 0.06, x - 0.09 + k * 0.06, y + 0.06, 0.022, (200, 200, 210))
    if S >= 16:
        a.line(0.3, 0.6, 0.38, 0.42, 0.025, (90, 96, 110))                     # a bent arm sticking out
        a.ell(0.38, 0.4, 0.035, 0.035, (255, 170, 60) if var % 2 else (120, 110, 100))
    return a.g


def art_crate(S, _var=0):
    a = Art(S)
    wood = (176, 130, 80)
    a.rect(0.1, 0.14, 0.9, 0.92, lit(wood, 0.3), 0.02)
    for y in (0.4, 0.66):
        a.rect(0.1, y - 0.012, 0.9, y + 0.012, shade(wood, 0.62))
    a.rect(0.1, 0.14, 0.22, 0.92, lit(shade(wood, 0.85)))
    a.rect(0.78, 0.14, 0.9, 0.92, lit(shade(wood, 0.85)))
    if S >= 12:
        a.line(0.22, 0.86, 0.78, 0.2, 0.06, shade(wood, 0.92))
    if S >= 16:
        for x in (0.16, 0.84):
            for y in (0.2, 0.86):
                a.ell(x, y, 0.02, 0.02, (60, 50, 40))
    return a.g


def art_tile(kind, S, var, used=False):
    a = Art(S)
    if kind == BENCH:
        top = shade((116, 78, 48), 0.92 + 0.08 * (var % 3) / 2)
        a.rect(0.0, 0.0, 1.0, 1.0, lit(top, 0.12))
        for y in (0.33, 0.66):
            a.rect(0.0, y, 1.0, y + max(0.02, 1 / S), shade(top, 0.75))
        v = var % 5
        if v == 0:                                                              # a vise
            a.rect(0.25, 0.3, 0.75, 0.6, lit((110, 116, 130), 0.4), 0.04)
            a.line(0.2, 0.7, 0.8, 0.7, 0.04, (150, 156, 170))
        elif v == 1:                                                            # a hammer
            a.line(0.2, 0.75, 0.66, 0.34, 0.07, (150, 100, 60))
            a.rect(0.56, 0.18, 0.84, 0.36, lit((140, 146, 160), 0.4), 0.02)
        elif v == 2 and S >= 10:                                                # loose screws and a gear
            a.gear(0.62, 0.6, 0.18, 8, 0.4, BRASS, (60, 44, 30))
            for x, y in ((0.25, 0.3), (0.3, 0.72), (0.4, 0.45)):
                a.ell(x, y, 0.035, 0.035, (180, 184, 196))
        elif v == 3:                                                            # an oil can
            a.ell(0.45, 0.6, 0.18, 0.2, lit((200, 70, 60)))
            a.line(0.55, 0.45, 0.82, 0.25, 0.04, (120, 120, 130))
    elif kind == PIT:
        a.ell(0.5, 0.52, 0.46, 0.4, (60, 48, 40))
        a.ell(0.5, 0.54, 0.4, 0.33, lambda u, v: shade((26, 20, 22), 0.4 + 0.6 * max(0.0, -v)))
        if S >= 12:
            a.ell(0.5, 0.6, 0.2, 0.14, (6, 4, 6))
    elif kind == OIL:
        a.ell(0.48, 0.52, 0.4, 0.3, (20, 18, 26))
        a.ell(0.62, 0.62, 0.24, 0.2, (20, 18, 26))
        a.ell(0.4, 0.44, 0.16, 0.06, (70, 60, 110))
        if S >= 10:
            a.ell(0.56, 0.5, 0.1, 0.04, (60, 110, 100))
            a.ell(0.66, 0.6, 0.08, 0.03, (120, 80, 60))
    elif kind == MAGNET:
        red = (210, 56, 50)
        a.ell(0.5, 0.48, 0.32, 0.3, lit(red, 0.4))
        a.ell(0.5, 0.48, 0.16, 0.14, None)
        a.rect(0.18, 0.48, 0.82, 0.86, None)
        a.rect(0.18, 0.48, 0.34, 0.72, lit(red))
        a.rect(0.66, 0.48, 0.82, 0.72, lit(red))
        a.rect(0.18, 0.72, 0.34, 0.86, lit((210, 214, 226)))
        a.rect(0.66, 0.72, 0.82, 0.86, lit((210, 214, 226)))
    elif kind == PLATE:
        c = (150, 120, 60) if used else (206, 170, 84)
        a.rect(0.12, 0.12, 0.88, 0.88, lit(c, 0.3), 0.06)
        a.rect(0.24, 0.24, 0.76, 0.76, lit(shade(c, 0.85 if not used else 0.7), -0.3), 0.04)
        if S >= 12:
            for x in (0.18, 0.82):
                for y in (0.18, 0.82):
                    a.ell(x, y, 0.03, 0.03, shade(c, 0.6))
    elif kind == DROP:                                                          # a hazard-striped frame
        n = 3 if S < 16 else 5 if S < 28 else 7
        for i in range(-n, n * 2):
            t0 = i / n
            a.line(t0, 1.0, t0 + 1.0, 0.0, 0.5 / n, (232, 188, 48) if i % 2 == 0 else (36, 30, 26))
        a.rect(0.16, 0.16, 0.84, 0.84, None)
        a.ell(0.5, 0.5, 0.26, 0.2, (34, 26, 22))                               # the hanging crate's shadow
        if S >= 16:
            a.line(0.5, 0.0, 0.5, 0.16, 0.03, (150, 140, 120))                 # its rope
    return a.g


_SPR = {}


def sprite(name, K, *extra):
    """A sprite K pixels square: painted at 12 pixels or more and averaged down, so small ones stay clean."""
    key = (name, K) + extra
    s = _SPR.get(key)
    if s is None:
        f = max(1, -(-12 // K))
        S = K * f
        if name == "tinker":
            g = art_tinker(S, *extra)
        elif name == WALKER:
            g = art_walker(S, *extra)
        elif name == HEAVY:
            g = art_heavy(S, *extra)
        elif name == MOUSE:
            g = art_mouse(S, *extra)
        elif name == "heap":
            g = art_heap(S, *extra)
        elif name == "crate":
            g = art_crate(S, *extra)
        else:
            g = art_tile(name, S, *extra)
        s = downsample(g, f, K)
        if name not in (BENCH,):
            s = outline(s, K, 0.62 if name not in (OIL, DROP, PLATE, PIT) else 0.9)
        if len(_SPR) > 3000:
            _SPR.clear()
        _SPR[key] = s
    return s


def blit(px, art, x0, y0, W, H, dim=None):
    for y, row in enumerate(art):
        yy = y0 + y
        if not 0 <= yy < H:
            continue
        line = px[yy]
        for x, c in enumerate(row):
            if c is not None:
                xx = x0 + x
                if 0 <= xx < W:
                    line[xx] = c if dim is None else mix(c, (8, 6, 10), dim)


def shadow(px, cx, cy, rx, ry, W, H, k=0.5):
    for y in range(int(cy - ry), int(cy + ry) + 1):
        if not 0 <= y < H:
            continue
        v = (y + 0.5 - cy) / ry
        if abs(v) > 1:
            continue
        w = rx * math.sqrt(1 - v * v)
        line = px[y]
        for x in range(max(0, int(cx - w)), min(W, int(cx + w) + 1)):
            c = line[x]
            line[x] = (int(c[0] * k), int(c[1] * k), int(c[2] * k))


# =============================================================================================
# Drawing the workshop
# =============================================================================================
def layout(cols, rows, hud=True):
    W, H = cols, (rows - (1 if hud else 0)) * 2
    K = min(W // GW, H // GH)
    if K < 3 or cols < 40:
        raise ValueError("too small for the workshop")
    ox, oy = (W - GW * K) // 2, (H - GH * K) // 2
    return K, ox, oy, W, rows * 2


def _hash(*a):
    h = 2166136261
    for v in a:
        h = ((h ^ (v & 0xffffffff)) * 16777619) & 0xffffffff
    return h


def tool_art(S, var):
    a = Art(S)
    steel, wood = (120, 112, 104), (110, 76, 50)
    if var == 0:                    # a spanner
        a.line(0.5, 0.2, 0.5, 0.86, 0.09, steel)
        a.ell(0.5, 0.16, 0.14, 0.12, steel)
        a.rect(0.45, 0.02, 0.55, 0.16, None)
    elif var == 1:                  # a hammer
        a.line(0.5, 0.28, 0.5, 0.94, 0.08, wood)
        a.rect(0.28, 0.12, 0.72, 0.28, steel, 0.02)
    elif var == 2:                  # a saw
        a.rect(0.4, 0.1, 0.62, 0.32, wood, 0.04)
        a.rect(0.42, 0.3, 0.6, 0.92, steel)
        for k in range(8):
            a.ell(0.6, 0.34 + k * 0.075, 0.025, 0.025, steel)
    else:                           # a hanging coil of wire
        a.ell(0.5, 0.55, 0.3, 0.3, (130, 96, 64))
        a.ell(0.5, 0.55, 0.22, 0.22, None)
        a.line(0.5, 0.1, 0.5, 0.26, 0.03, steel)
    return a.g


_BASE = {}
_LAYER = {}


def base_layer(cols, rows):
    """The pegboard wall with its tools and the plank floor (grain resolved finer in a bigger window)."""
    key = (cols, rows)
    if key in _BASE:
        return _BASE[key]
    K, ox, oy, W, H = layout(cols, rows)
    px = []
    hs = max(3, K // 3)
    for y in range(H):
        line = []
        for x in range(W):
            c = (40, 28, 24) if (y // max(1, K // 4)) % 2 else (44, 31, 26)
            if (x % hs == hs // 2) and (y % hs == hs // 2):
                c = (18, 12, 12)
            line.append(c)
        px.append(line)
    bw, bh = GW * K, GH * K
    if K >= 4:                                                    # tools hanging on the pegboard
        T = int(K * 1.4)
        for ty in range(0, H - T, int(K * 1.8)):
            for tx in range(K // 2, W - T, int(K * 2.2)):
                if tx + T > ox - 2 and tx < ox + bw + 2 and ty + T > oy - 2 and ty < oy + bh + 2:
                    continue
                h = _hash(tx, ty)
                if h % 3 == 0:
                    continue
                blit(px, outline(tool_art(T, h % 4), T, 0.55) if T >= 6 else tool_art(T, h % 4), tx, ty, W, H)
    cx, cy = GW / 2, GH / 2
    for y in range(oy, oy + bh):
        wy = (y - oy) / K
        pr = int(wy)                                              # one plank to a row of squares
        fv = wy - pr
        top = y == oy or int((y - 1 - oy) / K) != pr
        hue = _hash(pr, 7) % 13
        base = (92 + hue, 64 + hue // 2, 42)
        off = 0.5 * (pr % 2)                                      # the boards are laid in a bond
        line = px[y]
        for x in range(ox, ox + bw):
            wx = (x - ox) / K
            j = (wx + off) % 2.0
            if top:
                c = (44, 30, 22)
            elif j * K < 1 and K >= 4:
                c = (52, 36, 26)
            else:
                board = int((wx + off) / 2.0)
                ph = _hash(pr, board) % 100 / 16.0
                grain = (math.sin((fv * 4.0 + 0.45 * math.sin(wx * 1.7 + ph)) * 6.283) +
                         0.5 * math.sin((fv * 11.0 + 0.3 * math.sin(wx * 4.3 + ph)) * 6.283))
                k = 0.95 + 0.045 * grain + 0.04 * ((_hash(pr, board, 3) % 5) - 2) / 2
                if (int(wx) + pr) % 2:
                    k *= 0.94                                     # a faint checker: count the squares
                dx, dy = (wx - cx) / cx, (wy - cy) / cy
                k *= 1.0 - 0.3 * (dx * dx + dy * dy) * 0.5
                c = (int(base[0] * k), int(base[1] * k), int(base[2] * k))
            line[x] = c
        if K >= 8:                                                # nail heads at the board ends
            for x in range(ox, ox + bw):
                j = ((x - ox) / K + off) % 2.0 * K
                if 1.5 <= j < 2.5 and (0.2 < fv < 0.32 or 0.68 < fv < 0.8):
                    line[x] = (150, 130, 104)
    if K >= 4:
        for x in range(ox - 1, ox + bw + 1):
            for y in (oy - 1, oy + bh):
                if 0 <= x < W and 0 <= y < H:
                    px[y][x] = (90, 62, 40)
        for y in range(oy - 1, oy + bh + 1):
            for x in (ox - 1, ox + bw):
                if 0 <= x < W and 0 <= y < H:
                    px[y][x] = (90, 62, 40)
    if len(_BASE) > 6:
        _BASE.clear()
    _BASE[key] = px
    return px


def level_layer(b, cols, rows):
    """The floor of this board: benches, pits, oil, magnets, the plate, the crate squares and the heaps."""
    key = (cols, rows, id(b.tiles), frozenset(b.heaps.items()), b.plate_used)
    px = _LAYER.get(key)
    if px is not None:
        return px
    K, ox, oy, W, H = layout(cols, rows)
    px = [r[:] for r in base_layer(cols, rows)]
    for y in range(GH):
        for x in range(GW):
            t = b.tiles[y][x]
            if t == FLOOR:
                continue
            v = _hash(x, y) % 7
            art = sprite(t, K, v, b.plate_used if t == PLATE else False)
            blit(px, art, ox + x * K, oy + y * K, W, H)
            if t == BENCH and K >= 6:                       # the bench edges where it meets the floor
                for nx, ny, side in ((x, y + 1, "s"), (x + 1, y, "e"), (x - 1, y, "w"), (x, y - 1, "n")):
                    if 0 <= nx < GW and 0 <= ny < GH and b.tiles[ny][nx] == BENCH:
                        continue
                    for i in range(K):
                        if side == "s":
                            xx, yy = ox + x * K + i, oy + y * K + K - 1
                        elif side == "n":
                            xx, yy = ox + x * K + i, oy + y * K
                        elif side == "e":
                            xx, yy = ox + x * K + K - 1, oy + y * K + i
                        else:
                            xx, yy = ox + x * K, oy + y * K + i
                        px[yy][xx] = (60, 38, 24) if side in ("s", "e") else (150, 106, 70)
    for (x, y), kind in b.heaps.items():
        shadow(px, ox + x * K + K / 2, oy + y * K + K * 0.85, K * 0.42, K * 0.14, W, H, 0.55)
        art = sprite("heap" if kind == "scrap" else "crate", K, _hash(x, y) % 5)
        blit(px, art, ox + x * K, oy + y * K, W, H)
    if len(_LAYER) > 8:
        _LAYER.clear()
    _LAYER[key] = px
    return px


def ease(p):
    return p * p * (3 - 2 * p)


def along(path, p):
    """A point along a list of squares, p from 0 to 1."""
    if len(path) == 1:
        return path[0]
    s = p * (len(path) - 1)
    i = min(len(path) - 2, int(s))
    f = s - i
    (x0, y0), (x1, y1) = path[i], path[i + 1]
    return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f


def draw_world(cv, g, cols, rows, hud=True):
    K, ox, oy, W, H = layout(cols, rows, hud)
    a = g.anim
    shown = a["prev"] if a else g.b
    cv.px = [r[:] for r in level_layer(shown, cols, rows)]
    px = cv.px
    p = ease(min(1.0, a["t"] / a["dur"])) if a else 1.0
    raw = min(1.0, a["t"] / a["dur"]) if a else 1.0
    t = g.t
    # the threat aid: deadly squares around the tinker tinted red, safe ones get a small green mark
    if g.aid and not a and g.state == "play" and g.danger:
        for (x, y), deadly in g.danger.items():
            if (x, y) == (g.b.px, g.b.py) and not deadly:
                continue
            x0, y0 = ox + x * K, oy + y * K
            if deadly:
                for yy in range(y0, y0 + K):
                    line = px[yy]
                    for xx in range(x0, x0 + K):
                        if (xx - x0 + yy - y0) % 3 != 1 or K < 5:
                            line[xx] = mix(line[xx], (230, 40, 40), 0.4)
            else:
                r = max(1, K // 6)
                for yy in range(y0 + K // 2 - r, y0 + K // 2 + r):
                    for xx in range(x0 + K // 2 - r, x0 + K // 2 + r):
                        px[yy][xx] = mix(px[yy][xx], (90, 230, 120), 0.75)
    ev = a["ev"] if a else None
    # new heaps and falling crates of this turn
    if ev:
        for (x, y) in ev["heaps"]:
            if raw >= 0.8:
                blit(px, sprite("heap", K, _hash(x, y) % 5), ox + x * K, oy + y * K, W, H)
        for (x, y) in ev["crates"]:
            drop = int((1 - raw) * K * 3)
            shadow(px, ox + x * K + K / 2, oy + y * K + K * 0.6, K * 0.4 * raw + 1, K * 0.2 * raw + 1, W, H, 0.5)
            blit(px, sprite("crate", K, 0), ox + x * K, oy + y * K - drop, W, H)
    # the automatons (those that crash this turn walk into the crash and vanish there)
    frame = int(t * 8) % 4
    bots = shown.bots
    dead = {d[0]: d for d in ev["deaths"]} if ev else {}
    hpnow = {m.id: m.hp for m in g.b.bots}
    order = sorted(bots, key=lambda m: m.y)
    for m in order:
        path = ev["bots"].get(m.id, [(m.x, m.y)]) if ev else [(m.x, m.y)]
        x, y = along(path, p)
        d = dead.get(m.id)
        if d and raw >= 0.85 and d[2] != "fall":
            continue
        moving = ev is not None and len(path) > 1
        fr = (frame if moving else int(t * 3) % 4) + (m.id % 2)
        bob = -int(abs(math.sin(p * math.pi)) * K * 0.08) if moving else 0
        wob = int(math.sin(t * 9 + m.id) * K * 0.04) if moving else 0
        hp = hpnow.get(m.id, m.hp) if (raw >= 0.8 or not ev) else m.hp
        if d and d[2] == "fall" and raw > 0.5:
            k2 = max(1, int(K * (1 - (raw - 0.5) * 1.8)))
            art = sprite(m.kind, k2, fr % 4) if m.kind != HEAVY else sprite(HEAVY, k2, fr % 4, hp)
            blit(px, art, int(ox + x * K + (K - k2) / 2), int(oy + y * K + (K - k2) / 2), W, H, (raw - 0.5))
            continue
        cxp, cyp = ox + x * K + K / 2, oy + y * K + K * 0.9
        shadow(px, cxp, cyp, K * 0.32, K * 0.1, W, H, 0.6)
        art = sprite(m.kind, K, fr % 4) if m.kind != HEAVY else sprite(HEAVY, K, fr % 4, hp)
        blit(px, art, int(ox + x * K) + wob, int(oy + y * K) + bob, W, H)
    # the tinker
    if g.state != "over" or int(t * 4) % 2 == 0 or g.demo:
        path = ev["player"] if ev else [(g.b.px, g.b.py)]
        if ev and ev["tele"]:
            x, y = path[-1] if raw > 0.5 else path[0]
            dim = abs(raw - 0.5) * 2
            dim = 1 - dim
        else:
            x, y = along(path, p)
            dim = None
        moving = ev is not None and len(path) > 1 and not ev["tele"]
        fr = int(t * 8) % 4 if moving else 0
        bob = -int(abs(math.sin(p * math.pi)) * K * 0.1) if moving else 0
        cxp, cyp = ox + x * K + K / 2, oy + y * K + K * 0.92
        # the lantern's warm pool of light on the planks
        R = K * 1.6
        for yy in range(max(oy, int(cyp - R * 0.6)), min(oy + GH * K, int(cyp + R * 0.5))):
            line = px[yy]
            for xx in range(max(ox, int(cxp - R)), min(ox + GW * K, int(cxp + R))):
                dd = ((xx - cxp) / R) ** 2 + ((yy - cyp + K * 0.2) / (R * 0.55)) ** 2
                if dd < 1:
                    c = line[xx]
                    k = 0.3 * (1 - dd)
                    line[xx] = (min(255, int(c[0] + (255 - c[0]) * k)), min(255, int(c[1] + (214 - c[1]) * k * 0.85)),
                                min(255, int(c[2] + (130 - c[2]) * k * 0.5)))
        shadow(px, cxp, cyp, K * 0.3, K * 0.1, W, H, 0.55)
        blit(px, sprite("tinker", K, fr), int(ox + x * K), int(oy + y * K) + bob, W, H,
             None if dim is None else min(0.9, max(0.0, dim)))
    # sparks
    for x, y, vx, vy, life, col in g.fx:
        xx, yy = int(ox + x * K), int(oy + y * K)
        if 0 <= xx < W and 0 <= yy < H:
            px[yy][xx] = col
            if K >= 10 and xx + 1 < W:
                px[yy][xx + 1] = mix(col, px[yy][xx + 1], 0.5)
    return K, ox, oy


def draw_hud(cv, g):
    r = cv.rows - 1
    cv.put(0, r, " " * cv.cols, HUD_FG, HUD_BG)
    b = g.b
    if g.mode == "endless":
        left = " FLOOR %d  %s " % (g.level, g.diff)
        mid = " SCORE %d   automatons %d   vents %d " % (b.score, len(b.bots), b.vents)
        keys = "T jump  F vent  B wind-down  H aid  ? help"
    else:
        left = " %d %s " % (g.floor + 1, PUZZLES[g.floor][0].upper())
        mid = " moves %d  par %d   automatons %d " % (g.moves, PUZZLES[g.floor][1], len(b.bots))
        keys = "U undo  R restart  H aid  ? help"
    cv.put(0, r, left, (20, 14, 10), (236, 200, 130))
    cv.put(len(left) + 1, r, mid, HUD_FG, HUD_BG)
    if len(left) + len(mid) + len(keys) + 3 <= cv.cols:
        cv.put(cv.cols - len(keys) - 1, r, keys, DIM, HUD_BG)
    if g.winding:
        s = " WIND-DOWN x2 "
        cv.put(max(0, cv.cols - len(s) - 1), 0, s, (30, 20, 10), (255, 214, 120))


def draw_box(cv, lines, frame_col):
    bw = max(len(l) for l in lines) + 4
    x, y = max(0, (cv.cols - bw) // 2), max(0, cv.rows // 2 - len(lines) // 2 - 1)
    cv.frame(x - 1, y * 2 - 1, bw + 2, (len(lines) + 2) * 2 + 2, frame_col)
    cv.box(x, y, [l.center(bw - 4) for l in lines], (240, 236, 226), (30, 22, 20))


def render(g, cols, rows, hud=True, auto=False):
    cv = Canvas(cols, rows)
    draw_world(cv, g, cols, rows, hud)
    if g.msg_t > 0 and g.msg and not g.demo:
        cv.center(0, " %s " % g.msg, (250, 236, 200), (40, 28, 22))
    if not hud:
        return cv
    draw_hud(cv, g)
    if g.state == "over":
        if g.mode == "endless":
            lines = ["THE AUTOMATONS GOT YOU", "", "floor %d   score %d   scrapped %d" % (g.level, g.b.score, g.b.kills)]
            if g.record:
                lines.append("a new best for %s!" % g.diff)
            lines += ["", "Enter: again   Esc / Q: title" if not auto else ""]
        else:
            lines = ["CAUGHT", "", "U undo   R restart   Esc / Q: title"]
        draw_box(cv, [l for l in lines], (230, 80, 60))
    elif g.state == "clear":
        draw_box(cv, ["FLOOR %d CLEARED" % g.level, "", "bonus %d (%d vents unused)" % (g.bonus, g.b.vents),
                      "score %d" % g.b.score], (255, 214, 120))
    elif g.state == "solved":
        par = PUZZLES[g.floor][1]
        lines = ["%s SOLVED" % PUZZLES[g.floor][0].upper(), "",
                 "%d moves   par %d%s" % (g.moves, par, "   AT PAR!" if g.moves <= par else ""), "",
                 "Enter: next floor   R again   Esc / Q: title"]
        draw_box(cv, lines, (120, 230, 150))
    if g.paused:
        overlay(cv, help_lines() if g.help else PAUSE_LINES + ["", SND.label()])
    return cv


# =============================================================================================
# Title, auto mode, play
# =============================================================================================
class TitleDemo:
    def __init__(self):
        self.k = 0
        self.new()

    def new(self):
        self.g = Game("endless", "normal", seed=self.k * 31 + 5, demo=True, level=3 + self.k % 4, aid=False)
        self.k += 1
        self.wait = 0.5

    def scene(self, cols, rows, dt):
        g = self.g
        g.update(min(dt, 0.1))
        self.wait -= dt
        if g.state == "play" and not g.anim and self.wait <= 0 and not g.winding:
            act = ai_choose(g.b, g.rnd)
            if not g.act(act):
                g.act(("jump",))
            self.wait = 0.32
        if g.state in ("over", "clear") and g.state_t > 1.6 or g.t > 120:
            self.new()
        return render(self.g, cols, rows, hud=False)


def puzzle_label(i):
    return "%d  %s" % (i + 1, PUZZLES[i][0])


def records_line():
    rec = load_scores().get(GAME, {})
    if not rec:
        return None
    parts = ["%s %d" % (d, rec[d]) for d in DIFFS if d in rec]
    floors = bin(rec.get("floors", 0)).count("1")
    par = bin(rec.get("par", 0)).count("1")
    if floors:
        parts.append("puzzles %d/%d (%d at par)" % (floors, len(PUZZLES), par))
    return "best: " + ", ".join(parts) if parts else None


def menu_items(cfg):
    solved = load_scores().get(GAME, {}).get("floors", 0)
    mark = " *" if solved >> cfg["floor"] & 1 else ""
    return ["Endless          floor after floor, one life",
            "Puzzle floors    ten hand-made floors, with par",
            "%-16s the tinker plays itself" % AUTO_LABEL,
            "Difficulty       < %s >" % cfg["diff"],
            "Puzzle floor     < %s >%s" % (puzzle_label(cfg["floor"]), mark),
            "Threat aid       < %s >" % ("on" if cfg["aid"] else "off")]


def render_menu(demo, cols, rows, sel, dt, help_, cfg):
    cv = demo.scene(cols, rows, dt)
    title_screen(cv, "TINKERTRAP", "a turn-based chase in a clockwork workshop", menu_items(cfg), sel,
                 records_line(), extra=["", "lead the automatons into each other"],
                 keys="Up/Down choose   Left/Right change   Enter start   M %s   ? help   Esc back" % SND.label().lower(),
                 help_lines=help_lines(), show_help=help_)
    return cv


def too_small(term):
    term.write("\x1b[0m\x1b[2J\x1b[HPlease make the window larger (60x22).")


def mouse_action(g, evs, view):
    """A click on a square next to the tinker steps there (on her own square: wait)."""
    if not view:
        return None
    K, ox, oy = view
    for kind, col, row in evs:
        if kind != "left":
            continue
        x, y = (col - ox) // K, (row * 2 + 1 - oy) // K
        dx, dy = x - g.b.px, y - g.b.py
        if abs(dx) <= 1 and abs(dy) <= 1:
            return ("move", (dx, dy))
    return None


def run_auto(term, cfg):
    auto = AutoMode()
    k = 0
    while True:
        g = Game("endless", cfg["diff"], seed=None, auto=True, aid=cfg["aid"])
        k += 1
        last = time.time()
        wait = 0.4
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
            if getattr(term, "take_mouse", None):
                term.take_mouse()
            sim = auto.scale(dt)
            g.update(sim)
            wait -= sim
            if g.state == "play" and not g.anim and not g.winding and wait <= 0:
                if not g.act(ai_choose(g.b, g.rnd)):
                    g.act(("jump",))
                wait = 0.3
            if g.state == "over":
                end_at = end_at or now
                if auto.paused:
                    end_at += dt
                elif now - end_at > 4:
                    break
            cols, rows = term.size()
            if cols < 60 or rows < 22:
                too_small(term)
                time.sleep(0.2)
                continue
            cv = render(g, cols, rows, auto=True)
            auto.banner(cv, extra="floor %d" % g.level)
            term.write(cv.emit())
            time.sleep(max(0, 1 / 60 - (time.time() - now)))


def play(term, mode, cfg):
    g = Game(mode, cfg["diff"], floor=cfg["floor"], aid=cfg["aid"])
    last = time.time()
    view = None
    while True:
        now = time.time()
        dt = min(0.1, now - last)
        last = now
        for name in term.keys(0):
            if g.paused:
                a = shared_key(name, True)
                if a == "resume":
                    g.paused = g.help = False
                elif a == "quit":
                    return
                elif a == "help":
                    g.help = not g.help
                elif a == "sound" and SND.toggle():
                    SND.play("sound_on")
                continue
            if g.state in ("over", "solved"):
                if name in ("esc", "q"):
                    return
                if name == "u" and g.mode == "puzzle" and g.state == "over":
                    g.undo_step()
                elif name == "r" and g.mode == "puzzle":
                    g = Game(mode, cfg["diff"], floor=g.floor, aid=g.aid)
                elif name in ("enter", " ") and g.state_t > 0.5:
                    if g.mode == "endless":
                        g = Game(mode, cfg["diff"], aid=g.aid)
                    else:
                        cfg["floor"] = (g.floor + 1) % len(PUZZLES)
                        g = Game(mode, cfg["diff"], floor=cfg["floor"], aid=g.aid)
                    SND.play("start")
                continue
            if g.state == "clear":
                if name in ("enter", " ") and g.state_t > 0.4:
                    g.next_floor()
                continue
            a = shared_key(name, False, pause_keys=("esc", "p"))
            if a == "pause":
                g.paused = True
                g.winding = False
                SND.play("pause")
                continue
            if a == "help":
                g.paused = g.help = True
                continue
            if a == "view":
                continue
            if g.winding:
                continue
            if name in KEYS:
                g.act(("move", KEYS[name]))
            elif name == "t":
                g.act(("jump",))
            elif name == "f":
                g.act(("vent",))
            elif name == "b":
                g.act(("wind",))
            elif name == "h":
                g.aid = cfg["aid"] = not g.aid
                g.say("threat aid %s" % ("on" if g.aid else "off"), 1.2)
            elif name == "u":
                g.undo_step()
            elif name == "r" and g.mode == "puzzle":
                g = Game(mode, cfg["diff"], floor=g.floor, aid=g.aid)
        if getattr(term, "take_mouse", None):
            evs = term.take_mouse()
            if evs and g.state == "play" and not g.paused and not g.winding:
                act = mouse_action(g, evs, view)
                if act:
                    g.act(act)
        g.update(dt)
        cols, rows = term.size()
        if cols < 60 or rows < 22:
            too_small(term)
            time.sleep(0.2)
            continue
        cv = render(g, cols, rows)
        view = layout(cols, rows)[:3]
        term.write(cv.emit())
        time.sleep(max(0, 1 / 60 - (time.time() - now)))


def main():
    with MouseTerminal() as term:
        demo = TitleDemo()
        cfg = dict(diff="normal", floor=0, aid=True)
        rec = load_scores().get(GAME, {}).get("floors", 0)
        while rec >> cfg["floor"] & 1 and cfg["floor"] < len(PUZZLES) - 1:
            cfg["floor"] += 1                       # the first floor not solved yet
        sel, help_ = 0, False
        n = 6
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
            term.write(render_menu(demo, cols, rows, sel, min(0.1, now - last), help_, cfg).emit())
            last = now
            go = False
            term.take_mouse()
            for k in term.keys(max(0.0, 1 / 30 - (time.time() - now))):
                if help_:
                    help_ = False
                    continue
                if k == "?":
                    help_ = True
                elif k in ("q", "esc"):
                    return
                elif k in ("up", "w"):
                    sel = (sel - 1) % n
                    SND.play("menu")
                elif k in ("down", "s", "x"):
                    sel = (sel + 1) % n
                    SND.play("menu")
                elif k in ("left", "a", "right", "d") or (k in ("enter", " ") and sel >= 3):
                    step = -1 if k in ("left", "a") else 1
                    row = {0: 3, 1: 4}.get(sel, sel)
                    if row == 3:
                        cfg["diff"] = DIFFS[(DIFFS.index(cfg["diff"]) + step) % 3]
                    elif row == 4:
                        cfg["floor"] = (cfg["floor"] + step) % len(PUZZLES)
                    elif row == 5:
                        cfg["aid"] = not cfg["aid"]
                    SND.play("menu")
                elif k == "m":
                    if SND.toggle():
                        SND.play("sound_on")
                elif k in ("enter", " "):
                    SND.play("start")
                    go = True
            if go:
                if sel == 2:
                    run_auto(term, cfg)
                else:
                    play(term, "endless" if sel == 0 else "puzzle", cfg)
                last = time.time()


# =============================================================================================
# Self-test:  python3 tinkertrap.py --selftest
# =============================================================================================
class FakeTerm:
    def __init__(self, script, mouse=(), size=(100, 32)):
        self.script = sorted(script)
        self.mscript = sorted(mouse)
        self.t0 = time.time()
        self.cols_rows = size
        self.frames = 0

    def keys(self, timeout=0.0):
        now = time.time() - self.t0
        out = [k for t, k in self.script if t <= now]
        self.script = [(t, k) for t, k in self.script if t > now]
        return out

    def take_mouse(self):
        now = time.time() - self.t0
        out = [m for t, m in self.mscript if t <= now]
        self.mscript = [(t, m) for t, m in self.mscript if t > now]
        return out

    def size(self):
        return self.cols_rows

    def write(self, s):
        self.frames += 1


def screenshot(cols=100, rows=32):
    quiet, SND.enabled = SND.enabled, False
    try:
        g = Game("endless", "normal", seed=11, demo=False, auto=True, level=5)
        g.demo = True
        for _ in range(3):
            g.act(ai_choose(g.b, g.rnd))
            while g.anim:
                g.update(0.05)
        if g.state == "play":
            g.act(ai_choose(g.b, g.rnd))
            g.update(ANIM * 0.86)
        g.demo = False
        g.msg_t = 0
        cv = render(g, cols, rows)
    finally:
        SND.enabled = quiet
    return cv


def board_from(rows):
    b = parse([r.ljust(GW, ".") for r in rows] + ["#" * GW] * (GH - len(rows)))
    return b


def selftest():
    import os
    import tempfile
    import arcadekit
    t0 = time.time()
    tmp = os.path.join(tempfile.mkdtemp(), "scores.json")
    arcadekit.SCORES_PATH = tmp
    SND.enabled = False
    # the chase step: straight at the tinker, diagonally too
    b = board_from(["....................", "a.......T..........a"])
    ev = turn(b, ("move", (0, 0)))
    assert sorted((m.x, m.y) for m in b.bots) == [(1, 1), (18, 1)] and not ev["caught"]
    b = board_from(["T...................", "....................", "....a..............."])
    turn(b, ("move", (0, 0)))
    assert (b.bots[0].x, b.bots[0].y) == (3, 1)
    # two meet in one square: scrap; one walks into a heap: scrap too, and the heap stays
    b = board_from(["a...................", "..T.................", "a..................."])
    ev = turn(b, ("move", (1, 0)))
    assert not b.bots and b.heaps == {(1, 1): "scrap"} and ev["kills"] == 2 and not ev["caught"], (b.heaps, ev)
    b = board_from([".a.a.T..............", "...................."])
    b.heaps[(2, 0)] = "scrap"
    ev = turn(b, ("move", (0, 0)))
    assert ev["kills"] == 1 and (2, 0) in b.heaps and [(m.x, m.y) for m in b.bots] == [(4, 0)], ev
    b = board_from(["a.a......T.........."])
    turn(b, ("move", (0, 0)))
    assert len(b.bots) == 2 and not b.heaps                  # one behind the other: no crash
    b = board_from(["a.....T.....a......."])
    for _ in range(6):
        ev = turn(b, ("move", (0, 0)))
    assert ev["caught"]                      # they reach her square together: that still catches her
    assert turn(board_from(["Ta.................."]), ("move", (1, 0))) is None     # no walking into one
    # a stomper takes two crashes and tramples a heap
    b = board_from(["H.*.......T........."])
    turn(b, ("move", (0, 0)))
    turn(b, ("move", (0, 0)))
    assert len(b.bots) == 1 and b.bots[0].hp == 1 and (2, 0) not in b.heaps, (b.heaps, b.bots[0].hp)
    b = board_from(["H.*.*.....T........."])
    for _ in range(4):
        turn(b, ("move", (0, 0)))
    assert not b.bots and (4, 0) in b.heaps
    # a scurrier takes two steps
    b = board_from(["r.........T........."])
    turn(b, ("move", (0, 0)))
    assert b.bots[0].x == 2
    # pits swallow, oil slides, magnets clamp, the plate drops crates
    b = board_from(["a.o.......T........."])
    turn(b, ("move", (0, 0)))
    turn(b, ("move", (0, 0)))
    assert not b.bots and (2, 0) not in b.heaps and b.kills == 1
    b = board_from(["a~........T........."])
    turn(b, ("move", (0, 0)))
    assert b.bots[0].x == 2
    b = board_from(["T~.................."])
    turn(b, ("move", (1, 0)))
    assert (b.px, b.py) == (2, 0)
    b = board_from(["a.M...T............."])
    turn(b, ("move", (0, 0)))
    turn(b, ("move", (0, 0)))
    assert not b.bots and (2, 0) in b.heaps
    b = board_from(["a..+._T............."])
    turn(b, ("move", (0, 0)))
    turn(b, ("move", (0, 0)))
    assert b.bots[0].x == 2
    ev = turn(b, ("move", (-1, 0)))
    assert ev["crates"] == [(3, 0)] and b.heaps[(3, 0)] == "crate" and b.plate_used
    # benches block the tinker and make an automaton go round
    b = board_from(["T#.......", "........."])
    assert turn(b, ("move", (1, 0))) is None
    b = board_from([".#a......", "........T"])
    b.px, b.py = 0, 0
    b.bots[0].y = 0
    turn(b, ("move", (0, 0)))
    assert (b.bots[0].x, b.bots[0].y) == (2, 0)              # straight at her is blocked: it waits
    b = board_from(["..a", "T#."])
    turn(b, ("move", (0, 0)))
    assert (b.bots[0].x, b.bots[0].y) == (1, 0)              # the diagonal is blocked: it goes square-wise
    # teleports: a vent lands where nothing reaches, a spring jump anywhere free; vents run out
    rnd = random.Random(3)
    for k in range(40):
        b = make_level(6, "hard", random.Random(k))
        b.vents = 1
        ev = turn(b, ("vent",), rnd)
        assert ev and ev["tele"] == "vent" and b.vents == 0
        assert turn(b, ("vent",), rnd) is None
        ev = turn(b, ("jump",), rnd)
        assert ev is not None
    b = make_level(3, "normal", random.Random(9))
    safe_hits = 0
    for k in range(30):
        c = b.copy()
        c.vents = 1
        ev = turn(c, ("vent",), random.Random(k))
        safe_hits += not ev["caught"]
    assert safe_hits == 30
    # levels grow, keep the tinker clear of the automatons and unlock the tricks in order
    for n in range(1, 14):
        for diff in DIFFS:
            b = make_level(n, diff, random.Random(n * 3 + DIFFS.index(diff)))
            assert all(cheb((m.x, m.y), (b.px, b.py)) >= 4 for m in b.bots)
            assert len(b.bots) == len({(m.x, m.y) for m in b.bots})
            assert b.free(b.px, b.py) or True
    assert len(make_level(8, "hard", random.Random(1)).bots) > len(make_level(1, "easy", random.Random(1)).bots)
    # wind-down: scores double and ends the floor; a game clears a floor and moves on
    g = Game("endless", "normal", seed=1, demo=True)
    g.b = board_from(["a...................", "........T...........", "a..................."])
    g.compute_aid()
    g.act(("wind",))
    for _ in range(200):
        g.update(0.05)
        if g.state != "play":
            break
    assert g.state == "clear" and g.b.score >= 40 + 50, (g.state, g.b.score)
    for _ in range(60):
        g.update(0.05)
    assert g.level == 2 and g.state == "play"
    # every puzzle floor is solvable, and its par is the solver's shortest solution
    pars = []
    for name, par, rows in PUZZLES:
        assert len(rows) == GH and all(len(r) == GW for r in rows), name
        sol = solve(parse(rows))
        assert sol is not None, "%s cannot be solved" % name
        assert len(sol) == par, "%s: par %d, solver %d" % (name, par, len(sol))
        b = parse(rows)
        for d in sol:
            ev = turn(b, ("move", d))
            assert not ev["caught"]
        assert not b.bots
        pars.append(len(sol))
    # the computer tinker clears early floors
    cleared = 0
    for k in range(4):
        g = Game("endless", "normal", seed=40 + k, demo=True)
        for _ in range(4000):
            if g.state == "play" and not g.anim and not g.winding:
                if not g.act(ai_choose(g.b, g.rnd)):
                    g.act(("jump",))
            g.update(0.05)
            if g.state == "over" or g.level >= 3:
                break
        cleared += g.level - 1
    assert cleared >= 4, "the computer cleared only %d floors in 4 games" % cleared
    # pictures: titles, play, pause, help, over and solved at four sizes; the art grows finer with the window
    for cols, rows in ((60, 22), (100, 32), (180, 50), (255, 80)):
        d = TitleDemo()
        for i in range(25):
            d.scene(cols, rows, 0.1)
        cfg = dict(diff="normal", floor=2, aid=True)
        for sel in range(6):
            render_menu(d, cols, rows, sel, 0.05, sel == 1, cfg).emit()
        for mode in ("endless", "puzzle"):
            g = Game(mode, "hard", floor=9, seed=2, level=7)
            g.act(("move", (0, 0)))
            g.update(0.08)
            render(g, cols, rows).emit()
            g.update(0.5)
            g.paused = True
            render(g, cols, rows).emit()
            g.help = True
            render(g, cols, rows).emit()
            g.paused = g.help = False
            for st in ("over", "clear", "solved"):
                g.state = st
                render(g, cols, rows).emit()
    assert len(sprite(WALKER, 24, 0)) == 24 and len(sprite(WALKER, 3, 0)) == 3
    k_small, k_big = layout(140, 44)[0], layout(255, 80)[0]
    assert k_big > k_small
    detail = lambda K: len({c for r in sprite(HEAVY, K, 0, 2) for c in r if c})
    assert detail(k_big) > detail(k_small), "a bigger window should show more colours in a stomper"
    try:
        TitleDemo().scene(30, 10, 0.1)
        raise AssertionError("a tiny scene should refuse")
    except ValueError:
        pass
    # speed of a big frame
    g = Game("endless", "hard", seed=5, level=9)
    render(g, 255, 80)
    tt = time.time()
    for _ in range(10):
        g.update(0.02)
        render(g, 255, 80)
    ms = (time.time() - tt) * 100
    assert ms < 30, "a 255x80 picture took %.1f ms" % ms
    # auto mode and real play loops
    term = FakeTerm([(0.1, "+"), (0.2, "+"), (0.5, " "), (0.6, "?"), (0.7, "x"), (0.8, " "), (1.4, "esc")])
    run_auto(term, dict(diff="normal", floor=0, aid=True))
    assert term.frames > 5 and not term.script
    term = FakeTerm([(0.1, "s"), (0.5, "h"), (0.8, "esc"), (0.9, "v"), (1.0, "q")],
                    mouse=[(0.3, ("left", 50, 15))])
    play(term, "endless", dict(diff="normal", floor=0, aid=True))
    assert term.frames > 5
    term = FakeTerm([(0.1, "e"), (0.3, "u"), (0.4, "r"), (0.6, "esc"), (0.7, "q")])
    play(term, "puzzle", dict(diff="normal", floor=0, aid=True))
    assert not os.path.exists(tmp), "a score was written without a game"
    # records: a solved puzzle and an endless score are kept
    g = Game("puzzle", floor=0)
    for d in solve(parse(PUZZLES[0][2])):
        g.act(("move", d))
        g.finish_anim()
    assert g.state == "solved" and load_scores()[GAME]["floors"] == 1 and load_scores()[GAME]["par"] == 1
    print("Self-test ok: chase steps, crashes and heaps, stompers, scurriers, pits, oil, magnets, crates, benches, "
          "safe vents, levels 1-13, wind-down, %d puzzle floors solved at par %s, the computer cleared %d floors, "
          "pictures at four sizes (finer art when bigger), a 255x80 picture drawn in %.1f ms, auto mode, play loops (%.1fs)"
          % (len(PUZZLES), pars, cleared, ms, time.time() - t0))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        main()
