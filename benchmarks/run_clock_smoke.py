"""Build an isolated clock-policy snapshot, validate it, and play one game.

All expensive work holds the shared compute slot. No live source or incumbent
binary is changed. This game is excluded from every strength-selection stage.
"""
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

from compute_slot import compute_slot

ROOT = Path(__file__).resolve().parents[1]
CHAMPION = ROOT / 'results/arena-openings-v1'
STUDY = ROOT / 'results/time-management-2026-10-21'
DEST = STUDY / 'clock-smoke-46501'
SNAPSHOT = DEST / 'candidate'
SUPPORT = ROOT / 'benchmarks/time_management'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Frozen source does not match expected patch: ' + old[:90])
    return text.replace(old, new, 1)


def patch_candidate():
    shutil.copytree(CHAMPION, SNAPSHOT)
    shutil.copy2(SUPPORT / 'clock_policy.hpp', SNAPSHOT / 'native/clock_policy.hpp')
    path = SNAPSHOT / 'native/adaptive.hpp'
    before = path.read_text()
    text = replace_once(before, '#include "knowledge.hpp"',
                        '#include "knowledge.hpp"\n#include "clock_policy.hpp"')
    text = replace_once(text, 'bool adaptive=false,parallel=true,diagnostics=false;',
                        'bool adaptive=false,parallel=true,diagnostics=false;\n    bool clock_policy=false;')
    text = replace_once(text, '        double reserve=std::min(.35,',
                        '        double requested_search=clock_search_request(options.clock_policy,options.seconds,remaining,increment);\n        double reserve=std::min(.35,')
    text = replace_once(text, '        double available=turn_end-now();',
                        '        double available=turn_end-now();\n        bool search_attempted=false;\n        double effective_search=available>=.05?std::min(requested_search,available*.5):0.;')
    text = replace_once(text, '                auto result=search->solve(belief,history,',
                        '                search_attempted=true;\n                auto result=search->solve(belief,history,')
    text = replace_once(text, 'std::min(options.seconds,available*.5),options.rounds',
                        'effective_search,options.rounds')
    text = replace_once(text, '        last_metrics.set("decisionSeconds",now()-started);',
                        '        last_metrics.text("timePolicy",options.clock_policy?"clock":"fixed");\n'
                        '        last_metrics.set("requestedSearchSeconds",requested_search);\n'
                        '        last_metrics.set("effectiveSearchSeconds",search_attempted?effective_search:0.);\n'
                        '        last_metrics.set("availableAfterBeliefSeconds",available);\n'
                        '        last_metrics.set("decisionSeconds",now()-started);')
    path.write_text(text)
    patch = list(difflib.unified_diff(before.splitlines(True), text.splitlines(True),
                 fromfile='a/native/adaptive.hpp', tofile='b/native/adaptive.hpp'))
    path = SNAPSHOT / 'native/obscuro.cpp'
    before = path.read_text()
    text = replace_once(before, '            else if(flag=="--seconds")',
                        '            else if(flag=="--time-policy"){\n'
                        '                auto policy=arg();\n'
                        '                if(policy!="fixed"&&policy!="clock")throw std::runtime_error("Time policy must be fixed or clock");\n'
                        '                options.clock_policy=policy=="clock";\n'
                        '            }\n'
                        '            else if(flag=="--seconds")')
    text = replace_once(text, '<<"Research: --retained-worlds 4096 --recovery-checkpoints 0|1|2\\n"',
                        '<<"Research: --retained-worlds 4096 --recovery-checkpoints 0|1|2\\n"\n'
                        '                    <<"Time policy: --time-policy fixed|clock (default fixed; clock ceiling min(seconds,4))\\n"')
    text = replace_once(text, '        if(!diagnostic.empty())return probe',
                        '        if(options.clock_policy&&!options.adaptive)throw std::runtime_error("Clock policy requires research mode");\n'
                        '        if(!diagnostic.empty())return probe')
    path.write_text(text)
    patch += list(difflib.unified_diff(before.splitlines(True), text.splitlines(True),
                  fromfile='a/native/obscuro.cpp', tofile='b/native/obscuro.cpp'))
    (DEST / 'clock-policy.patch').write_text(''.join(patch))


def run_checked(command, label, *, input_text=None):
    print(label, flush=True)
    result = subprocess.run(command, cwd=ROOT, input=input_text, text=True,
                            capture_output=True, timeout=180)
    (DEST / (label + '.stdout')).write_text(result.stdout)
    (DEST / (label + '.stderr')).write_text(result.stderr)
    if result.returncode:
        raise RuntimeError(f'{label} failed ({result.returncode}): {result.stderr[-3000:]}')
    return result.stdout


def compare_fixed(compiler):
    source = SUPPORT / 'replay_probe.cpp'
    probes = {}
    for name, root in [('frozen', CHAMPION), ('new-fixed', SNAPSHOT)]:
        output = DEST / (name + '-probe')
        run_checked([compiler, '-std=c++17', '-O2', '-pthread', '-I', str(root / 'native'),
                     str(source), '-o', str(output)], 'build-' + name + '-probe')
        probes[name] = output
    replay = ROOT / 'results/research-round-2026-10-20/root-budget-128-41001/41001-white.json'
    frames = json.loads(replay.read_text())['frames']
    evidence = {'sourceReplay': str(replay.relative_to(ROOT)), 'replaySha256': sha(replay),
                'fixture': 'first four own decisions per color; private views and own recorded moves only',
                'rounds': 32, 'worlds': 16, 'seed': 798001, 'colors': {}}
    for color in ('white', 'black'):
        side = color == 'white'
        lines = [f'{int(side)} 32 16 798001']
        count = 0
        for i, frame in enumerate(frames[:-1]):
            lines.append('observe ' + frame[color])
            if (frame['ply'] % 2 == 0) == side:
                lines.extend(['solve', 'move ' + frames[i+1]['move']])
                count += 1
                if count == 4:
                    break
        (DEST / f'{color}-private-fixture.txt').write_text('\n'.join(lines) + '\n')
        rows = {}
        for name, root in [('frozen', CHAMPION), ('new-fixed', SNAPSHOT)]:
            output = run_checked([str(probes[name]), str(root / 'reference/assets/stockfish14')],
                                 name + '-' + color, input_text='\n'.join(lines) + '\n')
            rows[name] = [json.loads(line) for line in output.splitlines()]
        if len(rows['frozen']) != count or len(rows['new-fixed']) != count:
            raise ValueError('Compatibility fixture did not finish')
        mismatches = []
        for index, (old, new) in enumerate(zip(rows['frozen'], rows['new-fixed'])):
            for key, value in old.items():
                if 'Seconds' in key:
                    continue
                if new.get(key) != value:
                    mismatches.append({'decision': index, 'key': key, 'old': value, 'new': new.get(key)})
        evidence['colors'][color] = {'decisions': count, 'mismatches': mismatches}
        save(DEST / 'fixed-compatibility.json', evidence)
        if mismatches:
            raise ValueError('Fixed policy changed non-timing behavior: ' + str(mismatches[:3]))
    return evidence


def main():
    DEST.mkdir(parents=True, exist_ok=False)
    intent = {'createdAt': datetime.now(timezone.utc).isoformat(),
              'status': 'waiting for shared compute slot',
              'authorization': 'User requested exactly one game with the adaptive time follow-up.',
              'games': 1, 'candidateColor': 'white', 'seed': 46501,
              'clock': '180+2', 'worldsBoth': 256, 'candidatePolicy': 'clock, ceiling 4',
              'opponentPolicy': 'frozen fixed1', 'selectionEvidence': False,
              'scopeChange': 'One demonstration before full screens. Formula/controller checks and fixed compatibility precede it; the full eight-game short-clock gate remains required before the planned strength screen.',
              'defaultChanged': False, 'automationsResumed': False}
    save(DEST / 'intent.json', intent)
    try:
        with compute_slot('clock-policy preflight and one smoke game 46501') as lock_fd:
            manifest = json.loads((ROOT / 'benchmarks/plans/time-management-2026-10-21.json').read_text())
            for rel, digest in manifest['baseline']['sourceSha256'].items():
                if sha(CHAMPION / rel) != digest:
                    raise ValueError('Frozen source mismatch: ' + rel)
            for rel, digest in manifest['baseline']['artifacts'].items():
                if sha(ROOT / manifest['baseline']['artifactLocations'][rel]) != digest:
                    raise ValueError('Frozen artifact mismatch: ' + rel)
            patch_candidate()
            compiler = 'clang++' if platform.system() == 'Darwin' else 'g++'
            binary = SNAPSHOT / 'reference/assets/obscuro'
            command = [compiler, '-std=c++17', '-O3', '-DNDEBUG', '-pthread', '-Wall', '-Wextra',
                       str(SNAPSHOT / 'native/obscuro.cpp'), '-o', str(binary)]
            run_checked(command, 'build-clock-policy')
            build = {'command': command, 'binarySha256': sha(binary),
                     'compiler': subprocess.check_output([compiler, '--version'], text=True).splitlines()[0],
                     'sourceSha256': {str(p.relative_to(SNAPSHOT)): sha(p)
                                      for p in sorted((SNAPSHOT / 'native').glob('*'))
                                      if p.suffix in ('.cpp', '.hpp')}}
            save(binary.parent / 'obscuro-manifest.json', build)
            for name, source in [('clock-policy-tests', SUPPORT / 'policy_tests.cpp'),
                                 ('native-structural-tests', SNAPSHOT / 'native/tests.cpp')]:
                target = DEST / name
                run_checked([compiler, '-std=c++17', '-O2', '-pthread', '-I', str(SNAPSHOT / 'native'),
                             str(source), '-o', str(target)], 'build-' + name)
                print(run_checked([str(target)], name).strip(), flush=True)
            compatibility = compare_fixed(compiler)
            for extra in (['--time-policy', 'invalid'], ['--mode', 'reference', '--time-policy', 'clock']):
                result = subprocess.run([str(binary), *extra], input='', text=True,
                                        capture_output=True, timeout=10)
                if result.returncode == 0:
                    raise ValueError('Invalid policy accepted: ' + str(extra))
            save(SNAPSHOT / 'snapshot.json', {
                'parent': str(CHAMPION.relative_to(ROOT)), 'parentBinarySha256': manifest['baseline']['artifacts']['reference/assets/obscuro'],
                'purpose': 'isolated opt-in clock policy; not default or promoted',
                'files': {str(p.relative_to(SNAPSHOT)): sha(p) for p in SNAPSHOT.rglob('*')
                          if p.is_file() and p.name != 'snapshot.json'}})
            save(DEST / 'preflight.json', {'passed': True, 'fixedCompatibility': compatibility,
                 'formulaAndControllerTests': 'passed', 'nativeStructuralTests': 'passed',
                 'cliValidation': 'passed', 'fullShortClockGameGate': 'not run; required before strength screen',
                 'binarySha256': sha(binary), 'supportSha256': {str(p.relative_to(ROOT)): sha(p)
                    for p in [Path(__file__), *SUPPORT.glob('*')] if p.is_file()}})
            args = ['--candidate', 'research', '--opponent', 'research',
                    '--candidate-root', str(SNAPSHOT), '--baseline-root', str(CHAMPION),
                    '--pairs', '1', '--colors', 'white', '--seed', '46501', '--seconds', '4',
                    '--worlds', '256', '--opponent-worlds', '256', '--capacity', '1000000',
                    '--retained-worlds', '4096', '--base-time', '180', '--increment', '2',
                    '--max-plies', '1000', '--candidate-arg=--time-policy', '--candidate-arg=clock',
                    '--opponent-arg=--seconds', '--opponent-arg=1',
                    '--opponent-arg=--retained-worlds', '--opponent-arg=4096',
                    '--output', str(DEST / 'game')]
            command = [sys.executable, '-u', str(ROOT / 'benchmarks/reference_match.py'), *args]
            save(DEST / 'command.json', command)
            intent['status'] = 'preflight passed; single game running'
            save(DEST / 'intent.json', intent)
            print('Starting the single 180+2 game: Clock as White vs frozen Fixed 1.', flush=True)
            with (DEST / 'game-run.log').open('w') as log:
                result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                        pass_fds=(lock_fd,))
            intent['exitCode'] = result.returncode
            if not (DEST / 'game/summary.json').exists():
                raise RuntimeError('Game did not produce a summary; preserve attempt for investigation')
            summary = json.loads((DEST / 'game/summary.json').read_text())
            if len(summary['games']) != 1:
                raise ValueError('Unexpected game count')
            intent['status'] = 'completed; one demonstration game, no strength claim'
            intent['summary'] = summary['summary']
            save(DEST / 'intent.json', intent)
            print(json.dumps(intent, indent=2), flush=True)
    except Exception as error:
        intent['status'] = 'failed; not retried'
        intent['error'] = repr(error)
        save(DEST / 'intent.json', intent)
        raise


if __name__ == '__main__':
    main()
