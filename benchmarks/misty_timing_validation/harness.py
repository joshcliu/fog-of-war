"""Replay-only regression checks for timing-aware multi-opponent validation."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save
from benchmarks.misty_validation.harness import contracts,rejected
from benchmarks.misty_timing_validation.audit import audit_game,timing_profile


def fixture(plan,item):
    folder=ROOT/item['folder'];game=json.loads((folder/'summary.json').read_text())['games'][0]
    assert not game['failure'] and json.loads((folder/'audit.json').read_text())['passed']
    replay=json.loads((folder/game['replay']).read_text());source=json.loads((ROOT/item['sourceProtocol']).read_text())
    sides=[game['color'],'white' if game['color']=='black' else 'black']
    specs=dict(zip(sides,[source['bots'][n] for n in item['botNames']]))
    paths=[folder/f"{game['seed']}-{game['color']}{suffix}" for suffix in ('-metrics.jsonl','-opponent-metrics.jsonl')]
    rows={s:[json.loads(line) for line in p.read_text().splitlines()] for s,p in zip(sides,paths)}
    clock=source[item['stage']];report=audit_game(replay,rows,specs,clock)
    rejected_count=0
    for mutation in ('private','other-clock','missing','elapsed','input-clock','budget','endpoint','memory'):
        br,bm=deepcopy(replay),deepcopy(rows)
        bounded=next(s for s in sides if specs[s]['kind']=='bounded-misty')
        if mutation=='private':
            e=next(e for e in br['protocol']['events'] if e['direction']=='input' and len(e['text'])==64)
            e['text']=('?' if e['text'][0]!='?' else '-')+e['text'][1:]
        elif mutation=='other-clock':br['frames'][1]['clocks'][1]+=1
        elif mutation=='missing':bm[sides[1]].pop()
        elif mutation=='elapsed':bm[sides[0]][0]['decisionSeconds']+=1000
        elif mutation=='input-clock':bm[bounded][0]['inputClockSeconds']+=1
        elif mutation=='budget':bm[bounded][0]['budgetSeconds']+=.123
        elif mutation=='endpoint':bm[bounded][0]['endpoint']=-1
        else:bm[bounded][0]['virtualBytes']=0
        rejected(lambda:audit_game(br,bm,specs,clock));rejected_count+=1
    timed=next((s for s in sides if timing_profile(specs[s]) is not None),None)
    if timed:
        for field in ('name','targetBudgetSeconds','originalBudgetSeconds'):
            bad=deepcopy(rows);bad[timed][0]['timingProfile'][field]='bad' if field=='name' else -1.
            rejected(lambda:audit_game(replay,bad,specs,clock));rejected_count+=1
        for mutation in ('missing-profile','other-profile','duplicate-profile','wrong-adapter'):
            bad=deepcopy(specs)
            if mutation=='missing-profile':bad[timed]['flags']=bad[timed]['flags'][:-2]
            elif mutation=='other-profile':bad[timed]['flags'][-1]='aggressive' if bad[timed]['flags'][-1]!='aggressive' else 'moderate'
            elif mutation=='duplicate-profile':bad[timed]['flags']+=['--timing-profile','moderate']
            else:bad[timed]['adapter']='benchmarks/misty_idle_budget/adapter.py'
            rejected(lambda:audit_game(replay,rows,bad,clock));rejected_count+=1
    else:
        side=next(s for s in sides if specs[s]['kind']=='bounded-misty');bad=deepcopy(rows)
        bad[side][0]['timingProfile']={'name':'aggressive'}
        rejected(lambda:audit_game(replay,bad,specs,clock));rejected_count+=1
    return dict(passed=True,id=item['id'],decisions=sum(map(len,rows.values())),corruptionsRejected=rejected_count,
                audit=report,newGames=0,strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--case')
    a=p.parse_args();plan=json.loads(a.plan.read_text());out=ROOT/plan['output']
    if a.case:
        result=contracts(plan) if a.case=='contracts' else fixture(plan,next(x for x in plan['fixtures'] if x['id']==a.case))
        save(out/a.case/'result.json',result);return
    with locked_job(a.plan) as job:
        records=[]
        for name in ('contracts',*[x['id'] for x in plan['fixtures']]):
            folder=job.run(name,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--case',name],90)
            records.append(json.loads((folder/'result.json').read_text()))
        save(out/'gate.json',dict(passed=all(r['passed'] for r in records),processes=len(records),
            decisions=sum(r.get('decisions',0) for r in records),corruptionsRejected=sum(r.get('corruptionsRejected',0) for r in records),
            opponents=5,timingProfiles=3,newGames=0,strengthEvidence=False,dispatchAuthorized=False))


if __name__=='__main__':main()
