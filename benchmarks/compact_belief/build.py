"""Isolated opt-in compact backup, copied from frozen Linux Adaptive."""
import difflib
from pathlib import Path
import shutil
import subprocess
import run_clock_smoke as checks
from sketch5_parallel import LINUX, save, sha

SUPPORT = Path(__file__).resolve().parent


def patch(snapshot, output):
    shutil.copytree(LINUX/'incumbent', snapshot)
    shutil.copy2(SUPPORT/'compact.hpp', snapshot/'native/compact_backup.hpp')
    changes = []

    def edit(name, replacements):
        path = snapshot/'native'/name
        before = text = path.read_text()
        for old, new in replacements:
            text = checks.replace_once(text, old, new)
        path.write_text(text)
        changes.extend(difflib.unified_diff(before.splitlines(True), text.splitlines(True),
                       fromfile='frozen/native/'+name, tofile='candidate/native/'+name))

    edit('adaptive.hpp', [
        ('inline void observe_pool(Pool& p,', '}\n#include "compact_backup.hpp"\nnamespace obscuro {\ninline void observe_pool(Pool& p,'),
        ('    bool adaptive=false,parallel=true,diagnostics=false;',
         '    bool adaptive=false,parallel=true,diagnostics=false;\n    bool compact_backup_enabled=false;'),
        ('    Recovery recovery;', '    Recovery recovery;\n    CompactKnowledge compact;\n    RNG compact_random;'),
        ('fallback(side,rng()),recovery(belief,sampling),model(',
         'fallback(side,rng()),recovery(belief,sampling),compact(side),compact_random(opt.seed^0x4c6b19a8ULL),model('),
        ('        if(options.adaptive){pending_move=move;fallback.record(move);}',
         '        if(options.adaptive){if(options.compact_backup_enabled)compact.record(move,fallback);pending_move=move;fallback.record(move);}'),
        ('for(auto& view:observations){fallback.observe(view);history=',
         'for(auto& view:observations){if(options.compact_backup_enabled)compact.observe(view);fallback.observe(view);history='),
        ('        if(!solved)fallbacks++;', '''        if(options.compact_backup_enabled){
            last_metrics.text("compactMode","normal-search");
            last_metrics.set("compactObservations",compact.observations);
            last_metrics.set("compactPlies",compact.plies);
            last_metrics.set("compactEnemyTotal",compact.total);
            if(!solved){
                double end=std::min(now()+1.,turn_end-.05);
                auto backup=compact_backup(compact,fallback,*evaluators[0],compact_random,end);
                move=backup.move;
                for(const auto& entry:backup.metrics.fields)last_metrics.fields[entry.first]=entry.second;
            }
        }
        if(!solved)fallbacks++;''')])
    edit('obscuro.cpp', [
        ('            else if(flag=="--seconds")',
         '            else if(flag=="--compact-backup")options.compact_backup_enabled=true;\n            else if(flag=="--seconds")'),
        ('        if(!diagnostic.empty())return probe',
         '''        if(options.compact_backup_enabled&&(!options.adaptive||options.opponent_model||options.recovery_checkpoints||
            options.threat_retention||options.king_retention||options.risk_guard>=0))
            throw std::runtime_error("Compact backup requires independent research mode");
        if(!diagnostic.empty())return probe''')])
    (output/'candidate.patch').write_text(''.join(changes))


def build(output, slot_fd):
    shutil.copytree(SUPPORT, output/'support-source', ignore=shutil.ignore_patterns('__pycache__'))
    snapshot = output/'candidate'
    preflight = output/'preflight';preflight.mkdir()
    patch(snapshot, output)
    checks.DEST = preflight;checks.CHAMPION = LINUX/'incumbent';checks.SNAPSHOT = snapshot
    binary = snapshot/'reference/assets/obscuro'
    checks.run_checked(['g++', '-std=c++17', '-O3', '-DNDEBUG', '-pthread',
                        str(snapshot/'native/obscuro.cpp'), '-o', str(binary)], 'build-candidate')
    for name, source in [('native-tests', snapshot/'native/tests.cpp'), ('compact-tests', SUPPORT/'tests.cpp')]:
        target = preflight/name
        checks.run_checked(['g++', '-std=c++17', '-O2', '-pthread', '-I', str(snapshot/'native'),
                            str(source), '-o', str(target)], 'build-'+name)
        checks.run_checked([str(target)], name)
    parity = checks.compare_fixed('g++')
    checks.run_checked(['g++', '-std=c++17', '-O2', '-pthread', '-I', str(snapshot/'native'),
                        str(SUPPORT/'probe.cpp'), '-o', str(preflight/'compact-probe')], 'build-probe')
    checks.run_checked(['g++', '-std=c++17', '-O2', '-pthread', '-I', str(snapshot/'native'),
                        str(SUPPORT/'engine_diagnostic.cpp'), '-o', str(preflight/'engine-probe')], 'build-engine-probe')
    manifest = {'binarySha256': sha(binary),
                'compiler': subprocess.check_output(['g++', '--version'], text=True).splitlines()[0],
                'sourceSha256': {str(p.relative_to(snapshot)): sha(p)
                                for p in (snapshot/'native').glob('*') if p.is_file()}}
    save(snapshot/'linux-build.json', manifest);save(binary.parent/'obscuro-manifest.json', manifest)
    save(preflight/'summary.json', {'passed': True, 'defaultOffParity': parity,
                                   'binarySha256': sha(binary), 'defaultChanged': False})
    return snapshot
