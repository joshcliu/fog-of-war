"""Select decision landmarks from each player's archived trace without consulting outcomes."""
import gzip
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PLANS=ROOT/'benchmarks/plans'
JOB='sketch5-v8-archived-private-reply-forks-2026-11-27-v1'
PARENT='sketch5-v8-white-sighting-rc2-2026-11-24-v1'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def register():
    ancestor=PLANS/'sketch5-v7-disagreement-reply-depth-forks-2026-11-27-v1.json'
    p=json.loads(ancestor.read_bytes())
    keep=('frozenExperiment','baseLaboratory','stockfish','modelPython','clock','release','hashes','remoteHashes','resources')
    p={k:p[k] for k in keep}
    for f in [ancestor, *sorted(HERE.glob('*.py')),HERE/'probe.hpp',
              ROOT/'benchmarks/v8_reply_depth_factorial/study.py']:
        p['hashes'][str(f.relative_to(ROOT))]=sha(f)
    rc2='results/sketch5-v7-reveal-and-sighting-300-2026-11-24-v1'
    for f in [ROOT/rc2/'brain',*sorted((ROOT/rc2/'sources').glob('*'))]:
        if f.is_file():p['remoteHashes'][str(f.relative_to(ROOT))]=sha(f)
    origins=[]
    blocks={}
    for folder in sorted((ROOT/'results'/PARENT/'direct').glob('*-candidate-*')):
        spec=json.loads((folder/'spec.json').read_bytes())
        name=spec['color'];side=('white','black').index(name)
        assert spec['arm']=='candidate' and spec['opponent']=='v7'
        block=spec['seed']
        previous=blocks.setdefault(block,[])
        assert side not in previous
        previous.append(side)
        trace=folder/(name+'.jsonl.gz')
        for f in (trace,folder/'spec.json',folder/'replay.json.gz'):
            p['remoteHashes'][str(f.relative_to(ROOT))]=sha(f)
        with gzip.open(trace,'rt') as fp:rows=[json.loads(line) for line in fp]
        usable=[r for r in rows if 8<=r['decision']<=20 and r['decisionSource']=='search'
                and r.get('rootWorlds',0)>=4 and r.get('strategy') and r['bank']>=20]
        # Prefer the least concentrated published policy; break ties by distance to move 14.
        selected=min(usable,key=lambda r:(max(r['strategy'].values()),abs(r['decision']-14),r['decision'])) if usable else None
        origins.append(dict(folder=str(folder.relative_to(ROOT)),block=block,side=side,prescribed=bool(spec['opening']),
            turn=selected['decision'] if selected else None,move=selected['move'] if selected else None,
            futureSeed=3158000001+256*len(origins)))
    assert len(blocks)==100 and all(sorted(v)==[0,1] for v in blocks.values()) and len(origins)==200
    p.update(id=JOB,output='results/'+JOB,rc2=rc2,runner='benchmarks/v8_archived_reply_forks/study.py',
      after='sketch5-v8-private-reply-rc5-2026-11-27-v1',qualificationSeed=3159000101,bootstrapSeed=3159000301,
      origins=origins,hypothesis='At an uncertain Black decision, explicitly pricing different plausible White replies may identify a better move. Use the same procedure for RC2 White as a diagnostic.',
      design='All 100 original RC2 candidate games of each color against frozen v7. Choose at most one move per game by private telemetry alone on turns 8-20 with 4+ roots and >=20s bank. Minimum max strategy entry, ties nearest own turn 14 then earliest. Replay original private histories, own feedback, opening protocol, player seeds and clocks. Terminal outcomes never select positions. A timed reconstruction can have a different carried tree. Count all exclusions and require ordinary replay choice to reproduce the archived move before testing a change.',
      probe='Compare archived move with highest native utility other legal move. Up to 24 current reach-times-chance root paths using one systematic weighted sample for both. Require >=4 distinct boards. On both focal choices pool rows by simulated defender private view before and after the move and its legal menu. Equal prior on the two candidate actions. This limited memory is an approximation. Defender chooses a single shallow-evaluator best reply per indistinguishable group, with legal-menu-order ties. Score both moves using the same depth-one evaluator and exact terminals/repetitions. A switch requires two different White (or Black) replies each representing >=20% of the original action mass plus >=0.03 focal utility gain. This compares the complete switch rule against the archived action. It cannot attribute a gain to grouping alone.',
      clocks='Each distinct move plays to terminal from a clone of the same unmodified reconstructed private workers, referee position, clocks and future streams. Counterfactual probe is off clock and discarded. Original branches only when the rule changes a move; all other origins contribute zero intervention difference. Ordinary 180+2 after the fork. Recurring game strength requires a separate on-clock test.',
      qualification='Before field, both seats on a prescribed prefix compare unmodified and instrumented fixed-work responses. Two identical clone probes, identical-move short continuations, same clocks and future streams. Stop on integrity error. Count all timeouts, forfeits and worker errors. No rerolls.',
      gate='Black primary: >=24 changed completed forks, no forfeits on either color and positive lower bound for paired gain per scheduled Black game. Resample openings within natural/prescribed strata, 20k resamples for 95%. White descriptive only. Passing qualifies an independent charged-clock study, never a release.')
    with (PLANS/(JOB+'.json')).open('x') as f:json.dump(p,f,indent=2);f.write('\n')


if __name__=='__main__':register()
