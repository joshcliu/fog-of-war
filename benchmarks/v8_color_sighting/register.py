"""Seal both color-balanced blocks before any results are available."""
import json
from pathlib import Path
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v8_color_sighting import package
from benchmarks.v8_v7_only.register import save

ROOT = package.ROOT
HERE = Path(__file__).resolve().parent
JOB = 'sketch5-v8-white-sighting-rc2-2026-11-24-v1'
PLAN = openings.PLANS / (JOB + '.json')
AFTER = 'sketch5-v7-only-defender-resume-2026-11-24-v1'
FIRST = 461100001


def register():
    old = openings.PLANS / 'sketch5-v7-only-candidate-2026-11-24-v1.json'
    previous = json.loads(old.read_text())
    p = {k: previous[k] for k in ('modelPython','stockfish','clock','frozenExperiment','resources','release',
                                  'readinessAttempts','opponents','remoteHashes','hashes')}
    assert p['opponents'] == ['v7'] and p['clock'] == [180,2] and p['release'] == package.PARENT
    target = ROOT / 'dist/research' / package.NAME
    p.update(id=JOB, after=AFTER, output='results/'+JOB, runner='benchmarks/v8_color_sighting/study.py',
             candidateSha=package.build(ROOT/'dist/fogitos-v7-tactical32.zip',target),
             bootstrapSeed=FIRST+740000,probeSeed=FIRST+750000,panels={},
             hypothesis='White gains from directing search toward replies that depend on a new sighting. As Black the original opponent-sighting scorer lost points against its matched filter, so this candidate uses the submitted v7 worker as Black.',
             design='Choose the worker by the actual arena seat for the whole game. White uses the original measured scoring binary, exact updater and one-second search. Black uses the submitted v7 binary. Both keep v7 tactical roots, carry, reserve, standby, and clock policy. Each main stage gives the candidate and v7 control the same opening, seat and player seeds versus submitted v7. Games are independently played and interleaved.',
             heldOut='Each main stage has 50 independent standard-start seed pairs and 50 distinct previously unused four-ply starts, each played as both colors. Direct and repeat use disjoint seeds and disjoint prescribed openings. The earlier color split motivated selection and supplies no confirmation outcomes.',
             gates='Verify package, both binary hashes, scorer parity and fixed-work parity by seat. Four unscored full entry-point smoke games cover both colors for both natural and prefixed starts. Require zero forfeits and observed White sighting activity. At each main stage require at least 120/200 candidate points, seed/opening-paired 95% lower bound above 50%, and zero forfeits in candidate and matched control. Run the sealed repeat only after direct passes. Retain every started game. Stop on execution or provenance failure. No rerolls or arena upload.',
             reporting='Save candidate and self-play scores, per-seat paired differences and intervals, standard and prescribed start results, forfeits, activation, search work, clocks and fallback counts. The matched control estimates White gain and same-binary Black variation. The absolute candidate qualification threshold is primary.')
    p['resources'] = dict(p['resources'], maximumWorkers=40, placementSampleSeconds=3)
    lines = []
    with patch.object(openings,'TARGET',PLAN):
        for offset in range(20):
            for line in openings.fresh_openings(FIRST-10000+offset):
                if line not in lines:
                    lines.append(line)
            if len(lines) >= 101:
                break
    assert len(lines) >= 101
    for i,(stage,lineset,arms) in enumerate([
            ('smoke',[[],lines[100]],['candidate']),
            ('direct',lines[:50],['candidate','v7']),
            ('repeat',lines[50:100],['candidate','v7'])]):
        p['panels'][stage] = dict(firstSeed=FIRST+i*1000000, openings=lineset, arms=arms, opponents=['v7'])
    for f in [old, *sorted(HERE.glob('*.py')), HERE/'route.sh', HERE/'player.md',
              ROOT/'benchmarks/v8_v7_only/register.py', ROOT/'benchmarks/v7_fresh_grid/register.py']:
        p['hashes'][str(f.relative_to(ROOT))] = package.sha(f.read_bytes())
    for f in [package.WHITE/'brain', package.WHITE/'build.json', *(package.WHITE/'sources').iterdir()]:
        p['remoteHashes'][str(f.relative_to(ROOT))] = package.sha(f.read_bytes())
    save(PLAN,p)
    print(p['candidateSha'], PLAN.relative_to(ROOT))


if __name__ == '__main__':
    register()
