"""Version-specific telemetry audit and private-wire clock safety."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
from benchmarks.misty_reachability.local import save


def audit_sampling(row,history,side):
    from referee import FowBoard,fow_moves,observation
    events=row['balancedRoots'];assert isinstance(events,list) and len(events)<=1
    if row['source'].startswith('search'):assert len(events)==1
    for event in events:
        assert event['enabled'] and event['version']==2 and isinstance(event['applied'],bool)
        if event['fallbackSource']=='same proposal pool':
            assert event['branchChosenBeforeRootDraw']
            assert event['endpoint']==row['endpoint'] and event['digest']==row['digest']
            assert event['generation']==row['snapshot']['generation']
            assert 64<=event['poolWorlds']<=256 and event['poolWorlds']%32==0
            assert event['poolWorlds']<=row['currentWorlds']==event['retainedWorlds']
            assert len(event['poolSha256'])==64
            if row['source'].startswith('search'):
                assert 0<=event['seconds']<=.30
                assert len(set(row['roots']))==len(row['roots'])==32
            if event['applied']:
                assert event['equalRootWeights'] and event['stratumSamples']==[8]*4
                assert event['stratumSizes']==[event['poolWorlds']//4]*4
                assert event['reason']=='complete equal-size strata'
            elif 'seconds' in event:
                assert event['reason']=='proposal deadline; uniform roots from same pool'
            else:
                # A whole-turn failure can interrupt preparation before the
                # proposal hook returns. Do not label that a completed draw.
                assert row['source']=='emergency' and row['error'] and not row['roots']
                assert event['reason']=='small or nonstandard sample'
        else:
            assert event['fallbackSource']=='original uniform' and not event['applied']
            assert event['reason'] in ('small or nonstandard sample','search reserve','single legal action')
    legal={m.uci() for m in history.legal_moves()}
    for fen in row['roots']:
        board=FowBoard(fen)
        assert board.turn==side and observation(board,side)==history.current
        assert {m.uci() for m in fow_moves(board)}==legal
    return sum(e['applied'] for e in events)


def wire(plan,spec,stockfish,out):
    from referee import run_match
    from benchmarks.misty_v1_opponents.match import audit_protocol
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_soft_selection.guard_contract import audit_row
    from benchmarks.misty_bridge.adapter import PrivateHistory
    seed,color=spec['seed'],spec['color'];paths=[out/'candidate.jsonl',out/'parent.jsonl'];commands=[]
    for i,kind in enumerate(['candidate','parent']):
        if sys.platform=='darwin':entry=[str(ROOT/'benchmarks/misty_balanced_roots_v2/wire_adapter.py'),'--entrypoint',kind]
        else:entry=[str(ROOT/('benchmarks/misty_balanced_roots_v2/adapter.py' if i==0 else 'benchmarks/misty_idle_budget/adapter.py'))]
        commands.append([sys.executable,*entry,*plan['parentFlags'],*(['--balanced-search-roots-v2'] if i==0 else []),
            '--seed',str(seed+i*1000000),'--stockfish',stockfish,'--metrics',str(paths[i])])
    ordered=commands if color=='white' else commands[::-1];save(out/'commands.json',ordered)
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies']);save(out/'replay.json',replay)
    audit=dict(passed=False,strengthEvidence=False,seed=seed,color=color)
    try:
        assert replay['result']!='*' and not replay.get('failedSide'),replay['reason']
        rows=[[json.loads(line) for line in p.read_text().splitlines()] for p in paths]
        sides=[color,'black' if color=='white' else 'white']
        audit['protocol']=audit_protocol(replay,dict(zip(sides,rows)),{s:'bounded-misty' for s in sides},spec)
        applied=events=0
        for index,group in enumerate(rows):
            history=PrivateHistory(sides[index]=='white');seen=-1
            for row in group:
                while seen<row['ply']:
                    seen+=1;history.accept(replay['frames'][seen][sides[index]])
                audit_idle(row)
                if row['source']!='book':audit_row(row)
                if index==0:
                    applied+=audit_sampling(row,history,sides[index]=='white');events+=len(row['balancedRoots'])
                else:assert 'balancedRoots' not in row
        audit.update(passed=True,plies=len(replay['frames'])-1,result=replay['result'],reason=replay['reason'],
            candidateDecisions=len(rows[0]),samplerCalls=events,applied=applied,
            candidateEmergencyDecisions=sum(r['source']=='emergency' for r in rows[0]),
            parentEmergencyDecisions=sum(r['source']=='emergency' for r in rows[1]))
    except BaseException as error:
        audit['error']=repr(error);raise
    finally:save(out/'audit.json',audit)
    return audit
