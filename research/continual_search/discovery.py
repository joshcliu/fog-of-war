"""Opt-in, decision-directed world discovery in a cold current subgame.

This is deliberate support enrichment, NOT posterior sampling. Existing random
roots remain; new witnesses get the same informed-opponent root convention as
other roots. The Resolve/Maxmargin learner may concentrate on them. No action is
overridden and no claim of full-game safety or calibrated threat probability is
made. Optimizers restart when the support changes; analyzed structure survives.
"""
import copy
import random
import time

from research.continual_search import entry_model
from research.continual_search.mixed_resolve import MixedResolve
from research.continual_search.session_balanced import Session as Base


def physical_key(fen):
    from referee import FowBoard, position_key
    b = FowBoard(fen)
    return position_key(b), b.halfmove_clock, b.fullmove_number


def witnesses(worlds, represented, move, side, *, seed, probe_limit=4096,
              additions=8, check=lambda: None):
    """Bounded uniform probe, then stratified immediate king-capture witnesses.

    The oracle only reads compatible hypothetical positions. The complete pool
    scan and both selections are logged. Random is the matched-size comparator.
    Only new physical roots are deduplicated: retained history nodes are not.
    """
    from referee import FowBoard
    started = time.monotonic(); rng = random.Random(seed)
    existing = {physical_key(f) for f in represented}; unique = {}
    for fen in worlds:
        check(); k = physical_key(fen)
        if k not in existing: unique.setdefault(k, fen)
    remaining = sorted(unique.values())
    pool = rng.sample(remaining, min(probe_limit, len(remaining)))
    buckets = {}
    for fen in pool:
        check(); b = FowBoard(fen); b.push(move)
        if b.king(not side) is None: continue
        king = b.king(side)
        if king is None: raise ValueError('Own king vanished after a private legal action')
        attackers = tuple((s, b.piece_type_at(s)) for s in b.attackers(not side, king))
        if attackers: buckets.setdefault(attackers, []).append(fen)
    count = min(additions, len(pool))
    # Seeded, round-robin attack signatures avoid filling the witness allowance
    # with one duplicated attack pattern when several were discovered.
    keys = sorted(buckets); rng.shuffle(keys)
    for values in buckets.values(): rng.shuffle(values)
    selected = []; offset = 0
    while len(selected) < count:
        changed = False
        for key in keys:
            if offset < len(buckets[key]):
                selected.append(buckets[key][offset]); changed = True
                if len(selected) == count: break
        if not changed: break
        offset += 1
    witness_count = len(selected); seen = set(selected)
    fill = [fen for fen in pool if fen not in seen]
    selected.extend(rng.sample(fill, count-len(selected)))
    uniform = random.Random(seed+1).sample(pool, count)
    return dict(directed=selected, random=uniform, probe=pool,
                witnessGroups=[dict(attackers=k, fens=v) for k, v in sorted(buckets.items())],
                witnessCount=sum(map(len, buckets.values())), selectedWitnesses=witness_count,
                proposedMove=move.uci(), probeCount=len(pool), remainingWorlds=len(remaining),
                seconds=time.monotonic()-started, posteriorSampling=False)


class Session(Base):
    """Same-information refinement; current implementation accepts cold roots only."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._refining = False
        self._record = None
        self.refinement_audit = None

    def _prepare(self, fens, view, transition, evaluator, rules):
        if not self._refining:
            result = super()._prepare(fens, view, transition, evaluator, rules)
            self._record = dict(side=self.side, groups=copy.deepcopy(result[3].groups))
            return result
        from referee import FowBoard, fow_moves, observation
        old = self.state
        if old is None or view != old.view or transition is not None:
            raise ValueError('Discovery refinement must stay at the same private endpoint')
        if old.roots != old.current or any(r['origin'] != 'new-informed-opponent' for r in self._record['groups']):
            raise ValueError('This diagnostic supports cold informed roots only')
        self.check(); started = time.monotonic()
        engine, pairs, _ = old.engine.fork_continual(old.roots, *self.random_state())
        mapping = dict(pairs); roots = [mapping[r] for r in old.roots]
        current = [mapping[r] for r in old.current]
        record = copy.deepcopy(self._record)
        for row in record['groups']: row['roots'] = [mapping[r] for r in row['roots']]
        represented = {physical_key(engine.node_fen(r)) for r in current}
        identities = {engine.continual_history(n)[1 if self.side else 0]
                      for n in range(engine.memory_stats()['n_nodes'])}
        retained = engine.memory_stats()['n_nodes']; new = []
        self.refinement_audit = dict(mapping=pairs, old=old, new=engine)
        for fen in fens:
            self.check(); b = FowBoard(fen); key = physical_key(fen)
            if b.turn != self.side or observation(b, self.side) != view:
                raise ValueError('Discovery world contradicts private observation')
            if key in represented: raise ValueError('Duplicate added physical world')
            required = 1 + len(list(fow_moves(b)))
            if engine.memory_stats()['n_nodes'] + required > self.node_limit:
                raise ValueError('Insufficient capacity for a complete discovery root')
            value = evaluator.evaluate(b, self.side); self.check()
            identity = self.rng.getrandbits(64)
            while identity in identities: identity = self.rng.getrandbits(64)
            root = engine.add_informed_root(fen, current[0], identity)
            identities.add(identity); represented.add(key); roots.append(root); current.append(root)
            # Same cold-root alternate convention as the first phase. Do not
            # substitute the first phase's value and conflate root discovery
            # with a new blueprint or an unqualified safety guarantee.
            entry_model.add_new_group(record, root, identity, value, 1.)
            self._expand(engine, root, evaluator, rules); new.append(root)
        actions = [set(engine.node_children(r)[0]) for r in current]
        if not actions[0] or any(a != actions[0] for a in actions):
            raise ValueError('Incomplete discovery action coverage')
        if len({engine.node_infoset(r) for r in current}) != 1:
            raise ValueError('Discovery split the current private information set')
        entry_model.resolve_prior(record)
        resolver = MixedResolve(record, {r:r for r in roots})
        self._record = copy.deepcopy(record); self.epoch += 1
        self.report.update(newRoots=len(new), carriedNodes=retained,
            carriedExpanded=sum(bool(old.engine.node_children(n)[0]) for n in mapping),
            carriedCurrent=len(old.current), coldReason='same-turn-support-refinement',
            transferSeconds=time.monotonic()-started, discovery=True,
            newRootIds=new, retainedPhysicalWorlds=len({physical_key(old.engine.node_fen(r)) for r in old.current}),
            groupPrior=resolver.alpha, optimizerReset=True, posteriorSampling=False)
        return engine, roots, current, resolver, f'continual-{self.epoch}'

    def reconsider(self, fens, view, legal, evaluator, rules, *, iterations):
        old = self.state; record = copy.deepcopy(self._record)
        self._refining = True
        try:
            return self.solve(fens, view, None, legal, evaluator, rules, iterations=iterations)
        except BaseException:
            # A failed preparation never erases the last completed analysis.
            self.state = old; self._record = record
            raise
        finally:
            self._refining = False
