"""Seal fresh strength fixtures and a development-only panel of real private histories."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v7_sighting_depth.build import digest, HERE, PARENT, ROOT

JOB='sketch5-v7-sighting-matched-depth-300-2026-11-24-v1'
PLAN=openings.PLANS/(JOB+'.json')
FIRST=429120001
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import referee


def development_panel():
    cases=[]
    used=Counter()
    for folder in sorted((PARENT/'match').glob('*-score-*')):
        s=json.loads((folder/'spec.json').read_bytes())
        side=s['color']
        if used[side]>=6 or not (folder/(side+'.jsonl.gz')).exists():
            continue
        with gzip.open(folder/(side+'.jsonl.gz'),'rt') as file:
            rows=list(map(json.loads,file))
        offset=int(side=='black')
        target=next((i for i,t in enumerate(rows[:8]) if t.get('sightDirected',0)>0 and i>=2),None)
        if target is None:
            continue
        with gzip.open(folder/'replay.json.gz','rt') as file:
            frames=json.load(file)['frames']
        turns=[]
        for i,t in enumerate(rows[:target+1]):
            before=2*i+offset
            assert t['move']==frames[before+1]['move']
            turns.append(dict(views=[f[side] for f in frames[max(0,before-1):before+1]],
                              forced=t['move'] if i<target else '-',bank=t['bank']))
        # Only the final legality assertion uses this menu; never pass it to the actor.
        board=referee.FowBoard()
        for f in frames[1:before+1]:
            board.push(referee.chess.Move.from_uci(f['move']))
        legal=sorted(m.uci() for m in referee.fow_moves(board))
        assert rows[target]['move'] in legal
        cases.append(dict(game=s['id'],ply=before+1,side=side,seed=s[side+'Seed'],turns=turns,legal=legal))
        used[side]+=1
    assert used=={'white':6,'black':6}
    return cases


def register():
    p=json.loads((PARENT/'protocol.json').read_bytes())
    for name in ('allocation','interpretation','qualification'):
        p.pop(name,None)
    lines=[]
    with patch.object(openings,'TARGET',PLAN):
        for i in range(6):
            for line in openings.fresh_openings(FIRST-7000+i):
                if line not in lines:
                    lines.append(line)
    assert len(lines)>=50
    p.update(id=JOB,output='results/'+JOB,runner='benchmarks/v7_sighting_depth/study.py',
             resources=dict(p['resources'],maximumWorkers=24),openings=lines[:50],firstSeed=FIRST,
             probeSeed=FIRST+340005,bootstrapSeed=FIRST+340009,openingSeed=FIRST-7000,
             diagnosticCases=development_panel(),
             question='Do equal-depth reply values improve the allocation of search based on defender sightings?',
             design='300 mixed-order full games at 180+2 on 50 fresh opening families, both colors, identical seat seeds. Three matchups: revised versus archived one-second sighting, revised versus submitted v7, archived sighting versus submitted v7. No two-second arm. Normal search backs up deeper values; only the sighting score uses the immutable estimate at first publication. Probe diagnostic only, no extra scoring pass in timed games.',
             qualification='Before games verify all frozen files, native score/belief contract, both-color dormant parity, isolation and UCI readiness. In 12 development private transcripts require at least one corrected leaf use. Record changed defense and score disagreement on the same panel with a shadow scorer. First historical directed-search turn by turn eight from the first six eligible fixtures per color; no outcome selection or trace rerolls. Prefixes reconstructed at four rounds. Truth is used offline only to assert legality.',
             interpretation='Opening-block paired percentile 95% intervals from 20000 draws. Field nomination needs lower bound above 50% directly versus legacy, lower bound above zero for paired gain against v7, positive score versus v7 and zero forfeits across the entire panel. Preserve every started game, stop on infrastructure/provenance failure. No automatic submission.')
    for path in [*HERE.glob('*.py'),ROOT/'scripts/remote_compute.py']:
        p['hashes'][str(path.relative_to(ROOT))]=digest(path)
    for path in [PARENT/'brain',PARENT/'protocol.json',PARENT/'build.json',*(PARENT/'sources').iterdir()]:
        p['remoteHashes'][str(path.relative_to(ROOT))]=digest(path)
    if PLAN.exists():
        assert p==json.loads(PLAN.read_bytes())
    else:
        with PLAN.open('x') as f:
            json.dump(p,f,indent=2)
            f.write('\n')


if __name__=='__main__':
    register()
