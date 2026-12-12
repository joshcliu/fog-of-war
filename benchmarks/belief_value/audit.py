"""Passive checks of private telemetry and frozen-population games."""
from collections import Counter
import hashlib
import json
import math
import random


def private_record(record, row, view, side):
    from referee import FowBoard, observation, fow_moves
    assert record['version'] == 1 and record['side'] == side
    assert record['observation'] == view and record['selected'] == row['move']
    assert record['ply'] == row['ply'] and record['snapshot'] == row['snapshot']
    assert record['stateUnchanged'] and row['beliefLogging']['stateUnchanged']
    assert record['selected'] in record['legal']
    indices = record['indices']; boards = record['boards']; n = record['population']
    assert len(indices) == len(boards) == min(256, n)
    assert len(set(indices)) == len(indices) and all(0 <= i < n for i in indices)
    from benchmarks.belief_value.telemetry import digest
    expected = random.Random(int(digest(record['samplingKey']), 16)).sample(range(n), min(256, n))
    assert indices == expected and record['samplingKey']['digest'] == row['digest']
    assert record['samplingKey']['seed'] == record['seed']
    assert record['samplingKey']['side'] == (side == 'white')
    assert record['currentEndpoint'] == (row['snapshot']['endpoint'] == row['ply']
                                        and row['snapshot']['digest'] == row['digest'])
    if record['currentEndpoint']:
        assert n == row['currentWorlds']
    else:
        assert not n
    for fen in boards:
        b = FowBoard(fen)
        assert b.turn == (side == 'white')
        assert observation(b, b.turn) == view, 'Sample contradicts current private view'
        assert sorted(m.uci() for m in fow_moves(b)) == record['legal']
    raw = record['rawSearch']
    assert (raw is not None) == (row['source'] in ('search', 'search_checkpoint'))
    if raw is not None:
        assert raw['iterations'] == row['iterations'] and record['searchedBoards'] == row['roots']
        assert math.isfinite(raw['value']) and abs(raw['value']) <= 1.000001
        assert all(math.isfinite(p) and p >= 0 for p in raw['policy'].values())
        assert abs(sum(raw['policy'].values())-1) < 1e-8
    assert row['beliefLogging']['seconds'] <= .05, 'Logging exceeded 50ms budget'


def game(replay, metrics, private, kinds, plan, smoke=False):
    from referee import FowBoard, fow_moves, observation, position_key, outcome
    from benchmarks.misty_soft_selection.startup_contract import audit_startup
    from benchmarks.three_bot_comparison.match import audit_completeness
    assert replay['result'] in ('1-0', '0-1', '1/2-1/2')
    assert not replay.get('failedSide') and not replay.get('warnings')
    assert not replay['protocol'].get('truncated')
    assert not audit_completeness(replay, metrics)
    assert replay['timeControl'] == dict(baseSeconds=180., incrementSeconds=2.)
    startup = audit_startup(replay)
    frames = replay['frames']; b = FowBoard(); reps = Counter({position_key(b): 1}); boards = []
    for ply, frame in enumerate(frames):
        if ply:
            assert outcome(b, reps) is None
            move = b.parse_uci(frame['move']); assert move in fow_moves(b)
            b.push(move); reps[position_key(b)] += 1
        assert frame['ply'] == ply
        assert frame['board'] == ''.join(b.piece_at(s).symbol() if b.piece_at(s) else '-' for s in range(64))
        assert frame['white'] == observation(b, True) and frame['black'] == observation(b, False)
        boards.append(b.copy())
    censored = replay['reason'] == 'Move limit reached'
    if censored:
        assert len(frames)-1 == (plan['smokeMaxPlies'] if smoke else plan['maximumAbsolutePly'])
    else:
        assert outcome(b, reps) == (replay['result'], replay['reason'])
    wire = {}; private_wire = {}
    for event in replay['protocol']['events']:
        if event['direction'] != 'input': continue
        text = event['text']; key = (event['side'], event['ply'])
        if len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
            assert key not in private_wire and text == frames[event['ply']][event['side']]
            private_wire[key] = text
        else:
            try: number = float(text)
            except ValueError: continue
            assert key not in wire; wire[key] = number
    counts = {}; logging = []; truth_counts = []
    for index, side in enumerate(('white', 'black')):
        turns = list(range(index, len(frames)-1, 2)); rows = metrics[side]
        assert len(rows) == len(turns)
        logged = kinds[side] == 'v5'
        if logged: assert len(private[side]) == len(turns)
        previous = -1
        for i, (row, ply) in enumerate(zip(rows, turns)):
            frame, after = frames[ply:ply+2]
            assert row['move'] == after['move']
            clock = frame['clocks'][index]; charged = clock+2.-after['clocks'][index]
            assert 0 <= charged and after['clocks'][index] > 0
            assert after['clocks'][1-index] == frame['clocks'][1-index]
            assert math.isclose(wire[side, ply], clock, abs_tol=2e-6)
            if not logged: continue
            assert math.isclose(row['inputClockSeconds'], clock, abs_tol=2e-6)
            assert row['ply'] == ply and not str(row.get('error') or '').startswith('search integrity:')
            assert row['includingLoggingSeconds'] <= row['budgetSeconds']+.25
            assert -.02 <= charged-row['includingLoggingSeconds'] <= 2.
            record = private[side][i]
            private_record(record, row, frame[side], side)
            expected = [private_wire[side, j] for j in range(previous+1, ply+1)]
            assert record['privateInputs'] == expected
            assert record['legal'] == sorted(m.uci() for m in fow_moves(boards[ply]))
            previous = ply; logging.append(row['beliefLogging']['seconds'])
            # Truth is audit-only, never copied to private feature records.
            physical = ' '.join(boards[ply].fen(en_passant='fen').split()[:4])
            truth_counts.append(any(' '.join(f.split()[:4]) == physical for f in record['boards']))
        counts[side] = dict(decisions=len(rows), sources=dict(Counter(r.get('source', 'native') for r in rows)))
    return dict(passed=True, censored=censored, startup=startup, decisions=counts,
                loggedDecisions=len(logging), maxLoggingSeconds=max(logging, default=0.),
                sampledTruthPresent=sum(truth_counts), truthAuditedAfterPlayOnly=True)


def check_hashes(path, metrics):
    records = []
    for line, row in zip(path.read_text().splitlines(), metrics, strict=True):
        assert hashlib.sha256(line.encode()).hexdigest() == row['beliefLogging']['privateSha256']
        records.append(json.loads(line))
    return records
