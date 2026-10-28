"""Build two opt-in, mutually exclusive belief mechanisms on the frozen incumbent."""
import difflib
from pathlib import Path
import shutil
import subprocess
import run_clock_smoke as checks
from sketch5_parallel import ROOT, LINUX, save, sha

SUPPORT = Path(__file__).resolve().parent


def patch(snapshot, output):
    shutil.copytree(LINUX / 'incumbent', snapshot)
    shutil.copy2(SUPPORT / 'tracker.hpp', snapshot / 'native/preserved_belief.hpp')
    changes = []

    def edit(name, replacements):
        path = snapshot / 'native' / name
        before = text = path.read_text()
        for old, new in replacements:
            text = checks.replace_once(text, old, new)
        path.write_text(text)
        changes.extend(difflib.unified_diff(before.splitlines(True), text.splitlines(True),
                       fromfile='frozen/native/' + name, tofile='candidate/native/' + name))

    edit('adaptive.hpp', [
        ('#include "knowledge.hpp"', '#include "knowledge.hpp"\n#include "preserved_belief.hpp"'),
        ('    bool adaptive=false,parallel=true,diagnostics=false;',
         '    bool adaptive=false,parallel=true,diagnostics=false;\n    int preservation=0;'),
        ('    Recovery recovery;', '    Recovery recovery;\n    PreservedBelief preservation;'),
        ('fallback(side,rng()),recovery(belief,sampling),model(',
         'fallback(side,rng()),recovery(belief,sampling),preservation(side,opt.capacity,opt.preservation),model('),
        ('        if(turn_end-now()<.02){depleted=true;',
         '''        double preservation_begin=now();
        double belief_seconds=0.,recovery_seconds=0.;int recovery_attempts=0;
        if(options.preservation){
            bool was_depleted=depleted;
            if(pending_move)preservation.append(true,uci(*pending_move));
            pending_move.reset();
            for(auto& view:observations)preservation.append(false,view);
            observations.clear();
            // Same total-turn controller and 35% belief share as the incumbent.
            // All journal replay and publication are charged to this allowance.
            double deadline=std::min(turn_end-.01,started+turn_budget*.35);
            depleted=!preservation.update(belief,deadline);
            if(was_depleted&&!depleted)reset_search();
            approximate=options.preservation==2&&!preservation.deferred->complete();
            if(!depleted)peak=std::max(peak,belief.states.size());
            if(depleted)events.push_back("preserved-support-not-current");
            belief_seconds=now()-preservation_begin;
        }else{
        if(turn_end-now()<.02){depleted=true;'''),
        ('        double recovery_start=now();int recovery_attempts=0;',
         '        double recovery_start=now();'),
        ('        double recovery_seconds=now()-recovery_start,belief_seconds=now()-belief_start;',
         '        recovery_seconds=now()-recovery_start;belief_seconds=now()-belief_start;\n        }'),
        ('        last_metrics.text("implementation","cpp");',
         '''        if(options.preservation){
            auto tracked=preservation.metrics();
            for(const auto& item:tracked.fields)last_metrics.fields[item.first]=item.second;
        }
        last_metrics.text("implementation","cpp");''')])
    edit('obscuro.cpp', [
        ('            else if(flag=="--seconds")',
         '''            else if(flag=="--belief-storage"){
                if(options.preservation)throw std::runtime_error("Choose only one belief-storage mechanism");
                auto storage=arg();
                if(storage!="exact"&&storage!="backlog")throw std::runtime_error("Storage must be exact or backlog");
                options.preservation=storage=="exact"?1:2;
            }
            else if(flag=="--seconds")'''),
        ('        if(!diagnostic.empty())return probe',
         '''        if(options.preservation&&(!options.adaptive||options.opponent_model||options.recovery_checkpoints||
            options.threat_retention||options.king_retention))
            throw std::runtime_error("Independent storage experiments require research mode without other belief experiments");
        if(!diagnostic.empty())return probe''')])
    (output / 'candidate.patch').write_text(''.join(changes))


def build(output, slot_fd):
    snapshot = output / 'candidate'
    preflight = output / 'preflight'
    preflight.mkdir()
    patch(snapshot, output)
    checks.DEST = preflight
    checks.CHAMPION = LINUX / 'incumbent'
    checks.SNAPSHOT = snapshot
    binary = snapshot / 'reference/assets/obscuro'
    checks.run_checked(['g++', '-std=c++17', '-O3', '-DNDEBUG', '-pthread',
                        str(snapshot / 'native/obscuro.cpp'), '-o', str(binary)], 'build-candidate')
    for name, source in [('native-tests', snapshot / 'native/tests.cpp'),
                         ('preservation-tests', SUPPORT / 'tracker_tests.cpp')]:
        target = preflight / name
        checks.run_checked(['g++', '-std=c++17', '-O2', '-pthread', '-I', str(snapshot / 'native'),
                            str(source), '-o', str(target)], 'build-' + name)
        checks.run_checked([str(target)], name)
    parity = checks.compare_fixed('g++')
    checks.run_checked(['g++', '-std=c++17', '-O2', '-pthread', '-I', str(snapshot / 'native'),
                        str(SUPPORT / 'probe.cpp'), '-o', str(preflight / 'preservation-probe')], 'build-probe')
    manifest = {'binarySha256': sha(binary),
                'compiler': subprocess.check_output(['g++', '--version'], text=True).splitlines()[0],
                'sourceSha256': {str(p.relative_to(snapshot)): sha(p)
                                for p in (snapshot / 'native').glob('*') if p.is_file()}}
    save(snapshot / 'linux-build.json', manifest)
    save(binary.parent / 'obscuro-manifest.json', manifest)
    save(preflight / 'summary.json', {'passed': True, 'defaultOffParity': parity,
                                     'binarySha256': sha(binary), 'defaultChanged': False})
    return snapshot
