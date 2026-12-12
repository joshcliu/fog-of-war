"""Freeze the guarded capacity and refinement factorial, package and opening roster."""
import json
import random
import sys
from pathlib import Path

import chess

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).parent
sys.path.insert(0,str(ROOT))
from benchmarks.v7_belief_tail import engine_study as engine

ID='sketch5-v7-cap16-search2-2026-11-23-v1'
PREVIOUS=ROOT/'benchmarks/v7_belief_tail/match-200-protocol.json'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
def read(path):return json.loads(path.read_bytes())
def new_openings():
    seen=set()
    for file in [PREVIOUS,*PLAN.parent.glob('*.json')]:
        if file==PLAN:continue
        data=read(file)
        if isinstance(data,dict):
            for k,lines in data.items():
                if k.lower().endswith('openings') and isinstance(lines,list):
                    seen.update(tuple(x[:4]) for x in lines if isinstance(x,list) and all(isinstance(m,str) for m in x))
    rng=random.Random(3470092167);out=[]
    while len(out)<32:
        board=chess.Board();line=[]
        for _ in range(4):
            choices=sorted(m.uci() for m in board.legal_moves if not board.is_capture(m) and not board.gives_check(m)
                    and board.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP)
                    and (board.piece_type_at(m.from_square)!=chess.PAWN or 0<chess.square_file(m.from_square)<7))
            move=rng.choice(choices);board.push_uci(move);line.append(move)
        if tuple(line) not in seen:seen.add(tuple(line));out.append(line)
    return out
def register():
    parent=read(PREVIOUS)
    p={k:parent[k] for k in ('release','frozenExperiment','stockfish','modelPython','reserveBrain','resources','hashes','remoteHashes')}
    def pin(path):
        rel=str(path.relative_to(ROOT));p['hashes'][rel]=engine.digest(path)
    for path in [Path(__file__),HERE/'study.py',HERE/'budget.inc',HERE/'candidate.py',ROOT/'scripts/learning/process_tree.py',
        ROOT/'benchmarks/v6_tactical_sampler/package_release.py',ROOT/'benchmarks/v6_belief_parallel/probe.cpp',
        ROOT/'benchmarks/plans/sketch5-v6-tactical-sampler-200-2026-11-21-v1.json',ROOT/'submission/tactical32/launch.py',
        ROOT/'submission/tactical32/README.md',ROOT/'scripts/remote_compute.py']:pin(path)
    if 'scripts/remote_compute.py' in p['remoteHashes']:
        p['remoteHashes']['scripts/remote_compute.py']=p['hashes']['scripts/remote_compute.py']
    for n in ['results/sketch5-v7-exact-belief-200-2026-11-23-v1/build.json','results/sketch5-v7-obscuro-response-field-2026-11-23-v1/greedy.py']:
        p['remoteHashes'][n]=engine.digest(ROOT/n)
    cases=read(ROOT/'benchmarks/v7_belief_tail/fork-protocol.json')['cases']
    probes=[v for v in cases if v['group']=='overflow'][:4]
    assert len(probes)==4
    for c in probes:engine.transcript(dict(c,turn=c['turn']+1))
    lines=new_openings()
    p.update(id=ID,output='results/'+ID,clock=[180,2],safetyOpenings=lines[:1],duelOpenings=lines[1:26],fieldOpenings=lines[26:],
        safetySeed=3470010000,duelSeed=3470020000,fieldSeed=3470030000,probeSeed=3470000100,bootstrapSeed=3470000101,
        probes=probes,arms=['fast4','wide16','long4','wideLong16'],primary='wideLong16',
        hypothesis='Delaying compression preserves compatible worlds. Additional refinement can use a healthy clock bank to solve over their tactical 32-root sample.',
        settings='All four use combined exact filtering and 262144 active/262144 additional boards after compression. Wide threshold 16000000 unique boards with estimated native peak RSS guard; ordinary 4000000. Long allowance 1+clamp((remaining after filter -30)/60,0,1) seconds on 32+ worlds. Native safety caps apply. No learned proposal in this study.',
        design='Four archived private first-overflow positions plus their next turn, 4 vs 16M. Fixed-source/package gate, frozen default-off parity and 2 live color-swapped safety games. 25 fresh opening pairs per arm against submitted v7 (200 games), paired seat and opening seeds. Hold field if combined scores <=25/50 or forfeits; otherwise six matched opening pairs against v6, Misty and greedy for combined and ordinary v7. Report paired opening Bootstrap intervals, turns, forfeits, RSS, timings. Signed transfer contrasts descriptive at six pairs.',
        gate='At least one wide replay retains over four million boards; every probe completes and logs. Stop at safety for any forfeit or 4 GiB sampled RSS in a seat. Count actual failures; stop on integrity or provenance failures. Only primary considered for future confirmation. No checkpoint promotion from this run.')
    if PLAN.exists():assert read(PLAN)==p
    else:engine.save(PLAN,p)
if __name__=='__main__':register()
