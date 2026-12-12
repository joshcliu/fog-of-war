"""Post-game independent accounting and private-history witness review.

Runs no candidate, evaluator or search. The referee board is reconstructed only
after games terminate, for integrity checks and explicitly post-hoc diagnostics.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_witness(witness, observations, own_moves, side, start, end):
    import chess
    import referee
    target, initial, actions = witness
    board = referee.FowBoard(initial)
    assert len(actions) == end - start
    assert referee.observation(board, side) == observations[start]
    for ply, action in enumerate(actions, start + 1):
        move = chess.Move(action[0], action[1], promotion=action[2] or None)
        assert move in referee.fow_moves(board)
        if (ply % 2 == 1) == side:
            assert move.uci() == own_moves[str(ply)]
        board.push(move)
        assert referee.observation(board, side) == observations[ply]
    assert board.fen(en_passant='xfen') == referee.FowBoard(target).fen(en_passant='xfen')


def paired_interval(games):
    groups = defaultdict(list)
    for game in games:
        groups[game['seed']].append(game['score'])
    assert len(groups) == 12 and all(len(scores) == 2 for scores in groups.values())
    values = [sum(scores) / 2 for _, scores in sorted(groups.items())]
    rng = random.Random(101390001)
    draws = sorted(sum(rng.choices(values, k=12)) / 12 for _ in range(20000))
    return [draws[499], draws[19499]]


def main():
    import chess
    import referee
    from benchmarks.compute_slot import compute_slot
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    review = read(args.plan)
    with compute_slot(review['id']):
        for path, digest in review['hashes'].items():
            assert sha(ROOT / path) == digest, path
        plan = read(ROOT / review['studyPlan'])
        folder = ROOT / plan['output']
        assert not read(folder / 'terminal.json')['failed']
        before = read(folder / 'inputs-before.json')
        assert before == read(folder / 'inputs-after.json')
        assert before == read(folder / 'frozen-manifest.json')['hashes']
        assert all(before[path] == digest for path, digest in plan['remoteHashes'].items())
        for path, digest in plan['hashes'].items():
            assert sha(ROOT / path) == digest, path
        assert read(folder / 'contracts/result.json')['passed']
        assert read(folder / 'qualification.json')['passed']
        qualification_witnesses = 0
        qualification_searches = 0
        for index, case in enumerate(plan['cases']):
            arms = {arm: read(folder / f'qualification-{index}-{arm}/result.json')
                    for arm in ('parent', 'off', 'on-main', 'on-empty')}
            assert all(record['passed'] for record in arms.values())
            assert arms['parent']['fixed'] == arms['off']['fixed'] == arms['on-main']['fixed']
            row = arms['on-empty']['row']
            feature = read(ROOT / case['private'])
            info = row['streamingRecovery']
            assert info['usingWitnesses'] and not row['mainCurrentWorlds']
            for witness in info['witnesses']:
                check_witness(witness, feature['observations'], feature['ownMoves'],
                              feature['side'] == 'white', info['checkpointPly'], row['ply'])
                qualification_witnesses += 1
            assert set(row['roots']) <= {w[0] for w in info['witnesses']}
            qualification_searches += bool(row['roots']) and row['source'] in ('search', 'search_checkpoint')
        assert qualification_searches > 0
        evidence = []
        counters = defaultdict(Counter)
        maxima = defaultdict(float)
        witness_turns = []
        corrupted_rejected = False
        for stage in ('safety', 'screen'):
            for spec in plan[stage]:
                game_dir = folder / spec['id'] / 'game'
                replay = read(game_dir / 'replay.json')
                summary = read(game_dir / 'summary.json')
                audit = read(game_dir / 'audit.json')
                assert audit['passed'] and not replay.get('failedSide') and not replay.get('warnings')
                assert all(summary[key] == value for key, value in spec.items())
                clock_rule = plan['timeControls'][stage]
                assert replay['timeControl'] == clock_rule
                frames = replay['frames']
                board = referee.FowBoard()
                positions = []
                repetitions = Counter()
                for ply, frame in enumerate(frames):
                    assert frame['ply'] == ply
                    if ply:
                        move = chess.Move.from_uci(frame['move'])
                        assert move in referee.fow_moves(board)
                        board.push(move)
                    repetitions[referee.position_key(board)] += 1
                    positions.append(board.copy())
                    assert frame['board'] == ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
                    for side, color in ((True, 'white'), (False, 'black')):
                        assert frame[color] == referee.observation(board, side)
                assert referee.outcome(board, repetitions) == (replay['result'], replay['reason'])
                score = .5 if replay['result'] == '1/2-1/2' else float(replay['result'] == ('1-0' if spec['white'] else '0-1'))
                assert summary['score'] == score and summary['plies'] == len(frames) - 1
                assert summary['result'] == replay['result'] and summary['reason'] == replay['reason']
                assert not summary['failure']
                candidate_rows = []
                for actor in ('candidate', 'opponent'):
                    side = spec['white'] if actor == 'candidate' else not spec['white']
                    color = 'white' if side else 'black'
                    offset = int(not side)
                    rows = [json.loads(line) for line in (game_dir / (actor + '-metrics.jsonl')).read_text().splitlines()]
                    turns = list(range(offset, len(frames) - 1, 2))
                    assert len(rows) == len(turns)
                    stats = counters[stage + '-' + actor]
                    previous = -1
                    if actor == 'candidate':
                        candidate_rows = rows
                        startup = read_jsonl(game_dir / 'candidate-metrics.startup.jsonl')[0]
                        assert startup['nativeSha256'] == plan['qualifiedNativeSha256']
                        assert startup['patchSha256'] == plan['hashes']['benchmarks/suffix_witness/controller.py']
                        assert startup['mode'] == 'on'
                    for row, ply in zip(rows, turns):
                        frame, after = frames[ply:ply + 2]
                        assert row['ply'] == ply and row['move'] == after['move']
                        clock = frame['clocks'][offset]
                        assert math.isclose(row['inputClockSeconds'], clock, abs_tol=5.01e-7)
                        charged = clock + clock_rule['incrementSeconds'] - after['clocks'][offset]
                        assert charged >= 0 and after['clocks'][offset] > 0
                        assert frame['clocks'][1-offset] == after['clocks'][1-offset]
                        budget = min(max(0, clock-min(.25, .1*clock)), min(5., .8*clock_rule['incrementSeconds']+max(0, clock-10)/50))
                        assert math.isclose(row['budgetSeconds'], budget, abs_tol=2e-6)
                        assert row['decisionSeconds'] <= budget + plan['maxOvershootSeconds']
                        assert -.02 <= charged-row['decisionSeconds'] <= plan['maxTransportGapSeconds']
                        assert not row['uci']['hardKills'] and not row['uci']['restarts']
                        for guard in row['guards']:
                            assert guard['completed'] or guard['input'] == guard['output']
                        stats['decisions'] += 1
                        stats['emergency'] += row['source'] == 'emergency'
                        stats['emptySearchableBelief'] += row['currentWorlds'] == 0
                        stats['loggedErrors'] += bool(row['error'])
                        maxima['decisionSeconds'] = max(maxima['decisionSeconds'], row['decisionSeconds'])
                        maxima['chargedSeconds'] = max(maxima['chargedSeconds'], charged)
                        if actor != 'candidate':
                            continue
                        assert row['privateInputs'] == [frames[t][color] for t in range(previous+1, ply+1)]
                        previous = ply
                        info = row['streamingRecovery']
                        assert info['enabled'] and 0 <= info['calls'] <= 8
                        assert row['mainCurrentWorlds'] == info['mainWorlds']
                        assert row['currentWorlds'] == (info['mainWorlds'] or info['witnessWorlds'])
                        assert info['recoverySeconds'] <= .80
                        stats['mainEmpty'] += info['mainWorlds'] == 0
                        stats['recoveryAttempts'] += info['attempted']
                        stats['witnessTurns'] += info['usingWitnesses']
                        stats['checkpointCaptures'] += info['checkpointSeconds'] > 0
                        maxima['checkpointSeconds'] = max(maxima['checkpointSeconds'], info['checkpointSeconds'])
                        maxima['recoverySeconds'] = max(maxima['recoverySeconds'], info['recoverySeconds'])
                        if not info['usingWitnesses']:
                            assert not info['witnesses'] and row['snapshot']['coverage'] != 'witness'
                            continue
                        assert not info['mainWorlds'] and info['witnessWorlds'] == len(info['witnesses']) > 0
                        assert row['snapshot']['coverage'] == 'witness'
                        assert set(row['roots']) <= {w[0] for w in info['witnesses']}
                        observations = [f[color] for f in frames]
                        own = {str(f['ply']): f['move'] for f in frames[1:] if (f['ply'] % 2 == 1) == side}
                        for witness in info['witnesses']:
                            check_witness(witness, observations, own, side, info['checkpointPly'], ply)
                            stats['witnessesIndependentlyReplayed'] += 1
                            if not corrupted_rejected:
                                corrupted = json.loads(json.dumps(witness))
                                corrupted[2][0] = [0, 0, 0]
                                try:
                                    check_witness(corrupted, observations, own, side, info['checkpointPly'], ply)
                                except AssertionError:
                                    corrupted_rejected = True
                                else:
                                    raise AssertionError('Corrupted witness accepted')
                        placement = positions[ply].board_fen()
                        truth_present = any(referee.FowBoard(w[0]).board_fen() == placement for w in info['witnesses'])
                        searched = row['source'] in ('search', 'search_checkpoint') and bool(row['roots'])
                        stats['witnessSearchTurns'] += searched
                        stats['witnessTruthPresentPosthoc'] += truth_present
                        witness_turns.append(dict(game=spec['id'], stage=stage, ply=ply, searched=searched,
                            worlds=info['witnessWorlds'], actualPlacementPresentPosthoc=truth_present,
                            source=row['source'], move=row['move'], checkpoint=info['checkpointPly']))
                maxima['botRssBytes'] = max(maxima['botRssBytes'], audit['maximumBotRssBytes'])
                final = candidate_rows[-1]
                info = final['streamingRecovery']
                # Referee truth and root-danger annotations are descriptive only;
                # no decisions or game-selection rules depend on these fields.
                final_ply = final['ply']
                actual = positions[final_ply].copy()
                chosen = chess.Move.from_uci(final['move'])
                actual.push(chosen)
                king = actual.king(spec['white'])
                actual_danger = king is not None and actual.is_attacked_by(not spec['white'], king)
                represented_danger = 0
                represented_truth = 0
                for fen in final['roots']:
                    hypothetical = referee.FowBoard(fen)
                    represented_truth += hypothetical.board_fen() == positions[final_ply].board_fen()
                    assert chosen in referee.fow_moves(hypothetical)
                    hypothetical.push(chosen)
                    king = hypothetical.king(spec['white'])
                    represented_danger += king is not None and hypothetical.is_attacked_by(not spec['white'], king)
                material_values = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
                material = sum((1 if piece.color == spec['white'] else -1) * material_values[piece.symbol().lower()]
                               for piece in positions[final_ply].piece_map().values())
                evidence.append(dict(**summary, recoveryAttempts=sum(r['streamingRecovery']['attempted'] for r in candidate_rows),
                    recoveredTurns=sum(r['streamingRecovery']['usingWitnesses'] for r in candidate_rows),
                    emergencyTurns=sum(r['source'] == 'emergency' for r in candidate_rows),
                    emptyMainBeforeRecoveryAvailable=sum(r['mainCurrentWorlds'] == 0 and r['streamingRecovery']['checkpointPly'] is None for r in candidate_rows),
                    emptyMainAfterExpiry=sum(r['mainCurrentWorlds'] == 0 and bool(r['streamingRecovery']['expired']) for r in candidate_rows),
                    finalExpiry=info['expired'], finalDecision=dict(ply=final['ply'],move=final['move'],
                    source=final['source'],mainWorlds=final['mainCurrentWorlds'],searchableWorlds=final['currentWorlds'],
                    roots=len(final['roots']),actualImmediateKingDangerPosthoc=actual_danger,
                    rootsWithImmediateKingDanger=represented_danger,rootsWithActualPlacementPosthoc=represented_truth,
                    materialDifferencePosthoc=material,privateObservation=frames[final_ply]['white' if spec['white'] else 'black'])))
        strength = [g for g in evidence if g['stage'] == 'screen']
        result = dict(games=len(strength),points=sum(g['score'] for g in strength),
            wins=sum(g['score']==1 for g in strength),draws=sum(g['score']==.5 for g in strength),
            losses=sum(g['score']==0 for g in strength),forfeits=0)
        gate = read(folder / 'gate.json')
        assert gate['clean'] and gate['completed']
        assert all(gate['results']['fogitos-v5'][k] == v for k, v in result.items())
        assert gate['advanced'] == (result['points'] >= plan['minimumPoints'])
        result['pairedBootstrap95'] = paired_interval(strength)
        output = dict(passed=True,sourcePins=len(plan['hashes']),remoteBeforeAfterPins=len(before),
            qualificationWitnesses=qualification_witnesses,qualificationSearches=qualification_searches,
            results=result,advanced=gate['advanced'],counters={k:dict(v) for k,v in counters.items()},
            maxima=dict(maxima),witnessTurns=witness_turns,evidence=evidence,
            corruptedWitnessRejected=corrupted_rejected,truthOnlyPosthoc=True,
            arenaUpload=False,defaultChanged=False,reviewerSha256=sha(Path(__file__)))
        target = ROOT / review['output']
        target.mkdir(exist_ok=False)
        (target / 'review.json').write_text(json.dumps(output,indent=2)+'\n')
        print(json.dumps({k:v for k,v in output.items() if k not in ('evidence','witnessTurns')},indent=2))


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


if __name__ == '__main__':
    main()
