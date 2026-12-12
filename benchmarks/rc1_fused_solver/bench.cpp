#include "belief.cpp"
#include "adaptive.hpp"
#include "frontier.hpp"

using namespace obscuro;

// This supplement includes every additional field modified by iteration()
// which is not already part of frontier::dump.
void write_transient(Search& search, const std::string& path) {
    std::ofstream out(path);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out<<std::setprecision(17);
    std::unordered_set<Node*> visited;
    std::unordered_set<Info*> measured;
    std::function<void(const NodePtr&)> walk=[&](const NodePtr& n) {
        if(!visited.insert(n.get()).second) return;
        out << n->fresh << '\n';
        if(n->info && measured.insert(n->info.get()).second)
            for(const Vec* v : {&n->info->cf_values,&n->info->utilities}) {
                for(double x:*v) out << x << ' ';
                out << '\n';
            }
        for(auto& child:n->children) walk(child);
    };
    for(auto& g:search.groups) {
        out<<g.value<<'\n';
        for(auto& root:g.roots)walk(root.node);
    }
    for(double x:search.selector->utilities)out<<x<<' ';
}

int main(int argc,char** argv) {
    if(argc!=5)return 2;
    Recall recall;std::vector<std::unique_ptr<Evaluator>> evaluators;RNG rng(1);
    Search search(true,recall,evaluators,rng);
    if(std::string(argv[1])=="fixture"){
        auto a=std::make_shared<Node>();a->value=1.;
        auto b=std::make_shared<Node>();b->value=-1.;
        auto root=std::make_shared<Node>();
        root->info=std::make_shared<Info>(Identity{true,1},std::vector<Move>(2));
        root->info->rm.strategy={0.,1.};root->children={a,b};
        WeightedRoots roots{{a,0.},{root,.5},{b,1.}};
        Vec val;
        joint_cfr_values(roots,true,true,infinity,val);
        if(val!=Vec({0.,-1.,-1.}) || root->info->cf_values!=Vec({.5,-.5}))return 3;
        return 0;
    }
    frontier::restore(search,argv[1],false);
    search.fused_solver=std::string(argv[2])=="fused";
    std::string mode=argv[3],path=argv[4];
    if(mode=="check") {
        frontier::trace(search,path+".policy");
        frontier::dump(search,path+".state");
        write_transient(search,path+".transient");
    } else {
        double begin=now();
        for(int i=0;i<256;++i)search.iteration();
        std::cout<<std::setprecision(17)<<now()-begin<<'\n';
    }
}
