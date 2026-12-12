"""Bounded private diagnostics; never sample, advance, evaluate or choose a move.

FOWTRACE records contain independently decodable zlib/base64 JSON. At most
2,000 bytes per turn (including the pre-turn marker), 500 turns, and 1,024
startup bytes: below the official referee's 1 MiB / 4,096-byte-line limits.
The referee retains a rolling tail, not a complete game. Omitted detail is
explicit. Full metrics remain in the existing local JSONL file.
"""
import base64
import hashlib
import json
import math
import os
import select
import sys
import time
import zlib

PREFIX = 'FOWTRACE '
TURN_BYTES = 2000
MAX_TURNS = 500
FIELDS = '''move ply decisionSeconds beliefSeconds inputClockSeconds budgetSeconds
endpoint digest snapshot generation size coverage inputWorlds currentWorlds
cursorDepth enumerationComplete batchStats schedulerServices oldestServices
droppedContinuations truncated transitions completedEndpoints source error
searchInterrupted completedPolicyRetained iterations treeNodes roots commits
guards guardIncomplete uci pid restarts stops drains pending hardKills kingGuard
completed changed reason worlds seconds counts values retainedCommitStage
retainedCommitUsed policyAction idleBeliefBudget initialWorlds initialComplete
extraSlices extraSeconds recovered finalWorlds finalComplete searchReserveSeconds
catastropheShortcircuit enabled sliceSummary count steps maxSeconds
privateObservations rootPolicy allRootsCount allRootsSha256 omitted name input
output allActionCount zeroRiskActions'''.split()
SHORT = {name: '@'+str(index) for index, name in enumerate(FIELDS)}
LONG = {value: key for key, value in SHORT.items()}


def translate(value, table):
    if isinstance(value, dict):
        return {table.get(k, k): translate(v, table) for k, v in value.items()}
    if isinstance(value, list):
        return [translate(v, table) for v in value]
    return value


def rounded(value):
    if isinstance(value, float):
        return round(value, 6) if math.isfinite(value) else str(value)
    if isinstance(value, dict):
        return {str(k): rounded(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(v) for v in value]
    return value


def line(value):
    return (PREFIX + json.dumps(rounded(value), separators=(',', ':'), ensure_ascii=True) + '\n').encode()


def detail(row, observations, policy=None):
    # These are already-computed telemetry. Removing per-slice timings avoids
    # thousands of repetitive entries on the very turns we need to diagnose.
    data = {k: v for k, v in row.items() if k not in ('slices', 'virtualBytes')}
    slices = row.get('slices', [])
    data['sliceSummary'] = dict(count=len(slices),
        steps=sum(s.get('steps', 0) for s in slices),
        seconds=sum(s.get('seconds', 0.) for s in slices),
        maxSeconds=max((s.get('seconds', 0.) for s in slices), default=0.))
    data['privateObservations'] = list(observations)
    data['rootPolicy'] = policy or {}
    roots = row.get('roots', [])
    data['allRootsCount'] = len(roots)
    data['allRootsSha256'] = hashlib.sha256(json.dumps(roots, separators=(',', ':')).encode()).hexdigest()
    data['omitted'] = ['individualSliceTimings', 'virtualBytes']
    return rounded(data)


def finish_record(row, observations, seed, index, dropped, budget, policy=None):
    data = detail(row, observations, policy)
    envelope = dict(v=1, event='decision', turn=index, seed=seed,
        ply=row.get('ply'), move=row.get('move'), source=row.get('source'),
        current=row.get('currentWorlds'), pending=row.get('inputWorlds'),
        droppedLogRecords=dropped, encoding='zlib-base64-fields-v1')

    def encode():
        raw = json.dumps(translate(data, SHORT), separators=(',', ':'), ensure_ascii=True).encode()
        return line(dict(envelope, data=base64.b64encode(zlib.compress(raw, 6)).decode()))

    encoded = encode()
    # Preserve the complete existing search roots ahead of large action tables.
    # Summaries retain every guard's input/output/completion and selected risk.
    if len(encoded) > budget:
        king = dict(data.get('kingGuard') or {})
        counts, values = king.pop('counts', {}), king.pop('values', {})
        selected = row.get('move')
        focus = {selected}
        for guard in row.get('guards', []):
            focus.update((guard.get('input'), guard.get('output')))
        focus.update(m for _, m in row.get('commits', []))
        best = sorted(counts, key=lambda m: (counts[m][1] / max(1, counts[m][0]), m))[:4]
        focus.update(best)
        king['counts'] = {m: counts[m] for m in sorted(focus - {None}) if m in counts}
        king['values'] = {m: values[m] for m in sorted(focus - {None}) if m in values}
        king['allActionCount'] = len(counts)
        king['zeroRiskActions'] = sum(v[1] == 0 for v in counts.values())
        data['kingGuard'] = king
        data['rootPolicy'] = dict(sorted(data['rootPolicy'].items(), key=lambda kv: (-kv[1], kv[0]))[:6])
        data['omitted'].extend(['nonfocusedKingActionTable', 'rootPolicyOutsideTop6'])
        encoded = encode()
    for count in (16, 8, 4, 0):
        if len(encoded) <= budget:
            break
        data['roots'] = row.get('roots', [])[:count]
        data['omitted'].append('rootsBeyond' + str(count))
        encoded = encode()
    if len(encoded) > budget:
        keys = ('move', 'ply', 'source', 'error', 'decisionSeconds', 'beliefSeconds',
                'inputClockSeconds', 'budgetSeconds', 'currentWorlds', 'inputWorlds',
                'enumerationComplete', 'truncated', 'droppedContinuations',
                'iterations', 'treeNodes', 'searchInterrupted', 'idleBeliefBudget',
                'privateObservations', 'allRootsCount', 'allRootsSha256', 'uci')
        data = {k: data[k] for k in keys if k in data}
        if data.get('error'):
            data['error'] = str(data['error'])[:256]
        data['omitted'] = ['sizeLimitedCoreOnly']
        encoded = encode()
    if len(encoded) > budget:
        # Even unexpectedly large native messages must not break play or logs.
        encoded = line(dict(envelope, encoding='none', data=None, omitted='oversizedDiagnostic'))
    assert len(encoded) <= budget and len(encoded) <= 4096
    return encoded


class Writer:
    def __init__(self, sink=None):
        self.sink = sink
        self.bytes = 0
        self.dropped = 0

    def write(self, payload):
        if len(payload) > 4096 or self.bytes + len(payload) > MAX_TURNS * TURN_BYTES + 1024:
            self.dropped += 1
            return False
        try:
            if self.sink is not None:
                self.sink.write(payload)
            else:
                # Linux pipe readiness permits an atomic <=PIPE_BUF write;
                # avoid waiting on a stalled log consumer. Do not alter the
                # shared stderr file descriptor's blocking mode.
                if not select.select([], [2], [], 0)[1]:
                    self.dropped += 1
                    return False
                if os.write(2, payload) != len(payload):
                    self.dropped += 1
                    return False
            self.bytes += len(payload)
            return True
        except OSError:
            self.dropped += 1
            return False


def install(seed, identity, sink=None):
    from benchmarks.misty_catastrophe_shortcircuit import policy
    parent = policy.Controller
    if getattr(parent, '_arena_diagnostics', False):
        raise RuntimeError('Arena logger installed twice')
    writer = Writer(sink)
    try:
        affinity = sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else None
    except OSError:
        affinity = None
    header = line(dict(v=1, event='launch', seed=seed, identity=identity,
        schema='fogitos-diagnostics-v1', maxTurnBytes=TURN_BYTES,
        retention='arena rolling tail; full local metrics unchanged',
        cpuAffinityFirst16=affinity[:16] if affinity is not None else None,
        cpuAffinityCount=len(affinity) if affinity is not None else None,
        python=sys.version.split()[0]))
    assert len(header) <= 1024
    writer.write(header)

    class LoggedController(parent):
        _arena_diagnostics = True
        _log_turn = 0

        def play(self, observations, clock, increment, fixed_iterations=None):
            self._log_turn += 1
            index = self._log_turn
            before = line(dict(v=1, event='begin', seed=seed, turn=index,
                previousPly=self.history.ply, clock=clock, increment=increment))
            if index <= MAX_TURNS:
                writer.write(before)
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if index <= MAX_TURNS:
                started = time.monotonic()
                try:
                    solution = self.strategy._engine.last_solution
                    probs = {m.uci(): p for m, p in solution.strategy_at_root.items()} if (
                        solution is not None and row.get('source') in ('search', 'search_checkpoint')) else {}
                    payload = finish_record(row, observations, seed, index, writer.dropped,
                                            TURN_BYTES-len(before), probs)
                except Exception as error:
                    payload = line(dict(v=1, event='logging_error', turn=index,
                        ply=row.get('ply'), move=row.get('move'), error=type(error).__name__))
                writer.write(payload)
                row['arenaLogging'] = dict(seconds=time.monotonic()-started,
                    stderrBytes=writer.bytes, droppedRecords=writer.dropped)
            return move, row

    policy.Controller = LoggedController
    return writer


def decode_line(text):
    if not text.startswith(PREFIX):
        return None
    record = json.loads(text[len(PREFIX):])
    if record.get('encoding') in ('zlib-base64-json', 'zlib-base64-fields-v1'):
        detail = json.loads(zlib.decompress(base64.b64decode(record.pop('data'))))
        record['detail'] = translate(detail, LONG) if record['encoding'].endswith('fields-v1') else detail
    return record
