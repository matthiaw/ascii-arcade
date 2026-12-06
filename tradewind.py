#!/usr/bin/env python3
# Copyright (c) 2026 Matthias Wegner
# SPDX-License-Identifier: MIT (see the LICENSE file)
"""TRADEWIND - a merchant captain's season among the nine harbours of the Brightwater isles.

Buy cheap where a thing is made, sell dear where it is wanted. Salt from the white pans of Saltmere, tea from the
misty terraces of Mistvale, glass from the kilns of Glassby, furs from snowy Northholm, copper from the mines of
Copperhead, spice from Pepperkey, moonsilk from the lantern town of Lanternfall - and sunpowder, which the pirate
market of Blackreef sells and the customs men of Kingshaven confiscate. Every sale moves the price; prices drift
back day by day, shortages and festivals come and go, and the tavern hears about them first (not always truly).

The voyages take days, shown on the sea map: storms, black sails, a dead calm, a drifting derelict, a fair wind.
Pirates can be fought (a broadside at a time), outrun or paid. The bank in Kingshaven keeps savings and lends,
the moneylender of Blackreef lends dearer; the shipyards sell a bigger hold, cannons, armour plates and sails.
A season lasts 60, 120 or 240 days; what counts is your net worth at the end.

Keys: 1-6 or Tab the counters (market, stores, bank, yard, tavern, sail), Up/Down choose, Right/Left buy/sell
one, B buy as many as fit, X sell all, Enter a quantity, Esc menu (Q there saves and quits), ? help.

Part of the ASCII ARCADE. Pure Python 3, no dependencies (macOS / Linux, truecolor terminal recommended).
Run:        python3 tradewind.py
Self-test:  python3 tradewind.py --selftest
"""
import heapq
import json
import math
import os
import random
import sys
import time
from collections import deque

import arcadekit
from arcadekit import (AUTO_LABEL, PAUSE_LINES, AutoMode, Canvas, MouseTerminal, clamp, footer, load_scores, mix,
                       overlay, shade, shared_key, submit, title_screen)
from arcadesound import Sound

GAME = "tradewind"
SAVE_PATH = os.path.expanduser("~/.ascii_arcade_tradewind.json")
LENGTHS = [60, 120, 240]
MIN_COLS, MIN_ROWS = 60, 22

SND = Sound(GAME, {
    "menu": [dict(w="tri", f=660, d=0.025, v=0.2)],
    "start": [dict(w="square", f=392, d=0.06, v=0.3, duty=0.25), dict(w="square", f=523, d=0.06, v=0.3, duty=0.25),
              dict(w="tri", f=784, d=0.2, v=0.35)],
    "pause": [dict(w="tri", f=523, f2=392, d=0.07, v=0.22)],
    "sound_on": [dict(w="tri", f=440, d=0.06, v=0.35), dict(w="tri", f=880, d=0.12, v=0.35)],
    "coins": [dict(w="square", f=1568, d=0.035, v=0.18, duty=0.2), dict(w="square", f=2093, d=0.07, v=0.18, duty=0.2)],
    "deny": [dict(w="square", f=200, f2=150, d=0.09, v=0.22, duty=0.4)],
    "bell": [dict(w="sine", f=880, d=0.5, v=0.32, r="exp"), dict(w="sine", f=1320, d=0.45, v=0.16, at=0)],
    "sail": [dict(w="noise", f=400, f2=900, d=0.35, v=0.2, r="lin"), dict(w="tri", f=196, f2=262, d=0.3, v=0.2, at=0)],
    "cannon": [dict(w="noise", f=900, f2=80, d=0.4, v=0.6), dict(w="square", f=70, f2=40, d=0.25, v=0.35, at=0)],
    "hit": [dict(w="noise", f=2400, f2=300, d=0.22, v=0.45), dict(w="tri", f=180, f2=90, d=0.15, v=0.3, at=0)],
    "splash": [dict(w="noise", f=3500, f2=1500, d=0.25, v=0.22, r="lin")],
    "storm": [dict(w="noise", f=300, f2=120, d=1.1, v=0.4, r="lin")],
    "thunder": [dict(w="noise", f=120, f2=40, d=1.2, v=0.6)],
    "sink": [dict(w="tri", f=330, f2=60, d=1.1, v=0.4, r="lin"), dict(w="noise", f=600, f2=100, d=0.9, v=0.3, at=0.1)],
    "win": [dict(w="square", f=f, d=0.09, v=0.26, duty=0.25) for f in (523, 659, 784, 1047)] +
           [dict(w="tri", f=1047, d=0.45, v=0.38, vib=(6, 0.25), r="lin")],
    "lose": [dict(w="tri", f=392, d=0.18, v=0.32), dict(w="tri", f=330, d=0.18, v=0.32),
             dict(w="tri", f=262, d=0.45, v=0.32, r="lin")],
    "event": [dict(w="tri", f=587, d=0.08, v=0.25), dict(w="tri", f=440, d=0.14, v=0.25)],
    "upgrade": [dict(w="square", f=f, d=0.06, v=0.24, duty=0.3) for f in (392, 523, 659, 784)],
})


# =============================================================================================
# The goods and the harbours
# =============================================================================================
GOODS = ["Salt", "Copper", "Tea", "Glass", "Spice", "Furs", "Moonsilk", "Sunpowder"]
BASE = [10, 24, 36, 55, 80, 130, 240, 380]
DEPTH = [int(900 / math.sqrt(b)) for b in BASE]      # how many units move a price by a step: cheap goods are deep
GOOD_COL = [(236, 236, 242), (226, 142, 84), (140, 206, 112), (130, 214, 236), (236, 124, 74), (200, 160, 118),
            (214, 176, 246), (255, 204, 84)]
NG = len(GOODS)
SUNPOWDER = 7
SPREAD = 0.05                 # buy at price +5 %, sell at price -5 %
DEBT_RATE, SAVE_RATE = 0.01, 0.001
WAGE = 1                      # per hand per day
SPEED = 0.115                 # world units per day with the first sails

HARB = [
    dict(name="Kingshaven", isl=(0.80, 0.50, 0.105), ang=95, biome="green", bank=True, store=True, customs=True,
         yard=3, danger=0.6, mult=[1.2, 1.1, 1.2, 1.2, 1.3, 1.3, 1.4, 2.3],
         blurb="the capital: bank, warehouse, the best yard - and customs"),
    dict(name="Saltmere", isl=(0.30, 0.64, 0.08), ang=20, biome="salt", yard=1, danger=0.8,
         mult=[0.45, 1.3, 1.1, 1.2, 1.4, 1.6, 1.1, 1.3], blurb="white salt pans and windmills"),
    dict(name="Pepperkey", isl=(1.30, 0.80, 0.07), ang=200, biome="tropic", yard=1, danger=1.4,
         mult=[1.5, 1.4, 1.0, 1.5, 0.5, 1.7, 1.0, 1.0], blurb="a spice island of palms and drying racks"),
    dict(name="Glassby", isl=(0.52, 0.24, 0.07), ang=60, biome="green", yard=1, danger=0.8,
         mult=[1.5, 1.4, 1.1, 0.5, 1.2, 1.2, 1.2, 1.4], blurb="glassblowers' kilns glow all night"),
    dict(name="Northholm", isl=(1.07, 0.15, 0.09), ang=150, biome="north", yard=2, danger=1.0,
         mult=[1.6, 1.0, 1.7, 1.3, 1.5, 0.5, 1.3, 1.2], blurb="fur traders under the northern lights"),
    dict(name="Mistvale", isl=(0.19, 0.30, 0.08), ang=10, biome="terrace", yard=1, danger=0.9,
         mult=[1.6, 1.2, 0.5, 1.3, 1.4, 1.4, 0.9, 1.3], blurb="tea terraces in the morning mist"),
    dict(name="Copperhead", isl=(1.39, 0.42, 0.08), ang=180, biome="rock", yard=3, danger=1.0,
         mult=[1.5, 0.45, 1.6, 1.4, 1.2, 1.1, 1.4, 1.0], blurb="mines, smelters and a good yard"),
    dict(name="Lanternfall", isl=(0.62, 0.85, 0.07), ang=300, biome="tropic", yard=2, danger=1.3,
         mult=[1.3, 1.6, 1.0, 1.5, 1.0, 1.4, 0.5, 1.2], blurb="moonsilk looms under paper lanterns"),
    dict(name="Blackreef", isl=(0.12, 0.86, 0.075), ang=330, biome="reef", yard=2, lender=True, danger=2.6,
         mult=[1.4, 1.2, 1.3, 1.4, 1.3, 1.3, 1.5, 0.5], blurb="a pirate market: no questions, dear money"),
]
NH = len(HARB)
HOME = 0
ISL = [h["isl"] + (h["biome"],) for h in HARB] + [
    (0.96, 0.32, 0.032, "green"), (0.40, 0.45, 0.035, "green"), (1.18, 0.63, 0.04, "rock"),
    (1.52, 0.64, 0.03, "tropic"), (0.80, 0.71, 0.028, "green"), (0.30, 0.08, 0.03, "north"),
    (1.50, 0.16, 0.035, "north"), (0.02, 0.55, 0.03, "rock"), (1.02, 0.90, 0.03, "tropic")]
WORLD_W, WORLD_H = 1.6, 1.0
RANKS = [(0, "Harbour rat"), (3000, "Deckhand trader"), (8000, "Coaster"), (20000, "Merchant"),
         (50000, "Merchant captain"), (120000, "Merchant prince"), (300000, "Lord of the Tradewind")]


def rank(worth):
    out = RANKS[0][1]
    for v, n in RANKS:
        if worth >= v:
            out = n
    return out


def money(n):
    n = int(round(n))
    return ("-" if n < 0 else "") + "{:,}".format(abs(n))


# =============================================================================================
# Noise and the shapes of the islands
# =============================================================================================
def vhash(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 1013904223) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffff) / 65535.0


def vnoise(x, y, seed=0):
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = vhash(ix, iy, seed), vhash(ix + 1, iy, seed)
    c, d = vhash(ix, iy + 1, seed), vhash(ix + 1, iy + 1, seed)
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy


def fbm(x, y, seed, octaves=3):
    s, amp, f = 0.0, 0.5, 1.0
    for o in range(octaves):
        s += amp * vnoise(x * f, y * f, seed + o * 17)
        amp *= 0.5
        f *= 2.03
    return s


PHASES = [(random.Random(i * 7 + 3).uniform(0, 6.28), random.Random(i * 7 + 4).uniform(0, 6.28),
           random.Random(i * 7 + 5).uniform(0, 6.28)) for i in range(len(ISL))]


def isl_r(i, ang):
    p = PHASES[i]
    return ISL[i][2] * (1 + 0.17 * math.sin(2 * ang + p[0]) + 0.1 * math.sin(3 * ang + p[1]) +
                        0.06 * math.sin(5 * ang + p[2]))


def base_h(wx, wy, cand=None):
    """The island shape without the coastline noise: 1 at an island's heart, 0 at its rim, below 0 at sea."""
    best, bi = -1.6, -1
    for i in (range(len(ISL)) if cand is None else cand):
        x, y, r = ISL[i][0], ISL[i][1], ISL[i][2]
        dx, dy = wx - x, wy - y
        d2 = dx * dx + dy * dy
        if d2 > r * r * 6.0:
            continue
        h = 1 - math.sqrt(d2) / isl_r(i, math.atan2(dy, dx))
        if h > best:
            best, bi = h, i
    return best, bi


def pin_of(h):
    """A harbour's anchorage: just off its island's coast, in the direction it faces."""
    a = math.radians(HARB[h]["ang"])
    x, y = HARB[h]["isl"][0], HARB[h]["isl"][1]
    r = isl_r(h, a)
    return x + math.cos(a) * (r * 1.42 + 0.012), y + math.sin(a) * (r * 1.42 + 0.012)


PINS = [pin_of(h) for h in range(NH)]


# =============================================================================================
# Sea routes: A* on a coarse grid around the islands, then pulled straight
# =============================================================================================
GW, GH = 96, 60
_GRID = []
_ROUTES = {}


def grid():
    if not _GRID:
        for gy in range(GH):
            _GRID.append([base_h((gx + 0.5) / GW * WORLD_W, (gy + 0.5) / GH * WORLD_H)[0] > -0.32
                          for gx in range(GW)])
    return _GRID


def _cell(p):
    return clamp(int(p[0] / WORLD_W * GW), 0, GW - 1), clamp(int(p[1] / WORLD_H * GH), 0, GH - 1)


def _free_near(c):
    g = grid()
    if not g[c[1]][c[0]]:
        return c
    for r in range(1, 12):
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                x, y = c[0] + dx, c[1] + dy
                if 0 <= x < GW and 0 <= y < GH and not g[y][x]:
                    return x, y
    return c


def _clear(a, b):
    g = grid()
    n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) * 2) + 1
    for k in range(n + 1):
        x = a[0] + (b[0] - a[0]) * k / n
        y = a[1] + (b[1] - a[1]) * k / n
        if g[int(round(y))][int(round(x))]:
            return False
    return True


def route(a, b):
    """The sea path between two harbours as world points (the same both ways)."""
    key = (min(a, b), max(a, b))
    if key not in _ROUTES:
        g = grid()
        s, e = _free_near(_cell(PINS[key[0]])), _free_near(_cell(PINS[key[1]]))
        openq = [(0.0, s)]
        came, cost = {s: None}, {s: 0.0}
        while openq:
            _, c = heapq.heappop(openq)
            if c == e:
                break
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = (c[0] + dx, c[1] + dy)
                if not (0 <= n[0] < GW and 0 <= n[1] < GH) or g[n[1]][n[0]]:
                    continue
                nc = cost[c] + (1.4142 if dx and dy else 1.0)
                if nc < cost.get(n, 1e18):
                    cost[n], came[n] = nc, c
                    heapq.heappush(openq, (nc + math.hypot(e[0] - n[0], e[1] - n[1]), n))
        cells = []
        c = e if e in came else s
        while c is not None:
            cells.append(c)
            c = came[c]
        cells.reverse()
        pulled = [cells[0]]                       # string pulling: keep only the corners the islands need
        i = 0
        while i < len(cells) - 1:
            j = len(cells) - 1
            while j > i + 1 and not _clear(cells[i], cells[j]):
                j -= 1
            pulled.append(cells[j])
            i = j
        pts = [PINS[key[0]]] + [((x + 0.5) / GW * WORLD_W, (y + 0.5) / GH * WORLD_H) for x, y in pulled] + \
              [PINS[key[1]]]
        _ROUTES[key] = pts
    pts = _ROUTES[key]
    return pts if a == key[0] else pts[::-1]


def path_len(pts):
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def along(pts, f):
    """A point and heading at fraction f of a path."""
    total = path_len(pts) or 1e-9
    d = clamp(f, 0.0, 1.0) * total
    for i in range(len(pts) - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        seg = math.hypot(x1 - x0, y1 - y0)
        if d <= seg or i == len(pts) - 2:
            k = d / seg if seg else 0
            return x0 + (x1 - x0) * k, y0 + (y1 - y0) * k, math.atan2(y1 - y0, x1 - x0)
        d -= seg
    return pts[-1][0], pts[-1][1], 0.0


# =============================================================================================
# The season: money, goods, ship, prices, voyages and what happens on them
# =============================================================================================
YARD = {  # kind: (label, minimum yard level, max level)
    "hold": ("Bigger hold  +40", 2, 5), "guns": ("Cannon       +1", 2, 10), "armour": ("Armour plates +25 hull", 3, 4),
    "sails": ("New sails    faster", 3, 4)}


class Season:
    def __init__(self, length=120, seed=None):
        self.rng = random.Random(seed)
        self.length = length
        self.day = 0
        self.gold, self.debt, self.savings = 600, 400.0, 0.0
        self.hold_lv, self.guns, self.armour, self.sails = 0, 2, 0, 1
        self.hull = self.hull_max
        self.cargo, self.store = [0] * NG, [0] * NG
        self.paid = [0.0] * NG                 # what the cargo cost, per unit on average
        self.port = HOME
        self.supply = [[self.rng.gauss(0, 0.35) for _ in range(NG)] for _ in range(NH)]
        self.fest = {}                         # "h,g" -> last day of a festival (demand x1.8)
        self.known = [[[self.sell_unit(h, g), 0] for g in range(NG)] for h in range(NH)]
        self.yesterday = [self.price(HOME, g) for g in range(NG)]
        self.spent_ship = 0
        self.trip = None
        self.over, self.reason = False, ""
        self.rumours = []
        self.stats = dict(voyages=0, storms=0, pirates=0, won=0, fled=0, paid=0, traded=0, profit=0, start=self.worth())
        self.final = None
        self.make_rumours()

    # --- the numbers ------------------------------------------------------------------------
    @property
    def hold_cap(self):
        return 60 + 40 * self.hold_lv

    @property
    def hull_max(self):
        return 100 + 25 * self.armour

    @property
    def crew(self):
        return 6 + 2 * self.guns

    def used(self):
        return sum(self.cargo)

    def fest_k(self, h, g):
        return 1.8 if self.fest.get("%d,%d" % (h, g), -1) >= self.day else 1.0

    def price_at(self, h, g, s):
        return BASE[g] * HARB[h]["mult"][g] * math.exp(-0.5 * s) * self.fest_k(h, g)

    def price(self, h, g):
        return self.price_at(h, g, self.supply[h][g])

    def buy_unit(self, h, g, s=None):
        return max(1, int(round(self.price_at(h, g, self.supply[h][g] if s is None else s) * (1 + SPREAD))))

    def sell_unit(self, h, g, s=None):
        return max(1, int(round(self.price_at(h, g, self.supply[h][g] if s is None else s) * (1 - SPREAD))))

    def quote(self, g, n, buy=True, h=None):
        """(units, total) for buying or selling up to n units here, as far as gold and hold (or cargo) allow."""
        h = self.port if h is None else h
        s, tot, k = self.supply[h][g], 0, 0
        if buy:
            room = self.hold_cap - self.used()
            while k < n and k < room:
                p = self.buy_unit(h, g, s)
                if tot + p > self.gold:
                    break
                tot += p
                s -= 1.0 / DEPTH[g]
                k += 1
        else:
            while k < min(n, self.cargo[g]):
                tot += self.sell_unit(h, g, s)
                s += 1.0 / DEPTH[g]
                k += 1
        return k, tot

    def max_buy(self, g):
        return self.quote(g, 10 ** 6, True)[0]

    def buy(self, g, n):
        if g == SUNPOWDER and self.port == HOME:
            return 0, 0
        k, tot = self.quote(g, n, True)
        if k:
            self.paid[g] = (self.paid[g] * self.cargo[g] + tot) / (self.cargo[g] + k)
            self.cargo[g] += k
            self.gold -= tot
            self.supply[self.port][g] -= k / DEPTH[g]
            self.stats["traded"] += k
        return k, tot

    def sell(self, g, n):
        if g == SUNPOWDER and self.port == HOME:
            return 0, 0
        k, tot = self.quote(g, n, False)
        if k:
            self.stats["profit"] += tot - self.paid[g] * k
            self.cargo[g] -= k
            if not self.cargo[g]:
                self.paid[g] = 0.0
            self.gold += tot
            self.supply[self.port][g] += k / DEPTH[g]
            self.stats["traded"] += k
        return k, tot

    def sell_all(self):
        tot = 0
        for g in range(NG):
            tot += self.sell(g, self.cargo[g])[1]
        return tot

    # --- the warehouse (Kingshaven) and the bank --------------------------------------------
    STORE_CAP = 300

    def can_store(self):
        return HARB[self.port].get("store", False)

    def to_store(self, g, n):
        if not self.can_store():
            return 0
        k = max(0, min(n, self.cargo[g], self.STORE_CAP - sum(self.store)))
        self.cargo[g] -= k
        self.store[g] += k
        return k

    def from_store(self, g, n):
        if not self.can_store():
            return 0
        k = max(0, min(n, self.store[g], self.hold_cap - self.used()))
        self.store[g] -= k
        self.cargo[g] += k
        if k and not self.paid[g]:
            self.paid[g] = self.sell_unit(HOME, g) * 0.8
        return k

    def has_bank(self):
        return HARB[self.port].get("bank", False)

    def lends(self):
        return HARB[self.port].get("bank", False) or HARB[self.port].get("lender", False)

    def credit(self):
        """How much more may be borrowed: up to twice what you are worth, a little at the start."""
        return max(0, int(max(800, self.worth() * 2) - self.debt))

    def money_move(self, kind, n):
        """deposit / withdraw / borrow / repay up to n; returns the amount moved."""
        n = max(0, int(n))
        if kind == "deposit" and self.has_bank():
            n = min(n, self.gold)
            self.gold -= n
            self.savings += n
        elif kind == "withdraw" and self.has_bank():
            n = min(n, int(self.savings))
            self.gold += n
            self.savings -= n
        elif kind == "borrow" and self.lends():
            n = min(n, self.credit())
            self.gold += n
            self.debt += n * (1.0 if self.has_bank() else 1.1)     # the moneylender keeps a tenth at once
        elif kind == "repay" and self.lends():
            n = min(n, self.gold, int(math.ceil(self.debt)))
            self.gold -= n
            self.debt = max(0.0, self.debt - n)
        else:
            return 0
        return n

    def money_max(self, kind):
        return {"deposit": self.gold, "withdraw": int(self.savings), "borrow": self.credit(),
                "repay": min(self.gold, int(math.ceil(self.debt)))}[kind]

    # --- the yard ---------------------------------------------------------------------------
    def level(self, kind):
        return {"hold": self.hold_lv, "guns": self.guns, "armour": self.armour, "sails": self.sails}[kind]

    def upgrade_cost(self, kind):
        lv = self.level(kind)
        if kind == "hold":
            return int(450 * (lv + 1) ** 1.45)
        if kind == "guns":
            return 220 + 70 * lv
        if kind == "armour":
            return 380 * (lv + 1)
        return int(700 * lv ** 1.6)

    def can_upgrade(self, kind):
        """'' if possible here and now, or why not."""
        label, need, top = YARD[kind]
        if HARB[self.port]["yard"] < need:
            return "not at this yard"
        if self.level(kind) >= top:
            return "the best there is"
        if self.gold < self.upgrade_cost(kind):
            return "not enough gold"
        return ""

    def upgrade(self, kind):
        if self.can_upgrade(kind):
            return False
        c = self.upgrade_cost(kind)
        self.gold -= c
        self.spent_ship += c
        if kind == "hold":
            self.hold_lv += 1
        elif kind == "guns":
            self.guns += 1
        elif kind == "armour":
            self.armour += 1
            self.hull += 25
        else:
            self.sails += 1
        return True

    REPAIR = 4

    def repair(self, n=10 ** 6):
        k = max(0, min(n, self.hull_max - self.hull, self.gold // self.REPAIR))
        self.hull += k
        self.gold -= k * self.REPAIR
        return k

    # --- worth --------------------------------------------------------------------------------
    def cargo_value(self, h=None):
        h = self.port if h is None else h
        return sum(self.quote(g, self.cargo[g], False, h)[1] for g in range(NG) if self.cargo[g])

    def store_value(self):
        tot = 0
        for g in range(NG):
            s, k = self.supply[HOME][g], 0
            while k < self.store[g]:
                tot += self.sell_unit(HOME, g, s)
                s += 1.0 / DEPTH[g]
                k += 1
        return tot

    def worth(self):
        return int(self.gold + self.savings - self.debt + self.cargo_value() + self.store_value() + self.spent_ship * 0.5)

    # --- days ---------------------------------------------------------------------------------
    def tick(self):
        """One day passes everywhere: interest, wages, drifting prices, shortages, gluts and festivals."""
        rng = self.rng
        self.day += 1
        self.debt *= 1 + DEBT_RATE
        self.savings *= 1 + SAVE_RATE
        self.gold -= self.crew * WAGE
        if self.gold < 0:
            self.debt -= self.gold
            self.gold = 0
        for h in range(NH):
            row = self.supply[h]
            for g in range(NG):
                row[g] += -row[g] * 0.07 + rng.gauss(0, 0.07)
            if rng.random() < 0.012:
                g = rng.randrange(NG)
                row[g] += rng.choice((-1.5, -1.2, 1.2))
        if rng.random() < 0.015:
            h, g = rng.randrange(NH), rng.randrange(NG - 1)
            self.fest["%d,%d" % (h, g)] = self.day + rng.randint(8, 14)
        for k in [k for k, v in self.fest.items() if v < self.day]:
            del self.fest[k]

    def days_to(self, dest):
        return max(1, int(math.ceil(path_len(route(self.port, dest)) / (SPEED * (1 + 0.22 * (self.sails - 1))))))

    def reachable(self, dest):
        return dest != self.port and self.day + self.days_to(dest) <= self.length

    def look(self):
        """Note the prices of the harbour you are in."""
        for g in range(NG):
            self.known[self.port][g] = [self.sell_unit(self.port, g), self.day]

    def set_sail(self, dest):
        if self.over or not self.reachable(dest):
            return False
        self.trip = dict(src=self.port, dest=dest, days=self.days_to(dest), done=0, extra=0)
        self.stats["voyages"] += 1
        self.yesterday = [self.price(dest, g) for g in range(NG)]
        return True

    def trip_total(self):
        return self.trip["days"] + self.trip["extra"] if self.trip else 0

    def sea_day(self):
        """One day at sea: returns an event dict or None. Pirates wait for an answer (see Fight)."""
        t = self.trip
        self.tick()
        t["done"] += 1
        if t["done"] >= self.trip_total():
            return None
        rng = self.rng
        danger = (HARB[t["src"]]["danger"] + HARB[t["dest"]]["danger"]) / 2
        phase = self.day / self.length
        stormy = 0.6 + 1.2 * math.exp(-((phase - 0.55) / 0.18) ** 2)       # a stormy middle of the season
        north = 1.6 if 4 in (t["src"], t["dest"]) else 1.0
        r = rng.random()
        p_pirates = 0.026 * danger * (1 + phase * 0.7)
        p_storm = 0.04 * stormy * north
        if r < p_pirates:
            return self.pirates(danger)
        r -= p_pirates
        if r < p_storm:
            return self.storm()
        r -= p_storm
        if r < 0.022:
            k = rng.randint(1, 2)
            t["extra"] += k
            return dict(kind="calm", title="BECALMED", lines=["Not a breath of wind. The sails hang.",
                                                              "The voyage takes %d more day%s." % (k, "s" * (k > 1))])
        r -= 0.022
        if r < 0.012:
            return self.derelict()
        r -= 0.012
        if r < 0.025 and self.trip_total() - t["done"] > 1:
            t["extra"] -= 1
            return dict(kind="fair", title="A FAIR WIND", lines=["A steady wind from astern fills every sail.",
                                                                 "You will arrive a day early."])
        return None

    def storm(self):
        rng = self.rng
        self.stats["storms"] += 1
        dmg = int(rng.randint(6, 24) * (1 - 0.12 * self.armour))
        self.hull = max(1, self.hull - dmg)
        lines = ["A storm breaks over you: green seas over the bow.", "The hull takes %d damage (%d of %d left)."
                 % (dmg, self.hull, self.hull_max)]
        if self.used() and rng.random() < 0.45:
            g = rng.choice([g for g in range(NG) if self.cargo[g]])
            k = max(1, int(self.cargo[g] * rng.uniform(0.1, 0.35)))
            self.cargo[g] -= k
            lines.append("%d %s washed overboard." % (k, GOODS[g]))
        if rng.random() < 0.3:
            self.trip["extra"] += 1
            lines.append("Blown off course: one more day.")
        return dict(kind="storm", title="STORM", lines=lines)

    def derelict(self):
        rng = self.rng
        room = self.hold_cap - self.used()
        if room > 0 and rng.random() < 0.6:
            g = rng.choice(range(NG - 1))
            k = min(room, rng.randint(5, 25))
            self.paid[g] = self.paid[g] * self.cargo[g] / (self.cargo[g] + k)
            self.cargo[g] += k
            what = "%d %s still dry in her hold" % (k, GOODS[g])
        else:
            k = rng.randint(60, 220) + self.day * 2
            self.gold += k
            what = "a strongbox with %s gold" % money(k)
        return dict(kind="derelict", title="A DERELICT", lines=["A drifting wreck, her crew long gone.",
                                                                "You salvage %s." % what])

    def pirates(self, danger):
        rng = self.rng
        phase = self.day / self.length
        n = 1 + (rng.random() < 0.18 * danger) + (rng.random() < phase * 0.35)
        fleet = []
        for i in range(n):
            hp = rng.randint(18, 30) + int(phase * 28)
            fleet.append(dict(hp=hp, max=hp, guns=rng.randint(2, 3) + int(phase * 3)))
        self.stats["pirates"] += 1
        return dict(kind="pirates", title="BLACK SAILS", fleet=fleet,
                    lines=["%s on the horizon, closing fast." % ("A pirate sloop" if n == 1 else
                                                                 "%d pirate ships" % n),
                           "Fight, run for it, or pay them off?"])

    def arrive(self):
        """Make port at the end of a voyage: returns a customs event or None; ends the season when it is time."""
        dest = self.trip["dest"]
        self.trip = None
        self.port = dest
        self.look()
        self.make_rumours()
        ev = None
        if HARB[dest].get("customs") and self.cargo[SUNPOWDER] and self.rng.random() < 0.55:
            k = self.cargo[SUNPOWDER]
            fine = int(k * BASE[SUNPOWDER] * 0.5)
            self.cargo[SUNPOWDER] = 0
            paid = min(self.gold, fine)
            self.gold -= paid
            self.debt += fine - paid
            ev = dict(kind="customs", title="CUSTOMS", lines=["The customs men find %d sunpowder in your hold." % k,
                                                              "Confiscated, and a fine of %s gold." % money(fine)])
        if self.day >= self.length:
            self.finish("the season is over")
        return ev

    def wait_day(self):
        if self.over:
            return
        self.tick()
        self.look()
        self.make_rumours()
        if self.day >= self.length:
            self.finish("the season is over")

    def finish(self, reason, sunk=False):
        """End the season: everything aboard is sold where you are (lost if you sank)."""
        if self.over:
            return
        sold = 0
        if sunk:
            self.cargo = [0] * NG
            self.spent_ship = 0
            self.gold = 0
        else:
            sold = self.sell_all() if self.trip is None else 0
        self.over, self.reason = True, reason
        worth = self.worth()
        self.final = dict(worth=worth, sold=sold, gold=self.gold, savings=int(self.savings), debt=int(math.ceil(self.debt)),
                          store=self.store_value(), ship=int(self.spent_ship * 0.5), rank=rank(worth), sunk=sunk)

    # --- the tavern ---------------------------------------------------------------------------
    def make_rumours(self, n=3, exact=False):
        rng = self.rng
        facts = []
        for h in range(NH):
            if h == self.port:
                continue
            for g in range(NG):
                normal = BASE[g] * HARB[h]["mult"][g]
                r = self.price(h, g) / normal
                if self.fest_k(h, g) > 1:
                    facts.append((3.0 + rng.random(), "Festival at %s: they pay anything for %s." % (HARB[h]["name"],
                                                                                                   GOODS[g].lower()), h, g))
                elif r > 1.45 or r < 0.7:
                    true = rng.random() > 0.15
                    dear = (r > 1) == true
                    facts.append((abs(math.log(r)) + rng.random() * 0.5,
                                  ("%s is scarce in %s, they say." if dear else "A glut of %s at %s.") %
                                  ((GOODS[g], HARB[h]["name"]) if dear else (GOODS[g].lower(), HARB[h]["name"])), h, g))
        facts.sort(key=lambda f: -f[0])
        if exact:
            h = rng.choice([h for h in range(NH) if h != self.port])
            g = rng.randrange(NG)
            p = self.sell_unit(h, g)
            self.known[h][g] = [p, self.day]
            self.rumours.insert(0, "A purser swears %s sells for %s at %s." % (GOODS[g].lower(), money(p),
                                                                                HARB[h]["name"]))
            del self.rumours[6:]
            return
        self.rumours = [f[1] for f in facts[:n]]
        if self.rng.random() < 0.5:
            self.rumours.append("Black sails are seen most near Blackreef and Pepperkey.")
        if not self.rumours:
            self.rumours = ["Nothing much: the prices are where they always are."]

    def est_sell(self, h, g):
        """What you believe a unit sells for at h: the last price you saw, drifting back to normal with age."""
        p, seen = self.known[h][g]
        normal = BASE[g] * HARB[h]["mult"][g] * (1 - SPREAD)
        return p + (normal - p) * min(1.0, (self.day - seen) / 25.0)

    # --- saving -------------------------------------------------------------------------------
    FIELDS = ("length", "day", "gold", "debt", "savings", "hold_lv", "guns", "armour", "sails", "hull", "cargo", "store",
              "paid", "port", "supply", "fest", "known", "yesterday", "spent_ship", "trip", "over", "reason", "rumours",
              "stats", "final")

    def to_dict(self):
        d = {k: getattr(self, k) for k in self.FIELDS}
        st = self.rng.getstate()
        d["rng"] = [st[0], list(st[1]), st[2]]
        return json.loads(json.dumps(d))

    @classmethod
    def from_dict(cls, d):
        s = cls.__new__(cls)
        for k in cls.FIELDS:
            setattr(s, k, d[k])
        s.rng = random.Random()
        s.rng.setstate((d["rng"][0], tuple(d["rng"][1]), d["rng"][2]))
        return s


def save_season(S, path=None):
    path = path or SAVE_PATH
    try:
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(S.to_dict(), f)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def load_season(path=None):
    path = path or SAVE_PATH
    try:
        with open(path) as f:
            return Season.from_dict(json.load(f))
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def drop_save(path=None):
    try:
        os.remove(path or SAVE_PATH)
    except OSError:
        pass


# =============================================================================================
# A sea fight: a broadside at a time
# =============================================================================================
class Fight:
    def __init__(self, S, fleet):
        self.S, self.fleet = S, fleet
        self.round = 0
        self.done, self.result = False, None
        self.loot = 0
        self.taken = ""
        self.lines = []

    def alive(self):
        return [i for i, p in enumerate(self.fleet) if p["hp"] > 0]

    def flee_chance(self):
        return clamp(0.32 + 0.13 * (self.S.sails - 1) - 0.07 * (len(self.alive()) - 1), 0.08, 0.85)

    def tribute(self):
        return int(40 + self.S.gold * 0.2 + 30 * len(self.alive()) * (1 + self.S.day / 40))

    def act(self, action):
        """'fire', 'flee' or 'pay'. Returns the shots for the picture: (side, target, hit, damage)."""
        S, rng = self.S, self.S.rng
        shots = []
        self.lines = []
        if self.done:
            return shots
        if action == "pay":
            want = self.tribute()
            paid = min(want, S.gold)
            S.gold -= paid
            self.lines.append("You pay %s gold." % money(paid))
            if paid < want and S.used():
                for g in range(NG):
                    S.cargo[g] //= 2
                self.taken = "half your cargo"
                self.lines.append("Not enough: they take half your cargo too.")
            self.done, self.result = True, "paid"
            S.stats["paid"] += 1
            return shots
        if action == "flee":
            if rng.random() < self.flee_chance():
                self.done, self.result = True, "fled"
                S.stats["fled"] += 1
                self.lines.append("Every sail set - you leave them in your wake.")
                return shots
            self.lines.append("They are faster. No escape this time!")
        else:
            for _ in range(S.guns):
                al = self.alive()
                if not al:
                    break
                tgt = min(al, key=lambda i: self.fleet[i]["hp"])
                hit = rng.random() < 0.55
                dmg = rng.randint(4, 7) if hit else 0
                self.fleet[tgt]["hp"] -= dmg
                shots.append(("me", tgt, hit, dmg))
            hits = sum(1 for s in shots if s[2])
            self.lines.append("Your broadside: %d of %d shots hit." % (hits, len(shots)))
            if not self.alive():
                self.done, self.result = True, "won"
                S.stats["won"] += 1
                self.loot = sum(rng.randint(60, 170) for _ in self.fleet) + S.day * 3
                S.gold += self.loot
                self.lines.append("The last of them strikes her colours! %s gold in prize money." % money(self.loot))
                return shots
        dealt = 0
        for i in self.alive():
            p = self.fleet[i]
            for _ in range(p["guns"] if action != "flee" else max(1, p["guns"] // 2)):
                hit = rng.random() < 0.34
                dmg = rng.randint(2, 5) if hit else 0
                dealt += dmg
                shots.append(("them", i, hit, dmg))
        S.hull -= dealt
        self.lines.append("They fire back: %d damage to your hull." % dealt)
        self.round += 1
        if S.hull <= 0:
            S.hull = 0
            self.done, self.result = True, "sunk"
            self.lines.append("Your ship is holed below the waterline and goes down.")
        return shots

    def ai_choice(self):
        S = self.S
        mine = S.guns * 0.55 * 5.5
        theirs = sum(self.fleet[i]["guns"] * 0.34 * 3.5 for i in self.alive())
        need = sum(self.fleet[i]["hp"] for i in self.alive()) / max(0.1, mine)
        if S.hull - theirs * (need + 1) > 12:
            return "fire"
        if self.flee_chance() > 0.35 and S.hull > theirs * 1.5:
            return "flee"
        return "pay" if S.hull <= theirs * 2 else "fire"


# =============================================================================================
# The merchant AI (auto mode, and a fair test of the economy)
# =============================================================================================
def cargo_plan(S, here, dest, gold, cap):
    """Greedy cargo for a voyage here -> dest: the next unit is always the one with the best margin."""
    picks, spent, total = [0] * NG, 0, 0.0
    sells = [S.est_sell(dest, g) for g in range(NG)]
    for _ in range(cap):
        best_g, best_m, best_p = -1, 4.0, 0
        for g in range(NG):
            if g == SUNPOWDER and (here == HOME or dest == HOME):
                continue
            k = picks[g]
            p = S.buy_unit(here, g, S.supply[here][g] - k / DEPTH[g])
            if spent + p > gold:
                continue
            m = sells[g] * math.exp(-0.5 * k / DEPTH[g]) - p
            if m > best_m:
                best_g, best_m, best_p = g, m, p
        if best_g < 0:
            break
        picks[best_g] += 1
        spent += best_p
        total += best_m
    return total, picks


def ai_port(S):
    """The merchant's plan in port, as a list of actions: ('sell', g, n), ('buy', g, n), ('money', kind, n),
    ('yard', kind), ('repair',), ('sail', dest), ('retire',)."""
    acts = []
    gold = S.gold + S.cargo_value()
    for g in range(NG):
        if S.cargo[g] and not (g == SUNPOWDER and S.port == HOME):
            acts.append(("sell", g, S.cargo[g]))
    if S.lends() and S.debt > 0 and gold > 300:
        n = min(int(math.ceil(S.debt)), gold - 250)
        if n > 0:
            acts.append(("money", "repay", n))
            gold -= n
    if S.hull < S.hull_max * 0.75 and gold > (S.hull_max - S.hull) * S.REPAIR + 200:
        acts.append(("repair",))
        gold -= (S.hull_max - S.hull) * S.REPAIR
    late = S.day > S.length * 0.75
    for kind, k in (("hold", 2.6), ("guns", 5.0), ("armour", 7.0), ("sails", 6.0)):
        if late or kind == "guns" and S.guns >= 6:
            continue
        label, need, top = YARD[kind]
        c = S.upgrade_cost(kind)
        if HARB[S.port]["yard"] >= need and S.level(kind) < top and gold > c * k:
            acts.append(("yard", kind))
            gold -= c
    best, best_dest, best_picks = -1e9, None, None
    cap = S.hold_cap
    for d in range(NH):
        if d == S.port or S.day + S.days_to(d) > S.length:
            continue
        days = S.days_to(d)
        prof, picks = cargo_plan(S, S.port, d, max(0, gold - 120), cap)
        score = prof / (days + 0.5)
        if prof < 60:                    # nothing worth carrying: maybe a good place to start from
            onward = 0.0
            for e in range(NH):
                if e != d:
                    onward = max(onward, cargo_plan(S, d, e, max(0, gold - 120), cap)[0] * 0.5)
            score = max(score, onward / (days + 6))
        if score > best:
            best, best_dest, best_picks = score, d, picks
    if best_dest is None:
        acts.append(("retire",))
        return acts
    for g in range(NG):
        if best_picks[g]:
            acts.append(("buy", g, best_picks[g]))
    acts.append(("sail", best_dest))
    return acts


def do_action(S, a):
    """Carry out one AI action; returns a short line for the picture."""
    if a[0] == "sell":
        k, tot = S.sell(a[1], a[2])
        return "Sold %d %s for %s" % (k, GOODS[a[1]], money(tot)) if k else ""
    if a[0] == "buy":
        k, tot = S.buy(a[1], a[2])
        return "Bought %d %s for %s" % (k, GOODS[a[1]], money(tot)) if k else ""
    if a[0] == "money":
        n = S.money_move(a[1], a[2])
        return "%s %s" % (a[1].capitalize(), money(n)) if n else ""
    if a[0] == "yard":
        return ("Yard: %s" % YARD[a[1]][0].split("  ")[0].strip()) if S.upgrade(a[1]) else ""
    if a[0] == "repair":
        k = S.repair()
        return "Repaired %d hull" % k if k else ""
    if a[0] == "retire":
        S.finish("retired")
        return "Retired"
    return ""


def ai_season(S, max_voyages=400):
    """Play a whole season with the AI, without pictures (for tests)."""
    for _ in range(max_voyages):
        if S.over:
            break
        for a in ai_port(S):
            if a[0] == "sail":
                S.set_sail(a[1])
            else:
                do_action(S, a)
        if S.over:
            break
        while S.trip:
            ev = S.sea_day()
            if ev and ev["kind"] == "pirates":
                f = Fight(S, ev["fleet"])
                while not f.done:
                    f.act(f.ai_choice())
                if f.result == "sunk":
                    S.finish("sunk by pirates", sunk=True)
                    break
            if S.trip and S.trip["done"] >= S.trip_total():
                S.arrive()
    if not S.over:
        S.finish("retired")
    return S


# =============================================================================================
# Drawing helpers
# =============================================================================================
def blend(cv, x, y, c, a):
    x, y = int(x), int(y)
    if 0 <= x < cv.W and 0 <= y < cv.H and a > 0:
        cv.px[y][x] = mix(cv.px[y][x], c, min(1.0, a))


def disc(cv, x, y, r, c, a=1.0):
    r = max(0.5, r)
    for yy in range(int(y - r - 1), int(y + r) + 2):
        for xx in range(int(x - r - 1), int(x + r) + 2):
            d = math.hypot(xx + 0.5 - x, yy + 0.5 - y)
            if d <= r:
                if a >= 1:
                    cv.set(xx, yy, c)
                else:
                    blend(cv, xx, yy, c, a)


def thick(cv, x0, y0, x1, y1, w, c):
    if w <= 1.3:
        cv.line(x0, y0, x1, y1, c)
        return
    dx, dy = x1 - x0, y1 - y0
    d = math.hypot(dx, dy) or 1
    nx, ny = -dy / d * w / 2, dx / d * w / 2
    cv.poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], c)


def tint_c(c, light):
    """Day (1) to night (0): darker and bluer, warm at dusk."""
    if light >= 0.999:
        return c
    k = light
    dusk = max(0.0, 1 - abs(light - 0.5) * 3)
    r = c[0] * (0.30 + 0.70 * k) + 28 * dusk
    g = c[1] * (0.36 + 0.64 * k) + 6 * dusk
    b = c[2] * (0.56 + 0.44 * k) - 6 * dusk
    return (int(clamp(r, 0, 255)), int(clamp(g, 0, 255)), int(clamp(b, 0, 255)))


# =============================================================================================
# The sea map: islands from noise (finer coastlines in bigger windows), cached per size
# =============================================================================================
BIOMES = {  # beach, low, mid, high
    "green": ((222, 204, 150), (92, 150, 70), (58, 118, 56), (128, 126, 112)),
    "salt": ((234, 226, 196), (206, 200, 162), (176, 170, 124), (146, 134, 104)),
    "tropic": ((236, 214, 150), (48, 156, 76), (26, 116, 58), (78, 98, 64)),
    "north": ((176, 172, 160), (150, 160, 152), (206, 214, 224), (246, 248, 255)),
    "terrace": ((214, 200, 150), (104, 164, 82), (74, 136, 70), (116, 124, 104)),
    "rock": ((178, 156, 120), (126, 104, 82), (98, 82, 72), (154, 146, 136)),
    "reef": ((150, 140, 110), (70, 82, 60), (50, 58, 48), (90, 90, 84)),
}
DEEP, MIDSEA, SHALLOW, FOAM = (12, 38, 86), (24, 86, 140), (56, 166, 170), (228, 240, 246)
_MAPS = {}


def map_view(w, h):
    sc = min(w / WORLD_W, h / WORLD_H)
    return sc, (w - WORLD_W * sc) / 2, (h - WORLD_H * sc) / 2


def land_colour(hv, biome, n1, n2, wx, wy):
    beach, low, mid, high = BIOMES[biome]
    if hv < 0.05:
        c = beach
    elif hv < 0.35:
        c = mix(low, mid, (hv - 0.05) / 0.3)
    else:
        c = mix(mid, high, min(1.0, (hv - 0.35) / 0.45))
    if biome == "salt" and hv > 0.08 and n2 > 0.62:
        c = mix(c, (246, 246, 240), 0.8)                              # salt pans
    elif biome == "terrace" and hv > 0.1 and math.sin(hv * 70) > 0.55:
        c = shade(c, 0.78)                                            # tea terraces follow the hills
    elif biome == "rock" and n2 > 0.7:
        c = mix(c, (190, 116, 62), 0.6)                               # copper streaks
    elif biome == "tropic" and hv > 0.08 and n2 > 0.66:
        c = shade(c, 0.7)                                             # palm groves
    elif biome == "north" and hv > 0.06 and n2 > 0.6:
        c = (240, 244, 250)
    return shade(c, 0.82 + 0.36 * n1)


def build_map(w, h):
    sc, ox, oy = map_view(w, h)
    px, surf, glint = [], [], []
    rad = [ISL[i][2] * 2.5 for i in range(len(ISL))]
    for y in range(h):
        wy = (y + 0.5 - oy) / sc
        cand = [i for i in range(len(ISL)) if abs(wy - ISL[i][1]) < rad[i]]
        row = []
        for x in range(w):
            wx = (x + 0.5 - ox) / sc
            best, bi = base_h(wx, wy, cand) if cand else (-1.6, -1)
            if best > -0.75:
                n1 = fbm(wx * 16, wy * 16, 7)
                n2 = vnoise(wx * 70, wy * 70, 5)
                hv = best + (n1 - 0.44) * 0.34 + (n2 - 0.5) * 0.07
            else:
                n1 = vnoise(wx * 5, wy * 5, 3)
                n2 = 0.5
                hv = best
            if hv > 0:
                c = land_colour(hv, ISL[bi][3], n1, n2, wx, wy)
            else:
                d = -hv
                c = mix(SHALLOW, MIDSEA, d / 0.28) if d < 0.28 else mix(MIDSEA, DEEP, min(1.0, (d - 0.28) / 0.9))
                c = shade(c, 0.9 + 0.2 * n1)
                if d < 0.045:
                    surf.append((x, y, (x * 0.7 + y * 1.3) % 6.28))
                    c = mix(c, FOAM, 0.35)
                elif d > 0.15 and vhash(x, y, 77) < 0.016:
                    glint.append((x, y, vhash(x, y, 78) * 6.28))
            row.append(c)
        px.append(row)
    # the harbour towns: little roofs along the shore and a pier out to the anchorage
    lights = []
    for hb in range(NH):
        a = math.radians(HARB[hb]["ang"])
        cx, cy, _ = HARB[hb]["isl"]
        r = isl_r(hb, a)
        rnd = random.Random(hb * 31)
        roof = ((196, 80, 60), (170, 96, 70), (120, 110, 140), (60, 90, 140))[hb % 4]
        size = max(1, int(round(0.0075 * sc)))
        for k in range(14):
            aa = a + rnd.uniform(-0.55, 0.55)
            rr = isl_r(hb, aa) * rnd.uniform(0.55, 0.9)
            tx, ty = (cx + math.cos(aa) * rr) * sc + ox, (cy + math.sin(aa) * rr) * sc + oy
            col = shade(roof, rnd.uniform(0.8, 1.15))
            for yy in range(int(ty), int(ty) + size):
                for xx in range(int(tx), int(tx) + size + (1 if size > 1 else 0)):
                    if 0 <= xx < w and 0 <= yy < h:
                        px[yy][xx] = col
            if size > 1 and 0 <= int(ty) + size < h and 0 <= int(tx) < w:
                px[int(ty) + size][int(tx)] = shade(col, 0.6)
            lights.append((int(tx), int(ty)))
        x0, y0 = (cx + math.cos(a) * r * 0.95) * sc + ox, (cy + math.sin(a) * r * 0.95) * sc + oy
        x1, y1 = PINS[hb][0] * sc + ox, PINS[hb][1] * sc + oy
        n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        for k in range(int(n * 0.8) + 1):
            xx, yy = int(x0 + (x1 - x0) * k / n), int(y0 + (y1 - y0) * k / n)
            if 0 <= xx < w and 0 <= yy < h:
                px[yy][xx] = (120, 92, 60)
    return dict(px=px, surf=surf, glint=glint, sc=sc, ox=ox, oy=oy, lights=lights, tints={})


def get_map(w, h):
    key = (w, h)
    m = _MAPS.get(key)
    if m is None:
        if len(_MAPS) > 6:
            _MAPS.pop(next(iter(_MAPS)))
        m = _MAPS[key] = build_map(w, h)
    return m


def tinted(m, light):
    lv = int(round(clamp(light, 0, 1) * 6))
    t = m["tints"].get(lv)
    if t is None:
        L = lv / 6
        memo = {}
        t = []
        for row in m["px"]:
            out = []
            for c in row:
                v = memo.get(c)
                if v is None:
                    v = memo[c] = tint_c(c, L)
                out.append(v)
            t.append(out)
        m["tints"][lv] = t
    return t, lv / 6


def daylight(t):
    """0 night ... 1 day for a time t in days (noon at .5)."""
    return clamp(0.5 - math.cos(t * 6.283) * 0.85, 0.0, 1.0)


def draw_map(cv, rx, ry, rw, rh, t, light=1.0, ships=(), path=None, sel=None, here=None, clouds=(), labels=True,
             rain=0.0):
    """The sea map into the pixel rectangle (rx, ry, rw, rh) of cv. ships: [(wx, wy, heading, colour, wake)]."""
    if rw < 4 or rh < 4:
        return
    m = get_map(rw, rh)
    rows, L = tinted(m, light)
    for y in range(rh):
        if 0 <= ry + y < cv.H:
            cv.px[ry + y][rx:rx + rw] = rows[y][:]
    sc, ox, oy = m["sc"], m["ox"] + rx, m["oy"] + ry
    foam = tint_c(FOAM, L)
    px = cv.px
    for x, y, ph in m["surf"]:
        k = 0.5 + 0.5 * math.sin(t * 2.4 + ph)
        if k > 0.45:
            px[ry + y][rx + x] = mix(px[ry + y][rx + x], foam, (k - 0.45) * 1.1)
    gl = tint_c((210, 236, 255), L)
    for x, y, ph in m["glint"]:
        v = math.sin(t * 1.5 + ph)
        if v > 0.55:
            px[ry + y][rx + x] = mix(px[ry + y][rx + x], gl, (v - 0.55) * 1.8)
    if L < 0.55:                                                  # town windows at night
        warm = (255, 200, 110)
        for x, y in m["lights"]:
            if vhash(x, y, int(t * 2) % 7) < 0.7:
                blend(cv, rx + x, ry + y, warm, 0.9 - L)

    def P(wx, wy):
        return ox + wx * sc, oy + wy * sc
    if path:
        n = 0
        for i in range(len(path) - 1):
            (x0, y0), (x1, y1) = P(*path[i]), P(*path[i + 1])
            seg = max(1, int(math.hypot(x1 - x0, y1 - y0)))
            for k in range(seg):
                n += 1
                if (n + int(t * 8)) % 4 < 2:
                    cv.set(x0 + (x1 - x0) * k / seg, y0 + (y1 - y0) * k / seg, (255, 216, 110))
    for hb in range(NH):
        x, y = P(*PINS[hb])
        r = max(1.0, 0.007 * sc)
        c = (255, 232, 150) if hb == here else (240, 240, 250)
        if hb == sel:
            rr = r * 2.4 + 1.2 * (0.5 + 0.5 * math.sin(t * 5))
            for k in range(24):
                a = k / 24 * 6.283
                cv.set(x + math.cos(a) * rr, y + math.sin(a) * rr, (255, 210, 90))
        disc(cv, x, y, r, c)
    for cx, cy, cr, dark in clouds:
        x, y = P(cx, cy)
        R = cr * sc
        col = tint_c((90, 96, 110) if dark else (236, 240, 246), L)
        for yy in range(int(y - R * 0.6), int(y + R * 0.6) + 1):
            if not 0 <= yy - ry < rh:
                continue
            for xx in range(int(x - R), int(x + R) + 1):
                if not 0 <= xx - rx < rw:
                    continue
                dx, dy = (xx - x) / R, (yy - y) / (R * 0.6)
                d = dx * dx + dy * dy
                if d < 1:
                    a = (1 - d) * (0.75 if dark else 0.55) * (0.7 + 0.3 * vnoise(xx * 0.3 + t, yy * 0.3, 4))
                    px[yy][xx] = mix(px[yy][xx], col, a)
    if rain > 0:
        rc = tint_c((170, 186, 210), L)
        n = int(rw * rh * 0.004 * rain)
        rnd = random.Random(int(t * 12))
        for _ in range(n):
            x, y = rx + rnd.randrange(rw), ry + rnd.randrange(rh)
            for k in range(3):
                if y + k < ry + rh and x - k >= rx:
                    blend(cv, x - k // 2, y + k, rc, 0.6)
    for wx, wy, hd, col, wake in ships:
        for i, (ax, ay) in enumerate(wake):
            x, y = P(ax, ay)
            blend(cv, x, y, foam, 0.15 + 0.5 * i / max(1, len(wake)))
        map_ship(cv, *P(wx, wy), hd, max(3.0, 0.03 * sc), col, L)
    if labels and rw >= 70 and rh >= 30:
        for hb in range(NH):
            x, y = P(*PINS[hb])
            name = HARB[hb]["name"]
            col = int(x - len(name) / 2)
            row = int(y) // 2 + (1 if PINS[hb][1] > HARB[hb]["isl"][1] or PINS[hb][1] > 0.9 else -1)
            if PINS[hb][1] > 0.9:
                row = int(y) // 2 - 1
            row = clamp(row, ry // 2, (ry + rh) // 2 - 1)
            col = clamp(col, rx, rx + rw - len(name))
            fg = (255, 226, 140) if hb in (sel, here) else (226, 232, 240)
            cv.put(col, row, name, fg, (14, 26, 46))


def map_ship(cv, x, y, hd, L, col, light=1.0):
    """A ship seen from above: hull, sails across the wind, a pennant."""
    dx, dy = math.cos(hd), math.sin(hd)
    nx, ny = -dy, dx
    W = L * 0.36
    hull = tint_c((110, 74, 44), light)
    pts = [(x + dx * L * 0.55, y + dy * L * 0.55), (x + dx * L * 0.15 + nx * W, y + dy * L * 0.15 + ny * W),
           (x - dx * L * 0.45 + nx * W * 0.8, y - dy * L * 0.45 + ny * W * 0.8),
           (x - dx * L * 0.45 - nx * W * 0.8, y - dy * L * 0.45 - ny * W * 0.8),
           (x + dx * L * 0.15 - nx * W, y + dy * L * 0.15 - ny * W)]
    cv.poly(pts, hull)
    if L >= 6:
        cv.poly([(x + dx * L * 0.45, y + dy * L * 0.45), (x + dx * L * 0.12 + nx * W * 0.6, y + dy * L * 0.12 + ny * W * 0.6),
                 (x - dx * L * 0.35 + nx * W * 0.5, y - dy * L * 0.35 + ny * W * 0.5),
                 (x - dx * L * 0.35 - nx * W * 0.5, y - dy * L * 0.35 - ny * W * 0.5),
                 (x + dx * L * 0.12 - nx * W * 0.6, y + dy * L * 0.12 - ny * W * 0.6)], tint_c((170, 126, 80), light))
    sail = tint_c((246, 242, 226), light)
    for k in ((0.18, 1.25), (-0.18, 1.1)) if L >= 5 else ((0.0, 1.2),):
        cx, cy = x + dx * L * k[0], y + dy * L * k[0]
        thick(cv, cx - nx * W * k[1], cy - ny * W * k[1], cx + nx * W * k[1], cy + ny * W * k[1],
              max(1.0, L * 0.12), sail)
    cv.set(x - dx * L * 0.5, y - dy * L * 0.5, tint_c(col, max(0.6, light)))
    if L >= 7:
        cv.line(x - dx * L * 0.45, y - dy * L * 0.45, x - dx * L * 0.62 + nx * 1, y - dy * L * 0.62 + ny * 1,
                tint_c(col, max(0.6, light)))


# =============================================================================================
# Side views: a world of 160 x 60 units laid into any pixel rectangle (more pixels: more detail)
# =============================================================================================
class View:
    """World units (160 wide, 60 high, anchored at the bottom) to pixels inside a rectangle of a canvas."""

    def __init__(self, cv, rx, ry, rw, rh):
        self.cv, self.rx, self.ry, self.rw, self.rh = cv, rx, ry, rw, rh
        self.s = min(rw / 160.0, rh / 60.0)
        self.ox = rx + (rw - 160 * self.s) / 2
        self.oy = ry + rh - 60 * self.s

    def P(self, x, y):
        return self.ox + x * self.s, self.oy + y * self.s

    def wx(self, px):
        return (px - self.ox) / self.s

    def wy(self, py):
        return (py - self.oy) / self.s

    def rect(self, x, y, w, h, c):
        x0, y0 = self.P(x, y)
        x1, y1 = self.P(x + w, y + h)
        x0, x1 = max(x0, self.rx), min(x1, self.rx + self.rw)
        y0, y1 = max(y0, self.ry), min(y1, self.ry + self.rh)
        if x1 - x0 > 0.3 and y1 - y0 > 0.3:
            self.cv.rect(int(round(x0)), int(round(y0)), max(1, int(round(x1)) - int(round(x0))),
                         max(1, int(round(y1)) - int(round(y0))), c)

    def poly(self, pts, c):
        self.cv.poly([self.P(x, y) for x, y in pts], c)

    def line(self, x0, y0, x1, y1, c, w=0.0):
        a, b = self.P(x0, y0)
        d, e = self.P(x1, y1)
        thick(self.cv, a, b, d, e, max(1.0, w * self.s), c)

    def disc(self, x, y, r, c, a=1.0):
        px, py = self.P(x, y)
        disc(self.cv, px, py, r * self.s, c, a)

    def sky(self, top, bottom, horizon):
        cv = self.cv
        hy = self.P(0, horizon)[1]
        for y in range(self.ry, min(self.ry + self.rh, int(hy) + 1)):
            k = clamp((y - self.ry) / max(1.0, hy - self.ry), 0, 1)
            cv.px[y][self.rx:self.rx + self.rw] = [mix(top, bottom, k)] * self.rw

    def water(self, top, bottom, horizon, t, chop=1.0, light=1.0):
        """Sea from the horizon down: a gradient with wave crests that move (finer crests with more pixels)."""
        cv = self.cv
        hy = max(self.ry, int(self.P(0, horizon)[1]))
        y1 = self.ry + self.rh
        s = self.s
        crest = mix(bottom, (220, 236, 246), 0.35 * light + 0.1)
        dark = shade(bottom, 0.72)
        for y in range(hy, y1):
            k = (y - hy) / max(1, y1 - hy)
            base = mix(top, bottom, k)
            row = [base] * self.rw
            wy_ = self.wy(y + 0.5)
            freq = 0.55 / max(0.25, k * 2.2 + 0.25)
            for x in range(0, self.rw, 1):
                wxx = self.wx(self.rx + x + 0.5)
                v = math.sin(wxx * freq * 0.9 + t * 1.6 * chop + wy_ * 2.1) + 0.6 * math.sin(wxx * freq * 2.3 - t * 2.2 + wy_ * 1.3)
                if v > 1.25:
                    row[x] = mix(base, crest, min(1.0, (v - 1.25) * 1.6 * (0.4 + k)))
                elif v < -1.2:
                    row[x] = mix(base, dark, 0.5)
            cv.px[y][self.rx:self.rx + self.rw] = row
        del s

    def stars(self, horizon, seed, a=1.0):
        rnd = random.Random(seed)
        n = int(self.rw * self.rh * 0.004) + 6
        hy = self.P(0, horizon)[1]
        for _ in range(n):
            x, y = self.rx + rnd.randrange(self.rw), self.ry + rnd.random() * max(1, hy - self.ry - 2)
            blend(self.cv, x, y, (230, 234, 255), a * rnd.uniform(0.35, 1.0))


def ship_spec(S=None):
    """How your ship looks: longer with a bigger hold, more gunports, more masts with better sails."""
    if S is None:
        return dict(length=36, masts=2, guns=4, hull=(98, 64, 38), stripe=(188, 150, 70), sail=(246, 240, 222),
                    flag=(60, 120, 220))
    return dict(length=32 + 3 * S.hold_lv, masts=2 + (S.sails >= 3), guns=max(2, S.guns), hull=(98, 64, 38),
                stripe=(188, 150, 70) if not S.armour else (150, 156, 166), sail=(246, 240, 222), flag=(60, 120, 220))


def draw_ship(V, x, wl, spec, t, facing=1, sails=True, scale=1.0, rock=0.0, sink=0.0, light=1.0, smoke=()):
    """A sailing ship from the side, centred on x, its waterline at wl (world units), seen at scale."""
    L = spec["length"] * scale
    k = scale
    ca, sa = math.cos(rock), math.sin(rock)

    def T(u, v):                         # u along the ship (bow +), v up (negative = above water)
        u, v = u * facing, v
        ru, rv = u * ca - v * sa, u * sa + v * ca
        return x + ru, wl + rv + sink

    def poly(pts, c):
        V.poly([T(u, v) for u, v in pts], tint_c(c, light))

    def line(u0, v0, u1, v1, c, w=0.0):
        a, b = T(u0, v0)
        d, e = T(u1, v1)
        V.line(a, b, d, e, tint_c(c, light), w)
    h = L / 2
    hull = spec["hull"]
    deck = -5.0 * k
    poly([(-h, deck - 1.5 * k), (h * 0.55, deck), (h + 2.5 * k, deck - 2.2 * k), (h * 0.92, 0.6 * k),
          (h * 0.6, 2.6 * k), (-h * 0.75, 2.6 * k), (-h, 0.8 * k)], hull)
    poly([(-h, deck - 1.5 * k), (-h + 5 * k, deck - 1.8 * k), (-h + 5 * k, deck - 0.6 * k), (-h, deck)],
         shade(hull, 1.25))                                         # the stern castle
    poly([(-h + 0.5 * k, deck + 1.2 * k), (h * 0.9, deck + 1.5 * k), (h * 0.9, deck + 2.6 * k),
          (-h + 0.5 * k, deck + 2.3 * k)], spec["stripe"])
    if V.s * k > 0.9:                                              # planking: only where there are pixels for it
        for j in range(1, 4):
            line(-h * 0.92, deck + 2.6 * k + j * 1.4 * k, h * 0.82, deck + 2.6 * k + j * 1.2 * k,
                 shade(hull, 0.78))
    n = spec["guns"] // 2 + 1
    for g in range(n):
        u = -h * 0.65 + (h * 1.35) * g / max(1, n - 1) if n > 1 else 0
        a, b = T(u, deck + 1.9 * k)
        V.rect(a - 0.6 * k, b - 0.5 * k, 1.2 * k, 1.0 * k, tint_c((26, 20, 18), light))
    line(-h, deck - 1.4 * k, h + 2 * k, deck - 1.8 * k, shade(hull, 1.4))      # the rail
    line(h + 1.5 * k, deck - 2.0 * k, h + 9 * k, deck - 5.5 * k, (90, 62, 40), 0.5 * k)   # bowsprit
    masts = spec["masts"]
    xs = [h * 0.42, -h * 0.05, -h * 0.5][:masts] if masts == 3 else [h * 0.3, -h * 0.3]
    tall = [22 * k, 26 * k, 19 * k] if masts == 3 else [22 * k, 25 * k]
    rope = (60, 44, 34)
    tops = []
    for i, u in enumerate(xs):
        top = deck - tall[i]
        tops.append((u, top))
        line(u, deck, u, top, (110, 78, 48), 0.7 * k)
        if V.s * k > 0.8:                                          # shrouds and stays
            line(u, top + 1, u - 5 * k, deck - 0.5 * k, rope)
            line(u, top + 1, u + 5 * k, deck - 0.5 * k, rope)
            if V.s * k > 1.6:
                for r in range(1, 6):
                    yy = deck - (tall[i] - 1) * r / 6
                    w = 5 * k * (1 - r / 6)
                    line(u - w, yy, u + w, yy, shade(rope, 1.3))
    if V.s * k > 0.6 and tops:
        line(tops[0][0], tops[0][1], h + 9 * k, deck - 5.5 * k, rope)
        for i in range(len(tops) - 1):
            line(tops[i][0], tops[i][1], tops[i + 1][0], tops[i + 1][1] + 3 * k, rope)
    sail = spec["sail"]
    for i, (u, top) in enumerate(tops):
        span = tall[i] - 3 * k
        if sails:
            billow = 1.0 + 0.4 * math.sin(t * 1.3 + i)
            for j, (a0, a1, w) in enumerate(((0.05, 0.38, 6.5), (0.4, 0.68, 5.6), (0.7, 0.92, 4.4))):
                y0, y1 = top + span * (1 - a1) + 1 * k, top + span * (1 - a0)
                ww = w * k
                poly([(u - ww, y0), (u + ww, y0), (u + ww + billow * k, y1), (u - ww + billow * k, y1)], sail)
                if V.s * k > 1.1:
                    line(u - ww + 0.5, (y0 + y1) / 2, u + ww + billow * k - 0.5, (y0 + y1) / 2, shade(sail, 0.86))
        else:
            for a in (0.3, 0.62, 0.86):
                yy = top + span * (1 - a) + 1 * k
                line(u - 5.5 * k, yy, u + 5.5 * k, yy, shade(sail, 0.9), 0.9 * k)
    if tops:                                                       # a pennant at the main top
        u, top = max(tops, key=lambda p: -p[1])
        fl = [(u, top), (u - 5 * k * facing * 0 - 5 * k, top + 0.6 * k + math.sin(t * 6) * 0.6 * k),
              (u - 5 * k, top + 1.8 * k + math.sin(t * 6 + 1) * 0.6 * k), (u, top + 2 * k)]
        poly(fl, spec["flag"])
    for sx, sy, age in smoke:
        V.disc(sx, sy, (1.2 + age * 4) * k, (200, 200, 200), max(0.0, 0.75 - age * 0.7))


HSTYLE = {  # sky top, sky bottom, light (0..1), water, walls, roofs, landmark
    0: dict(sky=((84, 146, 222), (206, 226, 240)), light=1.0, water=((58, 120, 168), (24, 62, 110)), hill=(86, 128, 84),
            walls=[(226, 218, 200), (206, 196, 176), (232, 226, 214)], roofs=[(176, 70, 54), (96, 100, 120), (160, 86, 60)],
            mark="castle"),
    1: dict(sky=((126, 186, 238), (246, 238, 214)), light=1.0, water=((80, 160, 190), (34, 92, 140)), hill=(206, 196, 160),
            walls=[(246, 246, 240), (236, 232, 222)], roofs=[(60, 110, 176), (80, 140, 196)], mark="windmill"),
    2: dict(sky=((60, 130, 214), (252, 206, 150)), light=0.85, water=((40, 170, 176), (20, 96, 130)), hill=(46, 120, 66),
            walls=[(226, 176, 120), (236, 150, 140), (240, 210, 150)], roofs=[(176, 140, 80), (150, 116, 66)],
            mark="lighthouse", palms=True),
    3: dict(sky=((70, 52, 120), (250, 142, 90)), light=0.55, water=((90, 70, 110), (30, 34, 70)), hill=(70, 60, 80),
            walls=[(160, 84, 64), (150, 96, 70), (174, 110, 80)], roofs=[(80, 60, 66), (70, 70, 90)], mark="kilns"),
    4: dict(sky=((8, 16, 40), (24, 50, 80)), light=0.25, water=((20, 40, 66), (8, 18, 36)), hill=(186, 198, 214),
            walls=[(96, 70, 50), (110, 82, 58)], roofs=[(236, 240, 248), (226, 232, 240)], mark="longhall",
            aurora=True, snow=True),
    5: dict(sky=((168, 186, 196), (224, 226, 214)), light=0.9, water=((120, 150, 160), (60, 90, 110)), hill=(110, 150, 104),
            walls=[(226, 220, 206), (200, 190, 170)], roofs=[(70, 80, 90), (110, 70, 60)], mark="pagoda", mist=True,
            terraces=True),
    6: dict(sky=((108, 110, 124), (196, 176, 156)), light=0.75, water=((70, 90, 100), (34, 48, 60)), hill=(110, 92, 80),
            walls=[(140, 136, 132), (120, 116, 112)], roofs=[(80, 150, 130), (96, 160, 140)], mark="headframe",
            smoke=True),
    7: dict(sky=((20, 14, 52), (90, 44, 96)), light=0.3, water=((40, 24, 70), (14, 10, 34)), hill=(40, 30, 60),
            walls=[(170, 60, 50), (190, 80, 60)], roofs=[(60, 40, 50), (80, 50, 40)], mark="lanterntower",
            lanterns=True),
    8: dict(sky=((14, 14, 24), (44, 44, 60)), light=0.22, water=((26, 30, 40), (8, 10, 16)), hill=(36, 36, 40),
            walls=[(80, 66, 54), (70, 58, 50)], roofs=[(50, 44, 40), (60, 50, 44)], mark="wreckfort", lanterns=True),
}
_HCACHE = {}


def harbour_static(hb, rw, rh):
    """The still part of a harbour scene (sky, hills, town, quay), cached per size."""
    key = (hb, rw, rh)
    if key in _HCACHE:
        return _HCACHE[key]
    if len(_HCACHE) > 10:
        _HCACHE.pop(next(iter(_HCACHE)))
    st = HSTYLE[hb]
    cv = Canvas(rw, (rh + 1) // 2)
    V = View(cv, 0, 0, rw, rh)
    L = st["light"]
    V.sky(*st["sky"], 41)
    if L < 0.5:
        V.stars(30, hb, 1 - L)
        V.disc(28, 10, 3.2, (236, 236, 220))
        V.disc(29.2, 9.4, 2.8, mix(st["sky"][0], st["sky"][1], 0.2))
    elif hb in (2, 3):
        V.disc(30, 33, 6, (255, 222, 150), 0.9)
    else:
        V.disc(24, 9, 3.5, (255, 250, 220))
    if st.get("aurora"):
        for x in range(rw):
            wx = V.wx(x)
            top = 6 + 5 * math.sin(wx * 0.06) + 3 * fbm(wx * 0.05, 1, 9)
            for y in range(int(V.P(0, top)[1]), int(V.P(0, top + 14)[1])):
                if 0 <= y < cv.H:
                    a = (1 - (V.wy(y) - top) / 14) * 0.45 * (0.6 + 0.4 * math.sin(wx * 0.4))
                    cv.px[y][x] = mix(cv.px[y][x], (80, 240, 160), max(0, a))
    hill = st["hill"]
    for x in range(rw):                                            # far hills, rougher in bigger windows
        wx = V.wx(x + 0.5)
        top = 28 + 7 * fbm(wx * 0.025, hb, 11, 4) - 4 * math.sin(wx * 0.02 + hb)
        y0 = int(V.P(0, top)[1])
        for y in range(max(0, y0), min(cv.H, int(V.P(0, 45.5)[1]) + 1)):
            k = (V.wy(y) - top) / 14
            c = shade(hill, 0.8 + 0.25 * vnoise(wx * 0.4, V.wy(y) * 0.4, hb) - 0.15 * k)
            if st.get("terraces") and int(V.wy(y) * 1.4 + math.sin(wx * 0.05) * 2) % 2 == 0:
                c = shade(c, 0.85)
            if st.get("snow") and k < 0.25:
                c = (226, 232, 242)
            cv.px[y][x] = c
    if st.get("palms"):
        for px_ in (8, 62, 150):
            palm(V, px_, 41, 1.0)
    rnd = random.Random(hb * 101)
    x = 60.0
    lit = L < 0.65
    while x < 156:
        w = rnd.uniform(6, 11)
        hgt = rnd.uniform(7, 15)
        wall, roof = rnd.choice(st["walls"]), rnd.choice(st["roofs"])
        V.rect(x, 41 - hgt, w, hgt, tint_c(wall, max(0.45, L)))
        V.rect(x, 41 - hgt, 0.6, hgt, tint_c(shade(wall, 0.8), max(0.45, L)))
        if rnd.random() < 0.7:
            V.poly([(x - 0.8, 41 - hgt), (x + w / 2, 41 - hgt - w * 0.45), (x + w + 0.8, 41 - hgt)], tint_c(roof, max(0.45, L)))
            if st.get("snow"):
                V.poly([(x - 0.8, 41 - hgt), (x + w / 2, 41 - hgt - w * 0.45), (x + w + 0.8, 41 - hgt),
                        (x + w / 2, 41 - hgt - w * 0.3)], (236, 240, 248))
        else:
            V.rect(x - 0.4, 41 - hgt - 1, w + 0.8, 1.2, tint_c(roof, max(0.45, L)))
        if V.s > 0.35:                                             # windows: one pixel each at least, finer when big
            for wy_ in range(int(41 - hgt + 2), 38, 3):
                for wx_ in range(int(x + 1.5), int(x + w - 1.5), 3):
                    on = lit and rnd.random() < 0.65
                    c = (255, 206, 120) if on else tint_c(mix(st["sky"][1], (40, 50, 70), 0.6), max(0.5, L))
                    V.rect(wx_, wy_, 1.3, 1.6, c)
                    if on and V.s > 1.2:
                        V.rect(wx_ + 0.6, wy_, 0.15, 1.6, (180, 130, 80))
            V.rect(x + w / 2 - 0.9, 38, 1.8, 3, tint_c((70, 50, 40), max(0.5, L)))
        x += w + rnd.uniform(0.5, 2.5)
    landmark(V, st["mark"], L)
    q = tint_c((120, 112, 104), max(0.45, L))                     # the quay, with its stones where there is room
    V.rect(56, 41, 110, 3.5, q)
    if V.s > 0.8:
        for row in range(3):
            for k in range(0, 110, 4):
                xx = 56 + k + (2 if row % 2 else 0)
                V.rect(xx, 41 + row * 1.15, 0.25, 1.15, shade(q, 0.75))
            V.rect(56, 41 + row * 1.15, 110, 0.18, shade(q, 0.8))
    for k in range(4):
        V.rect(58 + k * 26, 39.4, 0.9, 1.8, tint_c((60, 50, 44), max(0.45, L)))   # bollards
    _HCACHE[key] = cv
    return cv


def palm(V, x, base, k):
    trunk = (110, 84, 56)
    for i in range(10):
        V.disc(x + math.sin(i * 0.25) * 1.5 * k, base - i * 1.3 * k, 0.6 * k, trunk)
    tx, ty = x + math.sin(2.5) * 1.5 * k, base - 13 * k
    for a in range(6):
        ang = a / 6 * 6.283
        for j in range(8):
            V.disc(tx + math.cos(ang) * j * 0.8 * k, ty + math.sin(ang) * j * 0.45 * k + (j * j) * 0.06 * k,
                   0.55 * k, (40, 120 + 4 * j, 60))


def landmark(V, kind, L):
    lc = lambda c: tint_c(c, max(0.45, L))
    if kind == "castle":
        V.rect(128, 18, 24, 23, lc((176, 170, 160)))
        for tx in (126, 148):
            V.rect(tx, 12, 6, 29, lc((190, 184, 172)))
            V.poly([(tx - 0.8, 12), (tx + 3, 6), (tx + 6.8, 12)], lc((90, 94, 120)))
            V.line(tx + 3, 6, tx + 3, 2, (60, 50, 40))
            V.poly([(tx + 3, 2), (tx + 7, 3), (tx + 3, 4)], lc((200, 50, 50)))
        for k in range(0, 24, 3):
            V.rect(128 + k, 16.5, 1.6, 1.6, lc((176, 170, 160)))
        V.rect(138, 32, 4, 9, lc((60, 46, 36)))
    elif kind == "windmill":
        V.poly([(132, 41), (135, 20), (140, 20), (143, 41)], lc((236, 232, 220)))
        V.poly([(134, 20), (137.5, 15), (141, 20)], lc((70, 110, 170)))
        for a in range(4):
            ang = a * 1.5708 + 0.4
            V.line(137.5, 19, 137.5 + math.cos(ang) * 12, 19 + math.sin(ang) * 12, lc((120, 100, 80)), 0.6)
            px_, py_ = 137.5 + math.cos(ang) * 7, 19 + math.sin(ang) * 7
            V.disc(px_, py_, 1.6, lc((230, 226, 210)))
    elif kind == "lighthouse":
        V.poly([(140, 41), (142, 12), (147, 12), (149, 41)], lc((240, 236, 226)))
        for y in (18, 26, 34):
            V.poly([(141.6, y), (147.4, y), (147.8, y + 3), (141.2, y + 3)], lc((200, 60, 56)))
        V.rect(141.5, 8, 6, 4, (255, 236, 150))
        V.poly([(141, 8), (144.5, 5), (148, 8)], lc((70, 60, 60)))
    elif kind == "kilns":
        for kx in (126, 142):
            V.poly([(kx, 41), (kx + 3, 16), (kx + 7, 16), (kx + 10, 41)], lc((140, 80, 60)))
            V.rect(kx + 3.5, 34, 3, 7, (255, 150, 60))
            V.disc(kx + 5, 34, 1.5, (255, 200, 100))
    elif kind == "longhall":
        V.rect(120, 30, 34, 11, lc((96, 70, 50)))
        V.poly([(118, 30), (137, 18), (156, 30)], (230, 236, 246))
        V.line(118, 30, 116, 26, lc((110, 80, 50)), 0.6)
        V.line(156, 30, 158, 26, lc((110, 80, 50)), 0.6)
        V.rect(135, 35, 4, 6, (255, 190, 100))
    elif kind == "pagoda":
        for i in range(4):
            y = 40 - i * 7
            w = 14 - i * 2.5
            V.rect(139 - w / 2 + 1, y - 5, w - 2, 5, lc((200, 190, 170)))
            V.poly([(139 - w / 2 - 2, y - 5), (139, y - 8), (139 + w / 2 + 2, y - 5)], lc((70, 80, 90)))
        V.line(139, 12, 139, 7, lc((60, 60, 60)))
    elif kind == "headframe":
        V.line(128, 41, 136, 12, lc((70, 60, 54)), 0.8)
        V.line(144, 41, 136, 12, lc((70, 60, 54)), 0.8)
        V.line(131, 30, 141, 30, lc((70, 60, 54)), 0.5)
        V.disc(136, 12, 3, lc((60, 52, 48)))
        V.disc(136, 12, 1.8, lc((150, 140, 130)))
        V.rect(146, 20, 4, 21, lc((120, 70, 50)))
    elif kind == "lanterntower":
        V.rect(134, 14, 9, 27, lc((180, 60, 50)))
        for i in range(4):
            V.poly([(131, 14 + i * 7), (138.5, 10 + i * 7), (146, 14 + i * 7)], lc((60, 40, 50)))
    elif kind == "wreckfort":
        V.poly([(118, 41), (124, 22), (131, 28), (138, 16), (150, 41)], lc((40, 40, 44)))
        V.rect(132, 10, 8, 10, lc((80, 66, 54)))
        V.line(132, 10, 129, 7, lc((80, 66, 54)), 0.5)
        V.rect(135, 13, 2, 2, (255, 90, 60))


def draw_harbour(cv, rx, ry, rw, rh, hb, t, S=None):
    """A harbour scene: the cached still part, then the water, lights, smoke and your ship at the quay."""
    if rw < 8 or rh < 6:
        return
    st = HSTYLE[hb]
    sc = harbour_static(hb, rw, rh)
    V = View(cv, rx, ry, rw, rh)
    for y in range(rh):
        if 0 <= ry + y < cv.H:
            cv.px[ry + y][rx:rx + rw] = sc.px[y][:rw]
    L = st["light"]
    V.water(st["water"][0], st["water"][1], 44.5, t, 0.6, L)
    hy = int(V.P(0, 44.5)[1])
    qx = max(rx, int(V.P(56, 0)[0]))
    y_end = min(cv.H, ry + rh)
    for y in range(hy, y_end):                                      # the town's reflection, rippling
        k = 0.32 * (1 - (y - hy) / max(1, (y_end - hy) * 0.75))
        if k <= 0.02:
            break
        src = cv.px[max(ry, 2 * hy - y - 2)]
        row = cv.px[y]
        off = int(round(math.sin(y * 0.9 + t * 2.0) * (1 + (y - hy) * 0.04)))
        a, b = int(k * 256), 256 - int(k * 256)
        lo, hi = rx, rx + rw - 1
        for x in range(qx, rx + rw):
            c, d = row[x], src[min(hi, max(lo, x + off))]
            row[x] = ((c[0] * b + d[0] * a) >> 8, (c[1] * b + d[1] * a) >> 8, (c[2] * b + d[2] * a) >> 8)
    if st.get("lanterns"):
        for i in range(14):
            x = 60 + i * 7
            y = 30 + 2.5 * math.sin(i * 1.1)
            fl = 0.75 + 0.25 * math.sin(t * 4 + i * 2)
            V.disc(x, y, 0.9, mix((255, 80, 50), (255, 200, 110), fl))
            V.disc(x, y, 2.2, (255, 150, 80), 0.18 * fl)
    if st.get("smoke") or st["mark"] == "kilns":
        for i in range(10):
            age = (t * 0.25 + i / 10) % 1.0
            sx = (148 if st["mark"] == "headframe" else 131 + 16 * (i % 2)) + age * 10
            V.disc(sx, 17 - age * 16, 1.2 + age * 3, (150, 146, 150) if L > 0.5 else (70, 66, 74), 0.5 * (1 - age))
    if st.get("mist"):
        for band in range(3):
            y0 = 30 + band * 5
            for x in range(rx, rx + rw):
                wx = V.wx(x)
                a = 0.22 * (0.5 + 0.5 * math.sin(wx * 0.05 + t * 0.2 + band * 2))
                for y in range(int(V.P(0, y0)[1]), int(V.P(0, y0 + 2.5)[1])):
                    if ry <= y < ry + rh:
                        cv.px[y][x] = mix(cv.px[y][x], (230, 232, 228), a)
    spec = ship_spec(S)
    draw_ship(V, 32, 48, spec, t, facing=1, sails=False, scale=1.0, rock=math.sin(t * 0.9) * 0.015, light=max(0.5, L))
    if L < 0.5:                                                     # lights on the water
        for x in range(60, 160, 9):
            for k in range(4):
                yy = 45 + k * 3 + math.sin(t * 2 + x) * 0.4
                V.rect(x + math.sin(t * 3 + k + x) * 0.8, yy, 1.4 - k * 0.2, 0.5, (240, 180, 100))


# =============================================================================================
# Out at sea: storms, calms, derelicts, the fight - one scene with its own little effects
# =============================================================================================
FLEET_POS = [(116, 47.5, 0.9), (142, 45.0, 0.72), (92, 44.0, 0.62)]
PIRATE = dict(length=30, masts=2, guns=4, hull=(40, 36, 36), stripe=(120, 40, 40), sail=(40, 36, 40),
              flag=(20, 20, 20))


class SeaScene:
    def __init__(self):
        self.balls = []          # [x0, y0, x1, y1, t0, dur, hit, side]
        self.parts = []          # [x, y, vx, vy, life, max, colour, r]
        self.smoke = {}          # "me" / pirate index -> [[x, y, age]]
        self.flash = 0.0
        self.t = 0.0
        self.sinking = {}        # pirate index -> sink amount
        self.sound = []

    def busy(self):
        return bool(self.balls)

    def volley(self, shots, fleet):
        """Shots from Fight.act: balls fly one after another."""
        delay = 0.0
        for side, i, hit, dmg in shots:
            px, py, k = FLEET_POS[min(i, 2)]
            if side == "me":
                x0, y0, x1, y1 = 44, 44.5, px + (-3 if hit else random.uniform(-18, 14)), py - (3 * k if hit else -1)
            else:
                x0, y0 = px - 8 * k, py - 3.5 * k
                x1, y1 = (32 + random.uniform(-10, 10), 45.5) if hit else (random.uniform(4, 60), 50.5)
            self.balls.append([x0, y0, x1, y1, self.t + delay, 0.65, hit, side])
            self.smoke.setdefault(side if side == "me" else i, []).append([x0, y0, 0.0, self.t + delay])
            delay += 0.16 if side == "me" else 0.13
        if any(s[0] == "me" for s in shots):
            self.sound.append("cannon")

    def update(self, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt * 3)
        keep = []
        for b in self.balls:
            if self.t - b[4] >= b[5]:
                x, y = b[2], b[3]
                if b[6]:
                    self.sound.append("hit")
                    for _ in range(14):
                        self.parts.append([x, y, random.uniform(-9, 9), random.uniform(-14, -3), 0.0, 0.9,
                                           random.choice(((255, 190, 90), (120, 80, 50), (90, 64, 40))), 0.5])
                    self.flash = max(self.flash, 0.35)
                else:
                    self.sound.append("splash")
                    for _ in range(10):
                        self.parts.append([x, y, random.uniform(-4, 4), random.uniform(-16, -6), 0.0, 0.8,
                                           (220, 236, 246), 0.55])
            else:
                keep.append(b)
                if self.t >= b[4] and b[7] == "them" and self.t - b[4] < dt * 1.5:
                    self.sound.append("cannon")
        self.balls = keep
        for p in self.parts:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 30 * dt
            p[4] += dt
        self.parts = [p for p in self.parts if p[4] < p[5]]
        for lst in self.smoke.values():
            for s in lst:
                if self.t >= s[3]:
                    s[2] += dt
            lst[:] = [s for s in lst if s[2] < 1.2]

    def take_sounds(self):
        s, self.sound = self.sound, []
        return s

    def draw(self, cv, rx, ry, rw, rh, t, mood, S=None, fleet=None):
        if rw < 8 or rh < 6:
            return
        V = View(cv, rx, ry, rw, rh)
        night = mood in ("night",)
        storm = mood == "storm"
        if storm:
            sky = ((26, 30, 40), (70, 78, 92))
            water = ((50, 66, 76), (16, 24, 34))
        elif mood == "calm":
            sky = ((120, 176, 226), (250, 236, 206))
            water = ((120, 170, 196), (50, 110, 150))
        elif mood == "derelict":
            sky = ((150, 160, 170), (210, 210, 206))
            water = ((80, 110, 126), (30, 56, 76))
        elif mood == "fair":
            sky = ((70, 150, 230), (210, 232, 246))
            water = ((50, 130, 176), (20, 70, 120))
        else:
            sky = ((90, 140, 200), (226, 210, 190))
            water = ((60, 110, 150), (20, 50, 90))
        V.sky(sky[0], sky[1], 38)
        if mood in ("calm", "fair", "fight", "pirates"):
            V.disc(84, 9, 4, (255, 248, 220))
        clouds = 7 if storm else 3
        for i in range(clouds):
            cx = (i * 37 + t * (6 if storm else 1.5)) % 200 - 20
            cy = 8 + (i * 13) % 18
            for j in range(5):
                V.disc(cx + j * 4 - 8, cy + math.sin(i + j) * 1.5, 4 + (j % 3), (60, 64, 76) if storm else (246, 246, 250),
                       0.7 if storm else 0.55)
        chop = 3.0 if storm else 0.3 if mood == "calm" else 1.0
        V.water(water[0], water[1], 38, t, chop)
        if storm:
            rnd = random.Random(int(t * 14))
            for _ in range(int(rw * rh * 0.012) + 10):
                x, y = rx + rnd.randrange(rw), ry + rnd.randrange(rh)
                for k in range(4):
                    blend(cv, x - k // 2, y + k, (180, 196, 220), 0.5)
            if (t % 5.0) < 0.12:
                bx = 40 + (int(t / 5) * 53) % 90
                pts = [(bx, 0)]
                for k in range(6):
                    pts.append((pts[-1][0] + random.Random(k + int(t)).uniform(-4, 4), pts[-1][1] + 6))
                for a, b in zip(pts, pts[1:]):
                    V.line(a[0], a[1], b[0], b[1], (250, 250, 255), 0.4)
                for y in range(ry, ry + rh):
                    row = cv.px[y]
                    cv.px[y] = [mix(c, (230, 230, 255), 0.35) for c in row]
        if mood == "derelict":
            wreck = dict(PIRATE, hull=(90, 80, 70), sail=(150, 140, 120), stripe=(110, 100, 90), flag=(120, 110, 100))
            draw_ship(V, 118, 47, wreck, t, facing=-1, sails=False, scale=0.8, rock=0.18 + math.sin(t * 0.7) * 0.03,
                      sink=2.0)
        spec = ship_spec(S)
        rock = math.sin(t * (2.2 if storm else 0.9)) * (0.12 if storm else 0.03)
        heave = math.sin(t * 1.7) * (2.0 if storm else 0.4)
        smoke = [(s[0], s[1] - s[2] * 4, s[2]) for s in self.smoke.get("me", []) if self.t >= s[3]]
        if fleet:
            for i, p in enumerate(fleet[:3]):
                x, wl, k = FLEET_POS[i]
                if p["hp"] <= 0:
                    self.sinking[i] = min(14.0, self.sinking.get(i, 0.0) + 0.05)
                sk = self.sinking.get(i, 0.0)
                sm = [(s[0], s[1] - s[2] * 4, s[2]) for s in self.smoke.get(i, []) if self.t >= s[3]]
                draw_ship(V, x, wl, PIRATE, t, facing=-1, sails=p["hp"] > 0, scale=k,
                          rock=math.sin(t * 0.8 + i) * 0.03 + sk * 0.03, sink=sk, smoke=sm)
                if p["hp"] > 0 and V.s * k > 0.25:                 # a strength bar over each pirate
                    bx, by = x - 8 * k, wl - 34 * k
                    V.rect(bx, by, 16 * k, 1.2, (40, 20, 20))
                    V.rect(bx, by, 16 * k * p["hp"] / p["max"], 1.2, (230, 80, 60))
        draw_ship(V, 32, 47 + heave, spec, t, facing=1, sails=True, scale=1.0, rock=rock, smoke=smoke)
        for b in self.balls:
            if self.t < b[4]:
                continue
            f = (self.t - b[4]) / b[5]
            x = b[0] + (b[2] - b[0]) * f
            y = b[1] + (b[3] - b[1]) * f - math.sin(f * math.pi) * 9
            V.disc(x, y, 0.7, (20, 20, 24))
            V.disc(x - (b[2] - b[0]) * 0.03, y + 0.4, 0.5, (130, 130, 130), 0.5)
        for p in self.parts:
            V.disc(p[0], p[1], p[7], p[6], 1 - p[4] / p[5])
        if self.flash > 0:
            for y in range(ry, ry + rh):
                cv.px[y][rx:rx + rw] = [mix(c, (255, 220, 160), self.flash * 0.3) for c in cv.px[y][rx:rx + rw]]


# =============================================================================================
# The captain's screens
# =============================================================================================
TABS = ["Market", "Stores", "Bank", "Yard", "Tavern", "Sail"]
DAY_SECS = 0.85
BG = (8, 10, 20)
PBG, PFG, DIMC, GOLD = (16, 18, 34), (222, 222, 234), (140, 144, 172), (240, 210, 120)
SELBG = (236, 196, 120)
HUD_BG, HUD_FG = (12, 12, 22), (226, 226, 236)
GOOD_FG, BAD_FG = (130, 220, 130), (240, 120, 100)
MOODS = {"storm": "storm", "calm": "calm", "derelict": "derelict", "fair": "fair", "pirates": "fight"}


def help_lines():
    return ["TRADEWIND - keys", "",
            "1-6 / Tab        market, stores, bank, yard, tavern, sail",
            "Up / Down        choose a line",
            "Right / Left     buy / sell one (stores: put in / take out)",
            "B / X            buy as many as fit / sell all of it",
            "Enter            a quantity: type digits, A all, Tab buy/sell",
            "Mouse            click a counter or a line (again: Enter)",
            "At sea           Enter hurries the days along",
            "A fight          1 fire   2 run   3 pay (or arrows + Enter)",
            "Esc / P          menu (Q there saves and quits)",
            "V view   ? help", "",
            "Buy where a thing is made, sell where it is wanted. Every",
            "sale moves the price; prices drift back day by day. The",
            "tavern hears of shortages and festivals - not always truly.",
            "Sunpowder is contraband in Kingshaven (customs!).",
            "The season ends on its last day: your worth is the score."]


def layout(cols, rows):
    body = rows - 2
    if cols >= 116 and rows >= 26:
        pw = clamp(cols * 2 // 5, 58, 68)
        return True, (0, 1, cols - pw, body), (cols - pw, 1, pw, body)
    ph = 14 if body < 26 else min(18, body - 10)
    return False, (0, 1, cols, body - ph), (0, 1 + body - ph, cols, ph)


class Panel:
    def __init__(self, cv, x, y, w, h, hot):
        self.cv, self.x, self.y, self.w, self.h, self.hot = cv, x, y, w, h, hot
        for r in range(h):
            cv.put(x, y + r, " " * w, PFG, PBG)

    def put(self, r, text, fg=PFG, bg=PBG, col=1, action=None, full=False):
        if not 0 <= r < self.h:
            return
        room = self.w - col - 1
        text = text[:max(0, room)]
        if full:
            text = text.ljust(room)
        self.cv.put(self.x + col, self.y + r, text, fg, bg)
        if action is not None:
            self.hot.append((self.y + r, self.x, self.x + self.w, action))

    def row(self, r, text, selected, action, fg=PFG):
        if selected:
            self.put(r, (" " + text), (16, 14, 20), SELBG, col=1, action=action, full=True)
        else:
            self.put(r, " " + text, fg, PBG, col=1, action=action)


def wrap(text, w):
    out, line = [], ""
    for word in text.split():
        if len(line) + len(word) + 1 > w:
            out.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    if line:
        out.append(line)
    return out


class Captain:
    """One season on screen: the counters in port, the voyage on the map, events, fights and the ledger."""

    def __init__(self, S, auto=False):
        self.S, self.auto = S, auto
        self.state = "over" if S.over else "voyage" if S.trip else "port"
        self.tab, self.sel = 0, [0] * len(TABS)
        self.dialog = None
        self.msg, self.msg_c = "Welcome to %s - %s." % (HARB[S.port]["name"], HARB[S.port]["blurb"]), PFG
        self.t = self.vt = 0.0
        self.hurry = False
        self.event = self.fight = None
        self.fsel = 0
        self.after = "voyage"
        self.scene = SeaScene()
        self.paused = self.help = False
        self.wake = deque(maxlen=26)
        self.hot = []
        self.result = None
        self.recorded = False
        self.storm_until = -1.0
        self.plan, self.plan_t, self.shown = [], 0.0, None
        self.wait = 0.0
        self.note = ""

    def sfx(self, name, vol=1.0):
        SND.play(name, vol=vol)

    def say(self, text, c=PFG):
        self.msg, self.msg_c = text, c

    # --- rows of the counters ------------------------------------------------------------------
    def sail_rows(self):
        S = self.S
        return sorted([d for d in range(NH) if d != S.port], key=lambda d: (S.days_to(d), d)) + ["retire"]

    def nrows(self):
        return [NG, NG, 4, 5, 2, NH][self.tab]

    # --- keys ----------------------------------------------------------------------------------
    def key(self, k):
        if self.help:
            self.help = False
            return
        if self.paused:
            a = shared_key(k, True)
            if a == "resume":
                self.paused = False
            elif a == "help":
                self.help = True
            elif a == "sound":
                if SND.toggle():
                    self.sfx("sound_on")
            elif a == "quit":
                if self.fight and not self.fight.done:
                    self.note = "finish the fight first"
                else:
                    if not self.S.over and not self.auto:
                        save_season(self.S)
                    self.result = "quit"
            return
        if self.dialog:
            self.dialog_key(k)
            return
        a = shared_key(k, False, pause_keys=("esc", "p"))
        if a == "pause":
            self.paused, self.note = True, ""
            self.sfx("pause")
            return
        if a == "help":
            self.help = True
            return
        if a == "view":
            return
        if self.state == "port":
            self.port_key(k)
        elif self.state == "voyage":
            if k in ("enter", " "):
                self.hurry = not self.hurry
        elif self.state == "event":
            self.event_key(k)
        elif self.state == "over":
            if k in ("enter", " ", "q") and self.t > 0.8:
                self.result = "done"

    def port_key(self, k):
        S = self.S
        if k in "123456" and len(k) == 1:
            self.tab = int(k) - 1
            self.sfx("menu")
            return
        if k in ("tab", "backtab"):
            self.tab = (self.tab + (1 if k == "tab" else -1)) % len(TABS)
            self.sfx("menu")
            return
        n = self.nrows()
        r = self.sel[self.tab] = min(self.sel[self.tab], n - 1)
        if k in ("up", "w"):
            self.sel[self.tab] = (r - 1) % n
            self.sfx("menu")
        elif k in ("down", "s"):
            self.sel[self.tab] = (r + 1) % n
            self.sfx("menu")
        elif k in ("enter", " "):
            self.activate(r)
        elif self.tab == 0 and k in ("right", "d", "+", "=", "left", "a", "-", "b", "x"):
            buy = k in ("right", "d", "+", "=", "b")
            amount = 10 ** 6 if k in ("b", "x") else 1
            self.trade(r, buy, amount)
        elif self.tab == 1 and k in ("right", "d", "left", "a", "b", "x"):
            self.stow(r, k in ("right", "d", "b"), 10 ** 6 if k in ("b", "x") else 1)

    def trade(self, g, buy, n):
        S = self.S
        if g == SUNPOWDER and S.port == HOME:
            self.say("Sunpowder is contraband in Kingshaven.", BAD_FG)
            self.sfx("deny")
            return
        k, tot = S.buy(g, n) if buy else S.sell(g, n)
        if k:
            self.say("%s %d %s for %s gold." % ("Bought" if buy else "Sold", k, GOODS[g], money(tot)), GOOD_FG)
            self.sfx("coins")
        else:
            why = ("the hold is full" if S.used() >= S.hold_cap else "not enough gold") if buy else \
                "you carry no %s" % GOODS[g].lower()
            self.say("Nothing %s: %s." % ("bought" if buy else "sold", why), BAD_FG)
            self.sfx("deny")

    def stow(self, g, inn, n):
        S = self.S
        if not S.can_store():
            self.say("Your warehouse is in Kingshaven.", BAD_FG)
            self.sfx("deny")
            return
        k = S.to_store(g, n) if inn else S.from_store(g, n)
        if k:
            self.say("%d %s %s the warehouse." % (k, GOODS[g], "into" if inn else "out of"), GOOD_FG)
            self.sfx("menu")
        else:
            self.say("Nothing moved.", BAD_FG)
            self.sfx("deny")

    def activate(self, r):
        S = self.S
        if self.tab == 0:
            if r == SUNPOWDER and S.port == HOME:
                self.trade(r, True, 0)
                return
            self.dialog = dict(kind="trade", g=r, mode=0 if S.max_buy(r) or not S.cargo[r] else 1, n=None, typed="")
        elif self.tab == 1:
            if not S.can_store():
                self.stow(r, True, 0)
                return
            self.dialog = dict(kind="store", g=r, mode=0 if S.cargo[r] else 1, n=None, typed="")
        elif self.tab == 2:
            kind = ("deposit", "withdraw", "borrow", "repay")[r]
            if (kind in ("deposit", "withdraw") and not S.has_bank()) or not S.lends():
                self.say("No %s here." % ("bank" if kind in ("deposit", "withdraw") else "lender"), BAD_FG)
                self.sfx("deny")
                return
            self.dialog = dict(kind="money", what=kind, mode=0, n=None, typed="")
        elif self.tab == 3:
            if r == 0:
                k = S.repair()
                self.say(("Repaired %d hull for %s gold." % (k, money(k * S.REPAIR))) if k else
                         "Nothing to repair." if S.hull >= S.hull_max else "Not enough gold.",
                         GOOD_FG if k else BAD_FG)
                self.sfx("upgrade" if k else "deny")
            else:
                kind = ("hold", "guns", "armour", "sails")[r - 1]
                why = S.can_upgrade(kind)
                if why:
                    self.say("%s: %s." % (YARD[kind][0].split("  ")[0].strip(), why), BAD_FG)
                    self.sfx("deny")
                else:
                    c = S.upgrade_cost(kind)
                    S.upgrade(kind)
                    self.say("The yard fits your ship: %s (%s gold)." % (YARD[kind][0].split("  ")[0].strip().lower(),
                                                                         money(c)), GOOD_FG)
                    self.sfx("upgrade")
        elif self.tab == 4:
            if r == 0:
                c = self.round_cost()
                if S.gold < c:
                    self.say("Not enough gold for a round.", BAD_FG)
                    self.sfx("deny")
                    return
                S.gold -= c
                S.make_rumours(exact=True)
                self.say("The whole room drinks to your health.", GOOD_FG)
                self.sfx("coins")
            else:
                S.wait_day()
                self.say("A day in port. Prices move.", PFG)
                self.sfx("menu")
                if S.over:
                    self.end()
        elif self.tab == 5:
            d = self.sail_rows()[r]
            if d == "retire":
                self.dialog = dict(kind="confirm")
                return
            if not S.reachable(d):
                self.say("Too far: the season ends before you would arrive.", BAD_FG)
                self.sfx("deny")
                return
            self.depart(d)

    def round_cost(self):
        return 15 + self.S.day // 4

    def depart(self, d):
        S = self.S
        if S.set_sail(d):
            self.state, self.vt, self.hurry = "voyage", 0.0, self.auto
            self.wake.clear()
            self.sfx("sail")
            self.say("Bound for %s, %d days." % (HARB[d]["name"], S.trip["days"]))

    def dialog_max(self):
        S, d = self.S, self.dialog
        if d["kind"] == "trade":
            return S.max_buy(d["g"]) if d["mode"] == 0 else S.cargo[d["g"]]
        if d["kind"] == "store":
            if d["mode"] == 0:
                return max(0, min(S.cargo[d["g"]], S.STORE_CAP - sum(S.store)))
            return max(0, min(S.store[d["g"]], S.hold_cap - S.used()))
        if d["kind"] == "money":
            return S.money_max(d["what"])
        return 0

    def dialog_n(self):
        d = self.dialog
        mx = self.dialog_max()
        if d["n"] is None:
            d["n"] = mx
        d["n"] = clamp(d["n"], 0, mx)
        return d["n"], mx

    def dialog_key(self, k):
        d = self.dialog
        if d["kind"] == "confirm":
            if k in ("enter", "y"):
                self.dialog = None
                self.S.finish("retired")
                self.end()
            elif k in ("esc", "n", "q"):
                self.dialog = None
            return
        n, mx = self.dialog_n()
        if k == "esc":
            self.dialog = None
        elif len(k) == 1 and k.isdigit():
            d["typed"] = (d["typed"] + k)[-8:]
            d["n"] = int(d["typed"])
        elif k == "backspace":
            d["typed"] = d["typed"][:-1]
            d["n"] = int(d["typed"]) if d["typed"] else 0
        elif k in ("tab", "backtab") and d["kind"] in ("trade", "store"):
            d["mode"] = 1 - d["mode"]
            d["n"], d["typed"] = None, ""
        elif k in ("up", "right", "+", "="):
            d["n"], d["typed"] = n + 1, ""
        elif k in ("down", "left", "-"):
            d["n"], d["typed"] = n - 1, ""
        elif k == "pgup":
            d["n"], d["typed"] = n + (100 if d["kind"] == "money" else 10), ""
        elif k == "pgdn":
            d["n"], d["typed"] = n - (100 if d["kind"] == "money" else 10), ""
        elif k == "a":
            d["n"], d["typed"] = mx, ""
        elif k in ("enter", " "):
            n, mx = self.dialog_n()
            self.dialog = None
            if d["kind"] == "trade":
                if n:
                    self.trade(d["g"], d["mode"] == 0, n)
            elif d["kind"] == "store":
                if n:
                    self.stow(d["g"], d["mode"] == 0, n)
            else:
                moved = self.S.money_move(d["what"], n)
                self.say("%s %s gold." % (d["what"].capitalize(), money(moved)) if moved else "Nothing moved.",
                         GOOD_FG if moved else BAD_FG)
                self.sfx("coins" if moved else "deny")
        if self.dialog:
            self.dialog_n()

    def event_key(self, k):
        f = self.fight
        if self.event.get("kind") == "pirates" and (f is None or not f.done):
            if self.scene.busy():
                return
            n = 3
            if k in ("up", "w"):
                self.fsel = (self.fsel - 1) % n
                self.sfx("menu")
            elif k in ("down", "s"):
                self.fsel = (self.fsel + 1) % n
                self.sfx("menu")
            elif k in ("1", "2", "3", "f", "r"):
                self.fight_act({"1": 0, "2": 1, "3": 2, "f": 0, "r": 1}[k])
            elif k in ("enter", " "):
                self.fight_act(self.fsel)
            return
        if k in ("enter", " ") and not self.scene.busy() and self.wait <= 0:
            self.close_event()

    # --- the voyage, events and the fight -------------------------------------------------------
    def show_event(self, ev, after):
        self.event, self.after = ev, after
        self.fight = None
        self.fsel = 0
        self.scene = SeaScene()
        self.state = "event"
        self.wait = 0.35
        if ev["kind"] == "storm":
            self.storm_until = self.S.day + 1.0
            self.sfx("storm")
            self.sfx("thunder", 0.7)
        elif ev["kind"] == "pirates":
            self.fight = Fight(self.S, ev["fleet"])
            self.sfx("cannon", 0.5)
        else:
            self.sfx("event")

    def fight_act(self, i):
        f = self.fight
        action = ("fire", "flee", "pay")[i]
        shots = f.act(action)
        self.scene.volley(shots, f.fleet)
        if action == "flee" and f.done:
            self.sfx("sail")
        if action == "pay":
            self.sfx("coins")
        if f.done:
            self.wait = 0.6
            if f.result == "won":
                self.sfx("win")
            elif f.result == "sunk":
                self.sfx("sink")

    def close_event(self):
        ev = self.event
        self.event = None
        if self.fight and self.fight.result == "sunk":
            self.fight = None
            self.S.finish("sunk by pirates", sunk=True)
            self.end()
            return
        self.fight = None
        if self.S.over:
            self.end()
        elif self.after == "port" or ev is None:
            self.state = "port"
        else:
            self.state = "voyage"
            if self.S.trip and self.S.trip["done"] >= self.S.trip_total():
                self.make_port()

    def make_port(self):
        S = self.S
        ev = S.arrive()
        self.sfx("bell")
        self.tab = 0
        self.sel = [0] * len(TABS)
        self.say("Welcome to %s - %s." % (HARB[S.port]["name"], HARB[S.port]["blurb"]), GOLD)
        if ev:
            self.show_event(ev, "port")
        elif S.over:
            self.end()
        else:
            self.state = "port"
            if not self.auto:
                save_season(S)

    def end(self):
        self.state, self.t = "over", 0.0
        S = self.S
        if not self.recorded:
            self.recorded = True
            if not self.auto:
                drop_save()
                if S.final["worth"] > 0:
                    self.record = submit(GAME, "%d days" % S.length, S.final["worth"])
            self.sfx("lose" if S.final["sunk"] else "win")

    def update(self, dt):
        if self.paused or self.help:
            return
        self.t += dt
        self.wait -= dt
        S = self.S
        if self.state == "voyage" and S.trip:
            self.vt += dt * (3.2 if self.hurry else 1.0) / DAY_SECS
            while self.vt >= 1 and self.state == "voyage":
                self.vt -= 1
                ev = S.sea_day()
                if S.trip["done"] >= S.trip_total():
                    self.vt = 0.0
                    self.make_port()
                elif ev:
                    self.show_event(ev, "voyage")
        self.scene.update(dt)
        for s in self.scene.take_sounds():
            self.sfx(s, 0.8)
        if self.auto:
            self.autopilot(dt)

    def autopilot(self, dt):
        S = self.S
        self.plan_t -= dt
        if self.plan_t > 0:
            return
        if self.state == "port":
            if not self.plan:
                self.plan = ai_port(S)
                self.shown = None
            a = self.plan[0]
            tab = {"sell": 0, "buy": 0, "money": 2, "yard": 3, "repair": 3, "sail": 5, "retire": 5}[a[0]]
            if self.shown is not a:                        # first show where it happens, then do it
                self.tab, self.shown = tab, a
                if a[0] in ("sell", "buy"):
                    self.sel[0] = a[1]
                elif a[0] == "money":
                    self.sel[2] = ("deposit", "withdraw", "borrow", "repay").index(a[1])
                elif a[0] == "yard":
                    self.sel[3] = 1 + ("hold", "guns", "armour", "sails").index(a[1])
                elif a[0] == "repair":
                    self.sel[3] = 0
                elif a[0] == "sail":
                    self.sel[5] = self.sail_rows().index(a[1])
                else:
                    self.sel[5] = len(self.sail_rows()) - 1
                self.plan_t = 0.5
                return
            self.plan.pop(0)
            self.plan_t = 0.45
            if a[0] == "sail":
                self.depart(a[1])
                self.plan = []
            elif a[0] == "retire":
                S.finish("retired")
                self.end()
            else:
                line = do_action(S, a)
                if line:
                    self.say(line + ".", GOOD_FG)
                    self.sfx("upgrade" if a[0] in ("yard", "repair") else "coins")
        elif self.state == "event":
            if self.scene.busy() or self.wait > 0:
                return
            if self.fight and not self.fight.done:
                c = self.fight.ai_choice()
                self.fsel = ("fire", "flee", "pay").index(c)
                self.fight_act(self.fsel)
                self.plan_t = 0.4
            else:
                self.plan_t = 1.6
                if getattr(self, "_seen", None) is self.event:
                    self._seen = None
                    self.close_event()
                else:
                    self._seen = self.event

    def click(self, col, row):
        for r, c0, c1, action in self.hot:
            if r == row and c0 <= col < c1:
                kind, i = action
                if kind == "tab":
                    self.dialog = None
                    self.tab = i
                    self.sfx("menu")
                elif kind == "row" and not self.dialog:
                    if self.sel[self.tab] == i:
                        self.activate(i)
                    else:
                        self.sel[self.tab] = i
                        self.sfx("menu")
                elif kind == "opt" and not self.scene.busy():
                    if self.fight and not self.fight.done:
                        self.fight_act(i)
                elif kind == "go":
                    self.key("enter")
                return

    # --- drawing -------------------------------------------------------------------------------
    def render(self, cols, rows):
        if cols < 40 or rows < 14:
            raise ValueError("too small")
        S = self.S
        cv = Canvas(cols, rows, BG)
        self.hot = []
        side, (sx, sy, sw, sh), (px_, py_, pw, ph) = layout(cols, rows)
        t = self.t
        if self.state == "voyage":
            self.draw_voyage(cv, 0, 1, cols, rows - 2)
        else:
            if self.state == "event":
                kind = self.event["kind"]
                if kind == "customs":
                    draw_harbour(cv, sx, sy * 2, sw, sh * 2, S.port, t, S)
                else:
                    self.scene.draw(cv, sx, sy * 2, sw, sh * 2, t, MOODS.get(kind, "fair"), S,
                                    self.fight.fleet if self.fight else None)
            elif self.state == "over" and S.final and S.final["sunk"]:
                self.scene.draw(cv, sx, sy * 2, sw, sh * 2, t, "storm", None)
            elif self.state == "port" and self.tab == 5:
                rws = self.sail_rows()
                d = rws[min(self.sel[5], len(rws) - 1)]
                draw_map(cv, sx, sy * 2, sw, sh * 2, t * 0.4, 1.0, path=route(S.port, d) if d != "retire" else None,
                         sel=d if d != "retire" else None, here=S.port)
            else:
                self.draw_port_scene(cv, sx, sy, sw, sh)
            pan = Panel(cv, px_, py_, pw, ph, self.hot)
            if self.state == "port":
                self.draw_port(pan)
            elif self.state == "event":
                self.draw_event(pan)
            else:
                self.draw_over(pan)
        self.draw_hud(cv)
        footer(cv, self.footer_keys())
        if self.dialog:
            self.draw_dialog(cv)
        if self.help:
            overlay(cv, help_lines())
        elif self.paused:
            lines = PAUSE_LINES[:-1] + ["Q                 save the voyage and quit" if not S.over and not self.auto
                                        else PAUSE_LINES[-1]]
            if self.note:
                lines += ["", self.note]
            overlay(cv, lines + ["", SND.label()])
        return cv

    def draw_port_scene(self, cv, sx, sy, sw, sh):
        """The harbour; in a tall space the harbour above and the sea map with your port below."""
        S = self.S
        hh = sh
        if sh * 2 > sw * 0.62 and sh >= 16:
            hh = max(6, min(sh - 6, int(sw * 0.42 / 2)))
        draw_harbour(cv, sx, sy * 2, sw, hh * 2, S.port, self.t, S)
        if hh < sh:
            draw_map(cv, sx, (sy + hh) * 2, sw, (sh - hh) * 2, self.t * 0.4, 1.0, here=S.port, sel=S.port)
            cv.rect(sx, (sy + hh) * 2, sw, 1, (40, 34, 30))

    def footer_keys(self):
        if self.state == "voyage":
            return "Enter %s   Esc menu   ? help" % ("normal speed" if self.hurry else "hurry")
        if self.state == "event":
            if self.fight and not self.fight.done:
                return "1 fire   2 run   3 pay   Up/Down + Enter   Esc menu"
            return "Enter continue   Esc menu   ? help"
        if self.state == "over":
            return "Enter back to the title   ? help"
        if self.dialog:
            return "digits amount   A all   Tab buy/sell   Enter ok   Esc cancel"
        return ["Right buy 1   Left sell 1   B buy max   X sell all   Enter amount   Tab counter   Esc menu",
                "Right put in   Left take out   B all in   X all out   Enter amount   Tab counter",
                "Up/Down choose   Enter amount   Tab counter   Esc menu",
                "Up/Down choose   Enter buy   Tab counter   Esc menu",
                "Up/Down choose   Enter   Tab counter   Esc menu",
                "Up/Down choose   Enter set sail   Tab counter   Esc menu"][self.tab]

    def draw_hud(self, cv):
        S = self.S
        cols = cv.cols
        cv.put(0, 0, " " * cols, HUD_FG, HUD_BG)
        where = HARB[S.port]["name"] if not S.trip else "at sea"
        first = " Day %d/%d  %s " % (S.day, S.length, where)
        cv.put(0, 0, first, (16, 14, 20), (226, 200, 130))
        parts = [("Gold %s" % money(S.gold), GOLD), ("Hold %d/%d" % (S.used(), S.hold_cap), PFG),
                 ("Hull %d/%d" % (S.hull, S.hull_max), BAD_FG if S.hull < S.hull_max * 0.4 else PFG),
                 ("Debt %s" % money(math.ceil(S.debt)), BAD_FG if S.debt > 0 else DIMC),
                 ("Bank %s" % money(S.savings), PFG), ("Worth %s" % money(S.worth()), GOOD_FG)]
        x = len(first) + 1
        for text, c in parts:
            if x + len(text) + 2 > cols:
                break
            cv.put(x, 0, text, c, HUD_BG)
            x += len(text) + 3

    def draw_tabs(self, pan):
        x = 1
        for i, name in enumerate(TABS):
            lab = " %d %s " % (i + 1, name)
            if x + len(lab) > pan.w - 1:
                lab = " %d " % (i + 1) if i != self.tab else lab
            if x + len(lab) > pan.w - 1:
                break
            on = i == self.tab
            pan.cv.put(pan.x + x, pan.y, lab, (16, 14, 20) if on else PFG, SELBG if on else (34, 34, 58))
            pan.hot.append((pan.y, pan.x + x, pan.x + x + len(lab), ("tab", i)))
            x += len(lab) + 1

    def draw_port(self, pan):
        self.draw_tabs(pan)
        [self.p_market, self.p_stores, self.p_bank, self.p_yard, self.p_tavern, self.p_sail][self.tab](pan)
        pan.put(pan.h - 1, self.msg, self.msg_c)

    def p_market(self, pan):
        S, h = self.S, self.S.port
        wide = pan.w >= 60
        head = "%-10s %6s %6s %5s %6s" % ("Good", "Buy", "Sell", "Hold", "Paid") + ("  Best known" if wide else "")
        pan.put(2, head, DIMC)
        sel = self.sel[0]
        for g in range(NG):
            p = S.price(h, g)
            normal = BASE[g]
            trend = "^" if p > S.yesterday[g] * 1.02 else "v" if p < S.yesterday[g] * 0.98 else " "
            line = "%-10s %6s %6s%s%5s %6s" % (GOODS[g], money(S.buy_unit(h, g)), money(S.sell_unit(h, g)), trend,
                                               S.cargo[g] or "-", money(S.paid[g]) if S.cargo[g] else "-")
            if g == SUNPOWDER and h == HOME:
                line = "%-10s %s" % (GOODS[g], "contraband here - customs")
            elif wide:
                best = max((d for d in range(NH) if d != h), key=lambda d: S.est_sell(d, g))
                line += "  %5s %s" % (money(S.est_sell(best, g)), HARB[best]["name"][:max(9, pan.w - len(line) - 10)])
            fg = GOOD_FG if p < normal * 0.72 else GOLD if p > normal * 1.4 else PFG
            if S.fest_k(h, g) > 1:
                fg = (255, 160, 220)
            pan.row(3 + g, line, g == sel, ("row", g), fg)
        pan.put(12, ("Hold %d/%d   cheap here: green   dear: gold   festival: pink" if pan.w >= 66 else
                     "Hold %d/%d   green cheap  gold dear  pink festival") % (S.used(), S.hold_cap), DIMC)

    def p_stores(self, pan):
        S = self.S
        if not S.can_store():
            pan.put(2, "Your warehouse is in Kingshaven (%d of %d used)." % (sum(S.store), S.STORE_CAP), DIMC)
            for g in range(NG):
                if S.store[g]:
                    pan.put(4 + g, "%-10s %5d waiting there" % (GOODS[g], S.store[g]), PFG)
            return
        pan.put(2, "%-10s %6s %10s" % ("Good", "Ship", "Warehouse"), DIMC)
        for g in range(NG):
            pan.row(3 + g, "%-10s %6s %10s" % (GOODS[g], S.cargo[g] or "-", S.store[g] or "-"), g == self.sel[1],
                    ("row", g))
        pan.put(12, "Warehouse %d/%d   hold %d/%d   worth %s" % (sum(S.store), S.STORE_CAP, S.used(), S.hold_cap,
                                                                 money(S.store_value())), DIMC)

    def p_bank(self, pan):
        S = self.S
        bank, lender = S.has_bank(), S.lends()
        if not lender:
            pan.put(2, "No bank here. Kingshaven has the bank;", DIMC)
            pan.put(3, "the moneylender of Blackreef lends dearer.", DIMC)
        rows = [("Deposit", "savings %s, %.1f %% a day" % (money(S.savings), SAVE_RATE * 100), bank),
                ("Withdraw", "up to %s" % money(S.savings), bank),
                ("Borrow", "credit %s, %d %% a day%s" % (money(S.credit()), DEBT_RATE * 100,
                                                       "" if bank else ", he keeps a tenth"), lender),
                ("Repay", "debt %s" % money(math.ceil(S.debt)), lender)]
        top = 5 if not lender else 3
        for i, (a, b, ok) in enumerate(rows):
            pan.row(top + i, "%-9s %s" % (a, b), i == self.sel[2], ("row", i), PFG if ok else DIMC)
        pan.put(top + 5, "Interest on debt is paid every day, at sea too.", DIMC)
        pan.put(top + 6, "Wages: %d hands, %d gold a day." % (S.crew, S.crew * WAGE), DIMC)

    def p_yard(self, pan):
        S = self.S
        lv = HARB[S.port]["yard"]
        pan.put(2, ("A small yard: repairs only." if lv == 1 else "A yard for holds and cannons." if lv == 2 else
                    "A great yard: everything a ship can want."), DIMC)
        rows = [("Repair hull   %d/%d" % (S.hull, S.hull_max), "%d a point (%s)" % (S.REPAIR, money(
            (S.hull_max - S.hull) * S.REPAIR)), S.hull < S.hull_max)]
        for kind in ("hold", "guns", "armour", "sails"):
            label, need, top = YARD[kind]
            why = S.can_upgrade(kind)
            now = {"hold": "%d" % S.hold_cap, "guns": "%d" % S.guns, "armour": "%d/4" % S.armour,
                   "sails": "%d/4" % S.sails}[kind]
            rows.append(("%-22s %5s" % (label, now), why or "%s gold" % money(S.upgrade_cost(kind)), not why))
        for i, (a, b, ok) in enumerate(rows):
            pan.row(3 + i, "%s  %s" % (a, b), i == self.sel[3], ("row", i), PFG if ok else DIMC)
        pan.put(9, "Cannons need hands: each costs %d gold a day." % (2 * WAGE), DIMC)
        pan.put(10, "Better sails shorten every voyage.", DIMC)

    def p_tavern(self, pan):
        S = self.S
        pan.put(2, "Overheard in the %s:" % ("Salted Gull", "Crown & Anchor", "Pepper Pot", "Glass Slipper",
                                            "Bearskin", "Teahouse", "Rusty Pick", "Paper Moon", "Drowned Rat")[S.port],
                DIMC)
        r = 3
        for rum in S.rumours[:5]:
            for line in wrap(rum, pan.w - 5):
                if r < pan.h - 4:
                    pan.put(r, "  " + line, PFG)
                    r += 1
        r = max(r + 1, pan.h - 4)
        pan.row(pan.h - 4, "Buy a round (%d gold): hear a price" % self.round_cost(), self.sel[4] == 0, ("row", 0))
        pan.row(pan.h - 3, "Wait a day in port (wages %d)" % (S.crew * WAGE), self.sel[4] == 1, ("row", 1))

    def p_sail(self, pan):
        S = self.S
        rws = self.sail_rows()
        top = 2
        room = pan.h - 4
        sel = min(self.sel[5], len(rws) - 1)
        first = clamp(sel - room + 2, 0, max(0, len(rws) - room))
        for i, d in enumerate(rws[first:first + room]):
            j = first + i
            if d == "retire":
                pan.row(top + i, "Retire - end the season now", j == sel, ("row", j), GOLD)
                continue
            days = S.days_to(d)
            ok = S.reachable(d)
            danger = "!" * int(round(HARB[d]["danger"]))
            best = max(range(NG), key=lambda g: (S.est_sell(d, g) - S.paid[g]) * (1 if S.cargo[g] else 0))
            tip = ("%s %s" % (GOODS[best], money(S.est_sell(d, best)))) if S.cargo[best] else ""
            line = "%-11s %2d days %-3s %s" % (HARB[d]["name"], days, danger, tip if ok else "(too far)")
            pan.row(top + i, line, j == sel, ("row", j), PFG if ok else DIMC)
        pan.put(pan.h - 2, "%d days left in the season.   ! = pirates seen" % (S.length - S.day), DIMC)

    def draw_event(self, pan):
        ev, f = self.event, self.fight
        pan.put(0, ev["title"], GOLD)
        r = 2
        if f:
            S = self.S
            pan.put(1, "Round %d   your hull %d/%d   %d cannons" % (f.round + 1, max(0, S.hull), S.hull_max, S.guns),
                    BAD_FG if S.hull < S.hull_max * 0.35 else PFG)
            for i, p in enumerate(f.fleet):
                st = "sinking" if p["hp"] <= 0 else "hull %d/%d, %d guns" % (p["hp"], p["max"], p["guns"])
                pan.put(2 + i, "  %s %d: %s" % ("Sloop" if p["max"] < 34 else "Brigantine", i + 1, st),
                        DIMC if p["hp"] <= 0 else PFG)
            r = 3 + len(f.fleet)
            lines = f.lines or ev["lines"]
        else:
            lines = ev["lines"]
        for line in lines:
            for w in wrap(line, pan.w - 4):
                pan.put(r, w, PFG)
                r += 1
        r += 1
        if f and not f.done:
            if self.scene.busy():
                pan.put(r, "...", DIMC)
                return
            opts = ["1 Fire a broadside", "2 Run for it  (%d %% chance)" % int(f.flee_chance() * 100),
                    "3 Pay them off  (%s gold)" % money(f.tribute())]
            for i, o in enumerate(opts):
                pan.row(min(pan.h - 1, r + i), o, i == self.fsel, ("opt", i))
        elif not self.scene.busy():
            pan.put(min(pan.h - 1, r), "Enter: %s" % ("go ashore" if self.after == "port" else "sail on"), GOLD,
                    action=("go", 0))

    def draw_over(self, pan):
        S, F = self.S, self.S.final
        pan.put(0, "THE SEASON IS OVER" if not F["sunk"] else "LOST AT SEA", GOLD)
        pan.put(1, "Day %d of %d: %s." % (S.day, S.length, S.reason), DIMC)
        rows = [("Cargo sold at the end", F["sold"]), ("Gold", F["gold"]), ("Savings", F["savings"]),
                ("Warehouse", F["store"]), ("Your ship (half its fittings)", F["ship"]), ("Debt", -F["debt"])]
        for i, (a, v) in enumerate(rows):
            pan.put(3 + i, "%-30s %10s" % (a, money(v)), BAD_FG if v < 0 else PFG)
        pan.put(10, "%-30s %10s" % ("Net worth", money(F["worth"])), GOLD)
        pan.put(11, "Rank: %s" % F["rank"], GOOD_FG)
        st = S.stats
        pan.put(12, "%d voyages, %d storms, pirates %d (won %d)" % (st["voyages"], st["storms"], st["pirates"],
                                                                   st["won"]), DIMC)
        if getattr(self, "record", False):
            pan.put(13, "A new record for %d days!" % S.length, GOLD)

    def draw_dialog(self, cv):
        S, d = self.S, self.dialog
        if d["kind"] == "confirm":
            lines = ["End the season now?", "", "Everything aboard is sold here and", "your worth is counted.", "",
                     "Enter yes   Esc no"]
        else:
            n, mx = self.dialog_n()
            if d["kind"] == "trade":
                g = d["g"]
                verb = ("BUY", "SELL")[d["mode"]]
                k, tot = S.quote(g, n, d["mode"] == 0)
                lines = ["%s %s" % (verb, GOODS[g]), "", "how many: %s%s" % (n, "_" if d["typed"] else ""),
                         "%s: %s gold" % ("cost" if d["mode"] == 0 else "you get", money(tot)),
                         "at most %d" % mx]
            elif d["kind"] == "store":
                lines = ["%s %s" % (("INTO THE WAREHOUSE", "BACK ABOARD")[d["mode"]], GOODS[d["g"]]), "",
                         "how many: %s%s" % (n, "_" if d["typed"] else ""), "at most %d" % mx]
            else:
                lines = [d["what"].upper(), "", "amount: %s%s" % (money(n), "_" if d["typed"] else ""),
                         "at most %s" % money(mx)]
            lines += ["", "digits / Up Down / A all", ("Tab %s   " % ("sell" if d["mode"] == 0 else "buy")
                                                     if d["kind"] == "trade" else "Tab other way   " if d["kind"] == "store"
                                                     else "") + "Enter ok   Esc cancel"]
        overlay(cv, lines, bg=(30, 28, 54))

    def draw_voyage(self, cv, x, row, w, h):
        S = self.S
        t = self.t
        days = S.day + self.vt
        tr = S.trip
        pts = route(tr["src"], tr["dest"])
        f = (tr["done"] + self.vt) / max(1, self.S.trip_total())
        wx, wy, hd = along(pts, f)
        if not self.wake or math.hypot(self.wake[-1][0] - wx, self.wake[-1][1] - wy) > 0.006:
            self.wake.append((wx, wy))
        rain = 1.0 if days < self.storm_until else 0.0
        clouds = [((0.2 + 0.31 * i + days * 0.05) % 1.9 - 0.15, 0.15 + 0.23 * i % 0.8, 0.07 + 0.02 * (i % 3), rain > 0)
                  for i in range(5)]
        if rain:
            clouds.append((wx + 0.03, wy - 0.02, 0.13, True))
        draw_map(cv, x, row * 2, w, h * 2, t, daylight(days), ships=[(wx, wy, hd, (60, 120, 220), list(self.wake))],
                 path=pts, sel=tr["dest"], here=None, clouds=clouds, rain=rain)
        left = max(0, self.S.trip_total() - tr["done"])
        txt = " Bound for %s - %d day%s to go%s " % (HARB[tr["dest"]]["name"], left, "s" * (left != 1),
                                                     "   >> hurrying" if self.hurry else "")
        cv.put(max(0, (w - len(txt)) // 2), row + h - 1, txt, (16, 14, 20), (226, 200, 130))


# =============================================================================================
# Title, auto mode, play
# =============================================================================================
class TitleDemo:
    """Merchant ships plying the isles on the sea map, the day turning slowly."""

    def __init__(self):
        self.t = 0.0
        self.rnd = random.Random(5)
        self.ships = [self.new_ship(i) for i in range(5)]

    def new_ship(self, i, src=None):
        a = self.rnd.randrange(NH) if src is None else src
        b = self.rnd.choice([d for d in range(NH) if d != a])
        return dict(a=a, b=b, f=self.rnd.random() if src is None else 0.0, v=self.rnd.uniform(0.05, 0.09),
                    col=((60, 120, 220), (220, 70, 60), (70, 180, 110), (230, 190, 70), (40, 40, 40))[i % 5],
                    wake=deque(maxlen=18), i=i)

    def scene(self, cols, rows, dt):
        if cols < 16 or rows < 6:
            raise ValueError("too small for the map")
        self.t += dt
        ships = []
        for k, s in enumerate(self.ships):
            pts = route(s["a"], s["b"])
            s["f"] += dt * s["v"] / max(0.2, path_len(pts))
            if s["f"] >= 1:
                s = self.ships[k] = self.new_ship(s["i"], s["b"])
                pts = route(s["a"], s["b"])
            x, y, hd = along(pts, s["f"])
            if not s["wake"] or math.hypot(s["wake"][-1][0] - x, s["wake"][-1][1] - y) > 0.008:
                s["wake"].append((x, y))
            ships.append((x, y, hd, s["col"], list(s["wake"])))
        cv = Canvas(cols, rows, BG)
        light = 0.55 + 0.45 * (0.5 + 0.5 * math.cos(self.t / 40.0))
        clouds = [((0.1 + 0.37 * i + self.t * 0.012) % 1.9 - 0.15, 0.12 + (0.27 * i) % 0.8, 0.06 + 0.02 * (i % 3), False)
                  for i in range(4)]
        draw_map(cv, 0, 0, cols, rows * 2, self.t, light, ships=ships, clouds=clouds, labels=False)
        return cv


def best_line():
    rec = load_scores().get(GAME, {})
    parts = ["%d days %s" % (L, money(rec["%d days" % L])) for L in LENGTHS if "%d days" % L in rec]
    return ("best worth: " + "   ".join(parts)) if parts else None


def menu_items(saved):
    items = []
    if saved:
        items.append("Continue       day %d of %d, %s" % (saved.day, saved.length,
                                                        "at sea" if saved.trip else "in " + HARB[saved.port]["name"]))
    items += ["Short season    60 days", "Season         120 days", "Long season    240 days",
              "%-14s a merchant sails a season" % AUTO_LABEL]
    return items


def render_menu(demo, cols, rows, sel, dt, help_, saved):
    cv = demo.scene(cols, rows, dt)
    title_screen(cv, "TRADEWIND", "a merchant's season among nine harbours", menu_items(saved), sel, best_line(),
                 extra=["", "Buy cheap, sell dear; storms, pirates, rumours.", "Your worth at the season's end counts."],
                 keys="Up/Down choose   Enter start   M %s   ? help   Esc back" % SND.label().lower(),
                 help_lines=help_lines(), show_help=help_)
    return cv


def too_small(term):
    term.write("\x1b[0m\x1b[2J\x1b[HPlease make the window larger (%dx%d)." % (MIN_COLS, MIN_ROWS))


def take_mouse(term):
    f = getattr(term, "take_mouse", None)
    return f() if f else []


def run_captain(term, cap, auto=None):
    last = time.time()
    over_at = None
    while True:
        now = time.time()
        dt = min(0.1, now - last)
        last = now
        for k in term.keys(0):
            if auto is not None:
                a = auto.key(k)
                if a == "stop":
                    return
                if a == "sound" and SND.toggle():
                    SND.play("sound_on")
                continue
            cap.key(k)
        for kind, col, row in take_mouse(term):
            if kind == "left" and auto is None and not cap.paused:
                cap.click(col, row)
        cap.update(auto.scale(dt) if auto is not None else dt)
        if cap.result:
            return cap.result
        if auto is not None and cap.state == "over":
            over_at = over_at or now
            if now - over_at > 6 and not auto.paused:
                return "done"
        cols, rows = term.size()
        if cols < MIN_COLS or rows < MIN_ROWS:
            too_small(term)
            time.sleep(0.2)
            continue
        cv = cap.render(cols, rows)
        if auto is not None:
            auto.banner(cv, extra="day %d" % cap.S.day)
        term.write(cv.emit())
        time.sleep(max(0, 1 / 30 - (time.time() - now)))


def run_auto(term):
    auto = AutoMode()
    k = 0
    while True:
        S = Season(LENGTHS[k % 3], seed=None)
        k += 1
        if run_captain(term, Captain(S, auto=True), auto) is None:
            return


def main():
    with MouseTerminal() as term:
        demo = TitleDemo()
        saved = load_season()
        if saved and saved.over:
            saved = None
        sel, help_ = 0 if saved else 1, False
        last = time.time()
        while True:
            now = time.time()
            items = menu_items(saved)
            cols, rows = term.size()
            if cols < MIN_COLS or rows < MIN_ROWS:
                too_small(term)
                if any(k in ("q", "esc") for k in term.keys(0.3)):
                    return
                last = time.time()
                continue
            term.write(render_menu(demo, cols, rows, sel, min(0.1, now - last), help_, saved).emit())
            last = now
            go = False
            take_mouse(term)
            for k in term.keys(max(0.0, 1 / 30 - (time.time() - now))):
                if help_:
                    help_ = False
                    continue
                if k == "?":
                    help_ = True
                elif k in ("q", "esc"):
                    return
                elif k in ("up", "w"):
                    sel = (sel - 1) % len(items)
                    SND.play("menu")
                elif k in ("down", "s"):
                    sel = (sel + 1) % len(items)
                    SND.play("menu")
                elif k == "m":
                    if SND.toggle():
                        SND.play("sound_on")
                elif k == "v":
                    arcadekit.cycle_view()
                elif k in ("enter", " "):
                    SND.play("start")
                    go = True
            if go:
                i = sel - (1 if saved else 0)
                if i == -1:
                    run_captain(term, Captain(saved))
                elif i == 3:
                    run_auto(term)
                else:
                    drop_save()
                    run_captain(term, Captain(Season(LENGTHS[i])))
                saved = load_season()
                if saved and saved.over:
                    saved = None
                sel = min(sel, len(menu_items(saved)) - 1)
                last = time.time()


# =============================================================================================
# Self-test:  python3 tradewind.py --selftest
# =============================================================================================
class FakeTerm:
    def __init__(self, script, size=(100, 32)):
        self.script = sorted(script, key=lambda s: s[0])
        self.t0 = time.time()
        self.cols_rows = size
        self.frames = 0
        self.kitty = False

    def keys(self, timeout=0.0):
        now = time.time() - self.t0
        out = [k for t, k in self.script if t <= now]
        self.script = [(t, k) for t, k in self.script if t > now]
        return out

    def take_mouse(self):
        return []

    def size(self):
        return self.cols_rows

    def write(self, s):
        self.frames += 1


def screenshot(cols=100, rows=32):
    quiet, SND.enabled = SND.enabled, False
    try:
        S = Season(120, seed=7)
        for d in (5, 1, 3):
            S.set_sail(d)
            while S.trip:
                S.sea_day()
                if S.trip and S.trip["done"] >= S.trip_total():
                    S.arrive()
            for a in ai_port(S):
                if a[0] not in ("sail", "retire"):
                    do_action(S, a)
        S.trip = None
        S.port = HOME
        S.look()
        S.gold += 900
        k, tot = S.buy(2, 12)
        cap = Captain(S)
        cap.sel[0] = 4
        cap.say("Bought %d Tea for %s gold." % (k, money(tot)), GOOD_FG)
        cap.update(1.3)
        cv = cap.render(cols, rows)
    finally:
        SND.enabled = quiet
    return cv


def selftest():
    import tempfile
    t0 = time.time()
    global SAVE_PATH
    tmp = tempfile.mkdtemp()
    arcadekit.SCORES_PATH = os.path.join(tmp, "scores.json")
    arcadekit.SETTINGS_PATH = os.path.join(tmp, "settings.json")
    SAVE_PATH = os.path.join(tmp, "save.json")
    SND.enabled = False
    # buying raises the price, selling lowers it; no overspending, no overfilling
    S = Season(120, seed=1)
    p0 = S.price(HOME, 0)
    k, tot = S.buy(0, 50)
    assert k == 50 and S.price(HOME, 0) > p0 and S.gold == 600 - tot, (k, tot, S.gold)
    q0 = S.price(HOME, 0)
    S.sell(0, 20)
    assert S.price(HOME, 0) < q0 and S.cargo[0] == 30
    S.gold = 10 ** 7
    k, _ = S.buy(1, 10 ** 6)
    assert S.used() == S.hold_cap and k == S.hold_cap - 30, (k, S.used())
    S = Season(120, seed=2)
    S.gold = 50
    k, tot = S.buy(6, 10)
    assert k == 0 and S.gold == 50
    k, tot = S.buy(0, 1000)
    assert S.gold >= 0 and tot <= 50 and k > 0
    assert S.buy(SUNPOWDER, 5) == (0, 0), "contraband bought in Kingshaven"
    # interest, wages, the bank
    S = Season(120, seed=3)
    d0, g0 = S.debt, S.gold
    S.tick()
    assert abs(S.debt - d0 * 1.01) < 1e-6 and S.gold == g0 - S.crew * WAGE
    assert S.money_move("deposit", 300) == 300 and S.gold == g0 - S.crew - 300 and S.savings == 300
    S2 = Season(120, seed=3)
    S2.port = 3
    assert S2.money_move("deposit", 100) == 0 and S2.money_move("borrow", 100) == 0, "a bank where there is none"
    S2.port = 8
    debt = S2.debt
    assert S2.money_move("borrow", 100) == 100 and abs(S2.debt - debt - 110) < 1e-6, "the moneylender's tenth"
    S2.gold = 0
    S2.debt = 0
    for _ in range(5):
        S2.tick()
    assert S2.gold == 0 and S2.debt > 0, "unpaid wages go on the slate"
    # the yard
    S = Season(120, seed=4)
    S.gold = 10 ** 6
    cap0 = S.hold_cap
    assert S.upgrade("hold") and S.hold_cap == cap0 + 40
    S.port = 1
    assert not S.upgrade("guns") and S.can_upgrade("guns") == "not at this yard"
    S.hull = 50
    assert S.repair() == S.hull_max - 50 and S.hull == S.hull_max
    # routes go round the islands and voyages take days
    for a in range(NH):
        for b in range(NH):
            if a != b:
                pts = route(a, b)
                for i in range(len(pts) - 1):
                    for k in range(21):
                        x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k / 20
                        y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k / 20
                        assert base_h(x, y)[0] < 0.05, ("route over land", a, b)
    # voyages with fixed seeds give the same events; every kind of event shows up
    kinds = {}
    for seed in range(60):
        S = Season(240, seed=seed)
        S.set_sail(8)
        log = []
        while S.trip and S.trip["done"] < S.trip_total():
            ev = S.sea_day()
            if ev:
                kinds[ev["kind"]] = kinds.get(ev["kind"], 0) + 1
                log.append(ev["kind"])
                if ev["kind"] == "pirates":
                    break
        S2 = Season(240, seed=seed)
        S2.set_sail(8)
        log2 = []
        while S2.trip and S2.trip["done"] < S2.trip_total():
            ev = S2.sea_day()
            if ev:
                log2.append(ev["kind"])
                if ev["kind"] == "pirates":
                    break
        assert log == log2, "events not repeatable"
    for kind in ("pirates", "storm"):
        assert kinds.get(kind), (kind, kinds)
    # customs in Kingshaven
    found = 0
    for seed in range(20):
        S = Season(120, seed=seed)
        S.port = 8
        S.buy(SUNPOWDER, 3)
        S.set_sail(HOME)
        S.trip["done"] = S.trip_total()
        ev = S.arrive()
        if ev:
            found += 1
            assert S.cargo[SUNPOWDER] == 0
    assert 3 <= found <= 18, found
    # fights: firing wins against a weak sloop, paying ends it, a strong fleet can sink you
    S = Season(120, seed=5)
    S.guns = 8
    f = Fight(S, [dict(hp=10, max=10, guns=1)])
    while not f.done:
        f.act("fire")
    assert f.result == "won" and S.gold > 600
    S = Season(120, seed=6)
    f = Fight(S, [dict(hp=40, max=40, guns=4)])
    g0 = S.gold
    f.act("pay")
    assert f.result == "paid" and S.gold < g0
    S = Season(120, seed=7)
    S.guns = 1
    f = Fight(S, [dict(hp=200, max=200, guns=12) for _ in range(3)])
    while not f.done:
        f.act("fire")
    assert f.result == "sunk" and S.hull == 0
    S.finish("sunk by pirates", sunk=True)
    assert S.over and S.final["sunk"] and S.final["sold"] == 0
    fled = 0
    for seed in range(40):
        S = Season(120, seed=seed)
        f = Fight(S, [dict(hp=30, max=30, guns=3)])
        f.act("flee")
        fled += f.result == "fled"
    assert 4 <= fled <= 25, fled
    # the AI ends seasons richer than it began, and the season really ends
    richer = 0
    for seed in range(6):
        S = ai_season(Season(60, seed=seed))
        assert S.over and S.day <= S.length
        richer += S.final["worth"] > S.stats["start"]
    assert richer >= 5, richer
    # saving and loading give the same season
    S = Season(120, seed=8)
    S.buy(2, 10)
    S.set_sail(3)
    S.sea_day()
    save_season(S)
    L = load_season()
    assert L.to_dict() == S.to_dict()
    a, b = L.sea_day(), S.sea_day()
    assert (a or {}).get("kind") == (b or {}).get("kind") and L.day == S.day
    drop_save()
    # pictures at every size: title, market, map, every counter, event, fight, pause, help, the end
    for cols, rows in ((60, 22), (100, 32), (180, 50), (255, 80)):
        d = TitleDemo()
        for i in range(5):
            d.scene(cols, rows, 0.1)
        for sel in range(5):
            render_menu(d, cols, rows, sel, 0.05, sel == 3, Season(120, seed=1) if sel % 2 else None).emit()
        S = Season(120, seed=9)
        cap = Captain(S)
        for tab in range(6):
            cap.tab = tab
            cap.render(cols, rows).emit()
        cap.tab = 0
        cap.activate(2)
        cap.render(cols, rows).emit()
        cap.dialog = None
        cap.paused = True
        cap.render(cols, rows).emit()
        cap.paused, cap.help = False, True
        cap.render(cols, rows).emit()
        cap.help = False
        cap.depart(3)
        cap.update(0.3)
        cap.render(cols, rows).emit()
        for ev in (S.storm(), dict(kind="calm", title="BECALMED", lines=["x"]), S.derelict(),
                   dict(kind="customs", title="CUSTOMS", lines=["y"])):
            cap.show_event(ev, "voyage")
            cap.render(cols, rows).emit()
        cap.show_event(S.pirates(2.0), "voyage")
        cap.fight_act(0)
        for i in range(10):
            cap.update(0.1)
            cap.render(cols, rows).emit()
        S.finish("retired")
        cap.recorded = True                 # (a picture test, not a game: no record)
        cap.end()
        cap.render(cols, rows).emit()
    cap = Captain(Season(120, seed=10))
    cap.render(255, 80)
    t1 = time.time()
    for i in range(10):
        cap.t += 0.05
        cap.render(255, 80)
    ms_port = (time.time() - t1) * 100
    cap.depart(4)
    for i in range(40):                     # (the map and its light levels are built once per size)
        cap.update(0.05)
        cap.render(255, 80)
    t1 = time.time()
    for i in range(10):
        cap.update(0.05)
        cap.render(255, 80)
    ms_map = (time.time() - t1) * 100
    try:
        TitleDemo().scene(10, 4, 0.1)
        raise AssertionError("a tiny scene should refuse")
    except ValueError:
        pass
    screenshot(100, 32).emit()
    # a real play loop: buy, open a dialog, sail, hurry, quit (it saves)
    term = FakeTerm([(0.05, "down"), (0.1, "right"), (0.15, "right"), (0.2, "enter"), (0.25, "5"), (0.3, "enter"),
                     (0.35, "6"), (0.4, "enter"), (0.45, "enter"), (1.2, "esc"), (1.3, "q")])
    S = Season(120, seed=11)
    res = run_captain(term, Captain(S))
    assert res == "quit" and term.frames > 5 and S.cargo[1] >= 2, (res, S.cargo)
    assert os.path.exists(SAVE_PATH) and load_season().cargo == S.cargo
    drop_save()
    # auto mode runs, can be sped up and stopped
    term = FakeTerm([(0.1, "+"), (0.2, "+"), (0.3, "+"), (0.6, " "), (0.7, "?"), (0.8, "x"), (0.9, " "), (2.0, "esc")])
    run_auto(term)
    assert term.frames > 10 and not term.script
    # a whole auto season through the screens (fast)
    cap = Captain(Season(60, seed=12), auto=True)
    n = 0
    while cap.state != "over" and n < 60000:
        cap.update(0.12)
        n += 1
        if n % 500 == 0:
            cap.render(100, 32)
    assert cap.state == "over" and cap.S.final["worth"] != 0, (cap.state, cap.S.day)
    assert not os.path.exists(arcadekit.SCORES_PATH), "a score was written without a game"
    # a played game that ends records its worth
    S = Season(60, seed=13)
    cap = Captain(S)
    cap.dialog = dict(kind="confirm")
    cap.dialog_key("enter")
    assert cap.state == "over" and load_scores().get(GAME, {}).get("60 days") == S.final["worth"]
    print("Self-test ok: prices move with trade, gold and hold limits, contraband, interest and wages, bank and "
          "moneylender, yard, %d routes clear of land, repeatable voyages %s, customs %d/20, fights won/paid/sunk, "
          "AI richer %d/6, save and load, screens at four sizes, draw at 255x80: port %.1f ms, map %.1f ms, play loop, "
          "auto mode, an auto season to the end, records (%.1fs)" % (NH * (NH - 1), dict(sorted(kinds.items())), found,
                                                                    richer, ms_port, ms_map, time.time() - t0))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        main()
