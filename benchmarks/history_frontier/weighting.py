"""Private history particles and their projection onto the existing 32 solver worlds."""
import ctypes as C
from bisect import bisect_right
from collections import Counter, deque
from functools import lru_cache
from itertools import accumulate
import json
import math
from pathlib import Path
import random
import time

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
CAP = 96


class Child(C.Structure):
    _fields_ = [("fen", C.c_char * 256), ("key", C.c_char * 160), ("mass", C.c_double)]


class Kernel:
    def __init__(self, root):
        self.lib = C.CDLL(str(root/"history-frontier.so"))
        self.children = self.lib.frontier_children
        self.children.argtypes = [C.c_char_p, C.c_int, C.c_char_p, C.c_char_p, C.POINTER(C.c_double),
                                  C.POINTER(C.c_double), C.POINTER(Child), C.c_int]
        odds = json.loads((root/"history-odds.json").read_text())
        head = json.loads((root/"history-head.json").read_text())
        assert len(odds)==4096 and head["alphabet"]=="PNBRQKpnbrqk?-#" and len(head["weights"])==1620
        self.odds = (C.c_double*4096)(*map(math.log, odds))
        self.head = (C.c_double*1620)(*head["weights"])
        self.buffer = (Child*512)()

    def expand(self, fen, side, view, action):
        n = self.children(fen.encode(), side, view.encode(), action.encode(), self.odds, self.head, self.buffer, 512)
        if n < 0:
            raise ValueError(f"private history kernel returned {n}")
        return [(c.fen.decode(), c.key.decode(), c.mass) for c in self.buffer[:n]]


def resample(table, rng):
    total = math.fsum(table.values())
    if not total:
        return []
    if len(table) <= CAP:
        return [(key, mass/total) for key, mass in table.items()]
    items = list(table)
    cumulative = list(accumulate(table.values()))
    shift = rng.random()
    counts = Counter(items[min(len(items)-1,bisect_right(cumulative, (i+shift)*total/CAP))] for i in range(CAP))
    return [(item,n/CAP) for item,n in counts.items()]


@lru_cache(maxsize=4096)
def pieces(placement, white):
    enemy = "pnbrqk" if white else "PNBRQK"
    masks = [0]*6
    i = 0
    for c in placement:
        if c in "~/":
            continue
        if c.isdigit():
            i += int(c)
        else:
            if c in enemy:
                masks[enemy.index(c)] |= 1 << i
            i += 1
    assert i == 64
    return tuple(masks)


class Filter:
    def __init__(self, white, seed, kernel):
        self.white = white
        self.rng = random.Random(seed ^ 0xB4A3)
        self.kernel = kernel
        self.rows = [((START,(START,)),1.)]
        self.events = []
        self.depth = self.offset = 0
        self.next_rows = Counter()
        self.anchors = deque([(0,self.rows)],maxlen=4)
        self.retried_at = -1
        self.spent = 0.
        self.rewinds = 0

    def work(self, end):
        begin = time.monotonic()
        while self.depth < len(self.events) and time.monotonic() < end:
            if not self.rows:
                if self.retried_at == len(self.events):
                    break
                self.retried_at = len(self.events)
                # Replaying from a previous particle generation changes resampling draws.
                anchors = [(d,r) for d,r in self.anchors if d < self.depth-1]
                if not anchors:
                    break
                self.depth,self.rows = anchors[-1]
                self.anchors = deque([(d,r) for d,r in self.anchors if d<=self.depth],maxlen=4)
                self.rewinds += 1
            view, action = self.events[self.depth]
            (fen, trail), prior = self.rows[self.offset]
            for child,key,mass in self.kernel.expand(fen,self.white,view,action):
                oldest = () if child.rsplit(" ",2)[1]=="0" else trail
                if oldest.count(key)<2:
                    self.next_rows[child,oldest+(key,)] += prior*mass
            self.offset += 1
            if self.offset == len(self.rows):
                self.rows = resample(self.next_rows,self.rng)
                self.next_rows.clear()
                self.offset = 0
                self.depth += 1
                if self.depth % 4 == 0 and self.rows:
                    self.anchors.append((self.depth,self.rows))
        self.spent = time.monotonic()-begin

    def weights(self, roots):
        if self.depth != len(self.events) or not self.rows or len(roots)<2:
            return None
        # Assign each history's mass to its nearest represented enemy placement.
        # Unrepresented mass (>4 different squares) and half the prior stay uniform.
        placement_mass = Counter()
        for (fen,_),p in self.rows:
            placement_mass[pieces(fen.split()[0],self.white)] += p
        layouts = [pieces(b.board_fen(),self.white) for b in roots]
        mass = [0.]*len(roots)
        for placement, prob in placement_mass.items():
            distances = []
            for layout in layouts:
                changed = 0
                for p,q in zip(placement, layout):
                    changed |= p ^ q
                distances.append(changed.bit_count())
            best = min(distances)
            if best <= 4:
                tied = distances.count(best)
                for i,d in enumerate(distances):
                    if d == best:
                        mass[i] += prob/tied
        used = sum(mass)
        w = [1-.5*used+.5*len(roots)*p for p in mass]
        assert math.isclose(sum(w),len(w),abs_tol=1e-8)
        return w if max(w)-min(w)>1e-9 else None


ACTIVE = None


def initialize(controller,seed):
    controller.frontier_filter = Filter(controller.side,seed,Kernel(Path(__file__).resolve().parent))


def begin(controller):
    global ACTIVE
    ACTIVE = controller.frontier_filter
    ACTIVE.telemetry = dict(passes=0,solves=0)


def for_roots(boards,white):
    assert ACTIVE.white == white
    weights = ACTIVE.weights(boards)
    if weights is None:
        return None
    ACTIVE.telemetry["solves"] += 1
    return Prior(weights)


class Prior:
    def __init__(self,weights):
        self.weights = weights
        self.gadget = self.product = None

    def apply(self,engine,ids,white,gadget=None):
        if gadget is not None and self.gadget is not gadget:
            self.product = [a*b for a,b in zip(self.weights,gadget,strict=True)]
            self.gadget = gadget
        engine.equilibrium_pass_reach_weighted(ids,white,self.weights if gadget is None else self.product)
        ACTIVE.telemetry["passes"] += 1
