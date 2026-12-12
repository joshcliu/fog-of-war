// A transfer image for v6's first White search. The next live turn still uses
// native harvest() and construct(). No future observation is stored as a key.
#pragma once
namespace opening_memory {
using namespace obscuro;
constexpr size_t node_limit=1000000, byte_limit=64*1024*1024;
inline void require(bool ok,const char* message) {
    if(!ok) throw std::runtime_error(message);
}
template<class T> T read(std::istream& in) {
    T v{};
    require(bool(in>>v),"truncated opening search image");
    return v;
}
inline double scalar(std::istream& in) {
    double v=read<double>(in);
    require(std::isfinite(v),"non-finite opening search value");
    return v;
}
inline std::vector<Vec*> statistics(Info& info) {
    return {&info.rm.q,&info.rm.pred,&info.rm.strategy,&info.utilities,&info.cf_values,
            &info.count,&info.mean,&info.m2,&info.selected};
}
struct Writer {
    std::ostream& out;
    std::map<const Info*,size_t> ids;
    size_t nodes=0;
    void node(const NodePtr& n) {
        require(++nodes<=node_limit,"opening tree exceeded one million nodes");
        require(!n->expanding,"opening tree contains an unfinished expansion");
        out<<n->value<<' '<<n->fresh<<' '<<n->children.size()<<'\n';
        if(n->children.empty()) return;
        auto [it,added]=ids.emplace(n->info.get(),ids.size());
        out<<it->second<<'\n';
        if(added){
            auto& info=*n->info;
            out<<info.visits<<' '<<info.rm.updates;
            for(auto move:info.actions) out<<' '<<uci(move);
            for(auto vec:statistics(info)) for(double x:*vec) out<<' '<<x;
            out<<'\n';
        }
        for(auto& child:n->children) node(child);
    }
};
inline size_t save(const Agent& a,const std::string& move,std::ostream& out) {
    const auto& s=*a.search;
    require(a.side && a.own_moves==0 && s.generation==1 && s.groups.size()==1
            && s.roots.size()==1 && ply(s.roots.front().node->board)==0,"requires first White search");
    const auto& g=s.groups.front();
    require(g.roots.size()==1 && g.chance==Vec{1.},"unexpected opening root weights");
    out<<std::setprecision(17)<<"FOW_WHITE_CARRY_V1 "<<move<<' '<<s.previous_value<<' '
       <<g.alt<<' '<<g.reach<<'\n';
    Writer writer{out,{}};
    writer.node(g.roots.front().node);
    require(bool(out),"failed writing opening image");
    return writer.nodes;
}
struct Reader {
    Search& s;
    std::istream& in;
    double deadline;
    std::vector<std::shared_ptr<Info>> infos;
    size_t nodes=0;
    NodePtr node(const State& b,const std::array<Hist,2>& h,
                 const std::shared_ptr<const Trail>& parent={},size_t depth=0) {
        require(++nodes<=node_limit && depth<=128,"opening image node or depth limit");
        if((nodes&31)==1) check_time(deadline);
        auto n=s.leaf(b,h,parent);
        double v=scalar(in);
        if(n->terminal) require(v==n->value,"inconsistent terminal value");
        n->value=v;
        unsigned fresh=read<unsigned>(in);
        require(fresh<=1,"invalid freshness");
        n->fresh=bool(fresh);
        size_t count=read<size_t>(in);
        if(!count) return n;
        auto moves=actions(b);
        require(!n->terminal && count==moves.size(),"incompatible action set");
        auto id=read<size_t>(in);
        Identity identity{b.turn,h[b.turn]};
        if(id==infos.size()){
            auto info=std::make_shared<Info>(identity,moves);
            info->visits=read<uint64_t>(in);info->rm.updates=read<uint64_t>(in);
            for(auto m:moves) require(read<std::string>(in)==uci(m),"changed native action order");
            for(auto vec:statistics(*info)) for(double& x:*vec) x=scalar(in);
            auto& p=info->rm.strategy;
            require(*std::min_element(p.begin(),p.end())>=0 &&
                    std::abs(std::accumulate(p.begin(),p.end(),0.)-1)<1e-8,"invalid policy");
            require(s.infos.emplace(identity,info).second,"split private information set");
            infos.push_back(info);
        }
        require(id<infos.size() && infos[id]->identity==identity,"invalid shared private history");
        n->info=infos[id];
        for(auto m:moves){
            auto state=::apply(b,m);
            auto next=h;
            next[b.turn]=s.recall.append(next[b.turn],"a:"+uci(m));
            for(bool side:{false,true}) next[side]=s.recall.append(next[side],"o:"+observation(state,side));
            n->children.push_back(node(state,next,n->trail,depth+1));
        }
        return n;
    }
};
inline bool initial_white(const Agent& a) {
    if(!a.side || a.own_moves || a.belief.states.size()!=1 || a.search->generation) return false;
    const State& b=a.belief.states.front();
    if(to_fen(b)!="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1") return false;
    auto k=a.recall.links.find({0,"o:"+observation(b,true)});
    return k!=a.recall.links.end() && k->second==a.history;
}
struct Receipt {
    std::string move;
    size_t nodes;
};
inline Receipt load(Agent& a,const std::string& path,double deadline) {
    require(initial_white(a),"opening image requires matching initial private history");
    std::ifstream in(path,std::ios::binary|std::ios::ate);
    require(bool(in) && in.tellg()>0 && in.tellg()<=std::streamoff(byte_limit),"opening image size or path");
    in.seekg(0);
    require(read<std::string>(in)=="FOW_WHITE_CARRY_V1","opening image version");
    auto move=read<std::string>(in);
    double previous=scalar(in),alt=scalar(in),reach=scalar(in);
    require(reach>=0 && reach<=1+1e-12,"invalid prior reach");
    // Stage the graph and recall dictionary together. Timeouts and rejected
    // files leave the live seed, belief, history, and previous search intact.
    Recall recall=a.recall;
    Search staged(a.side,recall,a.evaluators,a.rng,a.options.worlds);
    auto& b=a.belief.states.front();
    std::array<Hist,2> h{recall.append(0,"fresh:1:"+to_fen(b)),a.history};
    Reader reader{staged,in,deadline,{}};
    auto root=reader.node(b,h);
    require(root->info && root->info->identity==Identity{true,a.history},"opening image lacks root");
    bool legal=false;
    for(auto m:root->info->actions) legal|=uci(m)==move;
    require(legal,"illegal archived opening move");
    std::string extra;
    require(!(in>>extra) && in.eof(),"trailing opening image data");
    Root r(root);r.fresh=true;
    Group g;g.roots.push_back(r);g.reach=reach;g.alt=alt;g.chance={1.};
    staged.groups.push_back(std::move(g));staged.roots.push_back(std::move(r));
    check_time(deadline);
    auto& live=*a.search;
    std::swap(a.recall,recall);
    live.groups.swap(staged.groups);live.roots.swap(staged.roots);live.infos.swap(staged.infos);
    live.actual=root->info;live.generation=1;live.previous_value=previous;
    return {move,reader.nodes};
}
} // namespace opening_memory
