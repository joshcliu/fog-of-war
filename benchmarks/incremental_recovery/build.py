"""Build an opt-in resumable recovery snapshot; preserve all earlier attempts."""
import difflib
from pathlib import Path
import shutil
import subprocess

import run_clock_smoke as checks
from sketch5_parallel import ROOT, LINUX, save, sha

PARENT = ROOT / 'results/sketch5-support-recovery-2026-10-26/candidate'
SUPPORT = Path(__file__).resolve().parent


def build(output, slot_fd):
    snapshot = output / 'candidate'
    preflight = output / 'preflight'
    preflight.mkdir()
    shutil.copytree(PARENT, snapshot)
    shutil.copy2(SUPPORT / 'recovery.hpp', snapshot / 'native/incremental_recovery.hpp')
    patches = []

    def edit(name, replacements):
        path = snapshot / 'native' / name
        before = text = path.read_text()
        for old, new in replacements:
            text = checks.replace_once(text, old, new)
        path.write_text(text)
        patches.extend(difflib.unified_diff(before.splitlines(True), text.splitlines(True),
                       fromfile='a/native/' + name, tofile='b/native/' + name))

    edit('adaptive.hpp', [
        ('#include "support_recovery.hpp"', '#include "support_recovery.hpp"\n#include "incremental_recovery.hpp"'),
        ('    bool support_recovery=false;', '    bool support_recovery=false;\n    bool incremental_recovery=false;'),
        ('    SupportRecovery support_recovery;', '    IncrementalRecovery support_recovery;'),
        ('        recovery.limit=opt.recovery_checkpoints;',
         '        support_recovery.enabled=opt.incremental_recovery;\n        recovery.limit=opt.recovery_checkpoints;'),
        ('        last_metrics.set("decisionSeconds",now()-started);',
         '''        if(options.incremental_recovery){
            last_metrics.flag("incrementalRecovery",true);
            last_metrics.set("incrementalRecoveryCalls",support_recovery.calls);
            last_metrics.set("incrementalRecoveryResumes",support_recovery.resumes);
            last_metrics.set("incrementalRecoveryResumedSuccesses",support_recovery.resumed_successes);
            last_metrics.set("incrementalRecoveryOperations",support_recovery.completed_operations);
            last_metrics.set("incrementalRecoveryChildren",support_recovery.generated_children);
            last_metrics.set("incrementalRecoveryEpisodeCalls",support_recovery.episode_calls);
            last_metrics.set("incrementalRecoveryCapacityBlocks",support_recovery.capacity_blocks);
            last_metrics.set("incrementalRecoveryExpiredEpisodes",support_recovery.expired_episodes);
            last_metrics.set("incrementalRecoveryInvariantFailures",support_recovery.invariant_failures);
            last_metrics.set("incrementalRecoveryRetiredNodes",support_recovery.retired_nodes());
            last_metrics.flag("incrementalRecoveryActive",support_recovery.has_active());
            last_metrics.text("incrementalRecoveryPhase",support_recovery.phase_name());
            last_metrics.set("incrementalRecoveryCursor",support_recovery.active_cursor());
            last_metrics.set("incrementalRecoveryInputCursor",support_recovery.input_cursor());
            last_metrics.set("incrementalRecoveryMaterializeCursor",support_recovery.materialize_cursor());
            last_metrics.set("supportCheckpointStates",support_recovery.checkpoint_states());
            last_metrics.set("supportCheckpointLastSaveSeconds",support_recovery.last_save_seconds);
            last_metrics.text("supportCheckpointLastSaveError",support_recovery.last_save_error);
        }
        last_metrics.set("decisionSeconds",now()-started);'''),
    ])
    edit('obscuro.cpp', [
        ('            else if(flag=="--support-recovery")',
         '            else if(flag=="--incremental-recovery")options.incremental_recovery=true;\n            else if(flag=="--support-recovery")'),
        ('        if(!diagnostic.empty())return probe',
         '        if(options.incremental_recovery&&!options.support_recovery)\n'
         '            throw std::runtime_error("Incremental recovery requires support recovery");\n'
         '        if(!diagnostic.empty())return probe'),
    ])
    (preflight / 'incremental-recovery.patch').write_text(''.join(patches))
    checks.DEST = preflight
    checks.CHAMPION = LINUX / 'incumbent'
    checks.SNAPSHOT = snapshot
    binary = snapshot / 'reference/assets/obscuro'
    command = ['g++', '-std=c++17', '-O3', '-DNDEBUG', '-pthread',
               str(snapshot / 'native/obscuro.cpp'), '-o', str(binary)]
    checks.run_checked(command, 'build-candidate')
    for name, source in [('native-tests', snapshot / 'native/tests.cpp'),
                         ('incremental-recovery-tests', SUPPORT / 'recovery_tests.cpp'),
                         ('support-recovery-tests', ROOT / 'benchmarks/support_recovery/recovery_tests.cpp'),
                         ('search-eval-tests', ROOT / 'benchmarks/reliability_fixes/search_eval_tests.cpp')]:
        target = preflight / name
        checks.run_checked(['g++', '-std=c++17', '-O2', '-pthread', '-I', str(snapshot / 'native'),
                            str(source), '-o', str(target)], 'build-' + name)
        args = [str(snapshot / 'reference/assets/stockfish14')] if name == 'search-eval-tests' else []
        checks.run_checked([str(target), *args], name)
    compatibility = checks.compare_fixed('g++')
    # Separately verify the inherited recovery mode while the new flag is off.
    compat = preflight / 'parent-mode-compatibility'
    compat.mkdir()
    source = (checks.SUPPORT / 'replay_probe.cpp').read_text()
    source = checks.replace_once(source, 'opt.adaptive=true;',
                                'opt.adaptive=true; opt.reliability_fixes=true; opt.support_recovery=true;')
    (compat / 'replay_probe.cpp').write_text(source)
    original_support = checks.SUPPORT
    checks.SUPPORT = compat
    checks.DEST = compat
    checks.CHAMPION = PARENT
    try:
        parent_compatibility = checks.compare_fixed('g++')
    finally:
        checks.SUPPORT = original_support
        checks.DEST = preflight
    checks.run_checked(['g++', '-std=c++17', '-O2', '-pthread', '-I', str(snapshot / 'native'),
                        str(SUPPORT / 'replay_probe.cpp'), '-o', str(preflight / 'recovery-probe')], 'build-recovery-probe')
    manifest = {'command': command, 'binarySha256': sha(binary),
                'compiler': subprocess.check_output(['g++', '--version'], text=True).splitlines()[0],
                'sourceSha256': {str(p.relative_to(snapshot)): sha(p) for p in (snapshot / 'native').glob('*')
                                 if p.suffix in ('.cpp', '.hpp')}}
    save(snapshot / 'linux-build.json', manifest)
    save(binary.parent / 'obscuro-manifest.json', manifest)
    save(preflight / 'summary.json', {'passed': True, 'defaultChanged': False,
         'fixedCompatibility': compatibility, 'parentCompatibility': parent_compatibility,
         'binarySha256': sha(binary)})
    save(snapshot / 'snapshot.json', {'parent': str(PARENT.relative_to(ROOT)),
         'purpose': 'Opt-in exact recovery with progress preserved across turn deadlines',
         'files': {str(p.relative_to(snapshot)): sha(p) for p in snapshot.rglob('*')
                   if p.is_file() and p.name != 'snapshot.json'}})
    return snapshot
