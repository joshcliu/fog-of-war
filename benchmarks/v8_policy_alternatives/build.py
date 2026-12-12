"""Two independent solver changes from the pinned fast-belief build."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v8_sighting_preparation.package import BUILD, ROOT
from benchmarks.v7_belief_tail.engine_study import replace_once, digest

HERE=Path(__file__).resolve().parent
ARMS=('filter','initial','settled','both')


def build(out):
    src=out/'sources'
    shutil.copytree(BUILD/'sources',src)
    header=src/'search.hpp'
    code=replace_once(header.read_text(),'struct Info {',(HERE/'policy.inc').read_text()+'\nstruct Info {\n    std::unique_ptr<OpeningVotes> initialVotes;')
    code=replace_once(code,'if(update)info.rm.observe(entry.utility);','''if(update){
            info.initialVotes.reset(); // subsequent expansions must preserve learned regrets
            info.rm.observe(entry.utility);
        }''')
    code=replace_once(code,'    size_t carried=0,','''    const bool pooledInitial=std::getenv("FOGITOS_PRIVATE_INITIAL")!=nullptr;
    const bool averageSettled=std::getenv("FOGITOS_AVERAGE_SETTLED")!=nullptr;
    size_t splitInitializations=0;
    size_t carried=0,''')
    code=replace_once(code,'                entry=infos.emplace(id,std::move(info)).first;','''                if(pooledInitial) info->initialVotes=std::make_unique<OpeningVotes>(list.size());
                entry=infos.emplace(id,std::move(info)).first;''')
    code=replace_once(code,'            node->info=entry->second;node->value=', '''            // This block and counterfactual updates share the publication mutex.
            auto& shared=*entry->second;
            if(shared.initialVotes && shared.rm.updates==0){
                auto& ballot=*shared.initialVotes;
                bool contested=!ballot.visited.empty() && shared.rm.strategy[best]<1.;
                if(ballot.add(node->board,best,shared.rm.strategy) && contested)++splitInitializations;
            }
            node->info=entry->second;node->value=''')
    code=replace_once(code,'            if(!threat_search)infos[node->info->identity]=node->info;',
          '            if(pooledInitial)node->info->initialVotes.reset();\n            if(!threat_search)infos[node->info->identity]=node->info;')
    code=replace_once(code,'        construct(belief,history);','        splitInitializations=0;\n        construct(belief,history);')
    code=replace_once(code,'        phase="settle";','        SettledPolicy settleAverage;\n        phase="settle";')
    code=replace_once(code,'            record_support();if(!rounds&&now()>=settle_end)break;',
          '            if(averageSettled)settleAverage.add(actual->rm.strategy);\n            record_support();if(!rounds&&now()>=settle_end)break;')
    code=replace_once(code,'        Vec played=purified(actual->rm.strategy,stable,pmax==0.);','''        Vec finalNative=purified(actual->rm.strategy,stable,pmax==0.);
        Vec played=averageSettled?purified(settleAverage.finish(actual->rm.strategy),stable,pmax==0.):finalNative;
        size_t lastOnly=0;
        if(averageSettled){
            auto diagnosticRng=rng;
            lastOnly=pmax==0.?draw(finalNative,diagnosticRng):size_t(std::max_element(finalNative.begin(),finalNative.end())-finalNative.begin());
        }''')
    code=replace_once(code,'        if(paper_v2){\n            m.flag("paperV2",true);','''        if(pooledInitial)m.set("splitInitializations",splitInitializations);
        if(averageSettled){
            m.set("settledPasses",settleAverage.passes);
            m.flag("settledChanged",choice!=lastOnly);
            m.text("lastOnlyMove",uci(actual->actions[lastOnly]));
        }
        if(paper_v2){
            m.flag("paperV2",true);''')
    header.write_text(code)
    for name,source in [('brain',src/'brain.cpp'),('policy-contract',HERE/'contract.cpp')]:
        subprocess.run(['c++','-std=c++17','-pthread','-O3','-I',src,source,'-o',out/name],check=True)
    subprocess.run([out/'policy-contract'],check=True)
    return dict(brain=digest(out/'brain'),sources={f.name:digest(f) for f in src.iterdir() if f.is_file()})
