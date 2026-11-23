"""Run independent search-clock comparisons and the strict native paper reference."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]

from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import limited_bot
from benchmarks.guard_monotonic_games import run as bounded
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
from benchmarks.paper_clock.package import prepare
from benchmarks.submission_composition.study import unpack


def save(path, data):
    temporary = path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(data, sort_keys=True)+'\n')
    temporary.replace(path)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def panels(plan, stage):
    for label, settings in plan['panels'].items():
        pairs = settings['pairs'] if stage == 'match' else 1
        start = settings['firstSeed'] if stage == 'match' else settings['safetySeed']
        for i in range(pairs):
            for color in ('white','black'):
                yield dict(panel=label, stage=stage, seed=start+i, color=color, id=f'{label}-{start+i}-{color}')


def command(label, p, seed, metrics):
    if label == 'paper':
        return [str(ROOT/p['paperOutput']/'obscuro'), '--mode','reference','--paper-v2',
                '--engine',str(ROOT/p['stockfish']), '--worlds','256','--capacity','4000000',
                '--seconds','1','--seed',str(seed),'--metrics',str(metrics),
                *(['--overflow-sample',str(p['overflowSample'])] if p.get('overflowSample') else [])]
    release = label == 'v5'
    package = ROOT/p['output']/'packages'/('v5' if release else 'clock')
    argv = [str(ROOT/p['python']),'-I','-S','-B',str(package/'launch.py'),'--seed',str(seed),'--metrics',str(metrics)]
    return argv if release else ['/usr/bin/env',f'FOGITOS_STUDY_LOOP_SECONDS={int(label)}',*argv]


def compress(path):
    gz = path.with_suffix(path.suffix+'.gz')
    with path.open('rb') as src, gzip.open(gz,'xb',compresslevel=2) as target:
        shutil.copyfileobj(src,target)
    path.unlink()


def play(p, spec, out):
    import referee
    setting = p['panels'][spec['panel']]
    names = [setting['candidate'],setting['opponent']]
    colors = ['white','black'] if spec['color']=='white' else ['black','white']
    by_color = {color: command(name,p,spec['seed']+i*1000000,out/(color+'.jsonl'))
                for i,(color,name) in enumerate(zip(colors,names))}
    base, inc = setting['clock']
    max_plies = 12 if spec['stage']=='safety' else 800
    save(out/'receipt.json', dict(spec=spec, colors=colors, commands=by_color, base=base, increment=inc))
    events = []
    bot = limited_bot(isolated_bot(referee.Bot,events),ROOT/p['output']/'startup-slots',4,out/'startup.jsonl')
    with patch.object(referee,'Bot',bot):
        replay = referee.run_match(by_color['white'],by_color['black'],base=base,increment=inc,
            white_name=names[colors.index('white')],black_name=names[colors.index('black')],
            max_plies=max_plies,match_id=spec['id'])
    with gzip.open(out/'replay.json.gz','xt',compresslevel=2) as f:
        json.dump(replay,f)
    with gzip.open(out/'isolation.json.gz','xt',compresslevel=2) as f:
        json.dump(events,f)
    result = replay['result']; failed = replay.get('failedSide')
    row = dict(**spec, result=result, failedSide=failed, reason=replay['reason'],
               points=None if result=='*' else .5 if result=='1/2-1/2' else float((result=='1-0')==(spec['color']=='white')),
               plies=len(replay['frames'])-1,ok=False)
    save(out/'score.json',row)
    if result=='*' or ('startup' in replay['reason'].lower() and not (p.get('overflowSample') and failed)):
        row['points']=None
        save(out/'score.json',row)
        raise RuntimeError(replay['reason'])
    frames=replay['frames']
    if not failed:
        replay_truth(replay,dict(maxPlies=max_plies,base=base))
    if spec['stage']=='match' and replay['reason']=='Move limit reached':
        raise ValueError('Administrative game length reached')
    for i,frame in enumerate(frames[1:]):
        active=i%2; before=frames[i]['clocks']; after=frame['clocks']
        assert after[1-active]==before[1-active] and 0 < after[active] <= before[active]+inc+.001
    row['actors'] = {}
    for color,name in zip(colors,names):
        path = out/(color+'.jsonl')
        rows = [json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []
        moves = [f['move'] for f in frames[1+(color=='black')::2]]
        assert [r['move'] for r in rows[:len(moves)]]==moves
        assert len(rows)==len(moves) or (failed and len(rows)==len(moves)+1)
        stats = dict(decisions=len(rows),emergencies=sum(r.get('source')=='emergency' for r in rows))
        if name=='paper':
            assert all(r['paperV2'] and r['rootWorlds']>=min(256,r['positions']) and
                       all(0<=r[f'worker{j}Own']-r[f'worker{j}Opponent']<=1 for j in (0,1)) for r in rows)
            stats.update(carried=sum(r['carriedWorlds']>0 for r in rows),maxBelief=max((r['positions'] for r in rows),default=0))
            if p.get('overflowSample'):
                counts=[r['overflowUpdates'] for r in rows]
                assert counts==sorted(counts) and all(r['overflowSampleLimit']==p['overflowSample'] and
                    0<r['positions']<=4000000 and r['approximateBelief']==(r['overflowUpdates']>0) for r in rows)
                stats.update(overflowUpdates=max(counts,default=0),approximateDecisions=sum(n>0 for n in counts))
        elif name!='v5':
            clocks=[r['searchClock'] for r in rows if r.get('searchClock') is not None]
            assert all(c['seconds']==int(name) for c in clocks)
            stats.update(entered=len(clocks),iterations=sum(c['iterations'] for c in clocks),expansions=sum(c['expansions'] for c in clocks),
                         loopSeconds=sum(c.get('elapsed',0.) for c in clocks))
        if path.exists(): compress(path)
        row['actors'][name]=stats
    row['ok']=True
    save(out/'score.json',row)


def stats(rows):
    completed=[r for r in rows if r.get('points') is not None]
    pairs={}
    for row in completed:
        pairs.setdefault(row['seed'],[]).append(row['points'])
    both=[sum(x)/2 for x in pairs.values() if len(x)==2]
    result=dict(closed=len(completed),points=sum(r['points'] for r in completed),
                forfeits=sum(bool(r['failedSide']) for r in completed), errors=sum(not r['ok'] for r in rows))
    if len(both)>=2:
        rng=random.Random(1701)
        # Resample color-swapped seed pairs, with their joint score intact.
        grouped=[both.count(s)/len(both) for s in (0,.25,.5,.75,1)]
        means=sorted(statistics.mean(rng.choices((0,.25,.5,.75,1),grouped,k=len(both))) for _ in range(2000))
        result['paired95']=[means[49],means[1949]]
    return result


def main(plan_path):
    p=json.loads(plan_path.read_text()); base=ROOT/p['output']; paper=ROOT/p['paperOutput']
    base.mkdir(exist_ok=False); paper.mkdir(exist_ok=False)
    for name,digest in {**p['hashes'],**p['remoteHashes']}.items():
        if sha(ROOT/name)!=digest: raise ValueError('Hash mismatch: '+name)
    shutil.copyfile(plan_path, base/'protocol.json')
    slots=base/'startup-slots'; slots.mkdir()
    for slot in range(4): (slots/str(slot)).touch(exist_ok=False)
    packages=base/'packages'; packages.mkdir()
    unpack(ROOT/p['release'],packages/'v5',p['remoteHashes'][p['release']])
    changes=prepare(ROOT/p['clockArchive'],p['remoteHashes'][p['clockArchive']],packages/'clock')
    save(base/'build.json',dict(changes=changes,manifest=sha(packages/'clock/package-manifest.json')))
    compiler=subprocess.check_output(['g++','--version'],text=True).splitlines()[0]
    for file,name in [('tests.cpp','native-tests'),('obscuro.cpp','obscuro')]:
        subprocess.run(['g++','-std=c++17','-O3','-pthread','native/'+file,'-o',paper/name],check=True)
    test=subprocess.check_output([paper/'native-tests'],text=True)
    save(paper/'build.json',dict(compiler=compiler,tests=test,binary=sha(paper/'obscuro'),stockfish=sha(ROOT/p['stockfish'])))
    if p.get('overflowSample'):
        from benchmarks.paper_clock.overflow_replay import check_capacity_replays
        check_capacity_replays(ROOT,p,paper/'obscuro',paper,save)
    allocation=hardware(p['resources'],p['resources']['maximumWorkers'])
    bounded.LANES=allocation['lanes']; save(base/'allocation.json',allocation)
    def run(spec,lane):
        output=paper if spec['panel']=='paper-v5' else base
        dest=output/spec['stage']/spec['id']; dest.mkdir(parents=True,exist_ok=False)
        save(dest/'spec.json',spec)
        rc=bounded.run_logged([sys.executable,'-B',str(Path(__file__).resolve()),str(plan_path),'--game',str(dest)],
                              dest/'worker',lane,timeout=5400)
        found=dest/'score.json'
        row=json.loads(found.read_text()) if found.is_file() else dict(**spec,points=None,ok=False)
        if rc['returncode']: row['ok']=False
        return row
    def publish(row):
        with (base/'completed.jsonl').open('a') as f: f.write(json.dumps(row)+'\n')
        if row.get('panel')=='paper-v5':
            with (paper/'completed.jsonl').open('a') as f: f.write(json.dumps(row)+'\n')
        if not row['ok']: print('Failed audit:',row,flush=True)
    safety=schedule(list(panels(p,'safety')),bounded.LANES,run,publish)
    eligible=[label for label in p['panels'] if len([r for r in safety if r.get('panel')==label and r['ok'] and not r['failedSide']])==2]
    for label in list(eligible):
        for actor in (p['panels'][label]['candidate'],p['panels'][label]['opponent']):
            if actor in ('1','2','4') and not any(r['actors'][actor]['entered'] for r in safety if r.get('panel')==label):
                eligible.remove(label); break
    save(base/'safety.json',dict(eligible=eligible,rows=safety))
    print('Qualified arms:',eligible,flush=True)
    games=[s for s in panels(p,'match') if s['panel'] in eligible]
    # Complete the two tournament-clock comparisons first, independent of the ladder result.
    blocks=[[s for s in games if s['panel']==label] for label in ('paper-v5','clock-v5')]
    ladder=[s for s in games if s['panel'] in ('2v1','4v2')]
    random.Random(38137).shuffle(ladder)
    for block in [sum(blocks,[]),ladder]:
        if not block: continue
        rows=schedule(block,bounded.LANES,run,publish)
        for label in sorted({s['panel'] for s in block}):
            specific=[r for r in rows if r.get('panel')==label]
            summary=dict(**stats(specific),scheduled=sum(s['panel']==label for s in block))
            save((paper if label=='paper-v5' else base)/(label+'.json'),summary)
            print(label,summary,flush=True)
        if any(not r['ok'] for r in rows): raise RuntimeError('Game audit failed, no rerolls')
    if len(eligible)!=len(p['panels']): raise RuntimeError('One or more arms failed safety')


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('plan',type=Path); parser.add_argument('--game',type=Path)
    args=parser.parse_args()
    if args.game:
        play(json.loads(args.plan.read_text()),json.loads((args.game/'spec.json').read_text()),args.game)
    else:
        main(args.plan.resolve())
