"""Copy the frozen recovery candidate; add isolated deadline-safe publications."""
import difflib
from pathlib import Path
import shutil
from run_clock_smoke import replace_once

ROOT=Path(__file__).resolve().parents[2]
SUPPORT=Path(__file__).resolve().parent
PARENT=ROOT/'results/sketch5-aux-recovery-2026-10-27/candidate'

def patch(output):
    snapshot=output/'candidate';shutil.copytree(PARENT,snapshot)
    shutil.copy2(SUPPORT/'policy.hpp',snapshot/'native/anytime_policy.hpp')
    def edit(name,replacements):
        path=snapshot/'native'/name;before=text=path.read_text()
        for a,b in replacements:text=replace_once(text,a,b)
        path.write_text(text)
        with (output/'candidate.patch').open('a') as f:
            f.writelines(difflib.unified_diff(before.splitlines(True),text.splitlines(True),
                fromfile='recovery/native/'+name,tofile='anytime/native/'+name))
    edit('search.hpp',[
        ('#include "runtime.hpp"','#include "runtime.hpp"\n#include "anytime_policy.hpp"'),
        ('    bool king_sampling=false;', '''    bool king_sampling=false;
    bool anytime=false,reuse_valid=true,anytime_stopped=false;
    PolicyCheckpoint policy_checkpoint;
    Vec root_values;std::vector<Move> root_actions;size_t completed_roots=0,actual_root_count=0;
    std::string anytime_stop_phase;
#ifdef FOW_ANYTIME_TESTS
    int test_abort_iteration=-1,test_abort_root=-1;
    bool test_expire_construction=false,test_expire_finalization=false;
    bool test_error_root=false;
#endif'''),
        ('        for(auto& r:roots)expand(r.node,*evaluators[0]);', '''#ifdef FOW_ANYTIME_TESTS
        if(test_expire_construction){hard_deadline=now()-1.;check_time(hard_deadline);}
#endif
        for(auto& r:roots){
            expand(r.node,*evaluators[0]);
            if(anytime)publish_root(r,history);
#ifdef FOW_ANYTIME_TESTS
            if(test_error_root)throw std::runtime_error("Injected non-deadline failure");
            if(anytime&&test_abort_root>0&&completed_roots==size_t(test_abort_root)){
                hard_deadline=now()-1.;check_time(hard_deadline);
            }
#endif
        }'''),
        ('        actual=infos.at({me,history});','        actual=infos.at({me,history});\n        if(anytime)actual_root_count=in_actual+picked.size();'),
        ('        cfr_pass(weighted_roots(true),me,me,true,hard_deadline);\n        Vec enters;', '''        cfr_pass(weighted_roots(true),me,me,true,hard_deadline);
#ifdef FOW_ANYTIME_TESTS
        if(anytime&&test_abort_iteration>=0&&iterations==uint64_t(test_abort_iteration)){
            actual->rm.strategy.assign(actual->actions.size(),0.);actual->rm.strategy.back()=1.;
            hard_deadline=now()-1.;check_time(hard_deadline);
        }
#endif
        Vec enters;'''),
        ('    std::pair<Move,Metrics> solve(const Pool& belief,Hist history,double seconds=1.,int rounds=0,',
         (SUPPORT/'methods.hpp').read_text()+'\n    std::pair<Move,Metrics> solve_legacy(const Pool& belief,Hist history,double seconds=1.,int rounds=0,')])
    edit('adaptive.hpp',[
        ('    bool aux_recovery=false;','    bool anytime_search=false;\n    bool aux_recovery=false;'),
        ('        search->king_sampling=options.king_roots;',
         '        search->king_sampling=options.king_roots;\n        search->anytime=options.anytime_search;'),
        ('        double available=turn_end-now();','''        double deferred_cleanup=0.;
        if(options.anytime_search&&!search->reuse_valid&&turn_end-now()>.05){
            double cleanup_start=now();reset_search();deferred_cleanup=now()-cleanup_start;
        }
        double available=turn_end-now();'''),
        ('                double cleanup=now();reset_search();\n                recall.prune({history},std::min(hard_end-.005,now()+.02));\n                last_metrics.set("cleanupSeconds",now()-cleanup);',
         '''                if(options.anytime_search){
                    search->reuse_valid=false;last_metrics.flag("searchCleanupDeferred",true);
                    last_metrics.flag("searchReuseValid",false);last_metrics.set("cleanupSeconds",0.);
                }else{
                    double cleanup=now();reset_search();
                    recall.prune({history},std::min(hard_end-.005,now()+.02));
                    last_metrics.set("cleanupSeconds",now()-cleanup);
                }'''),
        ('        if(solved&&options.risk_guard>=0&&turn_end-now()>.005){',
         '        if(solved&&(!options.anytime_search||search->reuse_valid)&&options.risk_guard>=0&&turn_end-now()>.005){'),
        ('                if(search->fresh_roots){',
         '                if(search->fresh_roots&&(!options.anytime_search||search->policy_checkpoint.stage=="solver")){'),
        ('        if(solved&&options.continuations&&turn_end-now()>.01){',
         '        if(solved&&(!options.anytime_search||search->reuse_valid)&&options.continuations&&turn_end-now()>.01){'),
        ('        if(!solved)fallbacks++;', '''        if(options.anytime_search){
            last_metrics.flag("anytimeEnabled",true);last_metrics.set("deferredCleanupSeconds",deferred_cleanup);
            if(!solved)last_metrics.text("anytimePolicyStage","none");
        }
        if(!solved)fallbacks++;''')])
    edit('obscuro.cpp',[
        ('            else if(flag=="--aux-recovery")',
         '            else if(flag=="--anytime-search")options.anytime_search=true;\n            else if(flag=="--aux-recovery")'),
        ('        if(options.aux_recovery&&!options.budget_model)',
         '        if(options.anytime_search&&!options.adaptive)throw std::runtime_error("Anytime search requires research mode");\n        if(options.aux_recovery&&!options.budget_model)')])
    return snapshot
