"""Register fresh opening families, outcomes, resources and immutable inputs before dispatch."""
import json
from collections import defaultdict
from pathlib import Path
import random
import sys
import chess
from build import ROOT, HERE, BASE, engine
from benchmarks.v7_parent_priority import register as parent
from benchmarks.v7_belief_tail import register_match as previous

ID='sketch5-v7-group-scheduler-overnight-2026-11-23-v1'
plans=ROOT/'benchmarks/plans'
target=plans/(ID+'.json')
def read(path):return json.loads(path.read_bytes())

def openings(used):
    rng=random.Random(37641731);chosen=[]
    while len(chosen)<4+25+50+16+16:
        b=chess.Board();line=[]
        for step in range(4):
            moves=sorted(m.uci() for m in b.legal_moves if not b.is_capture(m) and not b.gives_check(m)
                    and b.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP)
                    and (b.piece_type_at(m.from_square)!=chess.PAWN or 0<chess.square_file(m.from_square)<7))
            u=rng.choice(moves);b.push_uci(u);line.append(u)
        if tuple(line) not in used:used.add(tuple(line));chosen.append(line)
    return chosen

def main():
    base=read(plans/'sketch5-v7-cap16-search2-2026-11-23-v1.json')
    p={k:base[k] for k in ('release','frozenExperiment','stockfish','modelPython','reserveBrain','resources','hashes','remoteHashes','clock')}
    for path in [HERE/n for n in ('register.py','study.py','build.py','group.hpp','overlap.inc','probe.cpp')]+[
        ROOT/'benchmarks/v7_parent_priority'/n for n in ('probe.cpp','register.py','study.py')]:
        p['hashes'][str(path.relative_to(ROOT))]=engine.digest(path)
    receipt=read(BASE/'build.json')
    for name,digest in receipt['sources'].items():p['remoteHashes'][str((BASE/'sources'/name).relative_to(ROOT))]=digest
    p['remoteHashes'][str((BASE/'build.json').relative_to(ROOT))]=engine.digest(BASE/'build.json')
    first=read(plans/'sketch5-v7-parent-priority-2026-11-23-v1.json')
    second=read(plans/'sketch5-v7-parent-ranking-2026-11-23-v1.json')
    seen={tuple(c['opening']) for data in (first['cohorts'],second['panels']) for panel in data.values() for c in panel}
    external,native=defaultdict(list),defaultdict(list)
    for job in ('sketch5-v7-hidden-mobility-2026-11-22-v2','sketch5-v7-pressure-gate-2026-11-22-v1'):
        for group,rivals in ((external,{'misty','greedy'}),(native,{'v6','v7'})):
            for k,vals in parent.collect(job,'match',True,rivals).items():group[k].extend(vals)
    test=parent.choose(external,8,seen)+parent.choose(native,8,seen)
    for plan in [*plans.glob('*.json'),ROOT/'benchmarks/v7_belief_tail/match-200-protocol.json']:
        if plan==target:continue
        d=read(plan)
        if isinstance(d,dict):
            for k,items in d.items():
                if 'openings' in k.lower() and isinstance(items,list):
                    seen.update(tuple(x[:4]) for x in items if isinstance(x,list) and all(isinstance(z,str) for z in x))
    lines=openings(seen)
    p.update(id=ID,output='results/'+ID,training=first['cohorts']['train'],diagnostic=test,
        safetyOpenings=lines[:4],screenOpenings=lines[4:29],confirmOpenings=lines[29:79],fieldOpenings=lines[79:95],replicationOpenings=lines[95:111],
        safetySeed=3491100000,screenSeed=3491200000,confirmSeed=3491500000,fieldSeed=3491800000,replicationSeed=3492100000,
        probeSeed=3491000701,bootstrapSeed=3491008121,fieldOpponents=['v7','v6','misty','greedy'],
        hypothesis='Start the carried search on a diverse legal sample while independently finishing the complete canonical belief update. Compare uniform, observation-explanation ordering and learned group priorities, all with the same fixed v7 clock/refinement and two minimum fresh witnesses on overlap.',
        fit='40 existing prespecified v7 midgame training origins. Sample up to 1536 parents per origin. Reward presence of an exactly private-compatible continuation through the next decision plus 0.5 for such a continuation exposing own rook, queen or king after the recorded choice. Fit smoothed bin means on explanation geometry, recent enemy sightings and king neighbourhood. Only private past/current view plus a hypothetical parent are scorer inputs. All training sources receive equal total weight. No opening imitation, oracle features, parameter selection or refits.',
        policy='No destructive pruning: preserve the entire v7 canonical update including frozen compression and reserve. On a final enemy observation with >=65536 input parents, bank >=8s and spare turn time, spend up to 12ms surveying <=4096 parents, return <=512 distinct fully verified children. Group by required visible origins/destinations and victim, plus coarse tactical context. Reserve a quarter of queue slots for uniform and a quarter for potential royal-pressure groups; weighted order gets the other half (all uniform in the uniform control). With >=32 available, solve against the preview while canonical fb_observe runs asynchronously, join before publishing, keep carried tree. Otherwise search the canonical pool normally. Readiness/elapsed include real inference time. Search decisions from a sampled board do not imply it is the unique true board.',
        gates='16 opening-disjoint midgame replay controls including 8 independent-family origins. Each arm must supply >=32 verified children within the budget on at least 8 origins (12ms target, p95 wall tolerance 30ms), and lose at most two current/next local royal-attack profiles or nonempty next pools versus uniform. Then frozen default-off parity, protected archive wire checks, and eight color-balanced safety games per passing arm with activation and zero forfeits. Run all eligible 50-game screens on identical fresh openings. Minimum 30/50 and zero forfeits. Choose one by total points, ties learned then geometry then uniform. Require >=60/100 and paired 95% lower >50% on fresh confirmation. Then two fresh separate 16-pair panels per rival, head-to-head v7, v6, held-out Rust Misty and rules baseline, with ordinary v7 in matched seats against the same field. Each field needs positive paired lower bound and nonnegative mean gains against each rival with zero forfeits. Preserve failed arms, hashes and outcomes. Never auto-submit. No statistical claim for exploratory screen.',
        checkpoints='Always save a runnable, labeled research archive for the learned bot after code/parity gates; freeze an evidence-backed winner only on the separately defined playing gates.')
    for f,h in p['hashes'].items():
        if engine.digest(ROOT/f)!=h:raise RuntimeError('Source differs: '+f)
    body=json.dumps(p,indent=2)+'\n'
    if target.exists():assert target.read_text()==body
    else:target.write_text(body)
    print(ID,len(lines),len(test),len(p['hashes']))

if __name__=='__main__':main()
