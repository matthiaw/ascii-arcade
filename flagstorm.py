#!/usr/bin/env python3
# Copyright (c) 2026 Matthias Wegner
# SPDX-License-Identifier: MIT (see the LICENSE file)
"""FLAGSTORM - capture the flag in a sci-fi arena, first person, for up to four players over the LAN.

Two teams, two flags. Run into the enemy base, grab their flag and carry it home - a capture only counts while
your own flag is at home. Whoever is shot drops the flag where they fell; touch your own dropped flag to send it
home, or it goes home by itself after a while. Four weapons lie around the arena (pulse rifle, scattergun, arc
lance, plasma launcher), with health and armour. Bots fill every empty place, on three levels.

Arenas are plain text files: three come with the game, your own go into ~/.ascii_arcade_maps/flagstorm/
(`python3 flagstorm.py --maps` shows the folder and the map key, `--new-map NAME` writes a starter map,
`--check-map FILE` checks one). Over the LAN the host's computer runs the match and the host's arena is used,
so the others need nothing but the arcade.

Keys: W / S or Up / Down move, A / D step sideways, Left / Right turn, Space fire, 1-4 or Q weapon, Tab score,
Esc / P pause (R there: a smaller font for finer pixels), ? help. Held keys are exact in terminals with the kitty
keyboard protocol (kitty, WezTerm, Ghostty, recent iTerm2).

Part of the ASCII ARCADE. Pure Python 3, no dependencies (macOS / Linux, truecolor terminal recommended).
Run:        python3 flagstorm.py
Self-test:  python3 flagstorm.py --selftest
"""
import math
import os
import random
import sys
import time
from collections import deque

from arcadekit import (AUTO_LABEL, PAUSE_LINES, AutoMode, Canvas, HeldKeys, MouseKeyTerminal, MouseLook, clamp,
                       load_scores, mix, overlay, scale_art, shade, shared_key, submit, title_screen)
from arcadesound import Sound, load_settings, save_settings
import arcadenet

GAME = "flagstorm"
NAME = "FLAGSTORM"
DT = 1 / 60                       # fixed simulation step
MIN_COLS, MIN_ROWS = 60, 22
TAU = math.pi * 2
TEAM_NAME = ["RED", "BLUE"]
TEAM_COL = [(240, 72, 60), (60, 150, 255)]
TEAM_DARK = [(120, 30, 30), (26, 60, 130)]
SKILLS = ["easy", "normal", "hard"]
SKILL = {  # reaction (s), aim error (rad), turn speed (rad/s), how wide the fire cone is
    "easy": dict(react=0.75, err=0.16, turn=2.4, cone=0.16),
    "normal": dict(react=0.42, err=0.085, turn=3.4, cone=0.10),
    "hard": dict(react=0.22, err=0.04, turn=4.8, cone=0.06),
}
P_SPEED, P_STRAFE, P_TURN = 3.4, 3.0, 2.7    # units / s, rad / s
P_R = 0.24                                    # body radius against walls
HIT_R = 0.34                                  # how close a shot must pass to hit a body
FLAG_R = 0.6                                  # touching a flag or a base
RESPAWN, SPAWN_SHIELD = 3.0, 1.6
FLAG_HOME_AFTER = 20.0                        # a dropped flag goes home by itself
MAX_HP, MAX_ARMOR = 100, 100
CAPS = [1, 3, 5]
TIMES = [5, 10, 15]                           # minutes
FOV_PLANE = 0.70                              # tan(half the field of view): about 70 degrees
WEAPONS = [
    dict(key="pulse", name="PULSE RIFLE", cd=0.11, dmg=6, pellets=1, spread=0.03, start=80, max=150, pick=0,
         kind="hit", reach=30.0, col=(120, 230, 255)),
    dict(key="scatter", name="SCATTERGUN", cd=0.8, dmg=9, pellets=7, spread=0.11, start=0, max=24, pick=10,
         kind="hit", reach=14.0, col=(255, 170, 70)),
    dict(key="lance", name="ARC LANCE", cd=1.3, dmg=78, pellets=1, spread=0.0, start=0, max=12, pick=6,
         kind="beam", reach=60.0, col=(200, 120, 255)),
    dict(key="plasma", name="PLASMA LAUNCHER", cd=0.9, dmg=85, pellets=1, spread=0.0, start=0, max=16, pick=8,
         kind="orb", reach=40.0, col=(130, 255, 120), speed=10.0, splash=1.7),
]
WKEY = {w["key"]: i for i, w in enumerate(WEAPONS)}
ITEM_RESPAWN = {"health": 12.0, "armor": 20.0, "scatter": 15.0, "lance": 18.0, "plasma": 18.0}

SND = Sound(GAME, {
    "pulse": [dict(w="square", f=1400, f2=700, d=0.035, v=0.07, duty=0.25)],
    "scatter": [dict(w="noise", f=2600, f2=300, d=0.2, v=0.34, r="lin")],
    "lance": [dict(w="saw", f=2200, f2=180, d=0.38, v=0.28), dict(w="noise", f=6000, f2=2000, d=0.1, v=0.12, at=0)],
    "plasma": [dict(w="tri", f=260, f2=900, d=0.22, v=0.3)],
    "boom": [dict(w="noise", f=1300, f2=70, d=0.5, v=0.5, r="lin"), dict(w="square", f=90, f2=40, d=0.35, v=0.2, at=0)],
    "hit": [dict(w="noise", f=5200, f2=2600, d=0.03, v=0.11)],
    "hurt": [dict(w="square", f=230, f2=110, d=0.12, v=0.22, duty=0.4)],
    "frag": [dict(w="square", f=880, d=0.05, v=0.2, duty=0.25), dict(w="square", f=1320, d=0.08, v=0.2, duty=0.25)],
    "die": [dict(w="saw", f=400, f2=60, d=0.6, v=0.3, r="lin")],
    "take": [dict(w="square", f=f, d=0.07, v=0.26, duty=0.25) for f in (660, 880, 1100)],
    "return": [dict(w="tri", f=f, d=0.08, v=0.3) for f in (1100, 880, 660)],
    "capture": [dict(w="square", f=f, d=0.1, v=0.28, duty=0.25) for f in (523, 659, 784, 1047)] +
               [dict(w="tri", f=1047, d=0.5, v=0.35, vib=(6, 0.25), r="lin")],
    "pickup": [dict(w="tri", f=1200, f2=1800, d=0.06, v=0.2)],
    "respawn": [dict(w="tri", f=300, f2=1200, d=0.25, v=0.22)],
    "win": [dict(w="square", f=f, d=0.12, v=0.3, duty=0.25) for f in (523, 659, 784, 1047, 1319)],
    "lose": [dict(w="tri", f=392, d=0.2, v=0.32), dict(w="tri", f=330, d=0.2, v=0.32),
             dict(w="tri", f=262, d=0.5, v=0.32, r="lin")],
    "menu": [dict(w="tri", f=660, d=0.025, v=0.2)],
    "start": [dict(w="square", f=523, d=0.05, v=0.3, duty=0.25), dict(w="square", f=784, d=0.12, v=0.3, duty=0.25)],
    "pause": [dict(w="tri", f=523, f2=392, d=0.07, v=0.22)],
    "sound_on": [dict(w="tri", f=440, d=0.06, v=0.35), dict(w="tri", f=880, d=0.12, v=0.35)],
})


def help_lines(kitty=True):
    return [
        "FLAGSTORM - keys",
        "",
        "W / S, Up / Down     move",
        "A / D                step sideways",
        "Left / Right, mouse  turn (the window edge: keep turning)",
        "Space, left button   fire",
        "1 2 3 4 / Q, wheel   weapon (Q, wheel: the next one)",
        "Tab                  score board",
        "Esc / P              pause (R there: font size)",
        "",
        "Grab the enemy flag in their base and carry it",
        "to yours. A capture counts only while your own",
        "flag is at home. Shot? You drop the flag. Touch",
        "your own dropped flag to send it home.",
        "",
        "Held keys: %s" % ("exact (kitty protocol)" if kitty else "classic terminal - keep tapping"),
    ]


# =============================================================================================
# Arenas: plain text. A header (name:, author:), a line "---", then the map. See MAP_KEY.
# =============================================================================================
MAP_DIR = os.path.expanduser("~/.ascii_arcade_maps/flagstorm")
MAP_KEY = """\
Map key (one character per cell; the map may be up to 80 x 80):
  #  hull wall            =  wall with a light strip      %  energy glass (a wall)
  x  red team wall        o  blue team wall               (space)  solid rock
  .  floor                R  red flag base                B  blue flag base
  r  red spawn point      b  blue spawn point             +  health      *  armour
  S  scattergun           L  arc lance                    P  plasma launcher
Exactly one R and one B, at least one r and one b; every base and spawn point must be reachable.
Lines starting with ; are comments. The header (name: ..., author: ...) comes before a line ---."""
WALL_KIND = {"#": "hull", "=": "panel", "%": "glass", "x": "redwall", "o": "bluewall", " ": "rock"}
FLOOR_CH = ".RBrb+*SLP"
ITEM_CH = {"+": "health", "*": "armor", "S": "scatter", "L": "lance", "P": "plasma"}


class MapError(ValueError):
    def __init__(self, problems):
        ValueError.__init__(self, "; ".join(problems))
        self.problems = problems


class Arena:
    """A parsed, checked arena."""

    def __init__(self, text, source="(built in)"):
        self.source = source
        head, body = {}, None
        lines = text.replace("\t", "    ").split("\n")
        problems = []
        if "---" in [l.strip() for l in lines]:
            k = [l.strip() for l in lines].index("---")
            for l in lines[:k]:
                if l.strip().startswith(";") or ":" not in l:
                    continue
                a, b = l.split(":", 1)
                head[a.strip().lower()] = b.strip()
            body = lines[k + 1:]
        else:
            body = lines
        body = [l.rstrip("\r\n") for l in body if not l.strip().startswith(";")]
        while body and not body[-1].strip():
            body.pop()
        while body and not body[0].strip():
            body.pop(0)
        self.name = head.get("name", "").strip()[:28] or os.path.splitext(os.path.basename(source))[0].title()
        self.author = head.get("author", "").strip()[:28]
        if not body:
            raise MapError(["no map lines"])
        w, h = max(len(l) for l in body), len(body)
        if not (6 <= w <= 80 and 6 <= h <= 80):
            problems.append("size %dx%d (6 to 80 each way)" % (w, h))
        grid = [l.ljust(w) for l in body]
        bad = sorted(set(ch for l in grid for ch in l if ch not in WALL_KIND and ch not in FLOOR_CH))
        if bad:
            problems.append("unknown characters: %s" % " ".join(repr(c) for c in bad))
        # a ring of rock around everything: no ray or body ever leaves the map
        self.w, self.h = w + 2, h + 2
        self.grid = [" " * self.w] + [" " + l + " " for l in grid] + [" " * self.w]
        self.solid = [[ch in WALL_KIND or ch not in FLOOR_CH for ch in row] for row in self.grid]
        self.kind = [[WALL_KIND.get(ch, "hull") for ch in row] for row in self.grid]
        self.bases, self.spawns, self.items = [None, None], [[], []], []
        for y, row in enumerate(self.grid):
            for x, ch in enumerate(row):
                c = (x + 0.5, y + 0.5)
                if ch in "RB":
                    t = "RB".index(ch)
                    if self.bases[t] is not None:
                        problems.append("more than one %s base" % TEAM_NAME[t].lower())
                    self.bases[t] = c
                elif ch in "rb":
                    self.spawns["rb".index(ch)].append(c)
                elif ch in ITEM_CH:
                    self.items.append((ITEM_CH[ch], c[0], c[1]))
        for t in (0, 1):
            if self.bases[t] is None:
                problems.append("no %s base (%s)" % (TEAM_NAME[t].lower(), "RB"[t]))
            if not self.spawns[t]:
                problems.append("no %s spawn point (%s)" % (TEAM_NAME[t].lower(), "rb"[t]))
        if not problems:
            far = self.flood(self.bases[0])
            for t in (0, 1):
                for c in [self.bases[t]] + self.spawns[t]:
                    if (int(c[0]), int(c[1])) not in far:
                        problems.append("%s at column %d, row %d cannot be reached" % (
                            ("base" if c == self.bases[t] else "spawn"), int(c[0]), int(c[1])))
                        break
        if problems:
            raise MapError(problems)
        self.cells = sorted(self.flood(self.bases[0]))
        self.floor_id, self.ceil_id = self.surfaces()

    def flood(self, start):
        sx, sy = int(start[0]), int(start[1])
        seen, q = {(sx, sy)}, deque([(sx, sy)])
        while q:
            x, y = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (x + dx, y + dy)
                if n not in seen and not self.solid[n[1]][n[0]]:
                    seen.add(n)
                    q.append(n)
        return seen

    def surfaces(self):
        """Which floor and ceiling texture each cell gets: plain deck in two shades, team zones near the bases,
        glowing pads under the flags, light panels in the ceiling."""
        fl = [[0] * self.w for _ in range(self.h)]
        ce = [[0] * self.w for _ in range(self.h)]
        for y in range(self.h):
            for x in range(self.w):
                fl[y][x] = (x + y) % 2
                if (x % 4 == 1 and y % 3 == 1):
                    ce[y][x] = 1
                for t in (0, 1):
                    bx, by = self.bases[t]
                    d = math.hypot(x + 0.5 - bx, y + 0.5 - by)
                    if d < 0.6:
                        fl[y][x] = 4 + t
                        ce[y][x] = 2 + t
                    elif d < 3.2:
                        fl[y][x] = 2 + t
        for t in (0, 1):
            for sx, sy in self.spawns[t]:
                fl[int(sy)][int(sx)] = 6 + t
        return fl, ce

    def wall(self, x, y):
        xi, yi = int(math.floor(x)), int(math.floor(y))
        if 0 <= xi < self.w and 0 <= yi < self.h:
            return self.solid[yi][xi]
        return True


def mirror(half, rows):
    """A built-in arena from its left half: the right half is the mirror image with the teams swapped."""
    swap = {"R": "B", "B": "R", "r": "b", "b": "r", "x": "o", "o": "x"}
    out = []
    for l in rows:
        l = l.ljust(half)
        out.append(l + "".join(swap.get(c, c) for c in reversed(l)))
    return out


BUILTIN = [
    ("Twin Spires", mirror(16, [
        "################",
        "#xxxxxx#........",
        "#r....x#..+.....",
        "#.....x#........",
        "#..R......####..",
        "#.........#.....",
        "#r....x...#..L..",
        "#xx=xxx...#.....",
        "#.........=.....",
        "#..*...S..=.....",
        "#.........####..",
        "####..###.......",
        "#P....#.....+...",
        "#.....=.........",
        "################",
    ])),
    ("Reactor Core", mirror(17, [
        "#################",
        "#xxxxxx#.......%%",
        "#r....x#..+....%.",
        "#..R..=.....%%.%.",
        "#.....=.....%..S.",
        "#r....x.....%....",
        "#xx.xxx#....%%...",
        "#.......#........",
        "#..*....#..##..P.",
        "#.......=..#.....",
        "####.####..#..L..",
        "#.........=#.....",
        "#..+......=......",
        "#################",
    ])),
    ("Skybridge", mirror(19, [
        "###################",
        "#xxxxx#===========#",
        "#r...x#...........=",
        "#.....#..S....##..=",
        "#..R..........##...",
        "#.....#...........=",
        "#r...x#==.========#",
        "#xx.xx#..........##",
        "###.###..+..P.....=",
        "#*.............L...",
        "###.####..........#",
        "  #.#  ###===######",
        "  #+#",
        "  ###",
    ])),
]


def builtin_arenas():
    return [Arena("name: %s\nauthor: ASCII ARCADE\n---\n%s" % (n, "\n".join(rows)), "(built in)")
            for n, rows in BUILTIN]


def user_arenas(folder=None):
    """(arenas, problems) from the maps folder: every *.txt there; a broken one is listed, not loaded."""
    folder = folder or MAP_DIR
    arenas, problems = [], []
    try:
        names = sorted(n for n in os.listdir(folder) if n.lower().endswith(".txt"))
    except OSError:
        return arenas, problems
    for n in names[:60]:
        path = os.path.join(folder, n)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read(64 * 1024)
            arenas.append(Arena(text, path))
        except MapError as e:
            problems.append((n, e.problems))
        except OSError as e:
            problems.append((n, [str(e)]))
    return arenas, problems


def all_arenas():
    own, problems = user_arenas()
    return builtin_arenas() + own, problems


NEW_MAP = """\
; A FLAGSTORM arena. Put it into %s and it shows up in the map list.
; Map key: python3 flagstorm.py --maps
name: %s
author: you
---
######################
#xxxxx#........#ooooo#
#r...x...+......o...b#
#..R......*.......B..#
#r...x...+......o...b#
#xxxxx#........#ooooo#
######################
"""


# =============================================================================================
# The match
# =============================================================================================
class Player:
    def __init__(self, idx, name, team, ctl, skill="normal"):
        self.idx, self.name, self.team, self.ctl = idx, name, team, ctl
        self.skill = skill
        self.brain = Brain(skill, idx) if ctl == "bot" else None
        self.x = self.y = 0.0
        self.ang = 0.0
        self.alive = False
        self.respawn = 0.5
        self.hp, self.armor = MAX_HP, 0
        self.shield = 0.0
        self.has = [True, False, False, False]
        self.ammo = [w["start"] for w in WEAPONS]
        self.weapon = 0
        self.cd = 0.0
        self.regen = 0.0
        self.carrying = None          # the team whose flag this player holds
        self.kills = self.deaths = self.caps = self.returns = 0
        self.inp = Inp()
        self.hurt = self.muzzle = self.hitmark = 0.0
        self.bob = 0.0
        self.moving = False
        self.board = False
        self.last_hit_by = None


class Inp:
    __slots__ = ("fwd", "strafe", "turn", "fire", "weapon", "cycle", "look")

    def __init__(self, fwd=0.0, strafe=0.0, turn=0.0, fire=False, weapon=None, cycle=False, look=0.0):
        self.fwd, self.strafe, self.turn, self.fire, self.weapon, self.cycle = fwd, strafe, turn, fire, weapon, cycle
        self.look = look          # the mouse: radians to turn at once (used up by the next step)


class Flag:
    def __init__(self, team, home):
        self.team, self.home = team, home
        self.x, self.y = home
        self.state = "home"
        self.carrier = None
        self.timer = 0.0


class Game:
    def __init__(self, arena, slots, caps=3, minutes=10, seed=None, demo=False):
        """slots: [(name, team, ctl, skill)] with ctl 'human', 'lan' or 'bot'."""
        self.arena = arena
        self.rnd = random.Random(seed)
        self.players = [Player(i, n, t, c, s) for i, (n, t, c, s) in enumerate(slots)]
        self.flags = [Flag(t, arena.bases[t]) for t in (0, 1)]
        self.items = [dict(kind=k, x=x, y=y, up=True, t=0.0) for k, x, y in arena.items]
        self.score = [0, 0]
        self.caps_to_win, self.time_limit = caps, minutes * 60.0
        self.t = 0.0
        self.phase, self.phase_t = "warmup", 3.0
        self.winner = None
        self.orbs, self.beams, self.parts = [], [], []
        self.feed = deque(maxlen=5)
        self.events = []
        self.paused = self.help = False
        self.demo = demo
        self.acc = 0.0
        self.over_t = 0.0
        self.nav = {}
        for p in self.players:
            self.spawn(p, first=True)

    # -- helpers ---------------------------------------------------------------------------------
    def say(self, text, col=(230, 230, 240)):
        self.feed.append((text, col, self.t))

    def ev(self, name, x=None, y=None):
        self.events.append((name, x, y))

    def team_of(self, t):
        return [p for p in self.players if p.team == t]

    def spawn(self, p, first=False):
        pts = self.arena.spawns[p.team]
        foes = [q for q in self.players if q.alive and q.team != p.team]
        best = max(pts, key=lambda c: min([math.hypot(c[0] - q.x, c[1] - q.y) for q in foes] or [99]) +
                   self.rnd.random() * 0.5)
        p.x, p.y = best
        ex, ey = self.arena.bases[1 - p.team]
        p.ang = math.atan2(ey - p.y, ex - p.x)
        p.alive, p.hp, p.armor = True, MAX_HP, 0
        p.shield = SPAWN_SHIELD
        p.has = [True, False, False, False]
        p.ammo = [w["start"] for w in WEAPONS]
        p.weapon, p.cd, p.carrying = 0, 0.3, None
        if p.brain:
            p.brain.reset()
        if not first:
            self.ev("respawn", p.x, p.y)

    def los(self, x0, y0, x1, y1):
        d = math.hypot(x1 - x0, y1 - y0)
        return d < 1e-6 or ray_wall(self.arena, x0, y0, (x1 - x0) / d, (y1 - y0) / d, d + 0.01)[0] >= d - 0.05

    # -- the clock -------------------------------------------------------------------------------
    def update(self, dt):
        if self.paused:
            return
        self.acc = min(self.acc + dt, 0.25)
        while self.acc >= DT:
            self.acc -= DT
            self.step()

    def step(self):
        self.t += DT
        if self.phase == "over":
            self.over_t += DT
            self.effects()
            return
        if self.phase == "warmup":
            self.phase_t -= DT
            if self.phase_t <= 0:
                self.phase = "play"
                self.say("FIGHT!", (255, 230, 120))
                self.ev("start")
        for p in self.players:
            if p.brain and p.alive:
                p.inp = p.brain.think(self, p)
            self.move(p)
        self.shots_and_items()
        self.flag_rules()
        self.effects()
        if self.phase == "play":
            self.time_limit -= DT
            if max(self.score) >= self.caps_to_win:
                self.end(0 if self.score[0] > self.score[1] else 1)
            elif self.time_limit <= 0:
                self.end(None if self.score[0] == self.score[1] else (0 if self.score[0] > self.score[1] else 1))

    def end(self, winner):
        self.phase, self.winner = "over", winner
        self.over_t = 0.0
        self.say("%s WINS" % TEAM_NAME[winner] if winner is not None else "DRAW", (255, 230, 120))
        self.ev("over")

    # -- bodies ----------------------------------------------------------------------------------
    def move(self, p):
        for k in ("hurt", "muzzle", "hitmark"):
            setattr(p, k, max(0.0, getattr(p, k) - DT))
        if not p.alive:
            p.respawn -= DT
            if p.respawn <= 0 and self.phase != "over":
                self.spawn(p)
            return
        p.shield = max(0.0, p.shield - DT)
        i = p.inp
        p.ang = (p.ang + clamp(i.turn, -1.6, 1.6) * P_TURN * DT + i.look) % TAU
        i.look = 0.0
        if self.phase == "warmup":
            return
        c, s = math.cos(p.ang), math.sin(p.ang)
        fw, st = clamp(i.fwd, -1, 1), clamp(i.strafe, -1, 1)
        n = math.hypot(fw, st)
        if n > 1:
            fw, st = fw / n, st / n
        slow = 0.88 if p.carrying is not None else 1.0
        vx = (c * fw * P_SPEED + -s * st * P_STRAFE) * slow
        vy = (s * fw * P_SPEED + c * st * P_STRAFE) * slow
        p.moving = abs(fw) + abs(st) > 0.1
        if p.moving:
            p.bob += DT * 9
        self.slide(p, vx * DT, vy * DT)
        # weapons
        if i.weapon is not None and 0 <= i.weapon < 4 and p.has[i.weapon] and p.weapon != i.weapon:
            p.weapon, p.cd = i.weapon, max(p.cd, 0.25)
        if i.cycle:
            i.cycle = False
            for k in range(1, 5):
                j = (p.weapon + k) % 4
                if p.has[j] and p.ammo[j] > 0:
                    p.weapon, p.cd = j, max(p.cd, 0.25)
                    break
        p.cd = max(0.0, p.cd - DT)
        p.regen += DT
        if p.regen > 0.3:
            p.regen = 0.0
            if p.ammo[0] < 40:
                p.ammo[0] += 1
        if p.ammo[p.weapon] <= 0:
            best = max((j for j in range(4) if p.has[j] and p.ammo[j] > 0), default=0, key=lambda j: j)
            p.weapon = best
        if i.fire and p.cd <= 0 and p.ammo[p.weapon] > 0 and self.phase == "play":
            self.fire(p)

    def slide(self, p, mx, my):
        a = self.arena
        for axis in (0, 1):
            nx, ny = (p.x + mx, p.y) if axis == 0 else (p.x, p.y + my)
            if not any(a.wall(nx + ox, ny + oy) for ox in (-P_R, P_R) for oy in (-P_R, P_R)):
                p.x, p.y = nx, ny

    # -- weapons ---------------------------------------------------------------------------------
    def fire(self, p):
        w = WEAPONS[p.weapon]
        p.cd = w["cd"]
        p.ammo[p.weapon] -= 1
        p.muzzle = 0.09
        self.ev(w["key"], p.x, p.y)
        gx, gy = p.x + math.cos(p.ang) * 0.3, p.y + math.sin(p.ang) * 0.3
        if w["kind"] == "orb":
            self.orbs.append(dict(x=gx, y=gy, vx=math.cos(p.ang) * w["speed"], vy=math.sin(p.ang) * w["speed"],
                                  by=p, life=4.0))
            return
        for _ in range(w["pellets"]):
            a = p.ang + self.rnd.gauss(0, w["spread"]) if w["spread"] else p.ang
            dx, dy = math.cos(a), math.sin(a)
            dw = ray_wall(self.arena, p.x, p.y, dx, dy, w["reach"])[0]
            q, dq = self.ray_body(p, p.x, p.y, dx, dy, dw)
            end = dq if q else dw
            ex, ey = p.x + dx * end, p.y + dy * end
            if w["kind"] == "beam" or self.rnd.random() < 0.35:
                self.beams.append([gx, gy, ex, ey, w["col"], 0.45 if w["kind"] == "beam" else 0.06, w["kind"]])
            if q:
                self.damage(q, w["dmg"], p, w["key"])
                p.hitmark = 0.15
            else:
                self.sparks(ex - dx * 0.05, ey - dy * 0.05, w["col"], 3)

    def ray_body(self, shooter, x, y, dx, dy, maxd):
        best, bd = None, maxd
        for q in self.players:
            if q is shooter or not q.alive or q.team == shooter.team:
                continue
            rx, ry = q.x - x, q.y - y
            along = rx * dx + ry * dy
            if 0 < along < bd and abs(-rx * dy + ry * dx) < HIT_R:
                best, bd = q, along
        return best, bd

    def damage(self, q, amount, by, how):
        if not q.alive or q.shield > 0 or self.phase != "play":
            return
        if by is not None and by is not q and by.team == q.team:
            return
        if q.armor > 0:
            soak = min(q.armor, int(amount * 2 / 3))
            q.armor -= soak
            amount -= soak
        q.hp -= amount
        q.hurt = 0.3
        q.last_hit_by = by
        self.ev("hurt", q.x, q.y)
        self.sparks(q.x, q.y, (255, 90, 70), 4, z=0.5)
        if q.hp <= 0:
            self.kill(q, by, how)

    def kill(self, q, by, how):
        q.alive, q.hp = False, 0
        q.deaths += 1
        q.respawn = RESPAWN
        self.ev("die", q.x, q.y)
        for _ in range(16):
            self.parts.append([q.x, q.y, 0.45, self.rnd.uniform(-2, 2), self.rnd.uniform(-2, 2),
                               self.rnd.uniform(0.5, 2.5), 0.7, TEAM_COL[q.team]])
        if q.carrying is not None:
            f = self.flags[q.carrying]
            f.state, f.carrier, f.timer = "dropped", None, FLAG_HOME_AFTER
            f.x, f.y = q.x, q.y
            q.carrying = None
            self.say("%s dropped the %s flag" % (q.name, TEAM_NAME[f.team]), TEAM_COL[f.team])
        if by is not None and by is not q:
            by.kills += 1
            self.ev("frag", by.x, by.y)
            self.say("%s > %s  (%s)" % (by.name, q.name, how), TEAM_COL[by.team])
        else:
            self.say("%s blew themself up" % q.name, TEAM_COL[q.team])

    def sparks(self, x, y, col, n, z=None):
        for _ in range(n):
            self.parts.append([x, y, z if z is not None else self.rnd.uniform(0.3, 0.7), self.rnd.uniform(-1, 1),
                               self.rnd.uniform(-1, 1), self.rnd.uniform(0.2, 1.4), 0.3, col])

    def shots_and_items(self):
        a = self.arena
        keep = []
        for o in self.orbs:
            o["life"] -= DT
            hit = o["life"] <= 0
            for _ in range(2):
                o["x"] += o["vx"] * DT / 2
                o["y"] += o["vy"] * DT / 2
                if a.wall(o["x"], o["y"]):
                    hit = True
                    o["x"] -= o["vx"] * DT / 2
                    o["y"] -= o["vy"] * DT / 2
                    break
                for q in self.players:
                    if q.alive and q is not o["by"] and q.team != o["by"].team and \
                            math.hypot(q.x - o["x"], q.y - o["y"]) < HIT_R + 0.05:
                        hit = True
                if hit:
                    break
            if hit:
                self.blast(o)
            else:
                keep.append(o)
        self.orbs = keep
        for it in self.items:
            if not it["up"]:
                it["t"] -= DT
                if it["t"] <= 0:
                    it["up"] = True
                continue
            for p in self.players:
                if p.alive and math.hypot(p.x - it["x"], p.y - it["y"]) < 0.55 and self.take_item(p, it["kind"]):
                    it["up"], it["t"] = False, ITEM_RESPAWN[it["kind"]]
                    self.ev("pickup", p.x, p.y)
                    break

    def blast(self, o):
        w = WEAPONS[WKEY["plasma"]]
        self.ev("boom", o["x"], o["y"])
        for _ in range(26):
            a = self.rnd.uniform(0, TAU)
            v = self.rnd.uniform(0.5, 3.2)
            self.parts.append([o["x"], o["y"], 0.45, math.cos(a) * v, math.sin(a) * v, self.rnd.uniform(-1, 2.5),
                               0.5, mix(w["col"], (255, 255, 230), self.rnd.random() * 0.6)])
        for q in self.players:
            d = math.hypot(q.x - o["x"], q.y - o["y"])
            if q.alive and d < w["splash"] and self.los(o["x"], o["y"], q.x, q.y):
                k = 1 - d / w["splash"]
                if q is o["by"]:
                    self.damage_self(q, int(w["dmg"] * 0.4 * k))
                else:
                    self.damage(q, int(w["dmg"] * (0.35 + 0.65 * k)), o["by"], "plasma")
                    o["by"].hitmark = 0.15

    def damage_self(self, q, amount):
        if amount <= 0 or self.phase != "play" or q.shield > 0:
            return
        q.hp -= amount
        q.hurt = 0.3
        if q.hp <= 0:
            self.kill(q, None, "plasma")

    def take_item(self, p, kind):
        if kind == "health":
            if p.hp >= MAX_HP:
                return False
            p.hp = min(MAX_HP, p.hp + 30)
        elif kind == "armor":
            if p.armor >= MAX_ARMOR:
                return False
            p.armor = min(MAX_ARMOR, p.armor + 50)
        else:
            j = WKEY[kind]
            if p.has[j] and p.ammo[j] >= WEAPONS[j]["max"]:
                return False
            new = not p.has[j]
            p.has[j] = True
            p.ammo[j] = min(WEAPONS[j]["max"], p.ammo[j] + WEAPONS[j]["pick"])
            if new and p.ctl == "bot":
                p.weapon = j
        return True

    # -- the flags -------------------------------------------------------------------------------
    def flag_rules(self):
        if self.phase != "play":
            return
        for f in self.flags:
            if f.state == "carried":
                c = f.carrier
                f.x, f.y = c.x, c.y
            elif f.state == "dropped":
                f.timer -= DT
                if f.timer <= 0:
                    self.flag_home(f)
                    self.say("The %s flag went home" % TEAM_NAME[f.team], TEAM_COL[f.team])
                    self.ev("return")
                    continue
            for p in self.players:
                if not p.alive or math.hypot(p.x - f.x, p.y - f.y) > FLAG_R:
                    continue
                if p.team != f.team and f.state in ("home", "dropped") and p.carrying is None:
                    f.state, f.carrier = "carried", p
                    p.carrying = f.team
                    p.shield = 0.0
                    self.say("%s has the %s flag!" % (p.name, TEAM_NAME[f.team]), TEAM_COL[p.team])
                    self.ev("take")
                    break
                if p.team == f.team and f.state == "dropped":
                    self.flag_home(f)
                    p.returns += 1
                    self.say("%s returned the %s flag" % (p.name, TEAM_NAME[f.team]), TEAM_COL[f.team])
                    self.ev("return")
                    break
        for p in self.players:
            if p.alive and p.carrying is not None:
                home = self.flags[p.team]
                bx, by = self.arena.bases[p.team]
                if home.state == "home" and math.hypot(p.x - bx, p.y - by) < FLAG_R:
                    f = self.flags[p.carrying]
                    self.flag_home(f)
                    p.carrying = None
                    p.caps += 1
                    self.score[p.team] += 1
                    self.say("%s CAPTURED the %s flag!  %s %d : %d %s" % (
                        p.name, TEAM_NAME[f.team], TEAM_NAME[0], self.score[0], self.score[1], TEAM_NAME[1]),
                        TEAM_COL[p.team])
                    self.ev("capture")

    def flag_home(self, f):
        if f.carrier is not None:
            f.carrier.carrying = None
        f.state, f.carrier = "home", None
        f.x, f.y = f.home

    def effects(self):
        for b in self.beams:
            b[5] -= DT
        self.beams = [b for b in self.beams if b[5] > 0]
        keep = []
        for q in self.parts:
            q[0] += q[3] * DT
            q[1] += q[4] * DT
            q[2] += q[5] * DT
            q[5] -= 6 * DT
            q[6] -= DT
            if q[2] < 0:
                q[2], q[5] = 0.0, -q[5] * 0.3
            if q[6] > 0 and not self.arena.wall(q[0], q[1]):
                keep.append(q)
        self.parts = keep[-300:]

    # -- navigation for the bots -----------------------------------------------------------------
    def field(self, cx, cy):
        """Steps from every floor cell to (cx, cy): a breadth-first flood, cached."""
        key = (cx, cy)
        f = self.nav.get(key)
        if f is None:
            if len(self.nav) > 64:
                self.nav.clear()
            a = self.arena
            f = {(cx, cy): 0}
            q = deque([(cx, cy)])
            while q:
                x, y = q.popleft()
                d = f[(x, y)] + 1
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    n = (x + dx, y + dy)
                    if n not in f and not a.solid[n[1]][n[0]]:
                        f[n] = d
                        q.append(n)
            self.nav[key] = f
        return f


def ray_wall(arena, x, y, dx, dy, maxd=64.0):
    """Distance along (dx, dy) (a unit vector) to the first wall: (distance, side, cell x, cell y)."""
    mx, my = int(x), int(y)
    ddx = abs(1 / dx) if dx else 1e30
    ddy = abs(1 / dy) if dy else 1e30
    if dx < 0:
        sx, sdx = -1, (x - mx) * ddx
    else:
        sx, sdx = 1, (mx + 1 - x) * ddx
    if dy < 0:
        sy, sdy = -1, (y - my) * ddy
    else:
        sy, sdy = 1, (my + 1 - y) * ddy
    solid = arena.solid
    w, h = arena.w, arena.h
    while True:
        if sdx < sdy:
            d, sdx, mx, side = sdx, sdx + ddx, mx + sx, 0
        else:
            d, sdy, my, side = sdy, sdy + ddy, my + sy, 1
        if d > maxd:
            return maxd, side, mx, my
        if not (0 <= mx < w and 0 <= my < h) or solid[my][mx]:
            return d, side, mx, my


# =============================================================================================
# Bots
# =============================================================================================
class Brain:
    def __init__(self, skill, seed):
        self.k = SKILL[skill]
        self.rnd = random.Random(seed * 7919 + 13)
        self.role = "attack"
        self.reset()

    def reset(self):
        self.enemy = None
        self.seen = 0.0
        self.scan = 0.0
        self.err = 0.0
        self.goal = None
        self.wander = 0.0
        self.stuck = 0.0
        self.last = None
        self.side = 1 if self.rnd.random() < 0.5 else -1
        self.side_t = 0.0
        self.quiet = 0.0          # a defender with nothing to do for a while goes on the attack
        self.raid = 0.0

    def think(self, g, p):
        k = self.k
        a = g.arena
        # targets: carry home, fetch our flag back, chase their carrier, attack or guard
        own, theirs = g.flags[p.team], g.flags[1 - p.team]
        if p.carrying is not None:
            goal = a.bases[p.team]
        elif own.state == "dropped":
            goal = (own.x, own.y)
        elif own.state == "carried" and (self.role == "defend" or theirs.state == "home"):
            goal = (own.x, own.y)
        elif self.role == "attack" or self.raid > 0:
            goal = (theirs.x, theirs.y)           # their flag: at their base, where it fell, or with our carrier
            self.raid -= DT
        else:
            self.wander -= DT
            if self.goal is None or self.wander <= 0:
                bx, by = a.bases[p.team]
                near = [c for c in a.cells if abs(c[0] + 0.5 - bx) + abs(c[1] + 0.5 - by) < 6]
                c = self.rnd.choice(near) if near else (int(bx), int(by))
                self.goal = (c[0] + 0.5, c[1] + 0.5)
                self.wander = self.rnd.uniform(2.0, 5.0)
            goal = self.goal
        # where to step: down the flood field, as far ahead as is in plain sight
        f = g.field(int(goal[0]), int(goal[1]))
        cx, cy = int(p.x), int(p.y)
        tx, ty = goal
        if f.get((cx, cy), 0) > 0:
            cur = (cx, cy)
            pts = []
            for _ in range(4):
                d = f.get(cur, 0)
                if d == 0:
                    break
                nxt = min(((cur[0] + dx, cur[1] + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))),
                          key=lambda n: f.get(n, 1 << 20))
                if f.get(nxt, 1 << 20) >= d:
                    break
                cur = nxt
                pts.append((cur[0] + 0.5, cur[1] + 0.5))
            tx, ty = pts[0] if pts else goal
            for q in pts[1:]:
                if g.los(p.x, p.y, q[0], q[1]) and g.los(p.x + 0.2, p.y + 0.2, q[0], q[1]) and \
                        g.los(p.x - 0.2, p.y - 0.2, q[0], q[1]):
                    tx, ty = q
        move_a = math.atan2(ty - p.y, tx - p.x)
        dist_goal = math.hypot(goal[0] - p.x, goal[1] - p.y)
        # enemies in sight
        self.scan -= DT
        if self.scan <= 0:
            self.scan = 0.12
            best, bd = None, 18.0
            for q in g.players:
                if q.alive and q.team != p.team:
                    d = math.hypot(q.x - p.x, q.y - p.y)
                    if d < bd and g.los(p.x, p.y, q.x, q.y):
                        best, bd = q, d
            if best is not self.enemy:
                self.enemy, self.seen = best, 0.0
                self.err = self.rnd.gauss(0, k["err"] * 2.5)
        e = self.enemy if self.enemy is not None and self.enemy.alive else None
        if self.role == "defend":
            self.quiet = 0.0 if e is not None else self.quiet + DT
            if self.quiet > 7.0 and own.state == "home":
                self.quiet, self.raid = 0.0, self.rnd.uniform(14.0, 24.0)
        inp = Inp()
        if e is not None:
            self.seen += DT
            d = math.hypot(e.x - p.x, e.y - p.y)
            self.err *= 0.985
            lead = (e.inp.strafe * 0.05 + e.inp.fwd * 0.03) if e.inp else 0
            face = math.atan2(e.y - p.y, e.x - p.x) + self.err + lead * 0.3
            # pick a weapon for the distance
            choice = 0
            if p.has[2] and p.ammo[2] > 0 and d > 7:
                choice = 2
            elif p.has[1] and p.ammo[1] > 0 and d < 5:
                choice = 1
            elif p.has[3] and p.ammo[3] > 0 and 3 < d < 12:
                choice = 3
            inp.weapon = choice
            diff = (face - p.ang + math.pi) % TAU - math.pi
            inp.fire = self.seen > k["react"] and abs(diff) < k["cone"] + 0.25 / max(1.0, d) and \
                p.weapon == choice
            if p.carrying is None and self.role == "attack" and d < 9 and theirs.state != "carried":
                pass
            self.side_t -= DT
            if self.side_t <= 0:
                self.side, self.side_t = -self.side, self.rnd.uniform(0.6, 1.6)
        else:
            face = move_a
            diff = (face - p.ang + math.pi) % TAU - math.pi
        inp.turn = clamp(diff * 5, -1, 1) * k["turn"] / P_TURN
        # walk towards the next point, whichever way we face
        rel = move_a - p.ang
        go = 1.0 if dist_goal > 0.3 else 0.0
        inp.fwd = math.cos(rel) * go
        inp.strafe = math.sin(rel) * go
        if e is not None:
            inp.strafe = clamp(inp.strafe + self.side * 0.6, -1, 1)
        # stuck against something: a random sidestep
        if self.last is not None and math.hypot(p.x - self.last[0], p.y - self.last[1]) < 0.002 and go:
            self.stuck += DT
        else:
            self.stuck = max(0.0, self.stuck - DT)
        self.last = (p.x, p.y)
        if self.stuck > 0.4:
            inp.strafe = self.side
            inp.fwd = -0.5
            if self.stuck > 1.0:
                self.stuck, self.side = 0.0, -self.side
        return inp


def assign_roles(g):
    """Per team: the first bot attacks; with a human on the team the bots lean to defending."""
    for t in (0, 1):
        bots = [p for p in g.team_of(t) if p.brain]
        humans = any(p.ctl != "bot" for p in g.team_of(t))
        for i, b in enumerate(bots):
            b.brain.role = ("defend" if i % 2 == 0 else "attack") if humans else ("attack" if i % 2 == 0 else "defend")


# =============================================================================================
# Pictures: textures made at start, a raycaster per player view
# =============================================================================================
TEX = 64                    # wall textures, pixels each way
TF = 32                     # floor and ceiling textures
LV = 10                     # fog levels
FOG = (8, 10, 18)
FOG_DIST = 20.0
_TEX = {}


def _fog(c, lvl, glow=False):
    k = (lvl / (LV - 1)) ** 1.15 * 0.9
    return mix(c, FOG, k * (0.35 if glow else 1.0))


def wall_texture(kind):
    """64x64 pixels and a glow mask for one wall kind."""
    rnd = random.Random("wall/" + kind)
    base = {"hull": (82, 90, 106), "panel": (58, 64, 82), "glass": (26, 50, 84), "redwall": (112, 64, 66),
            "bluewall": (60, 76, 124), "rock": (54, 50, 56)}[kind]
    img = [[base] * TEX for _ in range(TEX)]
    glow = [[False] * TEX for _ in range(TEX)]
    for y in range(TEX):
        for x in range(TEX):
            c = base
            px, py = x % 32, y % 32
            if kind == "rock":
                n = rnd.uniform(-0.12, 0.12) + 0.08 * math.sin(x * 0.4 + y * 0.23) * math.sin(y * 0.31)
                c = shade(base, 1 + n)
                if (x * 7 + y * 13) % 29 == 0:
                    c = shade(base, 0.6)
            else:
                if px < 2 or py < 2:
                    c = shade(base, 0.5)
                elif px == 2 or py == 2:
                    c = shade(base, 1.3)
                elif px == 31 or py == 31:
                    c = shade(base, 0.78)
                else:
                    c = shade(base, 1 + rnd.uniform(-0.04, 0.04) - 0.05 * (py > 20))
                if (px, py) in ((5, 5), (6, 5), (26, 5), (27, 5), (5, 26), (6, 26), (26, 26), (27, 26)):
                    c = (160, 168, 184)
                elif (px, py) in ((5, 6), (6, 6), (26, 6), (27, 6), (5, 27), (6, 27), (26, 27), (27, 27)):
                    c = shade(base, 0.55)
            if kind == "panel":
                if 27 <= y <= 36:
                    k = 1 - abs(y - 31.5) / 5
                    c = mix(c, (130, 236, 255), k * 0.95)
                    glow[y][x] = k > 0.35
                    if x % 16 in (0, 15):
                        c, glow[y][x] = shade(base, 0.5), False
                if 44 <= y <= 58 and 6 <= px <= 25 and y % 3 == 0:
                    c = shade(base, 0.45)
            elif kind == "glass":
                if 4 <= x < 60 and 4 <= y < 60:
                    sheen = ((x + y) % 44) < 7 or ((x + y) % 44) in (11, 12)
                    c = mix((20, 44, 80), (60, 130, 190), y / 64 * 0.5)
                    if sheen:
                        c = mix(c, (150, 220, 255), 0.45)
                    if rnd.random() < 0.006:
                        c = (200, 240, 255)
                    glow[y][x] = True
                else:
                    c = (90, 100, 118) if (x in (4, 59) or y in (4, 59)) else (70, 78, 94)
            elif kind in ("redwall", "bluewall"):
                tc = TEAM_COL[0 if kind == "redwall" else 1]
                if 40 <= y <= 50:
                    c = tc if ((x + (y - 40)) // 6) % 2 == 0 else shade(tc, 0.35)
                    glow[y][x] = ((x + (y - 40)) // 6) % 2 == 0
                elif 12 <= y <= 14:
                    c = mix(tc, (255, 255, 255), 0.25)
                    glow[y][x] = True
            img[y][x] = c
    return img, glow


def wall_tables():
    """tex[kind][side][lvl] = 64 columns of 64 colours (side 1: the darker face)."""
    if "walls" not in _TEX:
        out = {}
        for kind in ("hull", "panel", "glass", "redwall", "bluewall", "rock"):
            img, glow = wall_texture(kind)
            sides = []
            for side in (0, 1):
                k = 1.0 if side == 0 else 0.76
                lv = []
                for l in range(LV):
                    lv.append([[_fog(shade(img[y][x], k) if not glow[y][x] else img[y][x], l, glow[y][x])
                                for y in range(TEX)] for x in range(TEX)])
                sides.append(lv)
            out[kind] = sides
        _TEX["walls"] = out
    return _TEX["walls"]


def surface_texture(kind):
    """32x32 floor (kinds 0-7) or ceiling (kinds 10-13) pixels."""
    rnd = random.Random("surf/%d" % kind)
    img = [[(0, 0, 0)] * TF for _ in range(TF)]
    for y in range(TF):
        for x in range(TF):
            if kind < 10:
                base = (50, 54, 64) if kind in (0, 6, 7) else (44, 48, 58)
                if kind in (2, 3):
                    base = mix(base, TEAM_DARK[kind - 2], 0.45)
                c = shade(base, 1 + rnd.uniform(-0.05, 0.05))
                if x == 0 or y == 0:
                    c = shade(base, 0.55)
                elif x == 1 or y == 1:
                    c = shade(base, 1.25)
                if (x, y) in ((5, 5), (26, 5), (5, 26), (26, 26)):
                    c = (120, 126, 140)
                if 12 <= x <= 19 and y % 4 == 2 and 8 <= y <= 24 and kind in (0, 1):
                    c = shade(base, 0.7)
                d = math.hypot(x - 15.5, y - 15.5)
                if kind in (4, 5):
                    tc = TEAM_COL[kind - 4]
                    if 9 <= d <= 13:
                        c = mix(tc, (255, 255, 255), 0.2 if 10.5 <= d <= 11.5 else 0.0)
                    elif d < 9:
                        c = mix((30, 32, 40), tc, 0.25)
                    elif d > 13.5 and ((x + y) // 4) % 2 == 0:
                        c = mix(c, (230, 200, 60), 0.6)
                elif kind in (6, 7):
                    tc = TEAM_COL[kind - 6]
                    if 6 <= d <= 8:
                        c = mix(c, tc, 0.7)
            else:
                base = (28, 30, 40)
                c = shade(base, 1 + rnd.uniform(-0.05, 0.05))
                if x % 16 == 0 or y % 16 == 0:
                    c = shade(base, 0.6)
                if kind >= 11 and 6 <= x <= 25 and 6 <= y <= 25:
                    lit = (215, 230, 245) if kind == 11 else TEAM_COL[kind - 12]
                    c = lit if (8 <= x <= 23 and 8 <= y <= 23) else (90, 96, 110)
            img[y][x] = c
    return img


def surface_tables():
    """flat lists per [kind][lvl] for the floor casting (ceiling kinds are 10 + id)."""
    if "surf" not in _TEX:
        out = {}
        for kind in list(range(8)) + [10, 11, 12, 13]:
            img = surface_texture(kind)
            glow = kind in (11, 12, 13)
            out[kind] = [[_fog(img[y][x], l, glow or (kind in (4, 5) and img[y][x][0] + img[y][x][2] > 250))
                          for y in range(TF) for x in range(TF)] for l in range(LV)]
        _TEX["surf"] = out
    return _TEX["surf"]


# --- sprites: letters for colours; t / T the team colour, light and dark -------------------------
FIGURE = [
    "......kkkk......",
    ".....kTttTk.....",
    "....kTttttTk....",
    "....kvvvvvvk....",
    "....kvVVvvvk....",
    "....kTttttTk....",
    ".....kTTTTk.....",
    "...kkssttsskk...",
    "..kltttttttttk..",
    ".kltTttssttTtlk.",
    ".ktTTttssttTTtk.",
    ".ktTkttssttkTtk.",
    ".kssk.tttt.kggk.",
    ".kssk.kTTk.kgGk.",
    "..kk.kTttTk.kk..",
    ".....kTttTk.....",
    "....kssk.kssk...",
    "....ktTk.kTtk...",
    "....ktTk.kTtk...",
    "....ktTk.kTtk...",
    "....kssk.kssk...",
    "...kkkkk.kkkkk..",
]
FIGURE_STEP = FIGURE[:16] + [
    "....kssk..kssk..",
    "....ktTk...kTtk.",
    "...ktTk....kTtk.",
    "...ktTk.....kTtk",
    "...kssk.....kssk",
    "..kkkkk....kkkkk",
]
# the same figure with twice the pixels, for big windows (a small font): real detail instead of blocks
FIG_HI = [
    "............kkkkkkkk............",
    "..........kkTTttttTTkk..........",
    ".........kTTttwwtttttTk.........",
    "........kTTtwwttttttttTk........",
    "........kTtttttttttttttk........",
    "........kvvvvvvvvvvvvvvk........",
    "........kvVVVvvvvvvvvvvk........",
    "........kvvVVVvvvvvvvvvk........",
    "........kvvvvvvvvvvvvvvk........",
    "........kTTttttttttttTTk........",
    ".........kTTttttttttTTk.........",
    "..........kTTTsggsTTTk..........",
    "...........kkTTTTTTkk...........",
    "......kkkkksssTttTssskkkkk......",
    ".....klllttttttTTttttttlllk.....",
    "....klltttttttTttTttttttttlk....",
    "...klttTTtttttTllTtttttTTttlk...",
    "...ktttTTTttttTllTttttTTTtttk...",
    "..kttTTTTkttttTttTttttkTTTTttk..",
    "..ktTTTTkkttttTttTttttkkTTTTtk..",
    "..kssssk.ksssssggsssssk.kssssk..",
    "..ksSSsk.kttttTTTTttttk.kgggGk..",
    "..kssssk..kttTTTTTTttk..kgvvGk..",
    "..ktTTtk..ktTTTTTTTTtk..kgggGkk.",
    "...kttk..kkTTTttttTTTkk.kGGGgGk.",
    "...kssk..kTTttkkkkttTTk..kGGk...",
    "....kk..kTTttk....kttTTk..kk....",
    "........kTTtk......ktTTk........",
    "........kssssk....kssssk........",
    "........kSssSk....kSssSk........",
    "........kttTTk....kTTttk........",
    "........ktlTTk....kTTltk........",
    "........ktlTTk....kTTltk........",
    "........kttTTk....kTTttk........",
    "........kttTTk....kTTttk........",
    "........kttTTk....kTTttk........",
    "........kssssk....kssssk........",
    ".......kssSSssk..kssSSssk.......",
    ".......kgggggGk..kGgggggk.......",
    "......kggGGGGGk..kGGGGGggk......",
    "......kkkkkkkkk..kkkkkkkkk......",
]
FIG_HI_STEP = FIG_HI[:26] + [
    "....kk..kTTttk....kttTTk..kk....",
    "........kTTtk.......ktTTk.......",
    "........kssssk.......kssssk.....",
    "........kSssSk.......kSssSk.....",
    ".......kttTTk.........kTTttk....",
    ".......ktlTTk.........kTTltk....",
    "......ktlTTk...........kTTltk...",
    "......kttTTk...........kTTttk...",
    "......kttTTk...........kTTttk...",
    ".....kttTTk.............kTTttk..",
    ".....kssssk.............kssssk..",
    "....kssSSssk...........kssSSssk.",
    "....kgggggGk...........kGgggggk.",
    "...kggGGGGGk...........kGGGGGggk",
    "...kkkkkkkkk...........kkkkkkkkk",
]

FLAG_ART = [
    "kk..............",
    "pkffffffffffk...",
    "pkfFffffffffFk..",
    "pkffffhhffffffk.",
    "pkfffhhhhfffffk.",
    "pkffffhhffffffk.",
    "pkfFfffffffffFk.",
    "pkffffffffffk...",
] + ["pk.............."] * 11 + ["kk.............."]
FLAG_WAVE = FLAG_ART[:1] + [
    "pkfffffffffffk..",
    "pkfFfffffffffFk.",
    "pkfffffhhfffffk.",
    "pkffffhhhhffffk.",
    "pkfffffhhfffffk.",
    "pkfFffffffffFk..",
    "pkffffffffffk...",
] + FLAG_ART[8:]
ITEM_ART = {
    "health": ["..kkkk..", ".kwwwwk.", "kwwggwwk", "kwggggwk", "kwggggwk", "kwwggwwk", ".kwwwwk.", "..kkkk.."],
    "armor": ["kkkkkkkk", "kcCccCck", "kcccccck", "kcCccCck", ".kcccck.", ".kcCCck.", "..kcck..", "...kk..."],
    "scatter": ["........", "kkkkkkk.", "koooooook", "kxxxxoook", "....kook.", "....kkk..", "........", "........"],
    "lance": ["........", "kkkkkkkkk", "kmmmmmmvk", "kxxxxmmmk", "....kmmk.", "....kkkk.", "........", "........"],
    "plasma": ["........", ".kkkkkk..", "kgggggGk.", "kGeeegggk", "kgggggGk.", ".kkkkkk..", "........", "........"],
}
ITEM_ART = {k: [r.ljust(9, ".") for r in v] for k, v in ITEM_ART.items()}
SPR_COL = {"k": (16, 16, 24), "v": (110, 220, 255), "V": (230, 250, 255), "s": (74, 78, 92), "g": (120, 126, 140),
           "G": (70, 74, 86), "p": (200, 200, 210), "h": (255, 255, 255), "w": (236, 240, 246), "c": (110, 220, 255),
           "C": (40, 120, 170), "o": (255, 160, 60), "x": (90, 92, 104), "m": (190, 110, 255), "e": (200, 255, 190)}
_SPR = {}


def sprite_grid(key, art, team, h, lvl, flash=False, hi=None):
    """The art as RGB rows h pixels tall (smoothed up from the letters, fogged by distance), cached. From 36
    pixels up a hi version (twice the pixels) is used: a close or finely drawn figure shows real detail."""
    hb = h if h <= 48 else (h // 4) * 4
    aspect = len(art[0]) / len(art)
    if hi is not None and hb >= 36:
        art = hi
    ck = (key, team, hb, lvl, flash)
    g = _SPR.get(ck)
    if g is not None:
        return g
    if len(_SPR) > 3000:
        _SPR.clear()
    tc = TEAM_COL[team] if team is not None else (200, 200, 200)
    col = dict(SPR_COL)
    col.update(t=tc, T=shade(tc, 0.62), l=mix(tc, (255, 255, 255), 0.55), f=tc, F=shade(tc, 0.65))
    cells = [[col.get(ch) if ch != "." else None for ch in row] for row in art]
    w = max(1, int(round(hb * aspect)))
    g = scale_art(cells, w, hb)
    glow_keys = ("orb",)
    g = [[None if c is None else _fog(mix(c, (255, 255, 255), 0.6) if flash else c, lvl, key in glow_keys)
          for c in row] for row in g]
    _SPR[ck] = g
    return g


GUN_ART = [            # seen from behind, in the right hand; 'a' takes the weapon's colour
    ".......kk.......",
    "......kaak......",
    "......kggk......",
    ".....kgGGgk.....",
    ".....kgaagk.....",
    "....kggGGggk....",
    "....kgaaaagk....",
    "...kggggggggk...",
    "...kgGGGGGGgk...",
    "..kgggaaaagggk..",
    "..kgGGGGGGGGgk..",
    ".kggggggggggggk.",
    ".kgGGGkkkkGGGgk.",
    "kggGGk....kGGggk",
]


def gun_grid(key, w):
    ck = ("gun", key, w)
    g = _SPR.get(ck)
    if g is None:
        col = dict(SPR_COL)
        col["a"] = WEAPONS[WKEY[key]]["col"]
        cells = [[col.get(ch) if ch != "." else None for ch in row] for row in GUN_ART]
        h = max(4, int(round(w * len(GUN_ART) / len(GUN_ART[0]))))
        g = _SPR[ck] = scale_art(cells, w, h)
    return g


class View:
    """One player's picture of the arena."""

    def __init__(self, g, p):
        self.g, self.p = g, p


def render_view(g, p, W, H, t):
    """The first-person picture for player p: W x H pixels as a list of rows of RGB tuples."""
    walls = wall_tables()
    surf = surface_tables()
    a = g.arena
    px, py = p.x, p.y
    dx, dy = math.cos(p.ang), math.sin(p.ang)
    plx, ply = -dy * FOV_PLANE, dx * FOV_PLANE
    f = W / 2 / FOV_PLANE
    bob = math.sin(p.bob) * H * 0.008 if p.moving and p.alive else 0.0
    mid = H / 2 + bob
    # rows below / above the horizon: distance and fog level
    fl_rows = []
    for y in range(H):
        if y + 0.5 > mid:
            d = f * 0.5 / (y + 0.5 - mid)
            fl_rows.append((d, min(LV - 1, int(d * LV / FOG_DIST))))
        else:
            d = f * 0.5 / max(0.5, mid - y - 0.5)
            fl_rows.append((d, min(LV - 1, int(d * LV / FOG_DIST))))
    fid, cid, kind = a.floor_id, a.ceil_id, a.kind
    mw, mh = a.w, a.h
    cols, zbuf = [], [0.0] * W
    for c in range(W):
        cam = 2 * (c + 0.5) / W - 1
        rdx, rdy = dx + plx * cam, dy + ply * cam
        # DDA through the grid
        mx, my = int(px), int(py)
        ddx = abs(1 / rdx) if rdx else 1e30
        ddy = abs(1 / rdy) if rdy else 1e30
        if rdx < 0:
            sx, sdx = -1, (px - mx) * ddx
        else:
            sx, sdx = 1, (mx + 1 - px) * ddx
        if rdy < 0:
            sy, sdy = -1, (py - my) * ddy
        else:
            sy, sdy = 1, (my + 1 - py) * ddy
        solid = a.solid
        while True:
            if sdx < sdy:
                sdx += ddx
                mx += sx
                side = 0
            else:
                sdy += ddy
                my += sy
                side = 1
            if not (0 <= mx < mw and 0 <= my < mh) or solid[my][mx]:
                break
        pd = (sdx - ddx) if side == 0 else (sdy - ddy)
        pd = max(pd, 0.02)
        zbuf[c] = pd
        if side == 0:
            u = py + pd * rdy
            u -= math.floor(u)
            if rdx > 0:
                u = 1 - u
        else:
            u = px + pd * rdx
            u -= math.floor(u)
            if rdy < 0:
                u = 1 - u
        tx = min(TEX - 1, int(u * TEX))
        hgt = f / pd
        top = mid - hgt / 2
        y0, y1 = max(0, int(top + 0.5)), min(H, int(mid + hgt / 2 + 0.5))
        k = kind[my][mx] if (0 <= mx < mw and 0 <= my < mh) else "rock"
        tcol = walls[k][side][min(LV - 1, int(pd * LV / FOG_DIST))][tx]
        step = TEX / hgt
        ty0 = (y0 + 0.5 - top) * step
        wall = [tcol[min(TEX - 1, int(ty0 + i * step))] for i in range(y1 - y0)]
        # floor and ceiling: where each pixel's ray meets them
        fl = []
        for d, lv in fl_rows[y1:]:
            wx, wy = px + rdx * d, py + rdy * d
            xi, yi = int(wx) % mw, int(wy) % mh
            fl.append(surf[fid[yi][xi]][lv][(int(wy * TF) % TF) * TF + int(wx * TF) % TF])
        ce = []
        for d, lv in fl_rows[:y0]:
            wx, wy = px + rdx * d, py + rdy * d
            xi, yi = int(wx) % mw, int(wy) % mh
            ce.append(surf[10 + cid[yi][xi]][lv][(int(wy * TF) % TF) * TF + int(wx * TF) % TF])
        cols.append(ce + wall + fl)
    buf = [list(r) for r in zip(*cols)]
    inv = 1.0 / (plx * dy - dx * ply)

    def project(wx, wy):
        rx, ry = wx - px, wy - py
        return inv * (dy * rx - dx * ry), inv * (-ply * rx + plx * ry)

    # sprites: bodies, flags, pickups, plasma orbs - far to near, behind walls cut by the z-buffer
    objs = []
    for q in g.players:
        if q is p or not q.alive:
            continue
        step_ = int(q.bob * 0.5) % 2 if q.moving else 0
        objs.append((q.x, q.y, ("fig", step_), FIGURE_STEP if step_ else FIGURE, q.team, 0.92, 0.0, q.hurt > 0.2,
                     FIG_HI_STEP if step_ else FIG_HI))
        if q.carrying is not None:
            objs.append((q.x + math.cos(q.ang + 2.6) * 0.18, q.y + math.sin(q.ang + 2.6) * 0.18, "flag", FLAG_WAVE,
                         q.carrying, 0.7, 0.5, False, None))
    for fl_ in g.flags:
        if fl_.state != "carried":
            wave = int(t * 4 + fl_.team) % 2
            objs.append((fl_.x, fl_.y, ("flag", wave), FLAG_WAVE if wave else FLAG_ART, fl_.team, 1.0, 0.0, False,
                         None))
    for it in g.items:
        if it["up"]:
            objs.append((it["x"], it["y"], ("item", it["kind"]), ITEM_ART[it["kind"]], None, 0.3,
                         0.12 + 0.05 * math.sin(t * 3 + it["x"]), False, None))
    for fl_ in g.flags:                 # a column of light over every flag that is not carried: seen from afar
        if fl_.state == "carried":
            continue
        tX, tY = project(fl_.x, fl_.y)
        if tY <= 0.3:
            continue
        cx = W / 2 + tX / tY * f
        half = max(1.0, f * 0.07 / tY)
        bottom = int(mid + f * 0.5 / tY)
        col = mix(TEAM_COL[fl_.team], (255, 255, 255), 0.3)
        for cc in range(max(0, int(cx - half)), min(W, int(cx + half) + 1)):
            if zbuf[cc] <= tY:
                continue
            k = 0.42 * (1 - abs(cc - cx) / (half + 1))
            for rr in range(0, min(H, bottom)):
                buf[rr][cc] = mix(buf[rr][cc], col, k * (0.35 + 0.65 * rr / max(1, bottom)))
    proj = []
    for o in objs:
        tX, tY = project(o[0], o[1])
        if tY > 0.15:
            proj.append((tY, tX, o))
    proj.sort(key=lambda e: -e[0])
    for tY, tX, (ox, oy, key, art, team, size, lift, flash, hi) in proj:
        hp_ = int(f * size / tY)
        if hp_ < 2:
            continue
        grid = sprite_grid(key, art, team, min(hp_, 400), min(LV - 1, int(tY * LV / FOG_DIST)), flash, hi)
        gh, gw = len(grid), len(grid[0])
        sx_ = W / 2 * (1 + tX / tY * (1 / FOV_PLANE)) if False else W / 2 + tX / tY * f
        bottom = mid + f * (0.5 - lift) / tY
        left, top = int(sx_ - gw / 2), int(bottom - gh)
        c0, c1 = max(0, left), min(W, left + gw)
        r0, r1 = max(0, top), min(H, top + gh)
        for cc in range(c0, c1):
            if zbuf[cc] <= tY:
                continue
            gx = cc - left
            for rr in range(r0, r1):
                v = grid[rr - top][gx]
                if v is not None:
                    buf[rr][cc] = v
    # plasma orbs, beams and sparks as glowing points
    for o in g.orbs:
        tX, tY = project(o["x"], o["y"])
        if tY > 0.15:
            cx, cy = int(W / 2 + tX / tY * f), int(mid + f * 0.05 / tY)
            r = max(1, int(f * 0.12 / tY))
            if 0 <= cx < W and zbuf[cx] > tY:
                for yy in range(cy - r, cy + r + 1):
                    for xx in range(cx - r, cx + r + 1):
                        if 0 <= yy < H and 0 <= xx < W and (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r:
                            k = ((xx - cx) ** 2 + (yy - cy) ** 2) / max(1, r * r)
                            buf[yy][xx] = mix((240, 255, 230), WEAPONS[3]["col"], k)
    for b in g.beams:
        x0, y0, x1, y1, col, life, kind_ = b
        n = int(math.hypot(x1 - x0, y1 - y0) / 0.06) + 1
        fade = min(1.0, life / (0.45 if kind_ == "beam" else 0.06))
        for i in range(n):
            s = i / max(1, n - 1)
            tX, tY = project(x0 + (x1 - x0) * s, y0 + (y1 - y0) * s)
            if tY <= 0.12:
                continue
            cx = int(W / 2 + tX / tY * f)
            cy = int(mid + f * 0.06 / tY)
            if 0 <= cx < W and 0 <= cy < H and zbuf[cx] > tY:
                buf[cy][cx] = mix(buf[cy][cx], col, 0.85 * fade)
                if kind_ == "beam" and cy + 1 < H:
                    buf[cy + 1][cx] = mix(buf[cy + 1][cx], col, 0.5 * fade)
    for q in g.parts:
        tX, tY = project(q[0], q[1])
        if tY <= 0.12:
            continue
        cx, cy = int(W / 2 + tX / tY * f), int(mid + f * (0.5 - q[2]) / tY)
        if 0 <= cx < W and 0 <= cy < H and zbuf[cx] > tY:
            buf[cy][cx] = q[7]
            if tY < 2.5 and cx + 1 < W:
                buf[cy][cx + 1] = q[7]
    if p.alive:
        draw_gun(buf, W, H, p, t)
        crosshair(buf, W, H, mid, g, p)
    if p.hurt > 0:
        k = p.hurt / 0.3 * 0.5
        edge = max(2, W // 24)
        for y in range(H):
            row = buf[y]
            for x in list(range(edge)) + list(range(W - edge, W)):
                row[x] = mix(row[x], (200, 20, 20), k)
    if not p.alive:
        for y in range(H):
            buf[y] = [mix(c, (60, 10, 10), 0.45) for c in buf[y]]
    return buf


def draw_gun(buf, W, H, p, t):
    w = WEAPONS[p.weapon]
    gw = max(8, min(int(W * 0.2), int(H * 0.36)))
    grid = gun_grid(w["key"], gw)
    gh = len(grid)
    bx = int(math.sin(p.bob) * W * 0.012) if p.moving else 0
    by = int(abs(math.cos(p.bob)) * H * 0.02) if p.moving else 0
    rec = int(H * 0.03) if p.muzzle > 0 else 0
    x0 = int(W * 0.58 - gw / 2) + bx
    y0 = H - gh + by + rec + 2
    for j, row in enumerate(grid):
        y = y0 + j
        if not 0 <= y < H:
            continue
        line = buf[y]
        for i, c in enumerate(row):
            if c is not None and 0 <= x0 + i < W:
                line[x0 + i] = c
    if p.muzzle > 0:
        mx, my = x0 + gw // 2, y0 - 1
        r = max(1, gw // 10)
        for yy in range(my - r, my + r + 1):
            for xx in range(mx - r, mx + r + 1):
                if 0 <= yy < H and 0 <= xx < W and (xx - mx) ** 2 + (yy - my) ** 2 <= r * r:
                    buf[yy][xx] = mix((255, 255, 230), w["col"], 0.4)


def crosshair(buf, W, H, mid, g, p):
    cx, cy = W // 2, int(mid)
    col = (255, 90, 80) if p.hitmark > 0 else (235, 240, 250)
    for dx_, dy_ in ((0, 0), (-2, 0), (2, 0), (0, -2), (0, 2), (-3, 0), (3, 0)):
        x, y = cx + dx_, cy + dy_
        if 0 <= x < W and 0 <= y < H and (dx_, dy_) != (0, 0):
            buf[y][x] = mix(buf[y][x], col, 0.85)


def minimap(cv, g, p, x0, y0, k):
    """A small top-down map: walls, both bases, the flags, your team; enemies only while they carry a flag."""
    a = g.arena
    for y in range(a.h):
        for x in range(a.w):
            ch = a.grid[y][x]
            if a.solid[y][x]:
                if ch == " ":
                    continue
                c = (96, 104, 124) if ch != "%" else (70, 140, 190)
            else:
                c = (24, 26, 36)
            cv.rect(x0 + x * k, y0 + y * k, k, k, c)
    for t in (0, 1):
        bx, by = a.bases[t]
        cv.rect(x0 + int(bx) * k, y0 + int(by) * k, k, k, shade(TEAM_COL[t], 0.6))
    for f in g.flags:
        if f.state != "carried" or f.carrier.team == p.team or True:
            cv.rect(x0 + int(f.x * k) - (k > 1), y0 + int(f.y * k) - (k > 1), max(1, k), max(1, k),
                    mix(TEAM_COL[f.team], (255, 255, 255), 0.4))
    for q in g.players:
        if not q.alive:
            continue
        if q.team != p.team and q.carrying is None:
            continue
        c = (255, 255, 255) if q is p else TEAM_COL[q.team]
        cv.set(x0 + int(q.x * k), y0 + int(q.y * k), c)
        if q is p and k >= 2:
            cv.set(x0 + int((q.x + math.cos(q.ang) * 0.9) * k), y0 + int((q.y + math.sin(q.ang) * 0.9) * k), c)


def render(g, p, cols, rows, t=None, budget=None, hud=True):
    """The whole screen for player p: the view, the HUD, the messages."""
    if cols < 20 or rows < 8:
        raise ValueError("too small")
    t = g.t if t is None else t
    hud_rows = 2 if hud else 0
    W, H = cols, (rows - hud_rows) * 2
    rs = 1.0
    if budget and W * H > budget:
        rs = math.sqrt(budget / (W * H))
    w2, h2 = max(16, int(W * rs)), max(8, int(H * rs))
    buf = render_view(g, p, w2, h2, t)
    if (w2, h2) != (W, H):
        xm = [min(w2 - 1, int((x + 0.5) * w2 / W)) for x in range(W)]
        buf = [[buf[min(h2 - 1, int((y + 0.5) * h2 / H))][i] for i in xm] for y in range(H)]
    cv = Canvas(cols, rows, (6, 6, 12))
    for y in range(H):
        cv.px[y] = buf[y]
    if not hud:
        return cv
    k = max(1, int(round(min(cols * 0.25 / g.arena.w, H * 0.35 / g.arena.h))))
    if g.arena.w * k <= cols * 0.4 and g.arena.h * k <= H * 0.55:
        minimap(cv, g, p, cols - g.arena.w * k - 1, 1, k)
    draw_hud(cv, g, p, rows - 2)
    return cv


def draw_hud(cv, g, p, r):
    cols = cv.cols
    bg, fg, dim = (14, 14, 26), (230, 232, 240), (130, 134, 156)
    cv.put(0, r, " " * cols, fg, bg)
    cv.put(0, r + 1, " " * cols, fg, bg)
    hp_c = (120, 230, 120) if p.hp > 50 else (240, 200, 80) if p.hp > 25 else (255, 80, 70)
    x = 1
    for s, c in (("HP %3d" % max(0, p.hp), hp_c), ("  AR %3d" % p.armor, (110, 200, 255)),
                 ("  %s %d" % (WEAPONS[p.weapon]["name"], p.ammo[p.weapon]), WEAPONS[p.weapon]["col"])):
        cv.put(x, r, s, c, bg)
        x += len(s)
    owned = "".join(str(j + 1) if p.has[j] else "." for j in range(4))
    cv.put(x + 2, r, "[%s]" % owned, dim, bg)
    m, s = divmod(max(0, int(g.time_limit)), 60)
    score = " %s %d : %d %s " % (TEAM_NAME[0], g.score[0], g.score[1], TEAM_NAME[1])
    sx = cols - len(score) - 8
    if sx > x + 10:
        cv.put(sx, r, " %s %d " % (TEAM_NAME[0], g.score[0]), (255, 255, 255), TEAM_DARK[0])
        cv.put(sx + len(TEAM_NAME[0]) + len(str(g.score[0])) + 3, r, " %d %s " % (g.score[1], TEAM_NAME[1]),
               (255, 255, 255), TEAM_DARK[1])
        cv.put(cols - 6, r, "%d:%02d" % (m, s), fg, bg)
    # the second line: both flags, or the newest message
    parts = []
    for f in g.flags:
        st = {"home": "home", "dropped": "dropped (%ds)" % max(0, int(f.timer)),
              "carried": "taken by %s" % (f.carrier.name if f.carrier else "?")}[f.state]
        parts.append(("%s flag: %s" % (TEAM_NAME[f.team], st), TEAM_COL[f.team]))
    x = 1
    for s, c in parts:
        cv.put(x, r + 1, s, c, bg)
        x += len(s) + 3
    if p.carrying is not None and int(g.t * 3) % 2 == 0:
        cv.put(max(x, cols - 34), r + 1, " YOU HAVE THE FLAG - GO HOME! ", (20, 20, 20), TEAM_COL[p.carrying])
    # messages, newest last, top left
    msgs = [m for m in g.feed if g.t - m[2] < 6.0][-3:]
    for i, (s, c, _) in enumerate(msgs):
        cv.put(1, i, " %s " % s[:max(10, cols - 2)], c, (10, 10, 18))
    # the big middle lines
    mid = (r - 1) // 2
    if g.phase == "warmup":
        cv.center(mid - 2, "  %s  " % max(1, int(math.ceil(g.phase_t))), (255, 230, 120), (20, 20, 36))
        cv.center(mid + 2, " You are %s - bring their flag home " % TEAM_NAME[p.team], TEAM_COL[p.team], (14, 14, 26))
    elif not p.alive and g.phase == "play":
        cv.center(mid + 3, " respawn in %d " % max(1, int(math.ceil(p.respawn))), (240, 200, 200), (40, 10, 10))
    if p.board or g.phase == "over":
        board(cv, g, p)


def board(cv, g, p):
    lines = []
    if g.phase == "over":
        lines.append("%s WINS" % TEAM_NAME[g.winner] if g.winner is not None else "DRAW")
        lines.append("")
    lines.append("%-12s %4s %4s %4s %4s" % ("", "caps", "frag", "died", "ret"))
    for t in (0, 1):
        lines.append("%s  %d" % (TEAM_NAME[t], g.score[t]))
        for q in sorted(g.team_of(t), key=lambda q: (-q.caps, -q.kills)):
            lines.append("%-12s %4d %4d %4d %4d" % ((q.name + (" *" if q is p else ""))[:12], q.caps, q.kills,
                                                   q.deaths, q.returns))
    if g.phase == "over" and g.over_t > 1.0:
        lines += ["", "Enter: again   Esc: menu"] if not g.demo else []
    overlay(cv, lines)


# =============================================================================================
# Controls
# =============================================================================================
class Controls:
    def __init__(self, kitty):
        self.held = HeldKeys(kitty, first=0.5, repeat=0.12)
        self.look = MouseLook()
        self.last = None

    def mouse(self, term, cols, now):
        """The mouse of this terminal (the host's own; guests over the LAN steer with keys)."""
        take = getattr(term, "take_mouse", None)
        evs = take() if take else []
        dt = 0.0 if self.last is None else min(0.1, now - self.last)
        self.last = now
        return self.look.feed(evs, cols) + self.look.edge_turn(dt)

    def feed(self, name, kind, now):
        self.held.feed(name, kind, now)

    def reset(self):
        self.held = HeldKeys(self.held.kitty, first=0.5, repeat=0.12)

    def read(self, now):
        h = self.held
        h.tick(now)
        fwd = (1.0 if h.down("w", "up") else 0.0) - (1.0 if h.down("s", "down") else 0.0)
        st = (1.0 if h.down("d") else 0.0) - (1.0 if h.down("a") else 0.0)
        turn = (1.0 if h.down("right") else 0.0) - (1.0 if h.down("left") else 0.0)
        fire = h.down(" ", "f")
        weapon = None
        for j in range(4):
            if h.hit(str(j + 1)):
                weapon = j
        cycle = h.hit("q")
        board = h.hit("tab")
        h.take_hits()
        w = self.look.take_wheel()
        if w and weapon is None:
            cycle = True
        return Inp(fwd, st, turn, fire or self.look.fire, weapon, cycle), board


# =============================================================================================
# Title, setup, play
# =============================================================================================
BOT_NAMES = ["Vex", "Juno", "Krait", "Ion", "Sable", "Rook", "Nova", "Talon", "Echo", "Mako"]


def default_setup():
    st = dict(map=0, size=2, skill="normal", caps=3, minutes=10)
    st.update({k: v for k, v in (load_settings().get("flagstorm_setup") or {}).items() if k in st})
    return st


def make_slots(n_per_team, humans, skill, rnd):
    """humans: [(name, team, ctl)]; bots fill each team up to n_per_team."""
    slots = [(n, t, c, skill) for n, t, c in humans]
    names = [n for n in BOT_NAMES]
    rnd.shuffle(names)
    for t in (0, 1):
        have = sum(1 for s in slots if s[1] == t)
        for _ in range(max(0, n_per_team - have)):
            slots.append((names.pop() if names else "Bot", t, "bot", skill))
    return slots


class TitleDemo:
    def __init__(self):
        self.k = 0
        self.arenas = builtin_arenas()
        self.new()

    def new(self):
        a = self.arenas[self.k % len(self.arenas)]
        self.g = Game(a, make_slots(2, [], "normal", random.Random(self.k)), caps=3, minutes=10, seed=self.k,
                      demo=True)
        assign_roles(self.g)
        self.g.phase, self.g.phase_t = "play", 0.0
        self.k += 1
        self.cam = 0
        self.cam_t = 0.0

    def scene(self, cols, rows, dt):
        g = self.g
        g.update(min(dt, 0.1))
        g.events = []
        if g.phase == "over" or g.t > 150:
            self.new()
            g = self.g
        self.cam_t += dt
        carriers = [p for p in g.players if p.carrying is not None and p.alive]
        if carriers:
            self.cam = carriers[0].idx
        elif self.cam_t > 9 or not g.players[self.cam].alive:
            self.cam_t = 0.0
            alive = [p for p in g.players if p.alive]
            if alive:
                self.cam = alive[int(g.t) % len(alive)].idx
        return render(g, g.players[self.cam], cols, rows, budget=9000, hud=False)


def items_text(st, arenas):
    a = arenas[st["map"] % len(arenas)]
    return [
        "%-12s you and bots against bots" % "Play",
        "%-12s < %s >" % ("Arena", a.name + ("" if a.source == "(built in)" else "  (yours)")),
        "%-12s < %d against %d >" % ("Teams", st["size"], st["size"]),
        "%-12s < %s >" % ("Bots", st["skill"]),
        "%-12s < %d captures or %d min >" % ("Win at", st["caps"], st["minutes"]),
        "%-12s host or join, up to 4 players" % "LAN game",
        "%-12s bots against bots" % AUTO_LABEL,
    ]


def change(st, sel, d, arenas):
    if sel == 1:
        st["map"] = (st["map"] + d) % len(arenas)
    elif sel == 2:
        st["size"] = (st["size"] - 1 + d) % 4 + 1
    elif sel == 3:
        st["skill"] = SKILLS[(SKILLS.index(st["skill"]) + d) % 3]
    elif sel == 4:
        i = CAPS.index(st["caps"]) if st["caps"] in CAPS else 1
        i = (i + d) % (len(CAPS) * len(TIMES))
        st["caps"] = CAPS[i % len(CAPS)]
        st["minutes"] = TIMES[(i // len(CAPS)) % len(TIMES)] if False else st["minutes"]
        if i % len(CAPS) == 0 and d > 0:
            st["minutes"] = TIMES[(TIMES.index(st["minutes"]) + 1) % len(TIMES)] if st["minutes"] in TIMES else 10
    else:
        return False
    return True


def render_menu(demo, cols, rows, sel, dt, help_, kitty, st, arenas, problems):
    cv = demo.scene(cols, rows, dt)
    rec = load_scores().get(GAME, {})
    best = ("wins vs bots: " + ", ".join("%s %d" % (d, rec[d]) for d in SKILLS if d in rec)) if rec else None
    extra = [""]
    a = arenas[st["map"] % len(arenas)]
    extra.append("arena: %dx%d%s" % (a.w - 2, a.h - 2, ("  by " + a.author) if a.author else ""))
    if problems:
        extra.append("%d own arena(s) not loaded - see flagstorm.py --maps" % len(problems))
    title_screen(cv, NAME, "capture the flag in a sci-fi arena", items_text(st, arenas), sel, best, extra=extra,
                 keys="Up/Down choose   Left/Right change   Enter start   M %s   ? help   Esc back" %
                 SND.label().lower(), help_lines=help_lines(kitty), show_help=help_)
    return cv


def too_small(term):
    term.write("\x1b[0m\x1b[2J\x1b[HPlease make the window larger (%dx%d)." % (MIN_COLS, MIN_ROWS))


def play_events(g, viewer):
    """The match's sounds, as heard by the viewer: nearby shots, every flag event."""
    for name, x, y in g.events:
        if name in ("over",):
            continue
        if x is not None and viewer is not None and math.hypot(x - viewer.x, y - viewer.y) > 14:
            continue
        SND.play(name)
    g.events = []


def play(term, st, arenas):
    """A match against bots. Returns 'again' or None."""
    kitty = getattr(term, "kitty", False)
    a = arenas[st["map"] % len(arenas)]
    g = Game(a, make_slots(st["size"], [("You", 0, "human")], st["skill"], random.Random()), caps=st["caps"],
             minutes=st["minutes"])
    assign_roles(g)
    me = g.players[0]
    ctl = Controls(kitty)
    last = time.time()
    recorded = False
    while True:
        now = time.time()
        dt = min(0.1, now - last)
        last = now
        for name, kind in arcadenet.term_events(term):
            if kind != "press":
                ctl.feed(name, kind, now)
                continue
            if g.phase == "over":
                if g.over_t > 1.0 and name in ("enter", " "):
                    return "again"
                if name in ("q", "esc"):
                    return None
                continue
            act = shared_key(name, g.paused, pause_keys=("esc", "p"))
            if act == "pause":
                g.paused = True
                ctl.reset()
                SND.play("pause")
            elif act == "resume":
                g.paused = g.help = False
                ctl.reset()
            elif act == "quit":
                return None
            elif act == "help":
                g.help = not g.help
                g.paused = True
            elif act == "sound":
                if SND.toggle():
                    SND.play("sound_on")
            elif act is None:
                ctl.feed(name, kind, now)
        look = ctl.mouse(term, term.size()[0], now)
        inp, tab = ctl.read(now)
        if tab:
            me.board = not me.board
        if not g.paused:
            inp.look = look
            me.inp = inp
            g.update(dt)
            play_events(g, me)
        if g.phase == "over" and not recorded:
            recorded = True
            SND.play("win" if g.winner == me.team else "lose")
            if g.winner == me.team:
                submit(GAME, st["skill"], load_scores().get(GAME, {}).get(st["skill"], 0) + 1)
        cols, rows = term.size()
        if cols < MIN_COLS or rows < MIN_ROWS:
            too_small(term)
            time.sleep(0.2)
            continue
        cv = render(g, me, cols, rows)
        if g.paused:
            overlay(cv, help_lines(kitty) if g.help else PAUSE_LINES + ["", SND.label()])
        term.write(cv.emit())
        time.sleep(max(0.0, 1 / 30 - (time.time() - now)))


def run_auto(term, st, arenas):
    auto = AutoMode()
    k = 0
    while True:
        a = arenas[(st["map"] + k) % len(arenas)]
        g = Game(a, make_slots(st["size"], [], st["skill"], random.Random(k)), caps=st["caps"], minutes=st["minutes"],
                 demo=True)
        assign_roles(g)
        k += 1
        cam, cam_t = 0, 0.0
        last = time.time()
        while True:
            now = time.time()
            dt = min(0.1, now - last)
            last = now
            for name in term.keys(0):
                act = auto.key(name)
                if act == "stop":
                    return
                if act == "sound" and SND.toggle():
                    SND.play("sound_on")
                if name in ("left", "right"):
                    cam = (cam + (1 if name == "right" else -1)) % len(g.players)
                    cam_t = 0.0
            arcadenet.drain_mouse(term)
            sim = auto.scale(dt)
            if sim:
                g.update(sim)
            viewer = g.players[cam]
            play_events(g, viewer)
            cam_t += sim
            carriers = [p for p in g.players if p.carrying is not None and p.alive]
            if carriers and cam_t > 2:
                cam, cam_t = carriers[0].idx, 0.0
            if g.phase == "over" and g.over_t > 6:
                break
            cols, rows = term.size()
            if cols < MIN_COLS or rows < MIN_ROWS:
                too_small(term)
                time.sleep(0.2)
                continue
            cv = render(g, g.players[cam], cols, rows)
            auto.banner(cv, extra="%s   Left/Right: camera" % g.players[cam].name)
            term.write(cv.emit())
            time.sleep(max(0, 1 / 30 - (time.time() - now)))


# =============================================================================================
# The LAN game: up to four players, two teams; bots fill the places (see arcadenet)
# =============================================================================================
LAN_PAUSE = ["P A U S E D", "", "Esc / P / Enter   continue", "?                 help", "M                 sound on / off",
             "V                 view", "R                 font size", "Q                 end the match for everyone",
             "", "(the others wait)"]
HOST_BUDGET = 60000          # pixels: the host's own view
GUEST_BUDGET = 16000         # each guest's view is drawn at most this fine and scaled up (the host draws them all)


def lan_spec(demo, st, arenas):
    def info():
        a = arenas[st["map"] % len(arenas)]
        return "arena %s   %d a side   first to %d   bots %s" % (a.name, max(2, st["size"]), st["caps"], st["skill"])
    return arcadenet.LanGame(GAME, NAME, match=lambda term, srv: lan_match(term, srv, st, arenas),
                             backdrop=lambda cols, rows, dt: demo.scene(cols, rows, dt), help=help_lines, info=info,
                             players=(2, 4), size=(MIN_COLS, MIN_ROWS), sound=SND)


def lan_frame(g, seat_of, cols, rows, seats):
    p = seat_of.get(seats[0]) if seats else None
    if p is None:
        p = g.players[0]
    cv = render(g, p, cols, rows, budget=GUEST_BUDGET)
    if g.paused:
        overlay(cv, ["P A U S E D", "", "the host paused the match"])
    elif g.phase == "over" and g.over_t > 1.0:
        cv.center(cv.rows - 4, " the host starts the next match ", (230, 230, 240), (30, 30, 50))
    return cv


def lan_match(term, srv, st, arenas):
    """The host's match. Returns 'lobby' or 'quit'."""
    kitty = getattr(term, "kitty", False)
    seats = srv.seats[:4]
    humans = [(s["name"][:12] or "Player %d" % (i + 1), i % 2, "here" if s["kind"] == "here" else "lan")
              for i, s in enumerate(seats)]
    per_team = max((len(humans) + 1) // 2, st["size"], 2)
    a = arenas[st["map"] % len(arenas)]
    g = Game(a, make_slots(per_team, humans, st["skill"], random.Random()), caps=st["caps"], minutes=st["minutes"])
    assign_roles(g)
    seat_of = {i: g.players[i] for i in range(len(humans))}
    srv.game = g
    me = seat_of.get(srv.here()[0] if srv.here() else 0, g.players[0])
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
            if g.phase == "over":
                if name in ("q", "esc"):
                    return "quit"
                if name in ("enter", " ") and g.over_t > 1.0:
                    SND.play("start")
                    return "lobby"
                continue
            act = shared_key(name, g.paused, pause_keys=("esc", "p"))
            if act == "pause":
                g.paused = True
                mine.reset()
                SND.play("pause")
            elif act == "resume":
                g.paused = g.help = False
                mine.reset()
            elif act == "quit":
                return "quit"
            elif act == "help":
                g.help = not g.help
                g.paused = True
            elif act == "sound":
                if SND.toggle():
                    SND.play("sound_on")
            elif act is None:
                mine.feed(name, kind, now)
        look = mine.mouse(term, term.size()[0], now)
        inp, tab = mine.read(now)
        if tab:
            me.board = not me.board
        if not g.paused:
            inp.look = look
        me.inp = inp
        for r, idx, events, cleared in srv.inputs():
            c = far.get(r)
            if c is None:
                c = far[r] = Controls(getattr(r, "kitty", False))
            if cleared:
                c.reset()
            for name, kind in events:
                if not g.paused:
                    c.feed(name, kind, now)
            rin, rtab = c.read(now)
            for i in idx:
                q = seat_of.get(i)
                if q is not None and q.ctl == "lan":
                    q.inp = rin
                    if rtab:
                        q.board = not q.board
        for i in srv.take_left():
            q = seat_of.get(i)
            if q is not None:
                q.ctl, q.brain = "bot", Brain(st["skill"], q.idx)
                assign_roles(g)
                g.say("%s left - a bot takes over" % q.name, (200, 200, 210))
        if not g.paused:
            g.update(dt)
            for name, x, y in g.events:
                if name != "over" and (x is None or math.hypot(x - me.x, y - me.y) < 14):
                    SND.play(name)
            g.events = []
        srv.send_frames(now, lambda cols, rows, seats_: lan_frame(g, seat_of, cols, rows, seats_))
        cols, rows = term.size()
        if cols < MIN_COLS or rows < MIN_ROWS:
            too_small(term)
            time.sleep(0.2)
            continue
        cv = render(g, me, cols, rows, budget=HOST_BUDGET)
        if g.paused:
            overlay(cv, help_lines(kitty) if g.help else LAN_PAUSE)
        elif srv.recent():
            cv.put(0, 3, " %s " % srv.recent(), (230, 230, 240), (30, 30, 50))
        term.write(cv.emit())
        time.sleep(max(0.0, 1 / 30 - (time.time() - now)))


# =============================================================================================
# Main and the command line for arenas
# =============================================================================================
def main():
    arenas, problems = all_arenas()
    with MouseKeyTerminal() as term:
        demo = TitleDemo()
        st = default_setup()
        sel, help_ = 0, False
        n_items = len(items_text(st, arenas))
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
            term.write(render_menu(demo, cols, rows, sel, min(0.1, now - last), help_, term.kitty, st, arenas,
                                   problems).emit())
            last = now
            go = False
            arcadenet.drain_mouse(term)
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
                    if change(st, sel, -1 if k in ("left", "a") else 1, arenas):
                        SND.play("menu")
                elif k == "m":
                    if SND.toggle():
                        SND.play("sound_on")
                elif k in ("enter", " "):
                    if change(st, sel, 1, arenas):
                        SND.play("menu")
                        continue
                    SND.play("start")
                    go = True
            if not go:
                continue
            save_settings(flagstorm_setup=dict(st))
            if sel == n_items - 1:
                run_auto(term, st, arenas)
            elif sel == n_items - 2:
                arcadenet.lan_menu(term, lan_spec(demo, st, arenas))
            else:
                while play(term, st, arenas) == "again":
                    pass
            last = time.time()


def cli_maps():
    arenas, problems = all_arenas()
    print("FLAGSTORM arenas\n")
    print("Your arenas go into:  %s" % MAP_DIR)
    print("(one .txt file each; `python3 flagstorm.py --new-map NAME` writes one to start from)\n")
    for a in arenas:
        print("  %-24s %3dx%-3d %s" % (a.name, a.w - 2, a.h - 2, a.source))
    for n, pr in problems:
        print("  %-24s NOT LOADED: %s" % (n, "; ".join(pr)))
    print("\n" + MAP_KEY)


def cli_new_map(name):
    os.makedirs(MAP_DIR, exist_ok=True)
    fn = "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_") or "arena"
    path = os.path.join(MAP_DIR, fn + ".txt")
    if os.path.exists(path):
        print("%s exists already" % path)
        return 1
    with open(path, "w") as f:
        f.write(NEW_MAP % (MAP_DIR, name))
    print("Wrote %s - edit it, then check it with: python3 flagstorm.py --check-map %s" % (path, path))
    return 0


def cli_check_map(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            a = Arena(f.read(), path)
    except MapError as e:
        print("%s: not usable:" % path)
        for pr in e.problems:
            print("  - " + pr)
        return 1
    except OSError as e:
        print(e)
        return 1
    print("%s: ok - %s, %dx%d, %d items, %d + %d spawn points" % (path, a.name, a.w - 2, a.h - 2, len(a.items),
                                                                 len(a.spawns[0]), len(a.spawns[1])))
    return 0


# =============================================================================================
# Self-test:  python3 flagstorm.py --selftest
# =============================================================================================
class FakeTerm:
    def __init__(self, script, size=(100, 32)):
        self.script = sorted(script)
        self.t0 = time.time()
        self.cols_rows = size
        self.frames = 0
        self.kitty = False

    def _due(self):
        now = time.time() - self.t0
        out = [e for e in self.script if e[0] <= now]
        self.script = [e for e in self.script if e[0] > now]
        return out

    def keys(self, timeout=0.0):
        return [e[1] for e in self._due()]

    def events(self, timeout=0.0):
        return [(e[1], e[2] if len(e) > 2 else "press") for e in self._due()]

    def size(self):
        return self.cols_rows

    def write(self, s):
        self.frames += 1


def screenshot(cols=100, rows=32):
    quiet, SND.enabled = SND.enabled, False
    try:
        a = builtin_arenas()[0]
        g = Game(a, make_slots(2, [], "hard", random.Random(5)), caps=5, minutes=10, seed=5)
        assign_roles(g)
        g.phase, g.phase_t = "play", 0.0
        best = None
        for i in range(60 * 70):
            g.step()
            if i > 60 * 12 and i % 6 == 0:
                for p in g.players:
                    if not p.alive or p.cd > 0.05 or p.hurt > 0:
                        continue
                    for q in g.players:
                        if q.alive and q.team != p.team:
                            d = math.hypot(q.x - p.x, q.y - p.y)
                            da = abs((math.atan2(q.y - p.y, q.x - p.x) - p.ang + math.pi) % TAU - math.pi)
                            if 2.2 < d < 6 and da < 0.2 and g.los(p.x, p.y, q.x, q.y) and g.beams:
                                best = p
                if best is not None:
                    break
        viewer = best or g.players[0]
        g.events = []
        return render(g, viewer, cols, rows)
    finally:
        SND.enabled = quiet


def selftest():
    import tempfile
    import arcadekit
    t0 = time.time()
    arcadekit.SCORES_PATH = os.path.join(tempfile.mkdtemp(), "scores.json")
    SND.enabled = False
    # arenas: the built-in ones load and are fair (mirror images), broken ones are refused with reasons
    arenas = builtin_arenas()
    assert len(arenas) == 3
    for a in arenas:
        for y in range(a.h):
            for x in range(a.w):
                m = a.w - 1 - x
                assert a.solid[y][x] == a.solid[y][m], (a.name, x, y)
        assert abs(a.bases[0][0] - (a.w - a.bases[1][0])) < 1e-9 and a.bases[0][1] == a.bases[1][1], a.name
        assert len(a.spawns[0]) == len(a.spawns[1]) >= 2
    for text, word in (("---\n#####\n#R.r#\n#####", "size"), ("---\n######\n#R.r.#\n#....#\n#.r..#\n######", "blue base"),
                       ("---\n########\n#R.r..B#\n#..q..b#\n########\n#......#", "unknown"),
                       ("---\n##########\n#R.r##..b#\n#...##.B.#\n#...##...#\n##########\n##########", "reached")):
        try:
            Arena(text)
            raise AssertionError("a broken map was accepted: " + word)
        except MapError as e:
            assert any(word in pr for pr in e.problems), (word, e.problems)
    tmp = tempfile.mkdtemp()
    with open(os.path.join(tmp, "good.txt"), "w") as f:
        f.write(NEW_MAP % (tmp, "Test Yard"))
    with open(os.path.join(tmp, "bad.txt"), "w") as f:
        f.write("name: Broken\n---\n#####\n#R..#\n#####\n")
    own, problems = user_arenas(tmp)
    assert [a.name for a in own] == ["Test Yard"] and [n for n, _ in problems] == ["bad.txt"], (own, problems)
    # the mouse: reports never become keys, moving right turns right, the edge keeps turning, focus out stops it
    t_ = MouseKeyTerminal.__new__(MouseKeyTerminal)
    t_.kitty, t_.mouse = False, []
    keys = t_.parse("\x1b[<35;50;5M\x1b[<35;60;5Mw\x1b[<64;60;5M\x1b[<0;60;5M\x1b[<0;60;5m\x1b[O")
    assert keys == [("w", "press")], keys
    evs = t_.take_mouse()
    assert [e[0] for e in evs] == ["move", "move", "wheelup", "left", "up", "focusout"], evs
    look = MouseLook()
    assert look.feed(evs[:2], 100) > 0.2 and look.take_wheel() == 0
    look.feed([("left", 60, 5)], 100)
    assert look.fire
    look.feed([("up", 60, 5), ("move", 99, 5)], 100)
    assert not look.fire and look.edge_turn(0.1) > 0.2
    look.feed([("focusout", None, None)], 100)
    assert look.edge_turn(0.1) == 0.0
    g = Game(arenas[0], [("A", 0, "human", "normal")], seed=1)
    g.phase = "play"
    a0 = g.players[0].ang
    g.players[0].inp = Inp(look=0.5)
    g.step()
    g.step()
    assert abs(((g.players[0].ang - a0) % TAU) - 0.5) < 1e-9, "the mouse turn was not applied exactly once"
    # walls hold: nobody walks through, whatever the input
    a = arenas[0]
    g = Game(a, make_slots(1, [], "normal", random.Random(1)), seed=1)
    g.phase = "play"
    rnd = random.Random(2)
    p = g.players[0]
    for i in range(3000):
        p.inp = Inp(rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1))
        g.players[1].inp = Inp()
        g.players[1].brain = None
        g.step()
        assert not any(a.wall(p.x + ox, p.y + oy) for ox in (-P_R * 0.99, P_R * 0.99) for oy in (-P_R * 0.99, P_R * 0.99))
    # shots: a hit through open floor, none through a wall; armour soaks two thirds
    g = Game(a, [("A", 0, "human", "normal"), ("B", 1, "human", "normal")], seed=3)
    g.phase = "play"
    A, B = g.players
    ox, oy = next((x, y) for y in range(1, a.h - 1) for x in range(1, a.w - 6)
                  if all(not a.solid[y][x + k] for k in range(6)))
    A.x, A.y, A.ang = ox + 0.5, oy + 0.5, 0.0
    B.x, B.y, B.shield = ox + 4.5, oy + 0.5, 0.0
    A.shield, A.cd = 0.0, 0.0
    hp = B.hp
    A.inp = Inp(fire=True)
    B.inp = Inp()
    for _ in range(3):
        g.step()
    assert B.hp < hp, "a clear shot missed"
    B.hp, B.armor = 100, 100
    g.damage(B, 30, A, "test")
    assert B.hp == 90 and B.armor == 80, (B.hp, B.armor)
    wx, wy = next((x, y) for y in range(1, a.h - 1) for x in range(2, a.w - 2)
                  if a.solid[y][x] and not a.solid[y][x - 1] and not a.solid[y][x + 1])
    A.x, A.y, A.ang, A.cd = wx - 0.5, wy + 0.5, 0.0, 0.0
    B.x, B.y = wx + 1.5, wy + 0.5
    hp = B.hp
    for _ in range(20):
        A.cd = 0.0
        A.inp = Inp(fire=True)
        g.step()
    assert B.hp == hp, "a shot went through a wall"
    # flags: take, drop on death, return by touch, capture only with your own flag at home
    g = Game(a, [("A", 0, "human", "normal"), ("B", 1, "human", "normal")], seed=4)
    g.phase = "play"
    A, B = g.players
    for q in (A, B):
        q.inp = Inp()
        q.shield = 0.0
    rb = g.flags[1]
    A.x, A.y = rb.home
    g.step()
    assert rb.state == "carried" and A.carrying == 1
    g.kill(A, B, "test")
    assert rb.state == "dropped" and A.carrying is None and (rb.x, rb.y) == (A.x, A.y)
    B.x, B.y = rb.x, rb.y
    g.step()
    assert rb.state == "home", "touching your own dropped flag sends it home"
    g.spawn(A)
    A.shield = 0.0
    A.x, A.y = rb.home
    g.step()
    assert A.carrying == 1
    red = g.flags[0]
    B.x, B.y = red.home
    g.step()
    assert red.state == "carried"
    A.x, A.y = a.bases[0]
    g.step()
    assert g.score == [0, 0], "a capture while your own flag is away"
    g.kill(B, A, "test")
    assert red.state == "dropped"
    red.timer = DT / 2
    g.step()
    assert red.state == "home", "a dropped flag goes home by itself"
    A.x, A.y = a.bases[0]
    g.step()
    assert g.score == [1, 0] and rb.state == "home" and A.caps == 1
    # plasma: splash hurts, also through no wall
    g = Game(a, [("A", 0, "human", "normal"), ("B", 1, "human", "normal")], seed=5)
    g.phase = "play"
    A, B = g.players
    A.shield = B.shield = 0.0
    A.inp = B.inp = Inp()
    A.x, A.y, A.ang = ox + 0.5, oy + 0.5, 0.0
    B.x, B.y = ox + 3.5, oy + 0.6
    A.has[3], A.ammo[3], A.weapon, A.cd = True, 5, 3, 0.0
    A.inp = Inp(fire=True)
    for _ in range(90):
        g.step()
        A.inp = Inp()
    assert B.hp < 100 or not B.alive, "the plasma orb did nothing"
    # bots: matches finish with captures on every arena, harder bots win more
    caps = []
    for k, a in enumerate(arenas):
        g = Game(a, make_slots(2, [], "normal", random.Random(k)), caps=3, minutes=10, seed=10 + k, demo=True)
        assign_roles(g)
        while g.phase != "over" and g.t < 600:
            g.step()
        caps.append(sum(g.score))
        assert sum(g.score) >= 1, "no captures in ten minutes on %s" % a.name
    wins = 0
    for k in range(2):
        a = arenas[k]
        slots = [("H%d" % i, k % 2, "bot", "hard") for i in range(2)] + \
                [("E%d" % i, 1 - k % 2, "bot", "easy") for i in range(2)]
        g = Game(a, slots, caps=3, minutes=6, seed=20 + k, demo=True)
        assign_roles(g)
        while g.phase != "over":
            g.step()
        wins += g.winner == k % 2
    assert wins >= 1, "hard bots never beat easy ones"
    # pictures at many sizes, titles, the play loop, auto mode
    for cols, rows in ((60, 22), (100, 32), (180, 50), (250, 80)):
        g = Game(arenas[1], make_slots(2, [("You", 0, "human")], "normal", random.Random(1)), seed=1)
        for _ in range(200):
            g.step()
        for p in g.players:
            cv = render(g, p, cols, rows)
            assert len(cv.px) == rows * 2 and all(len(r) == cols for r in cv.px[:(rows - 2) * 2])
            cv.emit()
        g.players[0].board = True
        render(g, g.players[0], cols, rows, budget=8000).emit()
        d = TitleDemo()
        for _ in range(10):
            d.scene(cols, rows, 0.1)
        for sel in range(7):
            render_menu(d, cols, rows, sel, 0.05, sel == 3, sel % 2 == 0, default_setup(), arenas,
                        [("x.txt", ["y"])]).emit()
    st = dict(map=0, size=1, skill="easy", caps=1, minutes=5)
    term = FakeTerm([(0.1, "w", "press"), (0.3, "left", "press"), (0.5, " ", "press"), (0.7, "esc", "press"),
                     (0.8, "esc", "press"), (1.0, "esc", "press"), (1.1, "q", "press")])
    assert play(term, st, arenas) is None and term.frames > 5
    term = FakeTerm([(0.1, "+"), (0.2, "right"), (0.4, " "), (0.5, "?"), (0.6, "x"), (0.7, " "), (1.0, "esc")])
    run_auto(term, st, arenas)
    assert term.frames > 5
    # the LAN game: the guest walks forward, then leaves and a bot takes over
    spec = lan_spec(TitleDemo(), dict(map=0, size=2, skill="normal", caps=3, minutes=10), arenas)
    res, frames, sounds, srv = arcadenet.try_match(spec, [(4.6, "esc"), (4.7, "q")],
                                                   [(3.3, "w", "press")] + [(3.3 + i * 0.1, "w", "repeat")
                                                                             for i in range(1, 10)])
    g = srv.game
    assert res == "quit" and frames >= 5, (res, frames)
    guest = g.players[1]
    sx, sy = min(g.arena.spawns[1], key=lambda c: math.hypot(c[0] - guest.x, c[1] - guest.y))
    assert math.hypot(guest.x - sx, guest.y - sy) > 0.5 or not guest.alive, "the guest's keys did not move them"
    res, frames, sounds, srv = arcadenet.try_match(spec, [(1.6, "esc"), (1.7, "q")], [(0.1, "a", "press")],
                                                   leave=True)
    assert res == "quit" and srv.game.players[1].ctl == "bot", srv.game.players[1].ctl
    print("Self-test ok: 3 fair arenas, broken maps refused, own maps folder, mouse look, walls hold, shots and armour, flag "
          "rules, plasma splash, bot matches with %s captures, hard beat easy %d/2, pictures at four sizes, "
          "titles, play loop, auto mode, LAN game (%.1fs)" % (caps, wins, time.time() - t0))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--maps" in sys.argv:
        cli_maps()
    elif "--new-map" in sys.argv:
        i = sys.argv.index("--new-map")
        sys.exit(cli_new_map(sys.argv[i + 1] if i + 1 < len(sys.argv) else "My Arena"))
    elif "--check-map" in sys.argv:
        i = sys.argv.index("--check-map")
        sys.exit(cli_check_map(sys.argv[i + 1]) if i + 1 < len(sys.argv) else 2)
    else:
        main()
