"""Search for an executable hidden choice between two tactical setups."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
import random

from benchmarks.v7_target_structure import forcing_material as forcing

ref, chess = forcing.ref, forcing.chess
push, pop, gain = forcing.material.push, forcing.material.pop, forcing.material.material_gain


@dataclass
class Arm:
    signal: tuple
    replies: dict
    # None is an unconditional terminal success; an empty tuple is a failed reply.
    terminal: int | None = None


def turn(board, setup, *, private=False):
    actor = board.turn
    if board.halfmove_clock != 0:
        raise ValueError("a zeroing move is required to reset the repetition history")
    prior = Counter([ref.position_key(board)])
    m = chess.Move.from_uci(setup)
    net = gain(board,m)
    key = push(board,m,prior)
    try:
        end = ref.outcome(board,prior)
        if end:
            return Arm((),{},1 if end[0]==("1-0" if actor else "0-1") else -1 if end[0]!="1/2-1/2" else 0)
        responses = sorted(ref.fow_moves(board),key=chess.Move.uci)
        signal = ref.observation(board,not actor),tuple(move.uci() for move in responses)
        first = ref.observation(board,actor) if private else None
        answers = {}
        for reply in responses:
            debit = gain(board,reply)-net
            reply_key = push(board,reply,prior)
            try:
                end = ref.outcome(board,prior)
                if end:
                    answers[reply.uci()] = (None if end[0]==("1-0" if actor else "0-1") else (),None,())
                    continue
                # Each successful finish is a visible non-pawn capture with a 3-point net floor.
                # An empty set gives the attacker zero credit even if ordinary play goes on to win.
                captures = tuple(sorted(forcing.material_replies(board,prior,debit)))
                view = (first,ref.observation(board,actor)) if private else None
                menu = tuple(sorted(m.uci() for m in ref.fow_moves(board))) if private else ()
                answers[reply.uci()] = captures,view,menu
            finally:
                pop(board,reply_key,prior)
        return Arm(signal,answers)
    finally:
        pop(board,key,prior)


def response_values(arm, policy=None):
    if arm.terminal is not None:
        return {"terminal":int(arm.terminal==1)}
    return {move:int(choices is None or (bool(choices) and
        (policy is None or policy.get(view) in choices))) for move,(choices,view,_) in arm.replies.items()}


def common_policy(arms):
    counts = defaultdict(Counter)
    menus = {}
    for arm in arms:
        for choices, view, menu in arm.replies.values():
            if view is None:
                continue
            if menus.setdefault(view,menu)!=menu:
                raise ValueError("same private observations produced different legal actions")
            if choices:
                counts[view].update(choices)
    return {view:min(choices,key=lambda m:(-choices[m],m)) for view,choices in counts.items()}


def score(a,b,ua,ub):
    """Twice the worst-case tactical success probability with a fair private coin."""
    public = min(ua.values())+min(ub.values())
    if a.terminal is not None or b.terminal is not None or a.signal!=b.signal:
        return public,public
    if ua.keys()!=ub.keys():
        raise ValueError("mismatched reply menu")
    return min(ua[r]+ub[r] for r in ua),public


def certify(roots, ordinary):
    roots=sorted(roots,key=lambda b:b.fen(en_passant="fen",promoted=True))
    if not roots or any(b.turn!=roots[0].turn or ref.observation(b,b.turn)!=ref.observation(roots[0],roots[0].turn) for b in roots):
        raise ValueError("invalid actor information set")
    if any(ref.outcome(b,Counter([ref.position_key(b)])) is not None for b in roots):
        raise ValueError("terminal starting world")
    menu=sorted(m.uci() for m in ref.fow_moves(roots[0]))
    if ordinary not in menu or any(sorted(m.uci() for m in ref.fow_moves(b))!=menu for b in roots):
        raise ValueError("private action menus disagree")
    # A private policy cannot outperform an attacker who is told the true board after each reply.
    # Evaluate every legal pair on each world under this relaxation before building a real policy.
    pairs=set(combinations(menu,2))
    frontier=pairs.copy()
    extra=set()
    concealed=set()
    pure=set(menu)
    totals=Counter()
    first_counts={}
    for board in roots:
        by_move={a:turn(board,a) for a in menu}
        values={a:response_values(x) for a,x in by_move.items()}
        bad={a for a,x in by_move.items() if x.terminal==-1}
        pure.intersection_update(a for a in menu if min(values[a].values())==1)
        for x,y in list(frontier):
            if x in bad or y in bad:
                frontier.remove((x,y))
                continue
            private,public=score(by_move[x],by_move[y],values[x],values[y])
            if by_move[x].terminal is None and by_move[y].terminal is None and by_move[x].signal==by_move[y].signal:
                concealed.add((x,y))
            if private<1:
                frontier.remove((x,y))
            elif private>public:
                extra.add((x,y))
        totals["worldsScanned"]+=1
        if not first_counts:
            first_counts=dict(indistinguishableSafePairs=len(concealed),
                              complementaryPairs=len(frontier & extra),possiblePureMoves=len(pure))
        if not frontier:
            break
    possible=sorted(frontier & concealed)
    result=dict(worlds=len(roots),legal=len(menu),pairs=len(pairs),worldsScanned=totals["worldsScanned"],
                firstWorld=first_counts,relaxedPairs=len(possible),clairvoyantComplementaryPairs=len(frontier & extra),
                certifiedPairs=0,selected=None)
    if not possible:
        return result
    # Each setup is known to the actor. Within that setup select one legally executable
    # cash-out per pair of private sightings, across all possible boards and replies.
    if pure:
        result["possiblePureAlternative"]=sorted(pure)
        return result
    relevant=sorted({a for pair in possible for a in pair})
    arms={a:[turn(b,a,private=True) for b in roots] for a in relevant}
    policies={a:common_policy(arms[a]) for a in relevant}
    values={a:[response_values(s,policies[a]) for s in arms[a]] for a in relevant}
    winners=[]
    for x,y in possible:
        floors=[score(ax,ay,vx,vy) for ax,ay,vx,vy in zip(arms[x],arms[y],values[x],values[y],strict=True)]
        hidden=[s[0] for s in floors]
        public=[s[1] for s in floors]
        if min(hidden)>=1 and min(hidden)>min(public):
            winners.append((tuple(sorted(hidden)),sum(h-p for h,p in floors),(x,y),floors))
    if winners:
        best=max((a,b) for a,b,_,_ in winners)
        _,_,pair,floors=min((s for s in winners if s[:2]==best),key=lambda s:s[2])
        result.update(certifiedPairs=len(winners),selected=list(pair),halfPointFloors=floors,
            followups={a:[dict(sights=k,action=m) for k,m in sorted(policies[a].items())] for a in pair})
    return result


class HiddenChoice:
    """Choose once with private randomness, then consume the corresponding plan once."""
    def __init__(self, seed):
        self.rng=random.Random(seed)
        self.pending=None

    def setup(self, certificate, ordinary, seq):
        self.pending=None
        if not certificate["selected"]:
            return ordinary
        move=self.rng.choice(certificate["selected"])
        self.pending=(seq+1,move,{tuple(r["sights"]):r["action"] for r in certificate["followups"][move]})
        return move

    def follow(self, seq, actual, views, legal, ordinary):
        pending,self.pending=self.pending,None
        if not pending or pending[:2]!=(seq,actual):
            return ordinary
        chosen=pending[2].get(tuple(views))
        return chosen if chosen in legal else ordinary
