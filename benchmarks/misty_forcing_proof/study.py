"""Known-example development and rule contracts; never a playing-strength test."""
import argparse
from collections import Counter
import copy
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save


def check(plan):
    import chess
    from referee import FowBoard, fow_moves, observation, outcome, position_key
    from benchmarks.misty_forcing_proof.proof import certify_move

    fixture = json.loads((ROOT/plan['fixture']).read_text())
    assert set(fixture) == {'input', 'originalMove', 'source', 'privateInputsOnly', 'developmentOnly'}
    assert fixture['privateInputsOnly'] and fixture['developmentOnly']
    args = fixture['input']
    report = dict(checks=[], strengthEvidence=False, newGames=0, controllerInstalled=False,
                  usedRefereeTruth=False, developmentOnly=True)

    def run(name, overrides, expected):
        call = copy.deepcopy(args)
        call.update(overrides)
        call.setdefault('deadline', time.monotonic()+plan['caseSeconds'])
        call.setdefault('max_nodes', plan['maxNodes'])
        result = certify_move(**call)
        report['checks'].append(dict(name=name, status=result['status'], certified=result['certified'],
                                     nodes=result['nodes'], reason=result['reason']))
        save(ROOT/plan['output']/'partial-checks.json', report)
        assert result['status'] == expected, (name, result)
        return result

    proof = run('known private pawn attack', {}, 'proved')
    assert len(proof['worlds']) == 1 and proof['worlds'][0]['replies']
    assert fixture['originalMove'] != args['move']
    report['developmentCertificate'] = proof
    run('recorded quiet move is not eligible', dict(move=fixture['originalMove']), 'ineligible')

    # This independent direct traversal also checks the certificate's reply set,
    # not just its successful flag. No referee game or full-board replay is read.
    board = FowBoard(args['roots'][0]); board.push(chess.Move.from_uci(args['move']))
    expected_replies = sorted(m.uci() for m in fow_moves(board))
    assert expected_replies == [r['reply'] for r in proof['worlds'][0]['replies']]
    for row in proof['worlds'][0]['replies']:
        after = board.copy(stack=False); after.push(chess.Move.from_uci(row['reply']))
        counts = Counter({position_key(board): 1}); counts[position_key(after)] += 1
        assert outcome(after, counts)[0] == '1-0'
        target = after.king(chess.BLACK)
        assert observation(after, chess.WHITE)[target] == 'k'
        assert all(chess.Move.from_uci(m) in fow_moves(after) for m in row['visibleKingCaptures'])

    # A second privately indistinguishable world supplies an escaping reply.
    # The fixture is synthetic; no full-history reachability claim is made.
    alternative = FowBoard(plan['counterexampleFen'])
    assert observation(alternative, chess.WHITE) == args['private_observation']
    mixed = dict(roots=[*args['roots'], plan['counterexampleFen']],
                 snapshot=dict(args['snapshot'], size=2))
    negative = run('one escaping world refutes optimistic proof', mixed, 'refuted')
    assert negative['completedWorlds'] == 1 and negative['counterexample']['fen'] == plan['counterexampleFen']
    report['counterexample'] = negative['counterexample']
    run('world order does not change refutation', dict(mixed, roots=mixed['roots'][::-1]), 'refuted')

    mirrored = FowBoard(FowBoard(args['roots'][0]).mirror().fen())
    action = chess.Move.from_uci(args['move'])
    mirror_move = chess.Move(chess.square_mirror(action.from_square), chess.square_mirror(action.to_square), action.promotion)
    run('color symmetry', dict(roots=[mirrored.fen()], side=False, move=mirror_move.uci(),
                              private_observation=observation(mirrored, False)), 'proved')
    for key, value in [('inherited_truncation', True), ('dropped_continuations', 1),
                       ('endpoint', args['endpoint']+1), ('digest', 'stale'),
                       ('generation', args['generation']+1)]:
        run('reject '+key, {key: value}, 'ineligible')
    for key, value in [('coverage', 'partial'), ('coverage', 'retained'), ('size', 2)]:
        run('reject snapshot '+key+' '+str(value), {'snapshot': dict(args['snapshot'], **{key: value})}, 'ineligible')
    run('reject duplicate support', dict(roots=args['roots']*2, snapshot=dict(args['snapshot'], size=2)), 'ineligible')
    run('reject changed private observation', {'private_observation': '?'*64}, 'ineligible')
    run('reject empty support', {'roots': [], 'snapshot': dict(args['snapshot'], size=0)}, 'ineligible')
    for limit in sorted({0, 1, proof['nodes']-1}):
        run('deterministic cancellation '+str(limit), {'max_nodes': limit}, 'incomplete')
    run('expired deadline', {'deadline': time.monotonic()-1}, 'incomplete')
    run('exact node allowance completes', {'max_nodes': proof['nodes']}, 'proved')

    # Pawn/capture reset must be valid even near the old 50-move boundary.
    late = FowBoard(args['roots'][0]); late.halfmove_clock = 99
    run('irreversible move clears old halfmove clock', {'roots': [late.fen()]}, 'proved')
    for case in plan['ruleCases']:
        synthetic = FowBoard(case['fen'])
        run(case['id'], dict(roots=[synthetic.fen()], move=case['move'], side=synthetic.turn,
                            private_observation=observation(synthetic, synthetic.turn)), case['expected'])
    report.update(passed=True, checksCount=len(report['checks']), allReplyCount=len(expected_replies),
                  limitations='Known-example and synthetic contracts only. No independent activation gate, live integration, elapsed-game clock simulation or strength evidence.')
    return report


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--check', action='store_true'); args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.check:
        result = check(plan); save(ROOT/plan['output']/'audit.json', result)
        print(json.dumps({k:result[k] for k in ('passed', 'checksCount', 'allReplyCount', 'newGames')}))
        return
    with locked_job(args.plan) as job:
        job.run('contracts', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(), '--check'], plan['wallSeconds']-10)


if __name__ == '__main__':
    main()
