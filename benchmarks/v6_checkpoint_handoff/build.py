"""Build independent warm-start workers from the archived queued-helper sources."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace


def build(base, out):
    sources = out / "sources"
    shutil.copytree(base, sources)
    shutil.copy(Path(__file__).with_name("anchor.hpp"), sources)
    preview = sources / "preview.hpp"
    code = replace(preview.read_text(), '#include "adaptive.hpp"', '#include "adaptive.hpp"\n#include "anchor.hpp"')
    code = replace(code, "    std::unordered_set<size_t> first_sample;", """    std::shared_ptr<const checkpoint::Mapped> mapped;
    State parent_at(size_t i) const {return mapped?mapped->at(i):anchor_states.at(i);}
    std::unordered_set<size_t> first_sample;""")
    code = code.replace("anchor_states.size()", "anchor_size()")
    code = replace(code, "size_t anchor_size() const { return anchor_size(); }", """size_t anchor_size() const { return mapped?mapped->size():anchor_states.size(); }
    void from_mapping(std::shared_ptr<const checkpoint::Mapped> source, const std::vector<size_t>& used) {
        if(anchor_size()!=0) throw std::runtime_error("duplicate borrowed checkpoint");
        mapped=std::move(source); first_sample.insert(used.begin(),used.end());
    }""")
    code = replace(code,"parents.push_back(anchor_states[value]);","parents.push_back(parent_at(value));")
    code = replace(code,"Evidence evidence(view,anchor_states.front().turn);","Evidence evidence(view,parent_at(0).turn);")
    code = replace(code, "    void anchor(const Pool& source) {", """    static std::string digest(const std::vector<State>& states) {
        std::vector<std::string> keys;
        for(const auto& state:states) keys.push_back(to_fen(state));
        std::sort(keys.begin(),keys.end());
        uint64_t hash=1469598103934665603ULL;
        for(const auto& key:keys){for(unsigned char ch:key)hash=(hash^ch)*1099511628211ULL;hash=(hash^0xff)*1099511628211ULL;}
        return std::to_string(hash);
    }
    std::string sample_digest() const {return digest(pool.states);}
    void mapped_anchor(std::shared_ptr<const checkpoint::Mapped> source) {
        auto indices=sample_indices(source->size(),parent_count,sample_rng);
        pool.states.clear();
        for(auto i:indices)pool.states.push_back(source->at(i));
        bookmark.from_mapping(source,indices);
        pool.pending=false;pool.started=true;exhausted=false;
    }
    std::pair<size_t,std::string> probe_refill(const Packet& next) const {
        auto copy=bookmark; copy.append(next); auto sample=copy.catch_up(INFINITY);
        return {sample.size(),digest(sample)};
    }
    int fixed_rounds=0;
    void anchor(const Pool& source) {""")
    code = replace(code, "search.solve(pool,history,.35,0,false,deadline)",
                   "search.solve(pool,history,.35,fixed_rounds,false,deadline)")
    preview.write_text(code)

    path = sources / "queued_helper.hpp"
    code = replace(path.read_text(),"    std::deque<Packet> pending;", """    std::deque<Packet> pending;
    size_t first=1;
    auto import_path=std::getenv("FOW_HELPER_ANCHOR");
    if(import_path){
        std::cout<<"READY"<<std::endl;
        std::string request,mode;
        if(!std::getline(std::cin,request))return 0;
        std::istringstream in(request); size_t turn,budget; int rounds;
        if(!(in>>mode>>turn>>budget>>rounds) || (mode!="MAP" && mode!="COPY") || rounds<0)
            throw std::runtime_error("invalid import request");
        auto src=std::make_shared<checkpoint::Mapped>(import_path,side,turn,budget);
        for(const auto& event:src->events)helper.remember(event);
        helper.fixed_rounds=rounds;
        if(mode=="MAP")helper.mapped_anchor(src);
        else {
            Pool source(side,4000000);source.states.clear();source.states.reserve(src->size());
            for(size_t i=0;i<src->size();++i)source.states.push_back(src->at(i));
            source.started=true;source.pending=false;helper.anchor(source);
        }
        Metrics r;r.set("boards",src->size());r.set("turn",turn);
        r.text("sampleDigest",helper.sample_digest());
        r.fields["consumed"]=consumed_events(helper.read_recall(),helper.tip());
        std::cout<<r.json()<<std::endl;
        first=turn+1;
    }""")
    # Keep only the standard startup READY for workers without an import.
    code = replace(code, '    std::cout << "READY" << std::endl;', '    if(!import_path) std::cout << "READY" << std::endl;')
    code = replace(code, "size_t seq = 1;", "size_t seq = first;")
    code = replace(code, "        pending.push_back(std::move(p));", """        size_t check_count=0;std::string check_digest;
        if(import_path && seq==first && helper.fixed_rounds>0){
            auto check=helper.probe_refill(p);check_count=check.first;check_digest=check.second;
        }
        pending.push_back(std::move(p));""")
    code = replace(code, '        answer.metrics.set("seq", seq);', '''        if(!check_digest.empty()){answer.metrics.set("probeCount",check_count);answer.metrics.text("probeDigest",check_digest);}
        if(import_path && helper.fixed_rounds>0)answer.metrics.text("sampleDigest",helper.sample_digest());
        answer.metrics.set("seq", seq);''')
    path.write_text(code)

    path = sources / "native_handoff.hpp"
    code = replace(path.read_text(), "inline std::string consumed_events(",
                   "inline std::vector<std::string> native_events(")
    code = replace(code, '    std::string json = "[";', '''    return events;
}
inline std::string consumed_events(const obscuro::Recall& recall, obscuro::Hist tip) {
    using namespace obscuro;
    const auto events=native_events(recall,tip);
    std::string json = "[";''')
    path.write_text(code)

    path = sources / "brain.cpp"
    code = replace(path.read_text(), "        bool empty=false;", """        bool empty=false;
        size_t completed=0;
        const char* export_path=std::getenv("FOW_EXPORT_ANCHOR");""")
    code = replace(code, "            size_t seq,count;", """            if(export_path && line.rfind("EXPORT ",0)==0){
                size_t seq,bytes;std::istringstream req(line.substr(7));
                if(!(req>>seq>>bytes) || !seq || seq!=completed || !bot)throw std::runtime_error("invalid export request");
                Metrics result;auto status=empty?std::string("no-endpoint"):
                    checkpoint::publish(export_path,bytes,seq,bot->belief,native_events(bot->recall,bot->history));
                result.text("status",status);result.set("boards",bot->belief.states.size());
                std::cout<<result.json()<<std::endl;continue;
            }
            size_t seq,count;""")
    code = replace(code, '            if (bot) m.fields["consumed"]=', '''            if(export_path){
                if(seq!=completed+1 || forced!="-")throw std::runtime_error("invalid exportable sequence");
                completed=seq;
            }
            if (bot) m.fields["consumed"]=''')
    path.write_text(code)
    binary = out / "brain"
    subprocess.run(["c++","-O3","-std=c++17","-pthread",sources/"brain.cpp","-o",binary],check=True)
    return binary
