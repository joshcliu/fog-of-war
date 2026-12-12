"""Describe archived game/turn duration; stdlib only, no bot or referee calls."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'results/arena-fogitos-v3-monitor/length-comparison-2026-11-06.json'
HASHES = {}


def read(path):
    raw = path.read_bytes()
    HASHES[str(path.relative_to(ROOT))] = hashlib.sha256(raw).hexdigest()
    return json.loads(raw)


def rows(path):
    raw = path.read_bytes()
    HASHES[str(path.relative_to(ROOT))] = hashlib.sha256(raw).hexdigest()
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def stats(xs):
    xs = sorted(xs)
    if not xs:
        return {'n': 0}
    def q(p):
        k = (len(xs)-1)*p
        lo = int(k)
        return xs[lo] + (xs[min(lo+1,len(xs)-1)]-xs[lo])*(k-lo)
    return dict(n=len(xs), mean=statistics.mean(xs), median=q(.5),
                p95=q(.95), minimum=xs[0], maximum=xs[-1])


def game(replay, color, identifier, metrics=None):
    assert replay['timeControl'] == {'baseSeconds':180, 'incrementSeconds':2}
    frames = replay['frames']; ix = 0 if color == 'white' else 1
    turns = []; all_seconds = []
    metrics = {r['ply']:r for r in (metrics or [])}
    for ply in range(len(frames)-1):
        assert frames[ply]['ply'] == ply
        side = ply % 2
        seconds = frames[ply]['clocks'][side] + 2 - frames[ply+1]['clocks'][side]
        assert seconds >= -.002
        all_seconds.append(seconds)
        if side != ix:
            continue
        row = dict(ply=ply, turn=ply//2+1, seconds=seconds,
                   clock=frames[ply]['clocks'][side])
        if metrics:
            m = metrics[ply]
            assert m['move'] == frames[ply+1]['move']
            row.update(source=m['source'], worlds=m['currentWorlds'],
                       nodes=m['treeNodes'], iterations=m['iterations'],
                       enumerationComplete=m['enumerationComplete'])
        turns.append(row)
    result = replay['result']
    score = .5 if result == '1/2-1/2' else float(result == ('1-0' if ix == 0 else '0-1'))
    return dict(id=identifier, color=color, plies=len(frames)-1, fullMoveEquivalents=(len(frames)-1)/2,
                totalChargedSeconds=sum(all_seconds), turns=turns, score=score,
                reason=replay['reason'], finalClock=frames[-1]['clocks'][ix])


def describe(gs):
    turns = [t for g in gs for t in g['turns']]
    stages = []
    for lo,hi in [(1,10),(11,20),(21,40),(41,60),(61,10000)]:
        ts = [t for t in turns if lo <= t['turn'] <= hi]
        measured = [t for t in ts if 'source' in t]
        stages.append(dict(ownMoveRange=[lo,hi], turns=len(ts),
            games=sum(any(lo<=t['turn']<=hi for t in g['turns']) for g in gs),
            seconds=stats([t['seconds'] for t in ts]), clock=stats([t['clock'] for t in ts]),
            emergencyDecisions=sum(t['source']=='emergency' for t in measured) if measured else None,
            zeroWorldDecisions=sum(t['worlds']==0 for t in measured) if measured else None,
            currentWorlds=stats([t['worlds'] for t in measured])))
    return dict(games=len(gs), fullMoveEquivalents=stats([g['fullMoveEquivalents'] for g in gs]),
        ownTurns=stats([len(g['turns']) for g in gs]), totalChargedSeconds=stats([g['totalChargedSeconds'] for g in gs]),
        ownTurnSeconds=stats([t['seconds'] for t in turns]),
        ownPerGameMeanSeconds=stats([statistics.mean(t['seconds'] for t in g['turns']) for g in gs]),
        finalClock=stats([g['finalClock'] for g in gs]),
        lossFinalClock=stats([g['finalClock'] for g in gs if g['score']==0]),
        endings=dict(Counter(g['reason'] for g in gs)), stages=stages,
        byResult={str(s):dict(games=sum(g['score']==s for g in gs),
            fullMoveEquivalents=stats([g['fullMoveEquivalents'] for g in gs if g['score']==s]),
            ownTurnSeconds=stats([t['seconds'] for g in gs if g['score']==s for t in g['turns']]))
            for s in [0,.5,1]})


def main():
    if OUT.exists():
        raise FileExistsError('Preserve completed analysis: '+str(OUT))
    arena = ROOT/'results/arena-fogitos-v3-monitor'
    manifest = read(arena/'survey-selection-2026-11-05.json')
    data = {'arena_v3':[], 'sketch5_ep_parent':[], 'macos_idle_parent':[]}
    for g in manifest['games']:
        p = arena/'replays'/(g['id']+'.json')
        replay = read(p)
        assert HASHES[str(p.relative_to(ROOT))] == manifest['files'][str(p.relative_to(ROOT))]
        color = 'white' if g['white']=='Fogitos' else 'black'
        assert g[color+'Version']==3
        data['arena_v3'].append(game(replay,color,g['id']))
    linux = ROOT/'results/sketch5-misty-arena-terminal-2026-11-05-v2'
    for folder in sorted(linux.glob('screen-*/game')):
        summary = read(folder/'summary.json')['games']
        assert len(summary)==1 and summary[0]['opponent']=='parent'
        s = summary[0]; identifier = f"{s['seed']}-{s['color']}"
        color = 'black' if s['color']=='white' else 'white'
        r = read(folder/(identifier+'.json')); assert r[color]=='Fogitos EP parent'
        data['sketch5_ep_parent'].append(game(r,color,identifier,rows(folder/(identifier+'-opponent-metrics.jsonl'))))
    mac = ROOT/'results/macos-native-exchange-screen-2026-11-06-v1'
    audit = read(ROOT/'results/macos-native-exchange-screen-review-2026-11-06-v1/audit.json')
    assert audit['passed'] and audit['scores']['completedGames']==24
    for record in audit['games']:
        spec=record['spec'];label=f"screen-{spec['seed']}-{spec['color']}";folder=mac/label
        color='black' if spec['color']=='white' else 'white'
        r=read(folder/'replay.json');m=rows(folder/'parent.jsonl')
        for name in ['replay.json','parent.jsonl']:
            assert HASHES[str((folder/name).relative_to(ROOT))]==record['inputHashes'][name]
        data['macos_idle_parent'].append(game(r,color,label,m))
    assert [len(data[k]) for k in data]==[150,24,24]
    signatures=read(arena/'survey-emergency-signatures-2026-11-05.json')
    sig=[g for g in signatures['games'] if g['consecutiveMatchingTail']>=3]
    report=dict(createdAt=datetime.now(timezone.utc).isoformat(),
        method='Archived clock difference + increment, per completed move. No bot/referee/native execution. Arithmetic post-hoc description only.',
        cohorts={k:describe(gs) for k,gs in data.items()},
        arenaLongEmergencySignatures=dict(games=len(sig), losses=sum(g['score']==0 for g in sig),
            wins=sum(g['score']==1 for g in sig),
            starts=[dict(game=g['game'],score=g['score'],tail=g['consecutiveMatchingTail'],
                ownMove=g['moves'][-g['consecutiveMatchingTail']]['ply']//2+1,
                clock=g['moves'][-g['consecutiveMatchingTail']]['clock']) for g in sig]),
        inputs=HASHES,limitations=[
            'Arena sample is the fixed 150-game November5 v3 snapshot, not all current games.',
            'Versions and opponents differ; cohorts are not an equal-work hardware experiment or strength comparison.',
            'Sketch5 EP parent includes serialization/error-containment repairs; Mac parent is older Idle Budget.',
            'Whole-game charged seconds exclude initialization and time outside clocks, including failed unanswered turns.',
            'A ply is one player action; full-move equivalents divide plies by two.',
            'Stage groups condition on games lasting that long; their means do not identify a causal late-game decline.',
            'Arena has no per-turn internal counters. Lexicographic emergency matches are signatures, not proof.',
            'Only completed 24-game local/Linux screens are included; active cohorts are excluded.'])
    with OUT.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps({k:{n:v[n] for n in ['games','fullMoveEquivalents','ownTurnSeconds','totalChargedSeconds','lossFinalClock']} for k,v in report['cohorts'].items()},indent=2))


if __name__=='__main__':
    main()
