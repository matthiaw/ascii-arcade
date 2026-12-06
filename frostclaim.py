#!/usr/bin/env python3
# Copyright (c) 2026 Matthias Wegner
# SPDX-License-Identifier: MIT (see the LICENSE file)
"""FROSTCLAIM - claim a frozen lake, one carved line at a time.

A skater glides along the snowy shore of a lake at night. The open middle is thin ice over dark water; whoever
skates out onto it carves a line behind the blades. Bring the line back to solid ice and every part of the lake
that holds no wisp freezes solid and becomes yours. Ice wisps drift across the open ice and bounce off the solid
edges: if one touches your unfinished line, the line breaks and you lose a skater. Crack runners prowl the solid
ice and hunt along the edges; thaw wisps melt the ice they bounce off; sparks are wisps in a hurry. Claim 75 % of
the lake to move on to the next one: a moonlit lake, an aurora fjord, a glacier at dawn and a storm reach, then
round again, faster.

Carve slowly (C or Space toggles it) and a claim made entirely at slow speed counts double. Starflakes on the open
ice reward whoever encloses them: a freeze of every wisp, a bonus or a spare skater.

Keys: arrows / W A S D skate, C / Space slow carve on / off, Esc / P pause, ? help, V view, M sound.

Part of the ASCII ARCADE. Pure Python 3, no dependencies (macOS / Linux, truecolor terminal recommended).
Run:        python3 frostclaim.py
Self-test:  python3 frostclaim.py --selftest
"""
import math
import random
import sys
import time
from collections import deque

from arcadekit import (AUTO_LABEL, PAUSE_LINES, AutoMode, Canvas, HeldKeys, KeyTerminal, clamp, load_scores, mix,
                       overlay, scale_art, shade, shared_key, submit, title_screen)
from arcadesound import Sound

GAME = "frostclaim"
GW, GH, BORDER = 58, 40, 2            # the lake: a fixed grid, the same in every window
INTERIOR = (GW - 2 * BORDER) * (GH - 2 * BORDER)
WATER, ICE, TRAIL = 0, 1, 2
QUOTA = 0.75
P_SPEED, P_SLOW = 11.0, 5.5           # skater speed in cells per second: normal, slow carve
W_SPEED, R_SPEED = 7.2, 5.2           # wisps and crack runners
EXTRA_LIFE = 25000
MIN_COLS, MIN_ROWS = 60, 22
DIRS = {"up": (0, -1), "w": (0, -1), "down": (0, 1), "s": (0, 1), "left": (-1, 0), "a": (-1, 0),
        "right": (1, 0), "d": (1, 0)}
DIR4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIFFS = ["easy", "normal", "hard"]
DIFF = {"easy": dict(lives=5, wisp=0.78, runner=0.8, extra=0, note="5 skaters, slower wisps"),
        "normal": dict(lives=3, wisp=1.0, runner=1.0, extra=0, note="3 skaters"),
        "hard": dict(lives=3, wisp=1.22, runner=1.15, extra=1, note="fast wisps, runners from the start")}
KINDS = {"wisp": dict(speed=1.0, col=(170, 240, 255), core=(250, 254, 255)),
         "spark": dict(speed=1.55, col=(255, 120, 220), core=(255, 230, 250)),
         "thaw": dict(speed=0.85, col=(255, 160, 70), core=(255, 240, 200))}
SCENES = [
    dict(name="Moonlit Lake", sky=((3, 5, 18), (16, 26, 60)), ice=(190, 214, 238), ice2=(136, 166, 210),
         crack=(92, 124, 176), snow=(236, 242, 252), water=(5, 16, 40), water2=(16, 42, 84),
         aurora=((70, 230, 160), (90, 150, 255)), rim=(238, 250, 255), flakes=0.35, wind=0.6),
    dict(name="Aurora Fjord", sky=((2, 8, 16), (10, 40, 52)), ice=(170, 232, 222), ice2=(110, 178, 186),
         crack=(70, 130, 140), snow=(226, 248, 244), water=(3, 22, 32), water2=(10, 52, 66),
         aurora=((80, 255, 170), (190, 90, 255)), rim=(230, 255, 248), flakes=0.25, wind=0.3),
    dict(name="Dawn Glacier", sky=((40, 22, 60), (236, 140, 140)), ice=(248, 222, 234), ice2=(208, 170, 206),
         crack=(168, 116, 168), snow=(255, 246, 246), water=(36, 22, 60), water2=(96, 52, 112),
         aurora=((255, 170, 150), (255, 220, 150)), rim=(255, 250, 250), flakes=0.15, wind=0.2),
    dict(name="Storm Reach", sky=((8, 10, 16), (34, 40, 54)), ice=(184, 194, 208), ice2=(130, 142, 164),
         crack=(84, 94, 116), snow=(214, 220, 230), water=(8, 12, 22), water2=(24, 32, 52),
         aurora=((120, 150, 180), (90, 110, 150)), rim=(226, 232, 240), flakes=1.0, wind=2.2),
]
HUD_BG, HUD_FG, DIM_FG = (10, 12, 26), (226, 230, 240), (150, 156, 186)
NOTES = {2: "crack runners prowl the solid ice - keep moving",
         3: "thaw wisps melt the ice they bounce off",
         4: "sparks: wisps in a hurry"}

SND = Sound(GAME, {
    "carve": [dict(w="noise", f=6000, f2=2500, d=0.05, v=0.22), dict(w="tri", f=1400, f2=1800, d=0.04, v=0.12, at=0)],
    "claim": [dict(w="tri", f=f, d=0.05, v=0.3) for f in (784, 988, 1175)] +
             [dict(w="sine", f=1568, d=0.25, v=0.25, vib=(7, 0.15), r="lin")],
    "bigclaim": [dict(w="tri", f=f, d=0.06, v=0.32) for f in (659, 784, 988, 1319, 1568)] +
                [dict(w="noise", f=9000, f2=4000, d=0.4, v=0.12, at=0.1, r="lin"),
                 dict(w="sine", f=2093, d=0.4, v=0.2, vib=(8, 0.2), r="lin")],
    "die": [dict(w="noise", f=3000, f2=300, d=0.35, v=0.5), dict(w="square", f=330, f2=90, d=0.4, v=0.25,
                                                                  duty=0.3, at=0)],
    "thaw": [dict(w="noise", f=1800, f2=900, d=0.12, v=0.12)],
    "pickup": [dict(w="sine", f=f, d=0.06, v=0.28) for f in (1319, 1760, 2093, 2637)],
    "freeze": [dict(w="noise", f=12000, f2=6000, d=0.5, v=0.15, r="lin"),
               dict(w="sine", f=2637, f2=1760, d=0.5, v=0.18, at=0, vib=(12, 0.3))],
    "life": [dict(w="square", f=f, d=0.07, v=0.25, duty=0.25) for f in (523, 659, 784, 1047, 1319)],
    "clear": [dict(w="square", f=f, d=0.09, v=0.26, duty=0.25) for f in (523, 659, 784, 1047, 784, 1047)] +
             [dict(w="tri", f=1568, d=0.6, v=0.35, vib=(6, 0.2), r="lin")],
    "over": [dict(w="tri", f=f, d=0.2, v=0.32) for f in (440, 392, 330)] + [dict(w="tri", f=262, d=0.6, v=0.32,
                                                                                r="lin")],
    "level": [dict(w="tri", f=880, d=0.06, v=0.24), dict(w="tri", f=1320, d=0.12, v=0.24)],
    "menu": [dict(w="tri", f=660, d=0.025, v=0.2)],
    "start": [dict(w="square", f=523, d=0.05, v=0.3, duty=0.25), dict(w="square", f=784, d=0.12, v=0.3, duty=0.25)],
    "pause": [dict(w="tri", f=523, f2=392, d=0.07, v=0.22)],
    "sound_on": [dict(w="tri", f=440, d=0.06, v=0.35), dict(w="tri", f=880, d=0.12, v=0.35)],
    "slow": [dict(w="sine", f=660, f2=440, d=0.08, v=0.2)],
    "fast": [dict(w="sine", f=440, f2=660, d=0.08, v=0.2)],
})


def help_lines():
    return [
        "FROSTCLAIM - keys",
        "",
        "Arrows / W A S D     skate",
        "C / Space            slow carve on / off (double points)",
        "Esc / P              pause     ? help     V view     M sound",
        "",
        "On solid ice you stop when you let go. Out on the open ice",
        "your blades carve a line and you keep gliding; you can turn,",
        "but not turn back. Reach solid ice again: every part of the",
        "lake without a wisp in it freezes and is yours.",
        "",
        "A wisp touching your unfinished line breaks it. So does",
        "crossing your own line. Crack runners hunt on solid ice.",
        "Thaw wisps melt ice, sparks are fast. Enclose a starflake",
        "for a freeze, a bonus or a spare skater. Claim 75 %.",
    ]


# =============================================================================================
# The lake
# =============================================================================================
class Mover:
    def __init__(self, x, y, dx, dy, kind, speed):
        self.x, self.y, self.px, self.py = x, y, x, y
        self.dx, self.dy = dx, dy
        self.kind, self.speed = kind, speed
        self.acc = 0.0
        self.trail = deque(maxlen=7)
        self.cool = 0.0


def cheb(ax, ay, bx, by):
    return max(abs(ax - bx), abs(ay - by))


class Game:
    def __init__(self, diff="normal", seed=None, demo=False, auto=False, level=1):
        self.rnd = random.Random(seed)
        self.diff, self.p = diff, DIFF[diff]
        self.demo, self.auto = demo, auto
        self.lives, self.score, self.level = self.p["lives"], 0, level
        self.next_life = EXTRA_LIFE
        self.t = 0.0
        self.paused = self.help = False
        self.slow = False
        self.particles, self.pops = [], []
        self.recorded = self.record = False
        self.turn = None                  # a tapped direction, used at the next cell
        self.inp = None                   # the held direction (or None)
        self.claims = 0
        self.best_cut = 0
        self.ai = Pilot(self, random.Random(self.rnd.random())) if (demo or auto) else None
        self.snow = [[self.rnd.uniform(0, GW), self.rnd.uniform(0, GH), self.rnd.uniform(0.6, 1.4)]
                     for _ in range(160)]
        self.start_level()

    def sfx(self, name, vol=1.0):
        if not self.demo:
            SND.play(name, vol=vol)

    @property
    def scene_i(self):
        return (self.level - 1) % len(SCENES)

    @property
    def scene(self):
        return SCENES[self.scene_i]

    @property
    def pct(self):
        return (INTERIOR - self.water_count) / INTERIOR

    # --- setting up a lake ------------------------------------------------------------------------------
    def roster(self):
        L = self.level
        kinds = ["wisp"] * min(5, 1 + (L + 1) // 2)
        kinds += ["thaw"] * ((1 if L >= 3 else 0) + (1 if L >= 7 else 0))
        kinds += ["spark"] * ((1 if L >= 4 else 0) + (1 if L >= 8 else 0))
        runners = min(3, L // 2 + self.p["extra"])
        return kinds, runners

    def start_level(self):
        self.grid = [[ICE if (x < BORDER or y < BORDER or x >= GW - BORDER or y >= GH - BORDER) else WATER
                      for x in range(GW)] for y in range(GH)]
        self.disp = [row[:] for row in self.grid]
        self.version = getattr(self, "version", 0) + 1
        self.freezing = deque()            # (time, x, y) cells that freeze on screen, in order
        self.flash = []                    # (time, x, y) cells that froze just now
        self.water_count = INTERIOR
        self.x, self.y = GW // 2, 0
        self.prev = (self.x, self.y)
        self.dir = (0, 1)
        self.pacc = 0.0
        self.carving = False
        self.trail = []
        self.start_cell = None
        self.slow_all = False
        self.invuln = 0.0
        self.frozen = 0.0
        self.flake = None
        self.flake_t = self.rnd.uniform(7, 12)
        self.reason = ""
        k = min(1.3, 1 + 0.035 * (self.level - 1))
        kinds, runners = self.roster()
        self.wisps = []
        for kind in kinds:
            while True:
                x, y = self.rnd.randint(BORDER + 3, GW - BORDER - 4), self.rnd.randint(BORDER + 6, GH - BORDER - 4)
                if all(cheb(x, y, w.x, w.y) > 3 for w in self.wisps):
                    break
            self.wisps.append(Mover(x, y, self.rnd.choice((-1, 1)), self.rnd.choice((-1, 1)), kind,
                                    W_SPEED * KINDS[kind]["speed"] * self.p["wisp"] * k))
        self.runners = []
        for i in range(runners):
            x = (GW * (i + 1)) // (runners + 1) + self.rnd.randint(-4, 4)
            self.runners.append(Mover(clamp(x, 2, GW - 3), GH - 2, self.rnd.choice((-1, 1)), -1, "runner",
                                      R_SPEED * self.p["runner"] * k))
        self.state, self.state_t = "intro", 2.2
        if self.ai:
            self.ai.reset()

    def cell(self, x, y):
        if 0 <= x < GW and 0 <= y < GH:
            return self.grid[y][x]
        return None

    # --- one frame --------------------------------------------------------------------------------------
    def update(self, dt):
        if self.paused:
            return
        n = max(1, int(math.ceil(dt / (1 / 60))))
        h = dt / n
        for _ in range(n):
            self.step(h)

    def step(self, h):
        self.t += h
        self.state_t -= h
        self.animate(h)
        if self.state == "intro":
            if self.state_t <= 0:
                self.state = "play"
                self.sfx("level", 0.7)
            return
        if self.state == "dying":
            if self.state_t <= 0:
                if self.lives <= 0:
                    self.state, self.state_t = "over", 0.0
                    self.sfx("over")
                else:
                    self.state = "play"
                    self.invuln = 1.6
            return
        if self.state == "clear":
            if self.state_t <= 0:
                self.level += 1
                self.start_level()
            return
        if self.state != "play":
            return
        self.invuln = max(0.0, self.invuln - h)
        self.frozen = max(0.0, self.frozen - h)
        self.pickups(h)
        self.player_step(h)
        if self.state != "play":
            return
        for w in self.wisps:
            w.cool -= h
            if self.frozen > 0:
                continue
            w.acc += w.speed * h
            while w.acc >= 1 and self.state == "play":
                w.acc -= 1
                self.wisp_move(w)
        for r in self.runners:
            r.acc += r.speed * h * (0.5 if self.frozen > 0 else 1.0)
            while r.acc >= 1 and self.state == "play":
                r.acc -= 1
                self.runner_move(r)

    def animate(self, h):
        """The look only: the freeze wave, particles, floating texts, snow."""
        while self.freezing and self.freezing[0][0] <= self.t:
            _, x, y = self.freezing.popleft()
            if self.disp[y][x] != ICE and self.grid[y][x] == ICE:
                self.disp[y][x] = ICE
                self.flash.append((self.t, x, y))
            self.version += 1
        self.flash = [f for f in self.flash if self.t - f[0] < 0.3]
        for p in self.particles:
            p[0] += p[2] * h
            p[1] += p[3] * h
            p[2] *= 0.97
            p[3] = p[3] * 0.97 + p[7] * h
            p[4] += h
        self.particles = [p for p in self.particles if p[4] < p[5]]
        self.pops = [p for p in self.pops if p[3] > self.t]
        sc = self.scene
        for f in self.snow:
            f[0] = (f[0] + (sc["wind"] * f[2] + 0.2 * math.sin(self.t + f[1])) * h) % GW
            f[1] = (f[1] + (0.6 + sc["wind"] * 0.3) * f[2] * h) % GH

    def burst(self, x, y, col, n, speed=6.0, life=0.8, grav=0.0):
        for _ in range(n):
            a = self.rnd.uniform(0, 6.283)
            v = self.rnd.uniform(0.3, 1.0) * speed
            self.particles.append([x + 0.5, y + 0.5, math.cos(a) * v, math.sin(a) * v, 0.0,
                                   life * self.rnd.uniform(0.6, 1.2), col, grav])

    def pop(self, text, x, y, col, secs=1.3):
        self.pops.append([text, x, y, self.t + secs, col])

    # --- the skater -------------------------------------------------------------------------------------
    def player_step(self, h):
        if self.ai is None and not self.carving and self.inp is None and self.turn is None:
            self.pacc = 0.0
            return
        sp = P_SLOW if self.slow and (self.carving or self.cell(*self.ahead()) == WATER) else P_SPEED
        self.pacc += sp * h
        while self.pacc >= 1 and self.state == "play":
            self.pacc -= 1
            if self.ai:
                want = self.ai.next_dir()
            else:
                want, self.turn = (self.turn or self.inp), None
            if not self.move_player(want):
                self.pacc = 0.0
                break

    def ahead(self):
        d = self.turn or self.inp or self.dir
        return self.x + d[0], self.y + d[1]

    def move_player(self, want):
        """One cell. Returns False when the skater stands still."""
        if self.carving:
            if want and want != (-self.dir[0], -self.dir[1]):
                self.dir = want
        else:
            if not want:
                return False
            self.dir = want
        nx, ny = self.x + self.dir[0], self.y + self.dir[1]
        c = self.cell(nx, ny)
        if c is None:
            return False
        if c == TRAIL:
            self.die("you crossed your own line")
            return False
        self.prev = (self.x, self.y)
        if c == WATER:
            if not self.carving:
                self.carving = True
                self.start_cell = (self.x, self.y)
                self.trail = []
                self.slow_all = self.slow
                self.sfx("carve", 0.6)
            self.slow_all = self.slow_all and self.slow
            self.grid[ny][nx] = TRAIL
            self.trail.append((nx, ny))
            self.x, self.y = nx, ny
        else:
            self.x, self.y = nx, ny
            if self.carving:
                self.claim()
        self.touch_runners()
        return True

    def touch_runners(self):
        if self.state != "play" or self.invuln > 0 or self.carving:
            return
        for r in self.runners:
            if (r.x, r.y) == (self.x, self.y):
                self.die("a crack runner caught you")
                return

    def die(self, reason):
        if self.state != "play":
            return
        self.reason = reason
        self.lives -= 1
        self.state, self.state_t = "dying", 1.4
        self.sfx("die")
        self.burst(self.x, self.y, (230, 240, 255), 26, 9.0, 1.0)
        self.burst(self.x, self.y, (220, 70, 80), 8, 5.0, 0.8)
        for (x, y) in self.trail:
            self.grid[y][x] = WATER
            if self.rnd.random() < 0.35:
                self.burst(x, y, self.scene["rim"], 1, 2.0, 0.6)
        self.trail = []
        if self.carving and self.start_cell and self.cell(*self.start_cell) == ICE:
            self.x, self.y = self.start_cell
        elif self.cell(self.x, self.y) != ICE:
            self.x, self.y = self.nearest_ice(self.x, self.y)
        self.prev = (self.x, self.y)
        self.carving = False
        self.pacc = 0.0
        self.turn = None
        if self.ai:
            self.ai.reset()

    def nearest_ice(self, x, y):
        best, bd = (GW // 2, 0), 1e9
        for yy in range(GH):
            row = self.grid[yy]
            for xx in range(GW):
                if row[xx] == ICE:
                    d = abs(xx - x) + abs(yy - y)
                    if d < bd:
                        best, bd = (xx, yy), d
        return best

    # --- claiming ---------------------------------------------------------------------------------------
    def reached_from_wisps(self, grid, blocked=()):
        """Water cells a wisp can reach (the trail and the given cells block)."""
        seen = set()
        q = deque()
        for w in self.wisps:
            c = (w.x, w.y)
            if grid[w.y][w.x] == WATER and c not in seen and c not in blocked:
                seen.add(c)
                q.append(c)
        while q:
            x, y = q.popleft()
            for dx, dy in DIR4:
                n = (x + dx, y + dy)
                if n not in seen and 0 <= n[0] < GW and 0 <= n[1] < GH and grid[n[1]][n[0]] == WATER \
                        and n not in blocked:
                    seen.add(n)
                    q.append(n)
        return seen

    def claim(self):
        """The line is closed: it freezes, and so does every part of the lake without a wisp in it."""
        g = self.grid
        trail = self.trail
        for x, y in trail:
            g[y][x] = ICE
        reached = self.reached_from_wisps(g)
        new = list(trail)
        for y in range(BORDER, GH - BORDER):
            row = g[y]
            for x in range(BORDER, GW - BORDER):
                if row[x] == WATER and (x, y) not in reached:
                    row[x] = ICE
                    new.append((x, y))
        count = len(new)
        self.water_count -= count
        self.carving = False
        self.trail = []
        self.claims += 1
        self.best_cut = max(self.best_cut, count)
        # the freeze wave: from the line outwards
        dist = {c: 0 for c in trail}
        q = deque(trail)
        newset = set(new)
        while q:
            x, y = q.popleft()
            for dx, dy in DIR4:
                n = (x + dx, y + dy)
                if n in newset and n not in dist:
                    dist[n] = dist[(x, y)] + 1
                    q.append(n)
        far = max(dist.values()) if dist else 1
        k = min(0.022, 0.9 / max(1, far))
        order = sorted(new, key=lambda c: dist.get(c, far))
        for c in order:
            self.freezing.append((self.t + dist.get(c, far) * k, c[0], c[1]))
        for i, (x, y) in enumerate(trail):
            if i % 2 == 0:
                self.burst(x, y, self.scene["rim"], 1, 3.0, 0.5)
        # points
        mult = 2 if self.slow_all else 1
        pts = count * 10 * mult
        big = count >= INTERIOR * 0.08
        if big:
            pts += count * 10
        self.add_score(pts)
        cx = sum(c[0] for c in new) / count
        cy = sum(c[1] for c in new) / count
        self.pop("+%d%s" % (pts, " x2" if mult == 2 else ""), cx, cy, (255, 240, 160) if big else (230, 246, 255))
        if big:
            self.pop("GREAT CUT", cx, cy + 2, (255, 200, 120), 1.6)
        self.sfx("bigclaim" if big else "claim", min(1.0, 0.45 + count / 300))
        if self.flake and (self.flake["x"], self.flake["y"]) in newset:
            self.take_flake()
        if self.pct >= QUOTA:
            over = self.pct - QUOTA
            bonus = 1000 + int(over * 100) * 500
            self.clear_bonus = bonus
            self.add_score(bonus)
            self.state, self.state_t = "clear", 3.2
            self.sfx("clear")

    def add_score(self, pts):
        self.score += pts
        while self.score >= self.next_life:
            self.next_life += EXTRA_LIFE
            self.lives += 1
            self.pop("EXTRA SKATER", self.x, self.y - 2, (255, 210, 120), 1.8)
            self.sfx("life")

    # --- starflakes -------------------------------------------------------------------------------------
    def pickups(self, h):
        if self.flake:
            if self.t > self.flake["end"]:
                self.flake = None
                self.flake_t = self.rnd.uniform(8, 14)
            elif self.cell(self.flake["x"], self.flake["y"]) == ICE:     # claimed by a thaw-and-freeze, odd
                self.flake = None
            return
        self.flake_t -= h
        if self.flake_t > 0:
            return
        for _ in range(40):
            x, y = self.rnd.randint(BORDER + 2, GW - BORDER - 3), self.rnd.randint(BORDER + 2, GH - BORDER - 3)
            if self.grid[y][x] == WATER and cheb(x, y, self.x, self.y) > 6 and \
                    all(cheb(x, y, w.x, w.y) > 2 for w in self.wisps):
                r = self.rnd.random()
                kind = "life" if r < 0.15 else "freeze" if r < 0.6 else "bonus"
                self.flake = dict(x=x, y=y, kind=kind, end=self.t + 13.0, born=self.t)
                return
        self.flake_t = 2.0

    def take_flake(self):
        f, self.flake = self.flake, None
        self.flake_t = self.rnd.uniform(9, 15)
        x, y = f["x"], f["y"]
        self.burst(x, y, (255, 250, 200), 18, 7.0, 0.9)
        if f["kind"] == "freeze":
            self.frozen = 5.0
            self.pop("FREEZE!", x, y - 1, (180, 240, 255), 1.6)
            self.sfx("freeze")
        elif f["kind"] == "life":
            self.lives += 1
            self.pop("SPARE SKATER", x, y - 1, (255, 210, 120), 1.6)
            self.sfx("life")
        else:
            self.add_score(500 * self.level)
            self.pop("+%d" % (500 * self.level), x, y - 1, (255, 240, 160), 1.6)
            self.sfx("pickup")

    # --- the wisps and the runners ----------------------------------------------------------------------
    def bounce(self, m, ok):
        """A diagonal step that bounces off whatever ok() refuses. Returns the cells it bumped into."""
        x, y, dx, dy = m.x, m.y, m.dx, m.dy
        touched = []
        if not ok(x + dx, y):
            touched.append((x + dx, y))
            dx = -dx
        if not ok(x, y + dy):
            touched.append((x, y + dy))
            dy = -dy
        if not touched and not ok(x + dx, y + dy):
            touched.append((x + dx, y + dy))
            dx, dy = -dx, -dy
        m.dx, m.dy = dx, dy
        m.px, m.py = x, y
        if ok(x + dx, y + dy):
            m.x, m.y = x + dx, y + dy
        m.trail.append((m.x, m.y))
        return touched

    def wisp_move(self, w):
        g = self.grid
        touched = self.bounce(w, lambda x, y: 0 <= x < GW and 0 <= y < GH and g[y][x] == WATER)
        for (x, y) in touched:
            c = self.cell(x, y)
            if c == TRAIL:
                self.burst(x, y, KINDS[w.kind]["col"], 10, 6.0, 0.7)
                self.die("a wisp broke your line")
                return
            if w.kind == "thaw" and c == ICE and w.cool <= 0 and self.thawable(x, y):
                g[y][x] = WATER
                self.disp[y][x] = WATER
                self.water_count += 1
                self.version += 1
                w.cool = 0.45
                self.burst(x, y, (255, 190, 120), 4, 3.0, 0.5)
                self.sfx("thaw", 0.5)

    def thawable(self, x, y):
        if not (BORDER <= x < GW - BORDER and BORDER <= y < GH - BORDER):
            return False
        if cheb(x, y, self.x, self.y) <= 1:
            return False
        if self.start_cell and (x, y) == self.start_cell:
            return False
        if self.flake and (x, y) == (self.flake["x"], self.flake["y"]):
            return False
        return all((r.x, r.y) != (x, y) for r in self.runners)

    def runner_move(self, r):
        g = self.grid
        ok = lambda x, y: 0 <= x < GW and 0 <= y < GH and g[y][x] == ICE
        if not ok(r.x, r.y):                       # the ice under it melted: hop to the nearest ice
            r.x, r.y = self.nearest_ice(r.x, r.y)
        touched = self.bounce(r, ok)
        if touched and self.rnd.random() < 0.4:   # at a bounce it sniffs for the skater
            sx = (self.x > r.x) - (self.x < r.x) or r.dx
            sy = (self.y > r.y) - (self.y < r.y) or r.dy
            if ok(r.x + sx, r.y + sy):
                r.dx, r.dy = sx, sy
        if self.invuln <= 0 and not self.carving and (r.x, r.y) == (self.x, self.y):
            self.die("a crack runner caught you")


# =============================================================================================
# The computer skater (auto mode and the title scene)
# =============================================================================================
class Pilot:
    """Picks a cut: walks the solid ice to a good spot, carves out, along and back, and turns for home early when
    a wisp comes close to the line. Every candidate cut is scored by the area it would really claim (a flood fill
    from the wisps), its length and how far the wisps are from it."""

    def __init__(self, g, rnd):
        self.g, self.rnd = g, rnd
        self.reset()

    def reset(self):
        self.plan = deque()
        self.cut = []                     # the water cells of the planned cut
        self.mode = "idle"
        self.think_at = 0.0

    def next_dir(self):
        g = self.g
        if g.carving:
            if self.mode != "escape" and self.threat():
                self.escape()
            if not self.plan:
                self.escape()
            return self.plan.popleft() if self.plan else None
        if self.plan:
            d = self.plan[0]
            nx, ny = g.x + d[0], g.y + d[1]
            c = g.cell(nx, ny)
            if any(cheb(nx, ny, r.x, r.y) <= 1 for r in g.runners):
                self.reset()
                self.think_at = g.t + 0.15
                return self.dodge()
            if c == WATER and not self.safe(self.cut):
                self.reset()
                self.think_at = g.t + 0.2
                return None
            if c is None or c == TRAIL:
                self.reset()
                return None
            return self.plan.popleft()
        if g.t < self.think_at:
            return self.dodge()
        if not self.think():
            self.think_at = g.t + 0.35
            return self.dodge()
        return self.next_dir() if self.plan else None

    def dodge(self):
        """Standing still on the ice: step away from a runner that comes close."""
        g = self.g
        near = [r for r in g.runners if cheb(g.x, g.y, r.x, r.y) <= 3]
        if not near:
            return None
        best, bd = None, -1
        for d in DIR4:
            nx, ny = g.x + d[0], g.y + d[1]
            if g.cell(nx, ny) != ICE:
                continue
            dd = min(cheb(nx, ny, r.x, r.y) for r in near)
            if dd > bd:
                best, bd = d, dd
        return best

    def threat(self):
        g = self.g
        if g.frozen > 0.6:
            return False
        for w in g.wisps:
            reach = 2 + (1 if w.speed > W_SPEED * 1.2 else 0)
            if cheb(w.x, w.y, g.x, g.y) <= reach + 1:
                return True
            for (x, y) in g.trail:
                if cheb(w.x, w.y, x, y) <= reach:
                    return True
        return False

    def escape(self):
        """The shortest way back to solid ice over open water (never across the line)."""
        g = self.g
        start = (g.x, g.y)
        prev = {start: None}
        q = deque([start])
        goal = None
        while q and goal is None:
            c = q.popleft()
            for d in DIR4:
                n = (c[0] + d[0], c[1] + d[1])
                if n in prev:
                    continue
                v = g.cell(*n)
                if v == ICE:
                    prev[n] = c
                    goal = n
                    break
                if v == WATER:
                    prev[n] = c
                    q.append(n)
        self.plan = deque()
        self.mode = "escape"
        if goal is None:
            return
        path = []
        c = goal
        while prev[c] is not None:
            p = prev[c]
            path.append((c[0] - p[0], c[1] - p[1]))
            c = p
        self.plan = deque(reversed(path))

    def safe(self, cells, slack=1.0):
        g = self.g
        if not cells:
            return True
        T = len(cells) / P_SPEED + 0.3
        for w in g.wisps:
            if g.frozen > T:
                continue
            reach = 2.5 + w.speed * T * 0.5 * slack
            for (x, y) in cells:
                if cheb(w.x, w.y, x, y) <= reach:
                    return False
        return True

    def think(self):
        g = self.g
        grid = g.grid
        block = set()
        for r in g.runners:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    block.add((r.x + dx, r.y + dy))
        start = (g.x, g.y)
        prev, dist = {start: None}, {start: 0}
        q = deque([start])
        order = []
        while q:
            c = q.popleft()
            order.append(c)
            if dist[c] >= 50:
                continue
            for d in DIR4:
                n = (c[0] + d[0], c[1] + d[1])
                if n not in prev and 0 <= n[0] < GW and 0 <= n[1] < GH and grid[n[1]][n[0]] == ICE \
                        and n not in block:
                    prev[n] = c
                    dist[n] = dist[c] + 1
                    q.append(n)
        cands = []
        for c in order:
            for d in DIR4:
                n = (c[0] + d[0], c[1] + d[1])
                if 0 <= n[0] < GW and 0 <= n[1] < GH and grid[n[1]][n[0]] == WATER:
                    cands.append((c, d))
        if not cands:
            return False
        rnd = self.rnd
        plans = []
        for c, D in rnd.sample(cands, min(70, len(cands))):
            for _ in range(3):
                depth = rnd.randint(1, 9)
                lat = rnd.randint(0, 16)
                side = rnd.choice((-1, 1))
                P = (-D[1] * side, D[0] * side)
                cells = self.build(c, [(D, depth), (P, lat), ((-D[0], -D[1]), depth + 8), (P, 30)])
                if cells:
                    plans.append((c, cells))
        good = [p for p in plans if self.safe(p[1])]
        if not good:
            good = [p for p in plans if len(p[1]) <= 4 and self.safe(p[1], 0.5)]
        if not good:
            return False
        good.sort(key=lambda p: -len(p[1]))
        good = good[:28]
        best, bs = None, -1
        for c, cells in good:
            gain = g.water_count - len(g.reached_from_wisps(grid, set(cells)))
            s = gain / (len(cells) + dist[c] * 0.35 + 6) + rnd.random() * 0.2
            if s > bs:
                best, bs = (c, cells), s
        c, cells = best
        route = []
        n = c
        while prev[n] is not None:
            p = prev[n]
            route.append((n[0] - p[0], n[1] - p[1]))
            n = p
        route.reverse()
        steps = []
        x, y = c
        for (cx, cy) in cells:
            steps.append((cx - x, cy - y))
            x, y = cx, cy
        self.plan = deque(route + steps)
        self.cut = [cc for cc in cells if grid[cc[1]][cc[0]] == WATER]
        self.mode = "cut"
        return True

    def build(self, c, legs):
        """Walk the legs from ice cell c over open water; the cells up to the first solid ice, or None."""
        grid = self.g.grid
        x, y = c
        cells = []
        seen = set()
        for (dx, dy), n in legs:
            for _ in range(n):
                x, y = x + dx, y + dy
                if not (0 <= x < GW and 0 <= y < GH):
                    return None
                v = grid[y][x]
                if v == ICE:
                    if not cells:
                        return None
                    cells.append((x, y))
                    return cells
                if v != WATER or (x, y) in seen:
                    return None
                seen.add((x, y))
                cells.append((x, y))
        return None


# =============================================================================================
# Drawing: the lake is drawn per pixel from textures made for the window size, so a bigger window (a smaller
# font) shows finer ice, finer cracks, smoother rims and bigger, more detailed sprites - never more lake.
# =============================================================================================
class Noise:
    def __init__(self, seed):
        r = random.Random(seed)
        self.v = [r.random() for _ in range(64 * 64)]

    def at(self, x, y):
        xi, yi = int(math.floor(x)), int(math.floor(y))
        fx, fy = x - xi, y - yi
        fx = fx * fx * (3 - 2 * fx)
        fy = fy * fy * (3 - 2 * fy)
        x0, y0 = (xi & 63), (yi & 63) * 64
        x1, y1 = ((xi + 1) & 63), ((yi + 1) & 63) * 64
        v = self.v
        a, b, c, d = v[y0 + x0], v[y0 + x1], v[y1 + x0], v[y1 + x1]
        return a + (b - a) * fx + (c - a + (a - b - c + d) * fx) * fy


def phash(x, y, k=0):
    h = (x * 374761393 + y * 668265263 + k * 2246822519) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return (h ^ (h >> 16)) / 4294967296.0


SKATER = [
    "...hhh....",
    "..hhhhh...",
    "...fff....",
    "..sssss...",
    ".cccccccc.",
    "c.cccccc.c",
    "..cccccc..",
    "..cc..cc..",
    "..l....l..",
    ".kkk..kkk.",
]
SKATER2 = SKATER[:7] + [
    "..ccc.cc..",
    "...ll..l..",
    "..kkk.kkk.",
]
SKATER_COL = {"h": (214, 60, 72), "f": (250, 214, 182), "s": (250, 206, 70), "c": (60, 112, 206),
              "l": (36, 38, 60), "k": (230, 236, 246)}
RUNNER = [
    "x......x",
    ".x.xx.x.",
    "..xxxx..",
    ".xexxex.",
    "xxxxxxxx",
    ".xxxxxx.",
    "x.x..x.x",
    "x......x",
]
RUNNER2 = [
    "...xx...",
    "x.xxxx.x",
    ".xxxxxx.",
    ".xexxex.",
    "xxxxxxxx",
    ".xxxxxx.",
    ".x.xx.x.",
    "x......x",
]
RUNNER_COL = {"x": (58, 40, 92), "e": (255, 90, 130)}
_ART = {}


def art(rows, cols, size, flip=False):
    key = (id(rows), size, flip)
    a = _ART.get(key)
    if a is None:
        grid = [[(cols.get(ch) if ch != "." else None) for ch in (r[::-1] if flip else r)] for r in rows]
        a = _ART[key] = scale_art(grid, size, size)
    return a


def blit(cv, a, x0, y0):
    px, W, H = cv.px, cv.W, cv.H
    for j, row in enumerate(a):
        y = y0 + j
        if 0 <= y < H:
            line = px[y]
            for i, c in enumerate(row):
                if c is not None and 0 <= x0 + i < W:
                    line[x0 + i] = c


class Look:
    """Everything about a window size and a scene that does not move: where the lake sits, which pixel shows which
    cell, the sky and the two textures (solid ice and open ice) at that pixel size."""

    def __init__(self, cols, rows, hud, si):
        top = 2 if hud else 0
        H = rows * 2 - top
        s = min(cols / GW, H / GH)
        if s < 1.0:
            raise ValueError("too small for the lake")
        self.s = s
        self.ox, self.oy = (cols - GW * s) / 2, top + (H - GH * s) / 2
        W, HH = cols, rows * 2
        cxs = [int((x + 0.5 - self.ox) // s) for x in range(W)]
        cys = [int((y + 0.5 - self.oy) // s) for y in range(HH)]
        xs = [x for x in range(W) if 0 <= cxs[x] < GW]
        ys = [y for y in range(HH) if 0 <= cys[y] < GH and y >= top]
        self.fx0, self.fx1 = xs[0], xs[-1] + 1
        self.fy0, self.fy1 = ys[0], ys[-1] + 1
        self.cxf = cxs[self.fx0:self.fx1]
        self.cyf = cys[self.fy0:self.fy1]
        self.cx0, self.cx1 = [W] * GW, [0] * GW
        for x in xs:
            c = cxs[x]
            self.cx0[c] = min(self.cx0[c], x)
            self.cx1[c] = max(self.cx1[c], x + 1)
        self.cy0, self.cy1 = [HH] * GH, [0] * GH
        for y in ys:
            c = cys[y]
            self.cy0[c] = min(self.cy0[c], y)
            self.cy1[c] = max(self.cy1[c], y + 1)
        sc = SCENES[si]
        rnd = random.Random(si * 97 + 5)
        n1, n2 = Noise(si * 31 + 1), Noise(si * 31 + 2)
        # the sky: a gradient, stars, an aurora curtain
        self.sky = []
        a0, a1 = sc["aurora"]
        for y in range(HH):
            base = mix(sc["sky"][0], sc["sky"][1], y / max(1, HH - 1))
            row = []
            for x in range(W):
                u, v = x / max(1, W), y / max(1, HH)
                band = math.sin(u * 9.0 + math.sin(u * 3.1) * 2.0) * 0.5 + 0.5
                curtain = max(0.0, 1 - abs(v - 0.25 - 0.08 * math.sin(u * 5.0)) * 4.0) * band
                c = mix(base, mix(a0, a1, u), curtain * 0.45)
                if phash(x, y, 7) < 0.004:
                    c = mix(c, (255, 255, 255), 0.5 + phash(x, y, 8) * 0.5)
                row.append(c)
            self.sky.append(row)
        # the textures, per pixel of the lake: world coordinates in cells, so detail grows with the pixel count
        fw = self.fx1 - self.fx0
        self.P = max(4, int(fw * 0.25))
        self.ice, self.water, self.shore = [], [], []
        ice, ice2, snow, crack = sc["ice"], sc["ice2"], sc["snow"], sc["crack"]
        w0, w2 = sc["water"], sc["water2"]
        for y in range(self.fy0, self.fy1):
            v = (y + 0.5 - self.oy) / s
            irow, srow, wrow = [], [], []
            for x in range(self.fx0, self.fx1 + self.P):
                u = (x + 0.5 - self.ox) / s
                if x < self.fx1:
                    n = n1.at(u * 0.32, v * 0.32) * 0.65 + n2.at(u * 1.3, v * 1.3) * 0.35
                    grain = n2.at(u * 3.7 + 9, v * 3.7)
                    c = mix(ice2, ice, clamp(0.25 + n * 0.9, 0, 1))
                    c = shade(c, 0.92 + grain * 0.14)
                    h = phash(x, y, si)
                    if h < 0.012:
                        c = mix(c, (255, 255, 255), 0.7)
                    irow.append(c)
                    sn = mix(shade(snow, 0.86), snow, clamp(n * 1.2 - 0.1, 0, 1))
                    if h > 0.992:
                        sn = (255, 255, 255)
                    srow.append(shade(sn, 0.95 + grain * 0.08))
                uu = u - self.P / s * 0.5
                m = n1.at(uu * 0.2 + 30, v * 0.45)
                c = mix(w0, w2, clamp(m * 1.3 - 0.15, 0, 1))
                band = math.sin(uu * 0.21 + v * 0.07 + m * 2.5)
                if band > 0.55:
                    c = mix(c, mix(a0, a1, clamp(v / GH, 0, 1)), (band - 0.55) * 0.55)
                c = shade(c, 0.88 + 0.24 * n2.at(uu * 2.3 + 17, v * 2.3))     # fine ripples under the ice
                streak = n2.at(uu * 0.12, v * 2.6)
                if streak > 0.78:
                    c = mix(c, (150, 190, 230), (streak - 0.78) * 0.9)
                if phash(x, y, 11) < 0.0015:
                    c = mix(c, (220, 240, 255), 0.45)
                wrow.append(c)
            self.ice.append(irow)
            self.shore.append(srow)
            self.water.append(wrow)
        # cracks in the solid ice: thin lines in world coordinates, one pixel wide at any size
        for _ in range(int(GW * GH / 55)):
            u, v = rnd.uniform(0, GW), rnd.uniform(0, GH)
            a = rnd.uniform(0, 6.283)
            for _ in range(rnd.randint(4, 12)):
                a += rnd.uniform(-0.7, 0.7)
                l = rnd.uniform(0.6, 2.2)
                u2, v2 = u + math.cos(a) * l, v + math.sin(a) * l
                self.crack_line(u, v, u2, v2, crack)
                u, v = u2, v2
        # the shore is snow; the solid ice keeps its cracks
        self.solid = []
        for j in range(self.fy1 - self.fy0):
            cy = self.cyf[j]
            ring_y = cy < BORDER or cy >= GH - BORDER
            irow, srow = self.ice[j], self.shore[j]
            self.solid.append([srow[i] if (ring_y or c < BORDER or c >= GW - BORDER) else irow[i]
                               for i, c in enumerate(self.cxf)])

    def crack_line(self, u0, v0, u1, v1, col):
        s = self.s
        x0, y0 = u0 * s + self.ox - self.fx0, v0 * s + self.oy - self.fy0
        x1, y1 = u1 * s + self.ox - self.fx0, v1 * s + self.oy - self.fy0
        n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        fw, fh = self.fx1 - self.fx0, self.fy1 - self.fy0
        for i in range(n + 1):
            t = i / n
            x, y = int(x0 + (x1 - x0) * t), int(y0 + (y1 - y0) * t)
            if 0 <= x < fw and 0 <= y < fh:
                self.ice[y][x] = mix(self.ice[y][x], col, 0.55)
                if s >= 3 and 0 <= y + 1 < fh:            # a lit lower edge where the pixels allow it
                    self.ice[y + 1][x] = mix(self.ice[y + 1][x], (255, 255, 255), 0.25)


_LOOKS = {}


def look_for(cols, rows, hud, si):
    key = (cols, rows, hud, si)
    lk = _LOOKS.get(key)
    if lk is None:
        if len(_LOOKS) > 6:
            _LOOKS.clear()
        lk = _LOOKS[key] = Look(cols, rows, hud, si)
    return lk


def rims(g, lk):
    """Bright rims on the solid side of every edge, a shadow on the open side (cached until the ice changes)."""
    key = (id(lk), g.version)
    if getattr(g, "_rim_key", None) == key:
        return g._rims
    sc = SCENES[g.scene_i]
    s = lk.s
    rt = max(1, int(s * 0.3))
    st = max(1, int(s * 0.22)) if s >= 2 else 0
    rim, dark = sc["rim"], shade(sc["water"], 0.55)
    out = []
    d = g.disp
    cx0, cx1, cy0, cy1 = lk.cx0, lk.cx1, lk.cy0, lk.cy1
    for y in range(GH):
        row = d[y]
        for x in range(GW):
            if row[x] != ICE:
                continue
            x0, x1, y0, y1 = cx0[x], cx1[x], cy0[y], cy1[y]
            if x1 <= x0 or y1 <= y0:
                continue
            if x > 0 and row[x - 1] == WATER:
                out.append((x0, y0, rt, y1 - y0, rim))
                if st:
                    out.append((x0 - st, y0, st, y1 - y0, dark))
            if x < GW - 1 and row[x + 1] == WATER:
                out.append((x1 - rt, y0, rt, y1 - y0, rim))
                if st:
                    out.append((x1, y0, st, y1 - y0, dark))
            if y > 0 and d[y - 1][x] == WATER:
                out.append((x0, y0, x1 - x0, rt, rim))
                if st:
                    out.append((x0, y0 - st, x1 - x0, st, dark))
            if y < GH - 1 and d[y + 1][x] == WATER:
                out.append((x0, y1 - rt, x1 - x0, rt, shade(rim, 0.8)))
                if st:
                    out.append((x0, y1, x1 - x0, st, dark))
    g._rim_key, g._rims = key, out
    return out


def disc(cv, x, y, r, col):
    px, W, H = cv.px, cv.W, cv.H
    r2 = r * r
    for yy in range(max(0, int(y - r)), min(H, int(y + r) + 1)):
        dy = yy + 0.5 - y
        for xx in range(max(0, int(x - r)), min(W, int(x + r) + 1)):
            dx = xx + 0.5 - x
            if dx * dx + dy * dy <= r2:
                px[yy][xx] = col


def glow(cv, x, y, r, col, k=0.85, soft=True):
    """A soft round light (blended into what is underneath)."""
    px, W, H = cv.px, cv.W, cv.H
    r2 = r * r
    for yy in range(max(0, int(y - r)), min(H, int(y + r) + 2)):
        dy = yy + 0.5 - y
        line = px[yy]
        for xx in range(max(0, int(x - r)), min(W, int(x + r) + 2)):
            dx = xx + 0.5 - x
            d2 = dx * dx + dy * dy
            if d2 < r2:
                f = 1 - math.sqrt(d2) / r
                line[xx] = mix(line[xx], col, (f * f if soft else f) * k)


def cell_xy(lk, fx, fy):
    """Pixel position of a (fractional) cell centre."""
    return lk.ox + (fx + 0.5) * lk.s, lk.oy + (fy + 0.5) * lk.s


def draw_lake(cv, g, lk):
    px = cv.px
    for y in range(cv.H):
        px[y] = lk.sky[y][:]
    off = int(lk.P * (0.5 - 0.5 * math.cos(g.t * 0.12)))
    n = lk.fx1 - lk.fx0
    disp = g.disp
    fx0, fx1 = lk.fx0, lk.fx1
    for j, cy in enumerate(lk.cyf):
        drow = disp[cy]
        wr = lk.water[j][off:off + n]
        px[lk.fy0 + j][fx0:fx1] = [a if drow[c] else b for a, b, c in zip(lk.solid[j], wr, lk.cxf)]
    for (x, y, w, h, c) in rims(g, lk):
        cv.rect(x, y, w, h, c)
    # cells that froze a moment ago shine
    sc = g.scene
    for t0, x, y in g.flash:
        k = 1 - (g.t - t0) / 0.3
        cv.rect(lk.cx0[x], lk.cy0[y], lk.cx1[x] - lk.cx0[x], lk.cy1[y] - lk.cy0[y],
                mix(sc["ice"], (255, 255, 255), 0.75 * k))


def draw_trail(cv, g, lk):
    if not g.trail:
        return
    s = lk.s
    core = max(1, int(round(s * 0.42)))
    edge = core + (2 if s >= 2.5 else 0)
    a0 = g.scene["aurora"][0]
    pts = [g.start_cell] + g.trail if g.start_cell else g.trail
    dark = shade(g.scene["crack"], 0.6)
    for width, colf in ((edge, None), (core, True)):
        if colf is None and edge == core:
            continue
        for i in range(1, len(pts)):
            (ax, ay), (bx, by) = pts[i - 1], pts[i]
            x0, y0 = cell_xy(lk, ax, ay)
            x1, y1 = cell_xy(lk, bx, by)
            if colf:
                c = mix((255, 255, 255), a0, 0.25 + 0.25 * math.sin(g.t * 9 - i * 0.5))
                if g.slow_all and g.slow:
                    c = mix(c, (255, 226, 140), 0.5)
            else:
                c = dark
            xa, xb = sorted((x0, x1))
            ya, yb = sorted((y0, y1))
            cv.rect(int(xa - width / 2 + 0.5), int(ya - width / 2 + 0.5), int(xb - xa) + width, int(yb - ya) + width, c)


def draw_movers(cv, g, lk):
    s = lk.s
    t = g.t
    frac_w = 0.0
    # starflake
    if g.flake:
        f = g.flake
        x, y = cell_xy(lk, f["x"], f["y"])
        left = f["end"] - t
        if left > 2.5 or int(t * 8) % 2:
            L = max(1.6, s * 1.4) * (1 + 0.15 * math.sin(t * 5))
            col = {"freeze": (170, 240, 255), "life": (255, 210, 120), "bonus": (255, 250, 200)}[f["kind"]]
            glow(cv, x, y, L * 1.3, col, 0.5)
            a = t * 1.5
            for k in range(4):
                ang = a + k * math.pi / 2
                steps = int(L * 2) + 1
                for i in range(steps):
                    r = L * i / steps
                    cv.set(x + math.cos(ang) * r, y + math.sin(ang) * r, mix((255, 255, 255), col, i / steps))
            cv.set(x, y, (255, 255, 255))
    # wisps
    frozen = g.frozen > 0
    for w in g.wisps:
        kd = KINDS[w.kind]
        col = (210, 230, 250) if frozen else kd["col"]
        frac_w = 0.0 if frozen or g.state != "play" else min(1.0, w.acc)
        fx = w.px + (w.x - w.px) * frac_w
        fy = w.py + (w.y - w.py) * frac_w
        for i, (tx, ty) in enumerate(list(w.trail)[:-1]):
            k = (i + 1) / len(w.trail)
            x, y = cell_xy(lk, tx, ty)
            glow(cv, x, y, max(0.8, s * 0.5 * k), col, 0.35 * k)
        x, y = cell_xy(lk, fx, fy)
        pulse = 1 + 0.12 * math.sin(t * 7 + w.x)
        glow(cv, x, y, max(2.2, s * 1.7 * pulse), col, 0.75, soft=False)
        disc(cv, x, y, max(1.0, s * 0.62), col)
        disc(cv, x, y, max(0.6, s * 0.38), kd["core"])
        if s >= 3:              # a flicker of a face where the pixels allow it
            e = max(1, int(s * 0.18))
            cv.rect(int(x - s * 0.28), int(y - s * 0.1), e, e, shade(col, 0.45))
            cv.rect(int(x + s * 0.18), int(y - s * 0.1), e, e, shade(col, 0.45))
        if frozen:
            for k in range(6):
                a = k * math.pi / 3 + 0.3
                cv.set(x + math.cos(a) * s * 0.9, y + math.sin(a) * s * 0.9, (255, 255, 255))
    # crack runners
    for r in g.runners:
        frac = 0.0 if g.state != "play" else min(1.0, r.acc)
        fx = r.px + (r.x - r.px) * frac
        fy = r.py + (r.y - r.py) * frac
        x, y = cell_xy(lk, fx, fy)
        size = int(s * 1.9)
        if size >= 4:
            a = art(RUNNER if int(t * 8) % 2 else RUNNER2, RUNNER_COL, size, r.dx < 0)
            blit(cv, a, int(x - size / 2 + 0.5), int(y - size / 2 + 0.5))
        else:
            cv.rect(int(x - 1), int(y - 1), 3, 2, RUNNER_COL["x"])
            cv.set(x - 1, y - 1, RUNNER_COL["e"])
            cv.set(x + 1, y - 1, RUNNER_COL["e"])
    # the skater
    if g.state == "dying":
        return
    if g.invuln > 0 and int(t * 12) % 2:
        return
    frac = min(1.0, g.pacc) if g.state == "play" and (g.carving or g.inp or g.ai) else 0.0
    fx = g.prev[0] + (g.x - g.prev[0]) * frac
    fy = g.prev[1] + (g.y - g.prev[1]) * frac
    x, y = cell_xy(lk, fx, fy)
    if g.slow and g.carving:
        glow(cv, x, y, max(1.5, s * 1.2), (255, 220, 120), 0.4)
    size = int(s * 2.6)
    if size >= 5:
        moving = g.carving or (g.inp is not None)
        a = art(SKATER2 if moving and int(t * 6) % 2 else SKATER, SKATER_COL, size, g.dir[0] < 0)
        blit(cv, a, int(x - size / 2 + 0.5), int(y - size * 0.62 + 0.5))
    else:
        cv.rect(int(x - 1), int(y - 1), 2, 2, SKATER_COL["c"])
        cv.set(x - 1, y - 2, SKATER_COL["h"])
        cv.set(x, y - 2, SKATER_COL["h"])


def draw_air(cv, g, lk):
    s = lk.s
    sc = g.scene
    n = int(len(g.snow) * sc["flakes"])
    for f in g.snow[:n]:
        x, y = cell_xy(lk, f[0], f[1])
        if not (0 <= int(x) < cv.W and 0 <= int(y) < cv.H):
            continue
        c = mix(cv.px[int(y)][int(x)], (245, 250, 255), 0.35 + 0.3 * (f[2] - 0.6))
        cv.set(x, y, c)
        if s >= 3 and f[2] > 1.1:
            cv.set(x + 1, y, mix(c, cv.px[int(y)][min(cv.W - 1, int(x) + 1)], 0.5))
    for p in g.particles:
        x, y = cell_xy(lk, p[0] - 0.5, p[1] - 0.5)
        k = 1 - p[4] / p[5]
        if 0 <= int(x) < cv.W and 0 <= int(y) < cv.H:
            cv.set(x, y, mix(cv.px[int(y)][int(x)], p[6], 0.4 + 0.6 * k))
            if s >= 3 and k > 0.5:
                cv.set(x + 1, y, mix(cv.px[int(y)][min(cv.W - 1, int(x) + 1)], p[6], 0.5 * k))


def draw_pops(cv, g, lk):
    for text, x, y, until, col in g.pops:
        px, py = cell_xy(lk, x, y)
        rise = (1.3 - (until - g.t)) * 2.0
        row = int((py - rise * lk.s) // 2)
        cv.put(int(px - len(text) / 2), max(1, row), text, col)


def bar(cv, col, row, width, frac, mark, fg, bg):
    for i in range(width):
        f = (i + 0.5) / width
        c = fg if f <= frac else bg
        ch = "|" if abs(f - mark) < 0.5 / width else " "
        cv.put(col + i, row, ch, (255, 255, 255) if ch == "|" else fg, c)


def draw_hud(cv, g, auto=False):
    cols = cv.cols
    cv.put(0, 0, " " * cols, HUD_FG, HUD_BG)
    sc = g.scene
    acc = mix(sc["aurora"][0], (255, 255, 255), 0.2)
    left = " LAKE %d  %s " % (g.level, sc["name"].upper())
    if cols < 80:
        left = " LAKE %d " % g.level
    cv.put(0, 0, left, (12, 14, 20), acc)
    pct = int(g.pct * 100)
    ice = " ICE %2d%% / %d%% " % (pct, int(QUOTA * 100))
    score = " %s " % "{:,}".format(g.score)
    lives = " SKATERS %d " % g.lives if cols >= 80 else " x%d " % g.lives
    slow = " SLOW x2 " if g.slow else ""
    right = slow + lives + score
    x = len(left) + 1
    cv.put(x, 0, ice, HUD_FG, HUD_BG)
    x += len(ice)
    room = cols - x - len(right) - 2
    if room >= 8:
        bw = min(30, room)
        bar(cv, x, 0, bw, g.pct, QUOTA, mix(sc["ice"], (255, 255, 255), 0.2), (30, 36, 60))
    rx = cols - len(right)
    if slow:
        cv.put(rx, 0, slow, (30, 20, 6), (255, 214, 120))
    cv.put(rx + len(slow), 0, lives, (255, 220, 200), HUD_BG)
    cv.put(cols - len(score), 0, score, (255, 255, 255), (36, 40, 70))
    if g.frozen > 0:
        cv.center(1, " FREEZE %.0f " % math.ceil(g.frozen), (20, 30, 40), (180, 240, 255))


def panel(cv, lines, edge):
    bw = max(len(l) for l in lines) + 4
    x, y = max(0, (cv.cols - bw) // 2), max(1, cv.rows // 2 - len(lines) // 2 - 1)
    cv.frame(x - 1, y * 2 - 1, bw + 2, (len(lines) + 2) * 2 + 2, edge)
    cv.box(x, y, [l.center(bw - 4) for l in lines], (240, 240, 246), (16, 20, 40))


def draw_states(cv, g, auto=False):
    sc = g.scene
    edge = mix(sc["aurora"][0], (255, 255, 255), 0.3)
    if g.state == "intro":
        lines = ["LAKE %d" % g.level, "", sc["name"].upper(), "", "claim %d%% of the lake" % int(QUOTA * 100)]
        note = NOTES.get(g.level)
        if note:
            lines += ["", note]
        panel(cv, lines, edge)
    elif g.state == "clear":
        lines = ["THE LAKE IS YOURS", "", "ice %d%%   bonus +%s" % (int(g.pct * 100), "{:,}".format(g.clear_bonus)),
                 "", "next: %s" % SCENES[g.level % len(SCENES)]["name"]]
        panel(cv, lines, (255, 226, 140))
    elif g.state == "dying" and g.state_t < 1.2:
        cv.center(cv.rows // 2, " %s " % g.reason, (255, 230, 230), (90, 24, 40))
    elif g.state == "over":
        lines = ["THE ICE GIVES WAY", "", "score %s" % "{:,}".format(g.score),
                 "lake %d, %d%% claimed" % (g.level, int(g.pct * 100))]
        if g.record:
            lines += ["", "new record (%s)!" % g.diff]
        lines += ["", "watching the computer skate" if auto else "Enter: again   Esc / Q: menu"]
        panel(cv, lines, (230, 110, 120))


def render(g, cols, rows, hud=True, auto=False):
    if cols < 40 or rows < 11:
        raise ValueError("too small for the lake")
    lk = look_for(cols, rows, hud, g.scene_i)
    cv = Canvas(cols, rows)
    draw_lake(cv, g, lk)
    draw_trail(cv, g, lk)
    draw_movers(cv, g, lk)
    draw_air(cv, g, lk)
    if hud:
        draw_pops(cv, g, lk)
        draw_hud(cv, g, auto)
        draw_states(cv, g, auto)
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
        self.g = Game("normal", seed=self.k * 7 + 3, demo=True, level=1 + self.k % len(SCENES))
        self.g.state, self.g.state_t = "play", 0.0
        self.k += 1

    def scene(self, cols, rows, dt):
        cv = render(self.g, cols, rows, hud=False)
        self.g.update(min(dt, 0.1))
        if self.g.state in ("over", "clear") or self.g.t > 90:
            self.new()
        elif self.g.state == "intro":
            self.g.state = "play"
        return cv


ITEMS = [("Play", d) for d in DIFFS]


def render_menu(demo, cols, rows, sel, dt, help_):
    cv = demo.scene(cols, rows, dt)
    rec = load_scores().get(GAME, {})
    best = ("best: " + ",  ".join("%s %s" % (d, "{:,}".format(rec[d])) for d in DIFFS if d in rec)) if rec else None
    items = ["%-6s %-7s %s" % (a, d, DIFF[d]["note"]) for a, d in ITEMS] + \
            ["%-14s the computer skates" % AUTO_LABEL]
    title_screen(cv, "FROSTCLAIM", "carve the lake, claim the ice", items, sel, best,
                 extra=["", "C / Space: slow carve - a slow claim counts double"],
                 keys="Up/Down choose   Enter start   M %s   ? help   Esc back" % SND.label().lower(),
                 help_lines=help_lines(), show_help=help_)
    return cv


def too_small(term):
    term.write("\x1b[0m\x1b[2J\x1b[HPlease make the window larger (%dx%d)." % (MIN_COLS, MIN_ROWS))


class Controls:
    """Held arrows steer on the solid ice; a tap always counts for one cell (the next turn out on the lake)."""

    def __init__(self, kitty):
        self.held = HeldKeys(kitty, first=0.3, repeat=0.12)
        self.last = None

    def feed(self, g, name, kind, now):
        if name not in DIRS:
            return
        self.held.feed(name, kind, now)
        if kind == "press":
            self.last = name
            g.turn = DIRS[name]

    def direction(self, now):
        self.held.tick(now)
        self.held.take_hits()
        if self.last and self.held.down(self.last):
            return DIRS[self.last]
        for k, d in DIRS.items():
            if self.held.down(k):
                return d
        return None


def run_auto(term):
    auto = AutoMode()
    k = 0
    while True:
        g = Game("normal", seed=None, auto=True)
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
            cv = render(g, cols, rows - 1, auto=True)
            full = Canvas(cols, rows)
            full.px[:cv.H] = cv.px
            full.px[cv.H:] = [[(0, 0, 0)] * cols for _ in range(full.H - cv.H)]
            full.text = cv.text
            auto.banner(full, extra="lake %d" % g.level)
            term.write(full.emit())
            time.sleep(max(0, 1 / 60 - (time.time() - now)))


def play(term, diff):
    kitty = getattr(term, "kitty", False)
    while True:
        g = Game(diff)
        ctl = Controls(kitty)
        last = time.time()
        again = False
        while True:
            now = time.time()
            dt = min(0.1, now - last)
            last = now
            events = term.events(0) if hasattr(term, "events") else [(k, "press") for k in term.keys(0)]
            for name, kind in events:
                if kind != "press":
                    ctl.feed(g, name, kind, now)
                    continue
                if g.state == "over":
                    if name in ("q", "esc"):
                        return
                    if name in ("enter", " ") and g.state_t < -0.8:
                        again = True
                    continue
                a = shared_key(name, g.paused, pause_keys=("esc", "p"))
                if a == "pause":
                    g.paused = True
                    SND.play("pause")
                elif a == "resume":
                    g.paused = g.help = False
                elif a == "quit":
                    return
                elif a == "help":
                    g.help = not g.help
                    g.paused = True
                elif a == "sound":
                    if SND.toggle():
                        SND.play("sound_on")
                elif a is None:
                    if name in ("c", " "):
                        g.slow = not g.slow
                        SND.play("slow" if g.slow else "fast", 0.6)
                    elif name == "enter" and g.state == "intro":
                        g.state_t = 0.0
                    else:
                        ctl.feed(g, name, kind, now)
            if again:
                break
            g.inp = ctl.direction(now)
            g.update(dt)
            if g.state == "over" and not g.recorded:
                g.recorded = True
                g.record = submit(GAME, diff, g.score) and g.score > 0
            cols, rows = term.size()
            if cols < MIN_COLS or rows < MIN_ROWS:
                too_small(term)
                time.sleep(0.2)
                continue
            term.write(render(g, cols, rows).emit())
            time.sleep(max(0, 1 / 60 - (time.time() - now)))


def main():
    with KeyTerminal() as term:
        demo = TitleDemo()
        sel, help_ = 1, False
        n = len(ITEMS) + 1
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
            term.write(render_menu(demo, cols, rows, sel, min(0.1, now - last), help_).emit())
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
                    sel = (sel - 1) % n
                    SND.play("menu")
                elif k in ("down", "s"):
                    sel = (sel + 1) % n
                    SND.play("menu")
                elif k == "m":
                    if SND.toggle():
                        SND.play("sound_on")
                elif k in ("enter", " "):
                    SND.play("start")
                    go = True
            if go:
                if sel == len(ITEMS):
                    run_auto(term)
                else:
                    play(term, ITEMS[sel][1])
                last = time.time()


# =============================================================================================
# Self-test:  python3 frostclaim.py --selftest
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
        g = Game("normal", seed=11, demo=True, level=2)
        g.state = "play"
        g.score = 0
        shot = None
        for i in range(60 * 240):
            g.step(1 / 60)
            if g.state != "play":
                if g.state == "over":
                    break
                continue
            if g.carving and len(g.trail) > 10 and g.pct > 0.42:
                shot = True
                break
        g.demo = False
        cv = render(g, cols, rows)
    finally:
        SND.enabled = quiet
    return cv


def _carve(g, path):
    """Drive the skater cell by cell (the rules, without timing)."""
    for d in path:
        if g.state != "play":
            break
        g.move_player(d)


def selftest():
    import os
    import tempfile
    import arcadekit
    t0 = time.time()
    tmp = os.path.join(tempfile.mkdtemp(), "scores.json")
    arcadekit.SCORES_PATH = tmp
    SND.enabled = False

    def fresh(**kw):
        g = Game("normal", seed=1, **kw)
        g.state = "play"
        g.runners = []
        return g

    # a straight cut from shore to shore: the side without a wisp freezes, the wisp's side stays open
    g = fresh()
    g.wisps = [Mover(10, 20, 1, 1, "wisp", W_SPEED)]
    g.x, g.y = 20, 1
    _carve(g, [(0, 1)] * 37)
    assert not g.carving and g.y == 38, (g.carving, g.y)
    assert g.grid[20][30] == ICE and g.grid[20][10] == WATER and g.grid[20][20] == ICE
    want = (GW - BORDER - 21) * (GH - 2 * BORDER) + (GH - 2 * BORDER)
    assert INTERIOR - g.water_count == want, (INTERIOR - g.water_count, want)
    assert g.score == want * 10 * 2, g.score                         # a big cut counts double
    assert abs(g.pct - want / INTERIOR) < 1e-9
    # wisps on both sides: only the line itself freezes
    g = fresh()
    g.wisps = [Mover(10, 20, 1, 1, "wisp", W_SPEED), Mover(40, 20, 1, 1, "wisp", W_SPEED)]
    g.x, g.y = 20, 1
    _carve(g, [(0, 1)] * 37)
    assert INTERIOR - g.water_count == GH - 2 * BORDER and g.grid[20][30] == WATER
    # slow carve doubles a claim
    g = fresh()
    g.wisps = [Mover(30, 30, 1, 1, "wisp", W_SPEED), Mover(31, 31, 1, 1, "wisp", W_SPEED)]
    g.slow = True
    g.x, g.y = 5, 1
    _carve(g, [(0, 1)] * 3 + [(-1, 0)] * 4)
    assert not g.carving and g.score > 0
    small = g.score
    g2 = fresh()
    g2.wisps = list(g.wisps)
    g2.x, g2.y = 5, 1
    _carve(g2, [(0, 1)] * 3 + [(-1, 0)] * 4)
    assert small == 2 * g2.score, (small, g2.score)
    # no turning back on the line; crossing it costs a skater and the line
    g = fresh()
    g.wisps = [Mover(40, 30, 1, 1, "wisp", W_SPEED)]
    g.x, g.y = 20, 1
    _carve(g, [(0, 1)] * 4 + [(0, -1)])
    assert g.carving and g.y == 6, "turning back must be ignored"
    _carve(g, [(1, 0), (0, -1), (-1, 0)])
    assert g.state == "dying" and g.lives == 2 and (g.x, g.y) == (20, 1)
    assert all(g.grid[y][20] == WATER for y in range(2, 8)), "the broken line must melt"
    # a wisp touching the line breaks it
    g = fresh()
    w = Mover(24, 8, -1, 1, "wisp", W_SPEED)
    g.wisps = [w]
    g.x, g.y = 20, 1
    _carve(g, [(0, 1)] * 10)
    assert g.carving
    for _ in range(6):
        if g.state != "play":
            break
        g.wisp_move(w)
    assert g.state == "dying" and "wisp" in g.reason and not g.trail, g.reason
    # a wisp never enters solid ice, a runner never leaves it
    g = Game("hard", seed=5, demo=True, level=5)
    g.state = "play"
    for i in range(60 * 60):
        g.step(1 / 60)
        if g.state == "play":
            for w in g.wisps:
                assert g.grid[w.y][w.x] == WATER, ("wisp on ice", w.kind)
            for r in g.runners:
                assert g.grid[r.y][r.x] == ICE, "runner off the ice"
        if g.state == "over":
            break
    # a runner that reaches the skater on the ice catches them
    g = fresh()
    g.wisps = [Mover(30, 20, 1, 1, "wisp", W_SPEED)]
    r = Mover(14, 0, 1, 1, "runner", R_SPEED)
    g.runners = [r]
    g.x, g.y = 15, 1
    g.runner_move(r)
    assert g.state == "dying" and "runner" in g.reason
    # thaw wisps melt inner ice, never the shore
    g = fresh()
    g.x, g.y = 50, 1
    w = Mover(20, 20, 1, 1, "thaw", W_SPEED)
    g.wisps = [w]
    for y in range(GH):
        for x in range(GW):
            if g.grid[y][x] == WATER and x >= 23:
                g.grid[y][x] = ICE
                g.water_count -= 1
    before = g.water_count
    for _ in range(400):
        w.cool = 0
        g.wisp_move(w)
    assert g.water_count > before, "the thaw wisp melted nothing"
    for x in range(GW):
        assert g.grid[0][x] == ICE and g.grid[1][x] == ICE and g.grid[GH - 1][x] == ICE
    for y in range(GH):
        assert g.grid[y][0] == ICE and g.grid[y][GW - 1] == ICE
    # starflakes: enclosed, they give their gift
    g = fresh()
    g.wisps = [Mover(40, 20, 1, 1, "wisp", W_SPEED)]
    g.flake = dict(x=10, y=10, kind="life", end=99, born=0)
    lives = g.lives
    g.x, g.y = 20, 1
    _carve(g, [(0, 1)] * 37)
    assert g.lives == lives + 1 and g.flake is None
    # the lake is won at the quota: bonus, then the next lake
    g = fresh()
    g.wisps = [Mover(50, 30, 1, 1, "wisp", W_SPEED)]
    for y in range(BORDER, GH - BORDER):
        for x in range(BORDER, 40):
            g.grid[y][x] = ICE
            g.water_count -= 1
    g.disp = [row[:] for row in g.grid]
    g.x, g.y = 45, 1
    _carve(g, [(0, 1)] * 37)
    assert g.state == "clear" and g.pct >= QUOTA, (g.state, g.pct)
    for _ in range(60 * 4):
        g.step(1 / 60)
    assert g.level == 2 and g.state in ("intro", "play") and g.pct == 0 and len(g.runners) == 1
    # game over after the last skater
    g = fresh()
    g.lives = 1
    g.wisps = [Mover(40, 30, 1, 1, "wisp", W_SPEED)]
    g.x, g.y = 20, 1
    _carve(g, [(0, 1)] * 3 + [(1, 0), (0, -1), (-1, 0)])
    for _ in range(120):
        g.step(1 / 60)
    assert g.state == "over"
    # the computer skater claims ice on its own
    claimed = []
    for seed in (2, 3, 4):
        g = Game("normal", seed=seed, demo=True)
        g.state = "play"
        for i in range(60 * 90):
            g.step(1 / 60)
            if g.state in ("over", "clear") or g.level > 1:
                break
        claimed.append(g.level > 1 or g.state == "clear" or g.pct)
    good = sum(1 for c in claimed if c is True or c > 0.4)
    assert good >= 2, "the computer skater claims too little: %r" % claimed
    # drawing: every size, every state, every scene; tiny windows refuse
    for cols, rows in ((60, 22), (100, 32), (180, 50), (255, 80)):
        d = TitleDemo()
        for i in range(10):
            d.scene(cols, rows, 0.1)
        for sel in range(len(ITEMS) + 1):
            render_menu(d, cols, rows, sel, 0.05, sel == 1).emit()
        for lv in range(1, 5):
            g = Game("normal", seed=lv, level=lv)
            g.slow = lv % 2 == 0
            for st in ("intro", "play", "clear", "dying", "over"):
                g.state, g.state_t, g.clear_bonus = st, 0.5, 1000
                g.reason = "a wisp broke your line"
                render(g, cols, rows).emit()
            g.state = "play"
            g.paused = True
            render(g, cols, rows).emit()
            g.help = True
            render(g, cols, rows).emit()
    try:
        TitleDemo().scene(30, 10, 0.1)
        raise AssertionError("a tiny scene should refuse")
    except ValueError:
        pass
    shot = screenshot(100, 32)
    shot.emit()
    # finer pixels: the same lake, more pixels per cell, finer sprites
    a, b = look_for(140, 44, True, 0), look_for(255, 80, True, 0)
    assert b.s > a.s * 1.6 and abs((a.fx1 - a.fx0) / a.s - (b.fx1 - b.fx0) / b.s) < 2
    # a frame at 255x80 stays quick
    g = Game("normal", seed=3, demo=True, level=2)
    g.state = "play"
    render(g, 255, 80)
    t1 = time.time()
    for i in range(10):
        g.step(1 / 30)
        render(g, 255, 80).emit()
    ms = (time.time() - t1) / 10 * 1000
    # auto mode and a real play loop
    term = FakeTerm([(0.1, "+"), (0.2, "+"), (0.5, " "), (0.6, "?"), (0.7, "x"), (0.8, " "), (1.2, "esc")])
    run_auto(term)
    assert term.frames > 5 and not term.script
    term = FakeTerm([(0.1, "enter"), (0.2, "down"), (0.4, "c"), (0.5, "right"), (0.7, "esc"), (0.8, "?"),
                     (0.9, "v"), (1.0, "v"), (1.05, "v"), (1.1, "esc"), (1.3, "esc"), (1.4, "q")])
    play(term, "normal")
    assert term.frames > 5
    assert not os.path.exists(tmp), "a score was written without a finished game"
    print("Self-test ok: cuts claim the wisp-free side, both-sided wisps, slow carve x2, no turning back, own line "
          "and wisp hits break the line, runners catch, wisps stay on open ice and runners on solid ice, thaw spares "
          "the shore, starflakes, quota and next lake, game over, computer skater %d/3, titles and states at four "
          "sizes, auto mode, play loop; frame at 255x80 %.1f ms (%.1fs)" % (good, ms, time.time() - t0))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        main()
