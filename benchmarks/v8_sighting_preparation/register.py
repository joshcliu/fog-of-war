"""Seal independent direct, component, transfer and replication blocks before any Sketch5 trial."""
import json
from unittest.mock import patch
from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v7_sighting_games.build import digest
from benchmarks.v8_sighting_preparation import package

ROOT=package.ROOT
HERE=ROOT/'benchmarks/v8_sighting_preparation'
JOB='sketch5-v8-sighting-preparation-rc1-2026-11-24'
PLAN=openings.PLANS/(JOB+'.json')
FIRST=433100001
DEPENDENCY='sketch5-v7-defender-memory-depth-2026-11-24-v1'


def register():
    overnight=package.BUILD/'protocol.json'
    base=json.loads(overnight.read_bytes())
    p={k:base[k] for k in ('frozenExperiment','stockfish','modelPython','reserveBrain','resources','clock',
                          'adapterHashes','mistyArchive','readinessAttempts','release','hashes','remoteHashes')}
    p['resources']=dict(p['resources'],maximumWorkers=14)
    p['candidateSha']=package.build(ROOT/'dist/fogitos-v7-tactical32.zip',ROOT/'dist/research'/package.NAME)
    p.update(id=JOB,output='results/'+JOB,runner='benchmarks/v8_sighting_preparation/study.py',
             mistyPython='.build/misty-system-allocator-v1/venv/bin/python',bootstrapSeed=FIRST+710001,
             probeSeed=FIRST+750001,panels={},after=DEPENDENCY,
             question='Can one carried tactical search exploit a current sighting and prepare the next private decision well enough to score 60% against submitted v7?',
             design='One prespecified combination. Frozen Linux candidate and parent ZIP. 180+2 throughout. Native one-second main target. Sighting expansion inside that window. Up to 0.4s after sealing the move for observation-conditioned next-turn preparation. Fast exact updater, Tactical 32, carried tree, reserve and standby. No fitted opening policy or new move override.',
             endpoint='Direct: 100 fresh paired seeds, 50 natural-start blocks and 50 distinct four-ply openings; each block uses both colors and the same color-specific seeds. Report each stratum. Pass at >=120/200 total game points, opening/seed-block 95% lower bound above 50%, no forfeits. This is a threshold on the measured point share. Report the entire interval.',
             ablation='Four arms on 20 separate fresh opening pairs versus v7: fast updater alone, sighting only, preparation only, both. Point differences paired by opening and seat and the factorial interaction. These 160 games never enter the primary 200. Complete even if direct misses unless safety or infrastructure fails.',
             qualification='Only if direct passes, play the same 20 further openings in both seats against v6, Misty v4 and the greedy rules bot for both focal players. Equal-opponent paired field gain must have a positive lower 95% bound and nonnegative change per opponent, zero forfeits. If it passes, rerun the frozen candidate once on another 200 games using disjoint seeds and openings and the same direct threshold. No promotion or arena upload.',
             operations='Two natural-start packaged smoke games, one per color, legal finishes, zero forfeits, sight-directed expansions and prepared nodes reused. Transfer package is generated from pinned Linux inputs, including both model files. Test the official launcher for natural games. For prescribed openings use the same launcher and supervisor with its laboratory prefix argument. Per-seat logs, pre-game readiness, pinned lanes, serialized startup. Record any failure and stop on repeated startup or execution errors. No adaptive retuning or rerolls.')
    with patch.object(openings,'TARGET',PLAN):
        lines=[]
        for j in range(17):
            for line in openings.fresh_openings(FIRST-15000+j):
                if line not in lines:
                    lines.append(line)
    pos=0
    for i,(name,num,arms,rivals) in enumerate([
        ('smoke',0,['combined'],['v7']),('direct',50,['combined'],['v7']),
        ('components',20,['filter','sight','prepare','combined'],['v7']),
        ('transfer',20,['combined','v7'],['v6','misty','greedy']),('repeat',50,['combined'],['v7'])]):
        panel=lines[pos:pos+num]
        assert len(panel)==num
        pos+=num
        p['panels'][name]=dict(firstSeed=FIRST+i*1000000,openings=panel if num else [[]],arms=arms,opponents=rivals)
    pins=p['hashes']
    for f in [*HERE.glob('*.py'),HERE/'player.md',ROOT/'benchmarks/v6_tactical_sampler/package_release.py',
              ROOT/'benchmarks/v6_tactical_sampler/verify_release.py',ROOT/'submission/tactical32/README.md',
              ROOT/'submission/tactical32/launch.py',ROOT/'benchmarks/v7_overnight_field/continuation.py',
              ROOT/'benchmarks/v7_overnight_field/continue_register.py',
              ROOT/'benchmarks/plans/sketch5-v6-tactical-sampler-200-2026-11-21-v1.json',ROOT/'scripts/remote_compute.py',
              ROOT/'scripts/remote_worker.py']:
        pins[str(f.relative_to(ROOT))]=digest(f)
    for f in [package.BUILD/'build.json',package.BUILD/'brain',*(package.BUILD/'sources').iterdir()]:
        p['remoteHashes'][str(f.relative_to(ROOT))]=digest(f)
    if PLAN.exists():
        assert p==json.loads(PLAN.read_bytes())
    else:
        with PLAN.open('x') as f:
            json.dump(p,f,indent=2)
            f.write('\n')


if __name__=='__main__':
    register()
