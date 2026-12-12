"""Run the predeclared two-by-two native search study in affinity-isolated processes."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def stage(p, plan_path):
    from benchmarks.correction_returns.study import execution, hardware, verify
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.sketch5_parallel import save as update
    out = ROOT/p['output']
    with compute_slot(p['id']) as fd:
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',p)
        try:
            pins={**p['hashes'],**p['remoteHashes']}
            verify(pins)
            save(out/'pins.json',pins)
            hw=hardware(p)
            save(out/'hardware.json',hw)
            execution.LANES=hw['lanes']
            def play(index,lane):
                dest=out/f'case-{index:03d}'
                dest.mkdir(exist_ok=False)
                cmd=[ROOT/p['nativePython'],'-B',Path(__file__),'--plan',plan_path,'--index',str(index)]
                stats=execution.run_logged(cmd,dest/'execution',lane,timeout=p['branchWallSeconds'],slot_fd=fd)
                return dict(index=index,ok=stats['returncode']==0)
            progress=[]
            def publish(row):
                progress.append(row)
                with (out/'progress.jsonl').open('a') as f:
                    print(json.dumps(row),file=f)
                update(out/'progress.json',dict(stage='search',finished=len(progress),failed=sum(not x['ok'] for x in progress)))
            pilot=play(0,0)
            publish(pilot)
            assert pilot['ok'] and read(out/'case-000/choice.json').get('anchorExact'), 'inspect failed qualification'
            rest=list(range(1,len(p['inputs'])))
            rows=schedule(rest,hw['lanes'][:len(rest)],play,publish)
            assert len(rows)==len(rest) and all(x['ok'] for x in rows), 'retained failed worker'
            verify(pins)
            seals={str(i):sha(out/f'case-{i:03d}/choice.json') for i in range(len(p['inputs']))}
            save(out/'choices-sealed.json',seals)
            update(out/'progress.json',dict(stage='completed',positions=len(seals),failures=0))
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)))
            raise


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--index',type=int)
    parser.add_argument('--local-anchor',action='store_true')
    args=parser.parse_args()
    p=read(args.plan)
    if args.index is None:
        stage(p,args.plan.resolve())
    else:
        from benchmarks.checkpoint_routing.paired_reply import run_case
        i=args.index
        def run(local):
            case=run_case(p,ROOT/p['inputs'][i],local=local,anchor=i==0)
            dest=(ROOT/'results/local-paired-reply-qualification-2026-11-17-v1' if local else ROOT/p['output']/f'case-{i:03d}')
            save(dest/'choice.json',case)
            print(json.dumps(dict(index=i,worlds=case['worlds'],reason=case['reason'],solves=len(case['cells']),anchor=case.get('anchorExact'))))
        if args.local_anchor:
            with compute_slot('Mac mechanics check for paired reply exploration'):
                run(True)
        else:
            run(False)
