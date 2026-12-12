"""Freeze a previously unused block of private positions before grading either search change."""
import gzip
import json
from benchmarks.v7_defender_memory.register import PARENT,referee
from benchmarks.v8_policy_alternatives.build import ROOT,HERE,digest

PROBE=ROOT/'benchmarks/plans/local-v8-policy-alternatives-2026-11-24-v1.json'
RUN='sketch5-v8-policy-alternatives-2026-11-24-v1'


def design():
    cases=[]
    for side in ('white','black'):
        folders=sorted((PARENT/'match').glob('matched-v7-*'+side))
        assert len(folders)==50
        for n,folder in enumerate(folders[12:24]):
            spec=json.loads((folder/'spec.json').read_bytes())
            with gzip.open(folder/(side+'.jsonl.gz'),'rt') as f:
                trace=list(map(json.loads,f))
            with gzip.open(folder/'replay.json.gz','rt') as f:
                frames=json.load(f)['frames']
            own=5+n%5
            if len(trace)<own:
                continue
            turns=[]
            for i,row in enumerate(trace[:own]):
                ply=2*i+int(side=='black')
                assert row['move']==frames[ply+1]['move']
                turns.append(dict(views=[f[side] for f in frames[max(0,ply-1):ply+1]],
                                  bank=row['bank'],forced=row['move'] if i+1<own else '-'))
            # Referee state is used solely to check the move after the probe completes.
            board=referee.FowBoard()
            for f in frames[1:ply+1]:
                board.push(referee.chess.Move.from_uci(f['move']))
            cases.append(dict(game=spec['id'],side=side,ply=ply+1,seed=spec[side+'Seed'],turns=turns,
                              legal=sorted(m.uci() for m in referee.fow_moves(board))))
    plan=dict(id=PROBE.stem,source='Matched-v7 fixture indices 12 through 23 per seat, sorted, decision 5+index%5 if reached; no outcome used.',
        frozenExperiment='results/sketch5-v6-tactical-sampler-games-2026-11-21-v1',diagnosticCases=cases,
        design='On the faster updater alone, control, shared initial policy votes, stationary final-tree average, and both. All keep tactical 32, carried search, v7 clock and official legal move support. Votes come from distinct native boards in the same private information set before its first solver update. For final choice take the mean of completed post-expansion solve policies, restricted to actions still supported by the final policy; apply ordinary purification and use the usual single draw.',
        gates='48 fixed passes and 10 settling passes on the target, identical seed per arm. Initial requires at least two target decisions with a contested initial vote and at least two selected-move differences from control. Settled requires at least two changed moves compared with the last iterate on the exact same tree and random draw. Both eligible only if both singles pass. Linux repeats the gates before matches. A mechanism pass is not a playing result.',
        screen='For passing arms, 40 fresh blocks in both seats per arm against v7 at 180+2. Control uses the same fast engine. Lock at most one treatment with zero forfeits, at least 44/80 and at least two points ahead of control. Ties prefer initial, then settled, then both. Independently qualify a locked finalist at 120/200, lower paired 95% bound above even, positive matched field gain and fresh repeat before recommending a release.',
        preregisteredHashes={f.name:digest(f) for f in [HERE/'build.py',HERE/'policy.inc',HERE/'contract.cpp',HERE/'probe.py',HERE/'design.py']})
    if PROBE.exists():
        assert plan==json.loads(PROBE.read_bytes())
    else:
        with PROBE.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')


if __name__=='__main__':
    design()
