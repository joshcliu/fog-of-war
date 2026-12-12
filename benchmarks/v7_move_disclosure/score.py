"""Value to the defender of learning our last move, conditional on its private history."""
from collections import defaultdict
from dataclasses import dataclass
from math import fsum, isfinite


@dataclass(frozen=True)
class Path:
    move: str
    # Identity includes all simulated defender sightings, accepted moves and the new view.
    # None means the path has no supported defender recall. It earns no credited gain.
    defender_history: str | None
    mass: float  # joint reach of world and our move, with a policy-weighted move prior
    replies: dict[str, float]  # expected terminal points for the defender after each reply


def disclosure_value(paths):
    mass, credited, covered = (defaultdict(list) for _ in range(3))
    groups = defaultdict(list)
    for path in paths:
        if not isfinite(path.mass) or path.mass < 0:
            raise ValueError("invalid joint history mass")
        if not path.mass:
            continue
        mass[path.move].append(path.mass)
        if path.defender_history is None or not path.replies:
            continue
        if any(not isfinite(v) or not 0 <= v <= 1 for v in path.replies.values()):
            raise ValueError("reply values must be on the defender's game-points scale")
        menu = tuple(sorted(path.replies))
        groups[path.defender_history, menu].append(path)

    for (_, menu), group in groups.items():
        # Establish a single common response before revealing which move was played.
        # Average exact ties so an arbitrary ordering cannot credit one move over another.
        def totals(rows):
            return [fsum(p.mass * p.replies[b] for p in rows) for b in menu]
        common = totals(group)
        highest = max(common)
        best = [i for i,v in enumerate(common) if v == highest]
        by_move = defaultdict(list)
        for p in group:
            by_move[p.move].append(p)
        for move, subset in by_move.items():
            told = totals(subset)
            credited[move].append(max(told) - fsum(told[i] for i in best)/len(best))
            covered[move].extend(p.mass for p in subset)
    return {a:dict(extraDefenderPoints=fsum(credited[a])/fsum(m),
                   supportedMass=fsum(covered[a])/fsum(m)) for a,m in mass.items()}


def sighting_value(paths):
    """Expected value of the actual sighting, conditional on prior recall and the legal menu.

    Input pairs are (defender recall before our move, Path after our move). The
    coarse response may depend on the legal menu. The informed response may
    also depend on the new view. Returns signed effects on each possible move.
    """
    coarse = defaultdict(list)
    masses, coverage, gains = (defaultdict(list) for _ in range(3))
    for prior, path in paths:
        if not isfinite(path.mass) or path.mass < 0:
            raise ValueError("invalid joint history mass")
        if not path.mass:
            continue
        masses[path.move].append(path.mass)
        if prior is None or path.defender_history is None or not path.replies:
            continue
        if any(not isfinite(v) or not 0 <= v <= 1 for v in path.replies.values()):
            raise ValueError("invalid reply value")
        coarse[prior,tuple(sorted(path.replies))].append(path)

    def best(rows,menu):
        v={b:fsum(row.mass*row.replies[b] for row in rows) for b in menu}
        high=max(v.values())
        return [b for b in menu if v[b]==high]

    for (_,menu),rows in coarse.items():
        before=best(rows,menu)
        views=defaultdict(list)
        for row in rows:
            views[row.defender_history].append(row)
        for seen in views.values():
            after=best(seen,menu)
            for row in seen:
                delta=fsum(row.replies[b] for b in after)/len(after)-fsum(row.replies[b] for b in before)/len(before)
                gains[row.move].append(row.mass*delta)
                coverage[row.move].append(row.mass)
    return {a:dict(pointsFromSighting=fsum(gains[a])/fsum(m),supportedMass=fsum(coverage[a])/fsum(m))
            for a,m in masses.items()}


def contract():
    import math
    def score(paths):
        return {k:v["extraDefenderPoints"] for k,v in disclosure_value(paths).items()}
    left={"left":.8,"right":.6}
    right={"left":.6,"right":.8}
    a,b=Path("A","seen",.5,left),Path("B","seen",.5,right)
    assert all(math.isclose(v,.1) for v in score([a,b]).values())
    assert score([a,Path("B","different earlier sighting",.5,right)])=={"A":0.,"B":0.}
    assert score([a,Path("B","seen",.5,left)])=={"A":0.,"B":0.}
    assert score([a])=={"A":0.}
    assert score([a,Path("B","seen",.5,{"escape":1.})])=={"A":0.,"B":0.}
    partial=disclosure_value([a,b,Path("A",None,.5,{})])
    assert partial["A"]["supportedMass"]==.5 and math.isclose(partial["A"]["extraDefenderPoints"],.05)
    # A forced move can still reveal a strategically valuable square.
    split=[("prior",Path("A","rook left",.5,left)),("prior",Path("A","rook right",.5,right))]
    assert math.isclose(sighting_value(split)["A"]["pointsFromSighting"],.1)
    assert score([p for _,p in split])=={"A":0.}
    assert sighting_value([("x",split[0][1]),("y",split[1][1])])["A"]["pointsFromSighting"]==0.
    asymmetric=score([Path("A","seen",.9,left),Path("B","seen",.1,right)])
    assert asymmetric["A"]==0 and math.isclose(asymmetric["B"],.2)
    # Distinct hidden worlds that can change the best reply still earn zero
    # when disclosing the move would tell the defender nothing new.
    assert score([a,Path("A","seen",.5,right)])=={"A":0.}


if __name__=="__main__":
    contract()
    print("Disclosure-score contracts passed")
