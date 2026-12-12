"""One isolated rule repair: remote build, differential gates, then balanced games."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save
from benchmarks.misty_arena_terminal import build


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting for compute', attempts=[], stages={}, selected=None)
    def record(**kwargs):
        state.update(kwargs, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', state)
    record()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan); save(out/'protocol.json', plan)
            for name in plan['expectedFilesSha256']:
                if name.startswith('benchmarks/'):
                    target=out/'source-snapshot'/name
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(ROOT/name,target)
            save(out/'hardware.json', hardware_gate())
            assert read(ROOT/plan['parentGate'])['passed']
            assert sha(ROOT/plan['parentArchive']) == plan['parentSha256']
            manifest = read(ROOT/plan['manifest']); python = Path(manifest['python'])
            admission = HostAdmission(plan['hostAdmission'], [126,127,254,255], out/'host-admission')
            pins = {}
            def verify():
                verify_files(plan)
                for path, digest in pins.items(): assert sha(ROOT/path) == digest, path
            def run(label, cmd, timeout, timed=False):
                verify()
                if timed:
                    record(status='waiting for host readiness', active=None, pending=label)
                    admission.wait(label)
                record(status='running', active=label, pending=None)
                attempt = dict(id=label, status='running'); state['attempts'].append(attempt); record()
                result = run_logged(cmd, out/label, 0, timeout=timeout, slot_fd=fd)
                attempt.update(result, status='completed' if result['returncode']==0 else 'failed'); record(active=None)
                assert result['returncode'] == 0, label
                assert result['peakProcessTreeRssBytes'] < 6*1024**3, label
                verify()
                return out/label
            changed = build.prepare(plan)
            candidate = ROOT/plan['build']/'candidate'
            toolchain = ROOT/'.build/misty-5ba2c31-v1'
            env = ['env', f'CARGO_HOME={toolchain}/cargo', f'RUSTUP_HOME={toolchain}/rustup',
                'CARGO_BUILD_JOBS=2','RAYON_NUM_THREADS=4','OPENBLAS_NUM_THREADS=1','MALLOC_ARENA_MAX=2',
                f'CARGO_TARGET_DIR={candidate}/target',f'PATH={toolchain}/cargo/bin:{python.parent}:'+os.environ['PATH']]
            run('build', [*env, python.parent/'maturin', 'build', '--release','--locked','--offline',
                '--manifest-path',candidate/'source/fow_rust/Cargo.toml','--interpreter',python,
                '--out',candidate/'wheels'], plan['buildSeconds'])
            build.unpack(candidate)
            for arm in ('parent','candidate'):
                path = ROOT/plan['build']/arm
                pins.update({str(p.relative_to(ROOT)):sha(p) for sub in ('source','native')
                    for p in (path/sub).rglob('*') if p.is_file() and '__pycache__' not in p.parts})
                save(out/(arm+'-runtime.json'), dict(arms=dict(combined=dict(build=str(path.relative_to(ROOT)),combined=True))))
            save(out/'manifest.json', dict(hashes=pins, changed=changed, flag='FOW_EQ_ARENA_TERMINAL=1', defaultEnabled=False))
            def probe(kind, arm, index=0):
                label = f'{kind}-{arm}-{index}'
                folder = run(label,[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,
                    ROOT/'benchmarks/misty_arena_terminal/probe.py','--plan',args.plan.resolve(),
                    '--arm',arm,'--kind',kind,'--index',index,'--output',out/label/'result.json'],
                    300, timed=(kind=='turn'))
                result = read(folder/'result.json'); assert result['passed']; return result
            old = probe('native','parent'); off = probe('native','off'); on = probe('native','on')
            assert old['fingerprint'] == off['fingerprint'], 'Disabled native parity'
            arithmetic = probe('arithmetic','on')
            turns = []
            for index in range(len(plan['cases'])):
                old = probe('turn','parent',index); off = probe('turn','off',index); on_turn = probe('turn','on',index)
                assert old['fingerprint'] == off['fingerprint'], 'Disabled whole-controller parity'
                turns.append(dict(index=index,changed=off['fingerprint']!=on_turn['fingerprint'],
                    moveChanged=off['fingerprint']['move']!=on_turn['fingerprint']['move']))
            save(out/'preflight.json',dict(passed=True,royal=on,turns=turns,
                reachCases=len(arithmetic['reach']['cases']),seedOnce=arithmetic['seedOnce'],strengthEvidence=False))
            game_plan = dict(manifest=plan['manifest'], opponents=['parent'], smoke=plan['smoke'], screen=plan['screen'], bots={})
            for name, arm in (('candidate','candidate'),('parent','parent')):
                game_plan['bots'][name] = dict(kind='bounded-misty', label='Fogitos EP '+('arena-terminal' if name=='candidate' else 'parent'),
                    adapter='benchmarks/misty_arena_terminal/adapter.py',flags=
                    (['--arena-terminal'] if name=='candidate' else [])+['--seed-once','--correctness-plan',
                    str((out/(arm+'-runtime.json')).relative_to(ROOT)),'--correctness-arm','combined',*plan['baseFlags']])
            save(out/'game-plan.json',game_plan); games=[]
            for phase, count, seed_start in (('smoke',8,plan['safetySeed']),('screen',24,plan['screenSeed'])):
                state['stages'][phase]=dict(games=0,expectedGames=count,points=0,failures=0,partial=True)
                stage_games=[]
                for pair in range(count//2):
                    seed=seed_start+pair
                    for color in ('white','black'):
                        label=f'{phase}-{seed}-{color}'
                        folder=run(label,[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,
                            ROOT/'benchmarks/misty_seed_once/match.py','--plan',out/'game-plan.json',
                            '--opponent','parent','--stage',phase,'--seed',seed,'--color',color,
                            '--output',out/label/'game'],plan['gameSeconds'],timed=True)/'game'
                        audit=read(folder/'audit.json'); assert audit['passed']
                        game=read(folder/'summary.json')['games'][0];assert not game['failure'] and game['score'] is not None
                        for path in folder.glob('*metrics.jsonl'):
                            rows=[json.loads(line) for line in path.read_text().splitlines()]
                            enabled='-opponent-metrics' not in path.name
                            assert all(r['arenaTerminal']==enabled for r in rows)
                        record_game={k:v for k,v in game.items() if k!='metrics'}
                        games.append(record_game);stage_games.append(record_game);save(out/'games.json',games)
                        state['stages'][phase].update(games=len(stage_games),points=sum(g['score'] for g in stage_games),
                            wins=sum(g['score']==1 for g in stage_games),draws=sum(g['score']==.5 for g in stage_games),
                            losses=sum(g['score']==0 for g in stage_games),partial=len(stage_games)<count)
                        record()
            verify(); passed=state['stages']['screen']['points']>=15
            save(out/'gate.json',dict(passed=passed,completed=True,stages=state['stages'],
                selection='eligible for fresh confirmation and other-opponent validation' if passed else 'below advancement',
                defaultChanged=False,uploaded=False,confirmationLaunched=False))
            record(status='completed; candidate not promoted',selected='arena-terminal' if passed else None)
    except BaseException as exc:
        record(status='failed; preserve evidence and stop',error=repr(exc),active=None);raise


if __name__ == '__main__':
    main()
