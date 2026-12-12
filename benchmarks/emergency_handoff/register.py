"""Identify every qualifying training stream before playing continuations."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.belief_value.data import read, save, sha


def main():
    old=read(ROOT/'benchmarks/plans/sketch5-student-outcomes-2026-11-14-v1.json')
    uid='sketch5-emergency-handoff-2026-11-14-v1'
    corpus=Path('results/sketch5-private-teacher-2026-11-14-v2')
    specs=read(ROOT/corpus/'protocol.json')['games']
    sources=Counter()
    emergency_games=set()
    complete_games=set()
    rows=[]
    pins=dict(old['remoteHashes'])
    completed_turns=0
    selected=[]
    for s in specs:
        game=corpus/f"game-{s['index']:04d}"
        result=read(ROOT/game/'result.json')
        assert result['audit']['passed'] and result['spec']==s
        for name in ('white','black'):
            path=game/(name+'-private.json')
            assert sha(ROOT/path)==result['files'][path.name]
            decisions=read(ROOT/path)['decisions']
            turns=sorted((int(k),r) for k,r in decisions.items() if r['teacher'])
            sources.update(r['source'] for k,r in turns)
            em=[(k,r) for k,r in turns if r['source']=='emergency']
            if not em:
                continue
            assert all(r['move']==min(r['legal']) for k,r in em)
            emergency_games.add(s['index'])
            empty=[k for k,r in em if r['beliefSize']==0 and r['beliefComplete']]
            if not empty:
                continue
            completed_turns+=len(empty)
            complete_games.add(s['index'])
            first=empty[0]
            assert all(r['source']=='emergency' for k,r in turns if k>=first)
            rows.append(dict(split=s['split'],parent=s['index'],side=name,ply=first,emptyTurns=len(empty)))
            if s['split']=='train':
                assert s['opponent']=='selfplay'
                selected.append(rows[-1])
                for file in ('white-private.json','black-private.json','referee.json','result.json'):
                    pins[str(game/file)]=sha(ROOT/game/file)
    assert len(specs)==512 and len(selected)==13 and len({r['parent'] for r in selected})==13
    # The other splits contribute incidence counts only. No non-training branches enter this protocol.
    census=dict(games=len(specs),teacherSources=sources,gamesWithEmergency=len(emergency_games),
                gamesWithCompleteEmpty=len(complete_games),completeEmptyDecisions=completed_turns,
                completeEmptyStreams=Counter(x['split'] for x in rows))
    cases=[]
    for parent in selected:
        for rep in range(2):
            for arm in ('lexical','capture','student'):
                cases.append(dict(parent=parent['parent'],side=parent['side'],ply=parent['ply'],
                                  repeat=rep,seed=2111430000+parent['parent']*10+rep,arm=arm))
    random.Random(2111439999).shuffle(cases)
    for i,c in enumerate(cases):
        c['index']=i
    sources=[n for n in old['hashes'] if n.startswith(('vendor/','research/selfplay/','benchmarks/continuation_value/',
        'benchmarks/continual_search/startup_admission','benchmarks/belief_value/data','benchmarks/compute_slot',
        'benchmarks/private_teacher/collect','scripts/remote_worker','scripts/remote_compute','scripts/learning/process_tree'))]
    sources.extend(['benchmarks/emergency_handoff/'+n+'.py' for n in ('register','continuation','study','contracts','review')])
    sources+=['scripts/learning/emergency_handoff_worker.py','scripts/remote_emergency_handoff.py']
    plan=dict(id=uid,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
              output='results/'+uid,corpus=str(corpus),runner='benchmarks/emergency_handoff/study.py',
              **{k:old[k] for k in ('resourceProfile','nativePython','python','payload','model')},
              remoteHashes=pins,hashes={n:sha(ROOT/n) for n in sources},resources={'maximumWorkers':24},
              gpus=[],wallSeconds=3600,branchWallSeconds=600,maxSuffixPlies=384,census=census,branches=cases,
              hypothesis='After completed-empty filtering a rules policy or frozen private student can finish better than the submitted lexical rule.',
              controls='Cold reconstruct the frozen opponent on private observations and own moves, with a shared seed in each triplet. Rebuilt opponent search memory and seed may differ from archived play. Use archived clocks and normal timed search. Charge prefix encoding to the handoff arm. No board truth in player.',
              selection='Require equal positive restored opponent world counts and update histories per matched triplet. A cold-empty opponent is recorded and ineligible; assess only parents complete in both repeats. At least 10 of 13 complete parents, no mismatched restores, failures, clock forfeits or censors, both repeat margins >=0, average paired points advantage >=0.125. Choose highest qualifying mean margin, ties to capture. Development only.',
              next='Only a pass merits fresh exhaustion-bearing validation with independent parents, then fresh balanced whole-game safety and strength comparisons. No automatic release.')
    save(ROOT/('benchmarks/plans/'+uid+'.json'),plan)
    print(json.dumps(census))


if __name__=='__main__':
    main()
