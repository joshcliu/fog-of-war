"""How often can a challenger benefit from anticipating the target's standby reply?"""
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import random
import sys

from benchmarks.v7_target_structure import twin_histories as archive
from benchmarks.v7_target_structure.standby_forecast import ModeTable, PrivatePressure

ID = 'local-v7-standby-opportunities-2026-11-27-v2'
ROOT, SIDES = archive.ROOT, archive.SIDES
PLAN = ROOT/'benchmarks/plans'/(ID+'.json')
OUT = ROOT/'results'/ID
SOURCES = {'deadline','empty','searchDeadline','search','prefix'}


def read(path):
    return json.loads(path.read_bytes())


def register():
    files = [Path(__file__), Path(__file__).with_name('standby_forecast.py'), archive.OUTPUT,
             Path(archive.__file__), ROOT/'dist/fogitos-v7-tactical32.zip']
    original = PLAN.with_name(ID[:-1]+'1.json')
    archive.write(PLAN,dict(id=ID,original=archive.digest(original),
        amendment='Reader correction only. The previous development scan stopped before a table was frozen. A missing metric has to be the last turn of its seat. The opposing player may subsequently make the final move. Keep all original games, group assignments, estimators and thresholds for this static archive.',
        pins={str(f.relative_to(ROOT)):archive.digest(f) for f in files},
        sample='Use both seats of all 600 previously sealed normal-clock Linux v7-v7 games. Include every seat in the attainable-points denominator. For classification, require a free challenger action followed by a logged free reply. Classify empty, deadline and searchDeadline as standby. Deliver only the challenger’s own observations already available before its move to the predictor. A referee terminal after its move supplies no target reply. A final missing target metric remains unknown.',
        split='Keep both runs and colors of each seed together. Also keep prescribed openings with the same first two plies together. Natural starts share one board and are partitioned by independent seed. Use the first byte of SHA256(fow-standby-1|group) mod 3: zero is test. Fit one predeclared count table across both seats. No threshold fitting. Compare phase and own material versus adding six private transitions of visibility, last-seen reversals and current visible enemy count. Shrink each table with 32 parent observations. Freeze the counts before reading validation turns.',
        opportunity='Report seats, WDL, number of seats reaching an opposing standby reply and potential points remaining. Gift a win at first such reply, retaining the original result otherwise. Include a separate optimistic missing-data upper bound. This is an oracle ceiling for switching only in those game paths. Earlier moves inducing new emergencies can change it. Describe the persistence of the mode on the next target turn within the same game.',
        decision='In held-out games flag next replies with at least 25% predicted standby probability. A private trigger requires precision >=25%, recall >=20%, a positive grouped 95% lower bound on log-loss improvement over the phase/material reference, and a correct flag in at least ten different nonwinning challenger games from at least five independent groups. Otherwise stop this mode-triggered policy. Even a pass requires normal-clock game points in a subsequent matched intervention.',
        bootstrapSeed=89806312))


def split_key(spec):
    return 'opening-'+' '.join(spec['opening'][:2]) if spec['opening'] else 'natural-'+str(spec['seed'])


def is_test(key):
    return hashlib.sha256(('fow-standby-1|'+key).encode()).digest()[0]%3==0


def entry(games,folder,pins):
    for name in ('spec.json','replay.json.gz','white.jsonl.gz','black.jsonl.gz'):
        path = folder/name
        assert archive.digest(path)==pins[str(path.relative_to(ROOT))]
    spec = read(folder/'spec.json')
    assert spec['opponent']==spec['arm']=='v7'
    key = split_key(spec)
    game,logs = archive.read_arm(folder)
    assert game['result'] in ('1-0','0-1','1/2-1/2') and not game.get('failedSide')
    frames = game['frames']
    assert [f['move'] for f in frames[1:1+len(spec['opening'])]]==spec['opening']
    for side,color in enumerate(SIDES):
        points = .5 if game['result']=='1/2-1/2' else float(game['result']==('1-0','0-1')[side])
        r = dict(id=folder.name, side=color, group=key, points=points, replies=0, standby=0,
                 missing=0, sourceCounts=Counter(), afterBackup=Counter(), rows=[])
        previous = None
        tracker = PrivatePressure(side==0)
        for ply in range(side,len(frames)-1,2):
            features = tracker.features(ply//2+1, [f[color] for f in frames[max(0,ply-1):ply+1]])
            if ply<len(spec['opening']) or ply+2>=len(frames):
                continue
            reply = logs[1-side][(ply+1)//2]
            source = reply.get('decisionSource')
            if source is None:
                assert (ply+1)//2 == len(logs[1-side])-1 and ply+2 >= len(frames)-2
                r['missing'] += 1
                continue
            assert source in SOURCES and source!='prefix' and reply['move']==frames[ply+2]['move']
            standby = source!='search'
            r['rows'].append((features,standby))
            r['sourceCounts'][source] += 1
            r['replies'] += 1
            r['standby'] += standby
            if previous: r['afterBackup'][source] += 1
            previous = standby
        games.append(r)


def opportunity(rows):
    scores = [r['points'] for r in rows]
    reached = [r for r in rows if r['standby']]
    spare = sum(1-r['points'] for r in reached)
    extra = sum(1-r['points'] for r in rows if r['missing'] and not r['standby'])
    reasons = Counter()
    successive = Counter()
    for r in rows:
        reasons.update(r['sourceCounts'])
        successive.update(r['afterBackup'])
    return dict(seats=len(rows),points=sum(scores),wdl=[scores.count(v) for v in (1,.5,0)],
        seatsReachingStandby=len(reached),reachedWDL=[sum(r['points']==v for r in reached) for v in (1,.5,0)],
        sparePoints=spare,optimisticFraction=(sum(scores)+spare)/len(scores),
        includingUnknownFraction=(sum(scores)+spare+extra)/len(scores),unknownPoints=extra,
        bySource=reasons,nextSourceAfterStandby=successive)


def score(rows,table):
    paired = defaultdict(lambda:[0.,0])
    predictions = Counter()
    sourcegames,groups = set(),set()
    for r in rows:
        for features,y in r['rows']:
            base,model = table.predict(features)
            paired[r['group']][0] += math.log((model if y else 1-model)/(base if y else 1-base))
            paired[r['group']][1] += 1
            predictions['positive' if y else 'negative'] += 1
            if model>=.25:
                predictions['trueAlarm' if y else 'falseAlarm']+=1
                if y and r['points']<1:
                    sourcegames.add(r['id'])
                    groups.add(r['group'])
    def average(parts):
        return sum(v[0] for v in parts)/sum(v[1] for v in parts)
    rng = random.Random(read(PLAN)['bootstrapSeed'])
    parts = list(paired.values())
    boot = sorted(average(rng.choices(parts,k=len(parts))) for _ in range(5000))
    tp = predictions['trueAlarm']
    precision = tp/max(1,tp+predictions['falseAlarm'])
    recall = tp/max(1,predictions['positive'])
    return dict(counts=predictions,decisionWeightedGainNats=average(parts),paired95=[boot[124],boot[4874]],
        precision=precision,recall=recall,correctAlarmNonwinningGames=len(sourcegames),
        correctAlarmNonwinningGroups=len(groups),totalGroups=len(parts),
        passes=precision>=.25 and recall>=.2 and boot[124]>0 and len(sourcegames)>=10 and len(groups)>=5)


def run():
    plan = read(PLAN)
    assert all(archive.digest(ROOT/f)==h for f,h in plan['pins'].items())
    base = read(archive.OUTPUT)
    assert base['release']==archive.digest(ROOT/'dist/fogitos-v7-tactical32.zip')
    folders = sorted((ROOT/f).parent for f in base['pins'] if f.endswith('/replay.json.gz'))
    assert len(set(folders))==len(folders)==600
    OUT.mkdir()
    by_split = {False:[],True:[]}
    table = ModeTable()
    for test in (False,True):
        rows = by_split[test]
        for folder in folders:
            if is_test(split_key(read(folder/'spec.json')))==test:
                entry(rows,folder,base['pins'])
        if not test:
            for r in rows:
                for features,y in r['rows']: table.record(features,y)
            archive.write(OUT/'frozen.json',dict(total=table.total,
                coarse=[(k,table.coarse[k]) for k in sorted(table.coarse)],
                fine=[(k,table.fine[k]) for k in sorted(table.fine)],protocol=archive.digest(PLAN)))
    train,held = by_split[False],by_split[True]
    assert not {r['group'] for r in train}&{r['group'] for r in held}
    assert len(train)+len(held)==1200 and sum(r['points'] for r in train+held)==600
    observed = score(held,table)
    report = dict(protocol=archive.digest(PLAN),frozen=archive.digest(OUT/'frozen.json'),
        calibration=observed,full=opportunity(train+held),
        development=opportunity(train),heldOut=opportunity(held),
        heldOutBySeat={s:opportunity([r for r in held if r['side']==s]) for s in SIDES})
    archive.write(OUT/'seats.json',[{k:v for k,v in r.items() if k!='rows'} for r in train+held])
    archive.write(OUT/'result.json',report)
    print(json.dumps({k:report[k] for k in ('calibration','full')}))


if __name__=='__main__':
    if sys.argv[1:]==['register']: register()
    elif not sys.argv[1:]: run()
    else: raise SystemExit('use register or no arguments')
