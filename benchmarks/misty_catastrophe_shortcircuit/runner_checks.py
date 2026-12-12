"""Local orchestration fault tests; all game/probe outputs are explicitly fake."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save


def routing():
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as entry
    from benchmarks.misty_catastrophe_shortcircuit.adapter import REQUIRED
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    from benchmarks.misty_idle_budget import policy
    from benchmarks.misty_seed_once import adapter as downstream
    parent = policy.Controller
    args = ['--seed-once','--correctness-plan','registered.json','--correctness-arm','combined',
            *REQUIRED,'--seed','71480101']
    for enabled in (False, True):
        calls = []
        def check():
            assert sys.argv == [downstream.__file__, *args]
            if enabled:
                assert policy.Controller.func is Controller
                assert policy.Controller.keywords == {'catastrophe_shortcircuit': True}
            else:
                assert policy.Controller is parent
            calls.append(True)
        with patch.object(policy,'Controller',parent), patch.object(downstream,'main',check), \
                patch.object(sys,'argv',[entry.__file__,*(['--catastrophe-shortcircuit'] if enabled else []),*args]):
            entry.main()
        assert calls == [True] and policy.Controller is parent
    for invalid in ([], ['--seed-once'], [*args[:3], '--correctness-arm','seed',*args[5:]]):
        with patch.object(sys,'argv',[entry.__file__,'--catastrophe-shortcircuit',*invalid]):
            try:
                entry.main()
            except ValueError:
                pass
            else:
                raise AssertionError('Incomplete/wrong parent accepted')
    return dict(passed=True, defaultOffRoute=True, enabledRoute=True, invalidParentsRejected=3)


def simulated_study(kind):
    from benchmarks.misty_catastrophe_shortcircuit import study
    with tempfile.TemporaryDirectory(prefix='fow-shortcut-harness-') as directory:
        root = Path(directory); out = root/'results/test'
        manifest = root/'manifest.json'; save(manifest,dict(python=sys.executable))
        prerequisite = root/'prerequisite.json'; save(prerequisite,dict(passed=True))
        plan = dict(id='fake-study',status='registered',output='results/test',build='.build/test',
            manifest='manifest.json',expectedFilesSha256={},prerequisites=['prerequisite.json'],
            hostAdmission={},probeSeconds=1,gameSeconds=1,baseFlags=[],
            cases=[dict(iterations=512),dict(iterations=None)],
            smoke=dict(base=30,increment=.3,maxPlies=10),screen=dict(base=180,increment=2,maxPlies=10),
            safetySeed=1,screenSeed=10)
        if kind == 'draft':
            plan['status'] = 'draft'
        path = root/'plan.json'; save(path,plan)
        calls = []; game_calls = []
        @contextmanager
        def held(_label):
            yield 123  # Outer diagnostic holds the real compute lock.
        class Admission:
            def __init__(self,*args):
                pass
            def wait(self,label):
                if kind == 'host_reject':
                    raise RuntimeError('injected host admission stop')
        def fake_run(command, folder, lane, **kwargs):
            command = [str(v) for v in command]; calls.append(command)
            assert lane == 0 and kwargs['slot_fd'] == 123
            folder.mkdir(parents=True,exist_ok=False)
            def option(name):
                return command[command.index(name)+1]
            if 'combined_probe.py' in ' '.join(command):
                result = dict(passed=True,before={'same':True},fingerprint={'roots':['private'], 'move':'a2a3'},decision={'decisionSeconds':.1})
                if kind == 'parity_mismatch' and option('--arm') == 'on':
                    result['fingerprint']['move'] = 'a2a4'
                save(Path(option('--output')),result)
                if kind == 'controller_nonzero':
                    return dict(returncode=1,peakProcessTreeRssBytes=1)
            else:
                game_calls.append(command); game = Path(option('--output')); game.mkdir()
                if kind != 'missing_summary':
                    save(game/'summary.json',dict(games=[dict(seed=int(option('--seed')),color=option('--color'),
                        score=0. if kind == 'game_forfeit' else 1.,failure='candidate' if kind == 'game_forfeit' else None)]))
                save(game/'audit.json',dict(passed=kind != 'audit_failure'))
                if kind != 'missing_metrics':
                    (game/'fake-metrics.jsonl').write_text(json.dumps({'catastropheShortcircuit':{'enabled':kind != 'flag_inactive'}})+'\n')
                    (game/'fake-opponent-metrics.jsonl').write_text('{}\n')
                if kind == 'game_nonzero':
                    return dict(returncode=1,peakProcessTreeRssBytes=1)
            return dict(returncode=0,peakProcessTreeRssBytes=1)
        error = None
        with patch.object(study,'ROOT',root),patch.object(study,'compute_slot',held), \
                patch.object(study,'verify_files',lambda plan: None), \
                patch.object(study,'hardware_gate',lambda: {'fake':True}), \
                patch.object(study,'extract',lambda plan: {}), \
                patch.object(study,'HostAdmission',Admission),patch.object(study,'run_logged',fake_run), \
                patch.object(sys,'argv',[study.__file__,'--plan',str(path)]):
            try:
                study.main()
            except (AssertionError,RuntimeError) as exc:
                error = repr(exc)
        if kind == 'draft':
            assert error and not out.exists() and not calls
        else:
            progress = json.loads((out/'progress.json').read_text())
            if kind == 'good':
                assert error is None and len(game_calls) == 32
                gate = json.loads((out/'gate.json').read_text())
                assert gate['passed'] and gate['goalAchieved'] is False and gate['confirmationLaunched'] is False
                assert progress['stages']['screen']['games'] == 24
            else:
                assert error and progress['status'].startswith('failed') and not (out/'gate.json').exists()
                assert len(game_calls) <= 1
                if kind == 'game_forfeit':
                    assert progress['stages']['smoke']['failures'] == 1
                    assert len(json.loads((out/'games.json').read_text())) == 1
                if kind == 'missing_summary':
                    assert progress['stages']['smoke']['unreportedAttempts'] == 1
                if kind == 'host_reject':
                    assert not calls
        return dict(kind=kind,passed=True,mockedGameCalls=len(game_calls),newGames=0)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--child',action='store_true'); args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.child:
        result = dict(passed=True,routing=routing(),scenarios=[simulated_study(k) for k in plan['scenarios']],
            actualGames=0,actualLinuxValidation=False,strengthEvidence=False)
        save(ROOT/plan['output']/'gate.json',result); return
    with locked_job(args.plan) as job:
        job.run('checks',[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),'--child'],60)


if __name__ == '__main__':
    main()
