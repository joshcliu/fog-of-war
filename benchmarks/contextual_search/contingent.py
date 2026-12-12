"""Build a next-decision belief for each private observation produced by a candidate move."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import math
import random
from referee import FowBoard


@dataclass
class DecisionBranches:
    # Values are unconditional on the game continuing; mutually exclusive mass totals one.
    # Keys contain exactly the two messages the acting player would receive.
    children: dict
    terminal: dict
    excluded_prior: float

    def allocate(self, budget, rng):
        """Yield (observable history, backup weight, conditional worlds) for a value call.

        Keep the most likely budget-1 histories and randomly draw from the remaining
        histories by mass. The tail draw represents their total weight in the backup.
        Only observable histories index a continuation policy.
        """
        if budget<1:raise ValueError("a positive continuation budget is required")
        groups=sorted(self.children.items(),key=lambda kv:(-math.fsum(kv[1].values()),kv[0]))
        if len(groups)<=budget:
            selected=[(key,states,math.fsum(states.values())) for key,states in groups]
        else:
            head,tail=groups[:budget-1],groups[budget-1:]
            masses=[math.fsum(states.values()) for _,states in tail]
            key,states=rng.choices(tail,weights=masses,k=1)[0]
            selected=[(k,s,math.fsum(s.values())) for k,s in head]+[(key,states,math.fsum(masses))]
        for key,states,backup_weight in selected:
            total=math.fsum(states.values())
            yield key,backup_weight,{fen:w/total for fen,w in states.items()}


def transition(worlds,own_move,model,raw,buffer):
    """Forward model over sampled boards. No actual enemy move or referee position is an input."""
    if not worlds or any(w<=0 or not math.isfinite(w) for w in worlds.values()) or abs(math.fsum(worlds.values())-1)>1e-8:
        raise ValueError("expected normalized positive prior")
    groups=defaultdict(Counter);terminal=Counter();rejected=0.
    for fen,prior in worlds.items():
        b=FowBoard(fen);n=raw(fen.encode(),own_move.encode(),model.logits,model.weights,buffer,len(buffer))
        if n<0:raise ValueError("invalid move or private hypothesis")
        if n==0:
            rejected+=prior;continue
        b.push_uci(own_move)
        for edge in buffer[:n]:
            w=prior*edge.p
            if edge.end:
                terminal[edge.end]+=w
            else:
                hist=(edge.first.decode(),edge.second.decode())
                b.push_uci(edge.reply.decode())
                groups[hist][b.fen(en_passant="fen",promoted=True)]+=w
                b.pop()
    norm=math.fsum(terminal.values())+math.fsum(math.fsum(d.values()) for d in groups.values())
    if not norm:raise ValueError("no live prior histories at input")
    if abs(norm+rejected-1)>1e-8:raise ValueError("lost probability mass")
    return DecisionBranches({k:{fen:w/norm for fen,w in states.items()} for k,states in groups.items()},
                            {k:w/norm for k,w in terminal.items()},rejected)

