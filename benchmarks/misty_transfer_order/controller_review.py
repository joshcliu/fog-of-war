"""Review actual controller inputs, budgets, policies and closed provenance."""
import argparse
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def private_history(target, spec):
    sys.path.insert(0, str(ROOT/target['parentBuild']/'source/src'))
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory
    data = read(ROOT/spec['private'])
    history = PrivateHistory(data['side'] == 'white')
    digest = hashlib.sha256(b'uci-misty-v5').hexdigest()
    before = None
    for ply, event in enumerate(data['events'][:spec['ply']+1]):
        obs = history.accept(event['observation'])
        if ply:
            masks = [0]*12
            for square, piece in obs.visible_pieces.items():
                index = piece.piece_type-1+(0 if piece.color else 6)
                masks[index] |= 1 << square
            own = 'ownMove' in event
            move = chess.Move.from_uci(event['ownMove']) if own else None
            native_event = (own, (move.from_square, move.to_square, move.promotion or 0) if own else (0,0,0),
                int(obs.visibility_mask), masks,
                -1 if obs.own_capture_square is None else obs.own_capture_square,
                -1 if obs.opp_capture_landing_square is None else obs.opp_capture_landing_square)
            digest = hashlib.sha256(bytes.fromhex(digest)+json.dumps(native_event,separators=(',',':')).encode()).hexdigest()
        if ply == spec['ply']-2:
            before = digest
    return history, before, digest, data['side']


def row_check(target, spec, arm, value):
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    from referee import FowBoard, observation
    history, before_digest, digest, side = private_history(target, spec)
    row = value['decision']
    assert value['passed'] and value['arm'] == arm and value['case'] == spec['id']
    assert value['privateHistoryOnly'] and not value['rerooted'] and not value['strengthEvidence']
    assert value['before']['endpoint'] == spec['ply']-2 and value['before']['digest'] == before_digest
    assert row['endpoint'] == row['ply'] == row['snapshot']['endpoint'] == spec['ply']
    assert row['digest'] == row['snapshot']['digest'] == digest
    assert row['inputClockSeconds'] == spec['clock']
    clock = spec['clock']
    budget = min(max(0.,clock-min(.25,.1*clock)),min(5.,1.6+max(0.,clock-10.)/50.))
    assert abs(row['budgetSeconds']-budget) < 1e-9
    assert 0 <= row['decisionSeconds'] <= budget+.1
    assert row['decisionSeconds'] <= value['measuredTurnSeconds'] <= budget+.15
    assert row['move'] in [m.uci() for m in history.legal_moves()]
    assert 0 <= row['currentWorlds'] <= 262144 and row['treeNodes'] <= 8192
    assert len(set(row['roots'])) == len(row['roots']) <= min(32,row['currentWorlds'])
    assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
    assert row['virtualBytes'] == 0 and row['catastropheShortcircuit']['enabled']
    audit_decision(row, history.current, side)
    audit_idle(row)
    assert value['before']['ordering'][0] == value['orderingAfter'][0] == (arm == 'on')
    assert value['reorderedThisTurn'] == value['orderingAfter'][1]-value['before']['ordering'][1] >= 0
    if arm != 'on':
        assert value['orderingAfter'][1] == 0
    if row['error']:
        assert row['source'] in ('emergency','search_checkpoint')
        assert not row['error'].startswith('search integrity:')
    if row['source'] in ('search','search_checkpoint'):
        assert 0 <= value['firstCheckpointSeconds'] <= value['measuredTurnSeconds']
        assert len(row['roots']) == min(32,row['currentWorlds'])
        policy = value['fingerprint']['policy']
        assert policy and all(math.isfinite(p) and p >= 0 for p in policy.values())
        assert abs(sum(policy.values())-1.) < 1e-6
    if spec['iterations'] is not None:
        assert row['iterations'] == spec['iterations'] and not row['searchInterrupted']
        assert row['enumerationComplete'] and not row['truncated']
    for key in ('move','roots','iterations','treeNodes','endpoint','digest'):
        assert value['fingerprint'][key] == row[key]
    for fen in row['roots']:
        board = FowBoard(fen)
        assert board.turn == (side == 'white') and observation(board,side == 'white') == history.current
    return len(row['roots'])


def review(plan):
    target_path = ROOT/plan['targetProtocol']
    target = read(target_path); base = ROOT/target['output']
    assert read(base/'protocol.json') == target
    state = read(ROOT/'results/local-jobs'/target['id']/'state.json')
    progress = read(base/'progress.json'); gate = read(base/'gate.json')
    assert state['status'] == progress['status'] == 'completed' and state['returncode'] == 0
    assert progress['active'] is None and state['planSha256'] == gate['protocolSha256'] == sha(target_path)
    for path,digest in target['hashes'].items():
        assert sha(ROOT/path) == digest
    install = read(base/'installation-manifest.json')
    assert install['passed'] and install['sourceUnchanged'] and install['nativeUnchanged']
    for path,digest in install['hashes'].items():
        assert sha(ROOT/path) == digest
        part = Path(path).relative_to(target['build'])
        source = (ROOT/target['parentBuild']/part if part.parts[0]=='source'
            else ROOT/target['candidateNative']/part.relative_to('native'))
        assert sha(source) == digest
    assert read(base/'contracts/result.json')['passed']
    labels = ['contracts']; groups = []; checked = 0
    for i,spec in enumerate(target['cases']):
        arms = ('parent','off') if spec['kind']=='parity' else (('parent','on') if i%2==0 else ('on','parent'))
        values = {}
        for arm in arms:
            label=f'case-{i}-{arm}'; labels.append(label)
            folder=base/label
            value=read(folder/'result.json')
            assert read(folder/'decision.json') == value['decision']
            checked += row_check(target,spec,arm,value)
            build=target['parentBuild'] if arm=='parent' else target['build']
            assert read(folder/'runtime.json') == dict(arms=dict(combined=dict(build=build,combined=True)))
            values[arm]=value
        if spec['kind']=='parity':
            assert values['parent']['fingerprint']==values['off']['fingerprint']
            assert values['parent']['before']==values['off']['before']
        groups.append(dict(case=spec,arms=values))
    assert gate['cases']==groups and [a['id'] for a in progress['attempts']]==labels
    for a in progress['attempts']:
        assert a['status']=='completed' and a['returncode']==0 and a['error'] is None
        assert a['seconds'] <= target['processSeconds']+1 and a['peakRssBytes'] < 6*1024**3
    timed=[g for g in groups if g['case']['kind']=='timed']
    normal=[g for g in timed if g['case']['clock']==180]
    usable=all(g['arms']['on']['decision']['source'] in ('search','search_checkpoint')
        and g['arms']['on']['firstCheckpointSeconds'] is not None for g in normal)
    nonempty={a:sum(g['arms'][a]['decision']['source']=='emergency' and g['arms'][a]['decision']['currentWorlds']>0 for g in timed) for a in ('parent','on')}
    activated=sum(g['arms']['on']['reorderedThisTurn']>0 for g in timed)
    passed=usable and nonempty['on']==0 and activated==len(timed)
    assert gate['passed']==passed and gate['normalUsable']==usable and gate['activatedCases']==activated
    assert gate['nonemptyEmergencies']==nonempty and gate['timingCases']==len(timed)
    rejected=[]; spec=groups[2]['case']; value=groups[2]['arms']['on']
    for label in ('clock','budget','digest','flag','order-count','move','root','tree-cap'):
        v=deepcopy(value); row=v['decision']
        if label=='clock': row['inputClockSeconds']+=1
        elif label=='budget': row['budgetSeconds']+=1
        elif label=='digest': row['digest']='0'*64
        elif label=='flag': v['orderingAfter'][0]=False
        elif label=='order-count': v['reorderedThisTurn']+=1
        elif label=='move': row['move']='a1a1'
        elif label=='root': row['roots'][0]='8/8/8/8/8/8/8/8 w - - 0 1'
        else: row['treeNodes']=8193
        try:
            row_check(target,spec,'on',v)
        except (AssertionError,ValueError,KeyError,TypeError):
            rejected.append(label)
        else:
            raise AssertionError('Corruption accepted: '+label)
    return dict(passed=True,targetGatePassed=passed,decisions=20,privateRootsChecked=checked,
        corruptedControlsRejected=rejected,sourceAndRuntimeVerified=True,newGames=0,
        strengthEvidence=False,defaultChanged=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);args=p.parse_args()
    with locked_job(args.plan) as job:
        save(job.out/'gate.json',review(job.plan))
