"""Non-playing command, gate and saved-game contracts for the full roster."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save
from benchmarks.misty_validation.harness import contracts, rejected
from benchmarks.misty_goal_roster.match import closed_audit, read


def gate_contracts(plan):
    from benchmarks.misty_goal_roster import study
    design = read(ROOT/plan['targetProtocol'])
    target = read(ROOT/design['selectionProtocol'])
    base = ROOT/target['output']
    # Synthetic completion records are in-memory fixtures only. No real gate
    # is created, edited or made eligible by this test.
    stage = dict(games=24, expectedGames=24, partial=False, points=15, failures=0)
    inputs = {
        str(base/'gate.json'): dict(completed=True, passed=True, stages={'screen':stage}),
        str(base/'progress.json'): dict(status='completed; candidate not promoted', active=None,
                                      selected='catastrophe-shortcircuit'),
        str(ROOT/design['selectionReview']): dict(passed=True, advanced=True,
            actualRuntimeHashesVerified=True, scores={'screen':stage}),
        str(ROOT/design['harnessGate']): dict(passed=True),
    }
    raw_read = study.read; raw_sha = study.sha
    roster = read(ROOT/design['roster'])
    binary_hashes = {str(ROOT/s['binary']):s['binarySha256'] for s in roster['opponents'] if 'binary' in s}
    def accept(p):
        with patch.object(study, 'read', side_effect=lambda q:deepcopy(inputs[str(q)]) if str(q) in inputs else raw_read(q)), \
             patch.object(study, 'sha', side_effect=lambda q:binary_hashes[str(q)] if str(q) in binary_hashes else
                          'synthetic-review' if str(q) == str(ROOT/design['selectionReview']) else raw_sha(q)):
            return study.prerequisites(p, verify=lambda _:None, verify_opponents=lambda *_:None)
    accept(design)
    labels = []
    for label in ('partial', 'score', 'failure', 'unselected', 'active', 'audit', 'audit-score', 'harness', 'candidate', 'opponent'):
        saved = deepcopy(inputs); changed = deepcopy(design)
        if label == 'partial': inputs[str(base/'gate.json')]['stages']['screen']['games'] = 23
        elif label == 'score': inputs[str(base/'gate.json')]['stages']['screen']['points'] = 14.5
        elif label == 'failure': inputs[str(base/'gate.json')]['stages']['screen']['failures'] = 1
        elif label == 'unselected': inputs[str(base/'progress.json')]['selected'] = None
        elif label == 'active': inputs[str(base/'progress.json')]['active'] = 'still-running'
        elif label == 'audit': inputs[str(ROOT/design['selectionReview'])]['passed'] = False
        elif label == 'audit-score': inputs[str(ROOT/design['selectionReview'])]['scores'] = {}
        elif label == 'harness': inputs[str(ROOT/design['harnessGate'])]['passed'] = False
        elif label == 'candidate': changed['bots']['candidate']['flags'].append('--unregistered-feature')
        else: changed['bots']['adaptive']['flags'][3] = '6'
        rejected(lambda:accept(changed)); labels.append(label); inputs.clear(); inputs.update(saved)
    return dict(passed=True, syntheticSelectionMutationsRejected=labels,
                realSelectionGateChecked=False, nativeArtifactsChecked=False)


def fixture(item):
    folder = ROOT/item['folder']; game = read(folder/'summary.json')['games'][0]
    assert read(folder/'audit.json')['passed'] and not game['failure']
    replay = read(folder/game['replay'])
    groups = [[json.loads(s) for s in (folder/f"{game['seed']}-{game['color']}{suffix}").read_text().splitlines()]
              for suffix in ('-metrics.jsonl', '-opponent-metrics.jsonl')]
    source = read(ROOT/item['sourceProtocol'])
    specs = [source['bots'][name] for name in item['botNames']]
    clock = source[item['stage']]
    result = closed_audit(replay, groups, game, specs, clock)
    labels = ['score', 'private-view', 'missing-metric', 'other-clock', 'move', 'failed-side', 'charged-time']
    if '--catastrophe-shortcircuit' in specs[0]['flags']: labels += ['flag', 'partial-guard']
    for label in labels:
        r, rows, g = deepcopy((replay, groups, game))
        if label == 'score': g['score'] = .5 if g['score'] != .5 else 0.
        elif label == 'private-view': r['frames'][1]['black'] = '?'*64
        elif label == 'missing-metric': rows[1].pop()
        elif label == 'other-clock': r['frames'][1]['clocks'][1] += 1
        elif label == 'move': rows[0][0]['move'] = 'a1a8'
        elif label == 'failed-side': r['failedSide'] = 'white'
        elif label == 'charged-time': rows[0][0]['decisionSeconds'] += 1000
        elif label == 'flag': rows[0][0]['catastropheShortcircuit']['enabled'] = False
        else:
            guard = next(g for row in rows[0] for g in row['guards'])
            guard.update(completed=False, output='a1a8')
        rejected(lambda:closed_audit(r, rows, g, specs, clock))
    return dict(passed=True, id=item['id'], decisions=sum(len(r) for r in groups),
                mutationsRejected=labels, report=result, newGames=0)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--case'); args = parser.parse_args(); plan = read(args.plan)
    if args.case:
        if args.case == 'contracts': result = contracts(plan)
        elif args.case == 'selection': result = gate_contracts(plan)
        elif args.case == 'isolation':
            import importlib
            import hashlib
            checkout = ROOT/plan['testCheckout']
            # A separate child starts with a clean benchmarks namespace. These
            # modules are imported only; no bot is instantiated or played.
            for name in list(sys.modules):
                if name == 'benchmarks' or name.startswith('benchmarks.'):
                    del sys.modules[name]
            sys.path.insert(0, str(checkout))
            roster = read(ROOT/plan['roster']); seen = {}
            for path, digest in roster['localProvenanceAudit']['filesSha256'].items():
                if path.endswith('/adapter.py'):
                    module = importlib.import_module(path[:-3].replace('/', '.'))
                    actual = Path(module.__file__)
                    assert actual.is_relative_to(checkout)
                    assert hashlib.sha256(actual.read_bytes()).hexdigest() == digest
                    seen[path] = digest
            for name, module in sys.modules.items():
                path = getattr(module, '__file__', None)
                if name.startswith('benchmarks.') and path:
                    assert Path(path).is_relative_to(checkout), (name, path)
            result = dict(passed=True, historicalAdapters=len(seen), moduleHashes=seen,
                          newGames=0, nativeArtifactsChecked=False)
        else: result = fixture(next(i for i in plan['fixtures'] if i['id'] == args.case))
        print(json.dumps(result), flush=True); return
    with locked_job(args.plan) as job:
        from benchmarks.misty_goal_roster.opponents import prepare
        isolated = read(ROOT/plan['targetProtocol'])
        isolated['opponentCheckout'] = plan['testCheckout']
        prepare(isolated)
        results = []
        for name in ['contracts', 'selection', 'isolation', *[i['id'] for i in plan['fixtures']]]:
            folder = job.run(name, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(), '--case', name], 180)
            result = json.loads((folder/'stdout.txt').read_text().splitlines()[-1])
            assert result['passed']; results.append(result)
        save(job.out/'gate.json', dict(passed=True, processes=len(results), results=results,
            targetProtocol=plan['targetProtocol'], newGames=0, remoteRuntimeVerified=False,
            dispatchAllowed=False, strengthEvidence=False))


if __name__ == '__main__':
    main()
