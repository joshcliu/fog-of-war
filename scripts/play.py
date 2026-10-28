"""Loopback-only human Fog of War games against a trusted, frozen native build.

The user authorized a separate Mac build for casual play on October27. Server
owns the local compute slot; it never touches the concurrent Sketch5 worker.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import secrets
import sys
import threading
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'vendor/mit-starter'), str(ROOT / 'benchmarks')]
from referee import Bot, BotFailure, FowBoard, fow_moves, make_frame, observation, outcome, position_key
from compute_slot import compute_slot


class Game:
    def __init__(self, command, directory, side='white', timed=False, bot_factory=Bot):
        if side not in ('white', 'black') or not isinstance(timed, bool):
            raise ValueError('Choose White or Black and a valid clock mode')
        self.lock = threading.RLock()
        self.id = secrets.token_hex(12)
        self.human = side == 'white'
        self.timed = timed
        self.board = FowBoard()
        self.clocks = [180., 180.]
        self.repetitions = Counter({position_key(self.board): 1})
        self.result, self.reason = '*', 'Your move' if self.human else 'Bot is thinking'
        self.frames = [make_frame(self.board, self.clocks)]
        self.started = time.monotonic()
        self.thinking = False
        self.closed = False
        self.bot = None
        self.worker = None
        self.path = directory / (self.id + '.json')
        self.command = list(map(str, command))
        try:
            self.bot = bot_factory(self.command, not self.human, 180, 2)
            self._observe()
            self.started = time.monotonic()
            if not self.human:
                self._start_bot()
        except Exception:
            if self.bot:
                self.bot.close()
            raise

    def _observe(self):
        # Only the engine's private observation crosses the process boundary.
        self.bot.observe(observation(self.board, not self.human), len(self.board.move_stack))

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {'id': self.id, 'white': 'You' if self.human else 'Anytime 4096',
            'black': 'Anytime 4096' if self.human else 'You', 'result': self.result,
            'reason': self.reason, 'frames': self.frames,
            'timeControl': {'baseSeconds': 180, 'incrementSeconds': 2, 'humanUntimed': not self.timed},
            'meta': {'kind': 'casual-human', 'host': 'Mac', 'strengthEvidence': False}}
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(data, indent=2) + '\n')
        temp.replace(self.path)

    def _finish(self, result, reason):
        self.result, self.reason, self.thinking = result, reason, False
        self._save()
        if self.bot and not self.closed:
            self.bot.close()
            self.closed = True

    def _human_timeout(self):
        if self.result == '*' and self.timed and not self.thinking and self.board.turn == self.human:
            index = 0 if self.human else 1
            if time.monotonic() - self.started >= self.clocks[index]:
                self.clocks[index] = 0
                self._finish('0-1' if self.human else '1-0', 'Your clock ran out')

    def snapshot(self):
        with self.lock:
            self._human_timeout()
            clocks = list(self.clocks)
            if self.result == '*':
                index = 0 if self.board.turn else 1
                if self.thinking or self.timed:
                    clocks[index] = max(0., clocks[index] - (time.monotonic() - self.started))
            own_turn = self.result == '*' and not self.thinking and self.board.turn == self.human
            # Never send FEN, hidden moves, engine metrics or full-board frames
            # during play. After the result the user may reveal the position.
            data = {'id': self.id, 'side': 'white' if self.human else 'black',
                'timed': self.timed, 'ply': len(self.board.move_stack),
                'view': observation(self.board, self.human),
                'moves': [m.uci() for m in fow_moves(self.board)] if own_turn else [],
                'yourTurn': own_turn, 'thinking': self.thinking, 'clocks': clocks,
                'result': self.result, 'reason': self.reason,
                'history': [{'ply': f['ply'], 'move': f['move'] if (f['ply'] % 2 == 1) == self.human else None}
                    for f in self.frames[1:]]}
            if self.result != '*':
                data['revealedBoard'] = make_frame(self.board, self.clocks)['board']
                data['replayAvailable'] = True
            return data

    def _advance(self, move, elapsed):
        index = 0 if self.board.turn else 1
        if self.board.turn != self.human or self.timed:
            self.clocks[index] = max(0., self.clocks[index] - elapsed) + 2
        self.board.push(move)
        self.repetitions[position_key(self.board)] += 1
        self.frames.append(make_frame(self.board, self.clocks, move.uci()))
        terminal = outcome(self.board, self.repetitions)
        if terminal:
            self._finish(*terminal)
        elif len(self.board.move_stack) >= 1000:
            self._finish('1/2-1/2', 'Move limit reached')
        else:
            self._observe()
            self.started = time.monotonic()
            self.reason = 'Your move' if self.board.turn == self.human else 'Bot is thinking'

    def move(self, uci, ply):
        with self.lock:
            self._human_timeout()
            if self.result != '*' or self.thinking or self.board.turn != self.human:
                raise ValueError('It is not your turn')
            if ply != len(self.board.move_stack):
                raise ValueError('The position changed; select your move again')
            if uci not in {m.uci() for m in fow_moves(self.board)}:
                raise ValueError('Choose a highlighted legal destination')
            elapsed = time.monotonic() - self.started
            try:
                self._advance(self.board.parse_uci(uci), elapsed)
                if self.result == '*':
                    self._start_bot()
            except BotFailure:
                self._finish('1-0' if self.human else '0-1', 'Bot protocol failure')

    def resign(self):
        with self.lock:
            if self.thinking:
                raise ValueError('Wait for the bot to finish its move')
            if self.result == '*':
                self._finish('0-1' if self.human else '1-0', 'You resigned')

    def _start_bot(self):
        self.thinking = True
        self.started = time.monotonic()
        self.worker = threading.Thread(target=self._bot_turn, daemon=True)
        self.worker.start()

    def _bot_turn(self):
        try:
            index = 1 if self.human else 0
            uci, elapsed = self.bot.move(self.clocks[index])
            with self.lock:
                if self.result != '*' or self.closed:
                    return
                if elapsed >= self.clocks[index]:
                    raise BotFailure('Bot clock ran out')
                if uci not in {m.uci() for m in fow_moves(self.board)}:
                    raise BotFailure('Bot returned an illegal move')
                self.thinking = False
                self._advance(self.board.parse_uci(uci), elapsed)
        except Exception as error:
            with self.lock:
                if not self.closed:
                    self._finish('1-0' if self.human else '0-1', 'Bot error: ' + str(error)[:120])

    def close(self):
        with self.lock:
            if self.result == '*':
                self._finish('*', 'Session closed')


class Room:
    def __init__(self, command, directory):
        self.command, self.directory = command, directory
        self.lock = threading.RLock()
        self.game = None

    def new(self, side, timed):
        with self.lock:
            if self.game and self.game.result == '*':
                raise ValueError('Finish or resign your current game first')
            self.game = Game(self.command, self.directory, side, timed)
            return self.game.snapshot()


def handler_for(room):
    class Handler(BaseHTTPRequestHandler):
        def respond(self, data, status=200, mime='application/json; charset=utf-8'):
            body = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def trusted(self):
            expected = f'127.0.0.1:{self.server.server_port}'
            return self.headers.get('Host') == expected and self.headers.get('Origin', 'http://' + expected) == 'http://' + expected

        def do_GET(self):
            if not self.trusted():
                self.respond({'error': 'Local page only'}, 403); return
            path = urlsplit(self.path).path
            if path == '/api/state':
                with room.lock:
                    self.respond({'game': room.game.snapshot() if room.game else None})
                return
            if path == '/api/replay':
                with room.lock:
                    if not room.game or room.game.result == '*':
                        self.respond({'error': 'Replay is available after the game'}, 403); return
                    self.respond(room.game.path.read_bytes())
                return
            name = {'/': 'play.html', '/play.js': 'play.js', '/play.css': 'play.css',
                    '/pieces.js': 'pieces.js', '/style.css': 'style.css'}.get(path)
            if not name:
                self.respond({'error': 'Not found'}, 404); return
            self.respond((ROOT / 'viewer' / name).read_bytes(), mime=mimetypes.guess_type(name)[0] + '; charset=utf-8')

        def do_POST(self):
            if not self.trusted() or self.headers.get('Content-Type') != 'application/json':
                self.respond({'error': 'Use the local play page'}, 403); return
            try:
                length = int(self.headers.get('Content-Length', 0))
                if not 0 < length <= 4096:
                    raise ValueError('Invalid request size')
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError('Expected request object')
                with room.lock:
                    if self.path == '/api/new':
                        game = room.new(data.get('side'), data.get('timed'))
                    else:
                        if not room.game or data.get('id') != room.game.id:
                            raise ValueError('This game is no longer active')
                        if self.path == '/api/move':
                            room.game.move(data.get('move'), data.get('ply'))
                        elif self.path == '/api/resign':
                            room.game.resign()
                        else:
                            raise ValueError('Unknown action')
                        game = room.game.snapshot()
                self.respond({'game': game})
            except (ValueError, TypeError) as error:
                self.respond({'error': str(error)}, 400)
            except (OSError, BotFailure) as error:
                self.respond({'error': 'Could not start the bot: ' + str(error)[:120]}, 503)

        def log_message(self, fmt, *args):
            if str(args[1]) != '200':
                super().log_message(fmt, *args)
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--port', type=int, default=7981)
    args = parser.parse_args()
    command = [str(args.binary.resolve()), '--engine', str(args.engine.resolve()),
        '--mode', 'research', '--seconds', '1', '--worlds', '4096', '--capacity', '1000000',
        '--retained-worlds', '4096', '--recovery-checkpoints', '0', '--budget-model',
        '--model-particles', '4096', '--model-cap', '0.25', '--aux-recovery', '--anytime-search',
        '--seed', str(secrets.randbelow(1 << 31))]
    room = Room(command, ROOT / 'results/casual-human-games')
    with compute_slot('User-authorized local casual human game; separate from Sketch5'):
        server = ThreadingHTTPServer(('127.0.0.1', args.port), handler_for(room))
        print(f'Fogitos play room: http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if room.game:
                room.game.close()
            server.server_close()


if __name__ == '__main__':
    main()
