"""Seal the three root schedules and their common opening panel."""
import hashlib
import json
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as starts
from benchmarks.v8_nine_turn_decay.build import HERE, ROOT

JOB = 'sketch5-v8-nine-turn-root-decay-2026-11-27-v1'
PARENT = 'sketch5-v8-uncapped-opening-eight-2026-11-26-v1'


def register():
    source = starts.PLANS / (PARENT + '.json')
    target = starts.PLANS / (JOB + '.json')
    plan = json.loads(source.read_bytes())
    for key in ('variants', 'analysis', 'control'):
        plan.pop(key)
    for item in [source, *sorted(p for p in HERE.iterdir() if p.suffix in ('.py', '.hpp', '.json'))]:
        plan['hashes'][str(item.relative_to(ROOT))] = hashlib.sha256(item.read_bytes()).hexdigest()
    plan.update(
        id=JOB, output='results/'+JOB, runner='benchmarks/v8_nine_turn_decay/study.py',
        firstSeed=2479300011, openingSeed=2479400029, probeSeed=2479450073,
        bootstrapSeed=2479490033, safetySeed=2479520081,
        modes=['gradual64', 'step64', 'step256'],
        hypothesis='A gradual drawdown in the number of distinct current boards receiving search will preserve useful reply coverage in the middlegame while freeing time later.',
        design='Each schedule plays 200 games against the frozen submitted v7 configuration. Use 50 natural seed blocks and 50 unused quiet four-ply prefixes, both colors in each block. Share the two seat RNG seeds across schedules. Shuffle all 600 fixtures together. Six independent natural-start safety games precede the panel. Keep their outcomes separate.',
        method='On own decisions 1 through 9, expand all distinct boards in the current retained private belief. A forced opening move counts toward nine and follows the prefix path. Preserve eligible carried search paths. Anchor at the most recent nonempty belief through own move 9, with 64 if unavailable. On moves 10 through 29 gradual64 requests round(64*(max(64,anchor)/64)^((30-turn)/21)). From turn 30 use 64. step64 and step256 immediately use their respective constant targets after nine. Clamp every target to the number of retained boards. Fill its deficit after counting distinct carried boards currently in the retained pool. All schedules draw fresh compatible boards uniformly without replacement with unit fresh mass. Keep surviving branches over target. Belief compression and recovery are inherited. No oracle input.',
        timing='180+2 for all arms. Opening construction has no artificial per-turn time or board ceiling. All schedules get the same four-second after-construction allowance on free opening turns, including up to 0.6 seconds of preparation. Thereafter use the same joint solver/expansion policy as the archived census worker. Actual hard deadline, supervisor, and memory reserve apply throughout. Actual work, iterations, and remaining clock can differ as a consequence of breadth.',
        preflight='Verify asset hashes, pinned Linux lanes, frozen-v7 fixed-work parity with features off, and replay authentic private histories for each color. Verify a full census on decision nine, distinct coverage, anchor and target at 16, both abrupt controls and the 64 endpoint on decision 30, legal completions and positive iterations. Then complete six timed safety games with no either-seat forfeits and clean audit before strength play.',
        measurement='Per color report terminal points, forfeits, and stratified opening-paired 95% intervals. On moves 1-9, 10-29, and 30+ report target, realized distinct coverage, retained branches, real reply present in a previously explored response, iterations, clock charged per accepted move, memory stops, and fallback. A real reply is only matched postgame. A root that has its legal actions evaluated may have no deep replies.',
        gate='Nominate for a fresh independent replication only after every arm finishes with zero forfeits. Gradual must reach 120/200 points against v7 with opening-paired lower 95% bound above 50%, a positive paired lower bound versus step64, nonnegative paired point estimate versus step256, and actual fresh-board widening on moves 10-29. Bootstrap 20,000 times over two-color blocks separately by start stratum. No RC or automatic promotion.',
        stopping='Preserve all errors and games as played. Hold for any failed integrity or safety gate. No partial-score selection and no seed rerolls.',
        operations='CPU only. Use up to 56 disjoint qualified four-thread lanes, host memory admission, one startup at a time, exclusive managed compute ownership. Keep private logs, referee replays, runtime receipts and ledgers. Do not change the incumbent.')
    plan['resources']['maximumWorkers'] = 56
    lines = []
    with patch.object(starts, 'TARGET', target):
        seed = plan['openingSeed']
        while len(lines) < 50:
            for line in starts.fresh_openings(seed):
                if line not in lines and len(lines) < 50:
                    lines.append(line)
            seed += 1
    plan['openings'] = [prefix for line in lines for prefix in ([], line)]
    if target.exists():
        assert json.loads(target.read_bytes()) == plan
    else:
        with target.open('x') as f:
            json.dump(plan, f, indent=2)
            f.write('\n')


if __name__ == '__main__':
    register()
