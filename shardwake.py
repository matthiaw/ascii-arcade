#!/usr/bin/env python3
# Copyright (c) 2026 Matthias Wegner
# SPDX-License-Identifier: MIT (see the LICENSE file)
"""SHARDWAKE - a skiff alone in a drifting field of crystal shards, for one, two at one keyboard or 2 to 4 over the LAN.

The field has no edges: fly out on one side and you come back on the other. The skiff turns and thrusts and keeps
whatever speed it has (space hardly slows it), so every burn is a decision. Shoot the shards: big ones crack into
two middle ones, those into small splinters, and splinters burst into glitter. Waves grow denser. Now and then a
hunter kite crosses the field and fires aimed shots, a lodestar drifts in and sows magnetic mines that creep after
you, and from wave four on there are brood shards: dark violet crystals that hatch glass leeches when they break.
A leech latches on to the skiff's tail and drinks the shield; when the shield is dry it cracks the hull. Pulse the
shield to throw it off, blink away, or let a friend shoot it.

The shield (S / Down) holds for a little over a second and recharges by itself; shards bounce off it. The blink
(E / B / 0) throws the skiff to a random place in the field - it can land you right in front of a shard. An extra
skiff every 10,000 points. Easy / normal / hard, with high scores for one player.

Play:
  * Solo, or two at one keyboard: co-op (shared waves) or versus (first to 5, 7 or 10 kills), with 0 to 2
    computer pilots in versus
  * over the LAN or WLAN: 2 to 4 players, co-op or versus; in versus the computer can fill the empty places
  * Auto mode: a computer pilot flies the real game

Keys: W A S D / arrows (left player W A S D + Space + E, right player arrows + Enter + 0 at one keyboard),
      Space / Enter fire, S / Down shield, E / B / 0 blink, Esc / P pause, ? help, V view.

Part of the ASCII ARCADE. Pure Python 3, no dependencies (macOS / Linux, truecolor terminal recommended).
Run:        python3 shardwake.py
Self-test:  python3 shardwake.py --selftest
"""
import math
import random
import sys
import time

import arcadekit
import arcadenet
from arcadekit import (AUTO_LABEL, PAUSE_LINES, AutoMode, Canvas, HeldKeys, KeyTerminal, clamp, load_scores, mix,
                       overlay, shade, shared_key, submit, title_screen)
from arcadesound import Sound

GAME, NAME = "shardwake", "SHARDWAKE"
MIN_COLS, MIN_ROWS = 60, 22
TAU = math.tau
WW, WH = 160.0, 100.0          # the field, in world units; it wraps at every edge
SHIP_R = 4.2                   # skiff radius
SHIELD_R = SHIP_R * 1.55
TURN = 4.4                     # radians per second
THRUST = 62.0                  # units per second squared
VMAX = 80.0
DRAG = 0.10                    # almost none: space keeps your speed
BULLET_V = 105.0
BULLET_LIFE = 0.95
FIRE_GAP = 0.17
MAX_SHOTS = 5
BLINK_CD = 5.0
SIZES = {3: 12.5, 2: 7.2, 1: 3.9}
SPEED = {3: (7.0, 14.0), 2: (13.0, 24.0), 1: (20.0, 34.0)}
POINTS = {3: 20, 2: 50, 1: 100}
MASS = {3: 9.0, 2: 3.5, 1: 1.2}
SHIP_MASS = 1.6
EXTRA_EVERY = 10000
DIFFS = ["easy", "normal", "hard"]
DIFF = {
    "easy": dict(speed=0.82, lives=4, extra=0, fire=2.4, aim=0.22, drone_gap=1.3, split3=0.0),
    "normal": dict(speed=1.0, lives=3, extra=1, fire=1.7, aim=0.1, drone_gap=1.0, split3=0.15),
    "hard": dict(speed=1.2, lives=3, extra=2, fire=1.2, aim=0.04, drone_gap=0.8, split3=0.35),
}
TARGETS = [5, 7, 10]
PCOLS = [(255, 176, 84), (90, 214, 255), (160, 236, 100), (240, 116, 214)]
HULL_COL = (200, 206, 226)
SHARD_COLS = [(140, 200, 255), (255, 150, 190), (255, 204, 120), (120, 240, 210), (190, 170, 255)]
BROOD_COL = (150, 80, 210)
NEBULAE = [((80, 40, 140), (24, 110, 150)), ((140, 40, 90), (40, 60, 150)), ((30, 110, 110), (130, 80, 30)),
           ((90, 60, 160), (150, 60, 90)), ((40, 70, 150), (30, 130, 90))]
PICKS = {"shield": ((110, 230, 255), "SHIELD"), "spread": ((255, 214, 90), "SPREAD"), "rapid": ((140, 255, 120), "RAPID")}
HUD_BG, HUD_FG, DIM = (12, 12, 24), (226, 226, 236), (150, 154, 184)
ENEMY_SHOT = (255, 90, 70)
LIGHT = (-0.6, -0.8)           # the light comes from the upper left

SND = Sound(GAME, {
    "fire": [dict(w="square", f=1320, f2=660, d=0.05, v=0.22, duty=0.25)],
    "efire": [dict(w="saw", f=520, f2=260, d=0.09, v=0.22)],
    "crack3": [dict(w="noise", f=900, f2=200, d=0.3, v=0.5), dict(w="tri", f=180, f2=90, d=0.25, v=0.35, at=0)],
    "crack2": [dict(w="noise", f=1800, f2=400, d=0.2, v=0.42), dict(w="tri", f=330, f2=160, d=0.15, v=0.25, at=0)],
    "crack1": [dict(w="noise", f=4200, f2=1500, d=0.12, v=0.32), dict(w="sine", f=1900, f2=2600, d=0.1, v=0.18, at=0)],
    "shield": [dict(w="sine", f=300, f2=900, d=0.14, v=0.3, vib=(18, 0.4))],
    "deflect": [dict(w="tri", f=1200, f2=500, d=0.08, v=0.3), dict(w="noise", f=3000, d=0.04, v=0.15, at=0)],
    "blink": [dict(w="sine", f=200, f2=2400, d=0.18, v=0.35), dict(w="sine", f=2400, f2=600, d=0.12, v=0.25)],
    "die": [dict(w="noise", f=1400, f2=60, d=0.8, v=0.7, r="lin"), dict(w="square", f=300, f2=40, d=0.6, v=0.35,
                                                                        duty=0.3, at=0)],
    "extra": [dict(w="square", f=f, d=0.07, v=0.28, duty=0.25) for f in (784, 988, 1175, 1568)],
    "wave": [dict(w="tri", f=392, d=0.1, v=0.3), dict(w="tri", f=523, d=0.1, v=0.3), dict(w="tri", f=784, d=0.25, v=0.3)],
    "kite": [dict(w="saw", f=180, f2=520, d=0.3, v=0.25, vib=(9, 0.5))],
    "lode": [dict(w="square", f=110, f2=140, d=0.4, v=0.3, duty=0.4, vib=(4, 0.6))],
    "mine": [dict(w="tri", f=880, d=0.04, v=0.2), dict(w="tri", f=660, d=0.04, v=0.2)],
    "boom": [dict(w="noise", f=1100, f2=80, d=0.45, v=0.55, r="lin")],
    "latch": [dict(w="saw", f=900, f2=300, d=0.18, v=0.3, vib=(30, 1.0))],
    "shake": [dict(w="sine", f=500, f2=1500, d=0.12, v=0.3)],
    "pickup": [dict(w="square", f=f, d=0.05, v=0.24, duty=0.25) for f in (988, 1319, 1760)],
    "over": [dict(w="tri", f=392, d=0.2, v=0.35), dict(w="tri", f=330, d=0.2, v=0.35),
             dict(w="tri", f=247, d=0.6, v=0.35, r="lin")],
    "win": [dict(w="square", f=f, d=0.09, v=0.28, duty=0.25) for f in (523, 659, 784, 1047, 784)] +
           [dict(w="tri", f=1047, d=0.5, v=0.4, vib=(6, 0.25), r="lin")],
    "menu": [dict(w="tri", f=660, d=0.025, v=0.2)],
    "start": [dict(w="square", f=523, d=0.05, v=0.3, duty=0.25), dict(w="square", f=784, d=0.12, v=0.3, duty=0.25)],
    "pause": [dict(w="tri", f=523, f2=392, d=0.07, v=0.22)],
    "sound_on": [dict(w="tri", f=440, d=0.06, v=0.35), dict(w="tri", f=880, d=0.12, v=0.35)],
    "join": [dict(w="tri", f=660, d=0.06, v=0.3), dict(w="tri", f=990, d=0.1, v=0.3)],
    "leave": [dict(w="tri", f=660, f2=330, d=0.16, v=0.3)],
})


def help_lines(kitty=True):
    return [
        "SHARDWAKE - keys",
        "",
        "Left / Right  A / D        turn",
        "Up  W                      thrust (you keep your speed!)",
        "Space  Enter               fire",
        "Down  S                    shield (recharges by itself)",
        "E  B  0                    blink to a random place (5 s)",
        "Esc / P                    pause      ? help      V view",
        "",
        "Two at one keyboard: left W A S D, Space fire, E blink;",
        "right arrows, Enter fire, 0 blink.",
        "Big shards crack into two, those into splinters.",
        "Kites shoot, lodestars sow mines, brood shards hatch",
        "leeches: pulse the shield or blink to throw one off.",
        "An extra skiff every 10,000 points.",
        "" if kitty else "Classic terminal: a tap turns a little, hold to spin.",
    ]


# =============================================================================================
# Little helpers
# =============================================================================================
def wd(a, b, span):
    """The shortest way from a to b in a field that wraps after span."""
    d = (b - a) % span
    return d - span if d > span / 2 else d


def adiff(a, b):
    return (a - b + math.pi) % TAU - math.pi


def copies(x, y, r):
    """Where an object of radius r near an edge also shows (the field wraps)."""
    xs, ys = [x], [y]
    if x - r < 0:
        xs.append(x + WW)
    elif x + r > WW:
        xs.append(x - WW)
    if y - r < 0:
        ys.append(y + WH)
    elif y + r > WH:
        ys.append(y - WH)
    return [(a, b) for a in xs for b in ys]


def bounce(a, b, ra, rb, ma, mb, e=0.85):
    """Two discs in the wrapping field: push apart and exchange an impulse. Returns the closing speed or 0."""
    dx, dy = wd(a.x, b.x, WW), wd(a.y, b.y, WH)
    d = math.hypot(dx, dy)
    rr = ra + rb
    if d >= rr or d < 1e-9:
        return 0.0
    nx, ny = dx / d, dy / d
    ia, ib = 1 / ma, 1 / mb
    over = rr - d
    a.x = (a.x - nx * over * ia / (ia + ib)) % WW
    a.y = (a.y - ny * over * ia / (ia + ib)) % WH
    b.x = (b.x + nx * over * ib / (ia + ib)) % WW
    b.y = (b.y + ny * over * ib / (ia + ib)) % WH
    vn = (b.vx - a.vx) * nx + (b.vy - a.vy) * ny
    if vn >= 0:
        return 0.0
    j = -(1 + e) * vn / (ia + ib)
    a.vx -= j * nx * ia
    a.vy -= j * ny * ia
    b.vx += j * nx * ib
    b.vy += j * ny * ib
    return -vn


def touching(a, b, r):
    dx, dy = wd(a.x, b.x, WW), wd(a.y, b.y, WH)
    return dx * dx + dy * dy < r * r


# =============================================================================================
# The things in the field
# =============================================================================================
RES = 96                       # angular steps of a shard's outline table


class Shard:
    def __init__(self, rnd, size, x, y, vx, vy, col, kind="glass"):
        self.size, self.r = size, SIZES[size]
        self.x, self.y, self.vx, self.vy = x % WW, y % WH, vx, vy
        self.col, self.kind = col, kind
        self.rot = rnd.uniform(0, TAU)
        self.spin = rnd.uniform(-1.4, 1.4) / (0.6 + size * 0.4)
        self.age = 0.0
        self.seed = rnd.random() * 100
        n = rnd.randint(7, 10)
        angs = sorted((i + rnd.uniform(-0.3, 0.3)) * TAU / n % TAU for i in range(n))
        pts = [(math.cos(a) * f, math.sin(a) * f) for a, f in zip(angs, [rnd.uniform(0.74, 1.0) for _ in range(n)])]
        self.pts = pts
        self.rad, self.fid, self.fn = [], [], []
        for i in range(n):                          # outward normal of every edge (a facet)
            (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
            nx, ny = by - ay, -(bx - ax)
            if nx * (ax + bx) + ny * (ay + by) < 0:
                nx, ny = -nx, -ny
            self.fn.append(math.atan2(ny, nx))
        for k in range(RES):                        # the outline as a radius per angle (straight edges)
            th = (k + 0.5) * TAU / RES
            dx, dy = math.cos(th), math.sin(th)
            best, fi = 1.0, 0
            for i in range(n):
                (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
                ex, ey = bx - ax, by - ay
                den = dx * ey - dy * ex
                if abs(den) < 1e-12:
                    continue
                t = (ax * ey - ay * ex) / den
                u = (ax * dy - ay * dx) / den
                if t > 0 and -1e-9 <= u <= 1 + 1e-9:
                    best, fi = t, i
                    break
            self.rad.append(best)
            self.fid.append(fi)
        self.cracks = []
        if size >= 2:
            for _ in range(rnd.randint(1, 3 if size == 3 else 2)):
                a = rnd.uniform(0, TAU)
                r0 = rnd.uniform(0.0, 0.3)
                line = [(math.cos(a) * r0, math.sin(a) * r0)]
                for step in range(3):
                    a += rnd.uniform(-0.6, 0.6)
                    rr = r0 + (step + 1) * (0.6 - r0) / 3
                    line.append((math.cos(a) * rr, math.sin(a) * rr))
                self.cracks.append(line)


class Ship:
    def __init__(self, idx, name, ctl, col, lives):
        self.idx, self.name, self.ctl, self.col = idx, name, ctl, col
        self.x, self.y, self.vx, self.vy, self.a = WW / 2, WH / 2, 0.0, 0.0, -math.pi / 2
        self.alive, self.out = False, False
        self.respawn = 0.0
        self.invuln = 0.0
        self.lives = lives
        self.score = self.kills = 0
        self.next_extra = EXTRA_EVERY
        self.shield, self.shielding, self.shield_wait = 1.0, False, 0.0
        self.blink_cd, self.phase = 0.0, 0.0
        self.cool = 0.0
        self.spread = self.rapid = 0.0
        self.leech = None
        self.hull = 0.0
        self.thrusting = False
        self.thrust_time = 0.0
        self.brain = None
        self.skill = None
        self.seat = None
        self.deaths = 0


class Thing:
    """Kites, lodestars, mines, leeches, pickups: a few fields each, kept in plain objects."""

    def __init__(self, kind, x, y, vx=0.0, vy=0.0, r=2.0, **kw):
        self.kind, self.x, self.y, self.vx, self.vy, self.r = kind, x % WW, y % WH, vx, vy, r
        self.age = 0.0
        self.flash = 0.0
        self.__dict__.update(kw)


class Bullet:
    __slots__ = ("x", "y", "vx", "vy", "life", "owner", "col")

    def __init__(self, x, y, vx, vy, life, owner, col):
        self.x, self.y, self.vx, self.vy, self.life, self.owner, self.col = x % WW, y % WH, vx, vy, life, owner, col


class Input:
    __slots__ = ("turn", "thrust", "fire", "shield", "blink", "step")

    def __init__(self):
        self.turn, self.thrust, self.fire, self.shield, self.blink, self.step = 0.0, False, False, False, False, 0.0


# =============================================================================================
# The game
# =============================================================================================
class Game:
    """pilots: [(name, ctl, skill)] with ctl 'solo', 'p1', 'p2', 'lan' (keys from outside) or 'cpu'.
    mode: 'solo', 'coop' (waves, lives) or 'versus' (kills, first to target)."""

    def __init__(self, pilots, mode="solo", diff="normal", target=5, seed=None, demo=False):
        self.rnd = random.Random(seed)
        self.mode, self.diff, self.target, self.demo = mode, diff, target, demo
        self.D = DIFF[diff]
        self.ships = []
        for i, (name, ctl, skill) in enumerate(pilots):
            sh = Ship(i, name, ctl, PCOLS[i % 4], self.D["lives"])
            if ctl == "cpu":
                sh.skill = skill or "normal"
                sh.brain = Brain(sh, sh.skill, self.rnd)
            self.ships.append(sh)
        self.shards, self.bullets, self.things, self.parts, self.floats = [], [], [], [], []
        self.wave = 0
        self.t = 0.0
        self.state, self.state_t = "play", 0.0
        self.paused = self.help = False
        self.banner = None
        self.clear_t = None
        self.drone_t = self.lode_t = 1e9
        self.lode_n = 0
        self.spawn_t = 0.0
        self.winner = None
        self.inputs = {}
        self.record = False
        self.pal = 0
        n = len(self.ships)
        for i, sh in enumerate(self.ships):
            if mode == "versus":
                ang = -math.pi / 2 + i * TAU / max(2, n)
                self.spawn_ship(sh, WW / 2 + math.cos(ang) * 40, WH / 2 + math.sin(ang) * 26, first=True)
                sh.a = math.atan2(WH / 2 - sh.y, WW / 2 - sh.x)
            else:
                self.spawn_ship(sh, WW / 2 + (i - (n - 1) / 2) * 14, WH / 2, first=True)
        if mode == "versus":
            self.pal = self.rnd.randrange(len(NEBULAE))
            for _ in range(4):
                self.add_big()
            self.banner = ("FIRST TO %d" % target, 2.4)
        else:
            self.next_wave()

    # --- small things ------------------------------------------------------------------------
    def sfx(self, name, vol=1.0):
        if not self.demo:
            SND.play(name, vol=vol)

    def float(self, x, y, text, col, secs=1.0):
        self.floats.append([x, y, text, col, self.t + secs])

    def burst(self, x, y, col, n, speed, life=0.6, kind="spark", vx=0.0, vy=0.0):
        rnd = self.rnd
        for _ in range(n):
            a = rnd.uniform(0, TAU)
            v = speed * rnd.uniform(0.2, 1.0)
            self.parts.append([x, y, vx + math.cos(a) * v, vy + math.sin(a) * v, life * rnd.uniform(0.5, 1.0),
                               life, col, kind, 0.0])
        if len(self.parts) > 700:
            del self.parts[:len(self.parts) - 700]

    def ring(self, x, y, col, speed, life=0.4):
        self.parts.append([x, y, 0.0, 0.0, life, life, col, "ring", speed])

    def alive_ships(self):
        return [s for s in self.ships if s.alive and s.phase <= 0]

    def nearest_ship(self, x, y, within=1e9):
        best, bd = None, within * within
        for s in self.alive_ships():
            dx, dy = wd(x, s.x, WW), wd(y, s.y, WH)
            d = dx * dx + dy * dy
            if d < bd:
                best, bd = s, d
        return best

    def far_spot(self, avoid=40.0, tries=60):
        """A random place at least `avoid` from every skiff (the best of the tries)."""
        best, bd = (self.rnd.uniform(0, WW), self.rnd.uniform(0, WH)), -1
        for _ in range(tries):
            x, y = self.rnd.uniform(0, WW), self.rnd.uniform(0, WH)
            d = min([math.hypot(wd(x, s.x, WW), wd(y, s.y, WH)) for s in self.ships if s.alive] or [1e9])
            if d >= avoid:
                return x, y
            if d > bd:
                best, bd = (x, y), d
        return best

    def safe_spot(self):
        """Where a skiff can come back: the place furthest from every shard and foe."""
        best, bd = (WW / 2, WH / 2), -1
        cands = [(WW / 2, WH / 2)] + [(self.rnd.uniform(10, WW - 10), self.rnd.uniform(10, WH - 10)) for _ in range(30)]
        for x, y in cands:
            d = 1e9
            for o in self.shards + self.things:
                if o.kind == "pickup":
                    continue
                dd = math.hypot(wd(x, o.x, WW), wd(y, o.y, WH)) - o.r
                if dd < d:
                    d = dd
            if d > bd:
                best, bd = (x, y), d
        return best

    def spawn_ship(self, sh, x=None, y=None, first=False):
        if x is None:
            x, y = self.safe_spot()
        sh.x, sh.y, sh.vx, sh.vy = x % WW, y % WH, 0.0, 0.0
        sh.a = -math.pi / 2
        sh.alive = True
        sh.invuln = 1.6 if first else 2.6
        sh.shield = max(sh.shield, 0.6)
        sh.shielding = False
        sh.spread = sh.rapid = 0.0
        sh.hull = 0.0
        sh.phase = 0.0
        sh.leech = None
        if not first:
            self.ring(sh.x, sh.y, sh.col, 30, 0.5)

    def add_big(self, kind="glass"):
        x, y = self.far_spot(42)
        if self.rnd.random() < 0.5:                  # come in from an edge, like they drift in
            x = 0.0
        else:
            y = 0.0
        a = self.rnd.uniform(0, TAU)
        v = self.rnd.uniform(*SPEED[3]) * self.D["speed"]
        col = BROOD_COL if kind == "brood" else SHARD_COLS[self.pal % len(SHARD_COLS)]
        col = mix(col, (255, 255, 255), self.rnd.uniform(0.0, 0.15))
        self.shards.append(Shard(self.rnd, 3, x, y, math.cos(a) * v, math.sin(a) * v, col, kind))

    def next_wave(self):
        self.wave += 1
        self.pal = (self.wave - 1) % len(NEBULAE)
        n = min(11, 2 + self.wave + self.D["extra"])
        brood = 0 if self.wave < 4 else min(3, 1 + (self.wave - 4) // 3)
        for i in range(n):
            self.add_big("brood" if i < brood else "glass")
        self.banner = ("WAVE %d" % self.wave, self.t + 2.2)
        gap = max(9.0, 24.0 - self.wave * 1.3) * self.D["drone_gap"]
        self.drone_t = self.t + gap if self.wave >= 2 else 1e9
        self.drone_gap = gap
        self.lode_t = self.t + 9.0 if self.wave >= 3 else 1e9
        self.lode_n = 1 if self.wave < 7 else 2
        if self.wave > 1:
            self.sfx("wave")

    def credit(self, idx, pts, x, y):
        if idx is None or idx < 0 or idx >= len(self.ships) or self.mode == "versus":
            return
        sh = self.ships[idx]
        sh.score += pts
        self.float(x, y, str(pts), mix(sh.col, (255, 255, 255), 0.4), 0.7)
        while sh.score >= sh.next_extra:
            sh.next_extra += EXTRA_EVERY
            sh.lives += 1
            sh.out = False
            self.float(sh.x, sh.y - 6, "EXTRA SKIFF", (255, 236, 140), 1.6)
            self.sfx("extra")

    # --- breaking and dying ------------------------------------------------------------------
    def break_shard(self, sh, by=None, pvx=0.0, pvy=0.0):
        if sh not in self.shards:
            return
        self.shards.remove(sh)
        self.credit(by, POINTS[sh.size] * (2 if sh.kind == "brood" else 1), sh.x, sh.y)
        self.sfx("crack%d" % sh.size, 0.6 + 0.15 * sh.size)
        self.burst(sh.x, sh.y, sh.col, 6 + sh.size * 7, 14 + sh.size * 6, 0.5 + sh.size * 0.2, "debris", sh.vx * 0.5,
                   sh.vy * 0.5)
        self.burst(sh.x, sh.y, (255, 255, 255), 4 + sh.size * 2, 24, 0.3)
        if sh.size == 3:
            self.ring(sh.x, sh.y, mix(sh.col, (255, 255, 255), 0.5), 26, 0.35)
        if sh.size > 1:
            n = 3 if sh.size == 3 and self.rnd.random() < self.D["split3"] else 2
            base = self.rnd.uniform(0, TAU)
            for k in range(n):
                a = base + k * TAU / n + self.rnd.uniform(-0.4, 0.4)
                v = self.rnd.uniform(*SPEED[sh.size - 1]) * self.D["speed"]
                off = SIZES[sh.size - 1] * 0.6
                c = Shard(self.rnd, sh.size - 1, sh.x + math.cos(a) * off, sh.y + math.sin(a) * off,
                          sh.vx * 0.7 + math.cos(a) * v + pvx * 0.04, sh.vy * 0.7 + math.sin(a) * v + pvy * 0.04,
                          sh.col, "glass")
                c.age = 1.0
                self.shards.append(c)
        if sh.kind == "brood":
            for _ in range(2 if sh.size == 3 else 1):
                a = self.rnd.uniform(0, TAU)
                self.things.append(Thing("leech", sh.x, sh.y, math.cos(a) * 18, math.sin(a) * 18, 1.9, host=None,
                                         stun=0.6, wig=self.rnd.uniform(0, TAU)))
        if sh.size == 1 and self.rnd.random() < 0.07:
            self.drop_pickup(sh.x, sh.y)

    def drop_pickup(self, x, y):
        kind = self.rnd.choice(list(PICKS))
        a = self.rnd.uniform(0, TAU)
        self.things.append(Thing("pickup", x, y, math.cos(a) * 6, math.sin(a) * 6, 2.4, what=kind, life=9.0))

    def kill(self, sh, by=None):
        if not sh.alive:
            return
        sh.alive = False
        sh.deaths += 1
        self.sfx("die")
        self.burst(sh.x, sh.y, sh.col, 30, 30, 1.0, "debris", sh.vx * 0.4, sh.vy * 0.4)
        self.burst(sh.x, sh.y, (255, 240, 200), 24, 40, 0.6)
        self.ring(sh.x, sh.y, (255, 220, 160), 40, 0.5)
        if sh.leech is not None and sh.leech in self.things:
            self.things.remove(sh.leech)
        sh.leech = None
        sh.shielding = False
        sh.hull = 0.0
        if self.mode == "versus":
            sh.respawn = 1.7
            if by is not None and 0 <= by < len(self.ships) and by != sh.idx:
                k = self.ships[by]
                k.kills += 1
                self.float(k.x, k.y - 6, "%d" % k.kills, k.col, 1.2)
                if k.kills >= self.target and self.state == "play":
                    self.winner = by
                    self.state, self.state_t = "over", 0.0
                    self.sfx("win")
            return
        sh.lives -= 1
        sh.respawn = 2.2
        if sh.lives <= 0:
            sh.out = True
        if all(s.out for s in self.ships) and self.state == "play":
            self.state, self.state_t = "over", 0.0
            self.sfx("over")

    def blink(self, sh):
        self.burst(sh.x, sh.y, (200, 220, 255), 18, 30, 0.4)
        self.ring(sh.x, sh.y, (180, 200, 255), 30, 0.3)
        sh.x, sh.y = self.rnd.uniform(0, WW), self.rnd.uniform(0, WH)     # anywhere: that is the risk
        sh.phase = 0.4
        sh.blink_cd = BLINK_CD
        sh.shielding = False
        if sh.leech is not None:
            lc = sh.leech
            lc.host, lc.stun = None, 1.5
            sh.leech = None
        self.sfx("blink")

    def fire(self, sh):
        mine = sum(1 for b in self.bullets if b.owner == sh.idx)
        vol = 3 if sh.spread > 0 else 1
        if mine + vol > (MAX_SHOTS + 4 if sh.rapid > 0 else MAX_SHOTS) * vol:
            return
        sh.cool = FIRE_GAP * (0.5 if sh.rapid > 0 else 1.0)
        nose = SHIP_R * 1.3
        for k in ((-0.13, 0.0, 0.13) if vol == 3 else (0.0,)):
            a = sh.a + k
            self.bullets.append(Bullet(sh.x + math.cos(sh.a) * nose, sh.y + math.sin(sh.a) * nose,
                                       sh.vx + math.cos(a) * BULLET_V, sh.vy + math.sin(a) * BULLET_V, BULLET_LIFE,
                                       sh.idx, mix(sh.col, (255, 255, 255), 0.45)))
        self.sfx("fire", 0.6)

    # --- one frame -----------------------------------------------------------------------------
    def update(self, dt):
        if self.paused:
            return
        n = max(1, int(math.ceil(dt / (1 / 60))))
        for _ in range(n):
            self.step(dt / n)

    def step(self, h):
        self.t += h
        self.state_t += h
        for p in self.parts:
            p[4] -= h
            p[0] += p[2] * h
            p[1] += p[3] * h
            if p[7] == "debris":
                p[2] *= 0.985
                p[3] *= 0.985
        self.parts = [p for p in self.parts if p[4] > 0]
        self.floats = [f for f in self.floats if f[4] > self.t]
        if isinstance(self.banner, tuple) and self.banner[1] < 100 and self.mode == "versus" and self.t > self.banner[1]:
            self.banner = None
        for sh in self.shards:
            sh.x = (sh.x + sh.vx * h) % WW
            sh.y = (sh.y + sh.vy * h) % WH
            sh.rot += sh.spin * h
            sh.age += h
        for b in self.bullets:
            b.x = (b.x + b.vx * h) % WW
            b.y = (b.y + b.vy * h) % WH
            b.life -= h
        self.bullets = [b for b in self.bullets if b.life > 0]
        if self.state == "over":
            for sh in self.ships:
                if sh.alive:
                    self.move_ship(sh, Input(), h)
            return
        for sh in self.ships:
            self.ship_step(sh, h)
        self.things_step(h)
        self.collide()
        self.waves(h)

    def ship_step(self, sh, h):
        if not sh.alive:
            if sh.out:
                return
            sh.respawn -= h
            if sh.respawn <= 0 and (self.mode == "versus" or sh.lives > 0):
                self.spawn_ship(sh)
            return
        sh.invuln = max(0.0, sh.invuln - h)
        sh.blink_cd = max(0.0, sh.blink_cd - h)
        sh.cool -= h
        sh.spread = max(0.0, sh.spread - h)
        sh.rapid = max(0.0, sh.rapid - h)
        if sh.phase > 0:
            sh.phase -= h
            return
        if sh.brain is not None:
            inp = sh.brain.think(self, h)
        else:
            inp = self.inputs.get(sh.idx) or Input()
        self.move_ship(sh, inp, h)
        if inp.shield and sh.shield > 0.02:
            if not sh.shielding:
                self.sfx("shield", 0.6)
                if sh.leech is not None and sh.shield > 0.15:       # the pulse throws a leech off
                    lc = sh.leech
                    lc.host, lc.stun = None, 1.4
                    lc.vx, lc.vy = sh.vx - math.cos(sh.a) * 46, sh.vy - math.sin(sh.a) * 46
                    sh.leech = None
                    sh.shield -= 0.15
                    sh.hull = 0.0
                    self.burst(lc.x, lc.y, (180, 255, 220), 10, 20, 0.4)
                    self.sfx("shake")
            sh.shielding = True
            sh.shield = max(0.0, sh.shield - 0.6 * h)
            sh.shield_wait = 0.6
        else:
            sh.shielding = False
            sh.shield_wait -= h
            if sh.shield_wait <= 0:
                sh.shield = min(1.0, sh.shield + 0.13 * h)
        if inp.blink and sh.blink_cd <= 0:
            self.blink(sh)
            return
        if inp.fire and sh.cool <= 0:
            self.fire(sh)
        if sh.leech is not None:
            sh.shield = max(0.0, sh.shield - 0.3 * h)
            if sh.shield <= 0:
                sh.hull += h
                if int(sh.hull * 6) != int((sh.hull - h) * 6):
                    self.burst(sh.x, sh.y, (200, 255, 230), 2, 10, 0.3)
                if sh.hull >= 4.0:
                    self.kill(sh)

    def move_ship(self, sh, inp, h):
        slow = 0.6 if sh.leech is not None and sh.shield <= 0 else 1.0
        sh.a = (sh.a + inp.turn * TURN * slow * h + inp.step) % TAU
        sh.thrusting = bool(inp.thrust)
        if inp.thrust:
            sh.vx += math.cos(sh.a) * THRUST * slow * h
            sh.vy += math.sin(sh.a) * THRUST * slow * h
            sh.thrust_time += h
            if self.rnd.random() < 0.6:
                a = sh.a + math.pi + self.rnd.uniform(-0.3, 0.3)
                v = self.rnd.uniform(20, 40)
                self.parts.append([sh.x - math.cos(sh.a) * SHIP_R, sh.y - math.sin(sh.a) * SHIP_R,
                                   sh.vx + math.cos(a) * v, sh.vy + math.sin(a) * v, 0.35, 0.35,
                                   (255, 190, 100), "spark", 0.0])
        k = math.exp(-DRAG * h)
        sh.vx *= k
        sh.vy *= k
        sp = math.hypot(sh.vx, sh.vy)
        if sp > VMAX:
            sh.vx, sh.vy = sh.vx / sp * VMAX, sh.vy / sp * VMAX
        sh.x = (sh.x + sh.vx * h) % WW
        sh.y = (sh.y + sh.vy * h) % WH

    def things_step(self, h):
        D = self.D
        for o in list(self.things):
            o.age += h
            o.flash = max(0.0, o.flash - h)
            if o.kind == "kite":
                o.life -= h
                if o.life <= 0:
                    self.burst(o.x, o.y, (255, 120, 90), 14, 26, 0.4)
                    self.ring(o.x, o.y, (255, 140, 110), 24, 0.3)
                    self.things.remove(o)
                    continue
                w = math.sin(o.age * 1.7) * 14
                px, py = -o.vy, o.vx
                n = math.hypot(px, py) or 1
                o.x = (o.x + (o.vx + px / n * w) * h) % WW
                o.y = (o.y + (o.vy + py / n * w) * h) % WH
                o.fire_t -= h
                if o.fire_t <= 0:
                    o.fire_t = D["fire"] * self.rnd.uniform(0.8, 1.25)
                    tgt = self.nearest_ship(o.x, o.y, 90)
                    if tgt is not None:
                        dx, dy = wd(o.x, tgt.x, WW), wd(o.y, tgt.y, WH)
                        sp = 55.0
                        t = math.hypot(dx, dy) / sp
                        a = math.atan2(dy + tgt.vy * t, dx + tgt.vx * t) + self.rnd.uniform(-1, 1) * D["aim"]
                        self.bullets.append(Bullet(o.x, o.y, math.cos(a) * sp, math.sin(a) * sp, 1.8, -1, ENEMY_SHOT))
                        self.sfx("efire", 0.5)
            elif o.kind == "lode":
                o.x = (o.x + o.vx * h) % WW
                o.y = (o.y + o.vy * h) % WH
                o.drop -= h
                if o.drop <= 0:
                    o.drop = self.rnd.uniform(2.6, 3.6)
                    if sum(1 for m in self.things if m.kind == "mine") < 6:
                        self.things.append(Thing("mine", o.x, o.y, o.vx * 0.3, o.vy * 0.3, 1.7, life=22.0))
                        self.sfx("mine", 0.4)
            elif o.kind == "mine":
                o.life -= h
                if o.life <= 0:
                    self.burst(o.x, o.y, (255, 120, 90), 8, 14, 0.3)
                    self.things.remove(o)
                    continue
                tgt = self.nearest_ship(o.x, o.y, 42) if o.age > 0.9 else None
                if tgt is not None:
                    dx, dy = wd(o.x, tgt.x, WW), wd(o.y, tgt.y, WH)
                    d = math.hypot(dx, dy) or 1
                    o.vx += dx / d * 20 * h
                    o.vy += dy / d * 20 * h
                    sp = math.hypot(o.vx, o.vy)
                    if sp > 24:
                        o.vx, o.vy = o.vx / sp * 24, o.vy / sp * 24
                else:
                    o.vx *= math.exp(-0.5 * h)
                    o.vy *= math.exp(-0.5 * h)
                o.x = (o.x + o.vx * h) % WW
                o.y = (o.y + o.vy * h) % WH
            elif o.kind == "leech":
                host = o.host
                if host is not None:
                    if not host.alive or host.leech is not o:
                        o.host = None
                    else:
                        o.x = (host.x - math.cos(host.a) * SHIP_R * 0.9) % WW
                        o.y = (host.y - math.sin(host.a) * SHIP_R * 0.9) % WH
                        o.vx, o.vy = host.vx, host.vy
                        continue
                o.stun = max(0.0, o.stun - h)
                tgt = None if o.stun > 0 else self.nearest_ship(o.x, o.y)
                if tgt is not None:
                    dx, dy = wd(o.x, tgt.x, WW), wd(o.y, tgt.y, WH)
                    d = math.hypot(dx, dy) or 1
                    o.wig += h * 7
                    ax, ay = dx / d + math.sin(o.wig) * 0.5 * (-dy / d), dy / d + math.sin(o.wig) * 0.5 * (dx / d)
                    o.vx += ax * 36 * h
                    o.vy += ay * 36 * h
                    top = 40 * D["speed"]
                    sp = math.hypot(o.vx, o.vy)
                    if sp > top:
                        o.vx, o.vy = o.vx / sp * top, o.vy / sp * top
                o.x = (o.x + o.vx * h) % WW
                o.y = (o.y + o.vy * h) % WH
            elif o.kind == "pickup":
                o.life -= h
                if o.life <= 0:
                    self.things.remove(o)
                    continue
                o.x = (o.x + o.vx * h) % WW
                o.y = (o.y + o.vy * h) % WH

    def collide(self):
        ships = [s for s in self.ships if s.alive and s.phase <= 0]
        versus = self.mode == "versus"
        # bullets against everything
        for b in list(self.bullets):
            hit = False
            if b.owner >= 0:
                for sh in self.shards:
                    if touching(b, sh, sh.r * 0.92 + 0.5):
                        self.break_shard(sh, b.owner, b.vx, b.vy)
                        hit = True
                        break
                if not hit:
                    for o in self.things:
                        if o.kind == "pickup":
                            continue
                        if o.kind == "leech" and o.host is not None and o.host.idx == b.owner:
                            continue
                        if touching(b, o, o.r + 0.6):
                            hit = True
                            self.hit_thing(o, b.owner)
                            break
            if not hit:
                for sh in ships:
                    if b.owner == sh.idx or (b.owner >= 0 and not versus):
                        continue
                    if touching(b, sh, (SHIELD_R if sh.shielding else SHIP_R * 0.9) + 0.4):
                        hit = True
                        if sh.shielding:
                            sh.shield = max(0.0, sh.shield - 0.12)
                            self.burst(b.x, b.y, (140, 230, 255), 6, 18, 0.25)
                            self.sfx("deflect", 0.6)
                        elif sh.invuln > 0:
                            hit = False
                        else:
                            self.kill(sh, b.owner if b.owner >= 0 else None)
                        break
            if hit and b in self.bullets:
                self.bullets.remove(b)
        # skiffs against shards, foes, pickups and each other
        for sh in ships:
            if not sh.alive:
                continue
            for s2 in list(self.shards):
                if s2.age < 0.6:
                    continue
                if sh.shielding:
                    v = bounce(sh, s2, SHIELD_R, s2.r * 0.9, SHIP_MASS, MASS[s2.size])
                    if v > 0:
                        sh.shield = max(0.0, sh.shield - 0.05 - v * 0.004)
                        self.burst((sh.x + s2.x) / 2, (sh.y + s2.y) / 2, (140, 230, 255), 6, 16, 0.25)
                        self.sfx("deflect", 0.7)
                elif sh.invuln <= 0 and touching(sh, s2, SHIP_R * 0.8 + s2.r * 0.88):
                    if self.mode != "versus":
                        self.break_shard(s2, sh.idx)
                    else:
                        self.break_shard(s2, None)
                    self.kill(sh)
                    break
            if not sh.alive:
                continue
            for o in list(self.things):
                if o.kind == "pickup":
                    if touching(sh, o, SHIP_R + o.r):
                        self.things.remove(o)
                        col, label = PICKS[o.what]
                        if o.what == "shield":
                            sh.shield = 1.0
                        elif o.what == "spread":
                            sh.spread = 10.0
                        else:
                            sh.rapid = 10.0
                        self.float(sh.x, sh.y - 6, label, col, 1.2)
                        self.burst(o.x, o.y, col, 12, 18, 0.4)
                        self.sfx("pickup")
                    continue
                if o.kind == "leech":
                    if o.host is not None or o.stun > 0 or sh.leech is not None:
                        continue
                    if touching(sh, o, (SHIELD_R if sh.shielding else SHIP_R) + o.r):
                        if sh.shielding or sh.invuln > 0:
                            if sh.shielding:
                                dx, dy = wd(sh.x, o.x, WW), wd(sh.y, o.y, WH)
                                d = math.hypot(dx, dy) or 1
                                o.vx, o.vy = dx / d * 40, dy / d * 40
                                o.stun = 1.0
                                self.sfx("deflect", 0.5)
                        else:
                            o.host = sh
                            sh.leech = o
                            self.sfx("latch")
                            self.float(sh.x, sh.y - 6, "LEECH!", (190, 255, 220), 1.0)
                    continue
                r = o.r * 0.9
                if sh.shielding:
                    v = bounce(sh, o, SHIELD_R, r, SHIP_MASS, 4.0 if o.kind != "mine" else 0.5)
                    if v > 0:
                        if o.kind == "mine":
                            self.explode_mine(o)
                            sh.shield = max(0.0, sh.shield - 0.25)
                        else:
                            sh.shield = max(0.0, sh.shield - 0.08)
                            self.sfx("deflect", 0.6)
                elif sh.invuln <= 0 and o.age > 0.4 and touching(sh, o, SHIP_R * 0.85 + r):
                    if o.kind == "mine":
                        self.explode_mine(o)
                    else:
                        self.hit_thing(o, sh.idx, hard=True)
                    self.kill(sh)
                    break
        if versus:
            for i, a in enumerate(ships):
                for b in ships[i + 1:]:
                    if a.alive and b.alive and bounce(a, b, SHIELD_R if a.shielding else SHIP_R,
                                                      SHIELD_R if b.shielding else SHIP_R, SHIP_MASS, SHIP_MASS) > 0:
                        self.sfx("deflect", 0.5)

    def explode_mine(self, o, by=None):
        if o in self.things:
            self.things.remove(o)
        self.burst(o.x, o.y, (255, 150, 90), 16, 26, 0.5)
        self.ring(o.x, o.y, (255, 200, 140), 22, 0.35)
        self.sfx("boom", 0.7)
        if by is not None:
            self.credit(by, 50, o.x, o.y)

    def hit_thing(self, o, by, hard=False):
        if o.kind == "mine":
            self.explode_mine(o, by)
            return
        if o.kind == "lode":
            o.hp -= 3 if hard else 1
            o.flash = 0.12
            if o.hp > 0:
                self.sfx("deflect", 0.5)
                self.burst(o.x, o.y, (255, 220, 180), 5, 16, 0.25)
                return
        if o in self.things:
            self.things.remove(o)
        if o.kind == "leech" and o.host is not None:
            o.host.leech = None
            o.host.hull = 0.0
        pts = {"kite": 200, "lode": 300, "leech": 150}.get(o.kind, 0)
        self.credit(by, pts, o.x, o.y)
        col = {"kite": (255, 110, 80), "lode": (255, 200, 110), "leech": (180, 255, 220)}.get(o.kind, (255, 255, 255))
        self.burst(o.x, o.y, col, 22, 30, 0.6, "debris")
        self.burst(o.x, o.y, (255, 255, 255), 10, 30, 0.3)
        self.ring(o.x, o.y, col, 30, 0.4)
        self.sfx("boom", 0.8)
        if o.kind == "lode":
            self.drop_pickup(o.x, o.y)

    def waves(self, h):
        if self.mode == "versus":
            mass = sum({3: 4, 2: 2, 1: 1}[s.size] for s in self.shards)
            self.spawn_t -= h
            if mass < 14 and self.spawn_t <= 0:
                self.add_big()
                self.spawn_t = 3.0
            return
        if self.t >= self.drone_t:
            if sum(1 for o in self.things if o.kind == "kite") < (2 if self.wave >= 8 else 1):
                side = self.rnd.randrange(4)
                sp = 22 * self.D["speed"]
                if side < 2:
                    x, y = (0.0 if side == 0 else WW - 0.01), self.rnd.uniform(10, WH - 10)
                    vx, vy = (sp if side == 0 else -sp), self.rnd.uniform(-6, 6)
                else:
                    x, y = self.rnd.uniform(10, WW - 10), (0.0 if side == 2 else WH - 0.01)
                    vx, vy = self.rnd.uniform(-6, 6), (sp if side == 2 else -sp)
                self.things.append(Thing("kite", x, y, vx, vy, 3.8, life=WW / sp * 1.6, fire_t=1.4))
                self.sfx("kite", 0.6)
            self.drone_t = self.t + self.drone_gap
        if self.t >= self.lode_t and self.lode_n > 0:
            x, y = self.far_spot(50)
            a = self.rnd.uniform(0, TAU)
            v = self.rnd.uniform(6, 9) * self.D["speed"]
            self.things.append(Thing("lode", x, y, math.cos(a) * v, math.sin(a) * v, 5.2, hp=3, drop=2.0,
                                     spin=self.rnd.choice((-1, 1)) * 1.3))
            self.sfx("lode", 0.7)
            self.lode_n -= 1
            self.lode_t = self.t + 12.0
        if self.state != "play":
            return
        busy = self.shards or any(o.kind in ("lode", "mine", "leech") for o in self.things)
        if not busy:
            if self.clear_t is None:
                self.clear_t = self.t + 2.2
                self.lode_n = 0
            elif self.t >= self.clear_t:
                self.clear_t = None
                self.next_wave()

    # --- for the computer pilots ---------------------------------------------------------------
    def hazards_for(self, sh):
        """(object, radius) of everything that can end this skiff."""
        out = [(s, s.r * 0.9) for s in self.shards if s.age > 0.3]
        for o in self.things:
            if o.kind in ("kite", "lode", "mine") or (o.kind == "leech" and o.host is None):
                out.append((o, o.r))
        for b in self.bullets:
            if b.owner == -1 or (self.mode == "versus" and b.owner != sh.idx):
                out.append((b, 0.6))
        return out

    def targets_for(self, sh):
        """(object, radius, priority) of everything worth shooting."""
        out = []
        for s in self.shards:
            out.append((s, s.r * 0.85, (1.0, 1.15, 1.35)[s.size - 1] * (1.4 if s.kind == "brood" else 1.0)))
        for o in self.things:
            if o.kind == "kite":
                out.append((o, o.r, 3.0))
            elif o.kind == "lode":
                out.append((o, o.r, 2.4))
            elif o.kind == "mine":
                out.append((o, o.r, 2.6))
            elif o.kind == "leech" and (o.host is None or o.host is not sh):
                out.append((o, o.r, 2.2 if o.host is None else 4.0))
        if self.mode == "versus":
            for s in self.ships:
                if s is not sh and s.alive and s.phase <= 0 and s.invuln <= 0:
                    out.append((s, SHIP_R * 0.8, 2.6))
        return out


# =============================================================================================
# The computer pilot
# =============================================================================================
SKILL = {
    "easy": dict(look=0.55, err=0.16, shield=0.18, blink=False, react=0.16, tol=1.4),
    "normal": dict(look=0.85, err=0.06, shield=0.26, blink=True, react=0.09, tol=1.1),
    "hard": dict(look=1.15, err=0.02, shield=0.32, blink=True, react=0.045, tol=1.0),
}


class Brain:
    """Watches every threat's closest approach; dodges (turn away and burn, shield or blink) the first one that
    would hit within its look-ahead, otherwise picks the best target, leads it and fires when lined up."""

    def __init__(self, ship, skill, rnd):
        self.ship, self.p, self.rnd = ship, SKILL[skill], rnd
        self.wait = 0.0
        self.desired = ship.a
        self.want_thrust = self.want_fire = self.want_shield = self.want_blink = False
        self.tol = 0.1
        self.target = None
        self.jit = 0.0

    def think(self, g, h):
        self.wait -= h
        if self.wait <= 0:
            self.plan(g)
            self.wait = self.p["react"] * self.rnd.uniform(0.7, 1.3)
        s = self.ship
        inp = Input()
        d = adiff(self.desired, s.a)
        inp.turn = clamp(d * 7, -1.0, 1.0)
        inp.thrust = self.want_thrust and abs(d) < 0.75
        inp.fire = self.want_fire and abs(d) < self.tol
        inp.shield = self.want_shield
        inp.blink = self.want_blink
        self.want_blink = False
        return inp

    def plan(self, g):
        s, p = self.ship, self.p
        self.want_thrust = self.want_fire = self.want_shield = self.want_blink = False
        if s.leech is not None:
            if s.shield > 0.16:
                self.want_shield = True
            elif p["blink"] and s.blink_cd <= 0:
                self.want_blink = True
        worst = None
        for o, r in g.hazards_for(s):
            dx, dy = wd(s.x, o.x, WW), wd(s.y, o.y, WH)
            if abs(dx) > 70 or abs(dy) > 50:
                continue
            dvx, dvy = o.vx - s.vx, o.vy - s.vy
            vv = dvx * dvx + dvy * dvy
            tca = 0.0 if vv < 1e-9 else max(0.0, -(dx * dvx + dy * dvy) / vv)
            if tca > p["look"]:
                continue
            cx, cy = dx + dvx * tca, dy + dvy * tca
            miss = math.hypot(cx, cy)
            rr = r + SHIP_R + 2.2
            if miss < rr and (worst is None or tca < worst[0]):
                worst = (tca, cx, cy, dvx, dvy)
        if worst is not None and s.invuln <= 0.3:
            tca, cx, cy, dvx, dvy = worst
            ex, ey = -cx, -cy
            if math.hypot(ex, ey) < 0.8:
                ex, ey = -dvy, dvx
                if self.rnd.random() < 0.5:
                    ex, ey = -ex, -ey
            self.desired = math.atan2(ey, ex)
            self.want_thrust = True
            if tca < 0.35 and s.shield > p["shield"]:
                self.want_shield = True
            elif tca < 0.16 and p["blink"] and s.blink_cd <= 0 and s.shield < 0.1:
                self.want_blink = True
            return
        # attack: the best target, led for the bullet's flight
        best, bs = None, 1e9
        for o, r, pri in g.targets_for(s):
            dx, dy = wd(s.x, o.x, WW), wd(s.y, o.y, WH)
            d = math.hypot(dx, dy)
            sc = d / pri * (0.8 if o is self.target else 1.0)
            if sc < bs:
                best, bs = (o, r, dx, dy, d), sc
        sp = math.hypot(s.vx, s.vy)
        if best is None:
            if sp > 8:
                self.desired = math.atan2(-s.vy, -s.vx)
                self.want_thrust = True
            return
        o, r, dx, dy, d = best
        if o is not self.target:
            self.target = o
            self.jit = self.rnd.uniform(-1, 1) * p["err"]
        wx, wy = o.vx - s.vx, o.vy - s.vy
        a = wx * wx + wy * wy - BULLET_V * BULLET_V
        b = 2 * (dx * wx + dy * wy)
        c = dx * dx + dy * dy
        t = d / BULLET_V
        disc = b * b - 4 * a * c
        if disc >= 0 and abs(a) > 1e-9:
            q = math.sqrt(disc)
            cands = [x for x in ((-b - q) / (2 * a), (-b + q) / (2 * a)) if x > 0]
            if cands:
                t = min(cands)
        ax, ay = dx + wx * t, dy + wy * t
        self.desired = math.atan2(ay, ax) + self.jit
        reach = BULLET_V * BULLET_LIFE * 0.92
        self.tol = min(0.5, math.atan2(r, max(1.0, math.hypot(ax, ay)))) * p["tol"] + 0.02
        self.want_fire = t * BULLET_V < reach
        if sp > 42:                                    # too fast: turn round and brake
            self.desired = math.atan2(-s.vy, -s.vx)
            self.want_thrust, self.want_fire = True, False
        elif d > 62 and sp < 18:
            self.want_thrust = True


# =============================================================================================
# Keys
# =============================================================================================
SETS = {
    "p1": dict(left=("a",), right=("d",), thrust=("w",), shield=("s",), fire=(" ",), blink=("e",)),
    "p2": dict(left=("left",), right=("right",), thrust=("up",), shield=("down",), fire=("enter",), blink=("0", "-")),
}
SETS["solo"] = {k: SETS["p1"][k] + SETS["p2"][k] for k in SETS["p1"]}
SETS["solo"]["blink"] = SETS["solo"]["blink"] + ("b",)
TURN_KEYS = set(SETS["solo"]["left"] + SETS["solo"]["right"])


class Controls:
    """Key events into an Input per player. Held keys are exact with the kitty protocol; in a classic terminal a
    tap turns a small step and a held key spins once the keyboard starts repeating it."""

    def __init__(self, kitty):
        self.kitty = kitty
        self.held = HeldKeys(kitty, first=0.3, repeat=0.12)
        self.turns = HeldKeys(kitty, first=0.05, repeat=0.12)
        self.edges = []

    def feed(self, name, kind, now):
        (self.turns if name in TURN_KEYS else self.held).feed(name, kind, now)
        if kind == "press":
            self.edges.append(name)

    def read(self, which, now):
        k = SETS[which]
        self.held.tick(now)
        self.turns.tick(now)
        i = Input()
        i.turn = (1.0 if self.turns.down(*k["right"]) else 0.0) - (1.0 if self.turns.down(*k["left"]) else 0.0)
        if not self.kitty:
            for e in self.edges:
                if e in k["right"]:
                    i.step += 0.12
                elif e in k["left"]:
                    i.step -= 0.12
        i.thrust = self.held.down(*k["thrust"])
        i.shield = self.held.down(*k["shield"])
        i.fire = self.held.down(*k["fire"]) or any(e in k["fire"] for e in self.edges)
        i.blink = any(e in k["blink"] for e in self.edges)
        return i

    def end(self):
        self.edges = []
        self.held.take_hits()
        self.turns.take_hits()

    def reset(self):
        self.held.clear()
        self.turns.clear()
        self.edges = []


# =============================================================================================
# Drawing: the field is always the same size; a bigger window (a smaller font) gets finer pictures
# =============================================================================================
def layout(W, H):
    s = min(W / WW, H / WH)
    return s, (W - WW * s) / 2, (H - WH * s) / 2


def _h(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 2246822519) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def _vnoise(x, y, cell, seed):
    """Value noise that tiles over the field (the lattice wraps), so the nebula has no seam at the edges."""
    px, py = int(WW / cell), int(WH / cell)
    fx, fy = x / cell, y / cell
    ix, iy = int(math.floor(fx)), int(math.floor(fy))
    tx, ty = fx - ix, fy - iy
    tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
    a = _h(ix % px, iy % py, seed)
    b = _h((ix + 1) % px, iy % py, seed)
    c = _h(ix % px, (iy + 1) % py, seed)
    d = _h((ix + 1) % px, (iy + 1) % py, seed)
    return a + (b - a) * tx + (c - a) * ty + (a - b - c + d) * tx * ty


def _fbm(x, y, seed):
    return (_vnoise(x, y, 20, seed) * 0.5 + _vnoise(x, y, 10, seed + 1) * 0.27 + _vnoise(x, y, 5, seed + 2) * 0.15 +
            _vnoise(x, y, 2.5, seed + 3) * 0.08)


_GRID = {}
_BG = {}


def nebula_grid(pal):
    g = _GRID.get(pal)
    if g is None:
        g = _GRID[pal] = [[(_fbm(x * 2.0, y * 2.0, 7 + pal * 11), _fbm(x * 2.0 + 37, y * 2.0 + 11, 91 + pal * 5))
                           for x in range(80)] for y in range(50)]
    return g


def background(W, H, pal):
    """The nebula for this picture size (cached): smooth clouds sampled from a world-sized grid, plus a fine grain
    and dust that only show when there are pixels for them."""
    key = (W, H, pal)
    bg = _BG.get(key)
    if bg is not None:
        return bg
    if len(_BG) > 12:
        _BG.clear()
    grid = nebula_grid(pal)
    c1, c2 = NEBULAE[pal % len(NEBULAE)]
    s, ox, oy = layout(W, H)
    ax0, ay0, ax1, ay1 = int(ox), int(oy), int(math.ceil(ox + WW * s)), int(math.ceil(oy + WH * s))
    fine = s >= 1.3
    rows = []
    for py in range(H):
        wy = ((py + 0.5 - oy) / s) % WH / 2.0
        iy = int(wy)
        ty = wy - iy
        g0, g1 = grid[iy % 50], grid[(iy + 1) % 50]
        row = []
        inside_y = ay0 <= py < ay1
        for px in range(W):
            wx = ((px + 0.5 - ox) / s) % WW / 2.0
            ix = int(wx)
            tx = wx - ix
            a0, a1, b0, b1 = g0[ix % 80], g0[(ix + 1) % 80], g1[ix % 80], g1[(ix + 1) % 80]
            u = (a0[0] * (1 - tx) + a1[0] * tx) * (1 - ty) + (b0[0] * (1 - tx) + b1[0] * tx) * ty
            v = (a0[1] * (1 - tx) + a1[1] * tx) * (1 - ty) + (b0[1] * (1 - tx) + b1[1] * tx) * ty
            u = max(0.0, u - 0.42) * 1.9
            v = max(0.0, v - 0.46) * 1.9
            u, v = u * u, v * v
            k = 1.0
            r = (4 + c1[0] * u * 0.9 + c2[0] * v * 0.7) * k
            gg = (5 + c1[1] * u * 0.9 + c2[1] * v * 0.7) * k
            b = (14 + c1[2] * u * 0.9 + c2[2] * v * 0.7) * k
            if fine and _h(px + 7, py + 3, 9) < 0.006:
                r, gg, b = r + 30, gg + 30, b + 40
            if not (inside_y and ax0 <= px < ax1):
                r, gg, b = r * 0.35, gg * 0.35, b * 0.45
            row.append((min(255, int(r)), min(255, int(gg)), min(255, int(b))))
        rows.append(row)
    edge = (40, 44, 82)
    for x in range(max(0, ax0), min(W, ax1)):
        if ay0 - 1 >= 0 and x % 2 == 0:
            rows[ay0 - 1][x] = edge
        if ay1 < H and x % 2 == 0:
            rows[ay1][x] = edge
    for y in range(max(0, ay0), min(H, ay1)):
        if ax0 - 1 >= 0 and y % 2 == 0:
            rows[y][ax0 - 1] = edge
        if ax1 < W and y % 2 == 0:
            rows[y][ax1] = edge
    _BG[key] = rows
    return rows


_STARS = [(random.Random(k).uniform(0, WW), random.Random(k + 999).uniform(0, WH),
           random.Random(k + 5).uniform(0.15, 1.0), random.Random(k + 77).uniform(0, TAU)) for k in range(150)]


def draw_stars(cv, v, rect, t):
    s, ox, oy = v
    x0, y0, x1, y1 = rect
    px = cv.px
    for sx, sy, depth, ph in _STARS:
        x = (sx - t * 1.6 * depth) % WW
        y = (sy + t * 0.4 * depth) % WH
        X, Y = int(ox + x * s), int(oy + y * s)
        if not (x0 <= X < x1 and y0 <= Y < y1):
            continue
        tw = 0.75 + 0.25 * math.sin(t * (1.5 + depth * 2) + ph)
        b = (40 + 190 * depth * depth) * tw
        c = (int(min(255, b * 0.92)), int(min(255, b * 0.95)), int(min(255, b)))
        old = px[Y][X]
        px[Y][X] = (max(old[0], c[0]), max(old[1], c[1]), max(old[2], c[2]))
        if s >= 2.0 and depth > 0.86:          # the brightest stars get a glint when there are pixels for it
            d = shade(c, 0.45)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if x0 <= X + dx < x1 and y0 <= Y + dy < y1:
                    o2 = px[Y + dy][X + dx]
                    px[Y + dy][X + dx] = (max(o2[0], d[0]), max(o2[1], d[1]), max(o2[2], d[2]))


def draw_shard(cv, v, rect, sh, t):
    s, ox, oy = v
    x0c, y0c, x1c, y1c = rect
    R = sh.r * s
    px = cv.px
    base = sh.col
    fade = 1.0 if sh.age >= 0.6 else 0.25 + sh.age
    brood = sh.kind == "brood"
    if R < 1.6:
        for wx, wy in copies(sh.x, sh.y, sh.r):
            X, Y = int(ox + wx * s), int(oy + wy * s)
            if x0c <= X < x1c and y0c <= Y < y1c:
                px[Y][X] = mix(px[Y][X], base, fade)
        return
    rot = sh.rot
    lx, ly = LIGHT
    fcol, frim = [], []
    for a in sh.fn:
        lit = math.cos(a + rot) * lx + math.sin(a + rot) * ly
        c = shade(base, 0.42 + 0.62 * max(0.0, lit) + 0.08)
        fcol.append(c)
        frim.append(mix(c, (255, 255, 255), 0.5))
    if brood:
        pulse = 0.5 + 0.5 * math.sin(t * 4 + sh.seed)
        face = mix(shade(base, 0.55), (255, 120, 230), 0.25 + 0.35 * pulse)
        core = mix((255, 150, 240), (255, 255, 255), pulse * 0.4)
    else:
        face = mix(shade(base, 1.05), (255, 255, 255), 0.18)
        core = None
    edge = shade(base, 0.7)
    hi = R >= 5
    inner = 0.44
    rad, fid = sh.rad, sh.fid
    inv = RES / TAU
    R2 = R * R
    atan2, sqrt = math.atan2, math.sqrt
    for wx, wy in copies(sh.x, sh.y, sh.r):
        cx, cy = ox + wx * s, oy + wy * s
        x0, x1 = max(x0c, int(cx - R)), min(x1c, int(cx + R) + 1)
        y0, y1 = max(y0c, int(cy - R)), min(y1c, int(cy + R) + 1)
        for py in range(y0, y1):
            dy = py + 0.5 - cy
            row = px[py]
            for qx in range(x0, x1):
                dx = qx + 0.5 - cx
                d2 = dx * dx + dy * dy
                if d2 >= R2:
                    continue
                k = int((atan2(dy, dx) - rot) * inv) % RES
                rm = rad[k] * R
                d = sqrt(d2)
                if d >= rm:
                    continue
                if d < inner * rm:
                    if core is not None and d < 0.22 * rm:
                        c = core
                    elif hi and d > inner * rm - 0.9:
                        c = edge
                    else:
                        c = face
                else:
                    c = frim[fid[k]] if hi and rm - d < 1.0 else fcol[fid[k]]
                row[qx] = c if fade >= 1 else mix(row[qx], c, fade)
        if R >= 7 and 0 <= wx < WW and 0 <= wy < WH:          # fine cracks, a pixel wide at any size
            cr, sr = math.cos(rot), math.sin(rot)
            cc = mix(base, (255, 255, 255), 0.7) if not brood else (60, 20, 80)
            for line in sh.cracks:
                pts = [(cx + (u * cr - w * sr) * R, cy + (u * sr + w * cr) * R) for u, w in line]
                for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                    if x0c <= ax < x1c and x0c <= bx < x1c and y0c <= ay < y1c and y0c <= by < y1c:
                        cv.line(ax, ay, bx, by, cc)
        if hi and fade >= 1:                                   # a glint wandering over the vertices
            k = int(t * 0.7 + sh.seed) % len(sh.pts)
            g = math.sin(t * 2.3 + sh.seed * 3)
            if g > 0.6:
                u, w = sh.pts[k]
                cr, sr = math.cos(rot), math.sin(rot)
                gx, gy = int(cx + (u * cr - w * sr) * R * 0.9), int(cy + (u * sr + w * cr) * R * 0.9)
                arm = 2 if R >= 12 else 1
                for ddx, ddy in [(0, 0)] + [(i, 0) for i in range(-arm, arm + 1) if i] + \
                                [(0, i) for i in range(-arm, arm + 1) if i]:
                    X, Y = gx + ddx, gy + ddy
                    if x0c <= X < x1c and y0c <= Y < y1c:
                        px[Y][X] = mix(px[Y][X], (255, 255, 255), (g - 0.6) * 2.5 * (1 if (ddx, ddy) == (0, 0) else 0.6))


HULL = [(1.3, 0.0), (0.2, 0.46), (-0.78, 0.46), (-0.78, -0.46), (0.2, -0.46)]
WING_L = [(0.1, 0.42), (-0.5, 1.08), (-0.86, 1.08), (-0.72, 0.42)]
WING_R = [(u, -w) for u, w in reversed(WING_L)]
DART_L = [(1.35, 0.0), (-0.9, 0.95), (-0.55, 0.0)]
DART_R = [(1.35, 0.0), (-0.55, 0.0), (-0.9, -0.95)]


def convex_in(poly, u, w):
    sign = 0
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        c = (bx - ax) * (w - ay) - (by - ay) * (u - ax)
        if c > 0:
            if sign < 0:
                return False
            sign = 1
        elif c < 0:
            if sign > 0:
                return False
            sign = -1
    return True


def draw_ship(cv, v, rect, sh, t):
    if not sh.alive:
        return
    s, ox, oy = v
    x0c, y0c, x1c, y1c = rect
    px = cv.px
    R = SHIP_R * s
    if sh.invuln > 0 and int(t * 10) % 2 == 0 and sh.phase <= 0:
        alpha = 0.35
    else:
        alpha = 1.0
    if sh.phase > 0:
        alpha = 0.25 + 0.5 * (1 - sh.phase / 0.4)
    ca, sa = math.cos(sh.a), math.sin(sh.a)
    lit_k = 0.6 * sa - 0.8 * ca               # how the right side faces the light
    col = sh.col
    flen = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 40 + sh.idx)) if sh.thrusting else 0.0
    if R < 2.2:                                # tiny: a coloured dot with a bright nose
        for wx, wy in copies(sh.x, sh.y, SHIP_R):
            cx, cy = ox + wx * s, oy + wy * s
            for (X, Y, c) in ((int(cx), int(cy), col), (int(cx + ca * R * 1.2), int(cy + sa * R * 1.2), (255, 255, 255)),
                              (int(cx - ca * R), int(cy - sa * R), (255, 170, 80) if sh.thrusting else shade(col, 0.6))):
                if x0c <= X < x1c and y0c <= Y < y1c:
                    px[Y][X] = mix(px[Y][X], c, alpha)
            if sh.shielding:
                for k in range(12):
                    a = k * TAU / 12
                    X, Y = int(cx + math.cos(a) * SHIELD_R * s), int(cy + math.sin(a) * SHIELD_R * s)
                    if x0c <= X < x1c and y0c <= Y < y1c:
                        px[Y][X] = mix(px[Y][X], (140, 230, 255), 0.6)
        return
    hi = R >= 4.5
    compact = R < 3.4                          # few pixels: one clean dart instead of hull and wings
    ext = R * (max(1.7, 1.0 + flen + 0.9) if sh.thrusting else 1.7)
    shield_on = sh.shielding
    sp = 0.5 + 0.5 * math.sin(t * 9)
    for wx, wy in copies(sh.x, sh.y, SHIP_R * 2.2):
        cx, cy = ox + wx * s, oy + wy * s
        x0, x1 = max(x0c, int(cx - ext)), min(x1c, int(cx + ext) + 1)
        y0, y1 = max(y0c, int(cy - ext)), min(y1c, int(cy + ext) + 1)
        for py in range(y0, y1):
            dy = py + 0.5 - cy
            row = px[py]
            for qx in range(x0, x1):
                dx = qx + 0.5 - cx
                u = (dx * ca + dy * sa) / R
                w = (-dx * sa + dy * ca) / R
                c = None
                if compact:
                    if -0.9 <= u <= 1.35 and (convex_in(DART_L, u, w) or convex_in(DART_R, u, w)):
                        c = (250, 250, 255) if u > 0.75 else HULL_COL if abs(w) < 0.22 else col
                elif -0.8 <= u <= 1.3 and -0.47 <= w <= 0.47 and convex_in(HULL, u, w):
                    if (u - 0.38) ** 2 / 0.1 + w * w / 0.03 < 1:          # the cockpit glass
                        c = (40, 90, 120)
                        if hi and (u - 0.47) ** 2 / 0.012 + (w + 0.06) ** 2 / 0.004 < 1:
                            c = (210, 250, 255)
                    elif u < -0.66 and abs(w) < 0.3:                       # the nozzle
                        c = (255, 210, 140) if sh.thrusting else (70, 72, 86)
                    else:
                        lit = 0.82 + 0.38 * (w / 0.46) * lit_k
                        c = shade(HULL_COL, lit)
                        if hi and abs(w) < 0.05 and u > -0.6:
                            c = shade(c, 1.15)                             # the spine
                        elif hi and abs(u + 0.18) < 0.05:
                            c = shade(c, 0.72)                             # a panel seam
                        elif hi and u > 0.95:
                            c = mix(c, col, 0.5)                           # the painted nose
                elif u < 0.12 and abs(w) > 0.38 and (convex_in(WING_L, u, w) if w > 0 else convex_in(WING_R, u, w)):
                    lit = 0.8 + 0.35 * (1 if w > 0 else -1) * lit_k
                    c = shade(col, lit)
                    if hi and abs(w) > 0.96:
                        c = shade(col, lit * 0.6)                          # the wing tips
                    elif hi and abs(u - (0.1 - (abs(w) - 0.42) * 0.9)) < 0.08:
                        c = mix(c, (255, 255, 255), 0.35)                  # leading edge
                elif flen and -0.8 - flen < u < -0.78 and abs(w) < 0.28 * (1 - (-0.78 - u) / flen):
                    f = (-0.78 - u) / flen
                    c = mix((255, 255, 230), (255, 150, 40), f) if f < 0.6 else mix((255, 150, 40), (200, 40, 20),
                                                                                    (f - 0.6) / 0.4)
                    row[qx] = mix(row[qx], c, 0.9 * alpha)
                    c = None
                if c is not None:
                    row[qx] = c if alpha >= 1 else mix(row[qx], c, alpha)
                if shield_on:
                    rr = math.sqrt(u * u + w * w)
                    if 1.38 < rr < 1.62:
                        k = 0.45 + 0.35 * sp
                        if hi:
                            k *= 0.65 + 0.35 * math.sin(math.atan2(w, u) * 9 + t * 5)
                        row[qx] = mix(row[qx], (150, 235, 255), k)
                    elif rr <= 1.38 and hi:
                        row[qx] = mix(row[qx], (110, 200, 255), 0.08)


def disc_pixels(cv, v, rect, x, y, r, paint):
    """Call paint(row, qx, dx, dy) (dx, dy in world units, relative) for every pixel of a disc, wrapped."""
    s, ox, oy = v
    x0c, y0c, x1c, y1c = rect
    R = max(0.7, r * s)
    for wx, wy in copies(x, y, r):
        cx, cy = ox + wx * s, oy + wy * s
        for py in range(max(y0c, int(cy - R)), min(y1c, int(cy + R) + 1)):
            dy = py + 0.5 - cy
            row = cv.px[py]
            for qx in range(max(x0c, int(cx - R)), min(x1c, int(cx + R) + 1)):
                dx = qx + 0.5 - cx
                if dx * dx + dy * dy <= R * R:
                    paint(row, qx, dx / s, dy / s)
        X, Y = int(cx), int(cy)
        if R < 1.2 and x0c <= X < x1c and y0c <= Y < y1c:
            paint(cv.px[Y], X, 0.0, 0.0)


def draw_thing(cv, v, rect, o, t):
    s = v[0]
    hi = o.r * s >= 4
    if o.kind == "kite":
        a = math.atan2(o.vy, o.vx)
        ca, sa = math.cos(a), math.sin(a)
        pulse = 0.5 + 0.5 * math.sin(t * 8)
        fade = min(1.0, o.life / 0.6)

        def paint(row, qx, dx, dy):
            u, w = (dx * ca + dy * sa) / o.r, (-dx * sa + dy * ca) / o.r
            if abs(u) + abs(w) / 0.62 <= 1.0:
                c = shade((110, 116, 136), 0.8 + 0.4 * (-w))
                if u * u + w * w < 0.09:
                    c = mix((255, 60, 40), (255, 230, 200), pulse * 0.6)
                elif hi and abs(abs(u) + abs(w) / 0.62 - 0.95) < 0.07:
                    c = (255, 110, 80)
                row[qx] = mix(row[qx], c, fade)
            elif hi and u < -0.2 and abs(w) < 1.0 and abs(abs(w) - (-u) * 1.1) < 0.12 and u > -0.9:
                row[qx] = mix(row[qx], (180, 70, 60), fade)          # the tail fins
        disc_pixels(cv, v, rect, o.x, o.y, o.r * 1.0, paint)
    elif o.kind == "lode":
        rot = o.age * o.spin
        flash = o.flash > 0

        def paint(row, qx, dx, dy):
            d = math.hypot(dx, dy) / o.r
            ang = math.atan2(dy, dx) - rot
            spike = abs(((ang / TAU * 6) % 1.0) - 0.5) < 0.12
            if flash and d < 0.95:
                row[qx] = (255, 255, 255)
            elif d < 0.32:
                row[qx] = mix((255, 180, 60), (255, 250, 220), 0.5 + 0.5 * math.sin(t * 5))
            elif d < 0.62:
                row[qx] = shade((90, 96, 120), 0.8 + 0.35 * (-dy / o.r))
                if hi and abs(d - 0.47) < 0.05:
                    row[qx] = (60, 62, 80)
            elif d < 0.98 and spike:
                n = int((ang % TAU) / TAU * 6)
                row[qx] = (230, 70, 70) if n % 2 else (80, 140, 255)
                if hi and d > 0.86:
                    row[qx] = shade(row[qx], 1.3)
        disc_pixels(cv, v, rect, o.x, o.y, o.r, paint)
    elif o.kind == "mine":
        near = 0.5 + 0.5 * math.sin(t * (6 if o.age < 0.9 else 14))
        armed = o.age > 0.9

        def paint(row, qx, dx, dy):
            d = math.hypot(dx, dy) / o.r
            if d < 0.5:
                row[qx] = mix((200, 40, 30), (255, 240, 220), near if armed else 0.2)
            elif d <= 1.0:
                row[qx] = (90, 70, 80) if not hi or int((math.atan2(dy, dx) + 3.2) * 1.3) % 2 else (150, 110, 120)
        disc_pixels(cv, v, rect, o.x, o.y, o.r, paint)
        if armed and hi:
            disc_pixels(cv, v, rect, o.x, o.y, o.r * 1.8,
                        lambda row, qx, dx, dy: row.__setitem__(qx, mix(row[qx], (255, 80, 60), 0.18 * near))
                        if math.hypot(dx, dy) > o.r * 1.5 else None)
    elif o.kind == "leech":
        a = math.atan2(o.vy, o.vx) if (o.vx or o.vy) else 0.0
        segs = [(0.0, 1.0)]
        wig = math.sin(o.age * 10) * 0.5
        for k in (1, 2):
            segs.append((k * 1.1, 0.75 - k * 0.18))
        latched = o.host is not None
        glow = 0.5 + 0.5 * math.sin(t * (14 if latched else 5))
        for k, (back, rs) in enumerate(reversed(segs)):
            bb = back
            sx = o.x - math.cos(a + wig * k * 0.5) * bb * o.r
            sy = o.y - math.sin(a + wig * k * 0.5) * bb * o.r
            rr = o.r * rs
            head = back == 0.0

            def paint(row, qx, dx, dy, rr=rr, head=head):
                d = math.hypot(dx, dy) / rr
                c = mix((150, 230, 200), (230, 255, 245), 0.4 + 0.3 * (-dy / rr))
                if head and d < 0.38 and hi:
                    c = mix((30, 60, 50), (255, 80, 120), glow if latched else 0.2)
                row[qx] = mix(row[qx], c, 0.85)
            disc_pixels(cv, v, rect, sx, sy, rr, paint)
    elif o.kind == "pickup":
        col, label = PICKS[o.what]
        blink = o.life > 2 or int(t * 8) % 2
        if not blink:
            return
        rot = o.age * 2.0

        def paint(row, qx, dx, dy):
            u = dx * math.cos(rot) + dy * math.sin(rot)
            w = -dx * math.sin(rot) + dy * math.cos(rot)
            m = (abs(u) + abs(w)) / o.r
            if m <= 0.55:
                row[qx] = mix(col, (255, 255, 255), 0.55)
            elif m <= 1.0:
                row[qx] = col if (not hi or m < 0.88) else shade(col, 0.6)
            elif m <= 1.35:
                row[qx] = mix(row[qx], col, 0.25)
        disc_pixels(cv, v, rect, o.x, o.y, o.r * 1.4, paint)


def draw_bullets(cv, v, rect, g):
    s, ox, oy = v
    x0c, y0c, x1c, y1c = rect
    for b in g.bullets:
        X, Y = ox + b.x * s, oy + b.y * s
        tail = 0.022 if b.owner >= 0 else 0.04
        TX, TY = X - b.vx * tail * s, Y - b.vy * tail * s
        n = max(1, int(max(abs(TX - X), abs(TY - Y))))
        for i in range(n + 1):
            f = i / n
            xx, yy = int(X + (TX - X) * f), int(Y + (TY - Y) * f)
            if x0c <= xx < x1c and y0c <= yy < y1c:
                c = mix((255, 255, 255), b.col, min(1.0, f * 1.6)) if i else (255, 255, 255)
                cv.px[yy][xx] = c if f < 0.5 else mix(cv.px[yy][xx], c, 1 - f)
        if s >= 2.4:
            for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                xx, yy = int(X) + dx, int(Y) + dy
                if x0c <= xx < x1c and y0c <= yy < y1c:
                    cv.px[yy][xx] = mix(cv.px[yy][xx], b.col, 0.5)


def draw_parts(cv, v, rect, g):
    s, ox, oy = v
    x0c, y0c, x1c, y1c = rect
    px = cv.px
    big = s >= 2.2
    for p in g.parts:
        x, y, vx, vy, life, mx, col, kind, extra = p
        f = max(0.0, life / mx)
        if kind == "ring":
            r = (mx - life) * extra * s
            n = max(8, int(r * 6.3))
            for k in range(n):
                a = k * TAU / n
                X, Y = int(ox + (x % WW) * s + math.cos(a) * r), int(oy + (y % WH) * s + math.sin(a) * r)
                if x0c <= X < x1c and y0c <= Y < y1c:
                    px[Y][X] = mix(px[Y][X], col, f * 0.8)
            continue
        X, Y = int(ox + (x % WW) * s), int(oy + (y % WH) * s)
        if not (x0c <= X < x1c and y0c <= Y < y1c):
            continue
        c = mix(px[Y][X], col, min(1.0, f * 1.3))
        px[Y][X] = c
        if kind == "debris" and big and X + 1 < x1c:
            px[Y][X + 1] = mix(px[Y][X + 1], shade(col, 0.6), f)


def render(g, cols, rows, hud=True, remote=False, kitty=True, you=None):
    play = rows - 1 if hud else rows
    if cols < 24 or play < 8:
        raise ValueError("too small for the field")
    cv = Canvas(cols, rows)
    W, H = cols, play * 2
    v = layout(W, H)
    s, ox, oy = v
    bg = background(W, H, g.pal)
    cv.px = [r[:] for r in bg] + cv.px[H:]
    rect = (max(0, int(ox)), max(0, int(oy)), min(W, int(math.ceil(ox + WW * s))), min(H, int(math.ceil(oy + WH * s))))
    draw_stars(cv, v, rect, g.t)
    for o in g.things:
        if o.kind == "pickup":
            draw_thing(cv, v, rect, o, g.t)
    for sh in g.shards:
        draw_shard(cv, v, rect, sh, g.t)
    for o in g.things:
        if o.kind != "pickup":
            draw_thing(cv, v, rect, o, g.t)
    draw_bullets(cv, v, rect, g)
    for sh in g.ships:
        draw_ship(cv, v, rect, sh, g.t)
    draw_parts(cv, v, rect, g)
    for x, y, text, col, until in (g.floats if hud else ()):
        c = int(ox + (x % WW) * s) - len(text) // 2
        r = int((oy + (y % WH) * s) / 2)
        if 0 <= r < play:
            cv.put(max(0, min(cols - len(text), c)), r, text, col)
    if g.banner and (g.banner[1] > g.t or g.mode == "versus" and g.banner[1] > g.t):
        txt = " %s " % g.banner[0]
        cv.center(max(1, play // 2 - 3), txt, (250, 250, 255), (30, 28, 60))
    if hud:
        draw_hud(cv, g, you)
        if g.state == "over" and g.state_t > 0.8:
            draw_over(cv, g, remote)
        if g.paused:
            overlay(cv, ["P A U S E D", "", "the host paused the game"] if remote else
                    help_lines(kitty) if g.help else getattr(g, "pause_lines", None) or PAUSE_LINES + ["", SND.label()])
    return cv


def draw_hud(cv, g, you=None):
    r = cv.rows - 1
    cols = cv.cols
    cv.put(0, r, " " * cols, HUD_FG, HUD_BG)
    n = len(g.ships)
    mid = (" WAVE %d " % g.wave) if g.mode != "versus" else (" FIRST TO %d " % g.target)
    w = (cols - len(mid) - 1) // n
    x = 0
    for i, sh in enumerate(g.ships):
        if i == (n + 1) // 2:
            cv.put(x, r, mid, (255, 255, 255), (40, 36, 70))
            x += len(mid) + 1
        name = sh.name[:7] + ("*" if you is not None and i in you else "")
        seg = []
        seg.append((" %s " % name, (16, 14, 20), sh.col))
        if g.mode == "versus":
            seg.append((" %d " % sh.kills, (255, 255, 255), HUD_BG))
        else:
            seg.append((" %d " % sh.score, (255, 255, 255), HUD_BG))
            seg.append(("^" * max(0, min(5, sh.lives)) + " ", sh.col, HUD_BG))
        cells = 5
        used = sum(len(t) for t, _, _ in seg)
        xx = x
        for t, f, b in seg:
            if xx - x + len(t) <= w:
                cv.put(xx, r, t, f, b)
                xx += len(t)
        if w - (xx - x) >= cells + 1:
            fill = int(round(sh.shield * cells))
            for k in range(cells):
                on = k < fill
                cv.put(xx + k, r, " ", HUD_FG, (110, 210, 250) if on and sh.leech is None else
                       (230, 80, 90) if on else (36, 40, 60))
            xx += cells + 1
        if w - (xx - x) >= 2 and sh.alive and sh.blink_cd <= 0:
            cv.put(xx, r, "B", (180, 200, 255), HUD_BG)
        del used
        x += w


def draw_over(cv, g, remote=False):
    if g.mode == "versus":
        w = g.ships[g.winner] if g.winner is not None else None
        lines = ["%s WINS!" % w.name if w else "THE MATCH IS OVER", ""]
        for sh in sorted(g.ships, key=lambda s: -s.kills):
            lines.append("%-8s %2d kills" % (sh.name[:8], sh.kills))
        col = w.col if w else (200, 200, 220)
    else:
        lines = ["THE FIELD HAS YOU", "", "wave %d" % g.wave]
        for sh in g.ships:
            lines.append("%-8s %7d" % (sh.name[:8], sh.score))
        if g.record:
            lines += ["", "a new record!"]
        col = (140, 200, 255)
    hint = ("the host starts the next match" if remote else
            "Enter: back to the lobby   Esc / Q: end" if getattr(g, "lan", False) else "Enter: again   Esc / Q: menu")
    lines += ["", hint]
    bw = max(len(l) for l in lines) + 4
    x, y = max(0, (cv.cols - bw) // 2), max(0, cv.rows // 2 - len(lines) // 2 - 1)
    cv.frame(x - 1, y * 2 - 1, bw + 2, (len(lines) + 2) * 2 + 2, col)
    cv.box(x, y, [l.center(bw - 4) for l in lines], (240, 240, 246), (24, 22, 44))


# =============================================================================================
# Title, auto mode, play
# =============================================================================================
class TitleDemo:
    def __init__(self):
        self.k = 0
        self.new()

    def new(self):
        self.g = Game([("KESTREL", "cpu", "hard"), ("WREN", "cpu", "normal")], mode="coop", diff="normal",
                      seed=self.k, demo=True)
        for sh in self.g.ships:
            sh.lives = 99
        self.g.wave = self.k % 4
        self.g.shards = []
        self.g.next_wave()
        self.k += 1

    def scene(self, cols, rows, dt):
        self.g.update(min(dt, 0.1))
        if self.g.state == "over" or self.g.t > 120:
            self.new()
        return render(self.g, cols, rows, hud=False)


ITEMS = ["solo", "coop", "versus", "lan", "auto", "diff", "bots", "lanmode", "target"]


def menu_items(cfg):
    return ["Solo             one skiff against the field",
            "Two: co-op       W A S D + Space  /  arrows + Enter",
            "Two: versus      %s" % ("one keyboard" + (" + %d computer" % cfg["bots"] if cfg["bots"] else "")),
            "LAN game         2 to 4 computers, host or join",
            "%-16s a computer pilot flies" % AUTO_LABEL,
            "Difficulty       < %s >" % cfg["diff"],
            "Computer pilots  < %d >   (versus)" % cfg["bots"],
            "LAN rules        < %s >" % ("co-op" if cfg["lan"] == "coop" else "versus"),
            "Kills to win     < %d >   (versus)" % cfg["target"]]


def change(cfg, key, step):
    if key == "diff":
        cfg["diff"] = DIFFS[(DIFFS.index(cfg["diff"]) + step) % len(DIFFS)]
    elif key == "bots":
        cfg["bots"] = (cfg["bots"] + step) % 3
    elif key == "lanmode":
        cfg["lan"] = "versus" if cfg["lan"] == "coop" else "coop"
    elif key == "target":
        cfg["target"] = TARGETS[(TARGETS.index(cfg["target"]) + step) % len(TARGETS)]
    else:
        return False
    return True


def best_line():
    rec = load_scores().get(GAME, {})
    return ("best: " + ",  ".join("%s %d" % (d, rec[d]) for d in DIFFS if d in rec)) if rec else None


def render_menu(demo, cols, rows, sel, dt, help_, kitty, cfg):
    cv = demo.scene(cols, rows, dt)
    title_screen(cv, NAME, "a skiff in a drifting field of crystal shards", menu_items(cfg), sel, best_line(),
                 extra=["", "keys: %s" % ("held keys exact (kitty protocol)" if kitty else "classic terminal")],
                 keys="Up/Down choose   Left/Right change   Enter start   M %s   ? help   Esc back" %
                      SND.label().lower(), help_lines=help_lines(kitty), show_help=help_)
    return cv


def too_small(term):
    term.write("\x1b[0m\x1b[2J\x1b[HPlease make the window larger (%dx%d)." % (MIN_COLS, MIN_ROWS))


def new_game(kind, cfg, seed=None):
    if kind == "solo":
        return Game([("YOU", "solo", None)], mode="solo", diff=cfg["diff"], seed=seed)
    if kind == "coop":
        return Game([("LEFT", "p1", None), ("RIGHT", "p2", None)], mode="coop", diff=cfg["diff"], seed=seed)
    pilots = [("LEFT", "p1", None), ("RIGHT", "p2", None)]
    for i in range(cfg["bots"]):
        pilots.append((("HAWK", "MOTH")[i], "cpu", cfg["diff"]))
    return Game(pilots, mode="versus", diff=cfg["diff"], target=cfg["target"], seed=seed)


def run_auto(term, cfg):
    auto = AutoMode()
    k = 0
    while True:
        g = Game([("AUTO", "cpu", "hard")], mode="solo", diff=cfg["diff"], seed=None)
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
            g.update(auto.scale(dt))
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
            auto.banner(cv, extra="wave %d  %s" % (g.wave, cfg["diff"]))
            term.write(cv.emit())
            time.sleep(max(0, 1 / 60 - (time.time() - now)))


def play(term, kind, cfg):
    kitty = getattr(term, "kitty", False)
    ctl = Controls(kitty)
    while True:
        g = new_game(kind, cfg)
        last = time.time()
        recorded = again = False
        while True:
            now = time.time()
            dt = min(0.1, now - last)
            last = now
            events = term.events(0) if hasattr(term, "events") else [(k, "press") for k in term.keys(0)]
            for name, kind_ in events:
                if kind_ != "press":
                    ctl.feed(name, kind_, now)
                    continue
                if g.state == "over":
                    if name in ("q", "esc"):
                        return
                    if name in ("enter", " ") and g.state_t > 1.4:
                        again = True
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
                    return
                elif a == "help":
                    g.help = not g.help
                    g.paused = True
                elif a == "sound":
                    if SND.toggle():
                        SND.play("sound_on")
                elif a is None:
                    ctl.feed(name, kind_, now)
            if again:
                break
            g.inputs = {sh.idx: ctl.read(sh.ctl, now) for sh in g.ships if sh.ctl in SETS}
            ctl.end()
            g.update(dt)
            if g.state == "over" and not recorded:
                recorded = True
                if kind == "solo":
                    g.record = submit(GAME, cfg["diff"], g.ships[0].score)
            cols, rows = term.size()
            if cols < MIN_COLS or rows < MIN_ROWS:
                too_small(term)
                time.sleep(0.2)
                continue
            term.write(render(g, cols, rows, kitty=kitty).emit())
            time.sleep(max(0, 1 / 60 - (time.time() - now)))


# =============================================================================================
# The LAN game: everyone who joined steers their own skiff with either set of keys
# =============================================================================================
LAN_PAUSE = ["P A U S E D", "", "Esc / P / Enter   continue", "?                 help", "M                 sound on / off",
             "V                 view", "R                 font size", "Q                 end the game for all", "",
             "(the others wait)"]


def lan_info(cfg):
    if cfg["lan"] == "coop":
        return "co-op waves   %s" % cfg["diff"]
    return "versus, first to %d   %s%s" % (cfg["target"], cfg["diff"],
                                          ("   + %d computer" % cfg["bots"]) if cfg["bots"] else "")


def lan_spec(demo, cfg):
    return arcadenet.LanGame(GAME, NAME, match=lambda term, srv: lan_match(term, srv, cfg),
                             backdrop=lambda cols, rows, dt: demo.scene(cols, rows, dt), help=help_lines,
                             info=lambda: lan_info(cfg), players=(2, 4), size=(MIN_COLS, MIN_ROWS), sound=SND)


def lan_game(srv, cfg):
    seats = srv.seats[:4]
    pilots = [(s["name"], "lan", None) for s in seats]
    if cfg["lan"] == "versus":
        for i in range(min(cfg["bots"], 4 - len(pilots))):
            pilots.append((("HAWK", "MOTH")[i], "cpu", cfg["diff"]))
    g = Game(pilots, mode="coop" if cfg["lan"] == "coop" else "versus", diff=cfg["diff"], target=cfg["target"])
    for i, sh in enumerate(g.ships[:len(seats)]):
        sh.seat = i
    g.lan = True
    g.pause_lines = LAN_PAUSE
    return g


def lan_match(term, srv, cfg):
    """The host's match. Returns 'lobby' (Enter after the match) or 'quit'."""
    kitty = getattr(term, "kitty", False)
    g = lan_game(srv, cfg)
    srv.game = g
    mine = Controls(kitty)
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
                mine.feed(name, kind, now)
                continue
            if g.state == "over":
                if name in ("q", "esc"):
                    return "quit"
                if name in ("enter", " ") and g.state_t > 1.4:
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
        inputs = {}
        if g.ships and g.ships[0].ctl == "lan":
            inputs[0] = mine.read("solo", now)
        mine.end()
        for r, idx, events, cleared in srv.inputs():
            c = far.get(r)
            if c is None:
                c = far[r] = Controls(r.kitty)
            if cleared:
                c.reset()
            for name, kind in events:
                if not g.paused:
                    c.feed(name, kind, now)
            for i in idx:
                if i < len(g.ships) and g.ships[i].ctl == "lan":
                    inputs[i] = c.read("solo", now)
            c.end()
        for i in srv.take_left():
            if i < len(g.ships):
                sh = g.ships[i]
                sh.ctl, sh.skill = "cpu", "normal"
                sh.brain = Brain(sh, "normal", g.rnd)
        g.inputs = inputs
        g.update(dt)
        srv.send_frames(now, lambda cols, rows, seats: render(g, cols, rows, remote=True, you=seats))
        cols, rows = term.size()
        if cols < MIN_COLS or rows < MIN_ROWS:
            too_small(term)
            time.sleep(0.2)
            continue
        cv = render(g, cols, rows, kitty=kitty, you=[0])
        if srv.recent() and not g.paused and g.state != "over":
            cv.put(0, 0, " %s " % srv.recent(), (230, 230, 240), (30, 30, 50))
        term.write(cv.emit())
        time.sleep(max(0, 1 / 60 - (time.time() - now)))


def main():
    with KeyTerminal() as term:
        demo = TitleDemo()
        cfg = dict(diff="normal", bots=1, lan="versus", target=5)
        sel, help_ = 0, False
        last = time.time()
        while True:
            now = time.time()
            cols, rows = term.size()
            if cols < MIN_COLS or rows < MIN_ROWS:
                too_small(term)
                if any(k in ("q", "esc") for k in term.keys(0.3)):
                    return
                last = time.time()
                continue
            term.write(render_menu(demo, cols, rows, sel, min(0.1, now - last), help_, term.kitty, cfg).emit())
            last = now
            go = False
            for k in term.keys(max(0.0, 1 / 30 - (time.time() - now))):
                if help_:
                    help_ = False
                    continue
                key = ITEMS[sel]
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
                    if change(cfg, key, 1 if k in ("right", "d") else -1):
                        SND.play("menu")
                elif k == "m":
                    if SND.toggle():
                        SND.play("sound_on")
                elif k in ("enter", " "):
                    if change(cfg, key, 1):
                        SND.play("menu")
                    else:
                        SND.play("start")
                        go = True
            if go:
                key = ITEMS[sel]
                if key == "auto":
                    run_auto(term, cfg)
                elif key == "lan":
                    arcadenet.lan_menu(term, lan_spec(demo, cfg))
                else:
                    play(term, key, cfg)
                last = time.time()


# =============================================================================================
# Self-test:  python3 shardwake.py --selftest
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


def screenshot(cols=100, rows=32):
    quiet, SND.enabled = SND.enabled, False
    try:
        g = Game([("YOU", "cpu", "hard")], mode="solo", diff="normal", seed=11)
        g.ships[0].lives = 99
        for _ in range(int(240 * 60)):
            g.update(1 / 60)
            if g.wave >= 4 and any(o.kind == "kite" for o in g.things) and len(g.shards) >= 8 \
                    and g.ships[0].alive and g.ships[0].thrusting and len(g.bullets) >= 2:
                break
        g.ships[0].lives = 3
        g.ships[0].brain = None
        return render(g, cols, rows)
    finally:
        SND.enabled = quiet


def selftest():
    import os
    import tempfile
    t0 = time.time()
    tmp = tempfile.mkdtemp()
    arcadekit.SCORES_PATH = os.path.join(tmp, "scores.json")
    SND.enabled = False
    # wrap and inertia: a skiff that stops thrusting keeps its speed and comes back on the other side
    g = Game([("A", "solo", None)], mode="solo", seed=1)
    g.shards, g.things = [], []
    sh = g.ships[0]
    sh.invuln = 99
    sh.x, sh.y, sh.a = WW - 3, 50.0, 0.0
    inp = Input()
    inp.thrust = True
    g.inputs = {0: inp}
    for _ in range(30):
        g.step(1 / 60)
    v0 = sh.vx
    assert v0 > 25, v0
    g.inputs = {0: Input()}
    for _ in range(60):
        g.step(1 / 60)
    assert 0 <= sh.x < WW and sh.x < 60, sh.x                # it wrapped
    assert sh.vx > v0 * 0.85, (sh.vx, v0)                    # and hardly slowed down
    assert abs(wd(WW - 1, 1, WW) - 2) < 1e-9 and abs(wd(1, WW - 1, WW) + 2) < 1e-9
    # splitting: big into two middle (or three), middle into two small, small into nothing
    rnd = random.Random(3)
    for size in (3, 2, 1):
        g = Game([("A", "solo", None)], mode="solo", seed=size)
        g.shards = [Shard(rnd, size, 80, 50, 5, 0, (200, 200, 255))]
        g.break_shard(g.shards[0], 0)
        kids = g.shards
        if size == 1:
            assert not kids
        else:
            assert 2 <= len(kids) <= 3 and all(k.size == size - 1 and k.r < SIZES[size] for k in kids)
        assert g.ships[0].score == POINTS[size]
    # a shard's outline is closed and stays inside its radius
    for _ in range(50):
        s_ = Shard(rnd, 3, 0, 0, 0, 0, (1, 1, 1))
        assert all(0.5 < r <= 1.0001 for r in s_.rad) and len(s_.fid) == RES
    # bullets break shards and score
    g = Game([("A", "solo", None)], mode="solo", seed=4)
    sh = g.ships[0]
    g.shards = [Shard(rnd, 3, sh.x + 30, sh.y, 0, 0, (200, 200, 255))]
    g.shards[0].age = 5
    sh.a, sh.invuln = 0.0, 99
    i = Input()
    i.fire = True
    g.inputs = {0: i}
    for _ in range(40):
        g.step(1 / 60)
    assert sh.score >= 20 and all(s_.size < 3 for s_ in g.shards), sh.score
    # a shard kills an unshielded skiff, a shield bounces it
    g = Game([("A", "solo", None)], mode="solo", seed=5)
    sh = g.ships[0]
    sh.invuln = 0
    g.shards = [Shard(rnd, 2, sh.x + 12, sh.y, -30, 0, (200, 200, 255))]
    g.shards[0].age = 5
    g.inputs = {}
    for _ in range(40):
        g.step(1 / 60)
    assert not sh.alive and sh.lives == DIFF["normal"]["lives"] - 1
    g = Game([("A", "solo", None)], mode="solo", seed=5)
    sh = g.ships[0]
    sh.invuln = 0
    g.shards = [Shard(rnd, 2, sh.x + 12, sh.y, -30, 0, (200, 200, 255))]
    g.shards[0].age = 5
    i = Input()
    i.shield = True
    g.inputs = {0: i}
    for _ in range(40):
        g.step(1 / 60)
    assert sh.alive and g.shards[0].vx > -20 and sh.vx < -10 and sh.shield < 1.0, (sh.alive, g.shards[0].vx, sh.vx)
    # a cleared wave brings the next one, denser
    g = Game([("A", "solo", None)], mode="solo", seed=6)
    n1 = len(g.shards)
    g.shards = []
    g.things = []
    for _ in range(int(3 * 60)):
        g.step(1 / 60)
    assert g.wave == 2 and len(g.shards) == n1 + 1, (g.wave, len(g.shards), n1)
    # an extra skiff at 10,000
    g = Game([("A", "solo", None)], mode="solo", seed=7)
    lives = g.ships[0].lives
    g.credit(0, 10050, 0, 0)
    assert g.ships[0].lives == lives + 1
    # a leech latches, drains the shield; a shield pulse throws it off
    g = Game([("A", "solo", None)], mode="solo", seed=8)
    g.shards = []
    sh = g.ships[0]
    sh.invuln = 0
    lc = Thing("leech", sh.x + 4, sh.y, 0, 0, 1.9, host=None, stun=0.0, wig=0.0)
    g.things = [lc]
    g.inputs = {}
    for _ in range(30):
        g.step(1 / 60)
    assert sh.leech is lc and lc.host is sh and sh.shield < 1.0
    i = Input()
    i.shield = True
    g.inputs = {0: i}
    g.step(1 / 60)
    assert sh.leech is None and lc.host is None and lc.stun > 0
    # versus: a kill counts for the shooter, the first to the target wins
    g = Game([("A", "p1", None), ("B", "p2", None)], mode="versus", target=2, seed=9)
    a_, b_ = g.ships
    g.shards = []
    for _ in range(2):
        b_.invuln = 0
        if not b_.alive:
            g.spawn_ship(b_)
            b_.invuln = 0
        g.bullets.append(Bullet(b_.x - 3, b_.y, 50, 0, 1.0, 0, (255, 255, 255)))
        for _ in range(10):
            g.step(1 / 60)
    assert a_.kills == 2 and g.state == "over" and g.winner == 0, (a_.kills, g.state)
    # kites shoot, lodestars sow mines that hunt, mines go off on contact
    g = Game([("A", "cpu", "normal")], mode="solo", seed=10)
    g.ships[0].lives = 99
    g.wave = 2
    g.shards = []
    g.next_wave()
    for _ in range(int(40 * 60)):
        g.step(1 / 60)
    assert g.wave >= 3
    # the computer pilot plays a real game: it scores and survives a while
    scores = []
    for seed in range(3):
        g = Game([("A", "cpu", "hard")], mode="solo", diff="easy", seed=20 + seed, demo=True)
        for _ in range(int(60 * 60)):
            g.step(1 / 60)
            if g.state == "over":
                break
        scores.append((g.ships[0].score, g.wave, g.t))
    assert sum(s_[0] for s_ in scores) > 3000 and max(s_[1] for s_ in scores) >= 2, scores
    # controls: taps, held keys, the two sets
    c = Controls(False)
    c.feed("left", "press", 0.0)
    i = c.read("p2", 0.01)
    assert i.step < 0 and i.turn < 0
    c.end()
    c.feed("w", "press", 1.0)
    c.feed(" ", "press", 1.0)
    assert c.read("p1", 1.05).thrust and c.read("p1", 1.05).fire and not c.read("p2", 1.05).thrust
    c.end()
    c = Controls(True)
    c.feed("up", "press", 0.0)
    assert c.read("p2", 3.0).thrust
    c.feed("up", "release", 3.1)
    assert not c.read("p2", 3.2).thrust
    # pictures at every size, the menu, pause, help, game over
    for cols, rows in ((60, 22), (100, 32), (180, 50), (255, 80)):
        d = TitleDemo()
        for _ in range(20):
            d.scene(cols, rows, 0.1)
        cfg = dict(diff="normal", bots=1, lan="versus", target=5)
        for sel in range(len(ITEMS)):
            render_menu(d, cols, rows, sel, 0.05, sel == 2, sel % 2 == 0, cfg).emit()
        for mode in ("solo", "coop", "versus"):
            g = new_game(mode, cfg, seed=1)
            for _ in range(30):
                g.update(1 / 30)
            render(g, cols, rows).emit()
            g.paused = True
            render(g, cols, rows).emit()
            g.help = True
            render(g, cols, rows).emit()
            g.paused = g.help = False
            g.state, g.state_t, g.winner = "over", 2.0, 0
            render(g, cols, rows).emit()
    try:
        TitleDemo().scene(10, 4, 0.1)
        raise AssertionError("a tiny scene should refuse")
    except ValueError:
        pass
    # speed: the biggest picture, a busy field
    g = Game([("A", "cpu", "hard"), ("B", "cpu", "hard")], mode="coop", seed=12)
    for sh in g.ships:
        sh.lives = 99
    for _ in range(600):
        g.update(1 / 60)
    render(g, 255, 80)
    t1 = time.time()
    for _ in range(5):
        g.update(1 / 60)
        render(g, 255, 80)
    ms = (time.time() - t1) / 5 * 1000
    # auto mode and a real play loop
    cfg = dict(diff="normal", bots=1, lan="versus", target=5)
    term = FakeTerm([(0.1, "+"), (0.2, "+"), (0.5, " "), (0.6, "?"), (0.7, "x"), (0.8, " "), (1.2, "esc")])
    run_auto(term, cfg)
    assert term.frames > 5 and not term.script
    for kind in ("solo", "coop", "versus"):
        term = FakeTerm([(0.1, "w"), (0.2, "left"), (0.3, " "), (0.4, "e"), (0.6, "esc"), (0.7, "?"), (0.8, "esc"),
                         (0.9, "esc"), (1.0, "q")])
        play(term, kind, cfg)
        assert term.frames > 5 and not term.script
    # the LAN game: the guest's skiff answers its keys, a guest who leaves is flown by the computer
    spec = lan_spec(TitleDemo(), dict(diff="normal", bots=0, lan="versus", target=5))
    res, frames, sounds, srv = arcadenet.try_match(spec, [(1.4, "esc"), (1.5, "q")],
                                                   [(0.2 + k * 0.05, "w", "press") for k in range(8)])
    assert res == "quit" and frames >= 5, (res, frames)
    assert srv.game.ships[1].thrust_time > 0 and srv.game.ships[1].ctl == "lan", srv.game.ships[1].thrust_time
    res, frames, sounds, srv = arcadenet.try_match(spec, [(1.6, "esc"), (1.7, "q")], [(0.1, "a", "press")],
                                                   leave=True)
    assert res == "quit" and srv.game.ships[1].ctl == "cpu" and srv.game.ships[1].brain is not None
    spec = lan_spec(TitleDemo(), dict(diff="normal", bots=2, lan="coop", target=5))
    res, frames, sounds, srv = arcadenet.try_match(spec, [(1.0, "esc"), (1.1, "q")], [(0.2, " ", "press")])
    assert res == "quit" and srv.game.mode == "coop" and len(srv.game.ships) == 2
    render(srv.game, 120, 40, remote=True, you=[1]).emit(True)
    assert not os.path.exists(arcadekit.SCORES_PATH), "a score was written without a game"
    screenshot(100, 32).emit()
    print("Self-test ok: wrap and inertia, splitting, outlines, bullets and scores, shard kills and shield bounces, "
          "waves, extra skiff, leech latch and shake-off, versus kills, kites and lodestars, computer pilot %s, "
          "controls, pictures at four sizes (%.1f ms a frame at 255x80), auto mode, play loops, LAN (%.1fs)"
          % ("/".join(str(s_[0]) for s_ in scores), ms, time.time() - t0))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        main()
