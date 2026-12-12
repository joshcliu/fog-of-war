"""One independent table arbitrates safety overrides; no new native work.

The intervals describe samples from the retained belief, NOT calibrated real
game probabilities. Thresholds are preregistered and not fitted to game scores.
"""
import math
import chess

Z = 2.576  # 99% Wilson intervals, deliberately conservative (not paired CIs).
MIN_LOWER_RISK = .10
VALUE_BAND = .20


def interval(k, n):
    p, z2 = k/n, Z*Z
    center = (p+z2/(2*n))/(1+z2/n)
    radius = Z*math.sqrt(p*(1-p)/n+z2/(4*n*n))/(1+z2/n)
    return center-radius, center+radius


def evidence(turn, move):
    table = turn.king_guard
    if not table or not table.get('completed'):
        return None
    if table['endpoint'] != turn.endpoint or table['digest'] != turn.digest:
        raise ValueError('Stale evidence guard table')
    key, n = move.uci(), table['worlds']
    counts, value = table['counts'].get(key), table['values'].get(key)
    if not n or counts is None or counts[0] != n or value is None or not math.isfinite(value):
        return None
    if not 0 <= counts[1] <= n:
        raise ValueError('Invalid independent risk count')
    return counts[1]/n, value, interval(counts[1], n)


def accept_override(turn, original, proposed):
    if proposed == original:
        return original, 'unchanged'
    if proposed not in turn.legal_moves:
        return original, 'proposal outside private legal set'
    if original.to_square in getattr(turn, 'visible_enemy_kings', ()):
        return original, 'preserve visible royal capture'
    if proposed.to_square in getattr(turn, 'visible_enemy_kings', ()):
        return proposed, 'visible royal capture'
    before, after = evidence(turn, original), evidence(turn, proposed)
    if before is None or after is None:
        return original, 'no complete comparable evidence'
    br, bv, bi = before
    ar, av, ai = after
    if ar > br and av <= bv:
        return original, 'dominated in independent king risk and value'
    if ar <= br and av > bv:
        return proposed, 'better value without increased sampled king risk'
    best = max(turn.king_guard['values'].values())
    if bi[0] >= MIN_LOWER_RISK and ai[1] < bi[0] and best-av <= VALUE_BAND:
        return proposed, 'large separated modeled risk; value comparable'
    return original, 'insufficient evidence for safety override'


def finish(turn, move):
    table = turn.king_guard
    if table and table.get('completed'):
        # Validate identity before any early-return case, including a directly
        # visible capture. Keep the normal audit contract for the actual output.
        if table['endpoint'] != turn.endpoint or table['digest'] != turn.digest:
            raise ValueError('Stale evidence guard table')
        table.update(input=move.uci(), output=move.uci(), changed=False)
    if move.to_square in getattr(turn, 'visible_enemy_kings', ()):
        return move
    current = evidence(turn, move)
    if current is None or current[2][0] < MIN_LOWER_RISK:
        return move
    candidates = []
    for candidate in turn.legal_moves:
        accepted, reason = accept_override(turn, move, candidate)
        if accepted != move:
            e = evidence(turn, accepted)
            if e is not None and e[0] < current[0]:
                candidates.append((e[0], -e[1], accepted.uci(), accepted, reason))
    if not candidates:
        return move
    _, _, _, result, reason = min(candidates)
    turn.evidence_guard.append(dict(stage='final', input=move.uci(), output=result.uci(), reason=reason))
    table.update(changed=True, output=result.uci(), reason=reason)
    return result


def install(runtime, engine):
    """Per-engine proposal wrappers; process-level final dispatch is turn-gated."""
    if not getattr(runtime, '_resilience_final_installed', False):
        parent_finish = runtime.finish_king_guard
        def dispatch(move):
            turn = runtime.CURRENT
            return finish(turn, move) if turn is not None and hasattr(turn, 'evidence_guard') else parent_finish(move)
        runtime.finish_king_guard = dispatch
        runtime._resilience_final_installed = True
    for name in ('_commit_material_check', '_catastrophe_prune'):
        original = getattr(engine, name)
        def wrapped(move, *args, _original=original, _name=name, **kwargs):
            turn = runtime.CURRENT
            if turn is None or not hasattr(turn, 'evidence_guard'):
                return _original(move, *args, **kwargs)
            state = engine.rng.getstate()
            proposed = _original(move, *args, **kwargs)
            accepted, reason = accept_override(turn, move, proposed)
            if accepted != proposed:
                engine.rng.setstate(state)
            if turn.guards and turn.guards[-1]['name'] == _name:
                turn.guards[-1].update(proposalOutput=proposed.uci(), output=accepted.uci(),
                                       evidenceReason=reason)
            runtime.remember_move(accepted, 'evidence:'+_name)
            turn.evidence_guard.append(dict(stage=_name, input=move.uci(),
                proposal=proposed.uci(), output=accepted.uci(), reason=reason))
            return accepted
        setattr(engine, name, wrapped)
