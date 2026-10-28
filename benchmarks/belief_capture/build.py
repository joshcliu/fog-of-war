"""Build an isolated, opt-in measurement copy of the frozen incumbent."""
import difflib
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'benchmarks'))
import run_clock_smoke as checks
from sketch5_parallel import LINUX,save,sha
SUPPORT=Path(__file__).resolve().parent


def build(output,slot_fd):
    snapshot=output/'instrumented';preflight=output/'preflight';preflight.mkdir()
    shutil.copytree(LINUX/'incumbent',snapshot)
    shutil.copy2(SUPPORT/'snapshot.hpp',snapshot/'native/snapshot.hpp')
    patch=[]
    def edit(name,replacements):
        path=snapshot/'native'/name;before=text=path.read_text()
        for old,new in replacements:text=checks.replace_once(text,old,new)
        path.write_text(text)
        patch.extend(difflib.unified_diff(before.splitlines(True),text.splitlines(True),
                     fromfile='a/native/'+name,tofile='b/native/'+name))
    edit('adaptive.hpp',[
        ('#include "knowledge.hpp"','#include "knowledge.hpp"\n#include "snapshot.hpp"'),
        ('    std::string engine,metrics;','    std::string engine,metrics;\n    std::string capture_retry;'),
        ('    Metrics last_metrics;','    Metrics last_metrics;\n    RetryCapture retry_capture;'),
        ('catch(const std::runtime_error& retry){depleted=true;events.push_back("depleted:"+std::string(retry.what()));}',
         'catch(const std::runtime_error& retry){\n'
         '                    if(!options.capture_retry.empty()&&belief.error=="deadline")\n'
         '                        retry_capture.remember(belief,view,options.seed,own_moves,remaining,turn_end-now(),reason);\n'
         '                    depleted=true;events.push_back("depleted:"+std::string(retry.what()));\n'
         '                }'),
        ('        last_metrics.set("decisionSeconds",now()-started);',
         '        retry_capture.flush(options.capture_retry,last_metrics);\n'
         '        last_metrics.set("decisionSeconds",now()-started);'),
    ])
    edit('obscuro.cpp',[
        ('            else if(flag=="--seconds")',
         '            else if(flag=="--capture-belief-retry")options.capture_retry=arg();\n'
         '            else if(flag=="--seconds")'),
        ('        if(!diagnostic.empty())return probe',
         '        if(!options.capture_retry.empty()&&(!options.adaptive||!diagnostic.empty()||options.recovery_checkpoints||options.opponent_model||\n'
         '           !std::filesystem::is_directory(options.capture_retry)))throw std::runtime_error("Capture requires research mode, no recovery/model, and existing directory");\n'
         '        if(!diagnostic.empty())return probe'),
    ])
    (preflight/'instrumentation.patch').write_text(''.join(patch))
    checks.DEST=preflight;checks.CHAMPION=LINUX/'incumbent';checks.SNAPSHOT=snapshot
    binary=snapshot/'reference/assets/obscuro'
    command=['g++','-std=c++17','-O3','-DNDEBUG','-pthread',str(snapshot/'native/obscuro.cpp'),'-o',str(binary)]
    checks.run_checked(command,'build-instrumented')
    build_manifest={'command':command,'binarySha256':sha(binary),
        'compiler':subprocess.check_output(['g++','--version'],text=True).splitlines()[0],
        'sourceSha256':{str(p.relative_to(snapshot)):sha(p) for p in (snapshot/'native').glob('*') if p.suffix in ('.cpp','.hpp')}}
    save(snapshot/'linux-build.json',build_manifest);save(binary.parent/'obscuro-manifest.json',build_manifest)
    # Compile/run all tests under the parent's inherited Sketch5 limits/lock.
    for name,source in [('native-tests',snapshot/'native/tests.cpp'),('snapshot-tests',SUPPORT/'snapshot_tests.cpp')]:
        target=preflight/name
        checks.run_checked(['g++','-std=c++17','-O2','-pthread','-I',str(snapshot/'native'),str(source),'-o',str(target)],'build-'+name)
        test_args=[]
        if name=='snapshot-tests':
            test_output=preflight/'snapshot-test-output';test_output.mkdir();test_args=[str(test_output)]
        checks.run_checked([str(target),*test_args],name)
    compatibility=checks.compare_fixed('g++')
    probe=preflight/'snapshot-probe'
    checks.run_checked(['g++','-std=c++17','-O2','-pthread','-I',str(LINUX/'incumbent/native'),
                        str(SUPPORT/'snapshot_probe.cpp'),'-o',str(probe)],'build-snapshot-probe')
    save(preflight/'summary.json',{'passed':True,'binarySha256':sha(binary),'defaultChanged':False,
        'fixedCompatibility':compatibility,'capturePolicy':'Only copy after an existing retry deadline, serialize before move output; no policy changes'})
    save(snapshot/'snapshot.json',{'parent':'results/sketch5-2026-10-25/incumbent',
        'purpose':'Opt-in exact retry-failure capture; unchanged live policy, no strength claim',
        'files':{str(p.relative_to(snapshot)):sha(p) for p in snapshot.rglob('*') if p.is_file() and p.name!='snapshot.json'}})
    return snapshot,probe
