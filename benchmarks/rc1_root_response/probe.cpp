#include "belief.cpp"
#include "adaptive.hpp"
#include "frontier.hpp"
#include <iostream>
#include <tuple>

using namespace obscuro;
using Triple = std::array<double, 3>; // Native opponent, infoset best response, fully informed reply.
using Predecessor = std::pair<Info*, size_t>;
struct Visit {
    NodePtr node;
    Predecessor predecessor;
    size_t first_child = 0;
};

class ResponseTree {
    bool me;
    std::vector<Visit> visits;
    std::vector<std::pair<size_t, size_t>> levels;
    std::vector<std::unordered_map<Info*, std::vector<size_t>>> opponent_groups;
    std::array<Vec,2> masses;

public:
    ResponseTree(bool focal, const std::vector<NodePtr>& roots, Vec reach, Vec prior): me(focal) {
        if (roots.empty() || roots.size()!=reach.size() || roots.size()!=prior.size())
            throw std::runtime_error("empty or unmatched roots");
        masses={normalized(reach),normalized(prior)};
        for (const auto& root:roots) visits.push_back({root,{nullptr,0}});
        size_t first=0;
        std::map<Info*,std::pair<size_t,Predecessor>> memories;
        while (first<visits.size()) {
            const size_t end=visits.size();
            const size_t depth=levels.size();
            levels.emplace_back(first,end);
            opponent_groups.emplace_back();
            for (size_t i=first;i<end;++i) {
                const Visit visit=visits[i];
                const auto& n=visit.node;
                if(n->children.empty()) continue;
                if(n->info->player != (depth%2 ? !me : me))
                    throw std::runtime_error("turn does not alternate");
                const bool opponent=n->info->player!=me;
                if(opponent) {
                    const auto expected=std::make_pair(depth,visit.predecessor);
                    auto [it,added]=memories.emplace(n->info.get(),expected);
                    if(!added && it->second!=expected) throw std::runtime_error("inconsistent opponent recall");
                    opponent_groups.back()[n->info.get()].push_back(i);
                }
                visits[i].first_child=visits.size();
                for(size_t a=0;a<n->children.size();++a) {
                    auto pred=opponent?Predecessor{n->info.get(),a}:visit.predecessor;
                    visits.push_back({n->children[a],pred});
                }
            }
            first=end;
        }
    }

    Triple response(const Vec& root_policy, size_t weighting) const {
        Vec cf(visits.size(),0.);
        const Vec& mass=masses.at(weighting);
        std::copy(mass.begin(),mass.end(),cf.begin());
        for(size_t d=0;d<levels.size();++d) {
            const auto [first,end]=levels[d];
            for(size_t i=first;i<end;++i) {
                const auto& v=visits[i];
                if(v.node->children.empty()) continue;
                const Vec& p=d==0?root_policy:v.node->info->rm.strategy;
                for(size_t a=0;a<p.size();++a)
                    cf[v.first_child+a]=cf[i]*(v.node->info->player==me?p[a]:1.);
            }
        }
        std::vector<Triple> utility(visits.size());
        for(size_t d=levels.size();d-->0;) {
            const auto [first,end]=levels[d];
            for(size_t i=first;i<end;++i) {
                const auto& v=visits[i];
                const auto& n=v.node;
                if(n->children.empty()) { utility[i].fill(n->value);continue; }
                const bool opponent=n->info->player!=me;
                const Vec& p=d==0?root_policy:n->info->rm.strategy;
                if(opponent) utility[i][2]=infinity;
                for(size_t a=0;a<p.size();++a) {
                    const auto& child=utility[v.first_child+a];
                    utility[i][0]+=p[a]*child[0];
                    if(opponent) utility[i][2]=std::min(utility[i][2],child[2]);
                    else {
                        utility[i][1]+=p[a]*child[1];
                        utility[i][2]+=p[a]*child[2];
                    }
                }
            }
            for(const auto& [info,group]:opponent_groups[d]) {
                Vec costs(info->actions.size());
                for(size_t i:group) for(size_t a=0;a<costs.size();++a)
                    costs[a]+=cf[i]*utility[visits[i].first_child+a][1];
                const size_t best=std::min_element(costs.begin(),costs.end())-costs.begin();
                for(size_t i:group) utility[i][1]=utility[visits[i].first_child+best][1];
            }
        }
        Triple sum{};
        for(size_t i=0;i<mass.size();++i)
            for(size_t k=0;k<3;++k) sum[k]+=mass[i]*utility[i][k];
        if(sum[1]>sum[0]+1e-9 || sum[2]>sum[1]+1e-9) throw std::runtime_error("best-response bound violated");
        return sum;
    }
};

void contracts() {
    std::vector<Move> moves{parse_move("a2a3"),parse_move("b2b3")};
    for(bool observed:{false,true}) {
        auto root=std::make_shared<Node>();
        root->info=std::make_shared<Info>(Identity{true,1},moves);
        auto shared=std::make_shared<Info>(Identity{false,2},moves);
        for(size_t a=0;a<2;++a) {
            auto reply=std::make_shared<Node>();
            reply->info=observed && a==1?std::make_shared<Info>(Identity{false,3},moves):shared;
            reply->info->rm.strategy={.5,.5};
            for(size_t b=0;b<2;++b) {
                auto terminal=std::make_shared<Node>();
                terminal->value=a==b?1.:-1.;reply->children.push_back(terminal);
            }
            root->children.push_back(reply);
        }
        ResponseTree tree(true,{root},{1.},{1.});
        for(double p:{0.,.3,.5,1.}) {
            const auto vals=tree.response({p,1.-p},0);
            const double expected=observed?-1.:-std::abs(2*p-1);
            if(std::abs(vals[0])>1e-12 || std::abs(vals[1]-expected)>1e-12 || vals[2]!=-1.)
                throw std::runtime_error("analytic test failed");
        }
    }
}

void print_response(const std::string& label,const Triple& values) {
    std::cout<<label;
    for(auto v:values) std::cout<<' '<<v;
    std::cout<<'\n';
}

int main(int argc,char** argv) {
    contracts();
    if(argc==1) return 0;
    if(argc!=2) return 2;
    Recall recall;std::vector<std::unique_ptr<Evaluator>> evaluators;RNG rng(1);
    Search search(true,recall,evaluators,rng);
    frontier::restore(search,argv[1],false);
    search.hard_deadline=infinity;
    Vec initial,proposal;
    std::cout<<std::setprecision(17);
    for(int budget:{64,256}) {
        std::vector<bool> stable(search.actual->actions.size(),true);
        for(int t=(budget==64?1:65);t<=budget;++t) {
            search.iteration();
            if(t*2>=budget) for(size_t a=0;a<stable.size();++a)
                stable[a]=stable[a] && search.actual->rm.strategy[a]>0.;
        }
        Vec reach,prior;
        std::vector<NodePtr> roots;
        for(const auto& g:search.groups) for(size_t i=0;i<g.roots.size();++i) {
            const auto& n=g.roots[i].node;
            if(n->info!=search.actual) continue;
            roots.push_back(n);reach.push_back(g.reach*g.chance[i]);prior.push_back(g.prior*g.chance[i]);
        }
        ResponseTree tree(search.me,roots,reach,prior);
        const Vec raw=search.actual->rm.strategy;
        const Vec played=purified(raw,stable,search.pmax==0.);
        std::cout<<"policy "<<budget;
        for(size_t a=0;a<raw.size();++a) std::cout<<' '<<uci(search.actual->actions[a])<<' '<<raw[a]<<' '<<played[a];
        std::cout<<'\n';
        bool choose=true;
        for(size_t k:{0,1}) {
            const auto native=tree.response(played,k), mix=tree.response(raw,k);
            const auto key=std::to_string(budget)+"-"+std::to_string(k)+"-";
            print_response(key+"native",native);print_response(key+"raw",mix);
            choose=choose && mix[1]>=native[1]+.01 && mix[0]>=native[0]-.01;
            if(budget==256) {
                print_response(key+"earlyNative",tree.response(initial,k));
                print_response(key+"earlyProposal",tree.response(proposal,k));
            }
        }
        if(budget==64) { initial=played;proposal=choose?raw:played;std::cout<<"selected "<<choose<<'\n'; }
    }
}
