"""Validate actual private wires, cache hits, and identical fixed-work policies on both colors."""
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_forecast_cache import qualify as q
from benchmarks.v5_deadline_reserve import player
from benchmarks.compute_slot import compute_slot


def main(p,out,local):
    q.environment(p)
    native=(out if local else out/'native').resolve()
    engine=(ROOT/('reference/assets/stockfish14' if local else p['stockfish'])).resolve()
    os.environ['FOW_PRIOR_PYTHON']=str(ROOT/('.venv/bin/python' if local else p['modelPython']))
    exe=out/'rule-contract'
    subprocess.run(['c++','-O3','-std=c++17','-pthread','-I',native/'sources',Path(__file__).with_name('rule_contract.cpp'),'-o',exe],check=True)
    subprocess.run([exe],check=True)
    table=q.read(ROOT/p['forecast'])['rows']
    results=[]
    # Fixed, previously seen development games solely for positive and negative controls.
    corp=ROOT/'results'/p['training'][0][0]
    roster=q.read(corp/'match-roster.json')
    for color in ('white','black'):
        s=next(x for x in roster if x['color']==color)
        hist=q.read(corp/'match'/s['id']/'spec.json')
        frames=json.load(gzip.open(corp/'match'/s['id']/'replay.json.gz'))['frames']
        measures=[]
        for arm in (-2,-1,0,1,2,3):
            brain=(ROOT/('results/local-v7-forecast-preparation-2026-11-22-v1/pristine' if local else p['frozenExperiment']+'/brain')) if arm==-2 else native/'brain'
            worker=player.Worker(SimpleNamespace(brain=str(brain),seed=p['contractSeed'],rounds=24,engine=str(engine)),'candidate',color[0])
            stream=[]; rows=[]; prepared={}; offers=[]
            try:
                for turn in range(1,5):
                    ply=2*(turn-1)+int(color=='black')
                    views=[f[color] for f in frames[max(0,ply-1):ply+1]]
                    actual='-' if turn==1 else frames[ply-1]['move']
                    if actual!='-':stream.append(actual)
                    stream+=views
                    if arm>=-1 and turn>=3:q.lab(worker,'CACHEMEASURE '+str(arm))
                    end=time.monotonic()+50;worker.send(player.wire(turn,actual,'-',180.,end,views))
                    row=worker.read(end);assert row and row['choice']!='-'
                    rows.append(row)
                    if turn==2 and arm>=0:
                        move=frames[ply+1]['move']
                        offers=q.predictions.offer(table,color,stream,turn,move)
                        if arm<2:offers=[x for x in offers if x[3]=='-']
                        prepared=q.lab(worker,q.plan_command(arm,move,offers,.475))
                    if turn==2:
                        keys=q.predictions.private_keys(color,stream,turn,frames[ply+1]['move'])
                        from benchmarks.v8_head_to_head.forecast_audit import starts
                        assert dict(starts(frames,color,[2]))[ply]==keys
                        if len(stream)>2:
                            changed=list(stream);changed[0]=('?' if changed[0][0]!='?' else '-')+changed[0][1:]
                            other=q.predictions.private_keys(color,changed,turn,frames[ply+1]['move'])
                            assert other[:2]==keys[:2] and other[2]!=keys[2]
            finally:worker.close()
            compare=[{k:r.get(k) for k in ('choice','strategy','iterations','expansions','rootWorlds','positions','stockfishCalls')} for r in rows]
            if measures:assert compare==measures[0]['decisions'],(color,arm,compare,measures[0]['decisions'])
            measures.append(dict(arm=arm,decisions=compare,hits=[r.get('menuHits',0) for r in rows],prepared=prepared,
                                 futureDistinct=len(offers)))
        results.append(dict(color=color,game=hist['id'],arms=measures))
    assert any(sum(x['hits']) for r in results for x in r['arms'] if x['arm']>=0),'no live cache lookup exercised'
    q.save(out/'contracts.json',dict(passed=True,colors=results))
    print('Passed equal work and exact policy checks in both colors, including warm requests.')


if __name__=='__main__':
    p=q.read(Path(sys.argv[1]));out=Path(sys.argv[2]);local=sys.argv[3]=='mac'
    if local:
        with compute_slot(out.name):main(p,out,True)
    else:main(p,out,False)
