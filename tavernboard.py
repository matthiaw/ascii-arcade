#!/usr/bin/env python3
# Copyright (c) 2026 Matthias Wegner
# SPDX-License-Identifier: MIT (see the LICENSE file)
"""TAVERNBOARD - board games on a tavern table: Turnstones, Draughts, Four in a Row and Mancala.

A long oak table under a warm lantern, a candle, a mug or two, and four carved boards:

  * Turnstones    - eight by eight on green baize: set a stone so that it shuts a row of the other colour between
                    itself and one of yours; the shut stones turn over. Most stones when nobody can move wins.
  * Draughts      - English draughts: men move diagonally forward, jumping is compulsory, a jump goes on as long as
                    it can, a man on the far row is crowned and moves both ways. No moves left: lost.
  * Four in a Row - drop discs into an upright rack of seven columns; four in a line (across, up, diagonal) wins.
  * Mancala       - Kalah with six pits and four seeds each: sow counter-clockwise, the last seed in your store
                    gives another turn, the last seed in an empty pit of yours takes the pit opposite.

Play against the computer (easy, normal, hard - a real alpha-beta search), two at one keyboard, or two computers
over the LAN or WLAN (the host moves first). Keys or the mouse: click a square, a column or a pit. Undo and hints
against the computer, the last move is marked, the legal moves are shown.

Keys: arrows / WASD cursor, Enter / Space play (Draughts: pick the man, then where it goes), 1-7 a column or pit,
      U undo, H hint, N new game (twice), Esc / P pause, ? help, V view, M sound.

Part of the ASCII ARCADE. Pure Python 3, no dependencies (macOS / Linux, truecolor terminal recommended).
Run:        python3 tavernboard.py
Self-test:  python3 tavernboard.py --selftest
"""
import math
import random
import sys
import threading
import time

import arcadekit
import arcadenet
from arcadekit import (AUTO_LABEL, PAUSE_LINES, AutoMode, Canvas, MouseTerminal, clamp, load_scores, mix, overlay,
                       shade, shared_key, submit, title_screen)
from arcadesound import Sound

GAME = "tavernboard"
KINDS = ["turn", "draughts", "four", "mancala"]
KIND_NAMES = {"turn": "Turnstones", "draughts": "Draughts", "four": "Four in a Row", "mancala": "Mancala"}
KIND_SHORT = {"turn": "Turnstones", "draughts": "Draughts", "four": "Four", "mancala": "Mancala"}
SIDE_NAMES = {"turn": ("EBONY", "IVORY"), "draughts": ("EBONY", "CHERRY"), "four": ("COPPER", "PEWTER"),
              "mancala": ("NEAR ROW", "FAR ROW")}
DIFFS = ["easy", "normal", "hard"]
INF = 10 ** 9
WIN = 100000
AI_SCALE = [1.0]          # the self-test shortens the computer's thinking time

SND = Sound(GAME, {
    "place": [dict(w="noise", f=2600, f2=700, d=0.035, v=0.42), dict(w="tri", f=210, f2=150, d=0.07, v=0.4, at=0)],
    "flip": [dict(w="noise", f=5200, f2=2600, d=0.018, v=0.22), dict(w="tri", f=1180, f2=900, d=0.03, v=0.14, at=0)],
    "slide": [dict(w="noise", f=900, f2=500, d=0.12, v=0.18, r="lin")],
    "jump": [dict(w="noise", f=2200, f2=600, d=0.03, v=0.35), dict(w="tri", f=320, f2=200, d=0.06, v=0.35, at=0)],
    "take": [dict(w="noise", f=3000, f2=500, d=0.05, v=0.45), dict(w="tri", f=180, f2=90, d=0.12, v=0.4, at=0)],
    "crown": [dict(w="tri", f=f, d=0.06, v=0.3) for f in (660, 880, 1320)] + [dict(w="sine", f=1760, d=0.25, v=0.2)],
    "drop": [dict(w="tri", f=900, f2=300, d=0.12, v=0.18, r="lin")],
    "land": [dict(w="noise", f=1900, f2=500, d=0.03, v=0.42), dict(w="tri", f=240, f2=160, d=0.06, v=0.35, at=0),
             dict(w="noise", f=2400, f2=900, d=0.02, v=0.18, at=0.07)],
    "seed": [dict(w="noise", f=6000, f2=3000, d=0.014, v=0.2), dict(w="sine", f=1600, f2=1300, d=0.025, v=0.1, at=0)],
    "store": [dict(w="tri", f=520, f2=480, d=0.08, v=0.3), dict(w="noise", f=5000, f2=2500, d=0.02, v=0.15, at=0)],
    "grab": [dict(w="noise", f=4000, f2=1500, d=0.09, v=0.3), dict(w="tri", f=392, f2=523, d=0.1, v=0.3, at=0.02)],
    "pass": [dict(w="tri", f=523, d=0.08, v=0.25), dict(w="tri", f=392, d=0.14, v=0.25)],
    "nope": [dict(w="square", f=150, d=0.08, v=0.22, duty=0.3)],
    "hint": [dict(w="sine", f=1046, d=0.06, v=0.22), dict(w="sine", f=1568, d=0.14, v=0.22)],
    "undo": [dict(w="tri", f=700, f2=350, d=0.1, v=0.25)],
    "cursor": [dict(w="tri", f=980, d=0.014, v=0.1)],
    "win": [dict(w="square", f=f, d=0.09, v=0.26, duty=0.25) for f in (523, 659, 784, 1047, 784)] +
           [dict(w="tri", f=1047, d=0.5, v=0.4, vib=(6, 0.25), r="lin")],
    "lose": [dict(w="tri", f=392, d=0.18, v=0.33), dict(w="tri", f=330, d=0.18, v=0.33),
             dict(w="tri", f=262, d=0.45, v=0.33, r="lin")],
    "draw": [dict(w="tri", f=523, d=0.12, v=0.3), dict(w="tri", f=523, d=0.3, v=0.3)],
    "menu": [dict(w="tri", f=660, d=0.025, v=0.2)],
    "start": [dict(w="noise", f=2600, f2=700, d=0.04, v=0.35), dict(w="square", f=523, d=0.05, v=0.28, duty=0.25),
              dict(w="square", f=784, d=0.12, v=0.28, duty=0.25)],
    "pause": [dict(w="tri", f=523, f2=392, d=0.07, v=0.22)],
    "sound_on": [dict(w="tri", f=440, d=0.06, v=0.35), dict(w="tri", f=880, d=0.12, v=0.35)],
})


def help_lines(kitty=True):
    return [
        "TAVERNBOARD - keys",
        "",
        "Arrows / W A S D      move the cursor",
        "Enter / Space         play there (Draughts: pick a man,",
        "                      then each square it lands on)",
        "Backspace             Draughts: put the picked man back",
        "1 - 7                 Four in a Row: drop in that column",
        "1 - 6                 Mancala: sow that pit (left to right)",
        "Mouse                 point and click",
        "H                     hint (the computer suggests a move)",
        "U                     undo your last move",
        "N  N                  new game (press twice)",
        "Esc / P               pause     ? help     V view",
        "",
        "Turnstones: shut a row of theirs between two of yours.",
        "Draughts: jumping is compulsory and goes on; far row crowns.",
        "Four in a Row: four in a line, any direction.",
        "Mancala: last seed in your store = again; in an empty pit",
        "of yours = take the seeds opposite. Most seeds wins.",
    ]


# =============================================================================================
# The rules. Every position knows: turn (1 or 2), moves(), ordered() (for the search), after(m), apply(m) ->
# (position, what happened for the animation), result() (None, 0 draw, 1 or 2) and evaluate() (for the side to move)
# =============================================================================================
def _rays():
    out = []
    for sq in range(64):
        r, c = divmod(sq, 8)
        rs = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr or dc:
                    ray, rr, cc = [], r + dr, c + dc
                    while 0 <= rr < 8 and 0 <= cc < 8:
                        ray.append(rr * 8 + cc)
                        rr += dr
                        cc += dc
                    if len(ray) >= 2:
                        rs.append(ray)
        out.append(rs)
    return out


RAYS = _rays()
TW8 = [100, -20, 10, 5, 5, 10, -20, 100,
       -20, -50, -2, -2, -2, -2, -50, -20,
       10, -2, 1, 1, 1, 1, -2, 10,
       5, -2, 1, 0, 0, 1, -2, 5,
       5, -2, 1, 0, 0, 1, -2, 5,
       10, -2, 1, 1, 1, 1, -2, 10,
       -20, -50, -2, -2, -2, -2, -50, -20,
       100, -20, 10, 5, 5, 10, -20, 100]
CORNERS = {0: (1, 8, 9), 7: (6, 15, 14), 56: (57, 48, 49), 63: (62, 55, 54)}


def turn_flips(b, sq, me):
    if b[sq]:
        return []
    op = 3 - me
    out = []
    for ray in RAYS[sq]:
        if b[ray[0]] != op:
            continue
        run = []
        for s in ray:
            v = b[s]
            if v == op:
                run.append(s)
            elif v == me:
                out.extend(run)
                break
            else:
                break
    return out


def turn_can(b, sq, me):
    if b[sq]:
        return False
    op = 3 - me
    for ray in RAYS[sq]:
        if b[ray[0]] != op:
            continue
        for s in ray[1:]:
            v = b[s]
            if v == me:
                return True
            if v != op:
                break
    return False


class Turnstones:
    kind = "turn"
    __slots__ = ("b", "turn", "_m", "plies")

    def __init__(self, b=None, turn=1, plies=0):
        if b is None:
            b = [0] * 64
            b[27] = b[36] = 1          # d5, e4 ebony
            b[28] = b[35] = 2          # e5, d4 ivory
        self.b, self.turn, self._m, self.plies = b, turn, None, plies

    def legal(self, me):
        b = self.b
        return [sq for sq in range(64) if not b[sq] and turn_can(b, sq, me)]

    def moves(self):
        if self._m is None:
            m = self.legal(self.turn)
            if not m and self.legal(3 - self.turn):
                m = ["pass"]
            self._m = m
        return self._m

    def ordered(self):
        return sorted(self.moves(), key=lambda s: -TW8[s] if s != "pass" else 0)

    def apply(self, m):
        if m == "pass":
            return Turnstones(self.b[:], 3 - self.turn, self.plies + 1), dict(pass_=True)
        b = self.b[:]
        fl = turn_flips(b, m, self.turn)
        r0, c0 = divmod(m, 8)
        fl.sort(key=lambda s: max(abs(s // 8 - r0), abs(s % 8 - c0)))
        b[m] = self.turn
        for s in fl:
            b[s] = self.turn
        return Turnstones(b, 3 - self.turn, self.plies + 1), dict(sq=m, flips=fl)

    def after(self, m):
        if m == "pass":
            return Turnstones(self.b, 3 - self.turn, self.plies + 1)
        b = self.b[:]
        me = self.turn
        b[m] = me
        for s in turn_flips(self.b, m, me):
            b[s] = me
        return Turnstones(b, 3 - me, self.plies + 1)

    def count(self, side):
        return self.b.count(side)

    def result(self):
        if self.moves():
            return None
        a, b = self.b.count(1), self.b.count(2)
        return 1 if a > b else 2 if b > a else 0

    def evaluate(self):
        b, me = self.b, self.turn
        op = 3 - me
        s = 0
        for i in range(64):
            v = b[i]
            if v:
                w = TW8[i]
                if i in (9, 14, 49, 54, 1, 8, 6, 15, 48, 57, 55, 62):
                    for c, near in CORNERS.items():
                        if i in near and b[c]:
                            w = 3            # next to a taken corner the square is harmless
                s += w if v == me else -w
        mm = len(self.legal(me))
        om = len(self.legal(op))
        s += 7 * (mm - om)
        empties = b.count(0)
        if empties < 14:
            s += (16 - empties) * (b.count(me) - b.count(op))
        return s

    def terminal(self, r):
        d = self.b.count(self.turn) - self.b.count(3 - self.turn)
        return 0 if r == 0 else (WIN + d if r == self.turn else -WIN + d)

    def note(self, m):
        return "pass" if m == "pass" else "abcdefgh"[m % 8] + str(8 - m // 8)


# --- Draughts: 1 / 2 men, 3 / 4 kings; side 1 (ebony) starts at the bottom and moves up -----------------------
DIAG = [(-1, -1), (-1, 1), (1, -1), (1, 1)]


def _steps():
    st, jp = [], []
    for sq in range(64):
        r, c = divmod(sq, 8)
        a, b = [], []
        for dr, dc in DIAG:
            r1, c1, r2, c2 = r + dr, c + dc, r + 2 * dr, c + 2 * dc
            a.append(r1 * 8 + c1 if 0 <= r1 < 8 and 0 <= c1 < 8 else -1)
            b.append(r2 * 8 + c2 if 0 <= r2 < 8 and 0 <= c2 < 8 else -1)
        st.append(a)
        jp.append(b)
    return st, jp


STEP, JUMP = _steps()
DIRS_OF = {1: (0, 1), 2: (2, 3), 3: (0, 1, 2, 3), 4: (0, 1, 2, 3)}


def dside(v):
    return 1 if v in (1, 3) else 2


class Draughts:
    kind = "draughts"
    __slots__ = ("b", "turn", "quiet", "_m", "plies")

    def __init__(self, b=None, turn=1, quiet=0, plies=0):
        if b is None:
            b = [0] * 64
            for sq in range(64):
                r, c = divmod(sq, 8)
                if (r + c) % 2 == 1:
                    if r < 3:
                        b[sq] = 2
                    elif r > 4:
                        b[sq] = 1
        self.b, self.turn, self.quiet, self._m, self.plies = b, turn, quiet, None, plies

    def _jumps(self, wb, sq, v, me, caps, path, out):
        found = False
        for d in DIRS_OF[v]:
            land = JUMP[sq][d]
            if land < 0 or wb[land]:
                continue
            mid = STEP[sq][d]
            mv = wb[mid]
            if not mv or dside(mv) == me or mid in caps:
                continue
            found = True
            if v < 3 and land // 8 == (0 if me == 1 else 7):
                out.append((path + (land,), caps + (mid,)))
            else:
                self._jumps(wb, land, v, me, caps + (mid,), path + (land,), out)
        if not found and len(path) > 1:
            out.append((path, caps))

    def moves(self):
        if self._m is not None:
            return self._m
        b, me = self.b, self.turn
        caps = []
        for sq in range(64):
            v = b[sq]
            if v and dside(v) == me:
                wb = b[:]
                wb[sq] = 0
                self._jumps(wb, sq, v, me, (), (sq,), caps)
        if caps:
            self._m = caps
            return caps
        out = []
        for sq in range(64):
            v = b[sq]
            if v and dside(v) == me:
                for d in DIRS_OF[v]:
                    to = STEP[sq][d]
                    if to >= 0 and not b[to]:
                        out.append(((sq, to), ()))
        self._m = out
        return out

    def ordered(self):
        return sorted(self.moves(), key=lambda m: -len(m[1]))

    def apply(self, m):
        path, caps = m
        b = self.b[:]
        v = b[path[0]]
        b[path[0]] = 0
        for c in caps:
            b[c] = 0
        crowned = v < 3 and path[-1] // 8 == (0 if v == 1 else 7)
        b[path[-1]] = v + 2 if crowned else v
        quiet = 0 if caps or v < 3 else self.quiet + 1
        return (Draughts(b, 3 - self.turn, quiet, self.plies + 1),
                dict(path=path, caps=caps, piece=v, crowned=crowned, taken=[self.b[c] for c in caps]))

    def after(self, m):
        return self.apply(m)[0]

    def count(self, side):
        return sum(1 for v in self.b if v and dside(v) == side)

    def result(self):
        if not self.moves():
            return 3 - self.turn
        if self.quiet >= 80:
            return 0
        return None

    def evaluate(self):
        b, me = self.b, self.turn
        s = 0
        mat = [0, 0, 0]
        for sq in range(64):
            v = b[sq]
            if not v:
                continue
            r, c = divmod(sq, 8)
            if v >= 3:
                val = 175 + (6 if 2 <= r <= 5 and 2 <= c <= 5 else 0)
            else:
                adv = (7 - r) if v == 1 else r
                val = 100 + adv * 4
                if (v == 1 and r == 7) or (v == 2 and r == 0):
                    val += 10
                if 2 <= c <= 5:
                    val += 3
            side = dside(v)
            mat[side] += 1
            s += val if side == me else -val
        if mat[me] > mat[3 - me]:
            s += 30 * (12 - mat[3 - me])          # ahead: trade down
        return s

    def terminal(self, r):
        return 0 if r == 0 else (WIN if r == self.turn else -WIN)

    def note(self, m):
        def sq(s):
            return "abcdefgh"[s % 8] + str(8 - s // 8)
        return ("x" if m[1] else "-").join(sq(s) for s in m[0])


# --- Four in a Row: 7 columns, 6 rows; index r * 7 + c, row 0 at the top -----------------------------------------
def _windows():
    w = []
    for r in range(6):
        for c in range(7):
            for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                cells = [(r + k * dr, c + k * dc) for k in range(4)]
                if all(0 <= rr < 6 and 0 <= cc < 7 for rr, cc in cells):
                    w.append(tuple(rr * 7 + cc for rr, cc in cells))
    return w


WINDOWS = _windows()
WIN_AT = [[w for w in WINDOWS if i in w] for i in range(42)]
FOUR_ORDER = [3, 2, 4, 1, 5, 0, 6]
SCORE_ME = (0, 1, 6, 40, 0)
SCORE_OP = (0, 1, 7, 50, 0)


class Four:
    kind = "four"
    __slots__ = ("g", "h", "turn", "win", "line", "plies")

    def __init__(self, g=None, h=None, turn=1, win=0, line=None, plies=0):
        self.g = g if g is not None else [0] * 42
        self.h = h if h is not None else [0] * 7
        self.turn, self.win, self.line, self.plies = turn, win, line, plies

    def moves(self):
        if self.win:
            return []
        return [c for c in FOUR_ORDER if self.h[c] < 6]

    def ordered(self):
        return self.moves()

    def apply(self, c):
        g, h = self.g[:], self.h[:]
        r = 5 - h[c]
        i = r * 7 + c
        g[i] = self.turn
        h[c] += 1
        win, line = 0, None
        for w in WIN_AT[i]:
            if g[w[0]] == g[w[1]] == g[w[2]] == g[w[3]] == self.turn:
                win = self.turn
                line = list(w) if line is None else sorted(set(line) | set(w))
        return Four(g, h, 3 - self.turn, win, line, self.plies + 1), dict(col=c, row=r)

    def after(self, c):
        return self.apply(c)[0]

    def count(self, side):
        return self.g.count(side)

    def result(self):
        if self.win:
            return self.win
        if self.plies >= 42:
            return 0
        return None

    def evaluate(self):
        g, me = self.g, self.turn
        s = 0
        for w in WINDOWS:
            a, b, c, d = g[w[0]], g[w[1]], g[w[2]], g[w[3]]
            m = (a == me) + (b == me) + (c == me) + (d == me)
            o = (a != 0) + (b != 0) + (c != 0) + (d != 0) - m
            if not o:
                s += SCORE_ME[m]
            elif not m:
                s -= SCORE_OP[o]
        for r in range(6):
            v = g[r * 7 + 3]
            if v:
                s += 4 if v == me else -4
        return s

    def terminal(self, r):
        return 0 if r == 0 else (WIN if r == self.turn else -WIN)

    def note(self, c):
        return "column %d" % (c + 1)


# --- Mancala (Kalah): pits 0-5 near row (left to right), 6 near store (right), 7-12 far row (right to left),
#     13 far store (left) -------------------------------------------------------------------------------------
class Mancala:
    kind = "mancala"
    __slots__ = ("p", "turn", "plies")

    def __init__(self, p=None, turn=1, plies=0):
        self.p = p if p is not None else [4] * 6 + [0] + [4] * 6 + [0]
        self.turn, self.plies = turn, plies

    def moves(self):
        lo = 0 if self.turn == 1 else 7
        return [i for i in range(lo, lo + 6) if self.p[i]]

    def ordered(self):
        store = 6 if self.turn == 1 else 13
        return sorted(self.moves(), key=lambda i: (0 if self.p[i] == store - i else 1, -i))

    def apply(self, i):
        p = self.p[:]
        me = self.turn
        store, other = (6, 13) if me == 1 else (13, 6)
        n = p[i]
        p[i] = 0
        pos, seq = i, []
        while n:
            pos = (pos + 1) % 14
            if pos == other:
                continue
            p[pos] += 1
            seq.append(pos)
            n -= 1
        cap = None
        mine = range(0, 6) if me == 1 else range(7, 13)
        if pos in mine and p[pos] == 1 and p[12 - pos]:
            amt = p[pos] + p[12 - pos]
            cap = (pos, 12 - pos, amt, p[12 - pos])
            p[store] += amt
            p[pos] = p[12 - pos] = 0
        sweep = None
        if not any(p[0:6]) or not any(p[7:13]):
            sweep = (sum(p[0:6]), sum(p[7:13]))
            p[6] += sweep[0]
            p[13] += sweep[1]
            for k in list(range(0, 6)) + list(range(7, 13)):
                p[k] = 0
        extra = pos == store and sweep is None
        return Mancala(p, me if extra else 3 - me, self.plies + 1), dict(pit=i, seq=seq, cap=cap, sweep=sweep,
                                                                         extra=extra, before=self.p[:], side=me)

    def after(self, i):
        return self.apply(i)[0]

    def count(self, side):
        return self.p[6 if side == 1 else 13]

    def result(self):
        if any(self.p[0:6]) or any(self.p[7:13]):
            return None
        a, b = self.p[6], self.p[13]
        return 1 if a > b else 2 if b > a else 0

    def evaluate(self):
        p = self.p
        d = p[6] - p[13]
        side = sum(p[0:6]) - sum(p[7:13])
        s = 10 * d + side
        return s if self.turn == 1 else -s

    def terminal(self, r):
        d = (self.p[6] - self.p[13]) * (1 if self.turn == 1 else -1)
        return 0 if r == 0 else (WIN + d if r == self.turn else -WIN + d)

    def note(self, i):
        return "pit %d" % ((i if i < 6 else 12 - i) + 1)


RULES = {"turn": Turnstones, "draughts": Draughts, "four": Four, "mancala": Mancala}


# =============================================================================================
# The computer: negamax with alpha-beta, iterative deepening and a time cap; positions where the same side moves
# again (Mancala) keep the sign
# =============================================================================================
AI = {  # depth limit, seconds, chance of a careless move, how far below the best it may pick (score units)
    "turn": {"easy": dict(depth=1, time=0.3, blunder=0.3, slack=60), "normal": dict(depth=3, time=0.6, blunder=0.05, slack=12),
             "hard": dict(depth=8, time=1.1, blunder=0, slack=0)},
    "draughts": {"easy": dict(depth=1, time=0.3, blunder=0.3, slack=60), "normal": dict(depth=4, time=0.6, blunder=0.05, slack=10),
                 "hard": dict(depth=10, time=1.1, blunder=0, slack=0)},
    "four": {"easy": dict(depth=2, time=0.3, blunder=0.35, slack=40), "normal": dict(depth=4, time=0.6, blunder=0.04, slack=5),
             "hard": dict(depth=10, time=1.1, blunder=0, slack=0)},
    "mancala": {"easy": dict(depth=1, time=0.3, blunder=0.3, slack=40), "normal": dict(depth=4, time=0.6, blunder=0.05, slack=8),
                "hard": dict(depth=12, time=1.1, blunder=0, slack=0)},
}


class TimeUp(Exception):
    pass


class Search:
    def __init__(self, deadline, stop):
        self.deadline, self.stop, self.nodes = deadline, stop, 0

    def nega(self, s, depth, alpha, beta, ply):
        self.nodes += 1
        if not self.nodes & 127 and (time.time() > self.deadline or self.stop()):
            raise TimeUp
        r = s.result()
        if r is not None:
            v = s.terminal(r)
            return v - ply if v > WIN // 2 else v + ply if v < -WIN // 2 else v
        if depth <= 0:
            return s.evaluate()
        best = -INF
        turn = s.turn
        for m in s.ordered():
            c = s.after(m)
            if c.turn == turn:
                v = self.nega(c, depth - 1, alpha, beta, ply + 1)
            else:
                v = -self.nega(c, depth - 1, -beta, -alpha, ply + 1)
            if v > best:
                best = v
                if v > alpha:
                    alpha = v
                    if alpha >= beta:
                        break
        return best


def choose(state, diff, rnd=None, budget=None, stop=lambda: False):
    """The computer's move for the side to move. diff: easy / normal / hard."""
    rnd = rnd or random
    moves = state.ordered()
    if not moves:
        return None
    if len(moves) == 1:
        return moves[0]
    P = AI[state.kind][diff]
    if P["blunder"] and rnd.random() < P["blunder"]:
        return rnd.choice(moves)
    deadline = time.time() + (budget if budget is not None else P["time"] * AI_SCALE[0])
    exact = P["slack"] > 0
    order, scores = list(moves), None
    for depth in range(1, P["depth"] + 1):
        S = Search(deadline if depth > 1 else float("inf"), stop if depth > 1 else (lambda: False))
        try:
            sc, alpha = [], -INF
            for m in order:
                c = state.after(m)
                if c.turn == state.turn:
                    v = S.nega(c, depth - 1, -INF if exact else alpha, INF, 1)
                else:
                    v = -S.nega(c, depth - 1, -INF, INF if exact else -alpha, 1)
                sc.append((v, m))
                alpha = max(alpha, v)
        except TimeUp:
            break
        scores = sc
        order = [m for v, m in sorted(sc, key=lambda e: -e[0])]
        if max(v for v, m in sc) > WIN // 2 or stop():
            break
    best = max(v for v, m in scores)
    if exact:
        ok = [m for v, m in scores if v >= best - P["slack"] and (best < WIN // 2 or v > WIN // 2)]
        return rnd.choice(ok)
    return next(m for v, m in scores if v == best)


class Thinker:
    """Runs choose() in a thread so the table keeps moving; a newer start() or cancel() drops an old answer."""

    def __init__(self, sync=False):
        self.gen = 0
        self.result = None           # (purpose, move, gen)
        self.busy = None             # purpose being thought about
        self.sync = sync

    def start(self, state, diff, purpose, seed=None, budget=None):
        self.gen += 1
        g = self.gen
        self.result, self.busy = None, purpose
        rnd = random.Random(seed)

        def run():
            try:
                m = choose(state, diff, rnd, budget, stop=lambda: self.gen != g)
            except Exception:        # never take the table down: fall back to any legal move
                ms = state.moves()
                m = rnd.choice(ms) if ms else None
            if self.gen == g:
                self.result, self.busy = (purpose, m), None
        if self.sync:
            run()
        else:
            threading.Thread(target=run, daemon=True).start()

    def cancel(self):
        self.gen += 1
        self.result, self.busy = None, None

    def take(self, purpose):
        if self.result and self.result[0] == purpose:
            r, self.result = self.result[1], None
            return r, True
        return None, False


# =============================================================================================
# Pixel art at any size: shaded discs (stones, men, kings, tokens, seeds) made per pixel and kept per size
# =============================================================================================
def _norm(v):
    n = math.sqrt(sum(a * a for a in v))
    return tuple(a / n for a in v)


LIGHT = _norm((-0.45, -0.62, 0.66))
HALF = _norm((LIGHT[0], LIGHT[1], LIGHT[2] + 1.0))
GOLD = (236, 190, 84)
SPEC = (255, 248, 230)
_SPR = {}


def _disc_px(style, x, y, d2, base, R):
    d = math.sqrt(d2)
    if style in ("stone", "seed"):
        k = 0.7 if style == "stone" else 0.95
        nz = math.sqrt(max(0.0, 1.0 - d2))
        n = _norm((x * k, y * k, nz + 0.25))
        gloss = 0.75 if style == "stone" else 0.5
    else:
        edge = 0.74
        if d < edge:
            n = (0.0, 0.0, 1.0)
        else:
            t = (d - edge) / (1 - edge)
            n = _norm((x / d * t * 0.95, y / d * t * 0.95, 1.0 - t * 0.55))
        gloss = 0.45
    lam = max(0.0, n[0] * LIGHT[0] + n[1] * LIGHT[1] + n[2] * LIGHT[2])
    sp = max(0.0, n[0] * HALF[0] + n[1] * HALF[1] + n[2] * HALF[2]) ** 26 * gloss
    k = 0.26 + 0.92 * lam
    c = (base[0] * k + SPEC[0] * sp, base[1] * k + SPEC[1] * sp, base[2] * k + SPEC[2] * sp)
    if R >= 4:
        if style in ("man", "king") and (0.5 < d < 0.57 or 0.78 < d < 0.82):
            c = (c[0] * 0.7, c[1] * 0.7, c[2] * 0.7)                      # the turned grooves of a draughtsman
        elif style == "token" and 0.5 < d < 0.6:
            c = (c[0] * 1.18 + 10, c[1] * 1.18 + 10, c[2] * 1.18 + 10)    # an embossed ring on a disc
    if style == "king":
        g = None
        if R >= 4.5:
            if 0.02 <= y <= 0.3 and abs(x) <= 0.46:
                g = 1.0 if y > 0.06 else 1.15
            else:
                for px, tip in ((-0.36, -0.36), (0.0, -0.48), (0.36, -0.36)):
                    if tip <= y <= 0.04 and abs(x - px) <= 0.16 * (y - tip) / (0.04 - tip):
                        g = 0.9 + (0.04 - y)
                if (x + 0.36) ** 2 + (y + 0.42) ** 2 < 0.006 or x * x + (y + 0.54) ** 2 < 0.006 or \
                        (x - 0.36) ** 2 + (y + 0.42) ** 2 < 0.006:
                    g = 1.35
        elif d < 0.4:
            g = 1.1
        if g is not None:
            c = (GOLD[0] * g, GOLD[1] * g, GOLD[2] * g)
            if R >= 4.5 and 0.02 <= y <= 0.3 and abs(x) <= 0.46 and abs(x) % 0.3 < 0.08:
                c = (220, 60, 70)                                            # jewels on the band
    if d > 1.0 - 1.0 / max(1.0, R):
        c = (c[0] * 0.62, c[1] * 0.62, c[2] * 0.62)                          # a dark edge keeps it round
    return (min(255, int(c[0])), min(255, int(c[1])), min(255, int(c[2])))


def sprite(style, r, base, sx=1.0, edge=None):
    """A shaded disc of radius r pixels (sx < 1 squeezes it sideways: a stone turning over). Returns
    (rows [(dy, dx0, colours)], shadow [(dx, dy)]) around the centre pixel corner."""
    key = (style, round(r * 4), base, round(sx * 20), edge)
    s = _SPR.get(key)
    if s is not None:
        return s
    if len(_SPR) > 3000:
        _SPR.clear()
    R = max(0.5, r)
    if R < 1.05:
        rows = [(-1, -1, [base])] if R < 0.8 else [(-1, -1, [base, shade(base, 0.8)]), (0, -1, [shade(base, 0.9), shade(base, 0.6)])]
        s = (rows, [(0, 0)] if R >= 0.8 else [])
        _SPR[key] = s
        return s
    Ri = int(math.ceil(R)) + 1
    Rx = max(0.3, R * sx)
    inside = set()
    rows = []
    for j in range(-Ri, Ri):
        y = (j + 0.5) / R
        cols, x0 = [], None
        for i in range(-Ri, Ri):
            x = (i + 0.5) / Rx
            d2 = x * x + y * y
            if d2 <= 1.0:
                if x0 is None:
                    x0 = i
                c = _disc_px(style, x * sx, y, min(1.0, (x * sx) ** 2 + y * y) if sx < 1 else d2, base, R)
                if edge is not None and sx < 0.999:
                    c = mix(c, edge, clamp((abs(x) - 1 + 0.9 * (1 - sx)) / 0.5, 0, 1) * (1 - sx))
                cols.append(c)
                inside.add((i, j))
        if cols:
            rows.append((j, x0, cols))
    off = max(1, int(round(R * 0.2)))
    shadow = sorted({(i + off, j + off) for i, j in inside} - inside)
    s = (rows, shadow)
    _SPR[key] = s
    return s


def blit(cv, spr, cx, cy, mask=None, shadow=True):
    rows, sh = spr
    ix, iy = int(math.floor(cx + 0.5)), int(math.floor(cy + 0.5))
    W, H, px = cv.W, cv.H, cv.px
    if shadow:
        for dx, dy in sh:
            x, y = ix + dx, iy + dy
            if 0 <= x < W and 0 <= y < H and (mask is None or mask(x, y)):
                c = px[y][x]
                px[y][x] = (c[0] * 5 // 10, c[1] * 5 // 10, c[2] * 5 // 10)
    for dy, dx0, cols in rows:
        y = iy + dy
        if not 0 <= y < H:
            continue
        x0 = ix + dx0
        if mask is not None:
            for k, c in enumerate(cols):
                x = x0 + k
                if 0 <= x < W and mask(x, y):
                    px[y][x] = c
            continue
        a, b = max(0, x0), min(W, x0 + len(cols))
        if b > a:
            px[y][a:b] = cols[a - x0:b - x0]


def ring(cv, cx, cy, r, c, th=1.0, k=1.0):
    """A circle outline th pixels wide; k < 1 blends it into what is underneath."""
    W, H, px = cv.W, cv.H, cv.px
    th = max(1.0, th)
    lo, hi = r - 0.5, r + th - 0.5
    ro = int(hi + 1.5)
    for y in range(int(cy) - ro, int(cy) + ro + 1):
        if not 0 <= y < H:
            continue
        dy = (y + 0.5 - cy) ** 2
        row = px[y]
        for x in range(max(0, int(cx) - ro), min(W, int(cx) + ro + 1)):
            d = math.sqrt((x + 0.5 - cx) ** 2 + dy)
            if lo <= d <= hi:
                row[x] = c if k >= 1 else mix(row[x], c, k)


def tint(cv, x, y, w, h, c, k):
    W, H, px = cv.W, cv.H, cv.px
    for yy in range(max(0, int(y)), min(H, int(y + h))):
        row = px[yy]
        for xx in range(max(0, int(x)), min(W, int(x + w))):
            row[xx] = mix(row[xx], c, k)


def outline(cv, x, y, w, h, c, th=1):
    for t in range(th):
        cv.frame(x + t, y + t, w - 2 * t, h - 2 * t, c)


# =============================================================================================
# The table: oak planks under a lantern, the carved boards, a mug and a candle (drawn once per window size)
# =============================================================================================
def _hash01(x, y, s=0):
    h = (x * 374761393 + y * 668265263 + s * 2147483647) & 0xFFFFFFFF
    h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
    return (h & 0xFFFF) / 65535.0


def wood(x, y, base, seed, along="x", ring_k=1.0):
    u, v = (x, y) if along == "x" else (y, x)
    w = math.sin(v * 0.42 * ring_k + 1.9 * math.sin(u * 0.029 + seed) + seed * 2.1)
    w2 = math.sin(v * 1.63 + u * 0.06 + seed * 3.3)
    k = 0.9 + 0.075 * w + 0.03 * w2 + 0.035 * (_hash01(int(u) // 5, int(v), int(seed * 10)) - 0.5)
    return (base[0] * k, base[1] * k, base[2] * k)


class Layout:
    pass


_LAYOUTS = {}
PLANKS = [(122, 78, 44), (112, 70, 40), (130, 84, 48), (116, 74, 42), (126, 80, 46), (108, 68, 38)]


def light_at(L, x, y):
    d = math.hypot((x - L.W * 0.5) / (L.W * 0.8), (y + L.H * 0.35) / (L.H * 1.15))
    return clamp(1.42 - d * 0.92, 0.42, 1.22)


def lit(c, k):
    return (min(255, int(c[0] * k)), min(255, int(c[1] * k * 0.97)), min(255, int(c[2] * k * 0.9)))


_TABLES = {}


def build_table(L):
    W, H = L.W, L.H
    got = _TABLES.get((W, H))
    if got is not None:
        L.bg = [r[:] for r in got]
        return
    ph = max(5, H // 5)
    bg = []
    for y in range(H):
        p = y // ph
        base = PLANKS[p % len(PLANKS)]
        row = []
        seam = y % ph == 0
        for x in range(W):
            if seam:
                c = (40, 24, 14)
            else:
                c = wood(x, y, base, p * 1.7 + 0.3)
                if y % ph == 1:
                    c = (c[0] * 0.8, c[1] * 0.8, c[2] * 0.8)
            row.append(lit(c, light_at(L, x, y)))
        bg.append(row)
    if len(_TABLES) > 6:
        _TABLES.clear()
    _TABLES[(W, H)] = bg
    L.bg = [r[:] for r in bg]


def darken(L, x, y, w, h, k):
    for yy in range(max(0, int(y)), min(L.H, int(y + h))):
        row = L.bg[yy]
        for xx in range(max(0, int(x)), min(L.W, int(x + w))):
            c = row[xx]
            row[xx] = (int(c[0] * k), int(c[1] * k), int(c[2] * k))


def soft_shadow(L, x, y, w, h, off):
    for i in range(off, 0, -1):
        darken(L, x + i, y + i, w, h, 0.86)


def paint(L, x, y, c):
    if 0 <= x < L.W and 0 <= y < L.H:
        L.bg[y][x] = lit(c, light_at(L, x, y))


def carved_frame(L, x, y, w, h, ft, base, seed):
    """A raised wooden frame with a bevel: light on the top and left, dark on the bottom and right."""
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            inner = x + ft <= xx < x + w - ft and y + ft <= yy < y + h - ft
            if inner:
                continue
            along = "x" if (yy < y + ft or yy >= y + h - ft) else "y"
            c = wood(xx, yy, base, seed, along)
            e = min(xx - x, yy - y, x + w - 1 - xx, y + h - 1 - yy)
            if e == 0:
                c = shade(c, 1.35) if (xx == x or yy == y) and not (xx == x + w - 1 or yy == y + h - 1) else shade(c, 0.5)
            elif ft >= 3 and e == ft - 1:
                c = shade(c, 0.55) if (xx <= x + ft - 1 or yy <= y + ft - 1) else shade(c, 1.3)
            paint(L, xx, yy, c)


def decor(L, bx, by, bw, bh, unit):
    """A pewter mug on the left and a candle on the right, where the table leaves room."""
    W, H = L.W, L.H
    free = bx
    L.candle = None
    if free < 9:
        return
    top, bot = L.top, L.bot
    mw = int(min(free - 4, max(5, unit * 1.5)))
    mh = int(min((bot - top) * 0.45, mw * 1.25))
    mx, my = max(2, (free - mw) // 2 - 1), bot - mh - max(2, (bot - top) // 8)
    if mw >= 5 and mh >= 5:
        soft_shadow(L, mx, my + mh - 2, mw + 2, 3, 2)
        ex = mw / 2.0
        for yy in range(my, my + mh):
            for xx in range(mx, mx + mw):
                t = (xx - mx + 0.5) / mw
                lam = 0.35 + 0.85 * math.sin(math.pi * t) ** 0.7 * (1.15 - t * 0.6)
                c = (150 * lam, 150 * lam, 162 * lam)
                if abs(t - 0.3) < 0.06:
                    c = shade(c, 1.4)
                band = (yy - my) / mh
                if 0.18 < band < 0.22 or 0.8 < band < 0.84:
                    c = shade(c, 0.6)
                paint(L, xx, yy, c)
        rh = max(1, mw // 5)                                 # the foam on top
        for yy in range(my - rh, my + rh):
            for xx in range(mx, mx + mw):
                if ((xx - mx - ex + 0.5) / ex) ** 2 + ((yy - my + 0.5) / max(1, rh)) ** 2 <= 1:
                    c = (238, 226, 196) if yy < my else (220, 204, 170)
                    c = shade(c, 1.0 - 0.1 * _hash01(xx, yy, 3))
                    paint(L, xx, yy, c)
        hr = max(2, mh // 3)                                 # the handle
        hx, hy = mx + mw, my + mh // 2 - hr // 2
        for yy in range(hy - hr // 2, hy + hr + hr // 2):
            for xx in range(hx - 1, hx + hr + 1):
                d = math.hypot((xx - hx + 0.5) / max(1, hr), (yy - hy - hr / 2 + 0.5) / max(1, hr * 0.9))
                if 0.55 <= d <= 1.0:
                    paint(L, xx, yy, (120, 120, 132) if xx < hx + hr * 0.5 else (90, 90, 100))
    cw = int(min(free - 6, max(3, unit * 0.55)))
    ch = int(min((bot - top) * 0.4, cw * 3.2))
    cx = W - free // 2
    base = top + (bot - top) * 0.55 + ch / 2
    if cw >= 3 and ch >= 6:
        dw = cw * 2 + 2                                      # the brass dish
        dy0 = int(base)
        for yy in range(dy0 - 1, dy0 + max(2, cw // 2) + 1):
            for xx in range(int(cx - dw / 2), int(cx + dw / 2) + 1):
                d = ((xx + 0.5 - cx) / (dw / 2)) ** 2 + ((yy + 0.5 - dy0 - cw / 4) / max(1.0, cw / 2.5)) ** 2
                if d <= 1:
                    paint(L, xx, yy, shade((206, 160, 70), 0.75 + 0.5 * (1 - d) * (1 if yy <= dy0 else 0.6)))
        x0 = int(cx - cw / 2)
        for yy in range(int(base - ch), int(base)):
            for xx in range(x0, x0 + cw):
                t = (xx - x0 + 0.5) / cw
                lam = 0.55 + 0.6 * math.sin(math.pi * t)
                c = (236 * lam, 222 * lam, 190 * lam)
                if yy - (base - ch) < 1 + 2 * _hash01(xx, 7, 9) and t > 0.2:
                    c = shade(c, 1.1)                        # a drip of wax
                paint(L, xx, yy, c)
        fy = base - ch
        L.candle = (cx, fy, cw)
        rad = cw * 5.0                                       # the warm glow on the table around it
        for yy in range(int(fy - rad), int(fy + rad)):
            for xx in range(int(cx - rad), int(cx + rad)):
                if 0 <= xx < W and L.top <= yy < L.bot:
                    d = math.hypot(xx - cx, (yy - fy) * 1.2) / rad
                    if d < 1:
                        c = L.bg[yy][xx]
                        k = 1 + 0.35 * (1 - d) ** 2
                        L.bg[yy][xx] = (min(255, int(c[0] * k + 8 * (1 - d))), min(255, int(c[1] * k + 3 * (1 - d))),
                                        min(255, int(c[2] * k)))


def layout(kind, cols, rows, hud=True):
    key = (kind, cols, rows, hud)
    L = _LAYOUTS.get(key)
    if L is not None:
        return L
    if cols < 24 or rows < 10:
        raise ValueError("too small for the table")
    L = Layout()
    L.kind, L.cols, L.rows, L.W, L.H = kind, cols, rows, cols, rows * 2
    L.top, L.bot = (2, L.H - 2) if hud else (0, L.H)
    W, top, bot = L.W, L.top, L.bot
    ah = bot - top
    build_table(L)
    if kind in ("turn", "draughts"):
        s = int(min((W - 4) / 8.9, (ah - 1) / 8.9))
        if s < 2:
            raise ValueError("too small for the board")
        ft = max(1, int(s * 0.45 + 0.5))
        bw = 8 * s
        x0, y0 = (W - bw) // 2, top + (ah - bw) // 2
        L.s, L.ft, L.x0, L.y0 = s, ft, x0, y0
        bx, by, bwf = x0 - ft, y0 - ft, bw + 2 * ft
        soft_shadow(L, bx, by, bwf, bwf, max(1, ft // 2 + 1))
        carved_frame(L, bx, by, bwf, bwf, ft, (92, 56, 34), 4.2)
        for r in range(8):
            for c in range(8):
                sx, sy = x0 + c * s, y0 + r * s
                dark = (r + c) % 2 == 1
                for yy in range(sy, sy + s):
                    for xx in range(sx, sx + s):
                        if kind == "turn":
                            n = _hash01(xx, yy, 11)
                            col = (34 * (0.9 + 0.2 * n), 92 * (0.9 + 0.16 * n), 58 * (0.9 + 0.18 * n))
                            if s >= 4 and (xx == sx or yy == sy):
                                col = (18, 46, 30)
                            elif s >= 7 and (xx == sx + 1 or yy == sy + 1):
                                col = shade(col, 0.82)
                        else:
                            col = wood(xx, yy, (98, 58, 34) if dark else (214, 176, 122), r * 8 + c + 0.5,
                                       "x" if (r + c) % 4 < 2 else "y", 1.4)
                            if s >= 8 and (xx == sx or yy == sy or xx == sx + s - 1 or yy == sy + s - 1):
                                col = shade(col, 0.8)
                        paint(L, xx, yy, col)
        if kind == "turn" and s >= 6:
            for gx, gy in ((2, 2), (6, 2), (2, 6), (6, 6)):
                cx, cy = x0 + gx * s, y0 + gy * s
                rr = max(1.0, s * 0.08)
                for yy in range(int(cy - rr - 1), int(cy + rr + 1)):
                    for xx in range(int(cx - rr - 1), int(cx + rr + 1)):
                        if math.hypot(xx + 0.5 - cx, yy + 0.5 - cy) <= rr:
                            paint(L, xx, yy, (210, 176, 96))
        decor(L, bx, by, bwf, bwf, s)
        L.box = (bx, by, bwf, bwf)
    elif kind == "four":
        s = int(min((W - 4) / 7.8, (ah - 1) / 7.9))
        if s < 2:
            raise ValueError("too small for the rack")
        ft = max(1, int(s * 0.35 + 0.5))
        rw, rh = 7 * s + 2 * ft, 6 * s + 2 * ft
        total = s + rh + ft
        rx = (W - rw) // 2
        ry = top + (ah - total) // 2 + s
        L.s, L.ft, L.x0, L.y0 = s, ft, rx + ft, ry + ft
        L.hover_y = ry - s // 2 - 1
        L.rack = (rx, ry, rw, rh)
        hr = s * 0.42
        L.hr = hr
        soft_shadow(L, rx, ry, rw, rh + ft, max(1, ft))
        for yy in range(ry, ry + rh):
            for xx in range(rx, rx + rw):
                c = wood(xx, yy, (176, 120, 66), 2.7, "y", 0.9)
                e = min(xx - rx, yy - ry, rx + rw - 1 - xx, ry + rh - 1 - yy)
                if e == 0:
                    c = shade(c, 1.3 if xx == rx or yy == ry else 0.55)
                paint(L, xx, yy, c)
        L.mask = {}
        for yy in range(ry, ry + rh):
            L.mask[yy] = bytearray(W)
        for r in range(6):
            for c in range(7):
                cx, cy = L.x0 + c * s + s / 2, L.y0 + r * s + s / 2
                for yy in range(int(cy - hr - 1), int(cy + hr + 2)):
                    for xx in range(int(cx - hr - 1), int(cx + hr + 2)):
                        dx, dy = xx + 0.5 - cx, yy + 0.5 - cy
                        d = math.hypot(dx, dy) / hr
                        if d <= 1:
                            k = 0.55 + 0.45 * clamp((dx + dy) / (hr * 1.4) + 0.4, 0, 1)
                            col = (36 * k, 24 * k, 16 * k)
                            if d > 0.86:
                                col = (196, 148, 92) if dx + dy > 0 else (70, 44, 26)
                            paint(L, xx, yy, col)
                            if yy in L.mask and 0 <= xx < W and d <= 0.97:
                                L.mask[yy][xx] = 1
        fw = max(2, s)
        for fx in (rx + rw // 6 - fw // 2, rx + rw * 5 // 6 - fw // 2):    # two feet
            for yy in range(ry + rh, ry + rh + ft + 1):
                for xx in range(fx - (yy - ry - rh), fx + fw + (yy - ry - rh)):
                    paint(L, xx, yy, shade(wood(xx, yy, (150, 100, 56), 5.1), 0.8))
        decor(L, rx, ry, rw, rh, s)
        L.box = (rx, ry, rw, rh)
    else:
        u = int(min((W - 4) / 8.7, (ah - 9) / 2.5))
        if u < 3:
            raise ValueError("too small for the board")
        ft = max(1, int(u * 0.25 + 0.5))
        bw, bh = 8 * u + 2 * ft, 2 * u + 2 * ft
        bx, by = (W - bw) // 2, top + (ah - bh) // 2
        L.u, L.ft, L.x0, L.y0 = u, ft, bx + ft, by + ft
        L.box = (bx, by, bw, bh)
        soft_shadow(L, bx, by, bw, bh, max(1, ft))
        cr = max(1, u * 0.35)
        for yy in range(by, by + bh):
            for xx in range(bx, bx + bw):
                ex = max(0, max(bx + cr - xx - 0.5, xx + 0.5 - (bx + bw - cr)))
                ey = max(0, max(by + cr - yy - 0.5, yy + 0.5 - (by + bh - cr)))
                if ex * ex + ey * ey > cr * cr:
                    continue
                c = wood(xx, yy, (104, 64, 38), 6.4, "x", 0.8)
                if yy - by < 1 or xx - bx < 1:
                    c = shade(c, 1.3)
                elif by + bh - 1 - yy < 1 or bx + bw - 1 - xx < 1:
                    c = shade(c, 0.55)
                paint(L, xx, yy, c)
        L.pits = {}
        pr = u * 0.41
        for i in range(14):
            if i < 6:
                cx, cy, rx_, ry_ = L.x0 + u * (1.5 + i), L.y0 + u * 1.5, pr, pr
            elif i == 6:
                cx, cy, rx_, ry_ = L.x0 + u * 7.5, L.y0 + u, pr, u * 0.9
            elif i < 13:
                cx, cy, rx_, ry_ = L.x0 + u * (1.5 + 12 - i), L.y0 + u * 0.5, pr, pr
            else:
                cx, cy, rx_, ry_ = L.x0 + u * 0.5, L.y0 + u, pr, u * 0.9
            L.pits[i] = (cx, cy, rx_, ry_)
            for yy in range(int(cy - ry_ - 1), int(cy + ry_ + 2)):
                for xx in range(int(cx - rx_ - 1), int(cx + rx_ + 2)):
                    ex, ey = (xx + 0.5 - cx) / rx_, (yy + 0.5 - cy) / ry_
                    d2 = ex * ex + ey * ey
                    if d2 <= 1:
                        n = _norm((-ex * 0.75, -ey * 0.75, math.sqrt(max(0.0, 1 - d2)) + 0.3))
                        lam = max(0.0, n[0] * LIGHT[0] + n[1] * LIGHT[1] + n[2] * LIGHT[2])
                        c = wood(xx, yy, (88, 52, 30), 9.1 + i, "x", 1.6)
                        c = shade(c, 0.45 + 0.75 * lam)
                        if d2 > 0.85 and u >= 6:
                            c = shade(c, 1.25 if ex + ey > 0 else 0.6)
                        paint(L, xx, yy, c)
        sr = max(0.5, u * 0.09)
        L.sr = sr
        L.seedpos = {}
        for i, (cx, cy, rx_, ry_) in L.pits.items():
            pos, k, layer = [], 0, 0
            cap = 48
            while len(pos) < cap:
                rad = sr * 1.05 * math.sqrt(k + 0.4) * 1.9 / min(rx_, ry_)
                if rad > 1 - sr * 1.1 / min(rx_, ry_) or rad > 0.95:
                    k, layer = 0, layer + 1
                    if layer > 6:
                        break
                    continue
                a = k * 2.39996 + layer * 1.3
                pos.append((math.cos(a) * rad * rx_ + layer * 0.35 * sr, math.sin(a) * rad * ry_ - layer * sr * 0.7, layer))
                k += 1
            while len(pos) < cap:
                pos.append(pos[len(pos) % max(1, len(pos))])
            L.seedpos[i] = pos
        decor(L, bx, by, bw, bh, u)
    if len(_LAYOUTS) > 16:
        _LAYOUTS.clear()
    _LAYOUTS[key] = L
    return L


def hit(L, px, py):
    """The cell under a pixel: (c, r) on the 8x8 boards, a column, or a pit; None elsewhere."""
    if L.kind in ("turn", "draughts"):
        c, r = (px - L.x0) // L.s, (py - L.y0) // L.s
        return (c, r) if 0 <= c < 8 and 0 <= r < 8 else None
    if L.kind == "four":
        c = (px - L.x0) // L.s
        return c if 0 <= c < 7 and L.hover_y - L.s <= py < L.y0 + 6 * L.s + L.ft else None
    best = None
    for i, (cx, cy, rx_, ry_) in L.pits.items():
        d = ((px + 0.5 - cx) / (rx_ + 1)) ** 2 + ((py + 0.5 - cy) / (ry_ + 1)) ** 2
        if d <= 1.2 and (best is None or d < best[0]):
            best = (d, i)
    return best[1] if best else None


# =============================================================================================
# A game at the table: the position, who plays which side, the animation of the last move, cursors, hints, undo
# =============================================================================================
STONE = {1: (44, 36, 34), 2: (236, 226, 200)}
STONE_EDGE = (120, 90, 60)
MAN = {1: (40, 34, 32), 2: (172, 44, 40)}
TOKEN = {1: (204, 112, 58), 2: (168, 176, 188)}
SEEDS = [(196, 66, 54), (64, 146, 98), (72, 100, 176), (226, 202, 150), (210, 156, 62), (126, 116, 140)]
CHIP = {"turn": {1: (52, 44, 42), 2: (232, 222, 196)}, "draughts": {1: (52, 44, 42), 2: (176, 50, 46)},
        "four": {1: (206, 118, 64), 2: (172, 180, 192)}, "mancala": {1: (226, 170, 84), 2: (96, 178, 168)}}
CURSOR = (255, 220, 120)
HINT = (130, 236, 210)
HUD_BG, HUD_FG = (18, 12, 10), (226, 214, 196)
DEFAULT_CURSOR = {"turn": (2, 3), "draughts": (2, 5), "four": 3, "mancala": 2}


def chip_text(c):
    return (16, 12, 10) if c[0] * 3 + c[1] * 6 + c[2] > 1200 else (240, 232, 220)


class Table:
    def __init__(self, kind, players, seed=None, demo=False, sync=False, names=None):
        self.kind = kind
        self.players = [None] + list(players)     # per side: "human", "lan" or a difficulty
        self.rnd = random.Random(seed)
        self.demo = demo
        self.names = names
        self.state = RULES[kind]()
        self.history = []
        self.anim = None
        self.last = None
        c0 = DEFAULT_CURSOR[kind]
        self.cursor = {1: c0, 2: (5, 2) if kind == "draughts" else c0}
        self.part = {1: [], 2: []}
        self.hint = None
        self.msg, self.msg_until = "", 0.0
        self.result = None
        self.over_t = 0.0
        self.t = 0.0
        self.paused = self.help = False
        self.thinker = Thinker(sync)
        self.wait = 0.0
        self.pass_t = None
        self.new_armed = 0.0
        self.budget = 0.05 if demo else None

    # --- who is who ------------------------------------------------------------------------------
    def sfx(self, name, vol=1.0):
        if not self.demo:
            SND.play(name, vol=vol)

    def say(self, s, secs=2.5):
        self.msg, self.msg_until = s, self.t + secs

    def side_name(self, side):
        return SIDE_NAMES[self.kind][side - 1]

    def who(self, side):
        p = self.players[side]
        if p in DIFFS:
            return "computer %s" % p
        if self.names:
            return self.names[side - 1]
        humans = [s for s in (1, 2) if self.players[s] == "human"]
        return "you" if len(humans) == 1 else "player %d" % side

    def vs_computer(self):
        return any(p in DIFFS for p in self.players[1:]) and "human" in self.players[1:] and "lan" not in self.players[1:]

    def busy(self):
        return self.anim is not None or self.result is not None or self.paused

    # --- moving ----------------------------------------------------------------------------------
    def legal(self, m):
        return m in self.state.moves()

    def play(self, m):
        st = self.state
        if m not in st.moves():
            return False
        new, info = st.apply(m)
        self.history.append(st)
        self.state = new
        info["move"], info["side"] = m, st.turn
        self.last = info
        self.hint = None
        self.part = {1: [], 2: []}
        if self.thinker.busy == "hint" or (self.thinker.result and self.thinker.result[0] == "hint"):
            self.thinker.cancel()
        self.anim = make_anim(self.kind, info, self)
        self.step_anim(0.0)
        return True

    def step_anim(self, dt):
        a = self.anim
        if a is None:
            return
        a["t"] += dt
        while a["ev"] and a["ev"][0][0] <= a["t"]:
            _, name, vol = a["ev"].pop(0)
            self.sfx(name, vol)
        if a["t"] >= a["dur"]:
            self.anim = None
            r = self.state.result()
            if r is not None and self.result is None:
                self.result = r
                self.over_t = self.t
                humans = [s for s in (1, 2) if self.players[s] in ("human", "lan")]
                if r == 0:
                    self.sfx("draw")
                elif humans and len(humans) == 1 and r not in humans:
                    self.sfx("lose")
                else:
                    self.sfx("win")

    def update(self, dt):
        if self.paused:
            return
        self.t += dt
        if self.anim:
            self.step_anim(dt)
            return
        if self.result is not None:
            return
        st = self.state
        side = st.turn
        who = self.players[side]
        moves = st.moves()
        if not moves:
            return
        if moves == ["pass"]:
            if self.pass_t is None:
                self.pass_t = self.t + (0.8 if self.demo else 1.6)
                self.say("%s has no move and passes" % self.side_name(side), 2.0)
                self.sfx("pass")
            elif self.t >= self.pass_t:
                self.pass_t = None
                self.play("pass")
            return
        if who in DIFFS:
            th = self.thinker
            if th.busy != "move" and not (th.result and th.result[0] == "move"):
                th.start(st, who, "move", seed=self.rnd.random(), budget=self.budget)
                self.wait = self.t + (0.15 if self.demo else 0.45)
            if self.t >= self.wait:
                m, ok = th.take("move")
                if ok and m is not None:
                    self.play(m)
        else:
            m, ok = self.thinker.take("hint")
            if ok and m is not None:
                self.hint = (m, self.t + 8)
                self.sfx("hint")
                self.say("hint: %s" % self.state.note(m), 4)

    def ask_hint(self):
        st = self.state
        if self.busy() or self.players[st.turn] in DIFFS or st.moves() in ([], ["pass"]):
            return False
        self.thinker.start(st, "hard", "hint", seed=self.rnd.random(), budget=0.7 * AI_SCALE[0])
        self.say("thinking about a hint ...", 3)
        return True

    def undo(self):
        if "lan" in self.players[1:] or not self.history or self.demo:
            self.sfx("nope")
            return False
        self.thinker.cancel()
        self.anim = None
        self.result = None
        self.pass_t = None
        self.hint = None
        self.part = {1: [], 2: []}
        if any(p in DIFFS for p in self.players[1:]):
            while self.history:
                st = self.history.pop()
                self.state = st
                if self.players[st.turn] == "human" and st.moves() != ["pass"]:
                    break
        else:
            self.state = self.history.pop()
        self.last = None
        self.sfx("undo")
        self.say("move taken back", 1.5)
        return True

    # --- the players' keys -----------------------------------------------------------------------
    def key(self, side, k):
        """Cursor keys and Enter for one side (in hot-seat play the side to move). True if the key was used."""
        kind = self.kind
        d = {"left": (-1, 0), "a": (-1, 0), "right": (1, 0), "d": (1, 0), "up": (0, -1), "w": (0, -1),
             "down": (0, 1), "s": (0, 1)}.get(k)
        if d:
            c = self.cursor[side]
            if kind in ("turn", "draughts"):
                self.cursor[side] = ((c[0] + d[0]) % 8, (c[1] + d[1]) % 8)
            elif kind == "four":
                self.cursor[side] = (c + d[0]) % 7
            else:
                self.cursor[side] = (c + d[0]) % 6
            self.sfx("cursor", 0.6)
            return True
        if k in ("enter", " "):
            self.activate(side, self.cursor[side])
            return True
        if k == "backspace" and kind == "draughts":
            self.part[side] = []
            return True
        if k.isdigit() and len(k) == 1:
            n = int(k) - 1
            if kind == "four" and 0 <= n < 7:
                self.cursor[side] = n
                self.activate(side, n)
                return True
            if kind == "mancala" and 0 <= n < 6:
                self.cursor[side] = n
                self.activate(side, n)
                return True
        return False

    def click(self, side, cell, press):
        """The mouse over a cell (cursor follows); press: a click there."""
        if cell is None:
            return
        if self.kind == "mancala":
            pit = cell
            if pit in (6, 13):
                return
            col = pit if pit < 6 else 12 - pit
            mine = pit < 6 if side == 1 else pit > 6
            if mine:
                self.cursor[side] = col
            if press:
                if not mine:
                    self.nope(side, "those pits are the other side's")
                else:
                    self.activate(side, col)
            return
        self.cursor[side] = cell
        if press:
            self.activate(side, cell)

    def nope(self, side, why):
        self.sfx("nope")
        self.say(why, 1.8)

    def activate(self, side, cell):
        st = self.state
        if self.result is not None:
            return
        if st.turn != side:
            self.nope(side, "wait - %s is to move" % self.side_name(st.turn))
            return
        if self.anim or self.players[side] in DIFFS:
            return
        moves = st.moves()
        if moves == ["pass"]:
            return
        kind = self.kind
        if kind == "turn":
            sq = cell[1] * 8 + cell[0]
            if sq in moves:
                self.play(sq)
            else:
                self.nope(side, "no stones would turn there" if not st.b[sq] else "that square is taken")
        elif kind == "four":
            if cell in moves:
                self.play(cell)
            else:
                self.nope(side, "that column is full")
        elif kind == "mancala":
            pit = cell if side == 1 else 12 - cell
            if pit in moves:
                self.play(pit)
            else:
                self.nope(side, "that pit is empty")
        else:
            self.draughts_pick(side, cell[1] * 8 + cell[0])

    def draughts_pick(self, side, sq):
        st = self.state
        moves = st.moves()
        part = self.part[side]
        v = st.b[sq]
        if v and dside(v) == side and (not part or sq != part[0] or len(part) > 1):
            if any(m[0][0] == sq for m in moves):
                self.part[side] = [sq]
                self.sfx("cursor")
            elif any(m[1] for m in moves):
                self.nope(side, "you must jump - another man can take")
            else:
                self.nope(side, "that man cannot move")
            return
        if part and sq == part[0] and len(part) == 1:
            self.part[side] = []
            return
        if not part:
            self.nope(side, "pick one of your men first")
            return
        n = len(part)
        cand = [m for m in moves if list(m[0][:n]) == part and len(m[0]) > n and m[0][n] == sq]
        if not cand:
            self.nope(side, "it cannot go there")
            return
        part = part + [sq]
        done = [m for m in cand if list(m[0]) == part]
        if done and len(cand) == 1:
            self.play(done[0])
        elif done and all(len(m[0]) == len(part) for m in cand):
            self.play(done[0])
        else:
            self.part[side] = part
            self.sfx("jump", 0.5)
            self.say("go on jumping", 1.5)


def make_anim(kind, info, tb):
    ev = []
    if kind == "turn":
        if info.get("pass_"):
            return dict(t=0.0, dur=0.0, ev=[], info=info)
        n = len(info["flips"])
        ev.append((0.0, "place", 1.0))
        for i in range(n):
            ev.append((0.16 + i * 0.07, "flip", 0.8))
        dur = 0.16 + n * 0.07 + 0.24
    elif kind == "draughts":
        segs = len(info["path"]) - 1
        jump = bool(info["caps"])
        for i in range(segs):
            ev.append((i * 0.24, "jump" if jump else "slide", 0.8))
            if jump:
                ev.append((i * 0.24 + 0.14, "take", 0.9))
        ev.append((segs * 0.24, "place", 0.8))
        dur = segs * 0.24 + 0.12
        if info["crowned"]:
            ev.append((dur, "crown", 1.0))
            dur += 0.35
    elif kind == "four":
        fall = math.sqrt(2 * (info["row"] + 1) / 70.0)
        info["fall"] = fall
        ev = [(0.0, "drop", 0.8), (fall, "land", 1.0)]
        dur = fall + 0.18
    else:
        seq = info["seq"]
        ev.append((0.0, "seed", 1.0))
        step = 0.13
        for i, p in enumerate(seq):
            ev.append((0.18 + i * step, "store" if p in (6, 13) else "seed", 0.9))
        dur = 0.18 + len(seq) * step + 0.15
        info["sown_at"] = dur
        if info["cap"]:
            ev.append((dur, "grab", 1.0))
            dur += 0.55
        if info["sweep"]:
            ev.append((dur, "store", 1.0))
            dur += 0.7
        info["end_at"] = dur
        dur += 0.05
    ev.sort()
    return dict(t=0.0, dur=dur, ev=ev, info=info)


# =============================================================================================
# Drawing a game
# =============================================================================================
def candle(cv, L, t):
    if not L.candle:
        return
    cx, fy, cw = L.candle
    fl = 0.85 + 0.1 * math.sin(t * 13.1) + 0.06 * math.sin(t * 29.7 + 1.3)
    sway = 0.18 * cw * math.sin(t * 3.7) * math.sin(t * 1.3)
    fh, fw = cw * 1.6 * fl, max(1.0, cw * 0.42)
    for yy in range(int(fy - fh - 1), int(fy) + 1):
        k = (fy - yy) / max(1.0, fh)                      # 0 at the wick, 1 at the tip
        if not 0 <= k <= 1:
            continue
        half = fw * math.sin(math.pi * min(1.0, k * 1.15 + 0.08)) * (1.0 - k * 0.45)
        cxx = cx + sway * k * k
        for xx in range(int(cxx - half - 1), int(cxx + half + 2)):
            d = abs(xx + 0.5 - cxx) / max(0.5, half)
            if d <= 1:
                c = mix((255, 250, 220), (255, 156, 40), clamp(d * 0.8 + k * 0.7, 0, 1))
                if k < 0.18 and d < 0.5:
                    c = (120, 150, 255) if cw >= 6 else c
                cv.set(xx, yy, c)
    cv.set(cx, fy, (40, 30, 24))


def active_side(tb, viewer):
    """The side whose cursor and choices are shown."""
    if viewer:
        return viewer
    s = tb.state.turn
    if tb.players[s] in ("human", "lan"):
        return s
    for s2 in (1, 2):
        if tb.players[s2] == "human":
            return s2
    return None


def last_mark(cv, x, y, s):
    """The squares of the last move: a soft amber line just inside the square."""
    m = 1 if s >= 6 else 0
    th = max(1, s // 14)
    W, H, px = cv.W, cv.H, cv.px
    for t in range(th):
        x0, y0, x1, y1 = x + m + t, y + m + t, x + s - 1 - m - t, y + s - 1 - m - t
        for xx in range(x0, x1 + 1):
            for yy in (y0, y1):
                if 0 <= xx < W and 0 <= yy < H:
                    px[yy][xx] = mix(px[yy][xx], (240, 190, 80), 0.55)
        for yy in range(y0 + 1, y1):
            for xx in (x0, x1):
                if 0 <= xx < W and 0 <= yy < H:
                    px[yy][xx] = mix(px[yy][xx], (240, 190, 80), 0.55)


def pulse(t, a=0.55, b=1.0, f=4.0):
    return a + (b - a) * (0.5 + 0.5 * math.sin(t * f))


def draw_turn(cv, tb, L, viewer):
    s, x0, y0 = L.s, L.x0, L.y0
    st, a = tb.state, tb.anim
    info = a["info"] if a else None
    side = active_side(tb, viewer)
    mine = side == st.turn and not a and tb.result is None
    if mine and st.moves() != ["pass"]:
        dr = max(0.6, s * 0.1)
        for m in st.moves():
            cx, cy = x0 + (m % 8) * s + s / 2, y0 + (m // 8) * s + s / 2
            blit(cv, sprite("stone", dr, mix(STONE[side], (20, 60, 40), 0.45)), cx, cy, shadow=False)
    if tb.last and not tb.last.get("pass_") and tb.last.get("sq") is not None:
        m = tb.last["sq"]
        last_mark(cv, x0 + (m % 8) * s, y0 + (m // 8) * s, s)
    r = s * 0.42
    flips = {}
    if info and not info.get("pass_"):
        for i, sq in enumerate(info["flips"]):
            flips[sq] = 0.16 + i * 0.07
    for sq in range(64):
        v = st.b[sq]
        if not v:
            continue
        cx, cy = x0 + (sq % 8) * s + s / 2, y0 + (sq // 8) * s + s / 2
        if info and sq == info.get("sq"):
            k = clamp(a["t"] / 0.14, 0, 1)
            blit(cv, sprite("stone", r * (0.55 + 0.45 * k), STONE[v]), cx, cy - (1 - k) * s * 0.3)
        elif sq in flips:
            p = clamp((a["t"] - flips[sq]) / 0.22, 0, 1)
            col = STONE[3 - v] if p < 0.5 else STONE[v]
            sx = max(0.08, abs(math.cos(p * math.pi)))
            lift = math.sin(p * math.pi) * s * 0.18
            blit(cv, sprite("stone", r, col, sx, STONE_EDGE), cx, cy - lift)
        else:
            blit(cv, sprite("stone", r, STONE[v]), cx, cy)
    if tb.last and tb.last.get("sq") is not None and not a and s >= 5:
        m = tb.last["sq"]
        cx, cy = x0 + (m % 8) * s + s / 2, y0 + (m // 8) * s + s / 2
        blit(cv, sprite("seed", max(0.6, s * 0.07), (230, 70, 60)), cx, cy, shadow=False)
    if tb.hint:
        m = tb.hint[0]
        if m != "pass":
            outline(cv, x0 + (m % 8) * s, y0 + (m // 8) * s, s, s, mix(HINT, (255, 255, 255), pulse(tb.t, 0, 0.5)), max(1, s // 9))
    if side:
        c, rr = tb.cursor[side]
        col = mix(CURSOR, (255, 255, 255), pulse(tb.t, 0, 0.4)) if mine else (150, 140, 120)
        outline(cv, x0 + c * s, y0 + rr * s, s, s, col, max(1, s // 8))


def draw_draughts(cv, tb, L, viewer):
    s, x0, y0 = L.s, L.x0, L.y0
    st, a = tb.state, tb.anim
    info = a["info"] if a else None
    side = active_side(tb, viewer)
    mine = side == st.turn and not a and tb.result is None

    def ctr(sq):
        return x0 + (sq % 8) * s + s / 2, y0 + (sq // 8) * s + s / 2
    if tb.last and not a:
        for sq in tb.last["path"]:
            last_mark(cv, x0 + (sq % 8) * s, y0 + (sq // 8) * s, s)
    moves = st.moves() if mine else []
    part = tb.part.get(side, []) if side else []
    if mine:
        if part:
            n = len(part)
            for sq in part:
                tint(cv, x0 + (sq % 8) * s, y0 + (sq // 8) * s, s, s, (240, 210, 110), 0.3)
            for m in moves:
                if list(m[0][:n]) == part and len(m[0]) > n:
                    cx, cy = ctr(m[0][n])
                    blit(cv, sprite("seed", max(0.6, s * 0.12), (240, 210, 110)), cx, cy, shadow=False)
        else:
            for sq in {m[0][0] for m in moves}:
                cx, cy = ctr(sq)
                ring(cv, cx, cy, s * 0.46, (240, 210, 110), 1, 0.55)
    r = s * 0.4
    moving = info["path"][-1] if info else None
    gone = set()
    for sq in range(64):
        v = st.b[sq]
        if v and sq != moving:
            cx, cy = ctr(sq)
            blit(cv, sprite("king" if v >= 3 else "man", r, MAN[dside(v)]), cx, cy)
    if info:
        path, caps = info["path"], info["caps"]
        segs = len(path) - 1
        t = min(a["t"], segs * 0.24)
        k = min(segs - 1, int(t / 0.24))
        f = clamp((t - k * 0.24) / 0.24, 0, 1)
        for i, c in enumerate(caps):                       # a taken man shrinks away once it is jumped
            q = clamp((a["t"] - (i * 0.24 + 0.14)) / 0.2, 0, 1)
            if q < 1:
                cx, cy = ctr(c)
                tv = info["taken"][i]
                blit(cv, sprite("king" if tv >= 3 else "man", r * (1 - q * 0.8), MAN[dside(tv)]), cx, cy)
        (ax, ay), (bx, by) = ctr(path[k]), ctr(path[k + 1])
        e = f * f * (3 - 2 * f)
        hop = math.sin(f * math.pi) * s * (0.45 if caps else 0.1)
        v = info["piece"]
        if info["crowned"] and a["t"] >= segs * 0.24:
            v += 2
        blit(cv, sprite("king" if v >= 3 else "man", r * (1 + hop / s * 0.4), MAN[dside(v)]), ax + (bx - ax) * e,
             ay + (by - ay) * e - hop)
    if tb.hint:
        for i, sq in enumerate(tb.hint[0][0]):
            outline(cv, x0 + (sq % 8) * s, y0 + (sq // 8) * s, s, s, mix(HINT, (255, 255, 255), pulse(tb.t, 0, 0.5)),
                    max(1, s // 10))
    if side:
        c, rr = tb.cursor[side]
        col = mix(CURSOR, (255, 255, 255), pulse(tb.t, 0, 0.4)) if mine else (150, 140, 120)
        outline(cv, x0 + c * s, y0 + rr * s, s, s, col, max(1, s // 8))


def draw_four(cv, tb, L, viewer):
    s, x0, y0 = L.s, L.x0, L.y0
    st, a = tb.state, tb.anim
    info = a["info"] if a else None
    side = active_side(tb, viewer)
    mine = side == st.turn and not a and tb.result is None
    r = L.hr * 0.93
    rx, ry, rw, rh = L.rack

    def visible(x, y):
        m = L.mask.get(y)
        return m is None and y < ry or (m is not None and m[x])
    falling = (info["row"] * 7 + info["col"]) if info else None
    for i in range(42):
        v = st.g[i]
        if v and i != falling:
            cx, cy = x0 + (i % 7) * s + s / 2, y0 + (i // 7) * s + s / 2
            blit(cv, sprite("token", r, TOKEN[v]), cx, cy, shadow=False)
    if info:
        c, row = info["col"], info["row"]
        cx = x0 + c * s + s / 2
        top = L.hover_y
        end = y0 + row * s + s / 2
        t = a["t"]
        if t < info["fall"]:
            y = top + (end - top) * (t / info["fall"]) ** 2
        else:
            q = clamp((t - info["fall"]) / 0.18, 0, 1)
            y = end - math.sin(q * math.pi) * s * 0.12
        blit(cv, sprite("token", r, TOKEN[info["side"]]), cx, y, mask=visible, shadow=False)
    if tb.last and not a:
        i = tb.last["row"] * 7 + tb.last["col"]
        ring(cv, x0 + (i % 7) * s + s / 2, y0 + (i // 7) * s + s / 2, r * 0.5, (255, 236, 170), 1, 0.6)
    if st.line and not a:
        for i in st.line:
            ring(cv, x0 + (i % 7) * s + s / 2, y0 + (i // 7) * s + s / 2, r + 0.5,
                 mix((255, 240, 160), (255, 255, 255), pulse(tb.t, 0, 1, 6)), max(1, s / 10))
    if tb.hint:
        c = tb.hint[0]
        hx = x0 + c * s + s / 2
        ring(cv, hx, L.hover_y, r * 0.8, mix(HINT, (255, 255, 255), pulse(tb.t, 0, 0.5)), max(1, s / 10))
    if side and tb.result is None:
        c = tb.cursor[side]
        cx = x0 + c * s + s / 2
        if mine:
            blit(cv, sprite("token", r, TOKEN[side]), cx, L.hover_y + math.sin(tb.t * 4) * s * 0.05)
        else:
            ring(cv, cx, L.hover_y, r * 0.6, (150, 140, 120), 1, 0.8)


def mancala_counts(tb):
    """The seeds shown in every pit right now (the sowing goes seed by seed) and the pit being reached."""
    st, a = tb.state, tb.anim
    if not a:
        return st.p, None
    info = a["info"]
    t = a["t"]
    if t >= info["end_at"]:
        return st.p, None
    p = info["before"][:]
    p[info["pit"]] = 0
    k = int((t - 0.18) / 0.13) + 1 if t >= 0.18 else 0
    seq = info["seq"]
    for j in range(min(k, len(seq))):
        p[seq[j]] += 1
    nxt = seq[k] if k < len(seq) else None
    if t >= info["sown_at"] and info["cap"]:
        pos, opp, amt, _ = info["cap"]
        store = 6 if info["side"] == 1 else 13
        p[pos] = p[opp] = 0
        p[store] += amt
    return p, nxt


def draw_mancala(cv, tb, L, viewer):
    st, a = tb.state, tb.anim
    side = active_side(tb, viewer)
    mine = side == st.turn and not a and tb.result is None
    p, nxt = mancala_counts(tb)
    sr = L.sr
    for i, (cx, cy, rx_, ry_) in L.pits.items():
        n = min(p[i], 48)
        pos = L.seedpos[i]
        for k in range(n):
            dx, dy, layer = pos[k]
            col = SEEDS[(k * 7 + i * 3) % 6]
            if layer:
                col = shade(col, 1.0 + 0.08 * layer)
            blit(cv, sprite("seed", sr, col), cx + dx, cy + dy, shadow=sr >= 1.5)
    if a and nxt is not None:
        cx, cy, rx_, ry_ = L.pits[nxt]
        info = a["info"]
        k = int((a["t"] - 0.18) / 0.13) + 1 if a["t"] >= 0.18 else 0
        left = len(info["seq"]) - k
        ring(cv, cx, cy, max(rx_, 1.5) + 0.5, (255, 230, 150), 1, 0.7)
        for j in range(min(left, 8)):                        # the handful still to sow, held above the pit
            blit(cv, sprite("seed", sr, SEEDS[j % 6]), cx + (j % 3 - 1) * sr * 1.6, cy - ry_ - sr * 2 - (j // 3) * sr * 1.4)
    if tb.last and not a:
        cx, cy, rx_, ry_ = L.pits[tb.last["pit"]]
        ring(cv, cx, cy, rx_ + 0.5, (230, 190, 90), 1, 0.45)
    if mine:
        for i in st.moves():
            cx, cy, rx_, ry_ = L.pits[i]
            ring(cv, cx, cy, rx_ + 0.5, (240, 210, 110), 1, 0.35)
    if tb.hint:
        cx, cy, rx_, ry_ = L.pits[tb.hint[0]]
        ring(cv, cx, cy, rx_ + 1, mix(HINT, (255, 255, 255), pulse(tb.t, 0, 0.5)), max(1, L.u / 12))
    if side and tb.result is None:
        col = tb.cursor[side]
        pit = col if side == 1 else 12 - col
        cx, cy, rx_, ry_ = L.pits[pit]
        ring(cv, cx, cy, rx_ + 1.2, mix(CURSOR, (255, 255, 255), pulse(tb.t, 0, 0.4)) if mine else (150, 140, 120),
             max(1, L.u / 9))
    # the counts beside every pit
    bx, by, bw, bh = L.box
    above, below = (by - 2) // 2, (by + bh + 1) // 2
    for i, (cx, cy, rx_, ry_) in L.pits.items():
        s = str(p[i])
        far = 7 <= i <= 13
        row = above if far else below
        if i == 6:
            row = above
        if 1 <= row < cv.rows - 1:
            hot = (i < 6 and st.turn == 1 or 7 <= i < 13 and st.turn == 2) and i in st.moves()
            fg = (255, 226, 150) if hot and not a else (214, 196, 170)
            if i in (6, 13):
                fg = CHIP["mancala"][1 if i == 6 else 2]
            cv.put(int(cx) - len(s) // 2, row, s, fg)
    if L.u >= 9:
        for i in (6, 13):
            cx, cy, rx_, ry_ = L.pits[i]
            if 1 <= below < cv.rows - 1:
                lab = "STORE"
                cv.put(int(cx) - len(lab) // 2, below, lab, shade(CHIP["mancala"][1 if i == 6 else 2], 0.8))


DRAW = {"turn": draw_turn, "draughts": draw_draughts, "four": draw_four, "mancala": draw_mancala}


def board_labels(cv, L):
    if L.kind in ("turn", "draughts") and L.s >= 4 and L.ft >= 3:
        rr = (L.y0 + 8 * L.s + 1) // 2
        if 2 * rr + 1 <= L.y0 + 8 * L.s + L.ft - 1 and rr < cv.rows - 1:
            for c in range(8):
                cv.put(L.x0 + c * L.s + L.s // 2, rr, "abcdefgh"[c], (226, 196, 140))
        x = L.x0 - (L.ft + 1) // 2
        for r in range(8):
            cv.put(x, (L.y0 + r * L.s + L.s // 2) // 2, str(8 - r), (226, 196, 140))
    elif L.kind == "four":
        rx, ry, rw, rh = L.rack
        rr = (ry + rh + L.ft + 2) // 2
        if rr < cv.rows - 1 and L.s >= 3:
            for c in range(7):
                cv.put(L.x0 + c * L.s + L.s // 2, rr, str(c + 1), (200, 176, 140))


def score_of(tb, side):
    if tb.kind == "four":
        return ""
    return str(tb.state.count(side))


def status_line(tb, viewer=None):
    st = tb.state
    if tb.result is not None:
        if tb.result == 0:
            return "a draw"
        return "%s wins" % tb.side_name(tb.result)
    if tb.msg and tb.t < tb.msg_until:
        return tb.msg
    side = st.turn
    who = tb.players[side]
    if who in DIFFS:
        return "%s (computer %s) is thinking ..." % (tb.side_name(side), who)
    if viewer and side != viewer:
        return "%s (%s) to move - wait" % (tb.side_name(side), tb.who(side))
    s = "%s to move" % tb.side_name(side)
    if tb.kind == "draughts" and any(m[1] for m in st.moves()):
        s += " - you must jump"
    if tb.kind == "mancala" and tb.last and tb.last.get("extra") and tb.last["side"] == side:
        s += " - again (last seed in the store)"
    return s


def draw_hud(cv, tb, viewer=None, hints=True):
    cols = cv.cols
    cv.put(0, 0, " " * cols, HUD_FG, HUD_BG)
    lab = " %s " % KIND_NAMES[tb.kind].upper()
    cv.put(0, 0, lab, (24, 14, 8), (236, 196, 120))
    st = status_line(tb, viewer)
    right = " move %d " % (len(tb.history) + 1)
    room = cols - len(lab) - len(right) - 2
    st = st[:max(0, room)]
    cv.put(len(lab) + max(1, (room - len(st)) // 2), 0, st, (250, 236, 200), HUD_BG)
    if room > len(st) + 2:
        cv.put(cols - len(right), 0, right, (160, 146, 126), HUD_BG)
    r = cv.rows - 1
    cv.put(0, r, " " * cols, HUD_FG, HUD_BG)
    chips = []
    for side in (1, 2):
        c = CHIP[tb.kind][side]
        sc = score_of(tb, side)
        txt = " %s  %s%s " % (tb.side_name(side), tb.who(side), ("  " + sc) if sc else "")
        if tb.state.turn != side and tb.result is None:
            c = mix(c, HUD_BG, 0.5)
        chips.append((txt, c))
    l, rgt = chips
    cv.put(0, r, l[0], chip_text(l[1]), l[1])
    cv.put(cols - len(rgt[0]), r, rgt[0], chip_text(rgt[1]), rgt[1])
    if hints:
        h = "Enter play   H hint   U undo   Esc pause" if tb.vs_computer() else "Enter play   Esc pause   ? help"
        if tb.kind == "draughts":
            h = "Enter pick/move   " + h.split("   ", 1)[1]
        free = cols - len(l[0]) - len(rgt[0]) - 2
        if free >= len(h):
            cv.put(len(l[0]) + (free - len(h)) // 2 + 1, r, h, (150, 140, 124), HUD_BG)


def draw_over(cv, tb, remote=False, lan=False):
    w = tb.result
    if w == 0:
        head = "A DRAW"
    elif tb.players[w] == "human" and [tb.players[s] for s in (1, 2)].count("human") == 1:
        head = "YOU WIN!"
    elif tb.players[w] in DIFFS and "human" in tb.players[1:]:
        head = "THE COMPUTER WINS"
    else:
        head = "%s WINS!" % tb.side_name(w)
    lines = [head, ""]
    if tb.kind != "four":
        lines.append("%s %s  :  %s %s" % (tb.side_name(1), score_of(tb, 1), score_of(tb, 2), tb.side_name(2)))
    else:
        lines.append("four in a row after %d discs" % len(tb.history) if w else "the rack is full")
    if getattr(tb, "record_note", ""):
        lines += ["", tb.record_note]
    lines += ["", "the host starts the next game" if remote else
              "Enter: back to the lobby   Esc / Q: end" if lan else "Enter: again   U: undo   Esc / Q: menu"
              if tb.vs_computer() else "Enter: again   Esc / Q: menu"]
    bw = max(len(l) for l in lines) + 4
    x = max(0, (cv.cols - bw) // 2)
    y = max(1, cv.rows // 2 - len(lines) // 2 - 1)
    c = CHIP[tb.kind][w] if w else (220, 200, 160)
    cv.frame(x - 1, y * 2 - 1, bw + 2, (len(lines) + 2) * 2 + 2, c)
    cv.box(x, y, [l.center(bw - 4) for l in lines], (244, 236, 222), (30, 20, 14))


def render(tb, cols, rows, hud=True, viewer=None, remote=False, lan=False, kitty=True):
    if hud and (cols < 60 or rows < 22):
        raise ValueError("too small")
    L = layout(tb.kind, cols, rows, hud)
    cv = Canvas(cols, rows)
    cv.px = [row[:] for row in L.bg]
    candle(cv, L, tb.t)
    DRAW[tb.kind](cv, tb, L, viewer)
    tb.last_layout = L
    if hud:
        board_labels(cv, L)
        draw_hud(cv, tb, viewer)
        if tb.result is not None and not tb.anim and tb.t - tb.over_t > 0.6 and not tb.paused:
            draw_over(cv, tb, remote, lan)
        if tb.paused:
            overlay(cv, ["P A U S E D", "", "the host paused the game"] if remote else
                    help_lines(kitty) if tb.help else getattr(tb, "pause_lines", None) or PAUSE_LINES + ["", SND.label()])
    return cv


# =============================================================================================
# Title, play, auto mode
# =============================================================================================
OPPS = ["computer easy", "computer normal", "computer hard", "two players"]
FIRSTS = ["first", "second", "take turns"]
DESC = {"turn": "flip the stones, 8 x 8", "draughts": "jump and crown, 8 x 8", "four": "drop discs, 7 x 6",
        "mancala": "sow the seeds, Kalah rules"}
LAN_ITEM, AUTO_ITEM = 6, 7
N_ITEMS = 8


class TitleDemo:
    """A game in progress between two computers; the title shows the game that is highlighted."""

    def __init__(self):
        self.k = 0
        self.want = None
        self.tb = None
        self.new()

    def new(self, kind=None):
        kind = kind or KINDS[self.k % len(KINDS)]
        self.k += 1
        self.tb = Table(kind, ("hard", "normal") if self.k % 2 else ("normal", "hard"), seed=self.k, demo=True, sync=True)

    def scene(self, cols, rows, dt):
        if self.want and self.tb.kind != self.want:
            self.new(self.want)
        tb = self.tb
        tb.update(min(dt, 0.1))
        if tb.result is not None and tb.t - tb.over_t > 3.0 or tb.t > 240:
            self.new(self.want)
        return render(tb, cols, rows, hud=False)


def wins_of(rec, kind):
    return sum(rec.get("%s %s" % (kind, d), 0) for d in DIFFS)


def record_line():
    rec = load_scores().get(GAME, {})
    if not rec:
        return None
    return "wins vs computer: " + ", ".join("%s %d" % (KIND_SHORT[k], wins_of(rec, k)) for k in KINDS)


def menu_items(cfg):
    items = ["%-14s %s" % (KIND_NAMES[k], DESC[k]) for k in KINDS]
    items.append("Opponent       < %s >" % OPPS[cfg["opp"]])
    items.append("You move       < %s >" % (FIRSTS[cfg["first"]] if cfg["opp"] < 3 else "-"))
    items.append("LAN game       host or join, two computers")
    items.append("%-14s computer against computer" % AUTO_LABEL)
    return items


def render_menu(demo, cols, rows, sel, dt, help_, cfg):
    if sel < 4:
        cfg["game"] = sel
    demo.want = KINDS[cfg["game"]]
    cv = demo.scene(cols, rows, dt)
    rec = load_scores().get(GAME, {})
    k = KINDS[cfg["game"]]
    extra = ["", "%s wins: %s" % (KIND_SHORT[k], ", ".join("%s %d" % (d, rec.get("%s %s" % (k, d), 0)) for d in DIFFS))]
    title_screen(cv, "TAVERNBOARD", "board games on a tavern table", menu_items(cfg), sel, record_line(), extra=extra,
                 keys="Up/Down choose   Left/Right opponent   Enter play   M %s   ? help   Esc back" % SND.label().lower(),
                 help_lines=help_lines(), show_help=help_)
    return cv


def too_small(term):
    term.write("\x1b[0m\x1b[2J\x1b[HPlease make the window larger (60x22).")


def players_for(cfg, game_no=0):
    if cfg["opp"] == 3:
        return ("human", "human")
    d = DIFFS[cfg["opp"]]
    first = cfg["first"] if cfg["first"] < 2 else game_no % 2
    return ("human", d) if first == 0 else (d, "human")


def local_side(tb):
    s = tb.state.turn
    if tb.players[s] == "human":
        return s
    return next((x for x in (1, 2) if tb.players[x] == "human"), None)


def apply_mouse(term, tb):
    take = getattr(term, "take_mouse", None)
    if not take:
        return
    evs = take()
    L = getattr(tb, "last_layout", None)
    if not evs or L is None or tb.paused:
        return
    side = local_side(tb)
    if side is None:
        return
    for kind, col, row in evs:
        if kind not in ("move", "left") or row >= L.rows - 1 or row < 1:
            continue
        tb.click(side, hit(L, col, row * 2 + 1), kind == "left")


def record(tb):
    """A win against the computer counts once per game (never in auto mode or over the LAN)."""
    if tb.demo or getattr(tb, "recorded", False) or tb.result is None or not tb.vs_computer():
        return
    tb.recorded = True
    w = tb.result
    if w and tb.players[w] == "human":
        d = tb.players[3 - w]
        key = "%s %s" % (tb.kind, d)
        n = load_scores().get(GAME, {}).get(key, 0) + 1
        submit(GAME, key, n)
        tb.record_note = "%d %s win%s against the %s computer" % (n, KIND_SHORT[tb.kind], "" if n == 1 else "s", d)


def play(term, kind, cfg):
    n = 0
    tb = Table(kind, players_for(cfg, n))
    SND.play("start")
    last = time.time()
    while True:
        now = time.time()
        dt = min(0.1, now - last)
        last = now
        apply_mouse(term, tb)
        for k in term.keys(0):
            if tb.result is not None and not tb.anim and not tb.paused:
                if k in ("q", "esc"):
                    return
                if k in ("enter", " ") and tb.t - tb.over_t > 0.6:
                    n += 1
                    tb = Table(kind, players_for(cfg, n))
                    SND.play("start")
                    continue
                if k == "u" and tb.vs_computer():
                    tb.undo()
                    continue
                if k not in ("?", "v", "m"):
                    continue
            a = shared_key(k, tb.paused, pause_keys=("esc", "p"))
            if a == "pause":
                tb.paused = True
                SND.play("pause")
            elif a == "resume":
                tb.paused = tb.help = False
            elif a == "quit":
                return
            elif a == "help":
                tb.help = not tb.help
                tb.paused = True
            elif a == "sound":
                if SND.toggle():
                    SND.play("sound_on")
            elif a is None:
                if k == "m":
                    if SND.toggle():
                        SND.play("sound_on")
                elif k == "h":
                    tb.ask_hint()
                elif k == "u":
                    tb.undo()
                elif k == "n":
                    if tb.t < tb.new_armed:
                        n += 1
                        tb = Table(kind, players_for(cfg, n))
                        SND.play("start")
                    else:
                        tb.new_armed = tb.t + 2.0
                        tb.say("press N again for a new game", 2.0)
                else:
                    side = local_side(tb)
                    if side is not None:
                        tb.key(side, k)
        tb.update(dt)
        record(tb)
        cols, rows = term.size()
        if cols < 60 or rows < 22:
            too_small(term)
            time.sleep(0.2)
            continue
        term.write(render(tb, cols, rows).emit())
        time.sleep(max(0, 1 / 40 - (time.time() - now)))


def run_auto(term, start=0):
    auto = AutoMode()
    k = start
    while True:
        kind = KINDS[k % len(KINDS)]
        tb = Table(kind, ("hard", "normal") if k % 2 else ("normal", "hard"), seed=None)
        tb.budget = 0.5 * AI_SCALE[0]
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
                    tb.thinker.cancel()
                    return
                if a == "sound" and SND.toggle():
                    SND.play("sound_on")
            if getattr(term, "take_mouse", None):
                term.take_mouse()
            tb.update(auto.scale(dt))
            if tb.result is not None and not tb.anim and over_at is None:
                over_at = now
            if over_at is not None:
                if auto.paused:
                    over_at += dt
                elif now - over_at > 4:
                    break
            cols, rows = term.size()
            if cols < 60 or rows < 22:
                too_small(term)
                time.sleep(0.2)
                continue
            cv = render(tb, cols, rows)
            auto.banner(cv, extra=KIND_NAMES[kind])
            term.write(cv.emit())
            time.sleep(max(0, 1 / 40 - (time.time() - now)))


# =============================================================================================
# The LAN game: the host plays the first side, the one who joins the second (see arcadenet)
# =============================================================================================
LAN_PAUSE = ["P A U S E D", "", "Esc / P / Enter   continue", "?                 help", "M                 sound on / off",
             "V                 view", "R                 font size", "Q                 end the game for both", "",
             "(the other one waits)"]


def lan_spec(demo, kind_ref):
    return arcadenet.LanGame(GAME, "TAVERNBOARD", match=lambda term, srv: lan_match(term, srv, kind_ref[0]),
                             backdrop=lambda cols, rows, dt: demo.scene(cols, rows, dt), help=help_lines,
                             info=lambda: "%s - the host moves first" % KIND_NAMES[kind_ref[0]], players=(2, 2),
                             size=(60, 22), sound=SND)


def lan_match(term, srv, kind):
    """The host's game. Returns 'lobby' (Enter after the game) or 'quit'."""
    kitty = getattr(term, "kitty", False)
    tb = Table(kind, ("human", "lan"), names=[s["name"] for s in srv.seats[:2]])
    tb.pause_lines = LAN_PAUSE
    srv.game = tb
    last = time.time()
    while True:
        now = time.time()
        dt = min(0.1, now - last)
        last = now
        srv.poll(now)
        arcadenet.play_sound(srv.spec, srv.sounds)
        srv.sounds = []
        for name, kind_ in arcadenet.term_events(term):
            if kind_ != "press":
                continue
            if tb.result is not None and not tb.anim and not tb.paused:
                if name in ("q", "esc"):
                    return "quit"
                if name in ("enter", " ") and tb.t - tb.over_t > 0.6:
                    return "lobby"
                continue
            a = shared_key(name, tb.paused, pause_keys=("esc", "p"))
            if a == "pause":
                tb.paused = True
                SND.play("pause")
            elif a == "resume":
                tb.paused = tb.help = False
            elif a == "quit":
                return "quit"
            elif a == "help":
                tb.help = not tb.help
                tb.paused = True
            elif a == "sound":
                if SND.toggle():
                    SND.play("sound_on")
            elif a is None and not tb.paused:
                tb.key(1, name)
        take = getattr(term, "take_mouse", None)
        if take:
            evs = take()
            L = getattr(tb, "last_layout", None)
            if L is not None and not tb.paused:
                for kd, col, row in evs:
                    if kd in ("move", "left") and 1 <= row < L.rows - 1:
                        tb.click(1, hit(L, col, row * 2 + 1), kd == "left")
        for r, seats, events, cleared in srv.inputs():
            if 1 in seats and tb.players[2] == "lan" and not tb.paused:
                for name, kd in events:
                    if kd == "press":
                        tb.key(2, name)
        for i in srv.take_left():
            if i == 1:
                tb.players[2] = "normal"
                tb.say("%s left - the computer takes over" % tb.names[1], 4)
        tb.update(dt)
        srv.send_frames(now, lambda cols, rows, seats: render(tb, cols, rows, viewer=2, remote=True))
        cols, rows = term.size()
        if cols < 60 or rows < 22:
            too_small(term)
            time.sleep(0.2)
            continue
        cv = render(tb, cols, rows, viewer=1, lan=True, kitty=kitty)
        if srv.recent() and not tb.paused and tb.result is None:
            cv.put(0, 0, " %s " % srv.recent(), (230, 230, 240), (30, 30, 50))
        term.write(cv.emit())
        time.sleep(max(0, 1 / 40 - (time.time() - now)))


def main():
    with MouseTerminal() as term:
        demo = TitleDemo()
        cfg = dict(game=0, opp=1, first=0)
        sel, help_ = 0, False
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
                    sel = (sel - 1) % N_ITEMS
                    SND.play("menu")
                elif k in ("down", "s"):
                    sel = (sel + 1) % N_ITEMS
                    SND.play("menu")
                elif k in ("left", "a", "right", "d"):
                    d = 1 if k in ("right", "d") else -1
                    if sel == 5:
                        cfg["first"] = (cfg["first"] + d) % len(FIRSTS)
                    elif sel <= 4:
                        cfg["opp"] = (cfg["opp"] + d) % len(OPPS)
                    SND.play("menu")
                elif k in ("1", "2", "3", "4"):
                    sel = int(k) - 1
                    SND.play("menu")
                elif k == "m":
                    if SND.toggle():
                        SND.play("sound_on")
                elif k in ("enter", " "):
                    if sel == 4:
                        cfg["opp"] = (cfg["opp"] + 1) % len(OPPS)
                        SND.play("menu")
                    elif sel == 5:
                        cfg["first"] = (cfg["first"] + 1) % len(FIRSTS)
                        SND.play("menu")
                    else:
                        SND.play("start")
                        go = True
            if go:
                if sel == AUTO_ITEM:
                    run_auto(term, cfg["game"])
                elif sel == LAN_ITEM:
                    arcadenet.lan_menu(term, lan_spec(demo, [KINDS[cfg["game"]]]))
                else:
                    play(term, KINDS[sel], cfg)
                last = time.time()


# =============================================================================================
# Self-test:  python3 tavernboard.py --selftest
# =============================================================================================
class FakeTerm:
    def __init__(self, script, mouse=(), size=(100, 32)):
        self.script = sorted(script, key=lambda e: e[0])
        self.mscript = sorted(mouse, key=lambda e: e[0])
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
        tb = Table("turn", ("human", "hard"), seed=7, sync=True)
        tb.budget = 0.05
        rnd = random.Random(3)
        while len(tb.history) < 23:
            st = tb.state
            if tb.players[st.turn] == "human":
                tb.play(choose(st, "normal", rnd, budget=0.05))
            tb.update(0.05)
            while tb.anim:
                tb.update(0.05)
        while tb.players[tb.state.turn] != "human" or tb.anim:
            tb.update(0.05)
        m = choose(tb.state, "hard", rnd, budget=0.1)
        tb.cursor[1] = (m % 8, m // 8)
        tb.t = 1.3
        cv = render(tb, cols, rows)
    finally:
        SND.enabled = quiet
    return cv


def board_of(rows):
    """Draughts from a picture: 'b' / 'w' men, 'B' / 'W' kings, '.' empty (8 strings of 8)."""
    b = [0] * 64
    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            b[r * 8 + c] = {"b": 1, "w": 2, "B": 3, "W": 4}.get(ch, 0)
    return b


def selftest():
    import os
    import tempfile
    t0 = time.time()
    tmp = tempfile.mkdtemp()
    arcadekit.SCORES_PATH = os.path.join(tmp, "scores.json")
    arcadekit.SETTINGS_PATH = os.path.join(tmp, "settings.json")
    SND.enabled = False
    rnd = random.Random(5)
    # --- Turnstones: four openings, flips in every direction, passes, the end --------------------
    s = Turnstones()
    assert sorted(s.moves()) == [20, 29, 34, 43], s.moves()                   # e6, f5, c4, d3 for ebony
    s2, info = s.apply(20)
    assert s2.b[20] == s2.b[28] == 1 and info["flips"] == [28] and s2.turn == 2
    b = [0] * 64
    for sq in (9, 10, 11, 17, 19, 25, 26, 27):                                   # a ring of ivory round d6 (sq 18)
        b[sq] = 2
    for sq in (0, 2, 4, 16, 20, 32, 34, 36):
        b[sq] = 1
    s = Turnstones(b, 1)
    s3, info = s.apply(18)
    assert sorted(info["flips"]) == [9, 10, 11, 17, 19, 25, 26, 27], info["flips"]
    b = [0] * 64
    b[0], b[1] = 1, 2
    s = Turnstones(b, 2)                                                          # ivory cannot move, ebony can
    assert s.moves() == ["pass"] and s.result() is None
    s = s.after("pass")
    assert s.turn == 1 and s.moves() == [2]
    s = s.after(2)
    assert s.result() == 1 and s.moves() == []
    # --- Draughts: compulsory jumps, multi-jumps, crowning ends the move, kings go backwards -------
    d = Draughts()
    assert len(d.moves()) == 7 and all(not m[1] for m in d.moves())
    d = Draughts(board_of(["........",
                           "........",
                           "...w.w..",
                           "........",
                           ".w......",
                           "b.......",
                           "........",
                           "........"]), 1)
    ms = d.moves()
    assert ms == [((40, 26, 12), (33, 19))] or ms == [((40, 26, 12), (33, 19))], ms   # forced and goes on
    d2, info = d.apply(ms[0])
    assert d2.b[12] == 1 and not d2.b[33] and not d2.b[19] and d2.count(2) == 1
    d = Draughts(board_of(["........",
                           "..w.....",
                           ".b......",
                           "........",
                           "........",
                           "........",
                           "........",
                           "........"]), 1)
    assert d.moves() == [((17, 3), (10,))], d.moves()
    d3, info = d.apply(d.moves()[0])
    assert d3.b[3] == 3 and info["crowned"]
    d = Draughts(board_of(["........",
                           "........",
                           "........",
                           "........",
                           "...B....",
                           "..w.w...",
                           "........",
                           "........"]), 1)
    assert sorted(len(m[1]) for m in d.moves()) == [1, 1]                         # a king jumps backwards both ways
    d = Draughts(board_of(["...w....", "........", "........", "........", "........", "........", "........",
                           "b......."]), 2, quiet=80)
    assert d.result() == 0
    d = Draughts(board_of(["b.......", ".w......", "........", "........", "........", "........", "........",
                           "........"]), 1)
    assert d.result() == 2                                                        # no move: lost
    # --- Four in a Row: lines in every direction, a full rack ------------------------------------
    for cols_ in ([0, 0, 1, 1, 2, 2, 3], [0, 1, 0, 1, 0, 1, 0], [0, 1, 1, 2, 2, 3, 2, 3, 3, 6, 3],
                  [3, 2, 2, 1, 1, 0, 1, 0, 0, 6, 0]):
        f = Four()
        for c in cols_:
            assert f.result() is None
            f = f.after(c)
        assert f.result() == 1 and len(f.line) >= 4, cols_
    f = Four()
    seq = [0, 1, 0, 1, 1, 0, 1, 0, 0, 1, 0, 1, 2, 3, 2, 3, 3, 2, 3, 2, 2, 3, 2, 3, 4, 5, 4, 5, 5, 4, 5, 4, 4, 5, 4, 5,
           6, 6, 6, 6, 6, 6]
    for c in seq:
        if f.result() is not None:
            break
        f = f.after(c)
    assert f.result() in (0, 1, 2)
    # --- Mancala: sowing skips the other store, extra turn, capture, the end sweep ---------------
    m = Mancala()
    m2, info = m.apply(2)
    assert m2.p[:7] == [4, 4, 0, 5, 5, 5, 1] and info["extra"] and m2.turn == 1
    m = Mancala([0, 0, 0, 0, 0, 13, 0, 1, 1, 1, 1, 1, 1, 0], 1)
    m3, info = m.apply(5)
    assert m3.p[13] == 0 and sum(m3.p) == 19 and info["seq"].count(13) == 0 and len(info["seq"]) == 13
    m = Mancala([1, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 5, 1, 0], 1)
    m4, info = m.apply(0)
    assert info["cap"] == (1, 11, 6, 5) and m4.p[6] == 6 and not m4.p[1] and not m4.p[11] and m4.turn == 2
    m = Mancala([0, 0, 0, 0, 0, 1, 10, 2, 0, 3, 0, 0, 0, 5], 1)
    m5, info = m.apply(5)
    assert info["sweep"] == (0, 5) and m5.p[6] == 11 and m5.p[13] == 10 and m5.result() == 1
    # --- the computer: hard beats easy in every game, moves stay within the time cap -------------
    AI_SCALE[0] = 0.25
    report = []
    worst = 0.0
    for kind in KINDS:
        wins = 0
        for g in range(2):
            st = RULES[kind]()
            r = random.Random(g + 11)
            hard = 1 if g == 0 else 2
            while st.result() is None:
                t1 = time.time()
                mv = choose(st, "hard" if st.turn == hard else "easy", r)
                worst = max(worst, time.time() - t1)
                st = st.after(mv)
            wins += st.result() == hard
        report.append("%s %d/2" % (KIND_SHORT[kind], wins))
        assert wins >= 1, "hard lost both games of %s against easy" % kind
    assert worst < 1.5 * 0.5, worst
    AI_SCALE[0] = 1.0
    st = Turnstones()
    t1 = time.time()
    choose(st.after(20).after(21), "hard", rnd)
    assert time.time() - t1 < 1.5
    # the computer takes a win in one and blocks the other's
    f = Four()
    for c in (0, 6, 1, 6, 2):
        f = f.after(c)
    assert choose(f, "normal", random.Random(1)) == 3 or f.turn == 2
    if f.turn == 2:
        assert choose(f, "hard", random.Random(1)) == 3, "did not block"
    # --- the table: clicks and keys, a draughts multi-jump picked square by square, undo, hint ----
    AI_SCALE[0] = 0.2
    tb = Table("draughts", ("human", "human"), sync=True)
    tb.state = Draughts(board_of(["........", "........", "...w.w..", "........", ".w......", "b.......", "........",
                                  "........"]), 1)
    tb.activate(1, (0, 5))
    assert tb.part[1] == [40]
    tb.activate(1, (2, 3))
    assert tb.part[1] == [40, 26] and not tb.history
    tb.activate(1, (4, 1))
    assert tb.history and tb.state.b[12] == 1
    while tb.anim:
        tb.update(0.05)
    tb.undo()
    assert tb.state.b[40] == 1 and not tb.history
    tb = Table("four", ("human", "hard"), seed=2, sync=True)
    tb.key(1, "4")
    assert tb.state.g[38] == 1
    for i in range(200):
        tb.update(0.05)
        if tb.state.turn == 1 and not tb.anim and len(tb.history) == 2:
            break
    assert len(tb.history) == 2 and tb.state.turn == 1
    tb.undo()
    assert not tb.history and tb.state.turn == 1
    tb.ask_hint()
    for i in range(30):
        tb.update(0.05)
    assert tb.hint and tb.hint[0] in range(7)
    tb = Table("mancala", ("human", "human"), sync=True)
    tb.key(1, "3")
    while tb.anim:
        tb.update(0.05)
    assert tb.state.turn == 1 and tb.state.p[6] == 1                             # last seed in the store: again
    tb.key(1, "right")
    tb.key(2, "enter")                                                           # not their turn
    assert len(tb.history) == 1
    tb = Table("turn", ("human", "human"), sync=True)
    L = layout("turn", 100, 32)
    cx, cy = L.x0 + 4 * L.s + 1, L.y0 + 2 * L.s + 1
    tb.click(1, hit(L, cx, cy), True)
    assert tb.state.b[20] == 1
    # --- pictures at every size, title screens, overlays ------------------------------------------
    for cols, rows in ((60, 22), (100, 32), (180, 50), (255, 80)):
        d = TitleDemo()
        cfg = dict(game=0, opp=1, first=0)
        for sel in range(N_ITEMS):
            render_menu(d, cols, rows, sel, 0.1, sel == 3, cfg).emit()
        for kind in KINDS:
            tb = Table(kind, ("human", "normal"), seed=1, sync=True)
            tb.budget = 0.02
            for i in range(60):
                tb.update(0.05)
                if tb.state.turn == 1 and not tb.anim:
                    ms = tb.state.moves()
                    if ms and ms != ["pass"]:
                        tb.play(rnd.choice(ms))
                    elif ms == ["pass"]:
                        tb.play("pass")
                if i % 7 == 0:
                    render(tb, cols, rows).emit()
            tb.paused = True
            render(tb, cols, rows).emit()
            tb.help = True
            render(tb, cols, rows).emit()
            tb.paused = tb.help = False
            tb.result, tb.over_t, tb.anim = 1, -5, None
            render(tb, cols, rows).emit()
            render(tb, cols, rows, viewer=2, remote=True).emit()
    t1 = time.time()
    tb = Table("turn", ("hard", "hard"), seed=3, sync=True)
    tb.budget = 0.02
    for i in range(80):
        tb.update(0.05)
    for i in range(5):
        render(tb, 255, 80)
    frame_ms = (time.time() - t1) / 5 * 1000
    try:
        TitleDemo().scene(20, 8, 0.1)
        raise AssertionError("a tiny scene should refuse")
    except ValueError:
        pass
    # --- loops: auto mode, a real game with the mouse, the menu records nothing without a win -----
    term = FakeTerm([(0.1, "+"), (0.2, "+"), (0.5, " "), (0.6, "?"), (0.7, "x"), (0.8, " "), (1.4, "esc")])
    run_auto(term)
    assert term.frames > 5 and not term.script
    L = layout("four", 100, 32)
    col = L.x0 + 2 * L.s + L.s // 2
    term = FakeTerm([(0.2, "right"), (0.3, "h"), (1.0, "esc"), (1.1, "?"), (1.2, "esc"), (1.3, "n"), (1.4, "n"),
                     (1.6, "esc"), (1.7, "q")], mouse=[(0.1, ("left", col, (L.y0 + 2) // 2))])
    play(term, "four", dict(game=2, opp=0, first=0))
    assert term.frames > 5 and not term.script
    # --- the LAN game: the guest drops a disc in column 3, the host ends it; a guest who leaves gets the computer
    spec = lan_spec(TitleDemo(), ["four"])
    res, frames, sounds, srv = arcadenet.try_match(spec, [(0.2, "1"), (1.6, "esc"), (1.7, "q")],
                                                   [(0.9, "3", "press")])
    assert res == "quit" and frames >= 5, (res, frames)
    assert srv.game.state.g[35] == 1 and srv.game.state.g[37] == 2 and srv.game.players[2] == "lan", srv.game.state.g
    res, frames, sounds, srv = arcadenet.try_match(spec, [(1.8, "esc"), (1.9, "q")], [(0.1, "left", "press")],
                                                   leave=True)
    assert res == "quit" and srv.game.players[2] == "normal", srv.game.players
    assert not os.path.exists(arcadekit.SCORES_PATH), "a score was written without a win"
    # a real win against the computer counts
    tb = Table("four", ("human", "easy"), sync=True)
    tb.state = Four()
    for c in (0, 6, 1, 6, 2, 6):
        tb.state = tb.state.after(c)
    tb.play(3)
    while tb.anim:
        tb.update(0.05)
    record(tb)
    assert load_scores()[GAME]["four easy"] == 1
    print("Self-test ok: Turnstones flips in 8 directions and passes, draughts forced multi-jumps, crowning and "
          "king jumps, four-in-a-row lines in all directions, Kalah sowing, extra turn, capture and sweep; hard vs "
          "easy %s (slowest capped move %.2fs); square-by-square jumps, clicks, undo, hint; four window sizes, "
          "auto mode, play loop, LAN; 255x80 frame %.0f ms (%.1fs)" % (", ".join(report), worst, frame_ms,
                                                                       time.time() - t0))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        main()
