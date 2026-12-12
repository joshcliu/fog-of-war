"""Remote-only harness checks; no bot build or policy change."""
from copy import deepcopy
import json
from pathlib import Path

from benchmarks.misty_v1_opponents.match import ROOT, command_for, audit_protocol
from benchmarks.misty_v1_opponents.study import schedule, summarize
from benchmarks.misty_v1_opponents.decision_contract import audit_decision


def checks(plan, manifest):
    smoke, screen = schedule(plan, 'smoke'), schedule(plan, 'screen')
    assert len(smoke) == len(set(smoke)) == 4
    assert len(screen) == len(set(screen)) == 40
    assert not set(smoke) & set(screen)
    for name in plan['opponents']:
        group = [x for x in screen if x[0] == name]
        assert len(group) == 20 and len({s for _, s, _ in group}) == 10
        assert [c for _, _, c in group] == ['black', 'white']*10
    fixtures = [dict(opponent='auxiliary', seed=i, color=c, score=float(c == 'black' or i < 6),
                     result='1-0', failure=None) for i in range(10) for c in ('black', 'white')]
    audits = [dict(passed=True) for _ in fixtures]
    attempts = [dict(returncode=0) for _ in fixtures]
    assert summarize(fixtures, audits, attempts, 20)['favorableForProvisionalV1']
    assert not summarize(fixtures[:-1], audits[:-1], attempts[:-1], 20)['favorableForProvisionalV1']
    try:
        summarize(fixtures+[fixtures[0]], audits+[audits[0]], attempts+[attempts[0]], 20)
    except ValueError:
        pass
    else:
        raise AssertionError('Duplicate accepted')
    for side in ('black', 'white'):
        damaged = deepcopy(fixtures)
        damaged[0]['failure'] = side
        assert not summarize(damaged, audits, attempts, 20)['favorableForProvisionalV1']
    bad = deepcopy(audits)
    bad[0]['passed'] = False
    assert not summarize(fixtures, bad, attempts, 20)['cleanAudits']
    assert not summarize(fixtures, audits, attempts[:-1], 20)['cleanAudits']

    folder = ROOT / plan['preflightGame']
    game = json.loads((folder / 'summary.json').read_text())['games'][0]
    replay = json.loads((folder / game['replay']).read_text())
    candidate_side = game['color']
    opponent_side = 'black' if candidate_side == 'white' else 'white'
    paths = [folder / f"{game['seed']}-{game['color']}{suffix}" for suffix in
             ('-metrics.jsonl', '-opponent-metrics.jsonl')]
    rows = {s: [json.loads(line) for line in p.read_text().splitlines()]
            for s, p in zip((candidate_side, opponent_side), paths)}
    # This existing golden game uses the native incumbent. Its wire/metric
    # contract is shared with auxiliary; new auxiliary commands get real smoke games.
    kinds = {candidate_side: 'bounded-misty', opponent_side: 'native-auxiliary'}
    spec = dict(base=180, increment=2)
    audit_protocol(replay, rows, kinds, spec)
    saved = json.loads((folder / 'commands.json').read_text())[candidate_side == 'black']
    assert command_for('candidate', plan, manifest, game['seed'], paths[0]) == saved
    parent = command_for('parent', plan, manifest, 1, Path('/tmp/parent-metrics'))
    assert '--system-allocator' in parent and '--resolve-throughout' not in parent
    old = json.loads((ROOT / plan['historicalOpponentProtocol']).read_text())
    assert plan['bots']['auxiliary']['flags'] == old['bots']['auxiliary']['flags']
    assert plan['bots']['auxiliary']['binary'] == old['bots']['auxiliary']['root']+'/reference/assets/obscuro'

    rejected = []
    for name in ('private_observation', 'other_clock', 'missing_metric', 'charged_time',
                 'stale_endpoint', 'tree_capacity', 'invalid_recovery'):
        r, m = deepcopy(replay), deepcopy(rows)
        if name == 'private_observation':
            e = next(e for e in r['protocol']['events'] if e['direction'] == 'input'
                     and len(e['text']) == 64 and set(e['text']) <= set('?-PNBRQKpnbrqk'))
            e['text'] = ('-' if e['text'][0] == '?' else '?')+e['text'][1:]
        elif name == 'other_clock':
            r['frames'][1]['clocks'][1] += 1
        elif name == 'missing_metric':
            m[candidate_side].pop()
        elif name == 'charged_time':
            m[candidate_side][0]['decisionSeconds'] += 100
        elif name == 'stale_endpoint':
            m[candidate_side][0]['snapshot']['endpoint'] += 1
        elif name == 'tree_capacity':
            m[candidate_side][0]['treeNodes'] = 8193
        else:
            m[opponent_side][0].update(auxRecoveryCommitted=True, auxCurrentEndpoint=False)
        try:
            audit_protocol(r, m, kinds, spec)
        except (AssertionError, ValueError, KeyError):
            rejected.append(name)
        else:
            raise AssertionError('Corrupted replay accepted: '+name)
    book_folder = ROOT / plan['preflightBookGame']
    book_game = json.loads((book_folder / 'summary.json').read_text())['games'][0]
    book_replay = json.loads((book_folder / book_game['replay']).read_text())
    book = next(r for r in book_game['metrics'] if r['source'] == 'book')
    obs = book_replay['frames'][book['ply']][book_game['color']]
    audit_decision(book, obs, book_game['color'])
    for name in ('book_move', 'book_observation', 'book_telemetry', 'unscanned_search'):
        row, view = deepcopy(book), obs
        if name == 'book_move':
            row['move'] = 'g1h3'
        elif name == 'book_observation':
            view = '?'+view[1:]
        elif name == 'book_telemetry':
            row['iterations'] = 1
        else:
            row.update(source='search', policyAction=None)
        try:
            audit_decision(row, view, book_game['color'])
        except (AssertionError, ValueError, KeyError):
            rejected.append(name)
        else:
            raise AssertionError('Corrupt book/search decision accepted: '+name)
    return dict(passed=True, engineWork=False, candidateCommandExact=True, pinnedBookVerified=True,
                scheduleGames=40, smokeGames=4, rejectedProtocolCases=rejected,
                duplicateRejected=True, incompleteRejected=True, bothSideForfeitsRejected=True,
                failedAuditRejected=True, missingAttemptRejected=True)
