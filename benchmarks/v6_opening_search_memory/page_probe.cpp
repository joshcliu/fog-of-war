#include "belief.cpp"
#include "adaptive.hpp"
#include "reply_page.hpp"
using namespace opening_memory;
static std::vector<std::string> path_of(const std::map<Hist,std::pair<Hist,std::string>>& links,Hist at) {
    std::vector<std::string> result;
    while(at){const auto& [parent,event]=links.at(at);result.push_back(event);at=parent;}
    return result;
}
static std::string signature(const Recall& recall,const std::vector<Root>& roots){
    std::map<Hist,std::pair<Hist,std::string>> reverse;
    for(const auto& [event,id]:recall.links) reverse.emplace(id,event);
    std::ostringstream out;out<<std::setprecision(17);
    Writer writer{out,{}};
    for(const auto& r:roots){
        for(auto t=r.node->trail;t;t=t->previous) out<<to_fen(t->position)<<'\n';
        for(auto h:r.node->histories)
            for(const auto& event:path_of(reverse,h)) out<<std::quoted(event)<<' ';
        out<<'\n'<<r.counter_reach<<' '<<r.opponent_reach<<' '<<r.gift<<' '<<r.alternate.value()<<'\n';
        writer.node(r.node);
    }
    return out.str();
}
static Hist private_key(Agent& a,const PrivateReply& key){
    auto h=a.recall.append(a.history,"a:"+key.move);
    h=a.recall.append(h,"o:"+key.own_view);
    return a.recall.append(h,"o:"+key.reply_view);
}
static void run(const std::string& full,const std::string& dir,const std::string& engine,uint64_t seed){
    Options opt;opt.engine=engine;opt.seed=seed;opt.paper_v2=true;opt.worlds=256;
    Agent source(true,opt),ordinary(true,opt);
    State b=source.belief.states.front();
    for(auto* a:{&source,&ordinary}){
        auto view=observation(b,true);
        observe_pool(a->belief,view);a->history=a->recall.append(0,"o:"+view);
    }
    auto prepared=load(source,full,infinity);
    ordinary.search->solve(ordinary.belief,ordinary.history);
    auto after=::apply(b,parse_move(prepared.move));
    auto own=observation(after,true);
    std::map<std::string,int> views;
    for(auto m:actions(after)) views[observation(::apply(after,m),true)]++;
    size_t index=0;
    for(const auto& [view,replies]:views){
        PrivateReply key{prepared.move,own,view};
        auto roots=source.search->harvest(2,private_key(source,key));
        const Hist actual=private_key(ordinary,key);
        std::string file=dir+"/reply-"+std::to_string(index++)+".tree";
        size_t nodes;
        {std::ofstream out(file,std::ios::binary);nodes=write_page(*source.search,roots,key,out);}
        // The dictionary being extended belongs to a different ordinary search.
        // The native interner must translate shared private histories correctly.
        double start=now();
        Recall recall=ordinary.recall;
        Search staged(true,recall,ordinary.evaluators,ordinary.rng,opt.worlds);
        auto page=read_page(staged,key,actual,file,infinity);
        double elapsed=now()-start;
        require(page.previous==source.search->previous_value && nodes==page.nodes &&
                signature(recall,page.roots)==signature(source.recall,roots),"reply-page native mismatch");
        std::ifstream f(file,std::ios::binary|std::ios::ate);
        std::cout<<"{\"view\":"<<quote(view)<<",\"replies\":"<<replies<<",\"file\":"<<quote(file)
                 <<",\"move\":"<<quote(key.move)<<",\"ownView\":"<<quote(own)
                 <<",\"roots\":"<<roots.size()<<",\"nodes\":"<<nodes<<",\"bytes\":"<<f.tellg()
                 <<",\"decodeAndRecallCopySeconds\":"<<number(elapsed)<<",\"exact\":true}"<<std::endl;
    }
}
int main(int argc,char** argv){
    try{require(argc==5,"archive output-directory engine seed");initialize();run(argv[1],argv[2],argv[3],std::stoull(argv[4]));}
    catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
}
