"""A best-response oracle on a frozen, private-information native search tree."""
from dataclasses import dataclass
import numpy as np
from scipy.optimize import linprog


@dataclass
class Level:
    parents: np.ndarray
    children: np.ndarray
    infos: np.ndarray
    actions: np.ndarray
    own: np.ndarray


class Game:
    def __init__(self, stream):
        fmt, me, ninfo, nnodes, ngroups, actual, _ = stream.readline().split()
        assert fmt == "RC1FRONTIER1"
        self.me, ninfo, nnodes, ngroups, self.actual = map(int, (me,ninfo,nnodes,ngroups,actual))
        moves, strategies, players = [], [], []
        for _ in range(ninfo):
            row = stream.readline().split()
            player, n = map(int, row[:2])
            assert len(row) == 3+4*n and n > 0
            moves.append(row[2:2+n])
            strategies.append(list(map(float, row[-n:])))
            players.append(player)
        self.moves = moves[self.actual]
        self.offset = np.cumsum([0]+[len(m) for m in moves])
        self.menu = slice(self.offset[self.actual],self.offset[self.actual+1])
        self.native = np.concatenate(strategies)
        self.action_info = np.repeat(np.arange(ninfo), np.diff(self.offset))
        assert np.allclose(np.add.reduceat(self.native,self.offset[:-1]),1)
        assert np.all(self.native >= 0) and players[self.actual] == self.me
        self.leaves = np.empty(nnodes)
        node_info = np.full(nnodes,-1,dtype=int)
        size = np.zeros(nnodes,dtype=int)
        edges = []
        for node in range(nnodes):
            row = stream.readline().split()
            self.leaves[node], size[node] = float(row[0]), int(row[1])
            if size[node]:
                node_info[node] = int(row[2])
                assert len(row) == 3+size[node] and size[node] == len(moves[node_info[node]])
                edges.extend(map(int,row[3:]))
        self.weights = np.zeros(nnodes)
        self.root = np.zeros(nnodes,dtype=bool)
        for _ in range(ngroups):
            row = stream.readline().split()
            prior, n = float(row[1]), int(row[3])
            ids = np.array(row[4:4+2*n:2], dtype=int)
            chances = np.array(row[5:4+2*n:2], dtype=float)
            assert prior >= 0 and np.all(chances>=0) and abs(chances.sum()-1)<1e-8
            np.add.at(self.weights, ids, prior*chances)
            self.root[ids] = True
        assert stream.readline().strip() and not stream.read().strip()
        assert abs(self.weights.sum()-1)<1e-8
        parent = np.repeat(np.arange(nnodes),size)
        child = np.asarray(edges,dtype=int)
        info = node_info[parent]
        start = np.cumsum(size)-size
        action = self.offset[info] + np.arange(len(child))-start[parent]
        own = np.asarray(players)[info] == self.me
        depth = np.full(nnodes,-1,dtype=int)
        depth[self.root] = 0
        self.levels = []
        while True:
            mask = depth[parent] == len(self.levels)
            if not mask.any():
                break
            children = child[mask]
            assert (depth[children]==-1).all(), "inconsistent node depth"
            depth[children] = len(self.levels)+1
            self.levels.append(Level(parent[mask],children,info[mask],action[mask],own[mask]))
        assert (depth>=0).all()
        low, high = np.full(ninfo,nnodes), np.full(ninfo,-1)
        np.minimum.at(low,info,depth[parent])
        np.maximum.at(high,info,depth[parent])
        assert np.array_equal(low,high), "information set spans multiple ply depths"
        assert np.all(self.root[node_info==self.actual])
        self.off = self.root & (node_info!=self.actual)
        first = self.levels[0]
        focal = first.infos==self.actual
        self.root_moves = first.actions[focal] - self.menu.start
        self.root_parents, self.root_children = first.parents[focal], first.children[focal]

    def assess(self, policy, best=True):
        n = len(self.moves)
        assert len(policy)==n and np.min(policy)>=-1e-10 and abs(np.sum(policy)-1)<1e-8
        sigma = self.native.copy()
        sigma[self.menu] = policy
        # At opponent nodes, counterfactual reach omits that opponent's own policy.
        reach = self.weights.copy()
        if best:
            for level in self.levels:
                edge_reach = reach[level.parents]*np.where(level.own,sigma[level.actions],1.)
                np.add.at(reach,level.children,edge_reach)
        values = self.leaves.copy()
        for level in reversed(self.levels):
            prob = sigma[level.actions].copy()
            opp = ~level.own
            if best and opp.any():
                totals = np.bincount(level.actions[opp],
                    weights=reach[level.parents[opp]]*values[level.children[opp]],minlength=len(sigma))
                minima = np.minimum.reduceat(totals,self.offset[:-1])
                ids = np.arange(len(sigma))
                choices = np.minimum.reduceat(np.where(totals==minima[self.action_info],ids,len(sigma)),
                                             self.offset[:-1])
                prob[opp] = choices[level.infos[opp]] == level.actions[opp]
            # Each nonleaf's continuation value is the expectation under both policies.
            agg = np.bincount(level.parents,weights=prob*values[level.children])
            values[level.parents] = agg[level.parents]
        # Off-path roots keep our other private types' ordinary policies.
        const = np.dot(self.weights[self.off],values[self.off])
        column = const + np.bincount(self.root_moves, weights=self.weights[self.root_parents]
                                      *values[self.root_children],minlength=n)
        expected = np.dot(self.weights[self.root],values[self.root])
        assert np.isclose(expected, np.dot(column,policy),rtol=0,atol=1e-8)
        return float(expected), column


def solve(game, ordinary):
    policy = np.asarray(ordinary,dtype=float)
    n = len(policy)
    columns = []
    best_policy = policy.copy()
    lower = -float("inf")
    for iteration in range(1,41):
        value,col = game.assess(policy)
        if value > lower:
            best_policy,lower = policy.copy(),value
        columns.append(col)
        # The adversary restricted to columns seen so far gives an upper bound.
        lp = linprog(np.r_[np.zeros(n),-1.],A_ub=np.c_[-np.array(columns),np.ones(len(columns))],
                     b_ub=np.zeros(len(columns)),A_eq=[np.r_[np.ones(n),0.]],b_eq=[1.],
                     bounds=[(0,1)]*n+[(None,None)],method="highs")
        if not lp.success:
            raise RuntimeError(lp.message)
        upper = lp.x[-1]
        assert upper >= lower-1e-8
        if upper-lower<=.0001:
            break
        policy = np.maximum(0,lp.x[:-1])
        policy /= policy.sum()
    return best_policy, dict(calls=iteration, lower=lower, upper=float(upper), gap=float(upper-lower),
                             certified=bool(upper-lower<=.0001))
