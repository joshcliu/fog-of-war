"""Inspect native information partitions without solving or selecting a move.

Inputs are saved player-private hypothetical worlds. This neither changes a
tree's keys nor assumes that a paper-level difference is a playing defect.
"""
import argparse
from collections import deque
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def key(value):
    return hashlib.sha256(json.dumps(value, separators=(',', ':')).encode()).hexdigest()


def semantic_board_state(board):
    # Native nodes serialize XFEN. An unusable raw-FEN EP target grants no
    # action or visibility, but a pseudo-legal (even pinned) EP right matters.
    ep = board.ep_square if any(board.generate_pseudo_legal_ep()) else None
    return key([board.board_fen(), board.turn, int(board.castling_rights), ep])


def conflicts(records):
    """Retain the first witness per native infoset; never select by game outcome."""
    first = {}
    memory, singleton = {}, {}
    for record in records:
        group = (record['actor'], record['infoset'])
        if group not in first:
            first[group] = record
            continue
        old = first[group]
        if old['privateHistory'] != record['privateHistory']:
            memory.setdefault(group, [old, record])
        if record['opponent'] and old['rootState'] != record['rootState']:
            singleton.setdefault(group, [old, record])
    return list(memory.values()), list(singleton.values())


def contracts():
    a = dict(actor=False, infoset=8, privateHistory='one', opponent=True, rootState='a')
    b = dict(a, rootState='b')
    c = dict(b, privateHistory='two')
    assert conflicts([a, a]) == ([], [])
    assert tuple(map(len, conflicts([a, b]))) == (0, 1)
    assert tuple(map(len, conflicts([a, c]))) == (1, 1)
    assert conflicts([a, dict(c, infoset=9)]) == ([], [])
    assert conflicts([a, dict(c, actor=True)]) == ([], [])
    assert tuple(map(len, conflicts([dict(a, opponent=False), dict(c, opponent=False)]))) == (1, 0)
    import chess
    from referee import FowBoard, observation, fow_moves
    boards = [FowBoard(), FowBoard('4k3/8/8/8/3pP3/8/8/4K3 b - e3 0 1'),
              FowBoard('k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1')]
    boards[0].push(chess.Move.from_uci('e2e4'))
    for index, board in enumerate(boards):
        no_ep = board.copy(stack=False); no_ep.ep_square = None
        same = semantic_board_state(board) == semantic_board_state(no_ep)
        assert same == (index == 0)
        if index == 0:
            assert observation(board, board.turn) == observation(no_ep, no_ep.turn)
            assert set(fow_moves(board)) == set(fow_moves(no_ep))
        else:
            assert set(fow_moves(board)) != set(fow_moves(no_ep))
    assert not chess.Board(boards[2].fen(en_passant='fen')).has_legal_en_passant()
    return dict(passed=True, controls=9, epControls=3, newGames=0, newPolicyDecisions=0)


def probe(plan, index):
    import chess
    import fow_rust
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_counterfactual_repair.partition import canonical

    native_path = Path(fow_rust.fow_rust.__file__).resolve()
    relative = str(native_path.relative_to(ROOT))
    assert sha(native_path) == plan['hashes'][relative]
    case = plan['cases'][index]
    data = read(ROOT/case['feature'])
    own = data['color'] == 'white'
    # Stable, outcome-independent prefix; report the bounded coverage explicitly.
    fens = sorted(set(data['roots']))[:plan['maximumRoots']]
    assert fens and len(data['observations'][-1]) == 64
    state = random.Random(plan['seedStart']+index).getstate()[1]
    engine = fow_rust.EqEngine(list(state[:624]), state[624])
    engine.set_private_castling(True)
    records, queue, depths = [], deque(), {}
    root_infosets, root_observations, root_actions = set(), set(), set()

    def rights(board, color):
        return int(board.castling_rights & (chess.BB_RANK_1 if color else chess.BB_RANK_8))

    def history_start(board, color):
        return key([observation(board, color), rights(board, color)])

    def remember(previous, before, after, color, move):
        # Only the modeled player's own observations, own action and own rights.
        # This is an independent, explicit-memory comparator, not a new policy.
        lost = int(before.occupied_co[color] & ~after.occupied_co[color])
        return key([previous, observation(after, color), rights(after, color),
                    lost if before.turn != color else 0,
                    move if before.turn == color else None])

    def record(node, board, depth, root_state, histories, moves):
        if engine.node_is_terminal(node):
            return
        records.append(dict(node=node, actor=bool(board.turn), opponent=board.turn != own,
                            infoset=engine.node_infoset(node), rootState=root_state,
                            privateHistory=histories[int(board.turn)], depth=depth,
                            fen=board.fen(en_passant='fen'), moves=moves))
        depths[depth] = depths.get(depth, 0)+1

    for fen in fens:
        board = FowBoard(fen)
        assert board.turn == own
        obs = observation(board, own)
        assert obs == data['observations'][-1], 'Root does not match saved private endpoint'
        root_observations.add(obs)
        root_actions.add(tuple(sorted(m.uci() for m in fow_moves(board))))
        node = engine.add_root_from_fen(fen)
        root_infosets.add(engine.node_infoset(node))
        histories = (history_start(board, False), history_start(board, True))
        root_state = semantic_board_state(board)
        record(node, board, 0, root_state, histories, [])
        queue.append((node, board, 0, root_state, histories, []))
    assert len(root_observations) == len(root_actions) == len(root_infosets) == 1

    expanded, stopped = 0, False
    while queue:
        node, board, depth, root_state, histories, moves = queue.popleft()
        if depth >= plan['maximumDepth'] or engine.node_is_terminal(node):
            continue
        # The arena terminates when the player who just moved exposes its king.
        # Do not use impossible post-game descendants as evidence of bad recall.
        king = board.king(not board.turn)
        if king is None or board.is_attacked_by(board.turn, king):
            continue
        legal = fow_moves(board)
        if engine.tree_kluss_sizes()[0]+len(legal) > plan['maximumNodes']:
            stopped = True
            break
        engine.expand_node(node, own)
        keys, children = engine.node_children(node)
        native_moves = [canonical(board, k) for k in keys]
        assert len(native_moves) == len(set(native_moves))
        assert sorted(native_moves) == sorted(m.uci() for m in legal), 'Native/referee action mismatch'
        expanded += 1
        for uci, child in sorted(zip(native_moves, children)):
            after = board.copy(stack=False)
            after.push(chess.Move.from_uci(uci))
            native_after = FowBoard(engine.node_fen(child))
            assert semantic_board_state(after) == semantic_board_state(native_after), 'Native/referee transition mismatch'
            next_history = tuple(remember(histories[int(c)], board, after, c, uci) for c in (False, True))
            next_moves = moves+[uci]
            record(child, after, depth+1, root_state, next_history, next_moves)
            queue.append((child, after, depth+1, root_state, next_history, next_moves))

    memory, singleton = conflicts(records)
    return dict(passed=True, id=case['id'], seed=plan['seedStart']+index,
                savedRoots=len(data['roots']), checkedRoots=len(fens), expanded=expanded,
                nodes=engine.tree_kluss_sizes()[0], depths=depths, capReached=stopped,
                remainingQueue=len(queue), privateMemoryMergedInfosets=len(memory),
                opponentSingletonMergedInfosets=len(singleton),
                memoryWitnesses=memory[:plan['maximumWitnesses']],
                singletonWitnesses=singleton[:plan['maximumWitnesses']],
                nativePath=relative, nativeSha256=sha(native_path),
                sampledHypotheticalWorldsOnly=True, refereeTruthInputs=False,
                newGames=0, newPolicyDecisions=0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--index', type=int)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--contracts', action='store_true')
    args = parser.parse_args()
    plan = read(args.plan)
    if args.contracts:
        save(args.output/'result.json', contracts())
        return
    if args.index is not None:
        save(args.output/'result.json', probe(plan, args.index))
        return
    with locked_job(args.plan) as job:
        job.env['PYTHONPATH'] = os.pathsep.join([str(ROOT/plan['native']), str(ROOT)])
        python = job.runtime['pythonPath']
        folder = job.run('contracts', [python, __file__, '--plan', args.plan.resolve(),
                        '--contracts', '--output', job.out/'contracts'], 60)
        assert read(folder/'result.json')['passed']
        results = []
        for index in range(len(plan['cases'])):
            folder = job.run(f'case-{index}', [python, __file__, '--plan', args.plan.resolve(),
                            '--index', index, '--output', job.out/f'case-{index}'], plan['processSeconds'])
            results.append(read(folder/'result.json'))
            assert results[-1]['passed']
        found = any(r['privateMemoryMergedInfosets'] or r['opponentSingletonMergedInfosets'] for r in results)
        save(job.out/'gate.json', dict(passed=True, mechanismFound=found, results=results,
            completedAt=datetime.now(timezone.utc).isoformat(), protocolSha256=sha(args.plan),
            strengthEvidence=False, newGames=0, newPolicyDecisions=0, defaultChanged=False,
            next=('Independently inspect witnesses and measure value impact before proposing a patch.' if found
                  else 'No actionable merge in this bounded corpus; do not add a root-identity patch on this evidence.'),
            limitations='A bounded structural diagnostic, not equivalence proof, opponent modeling validation or strength evidence.'))


if __name__ == '__main__':
    main()
