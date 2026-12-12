"""Match audit retaining every clock/private-decision check with byte admission."""
from unittest.mock import patch
from benchmarks.misty_goal_roster import match as roster
from benchmarks.misty_validation import audit as audit_module
from benchmarks.compiled_reach.memory_protocol_audit import audit_protocol

def audit(replay,groups,game,specs,clock):
    assert game['failure'] is None and replay.get('failedSide') is None
    assert game['result']==replay['result'] in ('1-0','0-1','1/2-1/2')
    assert game['reason']==replay['reason'] and game['plies']==len(replay['frames'])-1
    expected=.5 if game['result']=='1/2-1/2' else float((game['result']=='1-0')==(game['color']=='white'))
    assert game['score']==expected
    roster.replay_truth(replay,clock)
    sides=[game['color'],'black' if game['color']=='white' else 'white']
    with patch.object(audit_module, "audit_protocol", audit_protocol):
        report=roster.audit_game(replay,dict(zip(sides,groups)),dict(zip(sides,specs)),clock)
    for rows,spec in zip(groups,specs):
        assert rows and spec['kind']=='bounded-misty'
        for row in rows:
            assert row['error'] is None and row['catastropheShortcircuit']['enabled']
            info=row.get('anytimeSearch')
            root_cap=128 if info else 32
            memory=row.get('memoryGrowth') or {}
            node_cap=(2**63-1 if memory.get('enabled') else 262144 if info and info['growth'] else 8192)
            assert len(set(row['roots']))==len(row['roots'])<=min(root_cap,row['currentWorlds'])
            assert row['treeNodes']<=node_cap and row['currentWorlds']<=262144
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
            if info:
                assert info['quickStandby'] is True
                if info['checkedMove'] is not None:
                    assert info['checkedKind'] in ('king_checked_policy','full_commit')
                assert info['nodeCeiling']==(None if memory.get('enabled') else node_cap) and info['staged']==info['growth']
                if memory.get('enabled'):
                    assert memory['samples']>0 and not memory['measurementFailed']
                    assert memory['sampledPeakRssBytes'] < memory['rssLimitBytes']
                    assert memory['sampledPeakVirtualBytes'] < memory['virtualLimitBytes']
                assert info['maxAtomicSeconds']<=.04
                if row['iterations']>0:
                    assert info['checkedMove']==row['move'] and info['checkedIterations']>=1
                    assert info['checkedEndpoint']==row['endpoint'] and info['checkedDigest']==row['digest']
                    assert not row['guardIncomplete'] or info['usedCheckedCheckpoint']
    return report

