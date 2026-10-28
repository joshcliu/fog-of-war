"""Build and validate an isolated clock-dependent Stockfish depth experiment."""
from datetime import datetime, timezone
import difflib
import json
import platform
import shutil
import subprocess
from pathlib import Path

from compute_slot import compute_slot
import run_clock_smoke as checks

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'results/adaptive-depth-2026-10-22'
DEST = STUDY / 'preflight'
SNAPSHOT = STUDY / 'candidate'
SUPPORT = ROOT / 'benchmarks/adaptive_depth'
replace = checks.replace_once
sha = checks.sha
save = checks.save


def patch_candidate():
    shutil.copytree(checks.CHAMPION, SNAPSHOT)
    shutil.copy2(SUPPORT / 'depth_policy.hpp', SNAPSHOT / 'native/depth_policy.hpp')
    patch = []
    def edit(name, replacements):
        path = SNAPSHOT / 'native' / name
        before = text = path.read_text()
        for old, new in replacements:
            text = replace(text, old, new)
        path.write_text(text)
        patch.extend(difflib.unified_diff(before.splitlines(True),text.splitlines(True),
                     fromfile='a/native/'+name,tofile='b/native/'+name))
    edit('runtime.hpp', [
        ('#include <atomic>', '#include <atomic>\n#include <array>'),
        ('send("position fen "+fen);send("go depth 1");calls++;',
         'send("position fen "+fen);send("go depth "+std::to_string(eval_depth));calls++;calls_by_depth[eval_depth]++;'),
        ('            }return scores;', '            }completed_by_depth[eval_depth]++;return scores;'),
        ('    uint64_t calls=0,castle_fallbacks=0;',
         '    uint64_t calls=0,castle_fallbacks=0;\n'
         '    std::array<uint64_t,5> calls_by_depth{},completed_by_depth{};\n'
         '    int eval_depth=1;\n'
         '    void set_depth(int depth){\n'
         '        if(depth!=1&&depth!=2&&depth!=4)throw std::invalid_argument("Unsupported evaluator depth");\n'
         '        eval_depth=depth;\n'
         '    }'),
        ('auto key=to_fen(board);auto entry=cache.find(key);',
         'auto key=to_fen(board);if(eval_depth!=1)key+=" depth="+std::to_string(eval_depth);auto entry=cache.find(key);'),
    ])
    edit('adaptive.hpp', [
        ('#include "knowledge.hpp"','#include "knowledge.hpp"\n#include "depth_policy.hpp"'),
        ('bool adaptive=false,parallel=true,diagnostics=false;',
         'bool adaptive=false,parallel=true,diagnostics=false;\n    bool eval_depth_clock=false;'),
        ('        double reserve=std::min(.35,',
         '        int depth=clock_eval_depth(options.eval_depth_clock,remaining);\n'
         '        for(auto& e:evaluators)e->set_depth(depth);\n'
         '        double reserve=std::min(.35,'),
        ('        last_metrics.set("decisionSeconds",now()-started);',
         '        last_metrics.text("depthPolicy",options.eval_depth_clock?"clock":"fixed");\n'
         '        last_metrics.set("evalDepth",depth);\n'
         '        last_metrics.set("outerSearchSeconds",options.seconds);\n'
         '        last_metrics.set("decisionSeconds",now()-started);'),
        ('        last_metrics.set("stockfishCalls",calls);',
         '        for(int d:{1,2,4}){\n'
         '            uint64_t requested=0,completed=0;\n'
         '            for(auto& e:evaluators){requested+=e->calls_by_depth[d];completed+=e->completed_by_depth[d];}\n'
         '            last_metrics.set("stockfishCallsDepth"+std::to_string(d),requested);\n'
         '            last_metrics.set("stockfishCompletedDepth"+std::to_string(d),completed);\n'
         '        }\n'
         '        last_metrics.set("stockfishCalls",calls);'),
    ])
    edit('obscuro.cpp', [
        ('            else if(flag=="--seconds")',
         '            else if(flag=="--eval-depth-policy"){\n'
         '                auto policy=arg();\n'
         '                if(policy!="fixed"&&policy!="clock")throw std::runtime_error("Depth policy must be fixed or clock");\n'
         '                options.eval_depth_clock=policy=="clock";\n'
         '            }\n'
         '            else if(flag=="--seconds")'),
        ('<<"Research: --retained-worlds 4096 --recovery-checkpoints 0|1|2\\n"',
         '<<"Research: --retained-worlds 4096 --recovery-checkpoints 0|1|2\\n"\n'
         '                    <<"Evaluation: --eval-depth-policy fixed|clock (default fixed1; clock: <40s depth1, <120s depth2, otherwise depth4)\\n"'),
        ('        if(!diagnostic.empty())return probe',
         '        if(options.eval_depth_clock&&(!options.adaptive||!diagnostic.empty()))throw std::runtime_error("Clock depth requires research play, not probe mode");\n'
         '        if(!diagnostic.empty())return probe'),
    ])
    (DEST / 'adaptive-depth.patch').write_text(''.join(patch))


def main():
    DEST.mkdir(exist_ok=False)
    checks.DEST = DEST
    checks.SNAPSHOT = SNAPSHOT
    # Reuse unchanged fixed-work compatibility fixtures; no old source is edited.
    with compute_slot('adaptive-depth isolated build and preflight'):
        manifest = json.loads((ROOT / 'benchmarks/plans/time-management-2026-10-21.json').read_text())
        for rel, digest in manifest['baseline']['sourceSha256'].items():
            assert sha(checks.CHAMPION / rel) == digest, rel
        for rel, digest in manifest['baseline']['artifacts'].items():
            assert sha(ROOT / manifest['baseline']['artifactLocations'][rel]) == digest, rel
        patch_candidate()
        compiler = 'clang++' if platform.system() == 'Darwin' else 'g++'
        binary = SNAPSHOT / 'reference/assets/obscuro'
        command = [compiler,'-std=c++17','-O3','-DNDEBUG','-pthread','-Wall','-Wextra',
                   str(SNAPSHOT / 'native/obscuro.cpp'),'-o',str(binary)]
        checks.run_checked(command,'build-adaptive-depth')
        save(binary.parent / 'obscuro-manifest.json', {
            'command':command,'binarySha256':sha(binary),
            'compiler':subprocess.check_output([compiler,'--version'],text=True).splitlines()[0],
            'sourceSha256':{str(p.relative_to(SNAPSHOT)):sha(p) for p in sorted((SNAPSHOT/'native').glob('*')) if p.suffix in ('.hpp','.cpp')}})
        for name,source in [('native-tests',SNAPSHOT/'native/tests.cpp'),('depth-policy-tests',SUPPORT/'policy_tests.cpp')]:
            target=DEST/name
            checks.run_checked([compiler,'-std=c++17','-O2','-pthread','-I',str(SNAPSHOT/'native'),str(source),'-o',str(target)],'build-'+name)
            print(checks.run_checked([str(target),str(SNAPSHOT/'reference/assets/stockfish14')],name).strip(),flush=True)
        compatibility=checks.compare_fixed(compiler)
        for extra in (['--eval-depth-policy','invalid'],['--eval-depth-policy'],
                      ['--mode','reference','--eval-depth-policy','clock'],
                      ['--mode','research','--eval-depth-policy','clock','--probe','eval']):
            result=subprocess.run([str(binary),*extra],input='',text=True,capture_output=True,timeout=10)
            if result.returncode==0: raise ValueError('Invalid policy accepted: '+str(extra))
        save(SNAPSHOT/'snapshot.json',{'parent':str(checks.CHAMPION.relative_to(ROOT)),
             'purpose':'Opt-in clock-dependent Stockfish depth; fixed1 default preserved',
             'files':{str(p.relative_to(SNAPSHOT)):sha(p) for p in SNAPSHOT.rglob('*') if p.is_file() and p.name!='snapshot.json'}})
        save(DEST/'preflight.json',{'passed':True,'at':datetime.now(timezone.utc).isoformat(),
             'binarySha256':sha(binary),'fixedCompatibility':compatibility,
             'tests':['native structural','thresholds','depth-aware cache','real-engine 1/2/4','deadline recovery','emergency fallback','invalid CLI'],
             'defaultChanged':False,'fullShortClockGameGate':'pending'})
        print('Preflight passed: '+sha(binary),flush=True)


if __name__=='__main__':
    main()
