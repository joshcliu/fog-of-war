"""Build a separate opt-in reliability candidate; never edit the incumbent."""
import difflib
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'benchmarks'))
import run_clock_smoke as checks
from sketch5_parallel import LINUX,save,sha
from reliability_fixes.search_eval import patch as patch_search_eval
SUPPORT=Path(__file__).resolve().parent


def build(output,slot_fd):
    snapshot=output/'candidate';preflight=output/'preflight';preflight.mkdir()
    shutil.copytree(LINUX/'incumbent',snapshot)
    shutil.copy2(SUPPORT/'belief_updates.hpp',snapshot/'native/belief_updates.hpp')
    shutil.copy2(ROOT/'benchmarks/belief_retry/policy.hpp',snapshot/'native/policy.hpp')
    patch=[]
    def edit(name,replacements):
        path=snapshot/'native'/name;before=text=path.read_text()
        for old,new in replacements:text=checks.replace_once(text,old,new)
        path.write_text(text)
        patch.extend(difflib.unified_diff(before.splitlines(True),text.splitlines(True),
                     fromfile='a/native/'+name,tofile='b/native/'+name))
    # Keep the legacy branch byte-for-byte unchanged for default-off parity.
    path=snapshot/'native/adaptive.hpp';source=path.read_text()
    begin=source.index('        if(pending_move){',source.index('    Move choose('))
    end=source.index('        if(options.opponent_model){',begin)
    old=source[begin:end]
    # Legacy belief timing declarations move just outside the conditional;
    # disabled mode still starts the clock after applying the pending own move.
    legacy=old.replace('        double belief_start=now(),belief_end=','        belief_start=now();belief_end=')
    replacement='''        double belief_start=now(),belief_end=0.,model_start=0.,model_end=0.;
        if(options.reliability_fixes){
            bool resuming=!belief_updates.pending.empty();
            if(pending_move)belief_updates.enqueue(true,uci(*pending_move));
            for(auto& view:observations)belief_updates.enqueue(false,view);
            pending_move.reset();observations.clear();
            belief_end=std::min(turn_end,belief_start+std::max(.001,turn_budget*.35));
            belief_updates.drain(belief_end,turn_end,hard_end,
                [&](const std::string& view,double budget){observe_pool(belief,view,budget);peak=std::max(peak,belief.states.size());},
                [&](const std::string& text,double deadline){reliable_move_pool(belief,text,deadline);},
                [&](double deadline){reduce(deadline);},events);
            depleted=belief_updates.invalid;
            if(resuming||!belief_updates.ready())search->reuse_valid=false;
        }else{
'''+legacy.replace('        double model_start=now(),model_end=','        model_start=now();model_end=')+'        }\n'
    edit('adaptive.hpp',[
        ('#include "knowledge.hpp"','#include "knowledge.hpp"\n#include "belief_updates.hpp"'),
        ('    std::string engine,metrics;','    std::string engine,metrics;\n    bool reliability_fixes=false;'),
        ('    Metrics last_metrics;','    Metrics last_metrics;\n    BeliefUpdates belief_updates;'),
        ('if(turn_end-now()<.02){depleted=true;events.push_back("clock-emergency");}',
         'if(turn_end-now()<.02){if(!options.reliability_fixes)depleted=true;events.push_back("clock-emergency");}'),
        ('if(!depleted&&belief.states.size()>8192&&turn_budget<.5)',
         'if(!depleted&&belief.states.size()>8192&&turn_budget<.5&&\n'
         '           (!options.reliability_fixes||belief_updates.pending.empty()||belief_updates.pending.front().first))'),
        (old,replacement),
        ('        if(!depleted&&available>=.05){',
         '''        if(options.reliability_fixes&&belief_updates.ready()&&!search->reuse_valid&&available>=.05){
            reset_search();available=turn_end-now();
        }
        if(!depleted&&(!options.reliability_fixes||(belief_updates.ready()&&search->reuse_valid))&&available>=.05){'''),
        ('        last_metrics.set("decisionSeconds",now()-started);',
         '''        if(options.reliability_fixes){
            last_metrics.flag("reliabilityFixes",true);
            last_metrics.flag("beliefReady",belief_updates.ready());
            last_metrics.flag("beliefInvalid",belief_updates.invalid);
            last_metrics.set("storedBeliefStates",belief.states.size());
            last_metrics.set("beliefPendingOperations",belief_updates.pending.size());
            last_metrics.set("beliefDeferrals",belief_updates.deferrals);
            last_metrics.set("beliefResumptions",belief_updates.resumptions);
            last_metrics.set("beliefRetryCount",belief_updates.retries);
            last_metrics.set("beliefExtendedRetries",belief_updates.extended_retries);
            last_metrics.set("beliefMaxRetrySeconds",belief_updates.max_retry_seconds);
        }
        last_metrics.set("decisionSeconds",now()-started);'''),
    ])
    edit('obscuro.cpp',[
        ('            else if(flag=="--seconds")',
         '            else if(flag=="--reliability-fixes")options.reliability_fixes=true;\n            else if(flag=="--seconds")'),
        ('        if(!diagnostic.empty())return probe',
         '        if(options.reliability_fixes&&(!options.adaptive||options.recovery_checkpoints||options.opponent_model))\n'
         '            throw std::runtime_error("Reliability fixes require research mode with checkpoint recovery and opponent model disabled");\n'
         '        if(!diagnostic.empty())return probe'),
    ])
    patch.extend(patch_search_eval(snapshot))
    (preflight/'reliability.patch').write_text(''.join(patch))
    checks.DEST=preflight;checks.CHAMPION=LINUX/'incumbent';checks.SNAPSHOT=snapshot
    binary=snapshot/'reference/assets/obscuro'
    command=['g++','-std=c++17','-O3','-DNDEBUG','-pthread',str(snapshot/'native/obscuro.cpp'),'-o',str(binary)]
    checks.run_checked(command,'build-candidate')
    manifest={'command':command,'binarySha256':sha(binary),
        'compiler':subprocess.check_output(['g++','--version'],text=True).splitlines()[0],
        'sourceSha256':{str(p.relative_to(snapshot)):sha(p) for p in (snapshot/'native').glob('*') if p.suffix in ('.cpp','.hpp')}}
    save(snapshot/'linux-build.json',manifest);save(binary.parent/'obscuro-manifest.json',manifest)
    for name,source in [('native-tests',snapshot/'native/tests.cpp'),('belief-tests',SUPPORT/'belief_tests.cpp'),
                        ('search-eval-tests',SUPPORT/'search_eval_tests.cpp')]:
        target=preflight/name
        checks.run_checked(['g++','-std=c++17','-O2','-pthread','-I',str(snapshot/'native'),str(source),'-o',str(target)],'build-'+name)
        args=[str(snapshot/'reference/assets/stockfish14')] if name=='search-eval-tests' else []
        checks.run_checked([str(target),*args],name)
    compatibility=checks.compare_fixed('g++')
    save(preflight/'summary.json',{'passed':True,'binarySha256':sha(binary),'defaultChanged':False,
        'fixedCompatibility':compatibility,'flag':'--reliability-fixes'})
    save(snapshot/'snapshot.json',{'parent':'results/sketch5-2026-10-25/incumbent',
        'purpose':'Opt-in transactional belief catch-up, reserved retries and preserved search policies',
        'files':{str(p.relative_to(snapshot)):sha(p) for p in snapshot.rglob('*') if p.is_file() and p.name!='snapshot.json'}})
    return snapshot
