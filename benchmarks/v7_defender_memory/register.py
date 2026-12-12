"""Seal private diagnostic inputs and a fresh, matched three-opponent field."""
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as opening
from benchmarks.v7_defender_memory.build import ROOT, PARENT, HERE, GREEDY, digest

JOB='sketch5-v7-defender-memory-depth-2026-11-24-v1'
PLAN=opening.PLANS/(JOB+'.json')
FIRST=430120001
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import referee


def cases():
    result=[]
    for side in ('white','black'):
        folders=sorted((PARENT/'match').glob('matched-v7-*'+side))
        assert len(folders)==50
        for idx,folder in enumerate(folders[:12]):
            s=json.loads((folder/'spec.json').read_bytes())
            turns_to_play=4+idx%5
            with gzip.open(folder/(side+'.jsonl.gz'),'rt') as f:
                trace=list(map(json.loads,f))
            with gzip.open(folder/'replay.json.gz','rt') as f:
                frames=json.load(f)['frames']
            if len(trace)<turns_to_play:
                continue
            before=2*(turns_to_play-1)+int(side=='black')
            turns=[]
            for i,t in enumerate(trace[:turns_to_play]):
                ply=2*i+int(side=='black')
                assert t['move']==frames[ply+1]['move']
                turns.append(dict(views=[r[side] for r in frames[max(0,ply-1):ply+1]],bank=t['bank'],
                                  forced=t['move'] if i+1<turns_to_play else '-'))
            board=referee.FowBoard()
            for fr in frames[1:before+1]:
                board.push(referee.chess.Move.from_uci(fr['move']))
            legal=sorted(m.uci() for m in referee.fow_moves(board))
            result.append(dict(game=s['id'],side=side,ply=before+1,seed=s[side+'Seed'],turns=turns,legal=legal))
    return result


def register():
    p=json.loads((PARENT/'protocol.json').read_bytes())
    with patch.object(opening,'TARGET',PLAN):
        lines=opening.fresh_openings(FIRST-900)+opening.fresh_openings(FIRST-899)
    lines=list(dict.fromkeys(map(tuple,lines)))[:20]
    assert len(lines)==20
    p.update(id=JOB,runner='benchmarks/v7_defender_memory/study.py',output='results/'+JOB,opponents=['v7','v6','greedy'],
             firstSeed=FIRST,probeSeed=FIRST+170003,bootstrapSeed=FIRST+170009,openingSeed=FIRST-900,
             openings=list(map(list,lines)),resources=dict(p['resources'],maximumWorkers=14),diagnosticCases=cases(),
             question='Do longer defender observation histories and explicit reply continuations improve points at equal time?',
             design='Four fast-updater, 32 tactical root, carry-enabled arms share the matched-depth sighting policy, group-informed sibling defense, and a two-second search target with the existing low-clock taper at 180+2. Ordinary spends residual time on native refinement. Memory conditions the price on longer feasible histories. Depth directs the sighting worker at shared best and credible alternative defenses, down to our follow-up. Both combines them. Memory maintenance is debited from search. Submitted v7 is a fifth focal seat. Matched field of 20 new openings in both colors against submitted v7, v6 and an independent greedy rules bot. Up to 600 games.',
             qualification='Native compatible-history, mass, deadline and reply contracts plus default-off parity both colors. Private diagnostic uses the lexically first 12 matched-v7 fixtures per color from the previous completed cohort, target own turn 4+(index mod 5), if reached. Four-round forced prefixes then one playing turn. Blind to winner. For memory require extensions in two decisions and a changed defender recommendation or price on at least one identical weighted panel. For depth require at least two decisions with a newly expanded complete two-candidate reply pair. Run ordinary and v7 with each passing intervention. Both requires both to pass. No replay rerolls. If neither passes stop before games.',
             interpretation='Use opening-block bootstrap 95% intervals for paired differences, equal weight to each opponent, and report per-opponent gains and factorial interaction. Both versus ordinary is the primary combined comparison. A positive lower bound versus ordinary and submitted v7 on the field, positive gain on v7 and independent opponent, and zero candidate forfeits qualifies only for independent confirmation.',
             operations='Up to 14 disjoint CPU lanes, pinned per-game UCI readiness, archived replays, clocks and resource receipts. Stop on infrastructure or provenance failure. No submission.')
    for f in [*HERE.glob('*.py'),*HERE.glob('*.inc'),HERE/'contract.cpp',ROOT/'scripts/remote_compute.py']:
        p['hashes'][str(f.relative_to(ROOT))]=digest(f)
    for f in [GREEDY,PARENT/'brain',PARENT/'protocol.json',*(PARENT/'sources').iterdir(),ROOT/p['reserveBrain']]:
        p['remoteHashes'][str(f.relative_to(ROOT))]=digest(f)
    if PLAN.exists():
        assert p==json.loads(PLAN.read_bytes())
    else:
        with PLAN.open('x') as f:
            json.dump(p,f,indent=2)
            f.write('\n')
    return PLAN


if __name__=='__main__':
    register()
