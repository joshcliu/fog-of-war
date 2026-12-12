"""Build the optional two-anchor player on the pinned wider v6 worker."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace
HERE = Path(__file__).resolve().parent


def build(base, out):
    src=out/"sources"
    shutil.copytree(base,src)
    for name in ("private_anchor.hpp","dual_bank.hpp","dual_probe.cpp"):
        shutil.copyfile(HERE/name,src/name)
    path=src/"belief.cpp"
    s='#include <optional>\n#include <random>\n'+path.read_text()
    s=replace(s,'#include "packed.hpp"','#include "packed.hpp"\n#include "private_anchor.hpp"\n#include "dual_bank.hpp"')
    s=replace(s,'    bool packed_updates=false, cold_anchor=false;', '''    bool packed_updates=false, cold_anchor=false, dual_bank=false;
    bool prior_started=false, prior_pending=false;
    std::string overflow_view;
    CompactAnchor compact, prior;
    size_t cold_count() const { return compact.layout ? compact.entries.size() : cold.size(); }''')
    s=replace(s,'return cold_anchor?cold.size():states.size();','return cold_anchor?cold_count():states.size();')
    s=replace(s,'return cold_anchor?cold.at(i).board():states.at(i);','''if(!cold_anchor)return states.at(i);
        return compact.layout ? compact.layout->unpack(compact.entries.at(i)) : cold.at(i).board();''')
    s=replace(s,'std::vector<PackedBoard> extra;\n            extra.reserve(sample.kept.size()-std::min(pool.overflow_sample,sample.kept.size()));','''std::vector<PackedBoard> extra;
            const size_t saved=sample.kept.size()-std::min(pool.overflow_sample,sample.kept.size());
            if(pool.dual_bank){
                pool.compact.reset(sample.kept.begin()->key.board(),pool.side,saved);
                save_parent_sample(pool.prior,pool.states,pool.side,pool.spare_limit,
                    pool.overflow_seed ^ ((pool.overflow_updates+1)*0x9e3779b97f4a7c15ULL));
                pool.prior_started=pool.started;pool.prior_pending=pool.pending;pool.overflow_view=view;
            }else extra.reserve(saved);''')
    s=replace(s,'else extra.push_back(entry.key);','else if(pool.dual_bank)pool.compact.add(entry.key.board());\n                else extra.push_back(entry.key);')
    path.write_text(s)
    path=src/"sibling_recovery.inc"
    s=replace(path.read_text(),'std::vector<State> recover_with_siblings(double deadline) {',
              '''template<class History>
std::vector<State> recover_from(DeepFirst& cursor, const Pool& anchor, const History& record, double deadline) {''')
    path.write_text(s.replace('cursor.find(anchor, *this,','cursor.find(anchor, record,'))
    path=src/"reserve.hpp"
    s=replace(path.read_text(),'    Pool anchor;', '''    Pool anchor;
    std::optional<Pool> previous;
    DeepFirst prior_cursor;
    struct Older { size_t commits=0; std::deque<Operation> queue; } older;
    size_t prior_calls=0, prior_success=0;''')
    s=replace(s,'anchor(side,1),cursor(seed)','anchor(side,1),prior_cursor(seed),cursor(seed)')
    s=replace(s,'        queue.clear();++commits;', '''        if(live.dual_bank){
            anchor.compact=std::move(live.compact);
            if(!previous)previous.emplace(live.side,1);
            previous->states.clear();previous->compact=std::move(live.prior);
            previous->cold_anchor=true;previous->started=live.prior_started;previous->pending=live.prior_pending;
            older.queue.clear();older.queue.push_back({false,live.overflow_view});++older.commits;
        }
        queue.clear();++commits;''')
    s=replace(s,'        if(anchor.root_count())queue.push_back({own,text});', '''        if(anchor.root_count())queue.push_back({own,text});
        if(previous)older.queue.push_back({own,text});''')
    s=replace(s,'recover_with_siblings(deadline)','recover_from(cursor,anchor,*this,deadline)')
    s=replace(s,'        last_count=boards.size();','''        if(boards.empty() && previous && cursor.path.empty() && cursor.roots_seen==anchor.root_count() && now()+.025<deadline){
            ++prior_calls;
            boards=recover_from(prior_cursor,*previous,older,deadline);
            if(!boards.empty())++prior_success;
        }
        last_count=boards.size();''')
    path.write_text(s)
    path=src/"brain.cpp"
    s=replace(path.read_text(),'                bot->belief.spare_limit=', '''                const char* dual=std::getenv("FOGITOS_PRECOMPRESSION_BACKUP");
                bot->belief.dual_bank=bot->belief.packed_updates && bot->spare->sibling_mode && dual && std::string(dual)=="1";
                bot->belief.spare_limit=''')
    path.write_text(s)
    path=src/"adaptive.hpp"
    s=replace(path.read_text(),'            if (spare->sibling_mode) {','''            if (spare->previous) {
                last_metrics.set("parentReserveCalls",spare->prior_calls);
                last_metrics.set("parentReserveSuccesses",spare->prior_success);
                last_metrics.set("parentReserveBoards",spare->previous->root_count());
                last_metrics.set("compactReserveBytes",spare->previous->compact.bytes()+spare->anchor.compact.bytes());
            }
            if (spare->sibling_mode) {''')
    path.write_text(s)
    for file, name in (("dual_probe.cpp","probe"),("brain.cpp","brain")):
        subprocess.run(["c++","-std=c++17","-O3","-pthread",src/file,"-o",out/name],check=True)
