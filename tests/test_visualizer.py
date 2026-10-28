"""Replay integrity and read-only local HTTP boundaries; no bot computation."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

spec = importlib.util.spec_from_file_location('visualize', Path(__file__).resolve().parents[1] / 'scripts/visualize.py')
viewer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(viewer)


class VisualizerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder = self.root / 'results/confirm-roots128-44001'
        self.folder.mkdir(parents=True)
        self.path = self.folder / '44001-black.json'
        self.data = {'white': 'research', 'black': 'research', 'result': '0-1', 'reason': 'King capturable',
                     'protocol': {'events': ['not needed by the viewer']},
                     'frames': [{'ply': 0, 'board': 'R' + '-' * 62 + 'k', 'white': 'R' + '?' * 63,
                                 'black': '?' * 63 + 'k', 'move': None, 'clocks': [180, 180]},
                                {'ply': 1, 'board': '-R' + '-' * 61 + 'k', 'white': '-R' + '?' * 62,
                                 'black': '?' * 63 + 'k', 'move': 'a1b1', 'clocks': [181, 180]}]}
        self.path.write_text(json.dumps(self.data))
        (self.folder / 'config.json').write_text(json.dumps({'worlds': 128, 'opponent_worlds': 256}))
        self.library = viewer.Library(self.root)

    def test_exact_observations_and_color_assignment(self):
        item = self.library.catalog()[0]
        self.assertEqual(item['black'], 'Adaptive · 128 worlds')
        self.assertEqual(item['white'], 'Adaptive · 256 worlds')
        data = self.library.replay(item['path'])
        self.assertEqual(data['frames'], self.data['frames'])
        self.assertNotIn('protocol', data)

    def test_search_metrics_follow_candidate_color(self):
        (self.folder / '44001-black-metrics.jsonl').write_text('{"move":"h8g8","positions":4}\n')
        (self.folder / '44001-black-opponent-metrics.jsonl').write_text('{"move":"a1b1","positions":8}\n')
        metrics = self.library.replay(str(self.path.relative_to(self.root)))['metrics']
        self.assertEqual(metrics['black'][0]['positions'], 4)
        self.assertEqual(metrics['white'][0]['move'], 'a1b1')

    def test_incomplete_files_are_retried_and_not_indexed(self):
        new = self.folder / '44001-white.json'
        new.write_text('{"frames":')
        self.assertEqual(len(self.library.catalog()), 1)
        new.write_text(json.dumps(self.data)); self.library.last_scan = -float('inf')
        self.assertEqual(len(self.library.catalog()), 2)

    def test_paths_and_symlinks_cannot_escape_replay_roots(self):
        secret = self.root / 'private.json'; secret.write_text(json.dumps(self.data))
        for name in ['private.json', 'results/../private.json', '/etc/passwd']:
            with self.assertRaises(ValueError): self.library.replay(name)
        link = self.folder / '44002-white.json'; link.symlink_to(secret)
        with self.assertRaises(ValueError): self.library.replay(str(link.relative_to(self.root)))

    def test_board_and_move_validation(self):
        self.assertTrue(viewer.valid_replay(self.data))
        for invalid in [None, {}, {'frames': []}, {'frames': [None]}]:
            self.assertFalse(viewer.valid_replay(invalid))
        self.data['frames'][1]['white'] = '?' * 63
        self.assertFalse(viewer.valid_replay(self.data))

    def test_ledger_scores_candidate_color_and_retains_incomplete_stop(self):
        (self.folder / 'summary.json').write_text(json.dumps({'games':[{'color':'black','failure':None}]}))
        stop = self.root / viewer.ROUND / 'root-budget-confirmation-user-stop-2026-10-21.json'
        stop.parent.mkdir(parents=True)
        stop.write_text(json.dumps({'status':'stopped at user request','stoppedAt':'2026-10-22T02:00:00Z','completedGames':1}))
        row = viewer.ExperimentLedger(self.library).report()['experiments'][0]
        self.assertEqual((row['wins'],row['losses'],row['points']),(1,0,1))
        self.assertEqual((row['games'],row['planned'],row['status']),(1,100,'Stopped'))
        self.assertEqual(row['candidateForfeits'],0)

    def test_ledger_distinguishes_finished_games_pair_audit_and_dead_runner(self):
        folder = self.root / viewer.CLOCK / 'clock-screen-45101'
        folder.mkdir(parents=True)
        (folder/'45101-white.json').write_text(json.dumps(self.data))
        (folder/'config.json').write_text(json.dumps({'candidate':'research','worlds':256}))
        progress = self.root / viewer.CLOCK / 'clock-eval-progress.json'
        data={'pid':os.getpid(),'status':'running screen','activeJob':'clock-screen-45101',
              'stages':{'screen':{'games':0,'candidateForfeits':0,'clockAnomalies':[]}}}
        progress.write_text(json.dumps(data))
        ledger = viewer.ExperimentLedger(self.library)
        row = next(r for r in ledger.report()['experiments'] if r['id']=='clock screen')
        self.assertEqual((row['games'],row['auditedGames'],row['status']),(1,0,'Running'))
        self.assertEqual(row['points'],0)
        data['pid']=-1;progress.write_text(json.dumps(data))
        row = next(r for r in ledger.report()['experiments'] if r['id']=='clock screen')
        self.assertEqual(row['status'],'Interrupted')

    def test_ledger_does_not_claim_pass_before_replay_catalog_catches_up(self):
        folder = self.root / viewer.CLOCK / 'clock-screen-45101';folder.mkdir(parents=True)
        (folder/'45101-white.json').write_text(json.dumps(self.data))
        (folder/'config.json').write_text('{}')
        (self.root/viewer.CLOCK/'clock-eval-progress.json').write_text(json.dumps({
            'stages':{'screen':{'games':24,'complete':True,'passesGate':True}}}))
        row = next(r for r in viewer.ExperimentLedger(self.library).report()['experiments'] if r['id']=='clock screen')
        self.assertEqual(row['status'],'Syncing')
        self.assertIsNone(row['points'])

    def test_older_runs_can_use_configuration_embedded_in_summary(self):
        (self.folder/'config.json').unlink()
        (self.folder/'summary.json').write_text(json.dumps({'config':{'candidate':'belief','opponent':'random','particles':256},'games':[{'color':'black','failure':None}]}))
        row=viewer.ExperimentLedger(self.library).report()['experiments'][0]
        self.assertEqual(row['points'],1)
        self.assertEqual(row['settings']['opponent'],'random')

    def test_depth_runner_has_pending_rows_and_does_not_overwrite_clock_results(self):
        for study, path in [('depth', viewer.DEPTH), ('clock', viewer.CLOCK)]:
            folder=self.root/path;folder.mkdir(parents=True)
            data=({'pid':os.getpid(),'status':'running safety','activeJob':'depth-safety-47001','stages':{}}
                  if study=='depth' else {'status':'screen completed; gate failed','stages':{'screen':{'games':24,'complete':True,'passesGate':False}}})
            (folder/(study+'-eval-progress.json')).write_text(json.dumps(data))
        report=viewer.ExperimentLedger(self.library).report()
        rows={r['id']:r for r in report['experiments']}
        self.assertEqual(report['runner']['activeJob'],'depth-safety-47001')
        self.assertEqual(rows['depth safety']['status'],'Running')
        self.assertEqual((rows['depth screen']['games'],rows['depth screen']['status']),(0,'Pending'))
        self.assertEqual(rows['clock screen']['auditedGames'],24)
        self.assertIsNone(rows['depth safety']['points'])

    def test_notes_are_restricted_to_plain_text_docs(self):
        docs=self.root/'docs';docs.mkdir()
        (docs/'study.md').write_text('A note with <script>untrusted()</script>')
        (self.root/'private.md').write_text('private')
        (docs/'linked.md').symlink_to(self.root/'private.md')
        ledger=viewer.ExperimentLedger(self.library)
        self.assertIn('<script>',ledger.note('study.md')['text'])
        for name in ['../private.md','linked.md','/etc/passwd','config.json']:
            with self.assertRaises(ValueError):ledger.note(name)

    def test_server_results_stay_separate_and_remote_pid_is_not_local_liveness(self):
        folder = self.root / viewer.SKETCH5 / 'depth-screen-48101'
        folder.mkdir(parents=True)
        (folder / '48101-white.json').write_text(json.dumps(self.data))
        (folder / 'config.json').write_text('{"candidate":"research"}')
        (folder.parent / 'depth-eval-progress.json').write_text(json.dumps({
            'pid': os.getpid(), 'activeJob': 'depth-screen-48101', 'status': 'running screen', 'stages': {}}))
        ledger = viewer.ExperimentLedger(self.library)
        row = next(r for r in ledger.report()['experiments'] if r['id'] == 'server screen')
        self.assertEqual(row['status'], 'Status unknown')
        self.assertEqual(row['games'], 1)
        (self.root / 'results/remote-status.json').write_text(json.dumps({
            'checkedAt': viewer.datetime.now(viewer.timezone.utc).isoformat(),
            'jobs': [{'id': 'sketch5-depth-v1', 'processPresent': True}]}))
        self.assertTrue(ledger.report()['runner']['processPresent'])
        (self.root / 'results/remote-status.json').write_text(json.dumps({
            'checkedAt': '2020-01-01T00:00:00+00:00',
            'jobs': [{'id': 'sketch5-depth-v1', 'processPresent': True}]}))
        self.assertIsNone(ledger.report()['runner']['processPresent'])

    def test_http_only_serves_viewer_and_replay_endpoints(self):
        server = viewer.ThreadingHTTPServer(('127.0.0.1', 0), viewer.handler_for(self.library))
        thread = threading.Thread(target=server.serve_forever, daemon=True);thread.start()
        try:
            base = f'http://127.0.0.1:{server.server_port}'
            with urlopen(base + '/api/games') as response:
                self.assertEqual(len(json.load(response)['games']), 1)
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
            with urlopen(base + '/') as response:
                self.assertIn(b'Board perspective', response.read())
            with urlopen(base + '/experiments') as response:
                self.assertIn(b'Experiment ledger', response.read())
            with urlopen(base + '/api/experiments') as response:
                payload=json.load(response)
                self.assertTrue(payload['readOnly'])
                self.assertEqual(payload['experiments'][0]['points'],1)
            for route, code in [('/api/replay?path=../private.json', 400), ('/results/config.json', 404)]:
                with self.assertRaises(HTTPError) as error: urlopen(base + route)
                self.assertEqual(error.exception.code, code)
                error.exception.close()
        finally:
            server.shutdown(); server.server_close();thread.join()


if __name__ == '__main__':
    unittest.main()
