"""Passive independent audit of sealed continuation artifacts; no bot execution."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]


def read(p): return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()
def digest(v): return hashlib.sha256(json.dumps(v, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def private(replay, side, ply):
    own = {}; obs = []
    for event in replay['protocol']['events']:
        if event['side'] != side or event['ply'] is None: continue
        n, text = event['ply'], event['text']
        if event['direction'] == 'input' and n <= ply and len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
            assert n == len(obs); obs.append(text)
        elif event['direction'] == 'output' and n < ply and text.startswith('move '):
            assert str(n) not in own; own[str(n)] = text[5:]
    assert len(obs) == ply+1
    return dict(observations=obs, ownMoves=own)


def rpc(actor, expected, side, seed):
    lines = [json.loads(s) for s in (actor/'private-rpc.jsonl').read_text().splitlines()]
    assert len(lines) % 2 == 0
    pairs = []
    for i in range(0, len(lines), 2):
        a, b = lines[i:i+2]
        assert a['direction'] == 'input' and b['direction'] == 'output'
        pairs.append((a['value'], b['value']))
    assert pairs[0][0] == dict(side=side) and pairs[0][1]['ready']
    assert pairs[1][0] == dict(op='restore', seconds=120., **expected)
    restored = pairs[1][1]
    assert restored['transcriptSha256'] == digest(expected) and restored['complete']
    assert restored['observation'] == expected['observations'][-1]
    assert restored['endpoint'] == restored['ply'] == len(expected['observations'])-1
    assert pairs[-1] == (dict(op='close'), dict(closed=True))
    assert read(actor/'exit.json')['returncode'] == 0
    command = read(actor/'command.json'); assert int(command[command.index('--seed')+1]) == seed
    assert read(actor/'metrics.launch.json')['seed'] == seed
    return pairs, restored


def audit(plan_path):
    plan = read(plan_path); out = ROOT/plan['output']; terminal = read(out/'terminal.json')
    sys.path[:0] = [str(ROOT/'vendor/mit-starter'), str(ROOT/plan['payload']/'runtime/site-packages')]
    from referee import FowBoard, fow_moves, observation, position_key, outcome
    assert not terminal['failed'] and terminal['provenancePassed']
    expected = read(out/'manifest.json')['hashes']
    assert read(out/'inputs-before.json') == read(out/'inputs-after.json') == expected
    for p, h in plan['hashes'].items(): assert sha(ROOT/p) == h
    assert read(out/'protocol.json') == plan and read(out/'manifest.json')['protocolSha256'] == sha(plan_path)
    lanes = read(out/'hardware.json')['lanes']; assert len(set(c for l in lanes for c in l)) == 4*len(lanes)
    attempts = read(out/'progress.json')['attempts']; assert all(a['ok'] for a in attempts)
    assert len({a['spec']['label'] for a in attempts}) == len(attempts) == 5*len(plan['cases'])
    for a in attempts:
        assert a == read(out/a['spec']['label']/'execution.json') and a['cpus'] == lanes[a['lane']]
    groups = []; turn_count = 0; sources = Counter(); wall = []; censored = 0
    for i, case in enumerate(plan['cases']):
        replay = read(ROOT/case['replay']); features = {s:private(replay, s, case['ply']) for s in ('white','black')}
        assert {s:digest(v) for s,v in features.items()} == case['privateHashes']
        rows = [json.loads(l) for l in (ROOT/case['metrics']).read_text().splitlines()]
        origin = next(r for r in rows if r['ply'] >= 24)
        assert origin['ply'] == case['ply'] and origin['search']['publishedAnalysis']['actionValues'] == case['actionValues']
        assert origin['move'] == case['actions'][0]
        alternatives = sorted((m for m in case['actionValues'] if m != origin['move']), key=lambda m:(-case['actionValues'][m],m))
        assert case['actions'][1] == alternatives[0]
        quals = []; fixed_searches = []
        for repeat in range(2):
            folder = out/f'qualification-{i}'/str(repeat); q = []
            for index, side in enumerate(('white','black')):
                pairs, restored = rpc(folder/side, features[side], side, case['qualificationSeed']+10000*index)
                q.append(restored)
                if side == case['side']:
                    assert pairs[2][0] == dict(op='play', clock=180., increment=2., iterations=16)
                    row = pairs[2][1]['row']; assert not row['searchInterrupted'] and row['source'] in ('search','book')
                    assert row['iterations'] == 16 or row['source'] == 'book'
                    assert pairs[2][1]['seconds'] <= row['budgetSeconds']+.25
                    fixed_searches.append(dict(raw=pairs[2][1].get('fixedSearch'),roots=row['roots']))
                else: assert len(pairs) == 3
            assert q[0]['pid'] != q[1]['pid']; quals.append(q)
        for index in range(2):
            for key in ('digest','worlds','legal','observation','endpoint','updates'):
                assert quals[0][index][key] == quals[1][index][key]
        assert fixed_searches[0] == fixed_searches[1]
        assert read(out/f'qualification-{i}'/'result.json')['passed']
        branch_results = []
        for j, seed in enumerate(case['rolloutSeeds']):
            for k, action in enumerate(case['actions']):
                folder = out/f'rollout-{i}-{j}-{k}'; result = read(folder/'result.json')
                assert result['passed'] and result['action'] == action and result['seed'] == seed
                assert result['frames'][0] == replay['frames'][case['ply']] | {'move':None}
                frames = {f['ply']: f for f in result['frames']}
                board = FowBoard(); repetitions = Counter({position_key(board):1})
                for frame in replay['frames'][1:case['ply']+1]:
                    assert outcome(board,repetitions) is None
                    board.push_uci(frame['move']); repetitions[position_key(board)] += 1
                for frame in result['frames'][1:]:
                    assert outcome(board,repetitions) is None
                    move = board.parse_uci(frame['move']); assert move in fow_moves(board)
                    board.push(move); repetitions[position_key(board)] += 1
                    assert len(board.move_stack) == frame['ply']
                    assert ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64)) == frame['board']
                    assert observation(board,True) == frame['white'] and observation(board,False) == frame['black']
                actual_terminal = outcome(board,repetitions)
                if result['censored']: assert actual_terminal is None
                else: assert actual_terminal == (result['result'],result['reason'])
                assert frames[case['ply']+1]['move'] == action
                clocks = list(frames[case['ply']]['clocks']); index = 0 if case['side']=='white' else 1
                clocks[index] += 2.
                assert max(abs(a-b) for a,b in zip(clocks, frames[case['ply']+1]['clocks'])) < 2e-6
                for turn in result['turns']:
                    n = turn['ply']; idx = 0 if turn['side']=='white' else 1
                    assert idx == n % 2 and turn['elapsedSeconds'] <= turn['row']['budgetSeconds']+.25
                    clocks[idx] -= turn['elapsedSeconds']; assert clocks[idx] >= 0
                    assert abs(clocks[idx]-turn['clockAfterCharge']) < 1e-5
                    clocks[idx] += 2.
                    assert max(abs(a-b) for a,b in zip(clocks, frames[n+1]['clocks'])) < 2e-5
                    assert frames[n+1]['move'] == turn['row']['move']
                    sources[turn['row']['source']] += 1; wall.append(turn['elapsedSeconds']); turn_count += 1
                for index, side in enumerate(('white','black')):
                    pairs, restored = rpc(folder/side, features[side], side, seed+10000*index)
                    sequence = pairs[2:-1]; pending = []; n = case['ply']; own = side == case['side']
                    if own:
                        assert sequence.pop(0) == (dict(op='force',move=action),dict(forced=action,ply=n))
                    expected_n = n+1; played_plies = []
                    for request, reply in sequence:
                        if request['op'] == 'observe':
                            assert set(request) == {'op','observation'}
                            assert request['observation'] == frames[expected_n][side]
                            pending.append(expected_n); expected_n += 1
                        else:
                            assert set(request) == {'op','clock','increment','iterations'} and request['op'] == 'play'
                            assert request['increment'] == 2. and request['iterations'] is None
                            ply = pending[-1]; pending.clear()
                            played_plies.append(ply)
                            assert (ply % 2 == 0) == (side == 'white') and reply['ply'] == ply
                            assert reply['observation'] == frames[ply][side] and reply['move'] == frames[ply+1]['move']
                            assert abs(request['clock']-frames[ply]['clocks'][index]) < 2e-5
                    assert expected_n == result['frames'][-1]['ply']
                    assert played_plies == [t['ply'] for t in result['turns'] if t['side']==side]
                if result['censored']:
                    assert result['result'] == '*' and result['frames'][-1]['ply'] == plan['maximumAbsolutePly']; censored += 1
                else: assert result['result'] in ('1-0','0-1','1/2-1/2')
                score = None if result['censored'] else (0.5 if result['result']=='1/2-1/2' else float((result['result']=='1-0') == (case['side']=='white')))
                branch_results.append(dict(seed=seed, action=action, score=score, reason=result['reason'],
                                           plies=result['frames'][-1]['ply']-case['ply']))
        groups.append(dict(case=case['id'], family=case['family'], originalValues={a:case['actionValues'][a] for a in case['actions']}, branches=branch_results))
    startup_events = []; startups = 0
    for path in out.rglob('startup.jsonl'):
        rows = [json.loads(s) for s in path.read_text().splitlines()]
        assert [r['event'] for r in rows] == ['queued','acquired','released']
        q, a, b = rows; assert q['at'] <= a['at'] <= b['at'] and b['error'] is None
        assert 0 <= a['slot'] < 2 and a['slot'] == b['slot']
        startup_events += [(a['at'],1), (b['at'],-1)]; startups += 1
    active = peak = 0
    for _, delta in sorted(startup_events):
        active += delta; peak = max(peak, active); assert 0 <= active <= 2
    assert active == 0 and startups == 12*len(plan['cases'])
    return dict(passed=True, groups=groups, sourcePins=len(plan['hashes']), remotePins=len(expected),
                startups=startups, maximumConcurrentStartup=peak,
                turns=turn_count, sources=dict(sources), medianTurnSeconds=statistics.median(wall) if wall else None,
                censored=censored, strengthEvidence=False, modelTrained=False,
                limitation='Small development sample; actual-world frozen-policy outcomes differ from optimal-adversary search values')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); result = audit(a.plan)
    with a.output.open('x') as f: json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='groups'}))


if __name__ == '__main__': main()
