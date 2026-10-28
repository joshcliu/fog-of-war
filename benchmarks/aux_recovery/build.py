"""Extend only a copied broad-search candidate; recovery remains disabled by default."""
import difflib
from pathlib import Path
import shutil
from clock_breadth.build import patch as breadth_patch
from run_clock_smoke import replace_once

SUPPORT=Path(__file__).resolve().parent

def patch(output):
    snapshot=breadth_patch(output)
    shutil.copy2(SUPPORT/'rescue.hpp',snapshot/'native/aux_rescue.hpp')
    def edit(name,replacements):
        path=snapshot/'native'/name;before=text=path.read_text()
        for a,b in replacements:text=replace_once(text,a,b)
        path.write_text(text)
        with (output/'candidate.patch').open('a') as f:
            f.writelines(difflib.unified_diff(before.splitlines(True),text.splitlines(True),
                fromfile='breadth/native/'+name,tofile='recovery/native/'+name))
    edit('budget_model.hpp',[
        ('    size_t limit=4096,scratch_limit=262144;',
         '    size_t limit=4096,scratch_limit=262144;\n    uint64_t update_serial=0,completed_serial=0;bool last_update_complete=false;'),
        ('        if(!valid){skipped=true;reason="invalid";return;}',
         '        update_serial++;last_update_complete=false;\n        if(!valid){skipped=true;reason="invalid";return;}'),
        ('            if(!work([&](double d){observe(view,d);},observe_seconds))break;\n        }\n    }',
         '            if(!work([&](double d){observe(view,d);},observe_seconds))break;\n        }\n        if(valid){completed_serial=update_serial;last_update_complete=true;}\n    }')])
    edit('adaptive.hpp',[
        ('#include "budget_model.hpp"','#include "budget_model.hpp"\n#include "aux_rescue.hpp"'),
        ('    bool budget_model=false;', '    bool aux_recovery=false;\n    bool budget_model=false;'),
        ('    RNG root_rng;BudgetModel budget_model;', '    RNG root_rng;BudgetModel budget_model;AuxRecovery aux_rescue;'),
        ('    Move choose(double remaining) {\n        double started=now();',
         '    Move choose(double remaining) {\n        double started=now();\n        if(options.aux_recovery)aux_rescue.clear_turn();\n        std::string rescue_view=options.aux_recovery&&!observations.empty()?observations.back():"";'),
        ('        double recovery_start=now();int recovery_attempts=0;',
         '''        if(options.aux_recovery&&depleted){
            {
                auto prepared=aux_rescue.prepare(budget_model,rescue_view,side,turn_budget,turn_end,belief.capacity);
                if(!prepared.empty()){
                    // All validation completes before replacing the main pool.
                    // No old search root survives a change of approximate support.
                    belief.states.swap(prepared);belief.started=budget_model.started;
                    belief.pending=budget_model.pending;belief.error.clear();belief.generated=0;
                    depleted=false;approximate=true;reset_search();
                    aux_rescue.commit(belief.states.size());events.push_back("aux-belief-recovered");
                }
            } // Destruction of replaced main support is charged to recovery.
            aux_rescue.finish();
        }
        double recovery_start=now();int recovery_attempts=0;'''),
        ('            last_metrics.flag("budgetModel",true);',
         '''            if(options.aux_recovery){
                auto a=aux_rescue.metrics();for(auto& [key,value]:a.fields)last_metrics.fields[key]=value;
                last_metrics.flag("auxCurrentEndpoint",budget_model.last_update_complete&&budget_model.completed_serial==budget_model.update_serial);
            }
            last_metrics.flag("budgetModel",true);''')])
    edit('obscuro.cpp',[
        ('            else if(flag=="--budget-model")',
         '            else if(flag=="--aux-recovery")options.aux_recovery=true;\n            else if(flag=="--budget-model")'),
        ('        if(options.budget_model&&',
         '        if(options.aux_recovery&&!options.budget_model)throw std::runtime_error("Auxiliary recovery requires budget model");\n        if(options.budget_model&&')])
    return snapshot
