"""Conditional blueprint values at an imperfect-information boundary.

The caller supplies chance mass explicitly. Gadget weights from an old solve
are NOT a chance prior. Nodes are history occurrences, never deduplicated boards.
This computes profile values (Obscuro C.2), not best-response guarantees.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Reach:
    chance: float
    white: float
    black: float
    white_sequence: tuple
    black_sequence: tuple


def profile(forest, chance):
    if set(chance) != set(forest.roots) or len(set(forest.roots)) != len(forest.roots):
        raise ValueError('One explicit chance mass per unique source root required')
    if any(not math.isfinite(p) or p < 0 for p in chance.values()) or not math.isclose(math.fsum(chance.values()), 1., abs_tol=1e-12):
        raise ValueError('Source chance must be a probability distribution')
    reaches = {}; values = {}
    def walk(nid, reach):
        if nid in reaches:
            raise ValueError('History occurrence has multiple parents; do not merge transpositions')
        reaches[nid] = reach
        node = forest.nodes[nid]
        if not node.children:
            values[nid] = node.white_value
            return values[nid]
        for action, p, child in zip(node.actions, node.probabilities, node.children):
            ws, bs = reach.white_sequence, reach.black_sequence
            wr, br = reach.white, reach.black
            if node.owner:
                ws += ((node.information, action),); wr *= p
            else:
                bs += ((node.information, action),); br *= p
            walk(child, Reach(reach.chance, wr, br, ws, bs))
        values[nid] = math.fsum(p * values[c] for p, c in zip(node.probabilities, node.children))
        return values[nid]
    for root in forest.roots:
        walk(root, Reach(chance[root], 1., 1., (), ()))
    return reaches, values


def boundary(forest, histories, roots, side, chance):
    """Group by opponent private history; exclude its own reach from chance.

    Zero mass groups are reported as unsupported with no invented exit value.
    This function does not attach new roots or erase unsupported current worlds.
    """
    roots = tuple(roots)
    if not roots or len(set(roots)) != len(roots) or not set(roots) <= set(forest.nodes):
        raise ValueError('Invalid boundary roots')
    forest.rebase(roots, roots, 1)  # Antichain/shape contract.
    reaches, values = profile(forest, chance)
    groups = {}; seen = set()
    for root in roots:
        pair = histories[root]
        if len(pair) != 2 or any(not isinstance(h, int) or h < 0 or h >= 2**64 for h in pair):
            raise ValueError('Both native private-history identities required')
        key = str(pair[1 if side else 0])
        groups.setdefault(key, []).append(root)
    rows = []
    for key, members in groups.items():
        sequences = {reaches[r].black_sequence if side else reaches[r].white_sequence for r in members}
        if len(sequences) != 1:
            raise ValueError('Opponent boundary identity violates within-tree perfect recall')
        # Perfect recall makes the opponent's own sequence reach constant in J.
        own = [reaches[r].white if side else reaches[r].black for r in members]
        opp = [reaches[r].black if side else reaches[r].white for r in members]
        if any(not math.isclose(p, opp[0], rel_tol=1e-12, abs_tol=0.) for p in opp):
            raise ValueError('Inconsistent opponent sequence reach')
        masses = [reaches[r].chance * p for r, p in zip(members, own)]
        mass = math.fsum(masses)
        q = [p / mass for p in masses] if mass > 0 else None
        exit_value = math.fsum(p * values[r] * (-1 if side else 1) for r, p in zip(members, q)) if q is not None else None
        rows.append(dict(information=key, roots=members, counterfactualMass=mass,
                         opponentSequenceReach=opp[0], conditionalChance=q,
                         opponentExitValue=exit_value, supported=mass > 0))
        seen.update(members)
    total = math.fsum(row['counterfactualMass'] for row in rows)
    for row in rows:
        row['groupChance'] = row['counterfactualMass'] / total if total > 0 else None
    return dict(side=side, groups=rows, totalCounterfactualMass=total,
                supportedRoots=sum(len(row['roots']) for row in rows if row['supported']),
                unsupportedRoots=sum(len(row['roots']) for row in rows if not row['supported']),
                preRootRecallVerified=False, usesOldGadgetWeightsAsChance=False,
                profileValuesNotBestResponses=True, whiteValues={r: values[r] for r in roots})


class Resolve:
    """Grouped follow/exit gadget with a simultaneous fixed-profile PCFR+ pass.

    Uses a single entrance decision per opponent information set. This basic
    Resolve construction has zero reach gifts; Maxmargin is a separate regime.
    The core API accepts chance and entrance separately so both players' CF
    regrets include chance but only our regrets include the opponent entrance.
    """
    def __init__(self, boundary_record, mapping):
        self.side = boundary_record['side']
        rows = boundary_record['groups']
        if not rows or any(not r['supported'] for r in rows):
            raise ValueError('Unsupported boundary: caller must explicitly repair or cold-start')
        self.groups = rows
        self.roots = [mapping[r] for row in rows for r in row['roots']]
        if len(set(self.roots)) != len(self.roots):
            raise ValueError('History mapping must be injective')
        self.chance = [row['groupChance'] * q for row in rows for q in row['conditionalChance']]
        self.regrets = {r['information']: [0., 0.] for r in rows}
        self.last = {r['information']: [0., 0.] for r in rows}

    def probabilities(self):
        result = {}
        for key, regrets in self.regrets.items():
            positive = [max(0., r + l) for r, l in zip(regrets, self.last[key])]
            total = sum(positive)
            result[key] = [p / total for p in positive] if total > 0 else [.5, .5]
        return result

    def step(self, engine):
        pi = self.probabilities()
        entrance = [pi[row['information']][0] for row in self.groups for _ in row['roots']]
        # Returns pre-update white values. Core and gadget see the SAME profile.
        values = engine.equilibrium_pass_continual(self.roots, self.side, self.chance, entrance)
        offset = 0; updates = {}
        for row in self.groups:
            count = len(row['roots']); key = row['information']
            follow = math.fsum(q * v * (-1 if self.side else 1)
                              for q, v in zip(row['conditionalChance'], values[offset:offset+count]))
            actions = [follow, row['opponentExitValue']]
            value = math.fsum(p * v for p, v in zip(pi[key], actions))
            delta = [row['groupChance'] * (v - value) for v in actions]
            self.regrets[key] = [max(0., r + d) for r, d in zip(self.regrets[key], delta)]
            self.last[key] = delta
            updates[key] = dict(probabilities=pi[key], actionValues=actions, deltas=delta)
            offset += count
        return updates
