// response.hpp is generated from the audited private-information best response.
#include "response.hpp"

struct Grade {
    Vec gradient;
    double margin = infinity;
    std::array<Triple, 2> values{};
};

Grade grade(const ResponseTree& tree, const Vec& policy, const std::array<Triple,2>& baseline) {
    Grade g;
    for (size_t k : {0, 1}) {
        std::array<Vec,2> by_action;
        g.values[k] = tree.response(policy,k,&by_action);
        for (size_t j : {0, 1}) {
            // A one-hundredth gain against both best replies can spend up to
            // one hundredth against the two ordinary continuation profiles.
            double offset = (j == 0 ? .02 : 0.) - baseline[k][j];
            double margin = g.values[k][j] + offset;
            if (std::abs(dot(policy,by_action[j])-g.values[k][j])>1e-8)
                throw std::runtime_error("Reply cut failed to reproduce the policy value");
            if (margin < g.margin) {
                g.margin=margin;
                g.gradient=by_action[j];
                for (auto& x:g.gradient) x+=offset;
            }
        }
    }
    return g;
}

struct Solution {
    Vec policy;
    double achieved = 0., upper = infinity;
    int steps = 0;
};

Solution solve_root(const ResponseTree& tree, const Vec& native) {
    const std::array<Triple,2> base{tree.response(native,0),tree.response(native,1)};
    Solution best{native};
    Vec policy=native, regret(native.size()), cut_sum(native.size()), policy_sum(native.size());
    for (int t=1;t<=64;++t) {
        Grade g=grade(tree,policy,base);
        if (g.margin>best.achieved) {best.policy=policy;best.achieved=g.margin;}
        for (size_t a=0;a<native.size();++a) {
            cut_sum[a]+=g.gradient[a];
            policy_sum[a]+=policy[a];
            regret[a]=std::max(0.,regret[a]+g.gradient[a]-g.margin);
        }
        // Any observed reply is a valid affine upper bound for every policy.
        best.upper=std::min(best.upper,*std::max_element(g.gradient.begin(),g.gradient.end()));
        best.upper=std::min(best.upper,*std::max_element(cut_sum.begin(),cut_sum.end())/t);
        best.steps=t;
        if (best.upper < best.achieved-1e-7) throw std::runtime_error("Invalid certificate");
        if (best.upper-best.achieved<=.001) break;
        policy=normalized(regret);
    }
    Vec average=normalized(policy_sum);
    double score=grade(tree,average,base).margin;
    if(score>best.achieved){best.policy=average;best.achieved=score;}
    if(best.upper < best.achieved-1e-7) throw std::runtime_error("Invalid average bound");
    return best;
}

void check_hidden_mix() {
    std::vector<Move> actions{parse_move("a2a3"),parse_move("b2b3")};
    auto root=std::make_shared<Node>();
    root->info=std::make_shared<Info>(Identity{true,1},actions);
    auto shared=std::make_shared<Info>(Identity{false,2},actions);
    for(size_t a=0;a<2;++a) {
        auto reply=std::make_shared<Node>();reply->info=shared;
        for(size_t b=0;b<2;++b){
            auto leaf=std::make_shared<Node>();leaf->value=a==b?1.:-1.;reply->children.push_back(leaf);
        }
        root->children.push_back(reply);
    }
    ResponseTree tree(true,{root},{1.},{1.});
    const auto result=solve_root(tree,{1.,0.});
    // Uniform play is feasible and the unchanged nominal opponent caps the
    // four-way objective at .02. A policy need only clear .01 to activate.
    if(result.achieved<.019999 || result.upper>.020001)throw std::runtime_error("Hidden-move contract");
}

int main(int argc,char** argv) {
    contracts(); check_hidden_mix();
    if(argc==1)return 0;
    if(argc!=2)return 2;
    Recall recall;std::vector<std::unique_ptr<Evaluator>> evaluators;RNG rng(1);
    Search search(true,recall,evaluators,rng);
    frontier::restore(search,argv[1],false);search.hard_deadline=infinity;
    Vec early,selected;
    std::cout<<std::setprecision(17);
    for(int budget:{64,256}){
        std::vector<bool> stable(search.actual->actions.size(),true);
        for(int t=(budget==64?1:65);t<=budget;++t){
            search.iteration();
            if(t*2>=budget)for(size_t a=0;a<stable.size();++a)
                stable[a]=stable[a] && search.actual->rm.strategy[a]>0.;
        }
        Vec reach,prior;std::vector<NodePtr> roots;
        for(const auto& group:search.groups)for(size_t i=0;i<group.roots.size();++i){
            const auto& node=group.roots[i].node;
            if(node->info==search.actual){roots.push_back(node);reach.push_back(group.reach*group.chance[i]);prior.push_back(group.prior*group.chance[i]);}
        }
        ResponseTree tree(search.me,roots,reach,prior);
        const Vec raw=search.actual->rm.strategy;
        const Vec played=purified(raw,stable,search.pmax==0.);
        if(budget==64){
            double start=now();
            auto result=solve_root(tree,played);
            early=played;selected=result.achieved>=.01 ? result.policy : early;
            std::cout<<"fit "<<result.achieved<<' '<<result.upper<<' '<<result.steps<<' '<<now()-start<<'\n';
        }
        for(size_t a=0;a<raw.size();++a)
            std::cout<<"move "<<budget<<' '<<uci(search.actual->actions[a])<<' '<<raw[a]<<' '<<played[a]<<' '<<selected[a]<<'\n';
        for(size_t k:{0,1}){
            auto n=tree.response(early,k),p=tree.response(selected,k);
            std::cout<<"values "<<budget<<' '<<k<<' '<<n[0]<<' '<<n[1]<<' '<<p[0]<<' '<<p[1]<<'\n';
        }
    }
}
