"""Recheck every match, the arena ZIP receipts, adjudication and packed solver provenance."""
import json
from collections import Counter,defaultdict
from pathlib import Path
import statistics
import sys
import random

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.checkpoint_rollouts.escape_support import exposed
from referee import FowBoard, fow_moves, observation

STUDY='sketch5-compiled-reach-games-2026-11-14-rc1'


def review():
    base=ROOT/'results'/STUDY
    p=read(base/'protocol.json')
    assert p==read(ROOT/'benchmarks/plans'/(STUDY+'.json'))
    assert read(base/'inputs-before.json')==read(base/'inputs-after.json')
    assert sha(ROOT/p['archive'])==p['archiveSha256']
    q=read((ROOT/p['archive']).parent/'qualification.json')
    assert q['passed'] and q['archive']==p['archiveSha256']
    assert read(base/'startup-audit.json')['initializations']==len(p['games'])*2
    assert read(base/'gate.json')['completed']
    groups=defaultdict(Counter)
    pairs=defaultdict(lambda:defaultdict(list))
    timing=defaultdict(list)
    records=[]
    for spec in p['games']:
        folder=base/spec['id']/'game'
        s=read(folder/'summary.json')
        assert not s['failure'] and read(folder/'audit.json')['passed']
        assert read(folder/'candidate.launch.json')['candidate']=='Fogitos Compiled Reach RC1'
        replay=read(folder/'replay.json')
        rows={r['ply']:r for r in map(json.loads,(folder/'candidate.jsonl').read_text().splitlines())}
        group=spec['stage']+'/'+spec['opponent']
        g=groups[group]
        g.update(games=1,points=s['score'])
        g[spec['color']+'Points']+=s['score']
        if spec['stage']=='population':
            pairs[group][spec['seed']].append(s['score'])
        board=FowBoard()
        last=None
        for frame,nxt in zip(replay['frames'],replay['frames'][1:]):
            if board.turn==(spec['color']=='white'):
                r=rows.pop(frame['ply'])
                assert frame[spec['color']]==observation(board,board.turn)
                assert r['move']==nxt['move'] and r['error'] is None
                timing[group].append([r['iterations'],r['decisionSeconds']])
                g.update(turns=1,emergency=int(r['source']=='emergency'))
                if s['score']==0 and nxt['ply']==s['plies']:
                    safe=[m.uci() for m in fow_moves(board) if not exposed(board,m.uci())]
                    threat=(r.get('kingGuard') or {}).get('counts',{}).get(r['move'])
                    last=dict(ply=r['ply'],move=r['move'],source=r['source'],clock=r['inputClockSeconds'],
                              worlds=r['currentWorlds'],sampleRisk=threat,escapes=safe)
                    g.update(terminalSearchLoss=int(r['source']=='search'),escapable=int(bool(safe)),
                             threatSeen=int(bool(threat and threat[1])))
            board.push_uci(nxt['move'])
        assert not rows
        records.append(dict(game=spec['id'],points=s['score'],reason=s['reason'],terminalLoss=last,
                            replay=sha(folder/'replay.json'),trace=sha(folder/'candidate.jsonl')))
    rng=random.Random(115700001)
    for k,g in groups.items():
        g['medianIterations']=statistics.median(x for x,_ in timing[k])
        g['medianDecisionSeconds']=statistics.median(y for _,y in timing[k])
        if k in pairs:
            assert len(pairs[k])==12 and all(len(x)==2 for x in pairs[k].values())
            points=[sum(x)/2 for x in pairs[k].values()]
            boot=sorted(statistics.mean(rng.choices(points,k=len(points))) for _ in range(10000))
            g['paired95']=[boot[249],boot[9749]]
    passed=all(groups[k]['points']>=15 for k in pairs)
    result=dict(groups=groups,passed=passed,forfeits=0,archive=q['archive'],records=records)
    save(ROOT/'results/compiled-reach-match-review-rc1.json',result)
    print(json.dumps(dict(groups=groups,passed=passed),indent=2))


if __name__=='__main__':
    with compute_slot('review compiled reach CPU chess games'):
        review()
