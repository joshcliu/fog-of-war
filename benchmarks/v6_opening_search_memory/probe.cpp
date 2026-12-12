#include "belief.cpp"
#include "adaptive.hpp"
#include "carry.hpp"
using namespace opening_memory;

static void see(Agent& a,const std::string& view) {
    observe_pool(a.belief,view);
    a.history=a.recall.append(a.history,"o:"+view);
}
static void first_view(Agent& a) {
    see(a,observation(a.belief.states.front(),true));
}
struct Panel {
    std::string full;
    size_t actual=0, actual_expanded=0, carried=0, off_path=0;
};
static void count_expanded(const NodePtr& n,size_t& count) {
    if(n->children.empty()) return;
    ++count;
    for(const auto& c:n->children) count_expanded(c,count);
}
// The decision-facing arguments contain only the seat's observed events. Full
// simulated boards used below come from the search being audited.
static Panel inspect(Agent& a,const std::string& opener,const std::string& after_own,
                     const std::string& after_reply) {
    Hist h=a.recall.append(a.history,"a:"+opener);
    h=a.recall.append(h,"o:"+after_own);h=a.recall.append(h,"o:"+after_reply);
    auto& s=*a.search;
    s.hard_deadline=infinity;
    auto roots=s.harvest(2,h);
    Panel p;
    std::ostringstream out;out<<std::setprecision(17);
    Writer writer{out,{}};
    std::unordered_map<Hist,std::pair<Hist,std::string>> events;
    for(const auto& [key,id]:a.recall.links) events.emplace(id,key);
    for(auto& root:roots){
        auto& n=root.node;
        ++p.carried;
        if(n->histories[true]==h){++p.actual;count_expanded(n,p.actual_expanded);}
        else ++p.off_path;
        out<<to_fen(n->board)<<' '<<root.counter_reach<<' '<<root.opponent_reach<<' '
           <<root.gift<<' '<<root.alternate.value()<<'\n';
        for(auto id:n->histories){
            while(id){auto& event=events.at(id);out<<std::quoted(event.second)<<' ';id=event.first;}
            out<<'\n';
        }
        writer.node(n);
    }
    p.full=out.str();
    return p;
}
static void probe(const std::string& engine,const std::string& image,uint64_t seed,
                  double prep_seconds,double ordinary_seconds) {
    Options opt;opt.engine=engine;opt.seed=seed;opt.paper_v2=true;opt.worlds=256;
    opt.capacity=4000000;opt.overflow_sample=262144;opt.deep_reserve=true;
    Agent prepared(true,opt),ordinary(true,opt),loaded(true,opt);
    first_view(prepared);first_view(ordinary);first_view(loaded);
    auto baseline=ordinary.search->solve(ordinary.belief,ordinary.history,ordinary_seconds);
    auto trained=prepared.search->solve(prepared.belief,prepared.history,prep_seconds);
    std::string move=uci(trained.first);
    std::cerr<<"completed preparation "<<trained.second.json()<<'\n';
    std::ostringstream direct;
    size_t nodes=save(prepared,move,direct);
    std::cerr<<"archive nodes "<<nodes<<" bytes "<<direct.str().size()<<'\n';
    {std::ofstream out(image,std::ios::binary);out<<direct.str();require(bool(out),"write image");}
    auto started=now();
    auto reused=load(loaded,image,infinity);
    const double load_seconds=now()-started;
    std::ostringstream check;
    require(save(loaded,reused.move,check)==nodes && check.str()==direct.str(),"round trip mismatch");
    // The referee enumerates every legal reply; identical White transcripts
    // generate one call to inspect, even if multiple true boards produced it.
    auto board=::apply(prepared.belief.states.front(),trained.first);
    std::string own=observation(board,true);
    std::map<std::string,std::vector<std::string>> classes;
    for(auto reply:actions(board)) classes[observation(::apply(board,reply),true)].push_back(uci(reply));
    std::cout<<"{\"kind\":\"image\",\"move\":"<<quote(move)<<",\"ordinaryChoice\":"<<quote(uci(baseline.first))
             <<",\"nodes\":"<<nodes<<",\"bytes\":"<<direct.str().size()<<",\"loadSeconds\":"<<number(load_seconds)
             <<",\"prepared\":"<<trained.second.json()<<",\"ordinary\":"<<baseline.second.json()<<"}\n";
    for(const auto& [view,replies]:classes){
        auto expected=inspect(prepared,move,own,view);
        auto got=inspect(loaded,move,own,view);
        auto usual=inspect(ordinary,move,own,view);
        require(expected.full==got.full,"native and restored harvest disagree");
        std::cout<<"{\"kind\":\"reply\",\"view\":"<<quote(view)<<",\"replies\":[";
        for(size_t i=0;i<replies.size();++i) std::cout<<(i?",":"")<<quote(replies[i]);
        std::cout<<"],\"actualRoots\":"<<got.actual<<",\"offPath\":"<<got.off_path
                 <<",\"actualExpanded\":"<<got.actual_expanded<<",\"ordinaryActualRoots\":"<<usual.actual
                 <<",\"ordinaryActualExpanded\":"<<usual.actual_expanded<<"}\n";
    }
}
int main(int argc,char** argv){
    try {
        require(argc==6,"engine image seed prep-seconds ordinary-seconds");
        initialize();probe(argv[1],argv[2],std::stoull(argv[3]),std::stod(argv[4]),std::stod(argv[5]));
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
