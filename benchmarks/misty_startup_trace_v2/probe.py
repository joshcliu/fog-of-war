"""Read-only instrumentation of frozen V6 startup; no retries or playing changes."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def process_snapshot(pid):
    result = dict(pid=pid)
    proc = Path('/proc') / str(pid)
    for name in ('stat', 'schedstat', 'wchan'):
        try:
            result[name] = (proc/name).read_text().strip()
        except OSError as error:
            result[name] = type(error).__name__
    return result


def install_trace(runtime, client_class, events, processes, short_timeout=None):
    begin = time.monotonic()
    def event(event_type, **fields):
        events.append(dict(event=event_type, seconds=time.monotonic()-begin,
                           cpuSeconds=time.process_time(), **fields))
    original_init = runtime.DeadlineReader.__init__
    def init(reader, stream, process):
        original_init(reader, stream, process)
        processes.append(process)
        if short_timeout is not None:
            reader.arm(short_timeout)
        event('reader_created', process=process_snapshot(process.pid))
    runtime.DeadlineReader.__init__ = init
    original_next = runtime.DeadlineReader.__next__
    def next_line(reader):
        line = original_next(reader)
        event('line', text=line[:4096].rstrip())
        return line
    runtime.DeadlineReader.__next__ = next_line
    original_expire = runtime.DeadlineReader._expire
    def expire(reader):
        event('expire_before_kill', pending=reader.pending, searchActive=reader.search_active,
              buffered=bytes(reader.buffer[:4096]).decode('utf8', errors='replace'),
              process=process_snapshot(reader.process.pid), returncode=reader.process.poll(),
              operationRemaining=reader.operation_end-time.monotonic())
        return original_expire(reader)
    runtime.DeadlineReader._expire = expire
    original_send = client_class._send
    def send(client, command):
        event('send', text=command)
        return original_send(client, command)
    client_class._send = send
    return event


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--side', choices=('white', 'black'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixture', choices=('success', 'stall'))
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    from benchmarks.misty_king_guard.adapter import configure, Controller
    configure(manifest['stockfish'])
    import fow_bounded as runtime
    from fow_chess.cfr.leaf_eval_stockfish import _FaithfulUCIClient
    events, processes = [], []
    event = install_trace(runtime, _FaithfulUCIClient, events, processes,
                          .15 if args.fixture else None)
    event('stage', name='fixture_callback_integrity')
    started = time.monotonic()
    controller = client = None
    error = None
    try:
        if args.fixture:
            script = args.output.with_suffix('.fake-uci')
            # Deliberately no response in the stalled case. Never used in games.
            code = ("import sys\nfor line in sys.stdin:\n"
                    " c=line.strip()\n"
                    " if c=='uci':print('uciok',flush=True)\n"
                    " elif c=='isready':print('readyok',flush=True)\n"
                    " elif c=='quit':break\n")
            if args.fixture == 'stall':
                code = code.replace("if c=='uci':", "if c=='ignored-uci':")
            script.write_text('#!'+sys.executable+'\n'+code)
            script.chmod(0o700)
            client = _FaithfulUCIClient(str(script), 1, 1)
        else:
            controller = Controller(args.side == 'white', args.seed,
                                    lambda name: event('stage', name=name))
        event('ready_equivalent')
    except Exception as exc:
        error = dict(type=type(exc).__name__, message=str(exc))
        event('failure', **error)
    finally:
        elapsed = time.monotonic()-started
        for item in (controller, client):
            if item is not None:
                item.close()
        # Constructor failure may leave no object to close. Only owned children.
        for process in processes:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=2)
        report = dict(seed=args.seed, side=args.side, fixture=args.fixture, error=error,
                      seconds=elapsed, events=events, strengthEvidence=False,
                      attempts=1, sourceChanged=False)
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
    if args.fixture == 'success':
        assert error is None
        assert [e['text'] for e in events if e['event'] == 'line'] == ['uciok', 'readyok']
    elif args.fixture == 'stall':
        assert error and error['type'] == 'BudgetExpired'
        assert any(e['event'] == 'expire_before_kill' for e in events)
        assert elapsed < .35
    elif error is not None:
        assert error['type'] in ('BudgetExpired', 'EngineTerminatedError'), 'Unexpected diagnostic/instrumentation error'
        assert any(e['event'] == 'reader_created' for e in events), 'Failed before child creation'
        assert any(e['event'] == 'send' and e['text'] == 'uci' for e in events), 'Failed before UCI handshake'


if __name__ == '__main__':
    main()
