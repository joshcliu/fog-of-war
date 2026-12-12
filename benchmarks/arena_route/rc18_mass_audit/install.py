"""Compose a diagnostic build from the frozen carry-measurement instrumentation."""
import hashlib
import importlib.util
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent


def install(package):
    previous=HERE.parent/'rc18-carry-selection-audit-20261201-v1/install.py'
    if hashlib.sha256(previous.read_bytes()).hexdigest()!='a6e072b7c9b6fdfa37c6c77fc516dea0f99cd7db6956c3a9a86dc345188d901c':
        raise ValueError('Carry source changed')
    spec=importlib.util.spec_from_file_location('carry_install',previous)
    locked=importlib.util.module_from_spec(spec);spec.loader.exec_module(locked);locked.install(package)
    native=package/'native';shutil.copy2(HERE/'mass_math.hpp',native/'mass_math.hpp')
    shutil.copy2(HERE/'mass_observe.inc',native/'mass_observe.inc')
    path=native/'search.hpp'
    src=path.read_text()
    def add(old,new):
        nonlocal src
        if src.count(old)!=1:raise ValueError(old)
        src=src.replace(old,new)
    add('namespace obscuro {','#include "mass_math.hpp"\nnamespace obscuro {')
    add('    CarryAudit audit;','#include "mass_observe.inc"\n    CarryAudit audit;')
    add('        audit.clear();phase="harvest";','        audit.clear();mass_rows.clear();mass_ids.clear();mass_effect={};phase="harvest";')
    add('            std::vector<Root> drawn;drawn.reserve(candidates.size());',
        '''            if(weight_hybrid){
                for(const auto& kv:weight_selected){
                    const auto ix=kv.second.second;
                    if(!(weight_pool->states.at(ix)==kv.first))throw std::runtime_error("invalid selected state index");
                    auto count=copies.find(kv.first);
                    mass_ids.emplace(kv.first,mass_rows.size());
                    mass_rows.push_back({ix,kv.second.first,count==copies.end()?0:count->second});
                }
            }
            std::vector<Root> drawn;drawn.reserve(candidates.size());''')
    add('        silent_roots=0;silent_prior=0.;','        if(weighted_now&&weight_hybrid)observe_mass(history);\n        silent_roots=0;silent_prior=0.;')
    add('m.flag("auditPrepared",audit_prepare);','m.flag("auditPrepared",audit_prepare);mass_note(m);')
    path.write_text(src)
