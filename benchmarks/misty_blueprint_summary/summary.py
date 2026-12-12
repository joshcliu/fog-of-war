"""Read-only two-ply summaries; not installed in a playing controller.

The distribution uses equal prior sampled-root mass and the solved opponent
reply policy, conditional on a specified own action. It is a model forecast,
not a posterior probability or a full Obscuro information-set reconstruction.
"""
import math
import time


def position_key(fen):
    # Keep rights, raw en-passant and counters; placement-only matching can
    # silently identify states with different continuations. Inputs are native
    # serialized FENs or validated private roots. Do not repeatedly reconstruct
    # chess.Board just to round-trip this already serialized identity.
    fields = fen.split()
    assert len(fields) == 6 and fields[1] in ('w', 'b')
    assert int(fields[4]) >= 0 and int(fields[5]) >= 1
    return ' '.join(fields)


def aggregate(paths):
    buckets = {}
    for path in paths:
        mass, value = path['mass'], path['opponentValue']
        assert math.isfinite(mass) and mass >= 0
        assert math.isfinite(value) and -1.00000001 <= value <= 1.00000001
        key = position_key(path['fen'])
        item = buckets.setdefault(key, dict(mass=0., numerator=0., paths=0))
        item['mass'] += mass
        item['numerator'] += mass*value
        item['paths'] += 1
    return {key:dict(mass=item['mass'], opponentValue=item['numerator']/item['mass'],
                     paths=item['paths'])
            for key,item in buckets.items() if item['mass'] > 0}


def canonical_move(move, board):
    import chess
    home = 0 if board.turn else 56
    if (board.king(board.turn) == move.from_square == home+4
            and move.to_square in (home, home+7)):
        return chess.Move(home+4, home+(2 if move.to_square == home else 6))
    return move


def extract(engine, roots, rules, perspective, action, *, seconds=.025):
    """All-or-nothing export from a completed tree; no mutation or RNG use."""
    import chess
    started = time.monotonic()
    end = started+seconds
    paths = []
    expanded = 0
    for root in roots:
        if time.monotonic() >= end:
            return dict(completed=False, reason='readout deadline', seconds=time.monotonic()-started)
        root_fen = engine.node_fen(root)
        board = chess.Board(root_fen)
        assert board.turn == perspective
        children = engine.node_children(root)
        if children is None:
            continue
        keys,nodes = children
        matching = [n for k,n in zip(keys,nodes,strict=True)
                    if canonical_move(rules.decode_action_key(k),board) == action]
        assert len(matching) <= 1
        if not matching:
            continue
        reply = matching[0]
        children = engine.node_children(reply)
        if children is None or not children[0]:
            continue
        keys,nodes = children
        info = engine.node_infoset(reply)
        probabilities = list(engine.current_strategy(info,keys))
        values = list(engine.root_child_values([reply],rules.is_first_player(perspective))[0])
        assert [key for key,_ in values] == list(keys)
        assert len(probabilities) == len(keys)
        assert all(math.isfinite(p) and p >= 0 for p in probabilities)
        assert abs(sum(probabilities)-1) <= 1e-8
        expanded += 1
        for key,node,probability,(_,our_value) in zip(keys,nodes,probabilities,values,strict=True):
            fen = engine.node_fen(node)
            assert fen.split()[1] == ('w' if perspective else 'b')
            paths.append(dict(root=root, rootFen=root_fen, replyInfo=info,
                replyAction=rules.decode_action_key(key).uci(), node=node, fen=fen,
                mass=probability/len(roots), opponentValue=-float(our_value)))
    summary = aggregate(paths)
    elapsed = time.monotonic()-started
    if elapsed >= seconds:
        return dict(completed=False, reason='readout deadline', seconds=elapsed)
    assert sum(item['mass'] for item in summary.values()) <= 1+1e-8
    return dict(completed=True, seconds=elapsed, roots=len(roots), expandedRoots=expanded,
                action=action.uci(), paths=paths, summaries=summary,
                modeledMass=sum(item['mass'] for item in summary.values()),
                privateHypothesesOnly=True)
