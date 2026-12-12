"""Freeze complete disjoint panels before any overnight game is observed."""
import json
from pathlib import Path
from unittest.mock import patch
from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v7_overnight_field.build import HERE,ROOT,digest

ID='sketch5-v7-overnight-field-2026-11-24-v1'
TARGET=openings.PLANS/(ID+'.json')
FIRST=4261000001
def register():
    parent=openings.PLANS/'sketch5-v7-reveal-and-sighting-300-2026-11-24-v1.json'
    other=openings.PLANS/'sketch5-v7-hidden-reply-field-2026-11-23-v1.json'
    p=json.loads(parent.read_bytes())
    f=json.loads(other.read_bytes())
    src=ROOT/p['output']
    archive=ROOT/f['output']/'build.json'
    adapters=json.loads(archive.read_bytes())
    receipt=json.loads((src/'build.json').read_bytes())
    for k in ('firstSeed','openingSeed','openings','filter','allocation','interpretation','qualification','question','design'):
        p.pop(k,None)
    p.update(id=ID,output='results/'+ID,runner='benchmarks/v7_overnight_field/study.py',sourceStudy=str(src.relative_to(ROOT)),
             parentBrain=receipt['brain'],mistyArchive=f['mistyArchive'],adapterHashes={k:adapters[k] for k in ('mistyPrefixAdapter','rulesPrefixAdapter')},
             probeSeed=FIRST+850000,bootstrapSeed=FIRST+850100,studies={})
    p['resources']['maximumWorkers']=28
    p.pop('startupFailureHold',None)
    for rel in (f['mistyArchive'],p['reserveBrain']):
        p['remoteHashes'][rel]=f['remoteHashes'][rel]
    for path in (src/'brain',src/'build.json',archive,*(src/'sources').iterdir()):
        if path.is_file():p['remoteHashes'][str(path.relative_to(ROOT))]=digest(path)
    for path in [parent,other,ROOT/'vendor/mit-starter/baseline.py',*HERE.iterdir()]:
        if path.is_file():p['hashes'][str(path.relative_to(ROOT))]=digest(path)
    lines=[]
    with patch.object(openings,'TARGET',TARGET):
        for i in range(23):
            for line in openings.fresh_openings(FIRST-2900+i):
                if line not in lines:lines.append(line)
    pos=0
    for j,(stage,count,modes,rivals,baseline) in enumerate([
        ('smoke',4,['ordinary-extra','verify','prepare'],['v7'],'ordinary-extra'),
        ('replicate',60,['v7','filter','score'],['v7','v6','misty'],'v7'),
        ('screen',85,['filter','ordinary-extra','verify','prepare'],['v7','v6'],'filter'),
        ('confirm',80,['v7','locked'],['v7','v6','misty','greedy'],'v7')]):
        panel=lines[pos:pos+count];pos+=count
        assert len(panel)==count
        p['studies'][stage]=dict(firstSeed=FIRST+j*400000,openings=panel,modes=modes,opponents=rivals,baseline=baseline)
    p.update(design='24 smoke + 1080 independent replication + 1360 spending screen + conditional 1280 independent confirmation. All 180+2, sealed artifacts, both colors, same opening and side seeds per comparison. All stage opening lists disjoint. No runtime cutoff. Estimate nine hours, shaped by realized throughput.',
             models='The archived filter and score arms run unchanged. All new arms use the faster filtered updater. Eligible normal searches require at least 45s of bank after belief, at least 0.2s of normal refinement left after sampling and at least 1.8s until hard deadline after construction. Offer up to 0.4s extra. Ordinary-extra spends it in usual refinement including settling. Verify independently samples 16 distinct uniformly chosen non-root compatible boards; tests the final move against the pre-settle preferred move, otherwise the strongest other native utility, only within .12 utility. For each move, a defender shares the best reply for its current sighting and legal menu within each panel; assumes it can distinguish candidate moves. Require alternative gain >.08 signed value in each separate eight-board sample. Baseline action survives incomplete probes. Prepare first seals the move; rank possible opponent responses using 90% native private policy, 10% uniform; compare our best common continuation with what we can play conditioned on the next private history at the same menu. Deepen the two suggested responses on high-mass worlds where they disagree; measure actual next-turn tree reuse. All measurement and work is charged on the clock. Stockfish and the existing belief, roots and carry remain common.',
             selection='Compare candidates on equal-weight v7 and v6 opponents with paired differences in the same seats. For new arms add the independent filter-v7 replication estimate to their screen difference vs filter. Exclude scored arms without directed work, verifiers without switches, preparation without actual next-turn identity reuse, extra refinement without eligibility and any candidate with >1% candidate forfeits in its selection stage. Select maximum eligible adjusted improvement, even if negative, explicitly for independent falsification. Ties use filter, score, verifier, preparation, ordinary-extra. Test once on 80 entirely fresh opening blocks against v7, v6, Misty and the held-out greedy rules bot, with v7 reference on each seat. Report all-game paired 95% opening-cluster bootstrap with 4000 resamples, including all forfeits. New research checkpoint requires >=5pp pooled gain with lower endpoint above zero, no opponent regression on point estimates, positive direct score against v7 and zero forfeits on both arms in confirmation.',
             operations='28 disjoint four-hardware-thread CPU lanes subject to available memory, no GPU. One serialized startup, per-game UCI readiness. All games within a stage randomized. In groups of at most 192 fixtures, two startup forfeits halve concurrency down to eight lanes; hold on repetition at eight or on worker/provenance errors. Preserve all started fixtures. Per-game 1h infrastructure watchdog. No global wall-time cutoff or automatic submission.')
    if TARGET.exists():assert json.loads(TARGET.read_bytes())==p
    else:
        with TARGET.open('x') as stream:json.dump(p,stream,indent=2);stream.write('\n')
if __name__=='__main__':register()
