"""Passive independent audit of saved component outputs; never invokes a bot."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.public_policy.private_stream import export_actor

    plan = read(args.plan)
    out = ROOT / plan['output']
    assert read(out / 'protocol.json') == plan
    assert not read(out / 'terminal.json')['failed']
    before = read(out / 'inputs-before.json')
    assert before == read(out / 'inputs-after.json')
    for name, value in {**plan['hashes'], **plan['remoteHashes']}.items():
        assert sha(ROOT / name) == value, name
        assert before[name] == value
    inputs = read(ROOT / plan['inputs'])
    for name, value in inputs['sourceEvidence'].items():
        assert sha(ROOT / name) == value, name
    progress = read(out / 'progress.json')
    assert progress['status'] == 'completed'
    assert sorted(r['index'] for r in progress['attempts']) == list(range(len(inputs['cases'])))
    assert all(r['ok'] for r in progress['attempts'])
    contracts = read(out / 'contracts/result.json')
    assert contracts['passed'] and contracts['syntheticTables'] == 257
    assert len(contracts['rows']) == contracts['comparisons'] == 1028
    bad = 0
    for row in contracts['rows']:
        assert row['moves']['parent'] == row['moves']['off']
        assert row['risks']['on'] <= row['inputRisk']
        bad += row['risks']['parent'] > row['inputRisk']
        if row['table'] == 0:
            assert row['moves']['parent'] == 'b2b3' and row['moves']['on'] == 'a2a3'
    assert bad == contracts['parentViolations'] == contracts['fixed']
    assert contracts['correctedViolations'] == 0

    private_cache = {}
    changed = adverse = 0
    examples = []
    evidence = {}
    for index, case in enumerate(inputs['cases']):
        path = ROOT / case['sourceMetrics']
        key = str(path)
        if key not in private_cache:
            replay = read(path.parent / 'replay.json')
            private_cache[key] = {
                r['features']['ply']: r['features']
                for r in export_actor(replay, case['side'])
            }
        feature = private_cache[key][case['ply']]
        assert case['view'] == feature['view'] and case['legal'] == feature['legal']
        side = case['side'] == 'white'
        for fen in case['roots']:
            board = FowBoard(fen)
            assert board.turn == side and observation(board, side) == case['view']
            assert set(case['values']) <= {m.uci() for m in fow_moves(board)}

        def risk(uci):
            hits = used = 0
            for fen in case['roots']:
                board = chess.Board(fen)
                move = chess.Move.from_uci(uci)
                # Match the frozen function's inherited action eligibility only.
                if move not in board.pseudo_legal_moves and move not in board.legal_moves:
                    continue
                used += 1
                board.push(move)
                king = board.king(side)
                hits += king is not None and any(
                    m.to_square == king for m in fow_moves(FowBoard(board.fen())))
            return dict(hits=hits, used=used, fraction=hits / used if used else 1.)

        folder = out / f'case-{index:03d}'
        result = read(folder / 'result.json')
        assert result['passed'] and result['id'] == case['id']
        assert result['inputRisk'] == risk(case['move'])
        assert len(result['rows']) == 2
        for row in result['rows']:
            for name, arm in row['arms'].items():
                assert arm['completed'] and arm['move'] in case['legal']
                assert len(arm['samples']) == 1
                assert Counter(arm['samples'][0]) == Counter(case['roots'])
                assert row['risks'][name] == risk(arm['move'])
            for field in ('move', 'rng', 'samples'):
                assert row['arms']['parent'][field] == row['arms']['off'][field]
            assert row['risks']['on']['fraction'] <= result['inputRisk']['fraction'] + 1e-12
            changed += row['arms']['parent']['move'] != row['arms']['on']['move']
            if row['risks']['parent']['fraction'] > result['inputRisk']['fraction'] + 1e-12:
                adverse += 1
                examples.append(dict(id=case['id'], mixed=row['mixed'], input=case['move'],
                    parent=row['arms']['parent']['move'], corrected=row['arms']['on']['move'],
                    inputRisk=result['inputRisk'], risks=row['risks']))
        assert Counter((r['arm'], r['at']) for r in result['cancellation']) == Counter(
            (arm, at) for arm in ('parent', 'off', 'on') for at in (1, 3))
        assert all(r['passed'] for r in result['cancellation'])
        evidence[str((folder / 'result.json').relative_to(ROOT))] = sha(folder / 'result.json')
    for label in ['contracts', *[f'case-{i:03d}' for i in range(len(inputs['cases']))]]:
        execution = read(out / label / 'execution.json')
        assert execution['returncode'] == 0 and execution['elapsedSeconds'] < plan['caseSeconds']
        assert execution['peakProcessTreeRssBytes'] < 2 * 1024**3
    gate = read(out / 'gate.json')
    assert gate['passed'] and gate['privateContexts'] == len(inputs['cases'])
    assert adverse > 0 and adverse == gate['parentAdverseRedirects'] == gate['correctedAdverseRedirects']
    assert changed == gate['changedMoves']
    result = dict(passed=True, sourcePins=len(plan['hashes']), runtimePins=len(before),
        contexts=len(inputs['cases']), comparisons=2*len(inputs['cases']),
        syntheticComparisons=1028, parentAdverseRedirects=adverse, correctedAdverseRedirects=adverse,
        changedMoves=changed, examples=examples, evidenceHashes=evidence,
        exactLiveSample=False, strengthEvidence=False, defaultChanged=False)
    with args.output.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('examples','evidenceHashes')}, indent=2))


if __name__ == '__main__':
    main()
