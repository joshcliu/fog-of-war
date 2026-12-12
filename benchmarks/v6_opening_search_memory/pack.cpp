#include "belief.cpp"
#include "adaptive.hpp"
#include "packed_page.hpp"
using namespace opening_memory;
using namespace opening_memory::packed;
using Links=std::vector<std::pair<Hist,std::string>>;
static Links ancestry(const Recall& recall){
    Links a(recall.next);
    for(const auto& [edge,id]:recall.links)a.at(id)=edge;
    return a;
}
static std::string opening_move(const Links& a,Hist at){
    while(at){const auto& [parent,event]=a.at(at);if(event.rfind("a:",0)==0)return event.substr(2);at=parent;}
    throw std::runtime_error("missing opening action in private history");
}
struct Encoder {
    Output out;
    std::map<const Info*,uint32_t> ids;
    void node(const NodePtr& n){
        for(auto h:n->histories)out.put<uint32_t>(h);
        out.put(n->value);out.put<uint8_t>(n->fresh+2*n->terminal);out.put<uint16_t>(n->children.size());
        if(n->children.empty())return;
        auto [it,added]=ids.emplace(n->info.get(),ids.size());out.put(it->second);
        if(added){
            auto& info=*n->info;
            for(auto m:info.actions){out.put<uint8_t>(m.from);out.put<uint8_t>(m.to);out.put<int8_t>(m.promotion);}
            out.put<uint64_t>(info.visits);out.put<uint64_t>(info.rm.updates);
            for(auto v:statistics(info))for(double x:*v)out.put(x);
        }
        for(const auto& c:n->children)node(c);
    }
    void write(const Recall& recall,const Page& page,const PrivateReply& key,const std::string& file){
        auto a=ancestry(recall);
        std::unordered_map<std::string,uint32_t> events;std::vector<std::string> ordered;
        for(size_t i=1;i<a.size();++i){
            require(!a[i].second.empty() && a[i].first<i,"encoder requires a topologically ordered recall");
            if(events.emplace(a[i].second,ordered.size()).second)ordered.push_back(a[i].second);
        }
        out.put(format);out.text(key.move);out.text(key.own_view);out.text(key.reply_view);
        out.put<uint32_t>(ordered.size());for(auto& s:ordered)out.text(s);
        out.put<uint32_t>(a.size()-1);
        for(size_t i=1;i<a.size();++i){out.put<uint32_t>(a[i].first);out.put(events.at(a[i].second));}
        out.put(page.previous);out.put<uint32_t>(page.roots.size());
        for(const auto& r:page.roots){
            out.text(opening_move(a,r.node->histories[true]));out.text(opening_move(a,r.node->histories[false]));
            out.put(r.counter_reach);out.put(r.opponent_reach);out.put(r.gift);out.put(r.alternate.value());node(r.node);
        }
        out.finish(file);
    }
};
static void compare(const Recall& source,const Recall& live,const Page& a,const Page& b){
    auto links=ancestry(source);
    std::vector<Hist> mapped(links.size());
    for(size_t id=1;id<links.size();++id)mapped[id]=live.links.at({mapped.at(links[id].first),links[id].second});
    require(a.roots.size()==b.roots.size() && a.nodes==b.nodes && a.previous==b.previous,"page metadata parity");
    std::map<const Info*,const Info*> infos,reverse;
    std::function<void(const NodePtr&,const NodePtr&)> walk=[&](const NodePtr& x,const NodePtr& y){
        require(x->board==y->board && x->terminal==y->terminal && x->value==y->value && x->fresh==y->fresh &&
                x->children.size()==y->children.size() && mapped.at(x->histories[0])==y->histories[0] &&
                mapped.at(x->histories[1])==y->histories[1],"node private state parity");
        auto p=x->trail,q=y->trail;
        while(p && q){require(p->depth==q->depth && p->position==q->position,"repetition parity");p=p->previous;q=q->previous;}
        require(!p && !q,"repetition length parity");
        if(!x->info){require(!y->info,"unexpected infoset");return;}
        auto& ix=*x->info;auto& iy=*y->info;
        auto [it,first]=infos.emplace(&ix,&iy);
        require(it->second==&iy,"split infoset");
        if(first){
            require(reverse.emplace(&iy,&ix).second && ix.identity.first==iy.identity.first &&
                    mapped.at(ix.identity.second)==iy.identity.second && ix.visits==iy.visits && ix.rm.updates==iy.rm.updates &&
                    ix.actions.size()==iy.actions.size(),"infoset parity");
            for(size_t j=0;j<ix.actions.size();++j)require(uci(ix.actions[j])==uci(iy.actions[j]),"action parity");
            auto xv=statistics(ix),yv=statistics(iy);
            for(size_t j=0;j<xv.size();++j)require(*xv[j]==*yv[j],"solver state parity");
        }
        for(size_t j=0;j<x->children.size();++j)walk(x->children[j],y->children[j]);
    };
    for(size_t i=0;i<a.roots.size();++i){
        const auto& x=a.roots[i];const auto& y=b.roots[i];
        require(x.counter_reach==y.counter_reach && x.opponent_reach==y.opponent_reach && x.alternate==y.alternate &&
                x.gift==y.gift && x.fresh==y.fresh && x.sampling_mass==y.sampling_mass,"root parity");
        walk(x.node,y.node);
    }
}
int main(int argc,char** argv){
    try{
        require(argc==6,"text binary opener own-view reply-view");initialize();
        PrivateReply key{argv[3],argv[4],argv[5]};
        std::vector<std::unique_ptr<Evaluator>> eval;RNG rng(1);
        auto initial=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        Recall source,live;
        live.append(0,"private-history-identity-fixture");
        Search from(true,source,eval,rng,256),to(true,live,eval,rng,256);
        auto a=read_page(from,key,private_history(source,key,initial),argv[1],infinity);
        Encoder encoder;encoder.write(source,a,key,argv[2]);
        auto actual=private_history(live,key,initial);
        auto start=now();auto b=packed::load(to,key,actual,argv[2],infinity);auto elapsed=now()-start;
        compare(source,live,a,b);
        // A valid image used at a different information set must be rejected.
        PrivateReply wrong=key;wrong.reply_view[0]=wrong.reply_view[0]=='?'?'-':'?';
        bool rejected=false;
        try{packed::load(to,wrong,actual,argv[2],infinity);}catch(const std::runtime_error&){rejected=true;}
        require(rejected,"accepted wrong private observation");
        std::cout<<"{\"exact\":true,\"wrongKeyRejected\":true,\"nodes\":"<<b.nodes<<",\"seconds\":"<<elapsed<<"}\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
}
