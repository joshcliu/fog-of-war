"""Frozen Linux incumbent plus one opt-in fallback-only inference guard."""
import difflib
from pathlib import Path
import shutil
import subprocess
import run_clock_smoke as checks
from sketch5_parallel import ROOT,LINUX,save,sha
SUPPORT=Path(__file__).resolve().parent

def build(output,slot_fd):
    snapshot=output/'candidate';preflight=output/'preflight';preflight.mkdir()
    shutil.copytree(LINUX/'incumbent',snapshot)
    shutil.copy2(SUPPORT/'policy.hpp',snapshot/'native/capture_history.hpp')
    patches=[]
    def edit(name,replacements):
        p=snapshot/'native'/name;before=text=p.read_text()
        for old,new in replacements:text=checks.replace_once(text,old,new)
        p.write_text(text);patches.extend(difflib.unified_diff(before.splitlines(True),text.splitlines(True),fromfile='a/native/'+name,tofile='b/native/'+name))
    edit('adaptive.hpp',[
      ('#include "knowledge.hpp"','#include "knowledge.hpp"\n#include "capture_history.hpp"'),
      ('    RNG rng;\n    explicit Fallback','    RNG rng;CaptureHistory capture_history;\n    explicit Fallback'),
      ('rng(seed){}','rng(seed),capture_history(side_){}'),
      ('        previous=current;current=view;int home=', '        capture_history.observe(current,view);\n        previous=current;current=view;int home='),
      ('    void record(Move move){','    void record(Move move){\n        capture_history.record();'),
      ('std::vector<std::pair<Move,double>> scores() const {','std::vector<std::pair<Move,double>> scores(bool guard=false) const {'),
      ('if(!king||attacked(after,__builtin_ctzll(king),!side))score-=1000.;','if(!king||attacked(after,__builtin_ctzll(king),!side)||(guard&&capture_history.king_threat(after)))score-=1000.;'),
      ('auto scored=scores();if(scored.empty())','auto scored=scores(capture_history.enabled);if(scored.empty())'),
      ('        return std::max_element(scored.begin(),scored.end(),[](auto& a,auto& b){return a.second<b.second;})->first;',
       '''        Move result=std::max_element(scored.begin(),scored.end(),[](auto& a,auto& b){return a.second<b.second;})->first;
        capture_history.last_choice_changed=false;
        if(capture_history.enabled&&capture_history.active){
            auto plain=scores();double best=-1e100;Move original=result;
            for(auto& ordered:scored)for(auto& base:plain)if(uci(ordered.first)==uci(base.first)&&base.second>best){best=base.second;original=base.first;}
            capture_history.last_choice_changed=uci(result)!=uci(original);
        }
        return result;'''),
      ('    bool adaptive=false,parallel=true,diagnostics=false;','    bool adaptive=false,parallel=true,diagnostics=false;\n    bool capture_history=false;'),
      ('        recovery.limit=opt.recovery_checkpoints;','        fallback.capture_history.enabled=opt.capture_history;\n        recovery.limit=opt.recovery_checkpoints;'),
      ('        last_metrics.set("decisionSeconds",now()-started);',
       '''        if(options.capture_history){
            last_metrics.flag("captureHistory",true);
            last_metrics.flag("captureHistoryInferred",fallback.capture_history.active);
            last_metrics.set("captureHistorySource",fallback.capture_history.source);
            last_metrics.set("captureHistoryTarget",fallback.capture_history.target);
            last_metrics.set("captureHistoryKind",fallback.capture_history.kind);
            last_metrics.set("captureHistoryInferences",fallback.capture_history.inferences);
            last_metrics.flag("captureHistoryApplied",!solved&&fallback.capture_history.active);
            last_metrics.flag("captureHistoryChanged",!solved&&fallback.capture_history.last_choice_changed);
        }
        last_metrics.set("decisionSeconds",now()-started);''')])
    edit('obscuro.cpp',[
      ('            else if(flag=="--seconds")','            else if(flag=="--capture-history")options.capture_history=true;\n            else if(flag=="--seconds")'),
      ('        if(!diagnostic.empty())return probe','        if(options.capture_history&&!options.adaptive)throw std::runtime_error("Capture history requires research mode");\n        if(!diagnostic.empty())return probe')])
    (preflight/'capture-history.patch').write_text(''.join(patches))
    checks.DEST=preflight;checks.CHAMPION=LINUX/'incumbent';checks.SNAPSHOT=snapshot
    binary=snapshot/'reference/assets/obscuro'
    command=['g++','-std=c++17','-O3','-DNDEBUG','-pthread',str(snapshot/'native/obscuro.cpp'),'-o',str(binary)]
    checks.run_checked(command,'build-candidate')
    for name,source in [('native-tests',snapshot/'native/tests.cpp'),('capture-history-tests',SUPPORT/'policy_tests.cpp')]:
        target=preflight/name
        checks.run_checked(['g++','-std=c++17','-O2','-pthread','-I',str(snapshot/'native'),str(source),'-o',str(target)],'build-'+name)
        checks.run_checked([str(target)],name)
    compatibility=checks.compare_fixed('g++')
    checks.run_checked(['g++','-std=c++17','-O2','-pthread','-I',str(snapshot/'native'),str(SUPPORT/'probe.cpp'),'-o',str(preflight/'capture-probe')],'build-capture-probe')
    manifest={'command':command,'binarySha256':sha(binary),'compiler':subprocess.check_output(['g++','--version'],text=True).splitlines()[0],
      'sourceSha256':{str(p.relative_to(snapshot)):sha(p) for p in (snapshot/'native').glob('*') if p.suffix in ('.cpp','.hpp')}}
    save(snapshot/'linux-build.json',manifest);save(binary.parent/'obscuro-manifest.json',manifest)
    save(preflight/'summary.json',{'passed':True,'defaultChanged':False,'fixedCompatibility':compatibility,'binarySha256':sha(binary)})
    save(snapshot/'snapshot.json',{'parent':str((LINUX/'incumbent').relative_to(ROOT)),'purpose':'One-turn inferred capture threat for fallback only',
      'files':{str(p.relative_to(snapshot)):sha(p) for p in snapshot.rglob('*') if p.is_file() and p.name!='snapshot.json'}})
    return snapshot
