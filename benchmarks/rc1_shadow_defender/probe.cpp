// Preserve one simulated defender transcript per currently compatible focal board.
#include "belief.cpp"
#include <iostream>
#include <map>
#include <memory>
#include <numeric>
#include <optional>
#include <random>
#include <unordered_map>

struct Step {
    std::shared_ptr<const Step> prior;
    std::string defender_move,view;
};
using Path = std::shared_ptr<const Step>;
struct Witness {
    Path path;
    size_t paths_seen=0;
};
using Worlds = std::unordered_map<State,Witness,Hash>;

bool danger(const State& s){
    U king=s.pieces[5]&s.colors[s.turn];
    if(!king)throw std::runtime_error("missing king");
    return attacked(s,__builtin_ctzll(king),!s.turn);
}
bool live(const State& s){
    if(s.halfmove>=100 || !survived(s,!s.turn))return false;
    bool any=false;moves(s,s.turn,[&](Move){any=true;});return any;
}

std::optional<double> shadow(Path path,const std::string& end,bool side,bool& compressed){
    Pool pool(side,1024);pool.overflow_sample=256;pool.overflow_seed=7137805;
    std::vector<const Step*> order;
    for(auto link=path;link;link=link->prior)order.push_back(link.get());
    auto observe=[&](const std::string& view){
        if(fb_observe(&pool,view.c_str(),0.)==0)return true;
        if(pool.error!="empty" || !pool.overflow_updates)throw std::runtime_error("unexpected shadow failure "+pool.error);
        return false;
    };
    for(auto it=order.rbegin();it!=order.rend();++it){
        const auto* s=*it;
        if(!s->defender_move.empty() && fb_move(&pool,s->defender_move.c_str()))throw std::runtime_error(pool.error);
        if(!observe(s->view)){compressed=true;return {};}
    }
    if(!observe(end)){compressed=true;return {};}
    compressed=pool.overflow_updates>0;
    double bad=std::count_if(pool.states.begin(),pool.states.end(),danger);
    return bad/pool.states.size();
}

int main(int argc,char** argv){
    if(argc!=3)return 2;
    initialize();
    const bool actor=std::string(argv[1])=="white";
    std::mt19937_64 witness_rng(std::stoull(argv[2]));
    Pool start(actor,4000000);
    Worlds worlds;
    std::string cmd;
    std::cout.precision(15);
    while(std::cin>>cmd){
        if(cmd=="start"){
            std::string view;std::cin>>view;
            auto s=start.states.front();
            if(observation(s,actor)!=view)throw std::runtime_error("bad initial view");
            worlds[s]={std::make_shared<Step>(Step{{},"",observation(s,!actor)}),1};
        }else if(cmd=="step"){
            std::string own,view;std::cin>>own>>view;
            Evidence matches(view,actor);
            Worlds next;
            for(const auto& [b,w]:worlds){
                auto trial=[&](Move m){
                    auto child=apply(b,m);
                    if(child.halfmove>=100 || !survived(child,b.turn) || !matches.matches(child))return;
                    auto& dest=next[child];
                    if(++dest.paths_seen!=1 && std::uniform_int_distribution<size_t>(1,dest.paths_seen)(witness_rng)!=1)return;
                    dest.path=std::make_shared<Step>(Step{w.path,b.turn==actor?"":uci(m),observation(child,!actor)});
                };
                if(b.turn==actor){
                    if(own=="-")throw std::runtime_error("missing focal move");
                    trial(parse_move(own));
                }else{
                    if(own!="-")throw std::runtime_error("opponent move exposed");
                    moves(b,b.turn,trial);
                }
            }
            worlds.swap(next);
        }else if(cmd=="count"){
            size_t n;std::cin>>n;if(n!=worlds.size())throw std::runtime_error("actor belief mismatch");
        }else if(cmd=="predict"){
            int ply;uint64_t seed;size_t cap;std::string chosen;std::cin>>ply>>seed>>cap>>chosen;
            std::vector<const Worlds::value_type*> draws;
            for(const auto& entry:worlds)draws.push_back(&entry);
            std::sort(draws.begin(),draws.end(),[](const auto* a,const auto* b){
                return RankedBoard{0,a->first}<RankedBoard{0,b->first};
            });
            std::mt19937_64 rng(seed);std::shuffle(draws.begin(),draws.end(),rng);
            size_t n=0,compressed=0,depleted=0;
            double direct=0,same=0,local=0,full=0;
            bool witnessed=false;
            for(size_t i=0;i<std::min(cap,draws.size());++i){
                const auto& [b,w]=*draws[i];auto c=apply(b,parse_move(chosen));
                if(!live(c))continue;
                const auto v=observation(c,!actor);
                size_t matched=0,bad=0;
                moves(b,actor,[&](Move m){auto s=apply(b,m);if(live(s)&&observation(s,!actor)==v){++matched;bad+=danger(s);}});
                if(!matched)throw std::runtime_error("missing matching continuation");
                const double q=double(bad)/matched;
                bool sampled=false;auto estimate=shadow(w.path,v,!actor,sampled);
                ++n;compressed+=sampled;depleted+=!estimate;full+=estimate.value_or(q);local+=q;
                same+=v==observation(b,!actor);direct+=danger(c);
                if(!witnessed && n==1){
                    std::vector<const Step*> history;
                    for(auto s=w.path;s;s=s->prior)history.push_back(s.get());
                    std::cout<<"W "<<ply<<' '<<to_fen(b)<<'\t'<<to_fen(c)<<'\t'<<(estimate?*estimate:-1.)<<'\t'<<sampled;
                    for(auto it=history.rbegin();it!=history.rend();++it)
                        std::cout<<'\t'<<((*it)->defender_move.empty()?"-":(*it)->defender_move)<<' '<<(*it)->view;
                    std::cout<<"\t- "<<v<<'\n';witnessed=true;
                }
            }
            std::cout<<"P "<<ply<<' '<<n<<' '<<direct<<' '<<same<<' '<<local<<' '<<full<<' '<<compressed<<' '<<depleted<<'\n';
        }else throw std::runtime_error("bad command");
    }
}
