"""Conditional 2 x 24 normal-clock games against the exact submitted v6 worker."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import hashlib
import zipfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v6_streamed_search import matches
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_phase_clock.replication import fixtures
from benchmarks.v6_phase_clock.matrix import interval
from benchmarks.v6_tactical_sampler.build import build,HERE


def read(path):return json.loads(Path(path).read_text())

def play(p,dest):
    spec=read(dest/'spec.json')
    def seated(q,role,seed,log):
        cmd=command(q,role,seed,log)
        if role!='candidate':return cmd
        return ['env','FOW_TACTICAL32='+spec['arm'],'FOW_PRIOR_SCRIPT='+str(HERE/'server.py'),
              'FOW_PRIOR_MODEL='+str(ROOT/q['output']/'model'),'FOW_PRIOR_PYTHON='+str(ROOT/q['modelPython']),*cmd]
    with patch.object(matches,'command',seated):
        matches.play(p,dest)
    r=read(dest/'score.json')
    receipt=read(dest/'receipt.json')
    for side,argv in zip(('white','black'),receipt['commands'],strict=True):
        focal=side==spec['color']
        assert Path(argv[argv.index('--brain')+1])==ROOT/(p['output']+'/brain' if focal else p['reserveBrain'])
        assert ('FOW_TACTICAL32='+spec['arm'] in argv)==focal
    trace=dest/(spec['color']+'.jsonl.gz')
    rows=[json.loads(x) for x in gzip.open(trace,'rt')] if trace.exists() else []
    searched=[x for x in rows if x['decisionSource']=='search']
    for x in searched:
        assert x['tacticalEnabled']==(spec['arm']=='tactical')
        assert 0<=x['sampleCandidates']<=512 and 0<=x['tacticalSwaps']<=4
    if spec['arm']=='current':assert not any(x['tacticalSwaps'] for x in searched)
    r['diagnostics']=dict(search=len(searched),scored=sum(x['sampleCandidates']>0 for x in searched),
        swaps=sum(x['tacticalSwaps'] for x in searched),changed=sum(x['tacticalSwaps']>0 for x in searched),
        expired=sum(x['samplerExpired'] for x in searched),samplerSeconds=sum(x['samplerSeconds'] for x in searched),
        sources=dict(Counter(r['decisionSource'] for r in rows)))
    shared.save(dest/'score.json',r)


def stage(p,path,stage,lanes):
    out=ROOT/p['output'];safety=stage=='safety'
    count=2 if safety else p['pairs'];seed=p['safetySeed'] if safety else p['firstSeed']
    roster=fixtures(dict(p,firstSeed=seed,pairs=count))
    for spec in roster:spec.update(stage=stage,workers=0)
    random.Random(seed).shuffle(roster)
    shared.save(out/(stage+'-roster.json'),roster)
    def worker(spec,lane):
        dest=out/stage/spec['id'];dest.mkdir(parents=True,exist_ok=False);shared.save(dest/'spec.json',spec)
        rec=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,dest],dest/'worker',lane)
        if rec['returncode']:raise RuntimeError(spec['id']+' '+(dest/'worker/stderr.txt').read_text()[-1500:])
        return dict(ok=True,row=read(dest/'score.json'))
    def publish(receipt):
        with (out/(stage+'-closed.jsonl')).open('a') as f:print(json.dumps(receipt),file=f)
    closed=shared.schedule(roster,lanes,worker,publish)
    failures=[r for r in closed if not r['ok']]
    if failures:raise RuntimeError(str(failures[0]))
    rows=[r['row'] for r in closed]
    assert {r['id'] for r in rows}=={s['id'] for s in roster} and len(rows)==len(roster)
    arms={};rates={}
    for arm in p['arms']:
        games=[r for r in rows if r['arm']==arm]
        rates[arm]=[sum(r['points'] for r in games if r['seed']==s)/2 for s in range(seed,seed+count)]
        arms[arm]=dict(games=len(games),points=sum(r['points'] for r in games),
            wdl=[sum(r['points']==v for r in games) for v in (1,.5,0)],forfeits=sum(bool(r['forfeit']) for r in games),
            changed=sum(r['diagnostics']['changed'] for r in games),scored=sum(r['diagnostics']['scored'] for r in games),
            expired=sum(r['diagnostics']['expired'] for r in games),score=interval(rates[arm]))
    diff=interval([a-b for a,b in zip(rates['tactical'],rates['current'])])
    report=dict(arms=arms,difference=diff,clean=not any(s['forfeits'] for s in arms.values()))
    shared.save(out/(stage+'-summary.json'),report)
    print(stage,arms,'difference',diff,flush=True)
    return report


def run(p,path):
    assert state()==1
    for name,pin in (p['hashes']|p['remoteHashes']).items():
        if shared.sha(ROOT/name)!=pin:raise ValueError('input changed '+name)
    gate=read(ROOT/p['diagnostic']/'result.json')
    assert gate['gate'] and shared.sha(ROOT/p['diagnostic']/'positions.json')==gate['positionHash']
    out=ROOT/p['output'];out.mkdir(exist_ok=False);shared.save(out/'protocol.json',p)
    subprocess.run([ROOT/p['modelPython'],'-Bu',HERE/'export.py',p['baseline'],out/'model'],check=True,
                   env=dict(os.environ,CUDA_VISIBLE_DEVICES='',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'))
    build(ROOT/p['base'],out)
    manifest=read((ROOT/p['reserveBrain']).parent/'build.json')
    assert shared.sha(ROOT/p['reserveBrain'])==manifest['binary']
    with zipfile.ZipFile(ROOT/p['release']) as submitted:
        for member,local in [('bin/brain',p['reserveBrain']),('bin/stockfish14',p['stockfish']),
                             ('player.py','benchmarks/v5_deadline_reserve/player.py')]:
            with submitted.open(member) as archive:
                assert hashlib.file_digest(archive,'sha256').hexdigest()==shared.sha(ROOT/local)
    parity=check_parity(out/'brain',ROOT/p['reserveBrain'],ROOT/p['stockfish'])
    shared.save(out/'build.json',dict(brain=shared.sha(out/'brain'),opponent=manifest['binary'],disabled=parity,
                model=read(out/'model/parity.json')))
    allocation=shared.hardware(p['resources'],p['resources']['maximumWorkers']);shared.save(out/'allocation.json',allocation)
    lanes=shared.bounded.LANES=allocation['lanes']
    (out/'slots').mkdir()
    for i in range(6):(out/'slots'/str(i)).touch()
    safe=stage(p,path,'safety',lanes)
    if not safe['clean']:
        shared.save(out/'result.json',dict(status='stopped on safety forfeits',safety=safe));return
    normal=stage(p,path,'match',lanes)
    tactical=normal['arms']['tactical']
    shared.save(out/'result.json',dict(status='complete',safety=safe,match=normal,
        qualifies=normal['clean'] and tactical['points']>=15 and tactical['changed']>0 and normal['difference']['estimate']>0))

if __name__=='__main__':
    protocol=Path(sys.argv[1]).resolve();p=read(protocol)
    if len(sys.argv)>2:play(p,Path(sys.argv[2]))
    else:
        with compute_slot('tactical sampler games'):run(p,protocol)
