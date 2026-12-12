"""Independent closed-file accounting; does not import or execute a bot."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    path = ROOT / 'benchmarks/plans/sketch5-mixed-extraction-2026-11-08-v1.json'
    plan = read(path)
    out = ROOT / plan['output']
    assert read(out / 'protocol.json') == plan
    for name, digest in plan['hashes'].items():
        assert sha(ROOT / name) == digest, name
        if name.startswith('benchmarks/') and name.endswith('.py'):
            assert sha(out / 'source-snapshot' / name) == digest, name
    progress = read(out / 'progress.json')
    assert progress['status'] == 'completed' and not (out / 'failure.json').exists()
    cases = read(out / 'selection/cases.json')
    assert not cases['refereeTruthIncluded']
    source = ROOT / plan['sourceOutput']
    games = read(source / 'screen-summary.json')['games']
    expected = []
    inventory = []
    for opponent in plan['opponents']:
        for color in ('white', 'black'):
            ordered = sorted((g for g in games[opponent] if g['color'] == color), key=lambda g: g['seed'])
            game = ordered[plan['gameOrdinal'] - 1]
            replay = source / game['replay']
            frames = read(replay)['frames']
            metrics = [json.loads(s) for s in replay.with_name(replay.stem + '-metrics.jsonl').read_text().splitlines()]
            picked = []
            for lower in plan['selectionPlies']:
                eligible = [r for r in metrics if r['ply'] >= lower and r['source'] == 'search'
                    and r['error'] is None and 2 <= len(r['roots']) <= 32 and not r['guardIncomplete']
                    and (r.get('kingGuard') or {}).get('completed')]
                if not eligible or eligible[0]['ply'] in picked:
                    continue
                row = eligible[0]
                picked.append(row['ply'])
                prefix = frames[:row['ply'] + 1]
                own = {str(i - 1): prefix[i]['move'] for i in range(1, len(prefix))
                    if (i % 2 == 1) == (color == 'white')}
                expected.append(dict(id=f"{opponent}-{game['seed']}-{color}-{row['ply']}", color=color,
                    observations=[f[color] for f in prefix], ownMoves=own, roots=row['roots'],
                    originSnapshot=row['snapshot'], privateInputsOnly=True,
                    seed=plan['seedStart'] + len(expected), originalTimedTrajectoryReproduced=False))
            inventory.append(dict(opponent=opponent, side=color, seed=game['seed'], plies=picked))
    assert cases['cases'] == expected and cases['inventory'] == inventory
    assert read(out / 'contracts/result.json')['passed']
    comparisons = read(out / 'comparisons.json')
    assert len(comparisons) == len(expected)
    labels = ['contracts', 'selection']
    findings = []
    for i, (case, group) in enumerate(zip(expected, comparisons, strict=True)):
        assert case['id'] == group['case']
        arms = ['parent', 'observer'] if i % 2 == 0 else ['observer', 'parent']
        labels.extend(f'case-{i}-{arm}' for arm in arms)
        parent, observer = group['results']['parent'], group['results']['observer']
        assert parent['passed'] and observer['passed']
        assert parent['before'] == observer['before'] and parent['fingerprint'] == observer['fingerprint']
        assert parent['observations'] == [] and len(observer['observations']) == 1
        for arm in arms:
            assert read(out / f'case-{i}-{arm}/result.json') == group['results'][arm]
            row = read(out / f'case-{i}-{arm}/decision.json')
            assert row['source'] == 'search' and row['error'] is None and not row['searchInterrupted']
            assert row['iterations'] == plan['iterations'] and not row['guardIncomplete']
            assert row['kingGuard']['completed'] and row['decisionSeconds'] <= row['budgetSeconds'] + .1
            assert row['snapshot'] == group['results'][arm]['before']['snapshot']
            for key in ('move', 'roots', 'iterations', 'treeNodes', 'endpoint', 'digest', 'snapshot', 'commits'):
                assert row[key] == group['results'][arm]['fingerprint'][key]
            assert row['kingGuard']['values'] == group['results'][arm]['fingerprint']['values']
            assert row['kingGuard']['counts'] == group['results'][arm]['fingerprint']['risk']
        observed = observer['observations'][0]
        policy = observed['rootPolicy']
        assert policy == observer['fingerprint']['policy']
        assert len(observed['strategyHistory']) == plan['iterations']
        top = max(policy, key=policy.get)
        post = observed['strategyHistory'][observed['tHalf'] + 1:]
        stable = sorted((a for a in policy if a == top or
            (policy[a] > 0 and post and all(s.get(a, 0) > 0 for s in post))), key=lambda a: -policy[a])
        margins = [g - v for g, v in zip(observed['alternateOpponentValues'], observed['finalOpponentValues'], strict=True)]
        exits = max(observed['follow']) == 0
        nonnegative = min(margins) >= -1e-12
        eligible = exits and nonnegative and bool(post)
        selected = stable[:3] if eligible else [top]
        distribution = {a: policy[a] for a in selected}
        distribution[top] += sum(v for a, v in policy.items() if a not in selected)
        prop = observed['proposal']
        assert distribution == prop['distribution'] and stable == prop['stable']
        assert prop['eligibleRegime'] == eligible and prop['allExit'] == exits
        assert prop['currentMarginsNonnegative'] == nonnegative and prop['worstCurrentMargin'] == min(margins)
        alternative = sum(v for a, v in distribution.items() if a != top)
        assert alternative == prop['alternativeMass'] and not prop['actualGameSafetyCertified']
        assert not observed['decisionChanged'] and not observed['safetyCertificate']
        findings.append(dict(case=case['id'], allExit=exits, nonnegativeCurrentMargins=nonnegative,
            eligibleRegime=eligible, alternativeMass=alternative, rawTopMass=policy[top],
            stableActionCount=len(stable), worstCurrentMargin=min(margins), maxFollow=max(observed['follow']),
            parentMove=parent['fingerprint']['move'], topAction=top))
    assert [a['label'] for a in progress['attempts']] == labels
    for item in progress['attempts']:
        execution = read(out / item['label'] / 'execution.json')
        assert item == dict(label=item['label'], **execution)
        assert execution['returncode'] == 0 and execution['peakProcessTreeRssBytes'] < 6 * 1024**3
        assert execution['elapsedSeconds'] <= plan['processSeconds'] + 1
    gate = read(out / 'gate.json')
    counted = sum(f['eligibleRegime'] and f['alternativeMass'] >= .05 for f in findings)
    assert gate['passed'] == (len(expected) >= 12 and counted >= 4)
    assert gate['cases'] == gate['observerParityCases'] == len(expected)
    assert gate['nontrivialMixCases'] == counted
    assert gate['allExitCases'] == sum(f['allExit'] for f in findings)
    assert gate['nonnegativeCurrentMargins'] == sum(f['nonnegativeCurrentMargins'] for f in findings)
    assert gate['eligibleRegimeCases'] == sum(f['eligibleRegime'] for f in findings)
    assert gate['privateInputsSha256'] == sha(out / 'selection/cases.json')
    assert gate['newGames'] == 0 and not gate['strengthEvidence'] and not gate['automaticGameLaunch']
    review = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(), pins=len(plan['hashes']),
        completeCaseAccounting=True, observerParityCases=len(expected), processCount=len(labels),
        diagnosticGatePassed=gate['passed'], gate=gate, findings=findings, newGames=0,
        strengthEvidence=False, runtimeIdentity='Remote runner verified pinned runtime before and after each process; no Linux native execution in this local accounting.',
        reviewerSha256=sha(Path(__file__)), protocolSha256=sha(path))
    dest = out / 'closed-inspection.json'
    with dest.open('x') as stream:
        stream.write(json.dumps(review, indent=2) + '\n')
    print(json.dumps({k: v for k, v in review.items() if k not in ('findings', 'gate')}, indent=2))


if __name__ == '__main__':
    main()
