"""Both-side wire, timing, private-root and feature audit after each game."""
import math


def audit_game(plan,spec,replay,groups):
    from referee import FowBoard,observation
    from benchmarks.misty_tree_capacity.safety import audit
    from benchmarks.misty_capacity_early.terminal_review import replay_truth
    from benchmarks.misty_threat_strata.wire import FLAGS
    replay_truth(replay,spec)
    sides=[spec['color'],'black' if spec['color']=='white' else 'white']
    startup=audit(replay,dict(zip(sides,groups)),dict.fromkeys(sides,8192),spec)
    applied=complete=skipped=0;times=[]
    for role,rows in enumerate(groups):
        assert rows
        for row in rows:
            assert row['error'] is None and row['virtualBytes']==0
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert row['currentWorlds']<=262144 and len(row['roots'])<=32
            assert row['threatSamplingConfiguration']==dict(enabled=role==0,runtimeFlags=FLAGS)
            reports=row.get('threatStrata',[])
            if role:
                assert 'threatStrata' not in row
                continue
            assert len(reports)<=1
            for s in reports:
                assert s['enabled']
                if not s['applied']:
                    assert s['reason'] in ('small or nonstandard support','one-second search reserve')
                    skipped+=1;continue
                applied+=1;complete+=int(s['completed'])
                assert s['equalMarginalInclusion'] and math.isfinite(s['seconds']) and 0<=s['seconds']<=.055
                assert s['endpoint']==row['endpoint'] and s['digest']==row['digest']
                assert s['retainedWorlds']==row['currentWorlds']>=64
                assert s['proposalWorlds']==min(256,row['currentWorlds']//32*32)
                assert 0<=s['scoredWorlds']<=s['proposalWorlds']
                if s['completed']:assert s['scoredWorlds']==s['proposalWorlds']
                assert len(s['roots'])==len(set(s['roots']))==32
                if row['source'] in ('search','search_checkpoint'):assert set(s['roots'])==set(row['roots'])
                view=replay['frames'][row['ply']][sides[role]]
                for fen in s['roots']:
                    board=FowBoard(fen)
                    assert board.turn==(sides[role]=='white') and observation(board,board.turn)==view
                times.append(s['seconds'])
    return dict(passed=True,startup=startup,decisions=[len(g) for g in groups],
                emergencies=[sum(r['source']=='emergency' for r in g) for g in groups],
                applied=applied,completed=complete,skipped=skipped,maxSamplerSeconds=max(times,default=0),
                preparationOutsideClock=False,ordinaryPrivateHistory=True,
                candidateForfeits=0,parentForfeits=0,strengthEvidence=False,evidenceHost='macOS')
