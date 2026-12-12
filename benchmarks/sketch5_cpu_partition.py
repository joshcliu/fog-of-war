"""Place a Fogitos study and its four-thread match lanes inside one NUMA node."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def partition(inventory, resources, count, cpus, allocate):
    node_topology = {k: v for k, v in inventory['topology'].items() if int(k) in cpus}
    if set(map(int, node_topology)) != cpus or any(not set(v['siblings']) <= cpus for v in node_topology.values()):
        raise RuntimeError('CPU pool cuts across an SMT sibling group or contains an unavailable CPU')
    lanes = allocate(node_topology, inventory['memAvailableBytes'], count, resources)
    return dict(inventory, topology=node_topology, lanes=lanes, permittedCPUs=sorted(cpus))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('resource_plan', type=Path)
    parser.add_argument('study_runner', type=Path)
    parser.add_argument('study_plan', type=Path)
    args = parser.parse_args()
    config = json.loads(args.resource_plan.read_bytes())
    study = json.loads(args.study_plan.read_bytes())
    if os.uname().nodename != 'sketch5.csail.mit.edu' or args.study_runner.resolve() != (ROOT / study['runner']).resolve():
        raise RuntimeError('Wrong host or study runner')
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != config['hashes'][config['wrapper']]:
        raise RuntimeError('CPU partition launcher hash mismatch')
    cpu_root = Path('/sys/devices/system/cpu')
    cpus = {int(p.name[3:]) for p in cpu_root.glob('cpu[0-9]*') if (p / config['numaNode']).is_dir()}
    if cpus != set(config['permittedCPUs']):
        raise RuntimeError('NUMA topology differs from registered CPU pool')
    os.sched_setaffinity(0, cpus)
    if os.sched_getaffinity(0) != cpus:
        raise RuntimeError('Kernel did not assign the full registered CPU pool')
    from benchmarks.misty_issue_combination import parallel_remainder as scheduler
    original = scheduler.hardware

    def hardware(resources, count):
        return partition(original(resources, count), resources, count, cpus, scheduler.allocate)

    with patch.object(scheduler, 'hardware', hardware):
        sys.argv = [str(args.study_runner), str(args.study_plan)]
        runpy.run_path(str(args.study_runner), run_name='__main__')


if __name__ == '__main__':
    main()
