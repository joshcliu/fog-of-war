# V2: capture every private decision, including early-ending games. V1 is preserved.
"""Post-game audit and a private-only export; never supplies truth to decisions."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def export_stream(replay_path, side, rows, output):
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    wire, own = private_fixture(replay_path, side)
    queries, targets = [], []
    for row in rows:
        if 'privatePriorSample' not in row:
            continue
        ply = row['ply']; sample = row['privatePriorSample']
        assert own[ply] == row['move']
        prefix = [wire[i] for i in range(min(ply+1, max(wire))+1)]
        key = f'{side}-{ply}'
        queries.append(dict(id=key, decisionPly=ply, color=side, ownMove=row['move'],
            observations=prefix, roots=sample['roots'], snapshot=sample['snapshot'],
            ownPostAvailable=ply+1 in wire, source=row['source']))
        # Kept in a different file so a later forecasting worker only opens queries.
        targets.append(dict(id=key, observation=wire.get(ply+2), censored=ply+2 not in wire))
    for name, value in [('queries', queries), ('targets', targets)]:
        (output/f'{side}-{name}.json').write_text(json.dumps(value, indent=2)+'\n')
    return dict(side=side, queries=len(queries), targetObservations=sum(not t['censored'] for t in targets),
                emptySamples=sum(not q['roots'] for q in queries),
                inputSha256=hashlib.sha256((output/f'{side}-queries.json').read_bytes()).hexdigest(),
                targetsSha256=hashlib.sha256((output/f'{side}-targets.json').read_bytes()).hexdigest())


def audit(plan, spec, out, side_roles):
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_capacity_early.terminal_review import replay_truth
    from benchmarks.misty_tree_capacity.safety import audit as wire_audit
    from benchmarks.private_move_prior.collection_wire_v2 import FLAGS, scheduled
    replay = read(out/'replay.json')
    groups = {side: [json.loads(line) for line in (out/(role+'.jsonl')).read_text().splitlines()]
              for side, role in side_roles.items()}
    replay_truth(replay, spec)
    startup = wire_audit(replay, groups, dict.fromkeys(groups, 8192), spec)
    streams = []; samples = []; emergencies = 0
    for side, rows in groups.items():
        role = side_roles[side]; identity = read(out/(role+'-identity.json'))
        assert identity['runtimeFlags'] == FLAGS and identity['fixedIterations'] == 8
        assert identity['learnedModelCalls'] == 0 and not identity['defaultChanged']
        for path, digest in identity['hashes'].items():
            assert plan['hashes'][path] == digest == hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
        history = PrivateHistory(side == 'white'); seen = -1
        for row in rows:
            ply = row['ply']; before, after = replay['frames'][ply:ply+2]
            while seen < ply:
                seen += 1; history.accept(replay['frames'][seen][side])
            assert row['error'] is None and row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert row['currentWorlds'] <= 262144 and len(row['roots']) <= 32
            assert row['virtualBytes'] == 0
            assert 0 <= row['iterations'] <= 8
            config = row['privatePriorCollection']
            assert config['enabled'] and config['fixedIterations'] == 8 and config['runtimeFlags'] == FLAGS
            assert config['modelCalls'] == 0
            charged = before['clocks'][ply % 2]+spec['increment']-after['clocks'][ply % 2]
            assert row['decisionSeconds'] <= config['totalSeconds'] <= charged+.002
            assert config['totalSeconds'] <= row['budgetSeconds']+.2
            assert ('privatePriorSample' in row) == scheduled(ply, side == 'white')
            emergencies += row['source'] == 'emergency'
            if 'privatePriorSample' not in row:
                continue
            sample = row['privatePriorSample']; samples.append(sample)
            assert sample['snapshot'] == row['snapshot']
            assert sample['independentRandomness'] and sample['stateUnchanged'] and sample['decisionAlreadyChosen']
            assert 0 <= sample['seconds'] <= .1
            assert len(sample['roots']) == len(set(sample['roots'])) == min(256, row['currentWorlds'])
            legal = {m.uci() for m in history.legal_moves()}
            for fen in sample['roots']:
                board = FowBoard(fen)
                assert board.turn == (side == 'white') and observation(board, board.turn) == history.current
                assert {m.uci() for m in fow_moves(board)} == legal
        streams.append(export_stream(out/'replay.json', side, rows, out))
    return dict(passed=True, startup=startup, streams=streams, decisions=sum(map(len, groups.values())),
                emergencies=emergencies, snapshots=len(samples), maxSamplingSeconds=max((s['seconds'] for s in samples), default=0),
                learnedModelCalls=0, privateInputsOnly=True, strengthEvidence=False,
                limitation='Collector costs are charged to clocks. Fixed-work decision parity does not imply whole-game timing parity.')
