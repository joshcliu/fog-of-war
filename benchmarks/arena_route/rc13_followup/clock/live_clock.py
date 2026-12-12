"""Summarize completed clock-study slots, checking each side against the referee."""
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import sys


def stage(move):
    for stop, label in ((10, '1-10'), (20, '11-20'), (30, '21-30'),
                        (45, '31-45'), (60, '46-60')):
        if move <= stop:
            return label
    return '61+'


def audit_game(directory, row):
    stem = f"{row['arm']}-{row['pair']:03d}-{row['color']}"
    game_bytes = (directory / 'games' / (stem + '.json.gz')).read_bytes()
    game = json.loads(gzip.decompress(game_bytes))
    frames = game['frames']
    if (game['timeControl'] != {'baseSeconds': 180, 'incrementSeconds': 2}
            or game['result'] != row['result'] or game['reason'] != row['reason']
            or len(frames) != row['plies'] + 1):
        raise ValueError('replay and ledger disagree')
    measurements = {}
    for side in ('candidate', 'opponent'):
        color_index = int(row['color'] == 'black') ^ int(side == 'opponent')
        path = directory / 'metrics' / (stem + '.' + side + '.jsonl')
        trace_bytes = path.read_bytes()
        trace = [json.loads(line) for line in trace_bytes.splitlines()]
        plies = range(color_index, len(frames) - 1, 2)
        if len(trace) != len(plies):
            raise ValueError(side + ' action count differs')
        per_stage = defaultdict(lambda: defaultdict(list))
        carry = []
        minimum = 180.
        for turn, (ply, entry) in enumerate(zip(plies, trace), 1):
            before, after = frames[ply:ply + 2]
            bank = before['clocks'][color_index]
            if (entry['move'] != after['move'] or entry['decision'] != turn
                    or abs(entry['bank'] - bank) > .0001):
                raise ValueError(side + ' action or clock mismatch at turn ' + str(turn))
            pre_increment = after['clocks'][color_index] - 2.
            charged = bank - pre_increment
            if charged < -.000001 or pre_increment < 0:
                raise ValueError('invalid clock on completed move')
            minimum = min(minimum, pre_increment)
            sample = per_stage[stage(turn)]
            sample['seconds'].append(charged)
            sample['beliefSeconds'].append(entry['beliefSeconds'])
            sample['iterations'].append(entry.get('iterations') or 0)
            sample['expansions'].append(entry.get('loopExpansions') or 0)
            if turn <= 26:
                if entry.get('carriedWorlds') is None and not entry.get('empty'):
                    raise ValueError(side + ' missing carry on searched position')
                on_path = (entry.get('carriedWorlds') or 0) - (entry.get('offPathWorlds') or 0)
                if not 0 <= on_path <= (entry.get('rootWorlds') or 0):
                    raise ValueError(side + ' invalid counts of surviving paths')
                carry.append([on_path, bool(entry.get('empty'))])
        final = frames[-1]['clocks'][color_index]
        if abs(final - row[side + 'Clock']) > .0001:
            raise ValueError(side + ' final clock mismatch')
        measurements[side] = dict(minimum=minimum, final=final, carry=carry, traceSha256=hashlib.sha256(trace_bytes).hexdigest(),
            phases={p:dict(turns=len(v['seconds']), totals={k:sum(values) for k,values in v.items()})
                    for p,v in per_stage.items()})
    return dict(replaySha256=hashlib.sha256(game_bytes).hexdigest(), **measurements)


def main(directory):
    rows = {}
    duplicates = 0
    for line in (directory / 'rows.jsonl').read_text().splitlines():
        row = json.loads(line)
        key = (row['arm'], row['pair'], row['color'])
        if key in rows:
            duplicates += 1
        else:
            rows[key] = row
    summaries = {}
    games = {}
    excluded = {}
    for arm in ('T2','T3'):
        selected = [r for r in rows.values() if r['arm'] == arm]
        graded = []
        for row in selected:
            key = f"{arm}-{row['pair']:03d}-{row['color']}"
            if row['failedSide'] or row['infra']:
                excluded[key] = row['reason']
                continue
            try:
                record = audit_game(directory, row)
            except (OSError, ValueError, KeyError) as exc:
                excluded[key] = str(exc)
                continue
            games[key] = record
            graded.append(record)
        summary = dict(games=len(selected), points=sum(r['points'] for r in selected if r['points'] is not None),
                       wdl=dict(Counter(r['points'] for r in selected)), aligned=len(graded),
                       failures=sum(bool(r['failedSide'] or r['infra']) for r in selected))
        for side in ('candidate','opponent'):
            if not graded:
                continue
            times = [g[side] for g in graded]
            phases = {}
            for phase in ('1-10','11-20','21-30','31-45','46-60','61+'):
                samples = [g['phases'][phase] for g in times if phase in g['phases']]
                if samples:
                    turns = sum(s['turns'] for s in samples)
                    phases[phase] = dict(turns=turns, **{k:sum(s['totals'][k] for s in samples)/turns
                                            for k in samples[0]['totals']})
            summary[side] = dict(minPreIncrement=min(g['minimum'] for g in times),
                                 minFinal=min(g['final'] for g in times),
                                 medianFinal=median(g['final'] for g in times), phases=phases)
        summaries[arm] = summary
    return dict(summaries=summaries, duplicateLedgerRows=duplicates, excluded=excluded, games=games)


if __name__ == '__main__':
    print(json.dumps(main(Path(sys.argv[1])), separators=(',',':')))
