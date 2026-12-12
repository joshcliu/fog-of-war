"""Independent terminal audit and descriptive attribution of the full Mac screen.

No engine, search, evaluator or new game runs here. Referee boards describe
realized consequences after the recorded private decisions, never new choices.
"""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_information_cost.wire_audit_v2 import audit_game
from benchmarks.misty_information_cost.wire_review_v2 import reject_corruptions
from benchmarks.misty_information_cost.wire_requalification import commands
from benchmarks.misty_lazy_material.local_screen import schedule


def read(path):
    return json.loads(Path(path).read_text())


def aggregate(rows):
    points = math.fsum(row['score'] for row in rows)
    return dict(games=len(rows), points=points,
                wins=sum(row['score'] == 1 for row in rows),
                draws=sum(row['score'] == .5 for row in rows),
                losses=sum(row['score'] == 0 for row in rows))


def accepted_ledger(progress, specs):
    assert progress['status'] == 'completed' and progress['active'] is None
    assert progress['completedGames'] == 24 and progress['technicalFailures'] == 0
    attempts = progress['attempts']
    assert len(attempts) == 25
    assert attempts[0]['id'] == 'contracts'
    assert [row['id'] for row in attempts[1:]] == [
        f"screen-{spec['seed']}-{spec['color']}" for spec in specs]
    for row in attempts:
        assert row['status'] == 'completed' and row['returncode'] == 0 and row['error'] is None
        assert 0 <= row['peakRssBytes'] <= 6*1024**3
        assert 0 <= row['seconds'] <= (65 if row['id'] == 'contracts' else 3005)


def ledger_controls(progress, specs):
    rejected = []
    for kind in ('partial', 'failed', 'duplicate', 'reordered', 'rss', 'wall', 'missing'):
        value = deepcopy(progress)
        if kind == 'partial': value['completedGames'] = 23
        elif kind == 'failed': value['attempts'][-1]['returncode'] = 1
        elif kind == 'duplicate': value['attempts'][-1] = value['attempts'][-2]
        elif kind == 'reordered': value['attempts'][1:3] = value['attempts'][1:3][::-1]
        elif kind == 'rss': value['attempts'][-1]['peakRssBytes'] = 7*1024**3
        elif kind == 'wall': value['attempts'][-1]['seconds'] = 3006
        else: value['attempts'].pop()
        try:
            accepted_ledger(value, specs)
        except (AssertionError, KeyError, ValueError, TypeError):
            rejected.append(kind)
        else:
            raise AssertionError('Accepted a corrupted completion ledger: '+kind)
    return rejected


def describe(spec, replay, groups):
    import chess
    from referee import FowBoard, observation
    from benchmarks.arena_v3_survey.analyze import material
    from benchmarks.misty_information_cost.wire_audit_v2 import canonical

    boards = []; board = FowBoard()
    for frame in replay['frames']:
        if frame['ply']:
            board.push(chess.Move.from_uci(frame['move']))
        boards.append(board.copy(stack=False))
    roles = {}
    for index, role in enumerate(('candidate', 'parent')):
        side = (spec['color'] == 'white') == (index == 0)
        color = 'white' if side else 'black'
        rows = groups[index]; count = Counter()
        turn_seconds, pricing, spreads, selected_premiums, n_worlds = [], [], [], [], []
        streak = longest = 0; first_empty = None
        for row in rows:
            p = row['ply']; assert observation(boards[p], side) == replay['frames'][p][color]
            count['decisions'] += 1; count['source:'+row['source']] += 1
            count['empty'] += int(row['currentWorlds'] == 0)
            count['truncated'] += int(row['truncated'])
            count['complete'] += int(row['enumerationComplete'])
            count['guardIncomplete'] += int(row['guardIncomplete'])
            count['searchInterrupted'] += int(row['searchInterrupted'])
            if row['currentWorlds'] == 0 and first_empty is None: first_empty = p
            streak = streak+1 if row['source'] == 'emergency' else 0
            longest = max(longest, streak)
            turn_seconds.append(row['decisionSeconds'])
            for guard in row['guards']:
                count[guard['name']+(':completed' if guard['completed'] else ':expired')] += 1
            state = row['informationCost']['state']
            count['pricingAttempt'] += int(state is not None)
            if state and state['applied']:
                count['pricingApplied'] += 1
                pricing.append(state['pricingSeconds']); n_worlds.append(state['fullSize'])
                costs = {canonical(k, boards[p].king(side)): v for k, v in state['actionCosts'].items()}
                spread = max(costs.values())-min(costs.values()); spreads.append(spread)
                count['pricingVaried'] += int(spread >= 1e-6)
                if row['move'] in costs:
                    selected_premiums.append(costs[row['move']]-min(costs.values()))
        last = rows[-1]; kg = last.get('kingGuard') or {}; risks = kg.get('counts', {})
        supported = {k:v for k,v in risks.items() if v[0] == kg.get('worlds') and v[0] > 0}
        roles[role] = dict(counts=dict(count), longestEmergencyStreak=longest, firstEmptyPly=first_empty,
            totalDecisionSeconds=sum(turn_seconds), medianDecisionSeconds=statistics.median(turn_seconds),
            maxDecisionSeconds=max(turn_seconds), totalPricingSeconds=sum(pricing),
            medianPricingSeconds=statistics.median(pricing) if pricing else None,
            maxCostSpread=max(spreads) if spreads else None,
            medianCostSpread=statistics.median(spreads) if spreads else None,
            medianExactWorldsWhenPriced=statistics.median(n_worlds) if n_worlds else None,
            medianSelectedCostAboveMinimum=statistics.median(selected_premiums) if selected_premiums else None,
            finalDecision=dict(ply=last['ply'], move=last['move'], source=last['source'],
                worlds=last['currentWorlds'], enumerationComplete=last['enumerationComplete'],
                truncated=last['truncated'], privateObservation=replay['frames'][last['ply']][color],
                posthocMaterial=material(boards[last['ply']],side),
                kingGuardComplete=kg.get('completed',False), sampledWorlds=kg.get('worlds'),
                chosenRisk=risks.get(last['move']), modelZeroRisk=[k for k,v in supported.items() if v[1] == 0]))
    return roles


def review(plan):
    source_path = ROOT/plan['screenProtocol']; screen = read(source_path)
    base = ROOT/screen['output']; specs = schedule(screen)
    assert read(base/'protocol.json') == screen
    progress = read(base/'progress.json'); accepted_ledger(progress, specs)
    assert read(base/'contracts/result.json')['passed']
    runtime = read(ROOT/screen['manifest'])
    assert sha(runtime['stockfish']) == runtime['stockfishSha256']
    for name, digest in screen['hashes'].items():
        assert sha(ROOT/name) == digest, name
        if name.startswith('benchmarks/'):
            assert sha(base/'source-snapshot'/name) == digest, name
    supervisor_path = ROOT/'results/local-jobs'/screen['id']/'state.json'
    # The study releases its lock just before the detached supervisor records
    # the exit. Allow that bounded bookkeeping handoff, never rerun the study.
    limit = time.monotonic()+5
    supervisor = read(supervisor_path)
    while supervisor['status'] == 'running' and time.monotonic() < limit:
        time.sleep(.05)
        supervisor = read(supervisor_path)
    assert supervisor['status'] == 'completed' and supervisor['returncode'] == 0
    assert supervisor['planSha256'] == sha(source_path)
    assert supervisor['runnerSha256'] == screen['hashes'][screen['runner']]

    games, first_priced, identities = [], None, set()
    for spec, attempt in zip(specs, progress['attempts'][1:], strict=True):
        folder = base/attempt['id']
        assert read(folder/'commands.json') == commands(screen, spec, folder, source_path)
        replay = read(folder/'replay.json'); recorded = read(folder/'summary.json')
        assert replay['result'] in ('1-0', '0-1', '1/2-1/2') and replay.get('failedSide') is None
        score = .5 if replay['result'] == '1/2-1/2' else float(
            replay['result'] == ('1-0' if spec['color'] == 'white' else '0-1'))
        assert recorded['score'] == score and recorded['failure'] is None
        assert (recorded['seed'],recorded['color'],recorded['stage']) == (spec['seed'],spec['color'],'screen')
        assert recorded['reason'] == replay['reason'] and recorded['result'] == replay['result']
        assert recorded['plies'] == len(replay['frames'])-1
        assert recorded['strengthEvidence'] is True and recorded['evidenceHost'] == 'macOS'
        assert recorded['linuxValidated'] is False
        groups = [[json.loads(line) for line in (folder/(role+'.jsonl')).read_text().splitlines()]
                  for role in ('candidate','parent')]
        checked = audit_game(screen, spec, replay, groups)
        # Shared safety audit intentionally marks its own scope as non-strength.
        # This complete, preregistered game screen has the explicit outer label.
        checked.update(summary=recorded, errors=[], strengthEvidence=True,
                       evidenceHost='macOS', linuxValidated=False)
        assert checked == read(folder/'audit.json') == read(folder/'result.json')
        for role, arm in (('candidate','cost'),('parent','parent')):
            identity = read(folder/(role+'-identity.json'))
            from benchmarks.misty_information_cost.local_wire_v2 import expected_flags
            assert identity['arm'] == arm and identity['costEnabled'] == (role == 'candidate')
            assert identity['runtimeFlags'] == expected_flags(role == 'candidate')
            assert identity['seedOnce'] and identity['counterfactualReach'] and identity['privateCastling']
            assert identity['defaultChanged'] is False
            for name, digest in identity['hashes'].items():
                assert screen['hashes'][name] == digest == sha(ROOT/name)
                identities.add(name)
        if first_priced is None and checked['physicalExports']:
            first_priced = (screen, spec, replay, groups)
        games.append(dict(id=attempt['id'], spec=spec, score=score, reason=replay['reason'],
                          audited=checked, roles=describe(spec,replay,groups)))
    assert first_priced is not None, 'Expected pricing never activated'
    corruptions = reject_corruptions(*first_priced)
    corruptions += ledger_controls(progress,specs)
    assert len(corruptions) == 17
    total = aggregate(games); summary = read(base/'screen-summary.json'); gate = read(base/'gate.json')
    for name in ('points','wins','draws','losses'): assert summary[name] == total[name]
    assert summary['completedGames'] == total['games'] == 24
    assert summary['attemptsStarted'] == 24 and summary['cleanAudits'] and not summary['partial']
    assert summary['technicalFailures'] == summary['forfeits'] == 0
    assert gate['summary'] == summary and gate['protocolSha256'] == sha(source_path)
    advanced = total['points'] >= screen['minimumPoints']
    assert gate['passed'] == summary['passed'] == advanced
    assert gate['sourcePins'] == len(screen['hashes'])
    assert progress['points'] == total['points']
    totals = {role:dict(sum((Counter(g['roles'][role]['counts']) for g in games),Counter()))
              for role in ('candidate','parent')}
    pairs = [dict(seed=seed, points=sum(g['score'] for g in games if g['spec']['seed']==seed))
             for seed in range(screen['seedStart'],screen['seedStart']+12)]
    return dict(passed=True, advanced=advanced, total=total, pairs=pairs, totals=totals,
        games=games, rejectedCorruptions=corruptions, runtimeFilesVerified=len(identities),
        sourcePins=len(screen['hashes']), currentStockfishSha256=runtime['stockfishSha256'],
        protocolSha256=sha(source_path), gateSha256=sha(base/'gate.json'),
        completedAt=datetime.now(timezone.utc).isoformat(), newGames=0, strengthEvidence=True,
        evidenceHost='macOS', linuxValidated=False, goalComplete=False, defaultChanged=False,
        limitations=['All24games vs one corrected parent; no Linux or roster result.',
                     'Price/coverage/material summaries are descriptive, not isolated counterfactual effects.',
                     'Referee boards are used only after decisions to audit events and material.'],
        next='Separate Linux qualification if advanced; otherwise preserve negative result and inspect representative losses before a new hypothesis.')


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--review',action='store_true'); args = parser.parse_args(); plan=read(args.plan)
    if args.review:
        save(ROOT/plan['output']/'audit.json',review(plan)); return
    with locked_job(args.plan) as job:
        screen = read(ROOT/plan['screenProtocol'])
        progress = read(ROOT/screen['output']/'progress.json')
        if progress['status'] != 'completed':
            save(job.out/'not-admitted.json',dict(reason='Screen not completed; inspect failure before review.',
                screenStatus=progress['status'], newGames=0, passed=False))
            job.record(auditPassed=False, reason='Terminal screen not complete'); return
        job.run('review',[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),'--review'],plan['reviewSeconds'])
        result = read(job.out/'audit.json'); assert result['passed']
        job.record(auditPassed=True, screenAdvanced=result['advanced'], points=result['total']['points'])


if __name__ == '__main__':
    main()
