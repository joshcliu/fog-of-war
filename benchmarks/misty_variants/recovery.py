"""Opt-in Misty recovery controller. Default invocation delegates unchanged.

Native calls are interruptible at the process boundary. A killed worker and its
partially updated belief are discarded; only a complete current snapshot can
initialize a replacement. Workers run sequentially on the same pinned CPU lane.
"""
import argparse
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.misty_variants.recovery_worker import history_key


class WorkerTimeout(TimeoutError):
    pass


class WorkerError(RuntimeError):
    pass


class ProcessWorker:
    def __init__(self, command, stderr, deadline):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=stderr, start_new_session=True, bufsize=0)
        self.buffer = b''
        self.closed = False
        os.set_blocking(self.process.stdin.fileno(), False)
        os.set_blocking(self.process.stdout.fileno(), False)
        try:
            ready = self._exchange(None, deadline)
            if not ready.get('ready'):
                raise WorkerError('Missing worker readiness')
        except BaseException:
            self.close()
            raise

    def _exchange(self, request, deadline, progress=None):
        pending = memoryview(b'' if request is None else
                             (json.dumps(request, separators=(',', ':'))+'\n').encode())
        with selectors.DefaultSelector() as sel:
            sel.register(self.process.stdout, selectors.EVENT_READ)
            if pending:
                sel.register(self.process.stdin, selectors.EVENT_WRITE)
            while True:
                if time.monotonic() >= deadline:
                    raise WorkerTimeout('Worker exceeded its phase deadline')
                while b'\n' in self.buffer:
                    line, self.buffer = self.buffer.split(b'\n', 1)
                    response = json.loads(line)
                    if response.get('progress'):
                        if progress: progress(response)
                        continue
                    return response
                left = deadline-time.monotonic()
                if left <= 0:
                    raise WorkerTimeout('Worker exceeded its phase deadline')
                for key, mask in sel.select(left):
                    if mask & selectors.EVENT_WRITE:
                        n = os.write(key.fd, pending[:8192])
                        pending = pending[n:]
                        if not pending:
                            sel.unregister(self.process.stdin)
                    if mask & selectors.EVENT_READ:
                        chunk = os.read(key.fd, 65536)
                        if not chunk:
                            raise WorkerError('Worker exited without a complete response')
                        self.buffer += chunk
                        if len(self.buffer) > 8*1024*1024:
                            raise WorkerError('Worker response exceeds bounded snapshot size')

    def rpc(self, request, deadline, progress=None):
        try:
            reply = self._exchange(request, deadline, progress)
            if not reply.get('ok'):
                raise WorkerError(reply.get('error', 'Worker failed'))
            return reply['result']
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.closed: return
        self.closed = True
        try: os.killpg(self.process.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        # Never spend a new unbounded wait inside the player's clock.
        try: self.process.wait(timeout=.02)
        except subprocess.TimeoutExpired: pass
        self.process.stdin.close()
        self.process.stdout.close()


def turn_allowance(remaining, increment):
    return max(0., min(5., .5*increment + max(0., remaining-3.)/40., remaining-.15))


class RecoveryController:
    def __init__(self, side, seed, stockfish, stderr, startup_seconds=30):
        self.side, self.seed, self.stockfish, self.stderr = side, seed, str(stockfish), stderr
        self.main = self.backup = None
        self.main_state = dict(size=1, endpoint=-1, valid=True)
        self.events = []
        self.rate = 6e-6
        self.recoveries = 0
        try:
            self.main = self.spawn('main', time.monotonic()+startup_seconds)
            self.backup = self.spawn('backup', time.monotonic()+startup_seconds)
        except BaseException:
            self.close()
            raise

    def spawn(self, role, deadline):
        command = [sys.executable, str(Path(__file__).with_name('recovery_worker.py')),
                   '--role', role, '--side', 'white' if self.side else 'black',
                   '--seed', str(self.seed), '--stockfish', self.stockfish]
        return ProcessWorker(command, self.stderr, deadline)

    def close(self):
        for w in (self.main, self.backup):
            if w: w.close()

    def current(self, state):
        return (state.get('valid') and state['endpoint'] == len(self.events)-1
                and state['historyKey'] == history_key(self.events))

    def advance(self, events, started, allowance, *, force_refusal=False):
        """Budgeted update/recovery only; exposed for private-history diagnostics."""
        self.events.extend(events)
        end = started+allowance-.10
        row = dict(recoveryCommitted=False, backupValid=False, mainRefused=False,
                   mainUpdateInterrupted=False, backupInterrupted=False,
                   recoveryFailed=False, approximate=False)
        backup_state = None
        if self.backup is not None:
            try:
                backup_state = self.backup.rpc(dict(op='advance', events=events),
                                               min(end, time.monotonic()+min(.25,.10*allowance)))
                row['backupValid'] = self.current(backup_state)
                if not row['backupValid']:
                    self.backup.close(); self.backup = None
            except WorkerTimeout:
                row['backupInterrupted'] = True
                self.backup = None
        belief_deadline = min(end, started+.45*allowance)
        available = max(0., belief_deadline-time.monotonic())
        projected = self.main_state['size']*self.rate*1.5
        refuse = force_refusal or (self.main_state['size'] >= 500_000 and projected > available)
        row.update(projectedMainSeconds=projected, mainInputBoards=self.main_state['size'])
        complete = False
        if self.main is not None and not refuse and available > 0:
            t0 = time.monotonic()
            old_size = self.main_state['size']
            try:
                state = self.main.rpc(dict(op='advance', events=events), belief_deadline)
                complete = self.current(state)
                self.main_state = state
                if old_size >= 50_000:
                    self.rate = .5*self.rate + .5*(time.monotonic()-t0)/old_size
                if not complete:
                    self.main.close(); self.main = None
            except WorkerTimeout:
                row['mainUpdateInterrupted'] = True
                self.main = None
        else:
            row['mainRefused'] = True
            row['refusalReason'] = ('forced-test' if force_refusal else
                                    'projection' if refuse else 'no-current-worker-or-time')
        if not complete and row['backupValid']:
            # Keep time for a real search after the transfer; IPC + validation +
            # any new worker startup all count against this same turn allowance.
            recovery_deadline = min(end, started+.80*allowance)
            try:
                snapshot = self.backup.rpc(dict(op='snapshot'), recovery_deadline)
                if not self.current(snapshot):
                    raise WorkerError('Backup endpoint drifted before transfer')
                if self.main is None:
                    self.main = self.spawn('main', recovery_deadline)
                state = self.main.rpc(dict(op='replace', snapshot=snapshot,
                                           events=self.events), recovery_deadline)
                if not self.current(state):
                    raise WorkerError('Recovery did not reach current endpoint')
                self.main_state = state
                complete = True
                self.recoveries += 1
                row.update(recoveryCommitted=True, recoveredBoards=state['size'], approximate=True)
            except WorkerTimeout:
                row['recoveryFailed'] = True
                if self.main: self.main.close()
                self.main = None
        if not complete:
            # Never send only next turn's events to a worker left at an older
            # endpoint. It can return only through a complete snapshot restore.
            if self.main: self.main.close()
            self.main = None
        if complete and self.backup is None and started+.70*allowance > time.monotonic():
            reseed_deadline = min(end, started+.70*allowance)
            row['backupReseedAttempted'] = True
            try:
                snapshot = self.main.rpc(dict(op='snapshot'), reseed_deadline)
                self.backup = self.spawn('backup', reseed_deadline)
                state = self.backup.rpc(dict(op='replace', snapshot=snapshot,
                                             events=self.events), reseed_deadline)
                if not self.current(state):
                    raise WorkerError('Reseeded backup is not current')
                row['backupReseeded'] = True
                row['backupValid'] = True
            except WorkerTimeout:
                if self.backup: self.backup.close()
                self.backup = None
                # Snapshot export can itself be interrupted; never use that main.
                if self.main.closed:
                    self.main = None; complete = False
        row.update(mainCurrent=complete, mainBoards=self.main_state['size'],
                   recoveryCommits=self.recoveries, beliefSeconds=time.monotonic()-started)
        return row

    def choose(self, events, history, remaining, increment):
        import chess
        from benchmarks.misty_bridge.adapter import decode
        started = time.monotonic()
        allowance = turn_allowance(remaining, increment)
        legal = history.legal_moves()
        if not legal:
            raise WorkerError('No private legal action')
        _, pieces = decode(history.current)
        values = {chess.PAWN:1, chess.KNIGHT:3, chess.BISHOP:3, chess.ROOK:5,
                  chess.QUEEN:9, chess.KING:10000}
        # Explicit last resort, never mislabeled as a recovered search policy.
        def emergency_key(m):
            p = pieces.get(m.to_square)
            capture = values[p.piece_type] if p and p.color != self.side else 0
            return capture, pieces[m.from_square].piece_type != chess.KING, m.uci()
        chosen = max(legal, key=emergency_key).uci()
        provisional = []
        row = dict(mainCurrent=False, recoveryCommitted=False, backupValid=False)
        if allowance > .3:
            row = self.advance(events, started, allowance)
        else:
            self.events.extend(events)
            self.close(); self.main = self.backup = None
        mode = 'private-legal-emergency'
        end = started+allowance-.10
        if row['mainCurrent'] and self.main is not None and end-time.monotonic() > .10:
            def progress(msg):
                if (msg.get('endpoint') == history.ply
                        and msg.get('provisionalMove') in {m.uci() for m in legal}):
                    provisional.append(msg['provisionalMove'])
            try:
                result = self.main.rpc(dict(op='search', seconds=.80*(end-time.monotonic())),
                                       end, progress)
                if not self.current(result) or result['move'] not in {m.uci() for m in legal}:
                    raise WorkerError('Search result does not match current endpoint/legal set')
                chosen, mode = result['move'], 'misty-complete'
                row.update(searchRoots=result['roots'], searchIterations=result['iterations'])
            except WorkerTimeout:
                self.main = None
                row['searchInterrupted'] = True
                if provisional:
                    chosen, mode = provisional[-1], 'misty-complete-solver-unguarded'
        row.update(move=chosen, ply=history.ply, decisionSeconds=time.monotonic()-started,
                   inputClockSeconds=remaining, turnAllowanceSeconds=allowance, decisionMode=mode)
        return chosen, row


def main():
    if '--enable-recovery' not in sys.argv:
        os.execv(sys.executable, [sys.executable, str(ROOT/'benchmarks/misty_bridge/adapter.py'), *sys.argv[1:]])
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--enable-recovery', action='store_true')
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--stockfish', required=True)
    p.add_argument('--metrics', type=Path, required=True)
    a = p.parse_args()
    from benchmarks.misty_bridge.adapter import PrivateHistory
    if sys.stdin.readline().strip() != 'fow': raise ValueError('Expected fow handshake')
    color, base, increment = sys.stdin.readline().split()
    side = color == 'w'
    history = PrivateHistory(side)
    queued, own_move = [], None
    a.metrics.parent.mkdir(parents=True, exist_ok=True)
    with a.metrics.open('x') as metrics, a.metrics.with_suffix('.workers.log').open('x') as logs:
        controller = RecoveryController(side, a.seed, a.stockfish, logs)
        def interrupted(signum, frame):
            controller.close()
            raise SystemExit(128+signum)
        signal.signal(signal.SIGTERM, interrupted)
        signal.signal(signal.SIGINT, interrupted)
        try:
            print('ready', flush=True)
            for line in sys.stdin:
                text = line.strip()
                if len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
                    queued.append(text)
                    continue
                # Decode/maintain private event metadata on the clock too.
                turn_started = time.monotonic()
                events = []
                for observation in queued:
                    history.accept(observation)
                    kind = ('initial' if history.ply == 0 else
                            'own' if (history.ply % 2 == 1) == side else 'opponent')
                    event = dict(kind=kind, observation=observation)
                    if kind == 'own':
                        if own_move is None: raise ValueError('Missing recorded own move')
                        event['ownMove'] = own_move
                        own_move = None
                    events.append(event)
                queued.clear()
                remaining = float(text)
                spent = time.monotonic()-turn_started
                chosen, row = controller.choose(events, history, remaining-spent, float(increment))
                own_move = chosen
                row.update(inputClockSeconds=remaining, decisionSeconds=time.monotonic()-turn_started)
                metrics.write(json.dumps(row)+'\n'); metrics.flush()
                print('move '+chosen, flush=True)
        finally:
            controller.close()


if __name__ == '__main__':
    main()
