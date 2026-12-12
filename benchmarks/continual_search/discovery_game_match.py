"""One frozen discovery comparison, owned by the parent study lock."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def save(path,value):
    with path.open('x') as f:json.dump(value,f,indent=2);f.write('\n')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--stage',required=True);parser.add_argument('--index',type=int,required=True)
    parser.add_argument('--output',type=Path,required=True);a=parser.parse_args()
    plan=json.loads(a.plan.read_text());spec=plan[a.stage][a.index];out=a.output;out.mkdir(exist_ok=False)
    import referee
    from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
    from benchmarks.continual_search.discovery_game_audit import audit
    from benchmarks.continual_search.startup_admission import limited_bot
    folder=ROOT/plan['build']/'candidate';python=ROOT/plan['python']
    paths=os.pathsep.join(map(str,[folder/'native',folder/'source/src',ROOT,ROOT/'vendor/mit-starter']))
    def architecture(seed,name,directed=False):
        cmd=['env','PYTHONPATH='+paths,'PYTHONDONTWRITEBYTECODE=1',str(python),'-u',
            str(ROOT/'benchmarks/continual_search/wire_discovery.py'),'--seed',str(seed),
            '--stockfish',str(ROOT/plan['stockfish']),'--metrics',str(out/(name+'-metrics.jsonl'))]
        return cmd+(['--directed'] if directed else [])
    candidate=architecture(spec['seed'],'candidate',True)
    opponent=(architecture(spec['seed']+1000000,'opponent') if spec['opponent']=='random' else
        [str(python),'-I','-S','-B',str(ROOT/plan['opponent']['root']/'launch.py'),
         '--seed',str(spec['seed']+1000000),'--metrics',str(out/'opponent-metrics.jsonl')])
    ordered=[candidate,opponent] if spec['white'] else [opponent,candidate]
    names=['Directed world discovery', 'Random world additions' if spec['opponent']=='random' else 'Frozen Fogitos v5']
    if not spec['white']:names.reverse()
    save(out/'commands.json',ordered);save(out/'spec.json',spec)
    isolation=[];start=time.monotonic()
    try:
        bot_type=limited_bot(isolated_bot(referee.Bot,isolation), ROOT/plan['output']/'startup-slots',
            plan['resources']['startupSlots'],out/'startup-admission.jsonl',plan['resources']['startupQueueSeconds'])
        with patch.object(referee,'Bot',bot_type):
            replay=referee.run_match(*ordered,base=plan['baseSeconds'],increment=plan['incrementSeconds'],
                max_plies=plan['maxPlies'],match_id=spec['id'],white_name=names[0],black_name=names[1])
    finally:save(out/'isolation.json',isolation)
    save(out/'replay.json',replay)
    score=(None if replay['result']=='*' else .5 if replay['result']=='1/2-1/2' else
           float(replay['result']==('1-0' if spec['white'] else '0-1')))
    summary=dict(**spec,stage=a.stage,score=score,result=replay['result'],reason=replay['reason'],
        failure=replay.get('failedSide'),plies=len(replay['frames'])-1,seconds=time.monotonic()-start)
    # Preserve the scored outcome before any failed audit.
    save(out/'summary.json',summary)
    metrics={}
    for side in (True,False):
        name='candidate' if side==spec['white'] else 'opponent'
        path=out/(name+'-metrics.jsonl')
        metrics['white' if side else 'black']=[json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []
    try:
        result=audit(replay,metrics,spec,plan)
        frozen=[e for e in isolation if e['operation']=='freeze']
        assert frozen and all(e['sampledRssBytes']<plan['resources']['rssGateGiB']*1024**3 for e in frozen)
        assert all(all('T' in q['state'] or 'Z' in q['state'] for q in e['processes']) for e in frozen)
        result.update(turnIsolation=True,maximumBotRssBytes=max(e['sampledRssBytes'] for e in frozen))
        save(out/'audit.json',result)
    except BaseException as exc:
        save(out/'audit-failure.json',dict(error=repr(exc)));raise
    print(json.dumps(summary),flush=True)


if __name__=='__main__':main()
