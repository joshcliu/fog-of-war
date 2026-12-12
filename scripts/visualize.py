"""Serve the local Fogitos replay library. No engines, network assets, or writes."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import parse_qs, urlsplit
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'viewer'
GAME_NAME = re.compile(r'(?:seed-)?(\d+)-(white|black)\.json$')
BOARD = re.compile(r'[prnbqkPRNBQK?\-]{64}$')
MOVE = re.compile(r'[a-h][1-8][a-h][1-8][qrbn]?$')
ROUND = 'results/research-round-2026-10-20'
CLOCK = 'results/time-management-2026-10-21'
DEPTH = 'results/adaptive-depth-2026-10-22'
SKETCH5 = 'results/sketch5-2026-10-25'
STUDIES = {'clock': CLOCK, 'depth': DEPTH, 'server': SKETCH5}
SETTING_KEYS = ('candidate', 'opponent', 'worlds', 'opponent_worlds', 'seconds', 'base_time', 'increment', 'particles')

# Editorial context is separate from scores, which always come from saved games.
EXPERIMENTS = {
    'server screen': dict(title='Adaptive depth · Sketch5', subtitle='Linux evaluation · fresh seeds', planned=24,
        hypothesis='The same clock-dependent depth policy, rebuilt for Linux. One-second outer search, 256 worlds, 180+2. These results are separate from the sleep-affected Mac attempt.',
        criterion='Complete 24 games, at least 15 points, no candidate forfeits and a clean clock audit. No automatic promotion.',
        note='sketch5-compute-2026-10-25.md', study='server', stage='screen', priority=-4),
    'server safety': dict(title='Sketch5 · safety', subtitle='Linux build and short-clock checks', planned=8,
        hypothesis='Verify the rebuilt bots under 5+.05 before the full-clock screen.',
        criterion='Zero candidate forfeits and no clock anomalies. Score does not gate safety.',
        note='sketch5-compute-2026-10-25.md', study='server', stage='safety', priority=-3),
    'depth screen': dict(title='Adaptive Stockfish depth', subtitle='Clock-dependent leaf evaluation', planned=24,
        hypothesis='Use depth 4 at 120+ seconds remaining, depth 2 at 40–120 seconds and depth 1 below 40. Outer search stays at one second; both sides use 256 worlds and 180+2 clocks.',
        criterion='Finish 24 games. Advance with at least 15 points, zero candidate forfeits and a clean clock audit. This screen alone cannot support promotion.',
        note='adaptive-depth-2026-10-22.md', study='depth', stage='screen', priority=-2),
    'depth safety': dict(title='Adaptive depth · safety', subtitle='Short-clock reliability', planned=8,
        hypothesis='Exercise the low-clock branch under 5+.05. Real-engine preflight tests separately exercise depths 2 and 4, interrupted evaluations and cache separation.',
        criterion='Zero candidate forfeits and no clock anomalies. Score does not determine this safety gate.',
        note='adaptive-depth-2026-10-22.md', study='depth', stage='safety', priority=-1),
    'clock screen': dict(title='Adaptive timing', subtitle='Clock-aware search budget', planned=24,
        hypothesis='Spend spare clock time on deeper search, then reduce the budget as time runs down. Both sides keep 256 worlds and a 180+2 clock.',
        criterion='Finish 24 games. Advance with at least 15 points, zero candidate forfeits and a clean clock audit. Confirmation and replication are separate stages.',
        note='time-management-2026-10-21.md', stage='screen', priority=0),
    '128-world confirmation': dict(title='128 worlds · confirmation', subtitle='Fresh seeds after selection', planned=100,
        hypothesis='Confirm whether the selected 128-world configuration beats the frozen 256-world incumbent under the same one-second search budget.',
        criterion='Stopped at the user’s request after 60 games. Results are descriptive; this incomplete confirmation cannot support promotion. Historical clock anomalies are retained.',
        note='search-and-value-study-2026-10-20.md', priority=1),
    '128-world screen': dict(title='128 worlds · screen', subtitle='Breadth versus depth', planned=24,
        hypothesis='Reduce root sampling from 256 to 128 worlds to spend more search on each hypothesis.',
        criterion='15/24 points and zero candidate forfeits were required to advance. A successful screen is selection evidence, not proof of superiority.',
        note='search-and-value-study-2026-10-20.md', priority=2),
    'Hidden-threat screen': dict(title='Hidden-threat search', subtitle='Expand latent king threats', planned=24,
        hypothesis='Expand search around plausible hidden threats to the king.', criterion='15/24 points and zero candidate forfeits were required to advance.',
        note='search-and-value-study-2026-10-20.md', priority=3),
    'Learned-value screen': dict(title='Learned fog evaluator', subtitle='Fog-aware leaf values', planned=24,
        hypothesis='Use a learned fog-aware evaluator at search leaves. Passing the offline validity gate did not guarantee stronger play.',
        criterion='15/24 points and zero candidate forfeits were required to advance.', note='search-and-value-study-2026-10-20.md', priority=4),
    '64-world screen': dict(title='64 worlds · screen', subtitle='Narrower root sampling', planned=24,
        hypothesis='Reduce the number of root worlds further to concentrate the search budget.', criterion='15/24 points and zero candidate forfeits were required to advance.',
        note='search-and-value-study-2026-10-20.md', priority=5),
    'clock safety': dict(title='Clock safety', subtitle='Short-clock reliability', planned=8,
        hypothesis='Check that the adaptive timing policy finishes under a 5-second clock with a 0.05-second increment.',
        criterion='Zero candidate forfeits and no clock anomalies. Score is not the safety criterion.', note='time-management-2026-10-21.md', stage='safety', priority=6),
    'Adaptive timing demonstration': dict(title='Adaptive timing · demonstration', subtitle='One game, excluded from screening', planned=1,
        hypothesis='Smoke-test the clock policy in a single full game.', criterion='A laptop sleep event affected native elapsed timing. Retained as a demonstration, excluded from strength evaluation.',
        note='time-management-2026-10-21.md', priority=7),
}


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def valid_replay(data):
    if not isinstance(data, dict) or not isinstance(data.get('frames'), list) or not data['frames']:
        return False
    for frame in data['frames']:
        if not isinstance(frame, dict):
            return False
        if any(not isinstance(frame.get(k), str) or not BOARD.fullmatch(frame[k]) for k in ('board', 'white', 'black')):
            return False
        if frame.get('move') is not None and not MOVE.fullmatch(str(frame['move'])):
            return False
    return True


def safe_path(root, name):
    """Only replay artifacts inside these two directories can be requested."""
    if not isinstance(name, str):
        raise ValueError('Invalid replay path')
    path = (root / name).resolve()
    allowed = (root / 'results', root / 'data/replays')
    if path.suffix != '.json' or not any(path.is_relative_to(p.resolve()) for p in allowed):
        raise ValueError('Replay path is outside the library')
    return path


def game_group(path, root):
    parent = path.parent.name
    if path.is_relative_to(root / SKETCH5) and parent.startswith('depth-'):
        return 'server safety' if parent.startswith('depth-safety-') else 'server screen'
    if 'clock-smoke-46501' in path.parts:
        return 'Adaptive timing demonstration'
    if parent.startswith('confirm-roots128-'):
        return '128-world confirmation'
    for prefix, label in [('root-budget-64-', '64-world screen'), ('root-budget-128-', '128-world screen'),
                          ('threat-', 'Hidden-threat screen'), ('fog-value-', 'Learned-value screen')]:
        if parent.startswith(prefix):
            return label
    if 'arena-scout-' in str(path.relative_to(root)):
        return 'Public arena · ' + path.parent.parent.name.removeprefix('arena-scout-')
    if path.is_relative_to(root / 'data/replays'):
        return 'Saved arena games'
    return re.sub(r'-\d{4,}$', '', parent).replace('-', ' ')


def player_label(name, config, candidate):
    name = str(name)
    worlds = config.get('worlds') if candidate else config.get('opponent_worlds', config.get('worlds'))
    label = {'research': 'Adaptive', 'reference': 'Obscuro reference'}.get(name, name)
    if worlds and name in ('research', 'reference'):
        label += f' · {worlds} worlds'
    return label


class Library:
    def __init__(self, root=ROOT):
        self.root = root.resolve()
        self.cache = {}
        self.items = []
        self.last_scan = -float('inf')
        self.lock = threading.Lock()

    def catalog(self):
        with self.lock:
            if time.monotonic() - self.last_scan < 10:
                return self.items
            paths = []
            for base in (self.root / 'results', self.root / 'data/replays'):
                if base.exists():
                    paths.extend(p for p in base.rglob('*.json')
                                 if GAME_NAME.fullmatch(p.name) or p.parent.name == 'replays')
            items = []
            alive = set()
            for path in paths:
                # Backups of interrupted games are evidence, not new library games.
                if any('shutdown-recovery' in part or 'interrupted' in part for part in path.parts):
                    continue
                try:
                    path = safe_path(self.root, str(path.relative_to(self.root)))
                    stat = path.stat()
                except (OSError, ValueError):
                    continue
                key = str(path.relative_to(self.root)); alive.add(key)
                stamp = (stat.st_mtime_ns, stat.st_size)
                cached = self.cache.get(key)
                if cached and cached[0] == stamp:
                    item = cached[1]
                else:
                    data = read_json(path)
                    if not valid_replay(data) or data.get('result') == '*':
                        continue  # A writer may still be finishing this file.
                    config = read_json(path.parent / 'config.json') or {}
                    match = GAME_NAME.fullmatch(path.name)
                    color = match[2] if match else None
                    item = {'path': key, 'group': game_group(path, self.root),
                            'white': player_label(data.get('white', 'White'), config, color == 'white'),
                            'black': player_label(data.get('black', 'Black'), config, color == 'black'),
                            'result': data.get('result', '*'), 'reason': data.get('reason', ''),
                            'plies': len(data['frames']) - 1, 'modified': stat.st_mtime,
                            'seed': int(match[1]) if match else None, 'candidateColor': color,
                            'timeControl': data.get('timeControl', {}), 'id': data.get('id', path.stem),
                            'hasConfig': bool(config),
                            'settings': {k: config[k] for k in SETTING_KEYS if k in config}}
                    self.cache[key] = (stamp, item)
                items.append(item)
            self.cache = {k: v for k, v in self.cache.items() if k in alive}
            self.items = sorted(items, key=lambda x: x['modified'], reverse=True)
            self.last_scan = time.monotonic()
            return self.items

    def replay(self, name):
        path = safe_path(self.root, name)
        data = read_json(path)
        if not valid_replay(data):
            raise ValueError('This file is not a complete Fog of War replay')
        # Protocol/stderr can be large. The viewer needs only recorded frames.
        result = {k: data.get(k) for k in ('id', 'white', 'black', 'result', 'reason', 'timeControl', 'frames')}
        result['meta'] = next((i for i in self.catalog() if i['path'] == name), {})
        result['metrics'] = {'white': [], 'black': []}
        match = GAME_NAME.fullmatch(path.name)
        if match:
            color = match[2]; other = 'black' if color == 'white' else 'white'
            for side, suffix in [(color, '-metrics.jsonl'), (other, '-opponent-metrics.jsonl')]:
                metric_path = path.with_name(path.stem + suffix)
                if not metric_path.resolve().is_relative_to(path.parent.resolve()):
                    continue
                try:
                    result['metrics'][side] = [json.loads(line) for line in metric_path.read_text().splitlines() if line.strip()]
                except (OSError, ValueError):
                    pass
        if not any(result['metrics'].values()) and isinstance(data.get('metrics'), list) and len(data['metrics']) == 2:
            result['metrics'] = dict(zip(('white', 'black'), data['metrics']))
        return result


class ExperimentLedger:
    """Read saved evidence; never start/stop a runner or change research files."""
    def __init__(self, library):
        self.library = library
        self.root = library.root
        self.cache = {}
        self.lock = threading.Lock()

    def json(self, relative):
        path = self.root / relative
        try:
            if not path.resolve().is_relative_to(self.root):
                return {}
            stat = path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
            cached = self.cache.get(str(path))
            if cached and cached[0] == stamp:
                return cached[1]
            data = read_json(path)
            if isinstance(data, dict):
                if path.name == 'summary.json':
                    data = {'config': {k: v for k, v in data.get('config', {}).items() if k in SETTING_KEYS},
                            'games': [{k: g.get(k) for k in ('failure', 'color')}
                                      for g in data.get('games', []) if isinstance(g, dict)]}
                self.cache[str(path)] = (stamp, data)
                return data
            return cached[1] if cached else {}
        except OSError:
            return {}

    def tail(self, relative, limit=18000):
        path = self.root / relative
        try:
            if not path.resolve().is_relative_to(self.root / 'results'):
                return '', None
            with path.open('rb') as f:
                f.seek(0, 2); length = f.tell(); f.seek(max(0, length - limit))
                text = f.read().decode('utf-8', errors='replace')
            if length > limit:
                text = text.partition('\n')[2]
            return text, path.stat().st_mtime
        except OSError:
            return '', None

    @staticmethod
    def alive(pid):
        if not isinstance(pid, int) or pid <= 0:
            return False
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return None

    def report(self):
        with self.lock:
            return self._report()

    def _report(self):
        groups = {}
        for game in self.library.catalog():
            groups.setdefault(game['group'], []).append(game)
        studies = {key: self.json(path + '/' + ('depth' if key == 'server' else key) + '-eval-progress.json') for key, path in STUDIES.items()}
        remote = self.json('results/remote-status.json')
        def study_alive(key, progress):
            if key != 'server':
                return self.alive(progress.get('pid'))
            # A remote PID must never be checked against laptop processes. A
            # fetched observation expires; stale status is explicitly unknown.
            try:
                stamp = datetime.fromisoformat(remote['checkedAt'].replace('Z', '+00:00'))
                age = (datetime.now(timezone.utc) - stamp).total_seconds()
                if age < 0 or age > 120:
                    return None
                job = next(j for j in remote['jobs'] if j['id'] == 'sketch5-depth-v1')
                return job['processPresent']
            except (KeyError, ValueError, StopIteration):
                return None
        current = 'server' if studies['server'] else 'depth' if studies['depth'] else 'clock'
        progress = studies[current]
        for group, meta in EXPERIMENTS.items():
            if meta.get('stage') and studies[meta.get('study', 'clock')]:
                groups.setdefault(group, [])
        coordinator = self.json(ROUND + '/coordinator.json')
        stopped = self.json(ROUND + '/root-budget-confirmation-user-stop-2026-10-21.json')
        live = study_alive(current, progress)
        active = progress.get('activeJob')
        active = active if isinstance(active, str) and re.fullmatch(('depth' if current == 'server' else current) + r'-(screen|safety)-\d+', active) else None
        activity = None
        if active:
            for color in ('white', 'black'):
                text, stamp = self.tail(f'{STUDIES[current]}/{active}/{active.rsplit("-",1)[-1]}-{color}-metrics.jsonl', 20000)
                if stamp and (not activity or stamp > activity['updatedAt']):
                    lines = text.splitlines()
                    try:
                        metric = json.loads(lines[-1])
                    except (ValueError, IndexError):
                        continue
                    activity = {'updatedAt': stamp, 'candidateColor': color,
                                **{k: metric[k] for k in ('move', 'clockAtPrompt', 'decisionSeconds', 'timePolicy', 'depthPolicy', 'evalDepth') if k in metric}}
        rows = []
        for group, games in groups.items():
            meta = EXPERIMENTS.get(group, {})
            public = group.startswith('Public arena') or group == 'Saved arena games'
            scores = []
            entries = []
            folders = {str(Path(g['path']).parent) for g in games}
            failures = 0
            failure_known = 0
            folder_settings = {}
            for folder in folders:
                summary = self.json(folder + '/summary.json')
                folder_settings[folder] = summary.get('config', {})
                for g in summary.get('games', []):
                    if isinstance(g, dict):
                        failure_known += 1
                        failures += bool(g.get('failure') and g.get('failure') == g.get('color'))
            for g in sorted(games, key=lambda g: (g['seed'] or 0, g['candidateColor'] != 'white', g['path'])):
                score = None
                configured = g.get('hasConfig') or bool(folder_settings.get(str(Path(g['path']).parent)))
                if not public and configured and g['candidateColor'] in ('white', 'black'):
                    if g['result'] == '1/2-1/2':
                        score = .5
                    elif g['result'] in ('1-0', '0-1'):
                        score = float(g['result'] == ('1-0' if g['candidateColor'] == 'white' else '0-1'))
                if score is not None:
                    scores.append(score)
                entries.append({k: g[k] for k in ('path', 'seed', 'candidateColor', 'result', 'reason', 'plies', 'modified', 'white', 'black')} | {'score': score})
            row = {'id': group, 'title': meta.get('title', group[:1].upper()+group[1:]),
                   'subtitle': meta.get('subtitle', 'Public replay collection' if public else 'Archived local run'),
                   'category': 'scouting' if public else 'current' if group == current+' screen' else 'research' if meta else 'historical',
                   'hypothesis': meta.get('hypothesis', 'See the linked research notes and saved configuration for the motivation behind this run.'),
                   'criterion': meta.get('criterion', 'No completion or promotion rule is inferred from these saved games.'),
                   'planned': meta.get('planned'), 'games': len(games), 'scoredGames': len(scores),
                   'points': sum(scores) if scores else None,
                   'wins': scores.count(1), 'draws': scores.count(.5), 'losses': scores.count(0),
                   'candidateForfeits': failures if failure_known >= len(games) else None,
                   'updatedAt': max((g['modified'] for g in games), default=0), 'status': 'Scouting' if public else 'Recorded',
                   'entries': entries, 'settings': (games[0].get('settings') or folder_settings.get(str(Path(games[0]['path']).parent), {})) if games else {}, 'notes': [], 'priority': meta.get('priority', 50),
                   'auditedGames': None, 'clockAnomalies': None, 'activeJob': None}
            note = meta.get('note')
            if not note:
                for prefix, filename in [('knowledge', 'knowledge-study-2026-10-20.md'), ('belief', 'belief-sampling-study-2026-10-20.md'),
                    ('recovery', 'checkpoint-recovery-2026-10-20.md'), ('cpp', 'cpp-port-2026-10-20.md'),
                    ('native', 'native-and-clock-study-2026-10-20.md'), ('reference', 'obscuro-reference-benchmark-2026-10-20.md'),
                    ('heldout', 'experiment-2026-10-20.md'), ('pilot', 'experiment-2026-10-20.md'),
                    ('arena opening', 'arena-scout-2026-10-20.md'), ('Public arena · ', 'arena-scout-'+group.split(' · ')[-1]+'.md')]:
                    if group.startswith(prefix):
                        note = filename; break
            if note and (self.root / 'docs' / note).is_file():
                row['notes'].append(note)
            if meta.get('stage'):
                study = meta.get('study', 'clock')
                row_progress = studies[study]
                row_active = row_progress.get('activeJob')
                row_live = study_alive(study, row_progress)
                stage = row_progress.get('stages', {}).get(meta['stage'], {})
                row['auditedGames'] = stage.get('games', 0)
                row['clockAnomalies'] = len(stage.get('clockAnomalies', []))
                row['auditedForfeits'] = stage.get('candidateForfeits')
                row['fallbacks'] = stage.get('candidateFallbacks')
                row['meanDecisionSeconds'] = (stage.get('candidateChargedSeconds', 0) / stage['candidateDecisions']) if stage.get('candidateDecisions') else None
                row['status'] = ('Passed' if stage.get('passesGate') else 'Below gate') if stage.get('complete') and 'passesGate' in stage else 'Pending'
                if isinstance(row_active, str) and re.fullmatch(('depth' if study == 'server' else study)+'-'+meta['stage']+r'-\d+', row_active):
                    row['activeJob'] = row_active
                    state = row_progress.get('status', '')
                    row['status'] = 'Needs review' if state.startswith('stopped') else 'Interrupted' if row_live is False else 'Status unknown' if row_live is None else 'Waiting' if 'waiting' in state else 'Running'
                    row['activity'] = activity if study == current else None
                    row['error'] = row_progress.get('error')
                elif stage.get('complete') and 'passesGate' not in stage:
                    row['status'] = 'Needs review' if row['clockAnomalies'] else 'Awaiting gate'
                if row['auditedGames'] > row['games']:
                    row['status'] = 'Syncing'
            elif group == '128-world confirmation':
                row['status'] = 'Stopped' if stopped.get('status') or coordinator.get('confirmationRun', {}).get('userStopped') else 'Recorded'
            elif group == 'Adaptive timing demonstration':
                row['status'] = 'Demonstration'
            elif meta.get('planned') == 24:
                key = {'64-world screen':'roots64','128-world screen':'roots128','Hidden-threat screen':'threatSearch','Learned-value screen':'fogValue'}.get(group)
                evidence = coordinator.get('screenResults', {}).get(key, {})
                if row['games'] == row['planned'] and evidence.get('games') == row['games']:
                    row['status'] = 'Advanced' if evidence.get('passesScreen') else 'Below gate'
            rows.append(row)
        rows.sort(key=lambda r: (r['priority'], -r['updatedAt'], r['title']))
        events = []
        for study, path in STUDIES.items():
            log, _ = self.tail(path + '/' + ('depth' if study == 'server' else study) + '-eval-run.log')
            for line in log.splitlines()[-50:]:
                timestamp, _, message = line.partition(' ')
                if timestamp and message:
                    events.append({'at': timestamp, 'message': message, 'experiment': study+' safety' if 'safety' in message else study+' screen'})
        if stopped.get('stoppedAt'):
            events.append({'at': stopped['stoppedAt'], 'message': f'128-world confirmation stopped at user request after {stopped.get("completedGames", 60)} games; all results retained.', 'experiment': '128-world confirmation'})
        events.sort(key=lambda e: e['at'], reverse=True)
        return {'generatedAt': datetime.now(timezone.utc).isoformat(), 'experiments': rows,
                'runner': {'processPresent': live, 'status': progress.get('status', 'No recorded runner'), 'activeJob': active,
                           'activity': activity, 'checkedAt': remote.get('checkedAt') if current == 'server' else progress.get('checkedAt'),
                           'host': remote.get('host') if current == 'server' else 'local'}, 'events': events,
                'notes': sorted(p.name for p in (self.root / 'docs').glob('*.md') if p.resolve().is_relative_to(self.root / 'docs')),
                'refreshSeconds': 20, 'readOnly': True}

    def note(self, name):
        if not isinstance(name, str) or not re.fullmatch(r'[a-zA-Z0-9_-]+\.md', name):
            raise ValueError('Invalid note name')
        path = self.root / 'docs' / name
        if not path.resolve().is_relative_to(self.root / 'docs') or not path.is_file():
            raise ValueError('Note unavailable')
        return {'name': name, 'text': path.read_text()[:250000]}


def handler_for(library):
    try:
        from scripts.live_runs import LiveRuns
    except ModuleNotFoundError:
        from live_runs import LiveRuns
    ledger = ExperimentLedger(library)
    live = LiveRuns(library.root)
    class Handler(BaseHTTPRequestHandler):
        def respond(self, body, kind='application/json; charset=utf-8', status=200):
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlsplit(self.path)
            try:
                if url.path == '/api/games':
                    data = {'games': library.catalog()}
                elif url.path == '/api/replay':
                    data = library.replay(parse_qs(url.query).get('path', [''])[0])
                elif url.path == '/api/live':
                    data = live.report()
                elif url.path == '/api/experiments':
                    data = ledger.report()
                elif url.path == '/api/note':
                    data = ledger.note(parse_qs(url.query).get('name', [''])[0])
                else:
                    name = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css',
                            '/live': 'live.html', '/live/': 'live.html', '/live.js': 'live.js', '/live.css': 'live.css',
                            '/experiments': 'experiments.html', '/experiments/': 'experiments.html',
                            '/experiments.js': 'experiments.js', '/experiments.css': 'experiments.css'}.get(url.path)
                    if not name:
                        self.respond(b'Not found', 'text/plain', 404); return
                    self.respond((ASSETS / name).read_bytes(), mimetypes.guess_type(name)[0] + '; charset=utf-8'); return
                self.respond(json.dumps(data, allow_nan=False).encode())
            except (ValueError, OSError) as exc:
                self.respond(json.dumps({'error': str(exc)}).encode(), status=400)

        def log_message(self, fmt, *args):
            if str(args[1]) != '200':
                super().log_message(fmt, *args)
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=7980)
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), handler_for(Library()))
    print(f'Fogitos replay room: http://127.0.0.1:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
