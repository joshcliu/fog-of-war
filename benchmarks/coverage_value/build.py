"""Isolated native snapshot builder; caller holds source and compute locks."""
import difflib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'benchmarks'))
import run_clock_smoke as checks
from sketch5_parallel import save,sha,LINUX
SUPPORT=Path(__file__).resolve().parent


def build(output,slot_fd):
    snapshot=output/'candidate';preflight=output/'preflight';preflight.mkdir()
    shutil.copytree(LINUX/'incumbent',snapshot)
    for name in ('coverage.hpp','value_scale.hpp'):shutil.copy2(SUPPORT/name,snapshot/'native'/name)
    patch=[]
    def edit(name,replacements):
        p=snapshot/'native'/name;before=text=p.read_text()
        for old,new in replacements:text=checks.replace_once(text,old,new)
        p.write_text(text);patch.extend(difflib.unified_diff(before.splitlines(True),text.splitlines(True),fromfile='a/native/'+name,tofile='b/native/'+name))
    edit('search.hpp',[
        ('#include "sampling.hpp"','#include "sampling.hpp"\n#include "coverage.hpp"\n#include "value_scale.hpp"'),
        ('    bool king_sampling=false;','    bool king_sampling=false;\n    bool repair_small_support=false,nonterminal_shrink=false;\n    SmallBeliefCoverage coverage;'),
        ('for(size_t i=0;i<children.size();i++)if(!children[i]->terminal)children[i]->value=values[i]*(me?1:-1);',
         'for(size_t i=0;i<children.size();i++)assign_search_leaf_value(*children[i],values[i],me,nonterminal_shrink);'),
        ('        size_t wanted=goal>in_actual?goal-in_actual:0;',
         '        size_t wanted=goal>in_actual?goal-in_actual:0;\n'
         '        coverage=small_belief_coverage(belief.states,represented,min_worlds,repair_small_support,king_sampling||opponent_weights!=nullptr,hard_deadline);\n'
         '        if(coverage.eligible)wanted=coverage.missing_indices.size();'),
        ('        m.set("recallEntries",recall.links.size());',
         '        m.set("recallEntries",recall.links.size());\n'
         '        if(repair_small_support){\n'
         '            m.flag("coverageEligible",coverage.eligible);\n'
         '            if(coverage.eligible){\n'
         '                std::unordered_set<State,Hash> structural,positive,current(belief.states.begin(),belief.states.end());\n'
         '                size_t inspected=0;bool audit_complete=true;\n'
         '                for(auto& g:groups){if(!audit_complete)break;for(size_t i=0;i<g.roots.size();i++){\n'
         '                    if(++inspected>16384||(inspected%256==0&&now()+.002>=hard_deadline)){audit_complete=false;break;}\n'
         '                    auto& r=g.roots[i];if(r.node->histories[me]!=history)continue;\n'
         '                    if(current.count(r.node->board)){structural.insert(r.node->board);if(g.reach*g.chance[i]>0)positive.insert(r.node->board);}\n'
         '                }}\n'
         '                size_t covered=0,weighted=0;for(auto& state:belief.states){covered+=structural.count(state);weighted+=positive.count(state);}\n'
         '                m.set("coverageDistinctGoal",coverage.distinct_states);m.set("coverageBefore",coverage.covered_states);\n'
         '                m.set("coverageRequested",coverage.missing_indices.size());m.flag("coverageAuditComplete",audit_complete);\n'
         '                if(audit_complete){m.set("coverageAfter",covered);m.set("coveragePositiveWeight",weighted);}\n'
         '            }\n'
         '        }'),
    ])
    edit('adaptive.hpp',[
        ('bool adaptive=false,parallel=true,diagnostics=false;','bool adaptive=false,parallel=true,diagnostics=false;\n    bool repair_small_support=false,nonterminal_shrink=false;'),
        ('        search->king_sampling=options.king_roots;',
         '        search->king_sampling=options.king_roots;\n        search->repair_small_support=options.repair_small_support;\n        search->nonterminal_shrink=options.nonterminal_shrink;'),
        ('        last_metrics.set("decisionSeconds",now()-started);',
         '        last_metrics.flag("rootCoveragePolicy",options.repair_small_support);\n'
         '        last_metrics.set("nonterminalScale",options.nonterminal_shrink?.5:1.);\n'
         '        last_metrics.set("decisionSeconds",now()-started);'),
    ])
    edit('obscuro.cpp',[
        ('            else if(flag=="--seconds")',
         '            else if(flag=="--repair-small-support")options.repair_small_support=true;\n'
         '            else if(flag=="--leaf-value-shrink")options.nonterminal_shrink=true;\n'
         '            else if(flag=="--seconds")'),
        ('        if(!diagnostic.empty())return probe',
         '        if((options.repair_small_support||options.nonterminal_shrink)&&(!options.adaptive||!diagnostic.empty()))throw std::runtime_error("Cohort flags require research play");\n'
         '        if(!diagnostic.empty())return probe'),
    ])
    (preflight/'candidate.patch').write_text(''.join(patch))
    checks.DEST=preflight;checks.CHAMPION=LINUX/'incumbent';checks.SNAPSHOT=snapshot
    compiler='g++';binary=snapshot/'reference/assets/obscuro'
    command=[compiler,'-std=c++17','-O3','-DNDEBUG','-pthread',str(snapshot/'native/obscuro.cpp'),'-o',str(binary)]
    checks.run_checked(command,'build-candidate')
    build_manifest={'command':command,'binarySha256':sha(binary),
        'compiler':subprocess.check_output([compiler,'--version'],text=True).splitlines()[0],
        'sourceSha256':{str(p.relative_to(snapshot)):sha(p) for p in (snapshot/'native').glob('*') if p.suffix in ('.cpp','.hpp')}}
    save(snapshot/'linux-build.json',build_manifest);save(binary.parent/'obscuro-manifest.json',build_manifest)
    for name,source in [('native-tests',snapshot/'native/tests.cpp'),('coverage-tests',SUPPORT/'coverage_tests.cpp'),
                        ('value-scale-tests',SUPPORT/'value_scale_tests.cpp'),('integration-tests',SUPPORT/'integration_tests.cpp')]:
        target=preflight/name
        checks.run_checked([compiler,'-std=c++17','-O2','-pthread','-I',str(snapshot/'native'),str(source),'-o',str(target)],'build-'+name)
        checks.run_checked([str(target)],name)
    compatibility=checks.compare_fixed(compiler)
    for flag in ('--repair-small-support','--leaf-value-shrink'):
        r=subprocess.run([binary,'--mode','reference',flag],input='',text=True,capture_output=True,timeout=10)
        if r.returncode==0:raise ValueError('Research-only flag accepted in reference mode')
    # The diagnostic adapter receives only observations and own actions. Every
    # candidate flag is active throughout the synthetic fixed-work prefix.
    source=(ROOT/'benchmarks/tree_reuse_probe.cpp').read_text()
    source=checks.replace_once(source,'if(argc!=2)','if(argc!=4)')
    source=checks.replace_once(source,'auto [chosen,m]=search->solve(belief,history,effective,0,true,end);',
                              'auto [chosen,m]=search->solve(belief,history,1.,128,false);')
    marker='std::make_unique<Search>(side,recall,eval,rng,256);'
    if source.count(marker)!=2:raise ValueError('Unexpected probe search construction')
    source=source.replace(marker,marker+'search->repair_small_support=std::stoi(argv[2]);search->nonterminal_shrink=std::stoi(argv[3]);')
    probe_source=preflight/'cohort_probe.cpp';probe_source.write_text(source);probe=preflight/'cohort-probe'
    checks.run_checked([compiler,'-std=c++17','-O2','-pthread','-I',str(snapshot/'native'),str(probe_source),'-o',str(probe)],'build-cohort-probe')
    save(snapshot/'snapshot.json',{'parent':'results/sketch5-2026-10-25/incumbent','purpose':'Opt-in small-support repair and nonterminal value shrinkage; defaults disabled',
        'files':{str(p.relative_to(snapshot)):sha(p) for p in snapshot.rglob('*') if p.is_file() and p.name!='snapshot.json'}})
    save(preflight/'summary.json',{'passed':True,'fixedCompatibility':compatibility,'defaultChanged':False,'binarySha256':sha(binary)})
    return snapshot,probe
