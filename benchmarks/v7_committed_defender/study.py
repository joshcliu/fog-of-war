"""Gate a private, whole-game target-response policy on forecasting actual v7 replies."""
from collections import defaultdict
from contextlib import closing
import gzip
import json
import math
import os
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_alias_attack.local_check import ROOT, Worker, check_native, compute_slot, digest, private_turns, scorer_env, wire, write
from benchmarks.v7_target_structure import queen_root_probe as fixtures, release_commitment as calibration

HERE=Path(__file__).resolve().parent
ID='local-v7-committed-defender-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID


def register():
    parent=json.loads(fixtures.PLAN.read_bytes())
    calibration_index=json.loads(calibration.archive.OUTPUT.read_bytes())
    used={tuple(json.loads((ROOT/f).read_bytes())['opening'][:2])
          for f in calibration_index['pins'] if f.endswith('/spec.json')}
    archive=ROOT/'results/sketch5-v7-overnight-field-2026-11-24-v3'
    pairs=defaultdict(dict)
    for f in sorted((archive/'replicate').glob('v7-*-v7-*/spec.json')):
        s=json.loads(f.read_bytes())
        assert s['arm']=='ordinary' and s['opponent']==s['mode']=='v7'
        pairs[s['seed']][s['color']]=(tuple(s['opening']),f)
    cases=[]
    sources=[archive/'protocol.json',fixtures.PLAN,calibration.OUT,calibration.archive.OUTPUT,
             Path(__file__).resolve(),HERE/'response.hpp',ROOT/'benchmarks/v7_alias_attack/local_check.py',
             ROOT/'benchmarks/v6_tactical_sampler/verify_release.py',ROOT/'benchmarks/v6_tactical_sampler/server.py']
    for seed,seats in sorted(pairs.items()):
        if len(seats)!=2:continue
        opening,_=seats['white']
        assert opening==seats['black'][0]
        family=opening[:2]
        if family in used:continue
        used.add(family)
        turn=(4,8,12,16)[(len(cases)//2)%4]
        for seat,(_,f) in sorted(seats.items()):
            path=f.with_name('replay.json.gz')
            cases.append(dict(archiveSeed=seed,seat=seat,turn=turn,family=' '.join(family),
                              path=str(path.relative_to(ROOT))))
            sources.extend((f,path))
        if len(cases)==48:break
    assert len(cases)==48 and len({r['family'] for r in cases})==24
    p=dict(id=ID,pins=parent['pins']|{str(f.relative_to(ROOT)):digest(f) for f in sources},
           cases=cases,engine=parent['engine'],brain=parent['brain'],model=parent['model'],
           rate=json.loads(calibration.OUT.read_bytes())['hardRate'],seed=3498113301,bootstrap=3498110073,
           law='On each modeled defender information set with at least one update and a unique most probable action, forecast the top move with the separate 600-game v7 hard-commit frequency. Otherwise keep the three most likely actions, transferring tail mass to the first. Model top-three membership as stable because the rivals actual private search is unavailable. Unupdated or tied modes retain the mixture. Weight paths as in native search and apply the transformation before pooling across hidden histories. No opponent clock, actual roots, private view or engine seed at decision time.',
           player='Run full native v7. On every ordinary move, price the difference between modeled and native reply probabilities on expanded next-reply nodes using the native continuation values below them. Weight by the current solver root reaches. Prefer an alternative only when its additional response premium over native exceeds the native action-utility gap. Preserve sampled certain terminal wins and avoid a sampled certain loss if the native action avoids one. Incomplete coverage gets zero premium. Charge at most 100ms extra on the game clock per turn and leave 25ms headroom. A timeout publishes the already completed native action. Default disabled; ordinary v7 opponents untouched.',
           design='48 forecasts in 24 opening families disjoint from all calibration families. Frozen independent target-release archives. Alternate both seats at each origin family across own decisions 4, 8, 12, 16, after any prescribed prefix. Reconstruct the acting private inputs and previous actual own moves at four fixed rounds. At the measured decision give the private readout the recorded own action as a hypothetical. Freeze raw and projected forecasts before grading the archived opposing reply. If a game ended or a search lacks support, give zero gain for that scheduled origin. Both forecasts have an identical 2% floor over coordinate moves and END. Report coverage, top action, per-color log loss, family differences, expansion mass and turn distribution. No game points in this test.',
           gate='Require default-off fixed-work parity in eight private decisions, a legal enabled action in both seats, at least 32 supported origins of 48, a changed distribution on at least 12, a mean gain across all 24 families >=0.05 natural log units and a positive paired 95% lower bound. A pass earns a fresh balanced 24-game 180+2 screen against submitted v7 with 24 matched control games. Stop on integrity or worker errors, preserve all receipts. No retries or retuning on this panel.',
           resources='Mac CPU under common compute slot; serial private workers. This frozen-tree projection uses no additional Stockfish calls. The held-out target actions were played on Linux at 180+2. Do not pool with live match evidence.')
    write(PLAN,p)


def build(p):
    src=OUT/'sources'
    src.mkdir()
    with ZipFile(fixtures.ZIP) as archive:
        for item in archive.namelist():
            name=Path(item)
            if name.parent==Path('native') and name.suffix in ('.hpp','.cpp','.inc'):
                with archive.open(item) as original,(src/name.name).open('xb') as f:
                    shutil.copyfileobj(original,f)
    shutil.copyfile(HERE/'response.hpp',src/'response.hpp')
    path=src/'brain.cpp'
    body=replace(path.read_text(),'using namespace obscuro;', '#include "response.hpp"\nusing namespace obscuro;')
    rate=repr(p['rate'])
    marker='        while(std::getline(std::cin,line)){'
    body=replace(body,marker,marker+'''
            if(line.rfind("LABCOMMIT ",0)==0){
                if(!bot || empty)throw std::runtime_error("no private tree");
                std::cout<<committed_defender::forecast(*bot,line.substr(10),RATE).json()<<std::endl;
                continue;
            }'''.replace('RATE',rate))
    marker='choice=uci(result.first);m=std::move(result.second);'
    body=replace(body,marker,marker+'''
                        const char* mode=std::getenv("FOGITOS_COMMIT_REPLY");
                        if(!prefix && mode && std::string(mode)=="1")
                            choice=uci(committed_defender::choose(*bot,result.first,RATE,
                                       std::min(now()+.100,deadline-.025),m));'''.replace('RATE',rate))
    path.write_text(body)
    binary=OUT/'brain'
    subprocess.run(['c++','-std=c++17','-O3','-pthread',path,'-o',binary],check=True)
    return binary


def forecast(p,binary,case,idx):
    with gzip.open(ROOT/case['path'],'rt') as f:
        game=json.load(f)
    assert game['white']==game['black']=='v7' and game['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
    side=case['seat']
    ply=2*(case['turn']-1)+int(side=='black')
    frames=game['frames']
    # The next label may be END if the recorded move ends the game.
    if ply+1>=len(frames):return {'status':'game ended before decision'}
    action=frames[ply+1]['move']
    args=SimpleNamespace(brain=str(binary),engine=str(ROOT/p['engine']),seed=p['seed']+idx*2048,rounds=4)
    with closing(Worker(args,'candidate',side[0])) as worker:
        for seq,(_,previous,views,bank) in enumerate(private_turns(frames,side,case['turn']),1):
            end=time.monotonic()+180
            worker.send(wire(seq,previous,'-',bank,end,views))
            row=worker.read(end+3)
            assert row and row['seq']==seq
        assert seq==case['turn']
        if row['choice']=='-':return {'status':'native unavailable'}
        worker.send(('LABCOMMIT '+action+'\n').encode())
        shot=worker.read(time.monotonic()+60)
        assert shot is not None
    return dict(status='supported' if shot['roots'] else 'no weighted roots',forecast=shot,ownAction=action,
                native=row['choice'],iterations=row['iterations'],positions=row['positions'])


def grade(case,row):
    if row['status']!='supported':return dict(gain=0.,changed=False)
    with gzip.open(ROOT/case['path'],'rt') as f:
        frames=json.load(f)['frames']
    ply=2*(case['turn']-1)+int(case['seat']=='black')
    assert frames[ply+1]['move']==row['ownAction']
    label=frames[ply+2]['move'] if len(frames)>ply+2 else 'END'
    raw=row['forecast']['raw'];model=row['forecast']['model']
    assert raw.keys()==model.keys()
    assert all(all(math.isfinite(v) and v>=0. for v in d.values()) and abs(sum(d.values())-1)<1e-6 for d in (raw,model))
    def loss(d):
        return -math.log(.98*d.get(label,0.)+.02/4209)
    variation=sum(abs(raw[m]-model[m]) for m in raw)/2
    return dict(label=label,gain=loss(raw)-loss(model),rawLoss=loss(raw),modelLoss=loss(model),
                rawTop=min(raw,key=lambda k:(-raw[k],k))==label,modelTop=min(model,key=lambda k:(-model[k],k))==label,
                changed=variation>1e-8,variation=variation)


def run():
    p=json.loads(PLAN.read_bytes())
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        binary=build(p)
        env=scorer_env(ROOT,sys.executable)|dict(FOW_PRIOR_MODEL=str(ROOT/p['model']),OPENBLAS_NUM_THREADS='1',
                                                 OMP_NUM_THREADS='1',FOGITOS_COMMIT_REPLY='0')
        os.environ.update(env)
        engine=ROOT/p['engine']
        parity={s:check_native(s,[(ROOT/p['brain'],engine,env),(binary,engine,env)]) for s in ('white','black')}
        # Test the opt-in publication path against the actual legal menu without requiring native parity.
        from benchmarks.v6_phase_clock.contracts import history
        enabled=[]
        os.environ['FOGITOS_COMMIT_REPLY']='1'
        for idx,side in enumerate(('w','b')):
            args=SimpleNamespace(brain=str(binary),engine=str(engine),seed=p['seed']-100+idx,rounds=4)
            with closing(Worker(args,'candidate',side)) as worker:
                for seq,(previous,views,legal) in enumerate(history(side=='w'),1):
                    end=time.monotonic()+90
                    worker.send(wire(seq,previous,'-',180,end,views))
                    row=worker.read(end+2)
                    assert row and row['choice'] in legal and row.get('commitStatus') in ('complete','no weighted roots','expired')
                    enabled.append(dict(seat=side,turn=seq,move=row['choice'],status=row['commitStatus']))
                    if seq==4:break
        assert all(any(r['seat']==s and r['status']=='complete' for r in enabled) for s in ('w','b'))
        write(OUT/'qualification.json',dict(binary=digest(binary),parity=parity,enabled=enabled))
        os.environ['FOGITOS_COMMIT_REPLY']='0'
        rows=[]
        for i,case in enumerate(p['cases']):
            obs=forecast(p,binary,case,i)
            write(OUT/f'forecast-{i}.json',dict(case=case,**obs))
            row=dict(**case,status=obs['status'],**grade(case,obs))
            write(OUT/f'grade-{i}.json',row)
            rows.append(row)
        groups=defaultdict(list)
        for r in rows:groups[r['family']].append(r['gain'])
        deltas=[mean(v) for v in groups.values()]
        assert len(deltas)==24 and all(len(v)==2 for v in groups.values())
        rng=random.Random(p['bootstrap'])
        boot=sorted(mean(rng.choices(deltas,k=len(deltas))) for _ in range(10000))
        supported=[r for r in rows if r['status']=='supported']
        changed=sum(r['changed'] for r in rows)
        def describe(subset):
            ss=[r for r in subset if r['status']=='supported']
            return dict(scheduled=len(subset),supported=len(ss),changed=sum(r['changed'] for r in ss),
                        rawNLL=mean(r['rawLoss'] for r in ss) if ss else None,
                        modelNLL=mean(r['modelLoss'] for r in ss) if ss else None,
                        rawTop=sum(r['rawTop'] for r in ss),modelTop=sum(r['modelTop'] for r in ss))
        write(OUT/'result.json',dict(overall=describe(rows),byActingSeat={s:describe([r for r in rows if r['seat']==s])
              for s in ('white','black')},familyGain=mean(deltas),paired95=[boot[249],boot[9749]],
              qualifies=len(supported)>=32 and changed>=12 and mean(deltas)>=.05 and boot[249]>0))
    except Exception as e:
        write(OUT/'failure.json',dict(error=repr(e),completed=len(list(OUT.glob('grade-*.json')))))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:register()
    elif not sys.argv[1:]:
        with compute_slot(ID):run()
    else:raise SystemExit('use register or no arguments')
