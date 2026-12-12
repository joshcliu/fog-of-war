"""Qualify a private reply policy and measure its points against the release."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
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

from benchmarks.v6_live_forks import family as live
from benchmarks.v7_committed_defender import study as native
from benchmarks.v7_fresh_grid.register import fresh_openings
from benchmarks.v7_king_offers import model

ROOT=model.ROOT
HERE=Path(__file__).resolve().parent
PLAN=model.PLAN.with_name('local-v7-king-offer-games-2026-11-27-v1.json')
OUT=ROOT/'results'/PLAN.stem
SIDES=('white','black')


def register():
    parent=json.loads(model.PLAN.read_bytes())
    frozen=json.loads(native.PLAN.read_bytes())
    paths=parent['train']+[z for files in parent['splits'].values() for z in files]
    families={tuple(json.loads((ROOT/z).read_bytes())['opening'][:2]) for z in paths}
    scripts=[]
    for seed in range(3572000001,3572000101):
        for line in fresh_openings(seed):
            key=tuple(line[:2])
            if key in families:continue
            families.add(key)
            scripts.append(line)
            if len(scripts)==6:break
        if len(scripts)==6:break
    assert len(scripts)==6
    files=[model.PLAN,native.PLAN,Path(__file__).resolve(),HERE/'response.hpp',HERE/'contract.cpp',
           native.HERE/'response.hpp',Path(live.__file__).resolve(),ROOT/'benchmarks/v6_live_forks/controller.py',
           ROOT/'benchmarks/overflow_fork/family.py',ROOT/'benchmarks/v5_deadline_reserve/player.py',
           ROOT/'benchmarks/v6_tactical_sampler/verify_release.py']
    pins=frozen['pins']|{str(f.relative_to(ROOT)):native.digest(f) for f in files}
    native.write(PLAN,dict(id=PLAN.stem,parent=model.ID,pins=pins,brain=frozen['brain'],engine=frozen['engine'],
        model=frozen['model'],openings=[o for line in scripts for o in ([],line)],
        seeds=[3572100001+2048*i for i in range(12)],orderSeed=3572300001,bootstrap=3572400001,
        comparison='Require positive sealed three-class forecast study. Embed its single frozen table in a release-source native worker. For each expanded modeled reply to a newly offered piece, combine its native reply probabilities 1:1 with the table conditional on that defender’s private views and available reply classes. Keep native within-class proportions (uniform when previously zero). Reprice all three classes using completed child continuations and actual private root reach. Keep the native choice unless positive relative gain pays the native utility gap. Reject increases in immediate sampled own-king loss, retain forced wins, and keep native on expiry. Cap the extra pass at 100 ms with 25 ms remaining. Use the unchanged native fallback for either seat.',
        qualification='Independent C++ vs Python feature and reply-distribution contracts on the first 12 development replays, both colors, every nonterminal unforced transition. Require at least 10 offers and representation of both seats. Require fixed-work release parity with policy off for 4 turns each color. Freeze native hash and all 160 rows before any games.',
        gate='Local Mac 180+2, two simultaneous games. Each of 12 fresh starts gets both colors of the specialist and both colors of ordinary self-play against the same frozen release. Six natural starts and six new scripted opening families. Count all results. Stop on first error/forfeit. Require 15/24 points, four games with changed choices, zero forfeits or audit errors, and positive lower two-sided 95% opening-paired bootstrap gain stratified by start type. A pass qualifies for a fresh Linux test; 85% requires separate confirmation.'))


def build(table):
    src=OUT/'source'
    src.mkdir()
    with ZipFile(native.fixtures.ZIP) as release:
        for member in release.namelist():
            path=Path(member)
            if path.parent==Path('native') and path.suffix in ('.hpp','.cpp','.inc'):
                with release.open(member) as old,(src/path.name).open('xb') as new:
                    shutil.copyfileobj(old,new)
    assert len(table)==160 and all(len(row)==3 for row in table)
    for i,row in enumerate(table):
        assert all(math.isfinite(v) and 0<=v<=1 for v in row)
        assert math.isclose(sum(row),float(i>=20))
    literal=',\n'.join('{'+','.join(map(repr,row))+'}' for row in table)
    (src/'offer_table.hpp').write_text('inline constexpr double offer_table[160][3]={'+literal+'};\n')
    shutil.copyfile(native.HERE/'response.hpp',src/'commitment.hpp')
    shutil.copyfile(HERE/'response.hpp',src/'king_offer.hpp')
    shutil.copyfile(HERE/'contract.cpp',src/'offer_contract.cpp')
    path=src/'brain.cpp'
    body=native.replace(path.read_text(),'using namespace obscuro;',
        '#include "commitment.hpp"\n#include "offer_table.hpp"\n#include "king_offer.hpp"\nusing namespace obscuro;')
    marker='choice=uci(result.first);m=std::move(result.second);'
    body=native.replace(body,marker,marker+'''
                        const char* offer=std::getenv("FOGITOS_KING_OFFER");
                        if(!prefix && offer && std::string(offer)=="1")
                            choice=uci(king_offer::choose(*bot,result.first,std::min(now()+.100,deadline-.025),m));''')
    path.write_text(body)
    for source,output in [(path,'brain'),(src/'offer_contract.cpp','contract')]:
        subprocess.run(['c++','-std=c++17','-O3','-pthread',source,'-o',OUT/output],check=True)


def contracts(train,table):
    cases=[];expected=[];counts=Counter()
    for rel in train[:12]:
        spec,frames=model.king.load_game(rel)
        board=live.referee.FowBoard()
        for ply,frame in enumerate(frames[1:-1],1):
            before=board.fen(en_passant='fen')
            board.push_uci(frame['move'])
            if ply<=len(spec['opening']):continue
            side=SIDES[int(not board.turn)]
            cue=model.stimulus(frames[ply-1][side],frame[side],board.turn)
            key=-1
            probs=[]
            if cue:
                take,kind,visible,captured=cue
                legal=sorted(live.referee.fow_moves(board),key=lambda m:m.uci())
                groups=[model.classification(m,take) for m in legal]
                mask=sum(1<<c for c in set(groups))
                key=model.index(mask,kind,visible,captured)
                # A deterministic one-hot policy exercises zero-mass response classes.
                base=groups[0]
                probs=[.5*int(i==0)+.5*table[key][c]*(int(i==0) if c==base else 1/groups.count(c))
                       for i,c in enumerate(groups)]
                counts[side]+=1
            cases.append(before+'\t'+board.fen(en_passant='fen'))
            expected.append((key,probs))
    assert min(counts[s] for s in SIDES)>0 and counts.total()>=10
    rows=subprocess.run([OUT/'contract'],input='\n'.join(cases)+'\n',capture_output=True,text=True,check=True)
    for line,(key,probs) in zip(rows.stdout.splitlines(),expected,strict=True):
        observed=json.loads(line)
        assert observed['key']==key
        if probs:
            assert math.isclose(sum(probs),1.) and all(abs(a-b)<1e-9 for a,b in zip(probs,observed['mixed'],strict=True))
    return dict(transitions=len(cases),offers=counts)


def game(p,block,side,arm):
    seed,opening=p['seeds'][block],p['openings'][block]
    dest=OUT/f'{seed}-{SIDES[side]}-{arm}'
    dest.mkdir()
    g=live.Game()
    with ExitStack() as scope:
        seats=[]
        for i,name in enumerate(SIDES):
            binary=OUT/'brain' if i==side and arm=='specialist' else ROOT/p['brain']
            args=SimpleNamespace(brain=str(binary),engine=str(ROOT/p['engine']),seed=seed+1000000*i,
                                 rounds=0,role='candidate',laboratory=True)
            seat=live.Seat(live.CONTROL,args,name[0]);scope.callback(seat.close);seats.append(seat)
        for move in opening:
            assert not live.end(g) and seats[g.seat].gen.send('prefix '+move) is None
            row,ended=live.decide(g,seats)
            if ended:break
            assert row['move']==move and row['decisionSource']=='prefix'
            ended=live.commit(g,row)
            if ended:break
        else:ended=live.play(g,seats)
    assert ended
    live.log_game(dest,'game',g,ended)
    outcome=ended['result']
    assert outcome in ('1-0','0-1','1/2-1/2')
    pts=.5 if outcome=='1/2-1/2' else int(outcome==('1-0','0-1')[side])
    board=live.referee.FowBoard()
    reps=Counter([live.referee.position_key(board)])
    switches=[];counts=Counter()
    for i,turn in enumerate(g.trace):
        seat=i%2
        before,after=g.frames[i]['clocks'],g.frames[i+1]['clocks']
        assert abs(turn['bank']-before[seat])<2e-5 and 0<after[seat]<=before[seat]+2.001 and after[1-seat]==before[1-seat]
        assert live.referee.outcome(board,reps) is None and turn['side']==SIDES[seat]
        legal=live.referee.fow_moves(board)
        move=board.parse_uci(turn['move'])
        assert move in legal
        active=arm=='specialist' and seat==side and turn['decisionSource']=='search'
        assert ('offerStatus' in turn)==active
        if active:
            status=turn['offerStatus'];counts[status]+=1
            if status=='complete' and turn['move']!=turn['offerNative']:
                assert board.parse_uci(turn['offerNative']) in legal and turn['offerGain']>0
                switches.append(dict(ply=i+1,native=turn['offerNative'],move=turn['move'],gain=turn['offerGain']))
        board.push(move);reps[live.referee.position_key(board)]+=1
        assert g.frames[i+1]==live.referee.make_frame(board,after,turn['move'])
    assert len(g.frames)==len(g.trace)+1
    if not ended['failedSide']:assert live.referee.outcome(board,reps)==(outcome,ended['reason'])
    row=dict(arm=arm,side=SIDES[side],seed=seed,opening=opening,points=pts,outcome=ended,
             switches=switches,statusCounts=counts,replay=native.digest(dest/'game.json.gz'))
    native.write(dest/'receipt.json',row)
    if ended['failedSide']:raise RuntimeError(f'forfeit at {dest.name}')
    return row


def run():
    p=json.loads(PLAN.read_bytes());parent=json.loads(model.PLAN.read_bytes())
    assert all(native.digest(ROOT/k)==v for k,v in p['pins'].items())
    gate=model.OUT/'result.json'
    result=json.loads(gate.read_bytes())
    OUT.mkdir(exist_ok=False)
    try:
        if not result['qualifies']:
            native.write(OUT/'decision.json',dict(played=0,reason='response diagnostic failed',parent=native.digest(gate)))
            return
        saved=model.OUT/'table.json'
        assert native.digest(saved)==result['table']
        table=json.loads(saved.read_bytes())['private']
        build(table)
        env=native.scorer_env(ROOT,sys.executable)|dict(FOW_PRIOR_MODEL=str(ROOT/p['model']),FOGITOS_KING_OFFER='0',
                                                     OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
        os.environ.update(env)
        parity={s:native.check_native(s,[(ROOT/p['brain'],ROOT/p['engine'],env),(OUT/'brain',ROOT/p['engine'],env)])
                for s in SIDES}
        checks=contracts(parent['train'],table)
        binary=native.digest(OUT/'brain')
        native.write(OUT/'frozen.json',dict(brain=binary,table=result['table'],plan=native.digest(PLAN),
                                           modelResult=native.digest(gate),parity=parity,contracts=checks))
        os.environ['FOGITOS_KING_OFFER']='1'
        blocks=[]
        with ThreadPoolExecutor(max_workers=2) as pool:
            for b,seed in enumerate(p['seeds']):
                tasks=[(s,a) for s in (0,1) for a in ('ordinary','specialist')]
                random.Random(p['orderSeed']+seed).shuffle(tasks)
                futures=[pool.submit(game,p,b,s,a) for s,a in tasks]
                try:blocks.append([f.result() for f in futures])
                except BaseException:
                    for f in futures:f.cancel()
                    raise
        arms={}
        for arm in ('specialist','ordinary'):
            rows=[r for group in blocks for r in group if r['arm']==arm]
            pts=[r['points'] for r in rows]
            arms[arm]=dict(points=sum(pts),wdl=[pts.count(v) for v in (1,.5,0)],
                byColor={s:sum(r['points'] for r in rows if r['side']==s) for s in SIDES},
                changedGames=sum(bool(r['switches']) for r in rows))
        diffs=[sum(r['points']*(1 if r['arm']=='specialist' else -1) for r in block)/2 for block in blocks]
        rng=random.Random(p['bootstrap'])
        boot=sorted(mean(rng.choices(diffs[::2],k=6)+rng.choices(diffs[1::2],k=6)) for _ in range(10000))
        a=arms['specialist']
        assert native.digest(OUT/'brain')==binary
        native.write(OUT/'result.json',dict(arms=arms,pairedGain=mean(diffs),paired95=[boot[249],boot[9749]],
            forfeits=0,errors=0,qualifies=a['points']>=15 and a['changedGames']>=4 and boot[249]>0))
    except BaseException as exc:
        native.write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:register()
    elif sys.argv[1:]==['wait']:
        while not (model.OUT/'result.json').exists():
            if (model.OUT/'failure.json').exists():raise SystemExit('response study failed before grading')
            time.sleep(15)
        with native.compute_slot(PLAN.stem):run()
    else:raise SystemExit('use register or wait')
