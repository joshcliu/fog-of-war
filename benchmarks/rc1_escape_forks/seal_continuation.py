"""Freeze the inventory of already played games after the original scheduler exits."""
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_escape_forks import continue_study as continuation
from benchmarks.paper_clock.study import sha


def main(path,status,output):
    p=json.loads(path.read_text());orig=ROOT/p['output']
    job=next(j for j in json.loads(status.read_text())['jobs'] if j['id']==p['id'])
    assert job['processPresent'] is False and job['exitCode'] not in (None,0)
    selection=json.loads((orig/'selection.json').read_text())['cases']
    existing=[];p['remoteHashes']=dict(p['remoteHashes'])
    def pin(file):
        assert file.exists(),file
        p['remoteHashes'][str(file.relative_to(ROOT))]=sha(file)
    pin(orig/'protocol.json');pin(orig/'allocation.json');pin(orig/'selection.json');pin(orig/'completed.jsonl')
    for case in selection:
        for branch in ('risk','escape'):
            d=orig/'pairs'/case['game']/branch
            if not d.exists():continue
            existing.append((case['game'],branch))
            for f in ('replay.json.gz','receipt.json','case.json','worker/command.json','worker/execution.json'):
                pin(d/f)
            for side in ('white','black'):
                trace=d/(side+'.jsonl.gz');pin(trace if trace.exists() else d/(side+'.jsonl'))
            if (d/'score.json').exists():pin(d/'score.json')
            else:
                assert 'assert len(ts)>=minimum and len(prior)>=prefix_n' in (d/'worker/stderr.txt').read_text()
                pin(d/'worker/stderr.txt')
        old=orig/'pairs'/case['game']/'paired.json'
        if old.is_file():pin(old)
    p['hashes'][str(path.relative_to(ROOT))]=sha(path)
    for n in ('benchmarks/rc1_escape_forks/continue_study.py','benchmarks/rc1_escape_forks/seal_continuation.py'):
        p['hashes'][n]=sha(ROOT/n)
    p['originalOutput']=p['output'];p['id']='sketch5-rc1-escape-action-forks-completion-2026-11-19-v1'
    p['output']='results/'+p['id'];p['existingBranches']=len(existing)
    p['design']['executionAmendment']='Original scheduler stopped admission on a postgame verifier that expected a telemetry write by a bot frozen immediately after the referee accepted its move. Retain every saved game, including any losses. For missing final prefix telemetry, require accepted action, complete private trace on all earlier decisions, verified terminal board before that seat next acts, and independent deterministic Linux reconstruction under the original seed, forced own moves and 1200-second prefix bank. Require both branches to have identical complete prefix summaries, including reconstructed rows. Preserve originals; no games with results or incomplete process directories may be restarted. Run only never-started branches under the same seeds and original clock, search, referee and CPU mask for each split pair. Report execution segments. Original conditions and decision rule apply.'
    with output.open('x') as f:json.dump(p,f,indent=2);f.write('\n')
    print('original branches sealed',len(existing),'unplayed',108-len(existing))


if __name__=='__main__':main(*(Path(v).resolve() for v in sys.argv[1:]))
