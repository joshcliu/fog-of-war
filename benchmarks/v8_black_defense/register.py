"""Freeze independent Black origins and all experimental inputs before play."""
import hashlib
import json
from pathlib import Path

from benchmarks.v7_fresh_grid.register import fresh_openings

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
NAME='sketch5-v8-black-cover-forks-2026-11-24-v2'
PLAN=ROOT/'benchmarks/plans'/(NAME+'.json')
BASE=ROOT/'benchmarks/plans/sketch5-v7-exchange-forks-2026-11-22-v1.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def register():
    if PLAN.exists():
        raise FileExistsError(PLAN)
    base=json.loads(BASE.read_bytes())
    example=Path('results/sketch5-v7-overnight-field-2026-11-24-v3/replicate/v7-4261400021-v7-black/replay.json.gz')
    # Include the release/model/reference digests and snapshot laboratory used by
    # the prior fork study. Transfer only our new sources; these parents already exist.
    remote=dict(base['remoteHashes'])
    remote[str(example)]=sha(ROOT/example)
    require=['benchmarks/greek_gift_model/expert_choice_study.py','benchmarks/v6_live_forks/controller.py',
             'benchmarks/v6_live_forks/family.py','benchmarks/overflow_fork/family.py',
             'benchmarks/v5_deadline_reserve/player.py','benchmarks/v6_tactical_sampler/server.py',
             'benchmarks/v6_forced_pairs/family.py','benchmarks/guard_monotonic_games/run.py',
             'benchmarks/obscuro_transfer/study.py','benchmarks/paper_clock/study.py',
             'benchmarks/misty_thp/launch.py','benchmarks/continual_search/resources.py',
             'benchmarks/compute_slot.py','benchmarks/misty_issue_combination/parallel_remainder.py',
             'vendor/mit-starter/referee.py']
    for k in require:
        remote[k]=sha(ROOT/k)
    lines=[]
    for offset in range(3):
        for line in fresh_openings(481267101+offset):
            if line not in lines: lines.append(line)
    assert len(lines)>=32
    origins=[dict(seed=481240001+i*2048,opening=lines[i//2] if i%2 else []) for i in range(64)]
    p=dict(id=NAME,runner='benchmarks/v8_black_defense/study.py',laboratory=base['laboratory'],
           stockfish=base['stockfish'],frozenExperiment=base['frozenExperiment'],modelPython=base['modelPython'],
           output='results/'+NAME,example=str(example),origins=origins,clock=[180,2],opponent='submitted Fogitos v7',
           qualificationSeed=481230001,bootstrapSeed=481230003,illustrationSeed=481230007,release='c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258',
           design='64 prospectively assigned v7-v7 games, 32 standard starts plus 32 unique unused four-ply starts. No outcome-based selection. First completed private Black switch per game between plies 5 and 79, requiring 12 seconds bank and quiescent seats. Non-enrolling games continue to terminal. Sealed development game is excluded.',
           intervention='Uniform private sample without replacement up to 128; require mixed risk for the native move and zero immediate exposures for the alternative on the entire panel. All legal moves surveyed. Sample up to eight native-safe worlds and four exposed, preserving original stratum mass. Rank covering moves on the benign stratum with frozen Stockfish-14 child values. Compare native and three leading covers after a common best White reply for each pair of White views (before and after our move), adjudicating terminal losses exactly. Win-value scale -1..1. Switch only if overall value improves by >.02 and benign value falls by at most .15. Use a separate evaluator/RNG and a one-second diagnostic budget after geometry; abandon incomplete comparisons. The engine uses static leaf values, truncated White recall, and ignores pre-fork repetition in this probe. Play itself uses the full referee.',
           checks='Archive fixture: exact 10 compatible boards, one lethal board for Qxe5 and seven universally covering moves including Nc6. Fixed-round ordinary parity with frozen v7, then two identical-action clones with matching moves, signatures, RNG probes and clocks before scored games.',
           analysis='One new future stream per enrolled independent origin. Clone both seats including carried search/model, debit actual probe wall time to Black in both arms, random branch order, force one action, then play unchanged v7 vs v7 with audited histories and clocks. Report signed win/draw/loss transitions, points, abstentions and forfeits. Paired 95% percentile bootstrap over enrolled origin seeds. Require >=16 forks, positive lower bound and zero forfeits to justify a separate Black full-game comparison; no checkpoint or arena promotion from this diagnostic.',
           resources=dict(base['resources'],maximumWorkers=32,rssGateGiB=12,placementSampleSeconds=2),
           hashes={str(f.relative_to(ROOT)):sha(f) for f in sorted(HERE.iterdir()) if f.suffix in ('.py','.hpp')},
           remoteHashes=remote)
    p['amendment']='V1 stopped before scored origins on an absent optional failedSide key for a clean fixed-work nonterminal outcome. V2 accepts that schema, uses fresh streams, and separately plays the known development example Qxe5 versus Nc6 on the reconstructed position and archived clocks. That illustration is excluded from scored pairs.'
    with PLAN.open('x') as f:
        json.dump(p,f,indent=2);f.write('\n')
    print(PLAN)


if __name__=='__main__':
    register()
