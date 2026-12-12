// Read-only profiling after the solver has selected a move and joined its workers.
#pragma once
namespace obscuro {
inline void count_horizon(const NodePtr& n,int ply,double mass,std::array<double,7>& out) {
    if(mass<=0.) return;
    if(n->terminal) { out.at(ply+2)+=mass;return; }
    if(n->children.empty()) { out.at(ply-1)+=mass;return; }
    if(ply==3) { out[6]+=mass;return; }
    const auto& p=n->info->rm.strategy;
    if(p.size()!=n->children.size()) throw std::runtime_error("broken private action menu");
    for(size_t a=0;a<p.size();++a) count_horizon(n->children[a],ply+1,mass*p[a],out);
}

inline std::string horizon_json(const Search& search) {
    std::vector<NodePtr> roots;Vec dynamic,prior;
    for(const auto& group:search.groups) for(size_t i=0;i<group.roots.size();++i) {
        auto node=group.roots[i].node;
        if(node->info!=search.actual) continue;
        roots.push_back(node);
        dynamic.push_back(group.reach*group.chance[i]);prior.push_back(group.prior*group.chance[i]);
    }
    if(roots.empty()) throw std::runtime_error("no focal roots");
    std::array<Vec,2> mass{normalized(dynamic),normalized(prior)};
    std::ostringstream out;out<<std::setprecision(17)<<"{";
    for(size_t a=0;a<search.actual->actions.size();++a) {
        if(a) out<<',';
        out<<quote(uci(search.actual->actions[a]))<<":[";
        for(size_t k=0;k<2;++k) {
            std::array<double,7> distribution{};
            for(size_t i=0;i<roots.size();++i)
                count_horizon(roots[i]->children.at(a),1,mass[k][i],distribution);
            if(std::abs(std::accumulate(distribution.begin(),distribution.end(),0.)-1.)>1e-8)
                throw std::runtime_error("horizon mass lost");
            if(k)out<<',';
            out<<'[';
            for(size_t j=0;j<distribution.size();++j) { if(j)out<<',';out<<distribution[j]; }
            out<<']';
        }
        out<<']';
    }
    out<<'}';return out.str();
}
}
