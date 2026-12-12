"""Read final native strategies without modifying the tested controllers."""
import argparse
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(p):return json.loads(Path(p).read_text())


def probe(plan,mode,iterations,out):
    import fow_bounded as runtime
    from fow_chess.cfr import gt_cfr
    from benchmarks.misty_repetition import prefill_checks
    captured=[];roots=[];original_wrap=runtime.wrap_eq;original_checkpoint=runtime.checkpoint
    def wrap(eng):
        result=original_wrap(eng)
        raw=result.engine if isinstance(result,runtime.EqProxy) else result
        if not captured or captured[-1] is not raw:captured.append(raw)
        return result
    def checkpoint(solution):
        original_checkpoint(solution)
        roots[:]=solution.root_ids
    config=dict(plan,iterations=iterations)
    with patch.object(runtime,'wrap_eq',wrap),patch.object(runtime,'checkpoint',checkpoint):
        result=prefill_checks.probe(config,3,mode,out)
    assert runtime.CURRENT is None and len(captured)==len(roots)==1
    eng=captured[0];root=roots[0]
    keys,children=eng.node_children(root)
    def uci(key):
        # The root probe has saved the engine's exact key encoding in gt_cfr.
        import chess
        for action in result['fingerprint']['values']:
            if gt_cfr._mk(chess.Move.from_uci(action))==key:return action
        return None
    target=next(c for k,c in zip(keys,children,strict=True) if uci(k)=='d6d4')
    reply_keys,replies=eng.node_children(target)
    iset=eng.node_infoset(target)
    sigma=eng.current_strategy(iset,reply_keys) if reply_keys else []
    reply_values=dict(eng.root_child_values([target],True)[0])
    trace=dict(rootPolicy=result['fingerprint']['policy'].get('d6d4',0),
        historicalMean=result['fingerprint']['values']['d6d4'],
        currentProfileValue=eng.root_node_values([target],True)[0],
        targetExpanded=bool(replies),targetInfoset=iset,
        replies=[dict(node=c,key=k,fen=eng.node_fen(c),probability=p,
            terminal=eng.node_is_terminal(c),leaf=eng.node_leaf_value(c),
            currentValue=reply_values[k],regret=eng.regret_get(iset,k),
            visits=eng.visit_count_get(iset,k))
            for k,c,p in zip(reply_keys,replies,sigma,strict=True)])
    result['valueTrace']=trace
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=['prepare','probe']);p.add_argument('--mode')
    p.add_argument('--iterations',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.stage:
        from benchmarks.misty_repetition.prefill_checks import prepare
        result=prepare(plan,a.output) if a.stage=='prepare' else probe(plan,a.mode,a.iterations,a.output)
        save(a.output/'result.json',result);return
    with locked_job(a.plan) as job:
        base=dict(job.env);python=job.runtime['pythonPath'];results=[]
        def stage(label,kind,mode='on',iterations=64):
            source=plan['parentSource'] if mode=='parent' else plan['source']
            native=plan['parentNative'] if mode=='parent' else plan['native']
            job.env=dict(base,PYTHONPATH=os.pathsep.join(map(str,[ROOT/native,ROOT/source/'src',ROOT,ROOT/'vendor/mit-starter'])))
            output=job.out if kind=='prepare' else job.out/label
            job.run(label,[python,__file__,'--plan',a.plan.resolve(),'--stage',kind,
                '--mode',mode,'--iterations',iterations,'--output',output],plan['childSeconds'])
            return read(output/'result.json')
        stage('prepare','prepare')
        for iterations in plan['iterationCounts']:
            for mode in ['parent','passive','on']:
                r=stage(f'{mode}-{iterations}','probe',mode,iterations)
                assert r['passed'];results.append(dict(mode=mode,iterations=iterations,
                    move=r['fingerprint']['move'],trace=r['valueTrace']))
        save(job.out/'gate.json',dict(passed=True,results=results,
            interpretation='Measurement qualification only; no strength or prefill usefulness gate passed.',
            defaultChanged=False,newGames=0,strengthEvidence=False,
            resultHashes={str(f.relative_to(job.out)):sha(f) for f in job.out.rglob('result.json')}))


if __name__=='__main__':main()
