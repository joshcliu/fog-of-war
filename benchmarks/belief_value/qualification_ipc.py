"""Fixed-work parity of logging on/off on preregistered private histories."""
import argparse
import json
from pathlib import Path
import resource
import selectors
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.continuation_value.worker_v3 import Actor, transcript
from benchmarks.continuation_value.study_v3 import save
from benchmarks.continual_search.startup_admission import startup_slot
from benchmarks.belief_value.audit import private_record, check_hashes
from benchmarks.belief_value.ipc import Recorder


class Probe(Actor):
    def __init__(self, plan, case, folder, admission, enabled):
        self.proc = None; self.recorder = None; self.folder = folder; folder.mkdir(exist_ok=False)
        self.log = (folder/'private-rpc.jsonl').open('x'); self.err = (folder/'stderr.txt').open('x')
        self.selector = selectors.DefaultSelector()
        # Off arm uses the previously qualified JSON actor without this wrapper.
        script = 'benchmarks/belief_value/launch_ipc.py' if enabled else 'benchmarks/continuation_value/actor_v3.py'
        command = [str(ROOT/plan['python']), '-I', '-S', '-B', str(ROOT/script),
                   '--payload', str(ROOT/plan['payload']), '--seed', str(case['seed']),
                   '--metrics', str(folder/'metrics.jsonl')]
        if enabled:
            self.recorder = Recorder(folder/'belief.jsonl')
            command += ['--private-socket', str(self.recorder.address), '--json-interface']
        save(folder/'command.json', command)
        try:
            with startup_slot(admission, 2, folder/'startup.jsonl', case['side'], 300):
                self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=self.err, text=True, bufsize=1, cwd=folder)
                self.selector.register(self.proc.stdout, selectors.EVENT_READ)
                self.send(dict(side=case['side'])); ready = self.read(15.)
                assert ready['ready'] and ready['pid'] == self.proc.pid
        except BaseException:
            self.close(); raise

    def close(self):
        try:super().close()
        finally:
            if self.recorder is not None:
                recorder,self.recorder=self.recorder,None
                save(self.folder/'ipc-drain.json',recorder.finish())


def run(plan, case, out, admission):
    replay = json.loads((ROOT/case['replay']).read_text())
    private = transcript(replay, case['side'], case['ply']); results = []
    for enabled in (False, True):
        folder = out/('on' if enabled else 'off')
        actor = Probe(plan, case, folder, admission, enabled)
        try:
            restored = actor.call(dict(op='restore', seconds=120., **private), 125.)
            assert restored['complete'] and restored['observation'] == replay['frames'][case['ply']][case['side']]
            result = actor.call(dict(op='play', clock=180., increment=2., iterations=16), 8.)
            row = result['row']
            assert row['source'] == 'search' and not row['searchInterrupted'] and not row['error']
            assert row['iterations'] == 16 and result['seconds'] <= row['budgetSeconds']+.3
            save(folder/'decision.json', result)
            results.append(dict(fixedSearch=result['fixedSearch'], roots=row['roots'], digest=row['digest'],
                                worlds=row['currentWorlds'], snapshot=row['snapshot']))
            actor.close(); actor = None
            assert json.loads((folder/'exit.json').read_text())['returncode'] == 0
            if enabled:
                record = check_hashes(folder/'belief.jsonl', [row])[0]
                private_record(record, row, restored['observation'], case['side'])
                assert record['privateInputs'] == [] and record['boards']
                # Reject malformed data rather than letting corrupt features
                # quietly enter a later fit. Each perturbation is independent.
                import copy
                rejected = []
                for kind in ('view', 'action', 'indices', 'board', 'rng', 'raw'):
                    changed = copy.deepcopy(record)
                    if kind == 'view': changed['observation'] = '?'*64
                    elif kind == 'action': changed['selected'] = 'a1a8'
                    elif kind == 'indices': changed['indices'][0] = changed['population']
                    elif kind == 'board': changed['boards'][0] = '8/8/8/8/8/8/8/K6k w - - 0 1'
                    elif kind == 'rng': changed['stateUnchanged'] = False
                    else: changed['rawSearch']['value'] = 2.
                    try: private_record(changed, row, restored['observation'], case['side'])
                    except (AssertionError, ValueError): rejected.append(kind)
                    else: raise AssertionError('Auditor accepted corrupt '+kind)
                save(folder/'negative-controls.json', rejected)
        finally:
            if actor is not None: actor.close()
    assert results[0] == results[1], 'Logging changed fixed-work search'
    return dict(passed=True, case=case['id'], exactRawSearchParity=True, negativeControls=6)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--index', type=int, required=True); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    resource.setrlimit(resource.RLIMIT_AS, (6*1024**3, 6*1024**3))
    from benchmarks.misty_thp.launch import state
    assert state() == 1, 'Worker THP policy was not inherited'
    save(a.output/'process-policy.json', dict(thpDisabled=True, state=state()))
    # The referee-side Python uses only the frozen chess dependency.
    sys.path.append(str(ROOT/plan['payload']/'runtime/site-packages'))
    save(a.output/'result.json', run(plan, plan['qualification'][a.index], a.output,
                                    ROOT/plan['output']/'startup-slots'))


if __name__ == '__main__': main()
