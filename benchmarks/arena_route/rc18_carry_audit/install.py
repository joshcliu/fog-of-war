from pathlib import Path
import hashlib
import shutil


def install(package):
    native=package/'native'
    search=native/'search.hpp'
    if hashlib.sha256(search.read_bytes()).hexdigest()!='95ac31ab3449db25966da2d56ba365f6f42c5d6c0dc380f115434474e6087f87':
        raise ValueError('Unexpected parent source')
    src=search.read_text()
    def add(before,after):
        nonlocal src
        if src.count(before)!=1:raise ValueError(('Unrecognized anchor',before))
        src=src.replace(before,after)
    add('inline double value_visit(', '#include "carry_measure.hpp"\ninline double value_visit(')
    add('    WeightedRoots weighted_roots(bool gadget) const {','    CarryAudit audit;\n    WeightedRoots weighted_roots(bool gadget) const {')
    add('        dropped_on=dropped_off=0;', '''        if(weighted_now && weight_pool)audit.before(candidates,actual_history,me,weight_selected);
        dropped_on=dropped_off=0;''')
    add('        phase="harvest";','        audit.clear();phase="harvest";')
    add('        carried=next.size();outside_actual=', '''        if(weighted_now)audit.after(next,history,me,picked,belief);
        carried=next.size();outside_actual=''')
    add('Metrics m;m.text("implementation","cpp");','Metrics m;m.text("implementation","cpp");audit.note(m);')
    # Apply the larger fixed preparation at one search only. Parity replay never selects a turn.
    add('        hard_deadline=deadline;double start=', '''        bool audit_prepare=false;
        if(const char* tag=std::getenv("FOW_CARRY_AUDIT_PREP_TURN"))
            audit_prepare=rounds>0 && int(std::stoul(tag))==1+ply(belief.states.at(0))/2;
        if(audit_prepare)rounds=128;
        hard_deadline=deadline;double start=''')
    add('                    expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);',
        '''                    for(int j=0;j<(audit_prepare?16:1);++j){
                        expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);
                    }''')
    add('m.text("implementation","cpp");audit.note(m);','m.text("implementation","cpp");audit.note(m);m.flag("auditPrepared",audit_prepare);')
    search.write_text(src)
    shutil.copy2(Path(__file__).with_name('carry_measure.hpp'),native/'carry_measure.hpp')
