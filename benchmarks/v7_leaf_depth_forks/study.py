"""Score identical v7 frontier leaves at two depths, then evaluate the actions."""
from collections import Counter
from contextlib import closing,ExitStack
import gzip,json
from pathlib import Path
import random,sys,time
from statistics import median
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_reply_depth_factorial import study as field
from benchmarks.v7_leaf_depth_forks import build as builder

MODES=('depth1','depth4')


def votes(game,seat,seed,repeat=False):
    order=list(MODES);random.Random(seed).shuffle(order)
    probes,elapsed,signatures={},{},[]
    for mode in order+(list(MODES) if repeat else []):
        child,receipt=field.copy_worker(seat.workers[0])
        with closing(child):
            start=time.monotonic()
            r=field.read_finished(child,f'LABLEAF {mode} {seed}')
            elapsed[mode]=time.monotonic()-start
        if mode in probes:assert r==probes[mode]
        signatures.append(receipt['signature'])
        assert r['selected'] in {m.uci() for m in field.live.referee.fow_moves(game.board)}
        assert r['updates']==64 and r['depth']==int(mode[-1]) and r['menus']<=32
        probes[mode]=r
    assert len(set(signatures))==1
    for k in ('complete','menus','leafCount','rootPaths','updates','layout'):
        assert probes['depth1'][k]==probes['depth4'][k],k
    return dict(arms=probes,elapsed=elapsed,sourceSignature=signatures[0],order=order)


def qualify(p,dest):
    case=field.base.parent.example(p)
    def canonical(folder):
        with ExitStack() as scope:
            return field.forks.replay_private_prefix(p,case,ROOT/folder/'brain',4,scope)[2]
    assert canonical(p['frozenExperiment'])==canonical(p['baseLaboratory'])==canonical(p['output'])
    receipt={}
    for side,name in enumerate(('white','black')):
        with gzip.open(ROOT/p['privateFixtures'][name],'rt') as src:frames=json.load(src)['frames']
        g=field.live.Game();folder=dest/name;folder.mkdir()
        with ExitStack() as scope:
            seats=field.seats_for(p,dict(side=side,seed=p['qualificationSeed']),scope,rounds=4)
            for frame in frames[1:]:assert not field.prefix_move(g,seats,frame['move'])
            assert g.seat==side and not field.live.end(g)
            row,early=field.live.decide(g,seats)
            assert not early and row['decisionSource']=='search'
            receipt[name]=votes(g,seats[side],p['qualificationSeed']+side,True)
            arms=receipt[name]['arms']
            assert all(r['complete'] and r['engineCalls']>0 for r in arms.values())
            assert arms['depth1']['leafFingerprint']!=arms['depth4']['leafFingerprint']
            field.continuations(g,seats,arms,p['qualificationSeed']+42,folder,True)
    return dict(privateParity=True,repeatable=True,sameFrontier=True,fixtures=receipt)


def summarize(rows,p):
    assert len(rows)==len(p['origins']) and len({r['index'] for r in rows})==len(rows)
    out=ROOT/p['output']
    for f,h in json.loads((out/'build.json').read_bytes()).items():assert field.shared.sha(out/f)==h
    scores={m:Counter() for m in MODES};transitions=Counter();groups={};exclusions=Counter();errors=[]
    enrolled=[r for r in rows if r['enrolled']]
    for r in rows:
        side=r['side'];diff=0
        for m,o in r.get('outcomes',{'prefix':r.get('outcome',{})}).items():
            if o.get('failedSide'):errors.append([r['index'],m,o])
        if r['enrolled']:
            pts={m:field.base.points(r['outcomes'][m],side) for m in MODES}
            for m,v in pts.items():scores[m].update(games=1,points=v);scores[m]['whitePoints' if side==0 else 'blackPoints']+=v
            diff=pts['depth4']-pts['depth1']
            transitions[f"{pts['depth1']:g} to {pts['depth4']:g}"]+=1
        else:exclusions[r['reason']]+=1
        b=groups.setdefault(r['block'],{});assert side not in b;b[side]=diff
    assert all(set(b)=={0,1} for b in groups.values())
    strata=[[sum(b.values())/2 for i,b in groups.items() if i%2==j] for j in (0,1)]
    rng=random.Random(p['bootstrapSeed'])
    boot=sorted(sum(sum(rng.choices(s,k=len(s))) for s in strata)/len(groups) for _ in range(20000))
    ci=[boot[499],boot[19499]]
    changes=sum(r['probes']['depth1']['selected']!=r['probes']['depth4']['selected'] for r in enrolled)
    return dict(scheduled=len(rows),enrolled=len(enrolled),scores=scores,changedMoves=changes,
        transitions=transitions,exclusions=exclusions,forfeits=errors,paired95=ci,
        pairedGain=sum(sum(b.values()) for b in groups.values())/len(rows),
        medianProbeSeconds={m:median(r['elapsed'][m] for r in enrolled) if enrolled else None for m in MODES},
        uniqueTerminalContinuations=len(enrolled)+changes,
        eligibleForFreshReplication=len(enrolled)>=72 and changes>=12 and not errors and ci[0]>0)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve();p=field.forks.read(path);out=ROOT/p['output']
    if len(sys.argv)==2:
        with (field.forks.compute_slot(p['id']),patch.object(field.batch,'__file__',__file__),
              patch.object(field.batch.method,'build',builder.build),patch.object(field.batch,'summarize',summarize),
              patch.object(field.shared.bounded,'run_logged',field.lanes.run_logged)):
            field.batch.run(p,path,out)
    else:
        field.base.parent.configure(p)
        stage,index=sys.argv[2],int(sys.argv[3]);dest=out/stage/str(index)
        with patch.object(field,'votes',votes):
            row=qualify(p,dest) if stage=='qualification' else field.origin(p,index,dest)
        field.shared.save(dest/'receipt.json',row)
