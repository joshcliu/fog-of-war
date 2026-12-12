"""Exercise the new corpus reader on qualified, consumed private transcripts."""
import argparse
import json
from pathlib import Path
import shutil
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.action_value.audit_evidence_v2 import read,text,sha,replay,configure,audit_rpc
from benchmarks.action_value.storage import compact
from benchmarks.private_checkpoint.study import save

def contracts(output):
    output=Path(output).resolve();output.mkdir(exist_ok=False)
    plan=read(ROOT/'benchmarks/plans/sketch5-action-value-capacity-2026-11-12-v2.json')
    configure(plan);out=ROOT/plan['output'];terminal=read(out/'terminal.json')
    assert not terminal['failed'] and terminal['provenancePassed']
    decisions=0;capacity_stops=0;clones=0;cases=0
    for spec in plan['tasks']:
        if spec['arm']!='capacity':continue
        folder=out/spec['label'];partial=read(folder/'partial.json');result=read(folder/'result.json')
        _,legal=replay(partial['frames']);cases+=1
        for k,side in enumerate(('white','black')):
            played=audit_rpc(folder/side,partial['frames'],legal,side)
            decisions+=len(played);capacity_stops+=sum(v['work']['stop']=='tree_capacity' for _,v in played)
            if result['eligible']:
                p=read(folder/'parent.json')
                copied=audit_rpc(folder/('copy-'+side),partial['frames'],legal,side,p['checkpoints'][k])
                originals=dict(played)
                for ply,reply in copied:
                    for key in ('move','fixed','state','uci','work'):assert originals[ply][key]==reply[key]
                    clones+=1
    assert cases==9 and capacity_stops==1 and clones>=2
    dev=out/'development-capacity';partial=read(dev/'partial.json');_,legal=replay(partial['frames'])
    positive=output/'compressed';shutil.copytree(dev/'black',positive)
    receipt=compact(positive)
    assert receipt['files']>0 and audit_rpc(positive,partial['frames'],legal,'black')
    rejected=[]
    for label in ('changed-work-count','deadline-disguised-as-capacity'):
        folder=output/label;shutil.copytree(dev/'black',folder)
        records=[json.loads(s) for s in text(folder/'private-rpc.jsonl').splitlines()]
        matches=[r['value'] for r in records if r['direction']=='output' and r['value'].get('work',{}).get('stop')=='tree_capacity']
        assert len(matches)==1;v=matches[0]
        if label=='changed-work-count':v['work']['completedIterations']-=1
        else:
            v['work']['interruptions'][0]['message']='whole-turn search deadline'
            details=[json.loads(s) for s in text(folder/'decision-details.jsonl').splitlines()]
            d=next(d for d in details if d['row']['ply']==v['row']['ply'])
            d['interruptions'][0]['message']='whole-turn search deadline'
            (folder/'decision-details.jsonl').write_text(''.join(json.dumps(d)+'\n' for d in details))
        (folder/'private-rpc.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in records))
        try:audit_rpc(folder,partial['frames'],legal,'black')
        except AssertionError:rejected.append(label)
        else:raise AssertionError('Corrupted work receipt admitted: '+label)
    return dict(passed=True,consumedDevelopmentOnly=True,privateContexts=cases,originalDecisions=decisions,
        restoredDecisions=clones,capacityStops=capacity_stops,compressionReadback=True,
        negativeControls=rejected,actorExecuted=False,trainingAdmission=False,
        sourceHashes={n:sha(ROOT/n) for n in ('benchmarks/action_value/audit_evidence_v2.py',
            'benchmarks/action_value/capacity_audit_contracts.py')})

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=contracts(a.output);save(a.output/'result.json',result);print(json.dumps(result,indent=2))
