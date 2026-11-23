"""Private-history qualification and paired transfer screens on reconstructed Obscuro."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.obscuro_factorial import study as factorial
from benchmarks.paper_clock import study as shared

HERE = Path(__file__).resolve().parent
FLAGS = {'control': [], 'recovery': ['--suffix-recovery'], 'verify': ['--verify-replies'],
         'both': ['--suffix-recovery', '--verify-replies']}


def read_json(path):
    return json.loads(path.read_text())


def actor(plan, arm, seed, original=False):
    exe = ROOT / plan['original'] if original else ROOT / plan['output'] / 'obscuro'
    return factorial.arguments(plan, '256-on', seed, exe) + FLAGS[arm]


def qualify(plan, out):
    for path, digest in (plan['hashes'] | plan['remoteHashes']).items():
        if shared.sha(ROOT / path) != digest:
            raise ValueError(f'Frozen input mismatch: {path}')
    source = out / 'source/native'
    source.mkdir(parents=True)
    for path in plan['hashes']:
        if path.startswith('native/'):
            shutil.copyfile(ROOT / path, source / Path(path).name)
    for name in ('suffix.hpp', 'verification.hpp', 'contracts.cpp'):
        shutil.copyfile(HERE / name, source / name)
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-i', HERE/'transfer.patch'],
                   cwd=source.parent, check=True)
    for name in ('obscuro', 'tests', 'contracts'):
        subprocess.run(['g++', '-std=c++17', '-O3', '-pthread', source/(name+'.cpp'), '-o', out/name], check=True)
        if name != 'obscuro':
            subprocess.run([out/name], check=True)
    import referee
    parity = []
    for label in ('frozen', 'patched'):
        path = out/(label+'-fixed.jsonl')
        cmd = actor(plan, 'control', plan['diagnosticSeed'], original=label=='frozen')
        cmd += ['--rounds', '12', '--metrics', str(path)]
        reply = [sys.executable, str(ROOT/'vendor/mit-starter/baseline.py'), '--seed', '897']
        game = referee.run_match(cmd, reply, max_plies=10)
        assert not game.get('failedSide') and game['result']!='*'
        parity.append([{k:r[k] for k in ('move','strategy','rootWorlds','positions','carriedWorlds','expansions','iterations')}
                       for r in map(json.loads, path.read_text().splitlines())])
    assert len(parity[0])>=2 and parity[0]==parity[1]
    shared.save(out/'build.json', {'fixedParityDecisions':len(parity[0]), 'contractsPassed':True,
                                  'binary':shared.sha(out/'obscuro'), 'source':{p.name:shared.sha(p) for p in source.iterdir()}})


def historic(plan, case, lane):
    with gzip.open(ROOT/case['replay'],'rt') as file:
        frames=json.load(file)['frames']
    color=case['color']
    seat=int(color=='black')
    include_last=case['type']=='exhaustion'
    lines=[color]
    for ply, frame in enumerate(frames if include_last else frames[:-1]):
        lines.append('observe '+frame[color])
        if ply%2!=seat:
            continue
        lines.append('update '+str(frame['clocks'][seat]))
        if ply+1<len(frames) and (include_last or ply+1<len(frames)-1):
            lines.append('move '+frames[ply+1]['move'])
    arm='recovery' if include_last else 'control'
    if not include_last:
        lines.append('risks')
    cmd=actor(plan,arm,case['seed'])+['--probe','transfer-replay']
    cwd=ROOT/plan['output']/'diagnostics'/case['id']
    receipt=shared.bounded.run_logged(cmd,cwd,lane,timeout=1000,input_text='\n'.join(lines)+'\n')
    rows=list(map(json.loads,(cwd/'stdout.txt').read_text().splitlines()))
    stderr=(cwd/'stderr.txt').read_text()
    if include_last and receipt['returncode']:
        assert 'Native belief: empty after suffix recovery' in stderr,stderr[-600:]
    else:
        assert receipt['returncode']==0,stderr[-600:]
    with gzip.open(ROOT/case['trace'],'rt') as f: old=list(map(json.loads,f))
    updates=[r for r in rows if 'positions' in r]
    assert [r['positions'] for r in updates[:len(old)]]==[r['positions'] for r in old]
    if include_last:
        assert len(updates)==len(old)+(receipt['returncode']==0)
        rescued=not receipt['returncode'] and updates[-1]['successes']>0
        return dict(id=case['id'],type=case['type'],prefix=len(old),rescued=rescued,
                    endpoints=updates[-1]['found'] if rescued else 0,stderr=stderr[-300:])
    risks=rows[-1]
    assert len(updates)==len(old) and updates[-1]['positions']==380 and len(risks)==30
    return dict(id=case['id'],type=case['type'],positions=updates[-1]['positions'],riskCounts=risks,
                separates=risks['g2f2']>min(risks.values()),actualEscape='g2h1')


def audit_frames(replay, limit):
    import referee
    board=referee.FowBoard()
    reps=Counter({referee.position_key(board):1})
    frames=replay['frames']
    assert frames[0]==referee.make_frame(board,[180.,180.])
    for before, after in zip(frames,frames[1:]):
        assert referee.outcome(board,reps) is None
        who=int(not board.turn)
        board.push(board.parse_uci(after['move']))
        reps[referee.position_key(board)]+=1
        assert after==referee.make_frame(board,after['clocks'],after['move'])
        assert after['clocks'][1-who]==before['clocks'][1-who]
        assert 0<after['clocks'][who]<=before['clocks'][who]+2.001
    end=referee.outcome(board,reps)
    if replay.get('failedSide'):
        assert end is None and replay['result']==('0-1' if replay['failedSide']=='white' else '1-0')
    else:
        if end is None:
            assert limit==12 and len(frames)==limit+1
            end=('1/2-1/2','Move limit reached')
        assert end==(replay['result'],replay['reason'])


def game(plan, dest):
    import referee
    spec=read_json(dest/'spec.json')
    side, arm, seed=spec['color'], spec['panel'], spec['seed']
    out=ROOT/plan['output']
    commands={}
    for color in ('white','black'):
        candidate=color==side
        commands[color]=actor(plan,arm if candidate else 'control',seed if candidate else seed+1000000,
                              original=not candidate)+['--metrics',str(dest/(color+'.jsonl'))]
    shared.save(dest/'receipt.json', dict(spec=spec, commands=commands, clock=[180,2]))
    limit=12 if spec['stage']=='safety' else 800
    events=[]
    wrapper=shared.limited_bot(shared.isolated_bot(referee.Bot,events),out/'startup-slots',4,dest/'startup.jsonl')
    with patch.object(referee,'Bot',wrapper):
        replay=referee.run_match(commands['white'],commands['black'],base=180,increment=2,
                    max_plies=limit,match_id=spec['id'],white_name=arm if side=='white' else 'frozen-obscuro',
                    black_name=arm if side=='black' else 'frozen-obscuro')
    for label, data in [('replay',replay),('isolation',events)]:
        with gzip.open(dest/(label+'.json.gz'),'xt',compresslevel=2) as f: json.dump(data,f)
    result=replay['result']
    failed=replay.get('failedSide')
    points=None if result=='*' else .5 if result=='1/2-1/2' else float((result=='1-0')==(side=='white'))
    score=dict(**spec,points=points,result=result,reason=replay['reason'],failedSide=failed,
               plies=len(replay['frames'])-1,ok=False)
    shared.save(dest/'score.json',score)
    assert result!='*' and 'startup' not in replay['reason'].lower(),replay['reason']
    audit_frames(replay,limit)
    for color in ('white','black'):
        f=dest/(color+'.jsonl')
        metrics=list(map(json.loads,f.read_text().splitlines())) if f.exists() else []
        moves=[frame['move'] for frame in replay['frames'][1+int(color=='black')::2]]
        assert [r['move'] for r in metrics[:len(moves)]]==moves
        assert len(metrics)==len(moves) or (failed==color and len(metrics)==len(moves)+1)
        assert all(r['paperV2'] and r['overflowSampleLimit']==262144 for r in metrics)
        factorial.audit_roots('256-on',metrics)
        if color==side:
            assert all(('verificationBoards' in r)==('--verify-replies' in FLAGS[arm]) and
                       ('recoverySuccessTotal' in r)==('--suffix-recovery' in FLAGS[arm]) for r in metrics)
            score.update(recoveries=max((r.get('recoverySuccessTotal',0) for r in metrics),default=0),
                         verificationExpansions=sum(r.get('verificationExpanded',0) for r in metrics),
                         verificationTurns=sum(r.get('verificationExpanded',0)>0 for r in metrics))
        if f.exists(): shared.compress(f)
    score['ok']=True
    shared.save(dest/'score.json',score)


def run(plan_path):
    plan=read_json(plan_path)
    out=ROOT/plan['output']
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path,out/'protocol.json')
    qualify(plan,out)
    alloc=shared.hardware(plan['resources'],plan['resources']['maximumWorkers'])
    shared.bounded.LANES=alloc['lanes']
    shared.save(out/'allocation.json',alloc)
    with ThreadPoolExecutor(max_workers=min(len(alloc['lanes']),4)) as pool:
        cases=[pool.submit(historic,plan,c,i%len(alloc['lanes'])) for i,c in enumerate(plan['cases'])]
        gates=[future.result() for future in cases]
    recovery=any(r.get('rescued') for r in gates)
    verify=any(r.get('separates') for r in gates)
    arms=[a for a in FLAGS if ('--suffix-recovery' not in FLAGS[a] or recovery)
          and ('--verify-replies' not in FLAGS[a] or verify)]
    shared.save(out/'diagnostics.json',dict(cases=gates,eligible=arms))
    print('Private replay gates:',gates,'Eligible:',arms,flush=True)
    if arms==['control']: return
    slots=out/'startup-slots'
    slots.mkdir()
    for i in range(4): (slots/str(i)).touch()
    def one(spec,lane):
        dest=out/spec['stage']/spec['id']
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/'spec.json',spec)
        receipt=shared.bounded.run_logged([sys.executable,'-B',__file__,str(plan_path),'--game',str(dest)],
                                          dest/'worker',lane,timeout=5400)
        score=dest/'score.json'
        row=read_json(score) if score.exists() else dict(**spec,ok=False,points=None)
        if receipt['returncode']: row['ok']=False
        return row
    def publish(row):
        with (out/'completed.jsonl').open('a') as f: print(json.dumps(row),file=f)
        if not row['ok']: print('Audit failure:',row,flush=True)
    for stage in ('safety','match'):
        count=1 if stage=='safety' else plan['pairs']
        first=plan['safetySeed'] if stage=='safety' else plan['firstSeed']
        specs=[]
        for i in range(count):
            seed=first+i
            block=[dict(stage=stage,seed=seed,panel=a,color=c,id=f'{a}-{seed}-{c}')
                   for a in arms for c in ('white','black')]
            random.Random(plan['orderSeed']+i).shuffle(block)
            specs.extend(block)
        print('Starting',stage,len(specs),'games on up to',len(alloc['lanes']),'CPU lanes',flush=True)
        rows=shared.schedule(specs,alloc['lanes'],one,publish)
        assert len(rows)==len(specs) and all(r['ok'] for r in rows)
        if stage=='safety':
            shared.save(out/'safety.json',rows)
            assert not any(r['failedSide'] for r in rows)
        else:
            results={}
            for a in arms:
                group=[r for r in rows if r['panel']==a]
                results[a]=dict(**shared.stats(group),wins=sum(r['points']==1 for r in group),
                    draws=sum(r['points']==.5 for r in group),losses=sum(r['points']==0 for r in group),
                    candidateForfeits=sum(r['failedSide']==r['color'] for r in group),
                    verificationTurns=sum(r['verificationTurns'] for r in group),recoveries=sum(r['recoveries'] for r in group))
            lookup={(r['panel'],r['seed'],r['color']):r['points'] for r in rows}
            contrasts={a:{a:1,'control':-1} for a in arms if a!='control'}
            if 'both' in arms: contrasts['interaction']={'control':1,'both':1,'verify':-1,'recovery':-1}
            effects={}
            for name,terms in contrasts.items():
                diff=[sum(coef*lookup[arm,seed,col]/2 for arm,coef in terms.items() for col in ('white','black'))
                      for seed in range(first,first+count)]
                rng=random.Random(65477)
                samples=sorted(statistics.mean(rng.choices(diff,k=count)) for _ in range(10000))
                effects[name]=dict(pointShareDifference=statistics.mean(diff),paired95=[samples[249],samples[9749]])
            shared.save(out/'summary.json',dict(arms=results,matchedEffects=effects))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('plan',type=Path)
    parser.add_argument('--game',type=Path)
    args=parser.parse_args()
    if args.game: game(read_json(args.plan),args.game)
    else: run(args.plan.resolve())
