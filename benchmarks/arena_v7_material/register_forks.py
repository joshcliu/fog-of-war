"""Seal all 37 loss origins, without sending the subsequent replay to the players."""
import json
from pathlib import Path
from hashlib import sha256
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT/'results/arena-v7-material-2026-11-22'
NAME = 'sketch5-v7-material-forks-2026-11-22-v1'
PLAN = ROOT/'benchmarks/plans'/(NAME+'.json')
ROSTER = ROOT/'results/arena-v7-material-2026-11-22/fork-origins.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def seal(p, obj):
    data=json.dumps(obj,sort_keys=True)+'\n'
    if p.exists():
        assert p.read_text()==data,p
    else:
        with p.open('x') as f: f.write(data)


def register():
    cases=[]
    hashes={r['id']:r['sha256'] for r in read(DATA/'manifest.json')['files']}
    for row in sorted(read(DATA/'trajectories.json'),key=lambda r:r['id']):
        event=row['events']['3/2']
        if row['points']!=0 or not event: continue
        path=DATA/'replays'/(row['id']+'.json')
        assert digest(path)==hashes[row['id']]
        game=read(path)
        side=row['color']
        assert game[side]=='Fogitos' and game[side+'Version']==7 and game['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
        ply=event['start']-1
        while ply%2!=(side=='black') or row['material'][ply]<=-3:
            ply-=1
            assert ply>=0
        pre=game['frames'][:ply+1]
        next_frame=game['frames'][ply+1]
        i=len(cases)
        cases.append(dict(id=row['id'],side=side,opponent=row['opponent'],opponentVersion=row['opponentVersion'],
                          prefix=pre,ply=ply,native=next_frame['move'],postDecisionClocks=next_frame['clocks'],
                          crossing=event['start'],balance=row['material'][ply],seed=2843700000+8*i,
                          future=2843800000+8*i,replaySha256=digest(path)))
    assert len(cases)==len({r['id'] for r in cases})==37
    seal(ROSTER,dict(cases=cases,source={n:digest(DATA/n) for n in ('trajectories.json','manifest.json','leaderboard.json')}))
    old=read(ROOT/'benchmarks/plans/sketch5-v7-bf4-c4-forks-2026-11-22-v1.json')
    lab=ROOT/old['laboratory'];sources=lab.parent/'sources'
    remote=dict(old['remoteHashes'])
    pins={p.relative_to(ROOT).as_posix():digest(p) for p in sources.iterdir() if p.is_file()}
    remote.update(pins)
    files=[Path(__file__).resolve(),PLAN.parent.parent/'arena_v7_material/forks.py',PLAN.parent.parent/'arena_v7_material/safer.py',
           ROSTER,ROOT/'scripts/remote_compute.py',ROOT/'scripts/remote_worker.py',
           ROOT/'benchmarks/greek_gift_model/expert_choice_study.py',ROOT/'benchmarks/greek_gift_model/audit_expert_forks.py']
    hashes={str(f.relative_to(ROOT)):digest(f) for f in files}
    for k in hashes.keys() & remote.keys(): assert remote.pop(k)==hashes[k]
    p={k:old[k] for k in ('frozenExperiment','stockfish','modelPython')}
    p.update(id=NAME,output='results/'+NAME,roster=str(ROSTER.relative_to(ROOT)),source=str(sources.relative_to(ROOT)),
             hashes=hashes,remoteHashes=remote,resources=dict(old['resources'],maximumWorkers=37),
             origin='All 37 arena-v7 top-20 sustained-deficit losses. Last Fogitos decision with material above -3 before first sustained crossing. At most one decision per game. Keep all admissions and failures.',
             choice='A single deterministic private selector. Use completed on-private-history v7 roots with solver reach weights. For every common legal action, score immediate self king exposure and the probability of a net deficit of at least three after an optional opponent capture anywhere, our optional recapture, and their optional recapture on that square. Each reply excludes moves giving away its king. Switch only if deficit risk improves by at least 0.10 and immediate king risk does not increase. Minimize deficit risk then king risk, prefer existing solver utility, smaller expected loss, then UCI order. If unsupported keep original. No actual board, historical opponent response, result or arena identity goes into the selector.',
             intervention='Linux timed v7 reconstructed from recorded history, seat-private wires and recorded clocks. Force historical choice versus sealed private choice once. Frozen v7 plays both sides after the fork. Arena internal seeds, carried trees and opponents are unavailable. Both branches inherit the same reconstructed search, recorded focal cost, repetition state and future random seeds. Extra diagnostic scoring is measured off-clock. Identical decisions share one continuation and contribute exactly zero paired effect.',
             qualification='Shortest prefix of each color. Fixed eight-round prefix equivalence to release and same-move clone equivalence through four further plies or earlier terminal; verify every private view, legal menu, clock, signatures and future RNG. On infrastructure failure preserve completed evidence and stop. No outcome-dependent replacement.',
             analysis='One primary matched future per each of the 37 fixed origins. Cross-tab points and loss-to-win, loss-to-draw, and reverse. Count forfeits and unavailable selections. Report original result and simulated control separately. Paired percentile 95% bootstrap by game (20000 draws seed 2843900101). Positive lower bound and zero operational failures to justify a fresh unselected study; never promote from this retrospective set.')
    seal(PLAN,p)
    print(len(cases),Counter(c['side'] for c in cases),PLAN)

if __name__=='__main__': register()
