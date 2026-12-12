"""Sequence-form planning with both players' actions tied across indistinguishable histories.

The maximizing player acts at the root and again after observing the reply.
The minimizing player has one decision per private observation history.
"""
from collections import Counter
from dataclasses import dataclass
import math

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, csr_matrix, hstack

from referee import observation, position_key
from research.observation_planner import best, legal, terminal


@dataclass
class Policy:
    first: dict
    follow: dict

    def serial(self):
        return dict(first=self.first, follow=[[list(key[:3]) + [list(key[3])], probs]
                                              for key, probs in self.follow.items()])


class Game:
    def __init__(self, menu):
        self.menu = tuple(menu)
        self.nseq = len(menu)
        self.first = {move:i for i,move in enumerate(menu)}
        self.direct = np.zeros(len(menu))
        self.own = {}
        self.enemy = {}
        self.enemy_defaults = []
        self.own_defaults = {}
        self.rows, self.cols, self.values = [], [], []
        self.nreplies = 0

    def enemy_group(self, key, forecast):
        if key not in self.enemy:
            moves = tuple(sorted(forecast))
            if not moves or not math.isclose(sum(forecast.values()), 1., abs_tol=1e-5):
                raise ValueError("Invalid reply distribution")
            self.enemy[key] = dict(zip(moves, range(self.nreplies, self.nreplies + len(moves))))
            self.enemy_defaults.extend(forecast[a] / sum(forecast.values()) for a in moves)
            self.nreplies += len(moves)
        return self.enemy[key]

    def follow_group(self, key, prior_move):
        if key not in self.own:
            menu = key[3]
            self.own[key] = dict(zip(menu, range(self.nseq, self.nseq + len(menu))))
            self.own_defaults[key] = prior_move
            self.nseq += len(menu)
        return self.own[key]

    def add(self, reply, sequence, value):
        self.rows.append(reply)
        self.cols.append(sequence)
        self.values.append(value)

    def compile(self):
        self.pay = coo_matrix((self.values,(self.rows,self.cols)),shape=(self.nreplies,self.nseq)).tocsr()
        self.constant = np.pad(self.direct,(0,self.nseq-len(self.menu)))
        self.starts = np.array([min(d.values()) for d in self.enemy.values()],dtype=int)
        row = [0]*len(self.menu)
        col = list(range(len(self.menu)))
        val = [1.]*len(self.menu)
        for i,(key,seq) in enumerate(self.own.items(),1):
            row.extend([i]*(len(seq)+1))
            col.extend([self.first[key[0]],*seq.values()])
            val.extend([-1.,*([1.]*len(seq))])
        self.flow = coo_matrix((val,(row,col)),shape=(1+len(self.own), self.nseq)).tocsr()
        self.target = np.zeros(self.flow.shape[0])
        self.target[0] = 1.
        self.prior = np.array(self.enemy_defaults)
        return self

    def respond(self, forecast, forced=None):
        """Best response to a fixed opponent, maximizing once per own information set."""
        gain = self.constant + self.pay.T @ forecast
        scores = {a:gain[j] for a,j in self.first.items()}
        reply = {}
        for key, seq in self.own.items():
            action = max(seq, key=lambda a:gain[seq[a]])
            reply[key] = {action:1.}
            scores[key[0]] += gain[seq[action]]
        first = best(scores) if forced is None else forced
        return Policy({first:1.},{k:v for k,v in reply.items() if k[0]==first}), scores[first]

    def realization(self, policy):
        x = np.zeros(self.nseq)
        for move,prob in policy.first.items():
            x[self.first[move]] = prob
        for key, seq in self.own.items():
            weight = x[self.first[key[0]]]
            if weight:
                for a,prob in policy.follow.get(key,{self.own_defaults[key]:1.}).items():
                    x[seq[a]] = weight*prob
        if np.min(x)<-1e-9 or np.max(np.abs(self.flow @ x - self.target))>1e-7:
            raise ValueError("Invalid realization plan")
        return x

    def score(self, policy):
        x = self.realization(policy)
        responses = self.pay @ x
        worst = sum(np.minimum.reduceat(responses,self.starts)) if self.nreplies else 0.
        return dict(worst=float(self.constant@x+worst),forecast=float(self.constant@x+self.prior@responses))

    def equilibrium(self):
        if not self.nreplies:
            return self.respond(self.prior)[0], 0.
        n = len(self.enemy)
        which = np.repeat(np.arange(n),np.diff(np.r_[self.starts,self.nreplies]))
        selector = csr_matrix((np.ones(self.nreplies),(np.arange(self.nreplies),which)),shape=(self.nreplies,n))
        # One free value per enemy information set, bounded by each possible response there.
        result = linprog(np.r_[-self.constant,-np.ones(n)], A_ub=hstack([-self.pay,selector]),
                         b_ub=np.zeros(self.nreplies), A_eq=hstack([self.flow,csr_matrix((len(self.target),n))]),
                         b_eq=self.target, bounds=[(0,None)]*self.nseq+[(None,None)]*n,method="highs",
                         options={"threads":1})
        if not result.success:
            raise RuntimeError(result.message)
        x = np.maximum(result.x[:self.nseq],0.)
        def distribution(seq):
            total = sum(x[i] for i in seq.values())
            return {a:float(x[i]/total) for a,i in seq.items() if x[i]>0}
        if not np.allclose(self.flow @ x,self.target,rtol=0,atol=1e-7):
            raise ValueError("Solver violated private sequence flows")
        policy = Policy(distribution(self.first), {key:distribution(seq) for key,seq in self.own.items()
                        if x[self.first[key[0]]] > 1e-9 and sum(x[i] for i in seq.values())>0})
        enemy = -result.ineqlin.marginals
        if enemy.min() < -1e-7 or not np.allclose(np.add.reduceat(enemy,self.starts),1.,rtol=0,atol=1e-7):
            raise ValueError("Invalid adversary response probabilities")
        _, upper = self.respond(enemy)
        lower = self.score(policy)["worst"]
        gap = float(upper-lower)
        if abs(gap)>1e-6 or abs(lower+result.fun)>1e-6:
            raise ValueError(f"Private best-response values disagree by {gap:g}")
        return policy, gap


def build(sim, boards, repetitions=None):
    side = boards[0].turn
    menu = legal(boards[0])
    view = observation(boards[0],side)
    game = Game(menu)
    weight = 1./len(boards)
    for board in boards:
        if board.turn!=side or legal(board)!=menu or observation(board,side)!=view:
            raise ValueError("Hidden boards disagree on root information")
        initial = repetitions if repetitions is not None else Counter({position_key(board):1})
        enemy_before = observation(board,not side)
        for first,seq in game.first.items():
            after = board.copy(stack=False)
            after.push_uci(first)
            reps = initial.copy()
            reps[position_key(after)] += 1
            score = terminal(after,side,reps)
            if score is not None:
                game.direct[seq] += weight*score
                continue
            own_after = observation(after,side)
            enemy_after = observation(after,not side)
            enemy_menu = legal(after)
            prior = sim.probabilities(enemy_after,enemy_menu,not side,sim.ply+1)
            replies = game.enemy_group((enemy_before,enemy_after,enemy_menu),prior)
            for move,row in replies.items():
                child = after.copy(stack=False)
                child.push_uci(move)
                counts = reps.copy()
                counts[position_key(child)] += 1
                score = terminal(child,side,counts)
                if score is not None:
                    game.add(row,seq,weight*score)
                    continue
                now,follow = observation(child,side),legal(child)
                key = first,own_after,now,follow
                if key not in game.own:
                    game.follow_group(key,best(sim.probabilities(now,follow,side,sim.ply+2)))
                values = sim.followups(child,follow,side,counts)
                for a,j in game.own[key].items():
                    game.add(row,j,weight*values[a])
    return game.compile()
