"""Build full private-history recovery on the frozen repair-only snapshot."""
import difflib
from pathlib import Path
import shutil
import subprocess

import run_clock_smoke as checks
from sketch5_parallel import ROOT, LINUX, save, sha

PARENT = ROOT / 'results/sketch5-reliability-repairs-2026-10-26/candidate'
SUPPORT = Path(__file__).resolve().parent


def build(output, slot_fd):
    snapshot = output / 'candidate'
    preflight = output / 'preflight'
    preflight.mkdir()
    shutil.copytree(PARENT, snapshot)
    shutil.copy2(SUPPORT / 'recovery.hpp', snapshot / 'native/support_recovery.hpp')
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
        ('#include "belief_updates.hpp"', '#include "belief_updates.hpp"\n#include "support_recovery.hpp"'),
        ('    bool reliability_fixes=false;', '    bool reliability_fixes=false;\n    bool support_recovery=false;'),
        ('    BeliefUpdates belief_updates;',
         '    BeliefUpdates belief_updates;\n    SupportRecovery support_recovery;\n'
         '    double support_turn_end=0.,support_save_budget=0.;'),
        ('        if(deadline-now()>.1+belief.states.size()*1e-7)recovery.save(cursor);',
         '''        if(options.support_recovery&&count<belief.states.size()&&support_save_budget>.001){
            double start=now();
            support_recovery.save(belief,belief_updates.completed,
                std::min({deadline-.02,support_turn_end-.02,start+support_save_budget}));
            support_save_budget=std::max(0.,support_save_budget-(now()-start));
        }
        if(deadline-now()>.1+belief.states.size()*1e-7)recovery.save(cursor);'''),
        ('        std::vector<std::string> events;',
         '        support_turn_end=turn_end;support_save_budget=.05;\n        std::vector<std::string> events;'),
        ('            bool resuming=!belief_updates.pending.empty();',
         '''            bool resuming=!belief_updates.pending.empty();
            std::string support_view=observations.empty()?"":observations.back();
            if(options.support_recovery){
                if(pending_move)support_recovery.record(true,uci(*pending_move));
                for(const auto& view:observations)support_recovery.record(false,view);
            }'''),
        ('            depleted=belief_updates.invalid;',
         '''            if(options.support_recovery&&belief_updates.invalid&&turn_end-now()>.1&&!support_view.empty()){
                double end=std::min({turn_end-.05,hard_end-.05,now()+std::min(1.,.2*turn_budget)});
                if(support_recovery.recover(belief,belief_updates,end,support_view)){
                    approximate=true;search->reuse_valid=false;
                    peak=std::max(peak,belief.states.size());events.push_back("support-history-recovered");
                }
            }
            depleted=belief_updates.invalid;'''),
        ('        last_metrics.set("decisionSeconds",now()-started);',
         '''        if(options.support_recovery){
            last_metrics.flag("supportRecovery",true);
            last_metrics.set("supportJournalOperations",support_recovery.journal.size());
            last_metrics.set("supportCommittedOperations",belief_updates.completed);
            last_metrics.set("supportRecoveryAttempts",support_recovery.attempts);
            last_metrics.set("supportRecoverySuccesses",support_recovery.successes);
            last_metrics.set("supportRecoveryLastSeconds",support_recovery.last_seconds);
            last_metrics.text("supportRecoveryLastError",support_recovery.last_error);
        }
        last_metrics.set("decisionSeconds",now()-started);'''),
    ])
    edit('obscuro.cpp', [
        ('            else if(flag=="--reliability-fixes")',
         '            else if(flag=="--support-recovery")options.support_recovery=true;\n            else if(flag=="--reliability-fixes")'),
        ('        if(!diagnostic.empty())return probe',
         '        if(options.support_recovery&&!options.reliability_fixes)\n'
         '            throw std::runtime_error("Support recovery requires reliability fixes");\n'
         '        if(!diagnostic.empty())return probe'),
    ])
    (preflight / 'support-recovery.patch').write_text(''.join(patches))
    checks.DEST = preflight
    checks.CHAMPION = LINUX / 'incumbent'
    checks.SNAPSHOT = snapshot
    binary = snapshot / 'reference/assets/obscuro'
    command = ['g++', '-std=c++17', '-O3', '-DNDEBUG', '-pthread',
               str(snapshot / 'native/obscuro.cpp'), '-o', str(binary)]
    checks.run_checked(command, 'build-candidate')
    for name, source in [('native-tests', snapshot / 'native/tests.cpp'),
                         ('support-recovery-tests', SUPPORT / 'recovery_tests.cpp'),
                         ('search-eval-tests', ROOT / 'benchmarks/reliability_fixes/search_eval_tests.cpp')]:
        target = preflight / name
        checks.run_checked(['g++', '-std=c++17', '-O2', '-pthread', '-I', str(snapshot / 'native'),
                            str(source), '-o', str(target)], 'build-' + name)
        args = [str(snapshot / 'reference/assets/stockfish14')] if name == 'search-eval-tests' else []
        checks.run_checked([str(target), *args], name)
    compatibility = checks.compare_fixed('g++')
    checks.run_checked(['g++', '-std=c++17', '-O2', '-pthread', '-I', str(snapshot / 'native'),
                        str(SUPPORT / 'replay_probe.cpp'), '-o', str(preflight / 'recovery-probe')], 'build-recovery-probe')
    manifest = {'command': command, 'binarySha256': sha(binary),
                'compiler': subprocess.check_output(['g++', '--version'], text=True).splitlines()[0],
                'sourceSha256': {str(p.relative_to(snapshot)): sha(p) for p in (snapshot / 'native').glob('*')
                                 if p.suffix in ('.cpp', '.hpp')}}
    save(snapshot / 'linux-build.json', manifest)
    save(binary.parent / 'obscuro-manifest.json', manifest)
    save(preflight / 'summary.json', {'passed': True, 'defaultChanged': False,
         'fixedCompatibility': compatibility, 'binarySha256': sha(binary)})
    save(snapshot / 'snapshot.json', {'parent': str(PARENT.relative_to(ROOT)),
         'purpose': 'Opt-in bounded full-checkpoint replay through complete private history',
         'files': {str(p.relative_to(snapshot)): sha(p) for p in snapshot.rglob('*')
                   if p.is_file() and p.name != 'snapshot.json'}})
    return snapshot
