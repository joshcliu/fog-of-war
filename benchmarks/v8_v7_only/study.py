"""Allocate non-overlapping lanes to four studies against the submitted v7 bot."""
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_parallel_qualification import study as joint
from benchmarks.v8_v7_only import candidate, clocks, defender, policies

PANELS = {'candidate': candidate, 'clocks': clocks, 'policies': policies, 'defender': defender}
start_panel = joint.child
hardware = joint.field.bank.shared.hardware


def size_allocation(allocation):
    lanes = allocation['lanes']
    idle = allocation['placementSample']['idleByCpu']
    if not idle or any(not 0 <= v <= 1 for v in idle.values()):
        raise ValueError('Invalid CPU availability sample')
    # The hardware allocator has already paired each lane's cores and enforced RAM limits.
    idle_lanes = sum(idle.values()) / 4
    count = min(len(lanes), max(len(PANELS), int(idle_lanes)))
    if count < len(PANELS):
        raise RuntimeError('Insufficient capacity for the four independent studies')
    return dict(allocation, lanes=lanes[:count], idleLaneEquivalents=idle_lanes,
                memoryAndTopologyLimit=len(lanes))


def require_v7(roster):
    if not roster or any(spec['opponent'] != 'v7' for spec in roster):
        raise ValueError('All fixtures must face the frozen submitted v7')


def child(arm, plan_path, allocation, global_slot):
    execute = joint.field.jobs.execute
    def play(plan, path, stage, roster, lanes):
        require_v7(roster)
        return execute(plan, path, stage, roster, lanes)
    with patch.dict(joint.PANELS, PANELS, clear=True), patch.object(joint.field.jobs, 'execute', play):
        start_panel(arm, plan_path, allocation, global_slot)


def run(path):
    parent = joint.field.read(path)
    if set(parent['studies']) != set(PANELS):
        raise ValueError('Unexpected study panel')
    for filename in parent['studies'].values():
        plan = joint.field.read(ROOT / filename)
        if plan['release'] != parent['release'] or plan.get('opponents') != ['v7']:
            raise ValueError('Unexpected opponent archive or opponent')
        for phase in plan.get('panels', {}).values():
            if phase['opponents'] != ['v7']:
                raise ValueError('Invalid opponent in registered stage')
    def allocate(resources, count):
        return size_allocation(hardware(resources, count))
    with patch.dict(joint.PANELS, PANELS, clear=True), patch.object(joint, 'child', child), patch.object(
            joint.field.bank.shared, 'hardware', allocate):
        joint.run(path)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
