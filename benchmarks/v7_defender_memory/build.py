"""Add a bounded opponent history store and field-testable reply expansion to archived v7 search."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v7_sighting_games.build import ROOT, digest, once

HERE=Path(__file__).resolve().parent
PARENT=ROOT/'results/sketch5-v7-sighting-matched-depth-300-2026-11-24-v1'
GREEDY=ROOT/'results/sketch5-v7-overnight-field-2026-11-24-v3/greedy.py'


def build(plan,out):
    src=out/'sources'
    shutil.copytree(PARENT/'sources',src)
    shutil.copyfile(GREEDY,out/'greedy.py')
    for name in ('response.inc','history.inc','deepen.inc'):
        shutil.copyfile(HERE/name,src/name)
    f=src/'search.hpp'
    s=once(f.read_text(),'struct PRM {','#include "response.inc"\nstruct PRM {')
    s=once(s,'    void investigate_sightings(', '    #include "history.inc"\n    void investigate_sightings(')
    s=once(s,'int valuesRead=0,','int extensions=0, multi=0, adviceChanges=0, priceChanges=0, completedPairs=0, newPairs=0, alternativePairs=0;\n        int valuesRead=0,')
    s=once(s,'std::vector<SightingRow> rows, shadowRows;', 'std::vector<SightingRow> rows, shadowRows, suffixRows;')
    s=once(s,'if(prefix.empty())continue;', '''auto histories=rememberSight ? alternatives(root->board,prefix) : Memories{};
            const bool extended=!histories.empty();
            if (!extended && prefix.empty()) continue;
            if (!extended) histories[prefix]=1.;''')
    s=once(s,'            for(size_t a=0;a<2;++a){\n                const auto& node=pair[a];','''            work.extensions+=extended;
            work.multi+=histories.size()>1;
            for (const auto& [memory,weight] : histories)
            for(size_t a=0;a<2;++a){
                const auto& node=pair[a];''')
    s=once(s,'SightingRow r{a,prefix,"",observation(node->board,!me),mass*prior[a],{}};',
              'SightingRow r{a,memory,"",observation(node->board,!me),mass*prior[a]*weight,{}};')
    s=once(s,'rows.push_back(std::move(r));replies.push_back(node);','''if (memoryAudit) {
                    suffixRows.push_back(r);
                    suffixRows.back().prior=prefix.empty() ?
                        std::to_string(ply(root->board))+"|o"+observation(root->board,!me) : prefix;
                }
                rows.push_back(std::move(r));replies.push_back(node);''')
    s=once(s,'        if(std::abs(work.difference)<1e-7', '''        if (memoryAudit && rememberSight && work.extensions) {
            const auto before=defender_replies(suffixRows), after=defender_replies(rows);
            const auto suffixPrice=price_sightings(suffixRows);
            for (size_t i=0;i<before.size();++i) {
                work.adviceChanges+=before[i].best!=after[i].best;
                work.priceChanges+=std::abs(suffixPrice[i].delta-advice[i].delta)>1e-8;
            }
        }
        #include "deepen.inc"
        if(std::abs(work.difference)<1e-7''')
    s=once(s,'        for(auto i:priority){','        const auto informed=defender_replies(rows);\n        for(auto i:priority){')
    s=once(s,'            const auto& values=rows[other].replyValues;\n            size_t best=std::max_element(values.begin(),values.end())-values.begin();','            const size_t best=informed[other].best;')
    # All four experimental seats receive the same extra second. Sidecar time is debited before search.
    s=once(s,'double loop_end=std::min(constructed+seconds,deadline)', '''if (rememberSight) {
            save_memory(deadline);
            constructed=now();
            seconds=std::max(.001,seconds-memorySeconds);
        }
        double loop_end=std::min(constructed+seconds,deadline)''')
    s=once(s,'            m.set("sightCalls",sight.calls);', '''            m.flag("defenderMemory",rememberSight); m.flag("defenderDepth",deepenReply);
            m.set("memoryExtensions",sight.extensions); m.set("multipleMemories",sight.multi);
            m.set("memorySeconds",memorySeconds); m.flag("memoryTimedOut",memoryTimedOut);
            if (memoryAudit) {m.set("memoryReplyChanges",sight.adviceChanges); m.set("memoryPriceChanges",sight.priceChanges);}
            m.set("completeReplyPairs",sight.completedPairs); m.set("newReplyPairs",sight.newPairs);
            m.set("alternativeReplyPairs",sight.alternativePairs);
            m.set("sightCalls",sight.calls);''')
    f.write_text(s)
    f=src/'brain.cpp'
    s=once(f.read_text(),'bool empty=false;','bool empty=false; std::string lastForced="-";')
    s=once(s,'                auto started=now();','''                auto started=now();
                bot->search->advance_memory(actual=="-" ? lastForced : actual,views,deadline);
                lastForced=prefix ? forced : "-";''')
    s=once(s,'std::min(1.,std::max(.01,(bank-elapsed-.5)/2))',
             'std::min(std::getenv("FOGITOS_TWO_SECOND_SEARCH") ? 2. : 1.,std::max(.01,(bank-elapsed-.5)/2))')
    f.write_text(s)
    subprocess.run(['c++','-std=c++17','-O3','-pthread',src/'brain.cpp','-o',out/'brain'],check=True)
    subprocess.run(['c++','-std=c++17','-O2','-pthread','-I',src,HERE/'contract.cpp','-o',out/'contract'],check=True)
    return dict(brain=digest(out/'brain'),sources={f.name:digest(f) for f in src.iterdir() if f.is_file()},
                contract=subprocess.check_output([out/'contract'],text=True).strip())
