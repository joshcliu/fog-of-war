"""Run a paired policy-by-value factorial using the live Fogitos protocol at every move."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.submission_composition.study import read, save, sha, unpack
from benchmarks.guard_monotonic_games import run as parallel


def launch(py, package, mode, seed, metrics):
    args = [str(py),'-I','-S','-B',str(package/'launch.py'),'--metrics',str(metrics),'--seed',str(seed)]
    if mode != 'native':
        args.extend(['--full-menu-mode',mode])
    return args


def play(plan, index):
    import referee
    from benchmarks.misty_validation.contracts import command_for
    from benchmarks.misty_goal_roster.match import closed_audit
    from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
    from benchmarks.continual_search.startup_admission import limited_bot
    from benchmarks.misty_soft_selection.startup_contract import audit_startup
    game = plan['games'][index]
    folder = ROOT/plan['output']/game['id']/'game'
    folder.mkdir(exist_ok=False)
    names = ['candidate','opponent']
    metrics = [folder/(n+'.jsonl') for n in names]
    py = ROOT/plan['python']
    roster = read(ROOT/plan['rosterPlan'])
    packages = ROOT/'.build'/plan['id']
    candidate = launch(py,packages/('original' if game['mode']=='native' else 'candidate'),game['mode'],game['seed'],metrics[0])
    spec = roster['bots']['candidate']
    if game['opponent']=='fogitos':
        opponent_spec = spec
        opponent = launch(py,packages/'original','native',game['seed']+1000000,metrics[1])
    else:
        opponent_spec = roster['bots'][game['opponent']]
        opponent = command_for(ROOT/roster['opponentCheckout'],opponent_spec,read(ROOT/roster['manifest']),
                               game['seed']+1000000,metrics[1])
    commands = [candidate,opponent]
    if game['color']=='black':
        names.reverse()
        commands.reverse()
    save(folder/'commands.json',commands)
    clock = plan['clocks'][game['stage']]
    isolation = []
    bot = limited_bot(isolated_bot(referee.Bot,isolation),ROOT/plan['output']/'startup-slots',
                      plan['resources']['startupSlots'],folder/'startup.jsonl',300)
    start = time.monotonic()
    try:
        with patch.object(referee,'Bot',bot):
            replay = referee.run_match(*commands,base=clock['base'],increment=clock['increment'],
                max_plies=clock['maxPlies'],match_id=game['id'],white_name=names[0],black_name=names[1])
    finally:
        save(folder/'isolation.json',isolation)
    save(folder/'replay.json',replay)
    result = replay['result']
    target = '1-0' if game['color']=='white' else '0-1'
    points = None if result=='*' else .5 if result=='1/2-1/2' else float(result==target)
    summary = dict(**game,result=result,reason=replay['reason'],score=points,plies=len(replay['frames'])-1,
                   failure=replay.get('failedSide'),seconds=time.monotonic()-start)
    save(folder/'summary.json',summary)
    groups = [[json.loads(line) for line in path.read_text().splitlines()] for path in metrics]
    report = closed_audit(replay,groups,summary,[spec,opponent_spec],clock)
    report['startup'] = audit_startup(replay)
    assert not summary['failure'] and replay['reason']!='Move limit reached'
    assert all(r['arenaLogging']['droppedRecords']==0 for r in groups[0])
    work = Counter()
    for r in groups[0]:
        trace = r.get('fullMenuSearch',{})
        if game['mode']!='native':
            assert trace['mode']==game['mode']
        for key in ('orderedNodes','priorityDraws','changedLeaves','evaluatedLeaves'):
            work[key] += trace.get(key,0)
        work['iterations'] += r.get('iterations') or 0
        work['emptyBelief'] += r['currentWorlds']==0
        work['emergency'] += r['source']=='emergency'
    assert bool(work['orderedNodes']) == (game['mode'] in ('ordering','both'))
    assert bool(work['changedLeaves']) == (game['mode'] in ('value','both'))
    frozen = [r for r in isolation if r['operation']=='freeze']
    assert frozen and all(all('T' in p['state'] or 'Z' in p['state'] for p in r['processes']) for r in frozen)
    save(folder/'audit.json',dict(passed=True,work=dict(work),decisions=len(groups[0]),engine=report,
        maxDecisionSeconds=max(r['decisionSeconds'] for r in groups[0]),
        maxRssBytes=max(r['sampledRssBytes'] for r in frozen)))


def scores(games):
    import numpy as np
    population = [g for g in games if g['stage']=='population']
    result = {}
    for defender in ('fogitos','misty-resolve'):
        arms = {}
        for mode in ('native','ordering','value','both'):
            rows = [r for r in population if r['opponent']==defender and r['mode']==mode]
            paired = {}
            for r in rows:
                paired.setdefault(r['seed'],{})[r['color']] = r['score']
            assert len(rows)==24 and len(paired)==12 and all(set(p)=={'white','black'} for p in paired.values())
            arms[mode] = {s:sum(v.values())/2 for s,v in paired.items()}
        seeds = sorted(arms['native'])
        assert all(set(a)==set(seeds) for a in arms.values())
        vals = np.array([arms['both'][s]-arms['value'][s]-arms['ordering'][s]+arms['native'][s] for s in seeds])
        rng = np.random.default_rng(155410037)
        bootstrap = vals[rng.integers(0,len(vals),size=(10000,len(vals)))].mean(1)
        result[defender] = dict(points={k:2*sum(a.values()) for k,a in arms.items()},
            interactionPerGame=float(vals.mean()),paired95=np.quantile(bootstrap,[.025,.975]).tolist())
    return result


def study(plan,path):
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.continual_search.startup_admission import audit as audit_startups
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output']
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',plan)
        roster = read(ROOT/plan['rosterPlan'])
        pins = dict(plan['hashes'],**plan['remoteHashes'])
        for name,digest in roster['frozenOpponentFiles'].items():
            qualified = Path(roster['opponentCheckout'])/name if name.startswith('benchmarks/') else Path(name)
            pins[str(qualified)] = digest
        pins.update({k:v for k,v in read(ROOT/roster['manifest'])['expectedFilesSha256'].items() if k.startswith('.build/')})
        def verify():
            for path,digest in pins.items():
                assert sha(ROOT/path)==digest,path
            return pins
        games,attempts=[],[]
        start = time.monotonic()
        def progress(stage):
            parallel.save(out/'progress.json',dict(status=stage,games=games,attempts=attempts,
                          workers=len(parallel.LANES),seconds=time.monotonic()-start))
        try:
            verify()
            receipt = read(ROOT/plan['buildReceipt'])
            assert receipt['passed'] and receipt['model']==plan['modelSha256']
            packages = ROOT/'.build'/plan['id']
            packages.mkdir(exist_ok=False)
            for key,archive,digest in [('original',plan['parent'],plan['parentSha256']),('candidate',plan['archive'],receipt['archive'])]:
                manifest = unpack(ROOT/archive,packages/key,digest)
                for name,entry in manifest['files'].items():
                    pins[str((packages/key/name).relative_to(ROOT))]=entry['sha256']
            save(out/'inputs-before.json',verify())
            resources = plan['resources']
            hw = hardware(resources,resources['maximumWorkers'])
            save(out/'hardware.json',hw)
            parallel.LANES=hw['lanes']
            os.sched_setaffinity(0,{c for lane in parallel.LANES for c in lane})
            slots=out/'startup-slots'
            slots.mkdir()
            for i in range(resources['startupSlots']):
                (slots/str(i)).touch()
            for phase in ('safety','population'):
                indices=[i for i,g in enumerate(plan['games']) if g['stage']==phase]
                def run(index,lane):
                    g=plan['games'][index]
                    folder=out/g['id']
                    assert time.monotonic()-start < plan['wallSeconds']-plan['maxGameSeconds']
                    execution=parallel.run_logged([ROOT/plan['python'],'-B',Path(__file__).resolve(),'--plan',
                        path.resolve(),'--game',str(index)],folder,lane,timeout=plan['maxGameSeconds'],slot_fd=fd)
                    assert execution['returncode']==0 and read(folder/'game/audit.json')['passed'],g['id']
                    return dict(index=index,ok=True,lane=lane)
                def publish(row):
                    attempts.append(row)
                    g=plan['games'][row.get('index',row.get('spec'))]
                    file=out/g['id']/'game/summary.json'
                    if file.is_file():
                        games.append(read(file))
                    progress(phase)
                progress(phase)
                finished=schedule(indices,parallel.LANES[:len(indices)],run,publish)
                assert len(finished)==len(indices) and all(r['ok'] for r in finished),'Inspect failed game; preserve all results'
            check=audit_startups(sorted(out.glob('*/game/startup.jsonl')),resources['startupSlots'])
            assert check['initializations']==2*len(games)
            save(out/'startup-audit.json',check)
            result=scores(games)
            save(out/'gate.json',dict(results=result,passes=all(x['points']['both']>=15 for x in result.values()),
                                      archive=receipt['archive'],model=receipt['model'],games=len(games)))
            progress('complete')
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)))
            progress('stopped for review')
            raise
        finally:
            save(out/'inputs-after.json',verify())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--game',type=int)
    args=p.parse_args()
    plan=read(args.plan)
    if args.game is None:
        study(plan,args.plan)
    else:
        play(plan,args.game)
