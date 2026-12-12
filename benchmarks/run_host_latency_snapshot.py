"""Bounded read-only NUMA/VM snapshot; no games, settings changes or other-user PIDs."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,save,sha

FILES=['/proc/meminfo','/proc/vmstat','/proc/pressure/memory','/proc/pressure/cpu',
       '/proc/pressure/io','/sys/kernel/mm/transparent_hugepage/enabled',
       '/sys/kernel/mm/transparent_hugepage/defrag']

def snapshot():
    paths=FILES+[str(p) for p in Path('/sys/devices/system/node').glob('node[0-9]*/*')
                 if p.name in ('meminfo','numastat','distance')]
    result={}
    for path in paths:
        try:result[path]=Path(path).read_text()
        except OSError as e:result[path]=type(e).__name__
    return dict(at=datetime.now(timezone.utc).isoformat(),affinity=sorted(os.sched_getaffinity(0)),
                load=os.getloadavg(),files=result)

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    with compute_slot(plan['id']):
        verify_files(plan);save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
        save(out/'provenance.json',dict(protocolSha256=sha(a.plan)))
        save(out/'before.json',snapshot());time.sleep(plan['intervalSeconds']);save(out/'after.json',snapshot())
        verify_files(plan)
        save(out/'progress.json',dict(status='complete; read-only host evidence',strengthEvidence=False,
             limitation='Global and per-NUMA-node counters include other workloads; a current snapshot cannot retrospectively assign a bot stall to memory pressure.'))

if __name__=='__main__':main()
