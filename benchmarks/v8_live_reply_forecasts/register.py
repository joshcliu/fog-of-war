"""Seal a prospective reply forecast on fixed, previously unused opening seeds."""
from pathlib import Path
import json
import hashlib
from benchmarks.v7_fresh_grid.register import fresh_openings

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PLANS=ROOT/'benchmarks/plans'
JOB='sketch5-v8-live-reply-forecasts-2026-11-27-v1'


def register():
    parent=PLANS/'sketch5-v7-disagreement-reply-depth-forks-2026-11-27-v1.json'
    previous='sketch5-v8-archived-private-reply-forks-2026-11-27-v1'
    old=json.loads(parent.read_bytes())
    p={k:old[k] for k in ('clock','release','stockfish','modelPython','frozenExperiment','example','privateFixtures',
                           'hashes','remoteHashes','resources')}
    for f in [parent,PLANS/(previous+'.json'),HERE.parent/'v8_archived_reply_forks/probe.hpp',
              HERE.parent/'v8_reply_depth_factorial/study.py',*sorted(HERE.glob('*.py')),HERE/'forecast.hpp']:
        p['hashes'][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    openings=[]
    for i in range(6):
        for line in fresh_openings(3214500001+i):
            if line not in openings:openings.append(line)
    assert len(openings)>=64
    origins=[]
    for block in range(128):
        for side in ((1,0) if block<32 else (1,)):
            origins.append(dict(index=len(origins),side=side,block=block,opening=openings[block//2] if block%2 else [],
                                turn=(8,12,16,20)[(block//2)%4],seed=3214200001+1024*block))
    p.update(id=JOB,runner='benchmarks/v8_live_reply_forecasts/study.py',after=previous,output='results/'+JOB,
        qualificationSeed=3214650001,bootstrapSeed=3214660001,origins=origins,
        hypothesis="Combining v7's own simulated reply policy with the previous two-view shallow reply forecast can improve prediction of White's actual move. Determine whether gains exceed simple smoothing and whether the real reply exists on any searched root.",
        design="128 independent Black landmarks at moves 8, 12, 16 and 20, evenly split by turn and standard or fresh prescribed four-ply opening. On the first 32 opening blocks collect one independent White landmark as a descriptive check. Both seats use the released playing configuration. The unmodified opponent receives only its normal private history. Write forecasts before requesting its reply. Stop the game at that reply. Charge ordinary 180+2 to playing decisions; the meter is stopped for the postdecision forecast. The focal seat never makes another move. No trained models or move overrides in this diagnostic.",
        forecast="Marginalize the defender's final regret-matching policy after our chosen action over current actual-infoset root paths with native reach-times-chance weights. On an unexpanded node use the same defender information set's policy when available and the legal-uniform distribution otherwise. Include a terminal symbol. Log all-current-root and common systematic 24-path readouts and menu support. On the same 24-path panel, use the sealed previous experiment's two-action, two-sighting estimator on the chosen move. If fewer than four distinct boards or no rival, use panel-native as the alternative. Compute fixed 50:50 native/private and native/uniform mixtures; the smoothing control uses panel-native unchanged when the alternative abstains.",
        score="Primary Black paired reduction in multiclass Brier loss per scheduled start for the fixed 50:50 blend versus panel-native. Also require a positive lower bound against the 50:50 uniform smoothing control; the two required tests form a conjunction. Resample openings within natural/prescribed strata, 10,000 draws. Give unavailable starts zero incremental deployment difference and report all exclusions. Count terminal events as END; forfeit never provides a reply label. Report graded-only Brier, mass on realized move, tie-fraction top-one, policy and legal support, and probe time. Report White separately. No full-game points are estimated.",
        gate="Advance to a separate decision fork only with >=80 graded Black starts, >=32 active private comparisons, average Brier gain >=0.015 vs panel-native, positive paired 95% lower bounds vs native and smoothing, nonnegative mean vs all-root native, and no forfeits or infrastructure errors. Preserve all failures and seeds. No checkpoint recommendation from reply accuracy alone.",
        qualification="Check pinned inputs, frozen fixed-work decision parity, repeatable finite normalized forecasts on both private fixtures with at least one active challenger, and transcript alignment. Stop on infrastructure or provenance error; preserve partial evidence.")
    with (PLANS/(JOB+'.json')).open('x') as f:json.dump(p,f,indent=2);f.write('\n')


if __name__=='__main__':register()
