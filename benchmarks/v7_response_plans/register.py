"""Select fresh paired opening families before reading their outcomes."""
from collections import defaultdict
import json
from pathlib import Path
import random

from benchmarks.v7_alias_attack.local_check import ROOT, digest, write

ID = 'local-v7-two-turn-defender-plans-2026-11-27-v2'
PLANS = ROOT / 'benchmarks/plans'


def register():
    used = set()
    parents = sorted(PLANS.glob('local-v7-private-shadow-*.json'))
    for f in parents:
        older = json.loads(f.read_bytes())
        used.update(tuple(c['family'].split()) for c in older.get('test',[]))
        for path in older.get('priorGames',[]):
            s = json.loads((ROOT/path).with_name('spec.json').read_bytes())
            used.add(tuple(s['opening'][:2]))
    paired = defaultdict(dict)
    pool = ROOT / 'results/sketch5-v8-sighting-refinement-rc3-2026-11-25-v1/direct'
    for f in sorted(pool.glob('direct-v7-*-v7-*/spec.json')):
        s = json.loads(f.read_bytes())
        assert s['arm']==s['opponent']=='v7'
        if len(s['opening'])==4:
            paired[s['seed']][s['color']] = (s['opening'],str(f.with_name('replay.json.gz').relative_to(ROOT)))
    original = PLANS/'local-v7-two-turn-defender-plans-2026-11-27-v1.json'
    withdrawal = ROOT/'results'/original.stem/'withdrawn.json'
    assert json.loads(withdrawal.read_bytes())['origins']==0
    game_seeds = random.Random(3396000301).sample(range(3396100000,3396200000),24)
    model_seeds = random.Random(140101).sample(range(91700000,91800000),24)
    cases = []
    for seats in paired.values():
        if len(seats)!=2:
            continue
        opening = seats['white'][0]
        assert opening==seats['black'][0]
        key = tuple(opening[:2])
        if key in used:
            continue
        used.add(key)
        turn = 3+(len(cases)//2)%3
        for side,seat in enumerate(('white','black')):
            cases.append(dict(seat=seat,source=seats[seat][1],family=' '.join(key),
                              ply=2*(turn-1)+side,seed=game_seeds[len(cases)],modelSeed=model_seeds[len(cases)]))
        if len(cases)==24:
            break
    assert len(cases)==24
    older = json.loads((PLANS/'local-v7-private-shadow-forks-2026-11-27-v2.json').read_bytes())
    fixtures = [dict(seat=r['seat'],source=r['source'],ply=4+i)
                for i,r in enumerate(older['test'][:2])]
    plan = {k:older[k] for k in ('brain','engine','model')}
    plan.update(id=ID,output='results/'+ID,panel=4,particles=48,cases=cases,fixtures=fixtures,seed=3396000001,
        amendment='V1 withdrew at the compute lock with zero origins, zero builds and zero games. A separate stream of small model seeds drives simulated defender copies, sampling and reconstruction. Only the actual mover’s ordinary private root choice and forecast use its assigned seat seed. The selector receives this row, its own private history and the independent model seed. Simulations never configure a worker with either real seat seed. Both real players use newly assigned seeds on the unchanged, unexamined origins.',
        hypothesis='A two-turn setup can be profitable when the actual target answers differently from the challenger’s solver. Compare the first actions selected using the two defending policies at the same horizon.',
        design='Twelve previously unused four-ply opening families for the local shadow studies, both seats, from archived frozen v7 self-play. First landmark at own turn 3, 4 or 5 in rotation. Four fixed refinement rounds. The only private inputs are the mover’s past observations, its executed moves and its own banks. From 48 compatible trajectories draw four weighted paths shared by all alternatives and both kernels. Compare the ordinary move with the two other moves ranked highest by the sum of native utility and cached board value. Carry each plan through our move, response, our native continuation on its own resulting transcript, and a second response. Inside the solver arm sample from the published solver replies after masking illegal moves and pooling by identical defender transcripts across the panel and the three first moves. Inside the target arm replay the defender’s hypothetical private history through release-source v7 at four rounds. Both arms compute both response estimates at each encountered history. Draws tracing to the same defender transcript share random numbers. Simulated banks are fixed at 180; the initial ordinary choice uses our authentic bank. Terminal utility is game points. On live leaves, rescale the ordinary next move’s native private-information utility to [0,1]. Compare mean utility across weighted paths. Unavailable paths, readouts or replies yield the ordinary action in both arms. Log abstentions, timings and queries. Source or legality errors stop the study.',
        evaluation='Verify both seats against the unchanged release-source worker before scoring any origin. For each landmark seal all choices before looking ahead in its replay. For distinct proposals, restore both real players to the same privately observed history, verify identical native receipts and post-decision clocks, commit each distinct move once and play until terminal with v7 in both seats. Identical proposals contribute zero paired difference. All 24 scheduled origins count, including abstentions. Report conditional W/D/L and point swaps for changed starts, paired intervals over 12 complete opening families, and forfeits or worker failures. At least six target-vs-solver disagreements, >=5 pp all-origin mean improvement over both native and matched-depth solver and positive lower paired bounds against each are required before a separately registered timed trial.',
        resources='Local macOS process lock, one origin at a time, 180+2 for continuations. Decision queries and simulated rollouts are off-clock here. The kernels share the search horizon, trajectory panel, menu and query implementation; divergent branches can still have different costs. Archive refers to the submitted Linux opponent; local continuations and shadow queries use frozen-source macOS v7 at fixed work. No substitution for timed Linux evidence.')
    files = [original, withdrawal, *parents, *Path(__file__).parent.glob('*.py'), ROOT/'dist/fogitos-v7-tactical32.zip',
             ROOT/'benchmarks/v8_live_reply_forecasts/forecast.hpp', ROOT/'benchmarks/v7_shadow_reply/menu_support.hpp',
             ROOT/'benchmarks/v7_target_response/menu.hpp',ROOT/'benchmarks/v7_shadow_reply/forecast.py',
             ROOT/'benchmarks/v7_shadow_reply/study.py',ROOT/'benchmarks/v7_alias_attack/local_check.py',
             ROOT/'benchmarks/v6_live_forks/controller.py',ROOT/'benchmarks/v6_live_forks/family.py',
             ROOT/'benchmarks/v5_deadline_reserve/player.py',ROOT/'benchmarks/greek_gift_model/expert_choice_study.py',
             ROOT/'vendor/mit-starter/referee.py',ROOT/plan['brain'],ROOT/plan['engine']]
    files += [ROOT/r['source'] for r in cases+fixtures] + list((ROOT/plan['model']).glob('*.npz'))
    plan['pins'] = {str(f.resolve().relative_to(ROOT)):digest(f) for f in files}
    write(PLANS/(ID+'.json'),plan)


if __name__=='__main__':
    register()
