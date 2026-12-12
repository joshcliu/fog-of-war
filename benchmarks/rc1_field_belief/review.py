"""Recount sealed observations and validate truth grading against the official game."""
from collections import Counter
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.rc1_field_belief.prepare import LOCAL, PLANS
from benchmarks.submission_composition.study import read, save, sha

NAME = 'sketch5-submitted-v5-field-belief-2026-11-19-v2'


def review_seed(directory, label, private, index):
    rec = read(directory/'graded.json')
    lines = (directory/'private.txt').read_text().splitlines()
    assert rec['privateSha256'] == sha(directory/'private.txt') and lines[-1] == 'SEALED'
    assert rec['seed'] == private['seeds'][index]
    turns = []
    for line in lines[:-1]:
        parts = line.split()
        if parts[0] == 'turn':
            _, t, count, overflow, seconds = parts
            assert int(t) == len(turns)+1 and float(seconds) >= 0
            assert not turns or int(overflow) >= turns[-1]['overflow']
            turns.append(dict(count=int(count),overflow=int(overflow),seconds=float(seconds),actions={}))
        else:
            _, t, move, risk, pressure, safe_pressure = parts
            assert parts[0] == 'action' and int(t) == len(turns)
            risks = list(map(int, (risk,pressure,safe_pressure)))
            n = turns[-1]['count']
            assert 0 <= risks[0] <= n and 0 <= risks[2] <= risks[1] <= n
            assert risks[1]-risks[2] <= risks[0] and risks[2] <= n-risks[0]
            assert move not in turns[-1]['actions']
            turns[-1]['actions'][move] = risks
    assert turns == rec['turns'] and len(turns)==len(private['turns'])
    last = turns[-1]
    menu = last['actions']
    truth = label['actions']
    n = last['count']
    assert set(menu) == (set(truth) if n else set())
    assert last['overflow'] or rec['present']
    assert n or not rec['present']
    if rec['present']:
        for action,(risk,pressure,safe_pressure) in menu.items():
            expected = truth[action]
            # Each true-board event must occupy a cell of positive cardinality.
            danger = expected['loses']
            threatens = expected['threatens']
            cells = {(False,True):safe_pressure, (False,False):n-risk-safe_pressure,
                     (True,True):pressure-safe_pressure,(True,False):risk-pressure+safe_pressure}
            assert cells[danger,threatens] > 0, (label['id'],action,cells,danger,threatens)
    act = label['actual']
    alternatives = sorted(move for move, values in menu.items() if values[0]==0)
    result = dict(seed=rec['seed'], count=n, overflow=last['overflow'], present=rec['present'],
                  allWorldSafe=alternatives, actualRisk=(menu[act][0] if act and menu else None),
                  actualSafePressure=(menu[act][2] if act and menu else None))
    if act and menu:
        selected = menu[act]
        result['safeWithAtLeastPlayedThreats'] = [
            move for move in alternatives if move != act and selected[0] > 0 and menu[move][2] >= selected[2]]
    return result


def main():
    p = read(PLANS/(NAME+'.json'))
    out = ROOT/p['output']
    assert read(out/'protocol.json') == p
    assert sha(ROOT/p['package']) == p['archiveSha256']
    for path,digest in p['hashes'].items():
        assert sha(ROOT/path) == digest
    with ZipFile(ROOT/p['package']) as z:
        assert z.read('native/belief.cpp') == (out/'belief.cpp').read_bytes()
    build = read(out/'build.json')
    assert build['belief'] == sha(out/'belief.cpp') and build['binary']==sha(out/'probe')
    assert build['probe'] == sha(ROOT/'benchmarks/rc1_field_belief/probe.cpp')
    labels = read(LOCAL/'labels.json')
    cases = {c['id']:c for c in read(ROOT/p['packets'])}
    grades = read(ROOT/p['grades'])
    lanes = read(out/'allocation.json')['lanes']
    cpus = [cpu for lane in lanes for cpu in lane]
    assert len(cpus)==len(set(cpus)) and len(lanes)<=32
    completion = {}
    for line in (out/'completed.jsonl').read_text().splitlines():
        r = json.loads(line)
        assert r['ok'] and r['id'] not in completion
        completion[r['id']] = r
    assert set(completion)==set(cases)==set(labels)==set(grades) and len(cases)==50
    detail = []
    for ident, private in cases.items():
        label = labels[ident]
        assert grades[ident] == label['fen'] and sha(ROOT/label['path'])==label['sha256']
        d = out/'games'/ident
        assert read(d/'case.json') == private
        worker = read(d/'worker/execution.json')
        assert worker['returncode']==0 and worker['peakProcessTreeRssBytes']<=8*1024**3 and worker['elapsedSeconds']<=2701
        assert read(d/'worker/command.json')['cpuLane'] in lanes
        arms = sorted(d.glob('[012]'))
        rescored = [review_seed(directory,label,private,i) for i,directory in enumerate(arms)]
        primary = rescored[0]
        assert len(arms)==(3 if primary['overflow'] else 1)
        assert [sha(a/'graded.json') for a in arms]==completion[ident]['hashes']
        outcome = 'loss' if label['reason']=='King capturable' and label['points']==0 else (
            'win' if label['points']==1 else 'draw' if label['points']==.5 else 'forfeit')
        act = label['actual']
        actual = label['actions'].get(act,{})
        row = dict(id=ident,side=label['side'],opponent=label['opponent'], rank=label['rank'],
                   outcome=outcome, actual=act, bank=label['bank'], safeOnTruth=sum(not a['loses'] for a in label['actions'].values()),
                   actualHidden=actual.get('hidden'),sourceSquares=actual.get('attackers'), arms=rescored,
                   seconds=worker['elapsedSeconds'], peakBytes=worker['peakProcessTreeRssBytes'])
        if outcome=='loss': assert actual['loses']
        detail.append(row)
    summary = {}
    for category in ('loss','win','draw','forfeit'):
        rows = [r for r in detail if r['outcome']==category]
        counts = Counter()
        for r in rows:
            a = r['arms']; f = a[0]
            counts['games']+=1
            counts['neverPruned']+=not f['overflow']
            counts['afterCapPresentPrimary']+=bool(f['overflow']) and f['present']
            counts['nonemptyAbsentPrimary']+=bool(f['count']) and not f['present']
            counts['emptyPrimary']+=not f['count']
            counts['absentAtLeastTwoSalts']+=sum(not arm['present'] for arm in a)>=2
            counts['saltMembershipChanged']+=len({arm['present'] for arm in a})>1
            counts['anySafeUnderUnpruned']+=not f['overflow'] and bool(f['allWorldSafe'])
            counts['anySafeInPrimaryWithTruth']+=f['present'] and bool(f['allWorldSafe'])
            counts['anySafeOnActualBoard']+=r['safeOnTruth']>0
            counts['unprunedExposedDespiteSafeEqualPressure']+=not f['overflow'] and bool(f.get('safeWithAtLeastPlayedThreats'))
            counts['unprunedExposedDespiteSafeAlternative']+=not f['overflow'] and bool(f.get('actualRisk')) and bool(f['allWorldSafe'])
        summary[category] = counts
    save(LOCAL/'review.json',dict(plan=NAME, package=p['archiveSha256'], summary=summary, detail=detail,
                                  cpuLanes=len(lanes), runs=sum(len(r['arms']) for r in detail)))
    print(summary)


if __name__=='__main__': main()
