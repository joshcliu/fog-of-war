// Experimental probability-carrying, resumable private-history DAG.
// No actor integration or default changes. Referee truth is never an input.
#include "../contextual_search/history.cpp"
#include <deque>
#include <map>
#include <set>
#include <unordered_map>
#include <iomanip>
#include <memory>

namespace wb {
using Mass = long double;
using Repetitions = std::map<std::string,int>;
std::string canonical(State s, bool clocks) {
    bool ep=false;
    if(s.ep>=0) moves(s,s.turn,[&](Move m){ep |= s.kind(m.from)==0 && m.to==s.ep
        && m.from%8!=m.to%8 && !(s.occupied()&bit(m.to));});
    if(!ep) s.ep=-1;
    s.promoted=0; s.fullmove=1; if(!clocks) s.halfmove=0;
    return to_fen(s);
}
std::string encode(const Repetitions& reps) {
    std::string text;
    for(const auto& [key,n]:reps) text+=key+"#"+std::to_string(n)+"|";
    return text;
}
Repetitions decode(const std::string& text) {
    Repetitions out; size_t begin=0;
    while(begin<text.size()) {
        size_t end=text.find('|',begin), sep=text.find('#',begin);
        if(end==std::string::npos || sep==std::string::npos || sep>end)
            throw std::runtime_error("invalid repetition serialization");
        auto key=text.substr(begin,sep-begin); int n=std::stoi(text.substr(sep+1,end-sep-1));
        if(n<1 || n>2 || canonical(from_fen(key),false)!=key || out.count(key))
            throw std::runtime_error("invalid repetition entry");
        out[key]=n; begin=end+1;
    }
    return out;
}
struct Event {
    Evidence evidence; std::string own; bool continued;
    Event(std::string view,bool side,std::string action,bool alive)
        : evidence(view,side),own(action),continued(alive) {}
};
struct Node {
    State board; Repetitions reps; size_t depth;
    Mass incoming=0, pending=0, active=0;
    size_t cursor=0; bool queued=false, prepared=false;
    std::vector<Move> menu; std::vector<double> probabilities;
    Node(State s, Repetitions r,size_t d):board(s),reps(std::move(r)),depth(d) {}
};
struct Belief {
    bool side; int model; size_t capacity;
    std::vector<double> odds,head;
    std::vector<Event> events;
    std::deque<Node> nodes; // references remain valid while successors are added
    std::vector<std::unordered_map<std::string,size_t>> layers;
    std::set<std::pair<size_t,size_t>> ready;
    size_t transitions=0, merges=0, batches=0, services=0, compactions=0;
    Mass rejected=0, log_evidence=0;
    bool failed=false;
    Belief(State s,Repetitions reps,Mass mass,bool white,int mode,size_t cap,
           const double* logits,const double* weights):side(white),model(mode),capacity(cap) {
        if(mode<0 || mode>1 || cap<1) throw std::runtime_error("invalid configuration");
        if(mode) {odds.assign(logits,logits+4096);head.assign(weights,weights+1620);}
        layers.resize(1); add(s,reps,0,mass);
    }
    void enqueue(size_t id) {
        auto& n=nodes[id];
        if(!n.queued && n.depth<events.size() && (n.active>0 || n.pending>0)) {
            ready.emplace(n.depth,id); n.queued=true;
        }
    }
    void add(State s,const Repetitions& reps,size_t depth,Mass mass) {
        if(!(mass>0) || !std::isfinite(mass)) throw std::runtime_error("invalid incoming mass");
        auto key=canonical(s,true)+";"+encode(reps);
        auto& layer=layers.at(depth); auto found=layer.find(key); size_t id;
        if(found==layer.end()) {
            if(nodes.size()>=capacity) {failed=true;throw std::runtime_error("state capacity exhausted; no silent pruning");}
            id=nodes.size(); nodes.emplace_back(s,reps,depth);layer.emplace(std::move(key),id);
        } else {id=found->second; ++merges;}
        auto& node=nodes[id];node.incoming+=mass;node.pending+=mass;enqueue(id);
    }
    void append(const std::string& view,const std::string& own,bool alive) {
        if(failed) throw std::runtime_error("failed belief cannot resume");
        const size_t depth=events.size();
        events.emplace_back(view,side,own,alive);layers.emplace_back();
        for(const auto& [key,id]:layers[depth]) enqueue(id);
    }
    void prepare(Node& n) {
        n.prepared=true;
        const auto& ev=events[n.depth]; const bool ours=n.board.turn==side;
        if(ours!=!ev.own.empty() || !live(n.board)) return;
        if(auto it=n.reps.find(canonical(n.board,false));it!=n.reps.end() && it->second>=3) return;
        moves(n.board,n.board.turn,[&](Move m){n.menu.push_back(m);});
        if(ours) {
            n.menu.erase(std::remove_if(n.menu.begin(),n.menu.end(),[&](Move m){return uci(m)!=ev.own;}),n.menu.end());
            n.probabilities.assign(n.menu.size(),1.);
        } else if(!n.menu.empty()) {
            n.probabilities=model ? policy(observation(n.board,n.board.turn),n.board.turn,n.menu,odds.data(),head.data())
                : std::vector<double>(n.menu.size(),1./n.menu.size());
        }
        // Model normalization precedes evidence filtering, never per surviving parent.
    }
    void step(int schedule) {
        auto it=(schedule==0 || (schedule==2 && services%8==7)) ? ready.begin() : std::prev(ready.end());
        const size_t id=it->second;ready.erase(it);auto& n=nodes[id];n.queued=false;++services;
        if(!n.prepared) prepare(n);
        if(n.active==0) {n.active=n.pending;n.pending=0;n.cursor=0;++batches;}
        if(n.menu.empty()) {rejected+=n.active;n.active=0;enqueue(id);return;}
        const size_t i=n.cursor;const Move m=n.menu.at(i);
        const Mass mass=n.active*n.probabilities.at(i);
        State child=::apply(n.board,m);auto reps=n.reps;
        if(child.halfmove==0 || child.rights!=n.board.rights) reps.clear();
        const int visits=++reps[canonical(child,false)];
        const auto& ev=events[n.depth];
        const bool compatible=ev.evidence.matches(child) && (!ev.continued || (visits<3 && live(child)));
        if(compatible) add(child,reps,n.depth+1,mass); else rejected+=mass;
        ++n.cursor;++transitions;
        if(n.cursor==n.menu.size()) {n.active=0;n.cursor=0;}
        enqueue(id);
    }
    size_t advance(double seconds,size_t work,int schedule) {
        if(failed || seconds<0 || schedule<0 || schedule>2) throw std::runtime_error("invalid advance");
        const auto end=Clock::now()+std::chrono::duration<double>(seconds);
        size_t done=0;
        while(!ready.empty() && done<work && Clock::now()<end) {step(schedule);++done;}
        return done;
    }
    Mass total() const {
        Mass sum=0;for(const auto& [key,id]:layers.back())sum+=nodes[id].incoming;return sum;
    }
    void compact() {
        if(failed || !ready.empty()) throw std::runtime_error("cannot compact unfinished mass");
        Mass sum=total(); if(sum==0) return;
        std::vector<Node> keep;keep.reserve(layers.back().size());
        for(const auto& [key,id]:layers.back()) {
            const auto& n=nodes[id];keep.emplace_back(n.board,n.reps,n.depth);
            keep.back().incoming=keep.back().pending=n.incoming/sum;
        }
        log_evidence+=std::log(sum);nodes.clear();ready.clear();
        for(auto& layer:layers)layer.clear();
        for(const auto& n:keep)add(n.board,n.reps,n.depth,n.incoming);
        ++compactions;
    }
    std::string snapshot() const {
        std::ostringstream out;out<<std::setprecision(21);
        for(const auto& [key,id]:layers.back()) {
            const auto& n=nodes[id];out<<canonical(n.board,true)<<'\t'<<n.incoming<<'\t'<<encode(n.reps)<<'\n';
        }
        return out.str();
    }
    std::string stats() const {
        std::ostringstream out;out<<std::setprecision(21);
        out<<events.size()<<' '<<nodes.size()<<' '<<ready.size()<<' '<<layers.back().size()<<' '
           <<transitions<<' '<<merges<<' '<<batches<<' '<<total()<<' '<<log_evidence<<' '<<compactions;
        return out.str();
    }
};
thread_local std::string text,error;
}
extern "C" const char* wb_error(){return wb::error.c_str();}
extern "C" void* wb_create(const char* fen,const char* repetition,double mass,int white,int model,size_t cap,
                            const double* odds,const double* head) {
    try {initialize(); auto s=from_fen(fen);auto r=wb::decode(repetition);
        if(r.empty())r[wb::canonical(s,false)]=1;
        if(!r.count(wb::canonical(s,false)))throw std::runtime_error("missing current repetition state");
        return new wb::Belief(s,r,mass,white!=0,model,cap,odds,head);
    }catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
extern "C" void wb_free(void* p){delete static_cast<wb::Belief*>(p);}
extern "C" size_t wb_pending(void* p){return static_cast<wb::Belief*>(p)->ready.size();}
extern "C" int wb_append(void* p,const char* view,const char* own,int alive) {
    try {static_cast<wb::Belief*>(p)->append(view,own,alive!=0);return 0;}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" long long wb_advance(void* p,double seconds,size_t work,int schedule) {
    try{return static_cast<wb::Belief*>(p)->advance(seconds,work,schedule);}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" int wb_compact(void* p) {
    try{static_cast<wb::Belief*>(p)->compact();return 0;}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" int wb_add_seed(void* p,const char* fen,const char* repetition,double mass) {
    try{auto* belief=static_cast<wb::Belief*>(p);
        if(belief->compactions || belief->failed)throw std::runtime_error("cannot inject old mass after compaction/failure");
        auto s=from_fen(fen);auto r=wb::decode(repetition);if(r.empty())r[wb::canonical(s,false)]=1;
        belief->add(s,r,0,mass);return 0;}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" const char* wb_snapshot(void* p){wb::text=static_cast<wb::Belief*>(p)->snapshot();return wb::text.c_str();}
extern "C" const char* wb_stats(void* p){wb::text=static_cast<wb::Belief*>(p)->stats();return wb::text.c_str();}
