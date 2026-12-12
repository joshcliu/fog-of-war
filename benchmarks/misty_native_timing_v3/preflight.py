"""Fixed-work identity and native timer reset/disable checks, on Sketch5 only."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_deadline_trace.trace import fixtures


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();plan=json.loads(a.plan.read_text());new=json.loads(a.manifest.read_text())
    frozen=json.loads((ROOT/plan['baselineManifest']).read_text());a.output.mkdir(parents=True,exist_ok=False)
    fixtures(a.output/'python-counter-checks.json')
    import fow_rust
    fow_rust.native_timing_drain()
    fow_rust.native_timing_fixture()
    assert fow_rust.native_timing_drain()==([],[],0), 'native timers must default off'
    fow_rust.native_timing_enable(True)
    fow_rust.native_timing_fixture()
    rows,events,dropped=fow_rust.native_timing_drain()
    by_name={r[0]:r for r in rows}
    assert by_name['fixture'][1]==1 and by_name['fixture'][3]>=18_000_000
    for n in ('allocator.alloc','allocator.realloc','allocator.dealloc'):
        assert by_name[n][1]>=1
    assert len(events)==1 and dropped==0
    assert fow_rust.native_timing_drain()==([],[],0), 'drain did not reset counters'
    fow_rust.native_timing_enable(False);fow_rust.native_timing_fixture()
    assert fow_rust.native_timing_drain()==([],[],0)
    (a.output/'native-counter-checks.json').write_text(json.dumps(dict(passed=True,rows=rows,events=events))+'\n')
    parity=[]
    for seed in range(plan['diagnosticSeed'],plan['diagnosticSeed']+2):
        values=[]
        for label,m,probe,extra in [
            ('frozen',frozen,'misty_coalesced_kluss',[]),
            ('new-disabled',new,'misty_native_timing_v3',[]),
            ('new-enabled',new,'misty_native_timing_v3',['--instrumented'])]:
            cmd=[m['python'],str(ROOT/f'benchmarks/{probe}/fixed_probe.py'),
                 '--case',str(ROOT/plan['parityCase']),'--seed',str(seed),'--stockfish',m['stockfish'],'--coalesced-kluss',*extra]
            result=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
            (a.output/f'{seed}-{label}.stdout').write_text(result.stdout)
            (a.output/f'{seed}-{label}.stderr').write_text(result.stderr)
            assert result.returncode==0,result.stderr[-3000:]
            values.append(json.loads(result.stdout.strip().splitlines()[-1]))
        assert values[0]==values[1]==values[2], 'native timing changed fixed-work result'
        assert values[0]['roots']==32 and values[0]['iterations']==8
        parity.append(dict(seed=seed,matched=True,roots=32,iterations=8))
    (a.output/'gate.json').write_text(json.dumps(dict(passed=True,parity=parity,strengthEvidence=False),indent=2)+'\n')

if __name__=='__main__':main()
