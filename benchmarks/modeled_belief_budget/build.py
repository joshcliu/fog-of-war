"""Patch only a copied Linux incumbent; disabled execution stays identical."""
import difflib
from pathlib import Path
import shutil
from run_clock_smoke import replace_once
from sketch5_parallel import ROOT,LINUX,save,sha

SUPPORT=Path(__file__).resolve().parent

def patch(output):
    snapshot=output/'candidate';shutil.copytree(LINUX/'incumbent',snapshot)
    shutil.copy2(SUPPORT/'model.hpp',snapshot/'native/budget_model.hpp')
    shutil.copy2(ROOT/'benchmarks/opponent_model/unique_sampler.hpp',snapshot/'native/unique_sampler.hpp')
    patches=[]
    def edit(name,replacements):
        path=snapshot/'native'/name;before=text=path.read_text()
        for old,new in replacements:text=replace_once(text,old,new)
        path.write_text(text);patches.extend(difflib.unified_diff(before.splitlines(True),text.splitlines(True),fromfile='a/native/'+name,tofile='b/native/'+name))
    edit('adaptive.hpp',[
        ('#include "knowledge.hpp"','#include "knowledge.hpp"\n#include "budget_model.hpp"'),
        ('    bool adaptive=false,parallel=true,diagnostics=false;', '    bool adaptive=false,parallel=true,diagnostics=false;\n    bool budget_model=false;size_t model_particles=4096;double model_cap=.25;'),
        ('    RNG rng,sampling,safety,caution;', '    RNG rng,sampling,safety,caution;\n    RNG root_rng;BudgetModel budget_model;'),
        ('        caution(opt.seed^0xe7037ed1a0b428dbULL),', '        caution(opt.seed^0xe7037ed1a0b428dbULL),\n        root_rng(opt.seed^0x8cb92baa3f3d8dd7ULL),budget_model(side,opt.seed^0xa0761d6478bd642fULL,opt.budget_model),'),
        ('        recovery.limit=opt.recovery_checkpoints;', '        budget_model.limit=opt.model_particles;budget_model.cap=opt.model_cap;budget_model.use_policy=!opt.model_uniform;\n        recovery.limit=opt.recovery_checkpoints;'),
        ('        search->opponent_weights=options.opponent_model?&model.weights:nullptr;',
         '        search->opponent_weights=options.opponent_model?&model.weights:nullptr;\n        if(options.budget_model){search->unique_model=true;search->root_rng=&root_rng;search->opponent_weights=budget_model.valid?&budget_model.weights:nullptr;}'),
        ('        if(pending_move){\n            if(options.opponent_model)',
         '        auto model_pending=pending_move;\n        if(pending_move){\n            if(options.opponent_model)'),
        ('        double model_start=now(),model_end=std::min(belief_end,model_start+.035);',
         '        if(options.budget_model){budget_model.begin(turn_budget,belief_end);budget_model.update(model_pending,observations);}\n        double model_start=now(),model_end=std::min(belief_end,model_start+.035);'),
        ('        double recovery_start=now();int recovery_attempts=0;',
         '        if(options.budget_model){if(!depleted)budget_model.reseed(belief);search->opponent_weights=budget_model.valid?&budget_model.weights:nullptr;}\n        double recovery_start=now();int recovery_attempts=0;'),
        ('        last_metrics.set("decisionSeconds",now()-started);',
         '''        if(options.budget_model){
            auto m=budget_model.metrics();for(auto& [key,value]:m.fields)last_metrics.fields[key]=value;
            last_metrics.set("modelCapSeconds",options.model_cap);last_metrics.set("worldTarget",options.worlds);
            last_metrics.set("outerSearchSeconds",options.seconds);last_metrics.set("modelBeliefEndSeconds",belief_end-started);
            last_metrics.flag("budgetModel",true);last_metrics.flag("modelUniformFallback",!budget_model.valid);
        }
        last_metrics.set("decisionSeconds",now()-started);''')])
    edit('search.hpp',[
        ('#pragma once','#pragma once\n#include "unique_sampler.hpp"'),
        ('    const StateWeights* opponent_weights=nullptr;', '    const StateWeights* opponent_weights=nullptr;\n    bool unique_model=false;RNG* root_rng=nullptr;'),
        ('        if(opponent_weights&&!opponent_weights->empty()&&wanted)',
         '''        if(unique_model){
            if(opponent_weights&&!opponent_weights->empty()&&wanted)
                picked=model_unique_sample(belief.states,wanted,*opponent_weights,*root_rng,accept,hard_deadline);
            else for(auto index:sample_indices(belief.states.size(),wanted,*root_rng,accept))picked.push_back({index,1.});
        }else if(opponent_weights&&!opponent_weights->empty()&&wanted)'''),
        ('        if(opponent_weights)m.text("rootSampling","opponent-mixture");',
         '        if(opponent_weights)m.text("rootSampling",unique_model?"model-unique":"opponent-mixture");')])
    edit('obscuro.cpp',[
        ('            else if(flag=="--seconds")',
         '''            else if(flag=="--budget-model")options.budget_model=true;
            else if(flag=="--model-particles")options.model_particles=std::stoull(arg());
            else if(flag=="--model-cap")options.model_cap=std::stod(arg());
            else if(flag=="--seconds")'''),
        ('        if(!diagnostic.empty())return probe',
         '''        if(options.budget_model&&(!options.adaptive||options.opponent_model||options.recovery_checkpoints||options.model_particles==0||options.model_particles>4096||!std::isfinite(options.model_cap)||options.model_cap<=0||options.model_cap>.25))
            throw std::runtime_error("Invalid isolated budget-model configuration");
        if(!diagnostic.empty())return probe''')])
    (output/'candidate.patch').write_text(''.join(patches));return snapshot
