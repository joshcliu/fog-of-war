"""Exercise closure, board-binding and gate audit against frozen old evidence."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.root_weighting.archive_review import require_closed, independent_gate, check_prediction_binding, read, sha
import referee


def rejected(call):
    try:
        call()
    except (AssertionError, ValueError, KeyError):
        return 1
    raise AssertionError('Corrupted evidence was accepted')


def run(plan):
    identity = 'closed-fixture'
    good = dict(processPresent=False, state=dict(id=identity, status='completed', exitCode=0),
                terminal=dict(failed=False), failure=None, progress=dict(stage='completed'),
                portable=dict(passed=True), independentReview=dict(passed=True), gate=dict(passed=False))
    require_closed(good, identity); closure = 0
    for path, value in [(('processPresent',), True), (('processPresent',), None),
                        (('state','id'),'wrong'), (('state','status'),'running'), (('state','exitCode'),1),
                        (('terminal',),None), (('terminal','failed'),True), (('failure',),{'error':'bad'}),
                        (('progress','stage'),'fresh-games'), (('portable','passed'),False),
                        (('independentReview','passed'),False), (('gate',),None)]:
        bad = deepcopy(good); owner = bad
        for key in path[:-1]: owner = owner[key]
        owner[path[-1]] = value
        closure += rejected(lambda: require_closed(bad, identity))
    spec = dict(modelNames=['a','b'], minimumRelativeHiddenBrierGain=.02,
                minimumPairs=24, minimumContexts=1000, minimumPresentContexts=300)
    analysis = dict(passedExecution=True, privateRedactionPassed=True, truthOnlyPosthoc=True, metrics={})
    for field in ('hiddenBrier','occupiedBrier','presentPlacementNll'):
        values = {name:dict(mean=.5) for name in ('uniform','structure')}
        for name in ('a','b'):
            values[name] = dict(mean=.48, gainVsuniform=dict(mean=.02, paired95=[.001,.04]),
                                gainVsstructure=dict(mean=.02, paired95=[.001,.04]))
        analysis['metrics'][field] = dict(groups=36, contexts=2000, values=values)
    assert independent_gate(spec, analysis)['passed']; gates = 0
    for name in ('a','b'):
        for base in ('uniform','structure'):
            for case in ('small','interval','occupied','nll'):
                bad = deepcopy(analysis); vals = bad['metrics']['hiddenBrier']['values']
                if case == 'small':
                    vals[name]['mean'] = .491
                    for baseline in ('uniform','structure'): vals[name]['gainVs'+baseline]['mean'] = .009
                elif case == 'interval': vals[name]['gainVs'+base]['paired95'][0] = 0
                else: bad['metrics']['occupiedBrier' if case == 'occupied' else 'presentPlacementNll']['values'][name]['mean'] = .5001
                assert not independent_gate(spec, bad)['passed']; gates += 1
    bad = deepcopy(analysis); bad['metrics']['hiddenBrier']['values']['a']['gainVsuniform']['mean'] = .03
    gates += rejected(lambda: independent_gate(spec, bad))
    for field, key, value in [('hiddenBrier','groups',23), ('hiddenBrier','contexts',999), ('presentPlacementNll','contexts',299)]:
        bad = deepcopy(analysis); bad['metrics'][field][key] = value
        assert not independent_gate(spec, bad)['passed']; gates += 1
    games = read(ROOT / plan['oldGames']); checked = mutations = 0
    with np.load(ROOT / plan['oldPredictions'], allow_pickle=False) as old:
        for selected in plan['fixtures']:
            game = next(g for g in games if g['id'] == selected['id']); folder = ROOT / selected['folder']
            rows = [json.loads(line) for line in (folder/'candidate.jsonl').read_text().splitlines()]
            replay = read(folder/'replay.json'); board = referee.FowBoard()
            by_ply = {r['ply']:r for r in rows}; predictions = {r['ply']:r for r in game['decisions']}
            for frame in replay['frames']:
                ply = frame['ply']
                if ply: board.push_uci(frame['move'])
                if ply not in predictions: continue
                record = predictions[ply]; row = by_ply[ply]; side = game['side']; view = frame[side]
                if not record['roots']: continue
                key = record['rawKey']; arrays = {k:old[k].copy() for k in old.files if k.startswith(key+'-')}
                check_prediction_binding(record, row, board, side, view, arrays, plan['minimumPly']); checked += 1
                for suffix in ('tokens','target','hidden'):
                    bad = {k:v.copy() for k,v in arrays.items()}; v = bad[key+'-'+suffix]
                    v.flat[0] = (not v.flat[0]) if suffix == 'hidden' else (int(v.flat[0])+1)%7
                    mutations += rejected(lambda: check_prediction_binding(record,row,board,side,view,bad,plan['minimumPly']))
                for field, value in [('ply',ply+2), ('privateEndpoint',False), ('roots',record['roots']+1),
                                     ('distinctPlacements',record['distinctPlacements']+1), ('eligible',not record['eligible']),
                                     ('actualPlacementPresent',not record['actualPlacementPresent'])]:
                    bad = deepcopy(record); bad[field] = value
                    mutations += rejected(lambda: check_prediction_binding(bad,row,board,side,view,arrays,plan['minimumPly']))
                bad = deepcopy(record); name = next(iter(bad['scores'])); bad['scores'][name]['actualPlacementMass'] += .01
                mutations += rejected(lambda: check_prediction_binding(bad,row,board,side,view,arrays,plan['minimumPly']))
                wrong = 'black' if side == 'white' else 'white'
                mutations += rejected(lambda: check_prediction_binding(record,row,board,wrong,frame[wrong],arrays,plan['minimumPly']))
                break
    assert checked == 2 and {g['side'] for g in games if g['id'] in {x['id'] for x in plan['fixtures']}} == {'white','black'}
    return dict(passed=True,invalidClosuresRejected=closure,gateCounterexamplesRejected=gates,
                realArchivedColorFixtures=checked,corruptReplayBindingsRejected=mutations,
                noNewModelInference=True,liveStudyOpened=False,newGameExecution=False)


if __name__ == '__main__':
    p=argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); a=p.parse_args()
    plan=read(a.plan); out=ROOT/plan['output']; out.mkdir(exist_ok=False); start=time.monotonic()
    try:
        with compute_slot(plan['id']):
            for path, digest in plan['hashes'].items(): assert sha(ROOT/path) == digest, path
            result=run(plan)
            for path, digest in plan['hashes'].items(): assert sha(ROOT/path) == digest, path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start)
            (out/'review.json').write_text(json.dumps(result,indent=2)+'\n'); print(json.dumps(result,indent=2))
    except BaseException as error:
        (out/'failure.json').write_text(json.dumps(dict(error=repr(error)),indent=2)+'\n'); raise
