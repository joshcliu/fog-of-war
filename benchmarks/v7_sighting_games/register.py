from pathlib import Path
import json
from unittest.mock import patch
from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v7_sighting_games.build import ROOT,HERE,PARENT,digest

JOB='sketch5-v7-reveal-and-sighting-300-2026-11-24-v1'
TARGET=openings.PLANS/(JOB+'.json')
FIRST=4237240001

def register():
    parent=openings.PLANS/'sketch5-v7-fresh-root-grid-2026-11-23-v1.json'
    p=json.loads(parent.read_bytes())
    for k in ('floors','intervention','interpretation','design','operations','qualification'):
        p.pop(k,None)
    ref=ROOT/'benchmarks'
    inputs=[parent,ref/'v7_deferred_reveal/family.hpp',ref/'v7_fresh_grid/study.py',
            ref/'v7_belief_tail/rematch.py',ref/'v7_belief_tail/head_to_head.py',
            ref/'v7_belief_tail/engine_study.py',ref/'v7_move_disclosure/score.py',
            *[x for x in HERE.iterdir() if x.suffix in {'.py','.cpp','.inc','.hpp'}]]
    for path in inputs:
        p['hashes'][str(path.relative_to(ROOT))]=digest(path)
    for path in [PARENT/'build.json',*(PARENT/'sources').iterdir()]:
        if path.is_file():
            p['remoteHashes'][str(path.relative_to(ROOT))]=digest(path)
    lines=[]
    with patch.object(openings,'TARGET',TARGET):
        for i in range(10):
            for line in openings.fresh_openings(FIRST-3000+i):
                if line not in lines:
                    lines.append(line)
    assert len(lines)>=100
    p.update(id=JOB,output='results/'+JOB,runner='benchmarks/v7_sighting_games/study.py',
             openings=lines[:100],firstSeed=FIRST,probeSeed=FIRST+200025,bootstrapSeed=FIRST+300003,
             openingSeed=FIRST-3000,
             question='What does the faster updater with reveal-square prefilter score against frozen v7, and does allocating one expansion worker using the decision value of opponent sightings improve it?',
             design='Filter 100 games on blocks 1-50, score 200 games on blocks 1-100. Every opening is played in both colors against the frozen submitted v7 worker and original tactical sampler. Same seat seeds on the 100 shared fixtures, same 180+2 clock, ordinary 32-root policy and native 1s search allowance. Shuffle the combined 300 fixtures.',
             filter='Apply the necessary-square prefilter only on changed opponent diagrams, before constructing a child. Preserve unique full states, insertion order, generation counts, deadline checks and the original ranked active/reserve cap. No deferred boards.',
             allocation='On one worker, once per live search from 20% to 70% of native refinement, inspect the two highest native-utility moves if within 0.12. Systematically sample up to twelve weighted roots. Supply action likelihood from the native strategy conditional on this pair with a 25% uniform mixture. Use simulated defender observations and its own moves since the start of each retained path, requiring two prior plies unless anchored at game start. Missing earlier past is approximated by this suffix; separate different starts. Give zero credit to unsupported mass. Expand missing matched reply tables in the first 60% of the window. Compute common vs sighting-conditioned best reply on the same legal menu at matched static leaf depth, average exact maximizing ties. When weighted signed costs differ, deepen the informed and shared responses plus the alternative on the same world, prioritizing expected absolute reply change. All costs are charged to live clock. Return to ordinary expansion for remaining time. Native CFR, terminal values and final move policy decide. The filter-only arm spends the full same allowance on ordinary search. This tests the complete paired probing and allocation package.',
             qualification='Pin source, model and opponents. Exercise native scoring contracts, exact pool including overflow/reserve and deadline bookkeeping. Require Linux both-color dormant fixed-round parity, lane isolation, Stockfish readiness, and verified traces. Record every started fixture once.',
             interpretation='Complete all arms. Estimate score vs v7 per opening block and paired score minus filter on the shared first fifty blocks with 20k paired bootstrap replicates. Report activation, budget, forfeits and colors. Nominate score for independent field test only with positive lower bounds vs v7 and filter, actual score-directed expansions and zero forfeits. Report sparse activation as an exposure limitation. No submission.')
    if TARGET.exists():
        assert json.loads(TARGET.read_bytes())==p
    else:
        with TARGET.open('x') as f:
            json.dump(p,f,indent=2);f.write('\n')

if __name__=='__main__':
    register()
