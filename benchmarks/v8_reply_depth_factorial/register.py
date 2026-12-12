"""Seal the single-decision factorial, seeds, frozen actors and decision rule."""
import hashlib
import json
from pathlib import Path
from benchmarks.v7_fresh_grid.register import fresh_openings

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PLANS=ROOT/'benchmarks/plans'
JOB='sketch5-v7-disagreement-reply-depth-forks-2026-11-27-v1'
AFTER='sketch5-v8-nine-turn-root-decay-2026-11-27-v1'


def register():
    path=PLANS/(JOB+'.json')
    parent=PLANS/'sketch5-v8-matched-solver-order-2026-11-27-v1.json'
    fixtures=PLANS/'sketch5-v8-matched-width-decisions-2026-11-27-v2.json'
    old=json.loads(parent.read_bytes()); width=json.loads(fixtures.read_bytes())
    plan={k:old[k] for k in ('clock','frozenExperiment','opponent','stockfish','modelPython','release',
                               'example','baseLaboratory','hashes','remoteHashes','resources')}
    for f in [parent,fixtures,*sorted(HERE.glob('*.py')),HERE/'probe.hpp']:
        plan['hashes'][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    plan['privateFixtures']=width['widthFixtures']
    for f in plan['privateFixtures'].values():
        plan['remoteHashes'][f]=width['remoteHashes'].get(f, width['hashes'].get(f))
        assert plan['remoteHashes'][f]
    openings=[]
    for seed in range(2817449017,2817449021):
        for op in fresh_openings(seed):
            if op not in openings:openings.append(op)
    assert len(openings)>=24
    plan.update(id=JOB,output='results/'+JOB,runner='benchmarks/v8_reply_depth_factorial/study.py',
        queuedAfter=AFTER,qualificationSeed=2817427811,bootstrapSeed=2817430903,
        origins=[dict(block=b,side=side,turn=(10,14,18,22)[(b//2)%4],seed=2817091943+4096*b,
                      opening=openings[b//2] if b%2 else []) for b in range(48) for side in (0,1)],
        design='96 preselected single-decision origins, paired by color on 24 natural and 24 unused four-ply opening blocks against frozen submitted v7, ordinary private 180+2 before and after. Source both seats from v7, use its released 32-root refill, model and carry. The probe forks the focal primary only after its ordinary decision. Sequentially operate four independent clones per origin to minimize peak memory. All have identical history, weighted roots, tree, eval caches, clock and source signature. No root resampling. No referee truth enters selection. The nominal 32 roots can be exceeded by eligible carried paths.',
        factors='Eight batches per clone. Each batch opens eight nodes under either native or disagreement priority, then eight under either native or one-more-ply priority. Each batch then completes eight ordinary v7 solver updates. All arms must open exactly 128 successful legal move lists and do exactly 64 full updates. Single worker, no intervention wall-time cutoff. The ordinary arm uses native explore/expand ordering in both halves. After 96 unsuccessful native draws at a slot every arm uses the same breadth-first rescue. Record depth, expansions, children, engine calls, actual CFR/value traversal, time and rescues. Equal move-list counts do not imply identical CPU, leaf counts or node visits.',
        priority='Use the current acting information-set policy leader. Choose its rival by the sum of positive within-world value advantages over the leader weighted by group reach and within-group chance. In worlds preferring the rival, draw unopened opponent move lists beneath either move without replacement, weighted by that upside and world weight. Up to eight such expansions per batch; fill remaining slots using native selection. Use current simulated subtree policy values from the focal perspective.',
        deeper='Spend up to eight successful expansions in the second half of each batch at depth two: after our move and a plausible opponent reply, open all of our legal responses and score their resulting positions with the same evaluator. Draw by private-root weight, an 80/20 acting-policy/uniform mixture, and the simulated opponent information-set policy with 10% uniform exploration. Use the native selector for any unfilled slots. Native selection may already reach this depth or deeper. No change to the Stockfish search depth.',
        tails='Use the same native purification and coupled action draw in all arms. Give each distinct chosen move one terminal continuation from the common unmodified v7 actor and opponent state, with the same clock, increment and future RNG seeds. Reuse its outcome whenever arms agree so the measured effect is the current action. No arm retains its probe-only tree in later turns, and all intervention cost is off-clock. Qualification includes repeated probes on both colors and matched postdecision state/clock checks. Log exclusions/forfeits and elapsed work.',
        preflight='All inherited input hashes, native placement/fork snapshots, frozen private-prefix parity, both-seat repeatable four-arm policies, positive disagreement and deep activation, same source signatures and complete work. Linux watchdog and lane/RSS limits remain infrastructure controls. Hold field on failed qualification; no seed substitution. Abort on partial/error ledger and retain artifacts.',
        primary='Two tests: marginal priority effect averages guided-minus-ordinary and both-minus-deep; marginal depth effect averages deep-minus-ordinary and both-minus-guided. Compute paired bootstrap by two-color opening blocks stratified by start type, 20,000 draws. For each primary use a two-sided 97.5% interval to control the joint error rate; show ordinary 95% descriptive intervals, interaction and both-vs-ordinary. Report losses saved and wins cost, both colors, activation, scored children, solver visits and real time. No-fork or insufficient-common-frontier origins contribute zero deployment contrast, never a fabricated win/draw. Infrastructure failures are unscored and hold the study.',
        gate='Qualify a main effect for independent replication only after all 96 receipts, >=72 enrolled, the relevant single-factor intervention active on >=75% of enrolled decisions, median native breadth-first rescues <=12/128, zero game forfeits and positive paired 97.5% lower bound. No automatic checkpoint or strength claim.')
    with path.open('x') as f:
        json.dump(plan,f,indent=2);f.write('\n')


if __name__=='__main__':register()
