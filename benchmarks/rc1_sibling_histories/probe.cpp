// Input is the focal player's archived observations, own moves, and previous policy.
#include "belief.cpp"
#include <iostream>
#include <map>
#include <numeric>
#include <optional>
#include <random>

std::vector<std::string> menu(const State& s) {
    std::vector<std::string> result;
    moves(s,s.turn,[&](Move m){result.push_back(uci(m));});
    std::sort(result.begin(),result.end());
    return result;
}

bool live(const State& s) {
    if(s.halfmove>=8 || !survived(s,!s.turn))return false;
    bool any=false;
    moves(s,s.turn,[&](Move){any=true;});
    return any;
}

std::vector<State> draw_states(const std::vector<State>& states,size_t count,std::mt19937_64& rng) {
    std::vector<size_t> order(states.size());
    std::iota(order.begin(),order.end(),0);
    std::shuffle(order.begin(),order.end(),rng);
    std::vector<State> result;
    for(size_t i=0;i<std::min(order.size(),count);++i)result.push_back(states[order[i]]);
    return result;
}

struct Witness {
    State parent, factual, alternative;
    std::string reply, own;
    double mass;
};
struct EvidenceForTarget {
    bool reached=false, certified=false;
    std::optional<Witness> structural, supported;
};

int main(int argc,char** argv) {
    if(argc!=5)return 2;
    initialize();
    const bool side=std::string(argv[1])=="white";
    std::mt19937_64 rng(std::stoull(argv[2]));
    Pool pool(side,4000000);
    std::vector<State> parents;
    std::map<std::string,double> policy;
    std::string instruction;
    while(std::cin>>instruction){
        std::string v;
        if(instruction=="o"){
            std::cin>>v;
            if(fb_observe(&pool,v.c_str(),0.))throw std::runtime_error(pool.error);
        }else if(instruction=="m"){
            std::cin>>v;
            if(fb_move(&pool,v.c_str()))throw std::runtime_error(pool.error);
        }else if(instruction=="count"){
            size_t n;std::cin>>n;
            if(n!=pool.states.size())throw std::runtime_error("archive belief count mismatch");
        }else if(instruction=="parents"){
            parents=draw_states(pool.states,std::stoul(argv[3]),rng);
        }else if(instruction=="p"){
            double mass;std::cin>>v>>mass;policy.emplace(v,mass);
        }else if(instruction=="measure"){
            std::string chosen,own_after;
            std::cin>>chosen>>own_after;
            const auto sampled=draw_states(pool.states,std::stoul(argv[4]),rng);
            std::map<std::string,EvidenceForTarget> targets;
            for(const auto& s:sampled)targets.emplace(to_fen(s),EvidenceForTarget{});
            size_t paths=0;
            for(const auto& parent:parents){
                const auto real=apply(parent,parse_move(chosen));
                if(observation(real,side)!=own_after)continue;
                const auto opp_view=observation(real,!side);
                const auto legal=menu(real);
                moves(real,!side,[&](Move reply){
                    const auto factual=apply(real,reply);
                    auto matched=targets.find(to_fen(factual));
                    if(matched==targets.end())return;
                    auto& slot=matched->second;
                    slot.reached=true;++paths;
                    if(!live(real)||!live(factual))return;
                    slot.certified=true;
                    const auto last_view=observation(factual,!side);
                    moves(parent,side,[&](Move alt){
                        const auto own=uci(alt);
                        if(own==chosen)return;
                        auto it=policy.find(own);
                        const double mass=it==policy.end()?0.:it->second;
                        if(slot.structural && (mass<.05 || slot.supported))return;
                        const auto mid=apply(parent,alt);
                        if(!live(mid) || observation(mid,!side)!=opp_view || menu(mid)!=legal)return;
                        const auto endpoint=apply(mid,reply);
                        if(!live(endpoint) || observation(endpoint,!side)!=last_view ||
                           (endpoint.pieces==factual.pieces && endpoint.colors==factual.colors))return;
                        Witness witness{parent,factual,endpoint,uci(reply),own,mass};
                        if(!slot.structural)slot.structural=witness;
                        if(mass>=.05 && !slot.supported)slot.supported=witness;
                    });
                });
            }
            int reached=0,certified=0,structural=0,supported=0;
            for(const auto& [fen,t]:targets){
                reached+=t.reached;certified+=t.certified;
                for(bool gate:{false,true}){
                    const auto& witness=gate?t.supported:t.structural;
                    if(!witness)continue;
                    if(gate)++supported;else ++structural;
                    const auto& w=*witness;
                    std::cout<<"W\t"<<gate<<'\t'<<to_fen(w.parent)<<'\t'<<w.own<<'\t'<<w.reply<<'\t'<<fen<<'\t'<<to_fen(w.alternative)<<'\n';
                }
            }
            std::cout<<"T "<<parents.size()<<' '<<targets.size()<<' '<<paths<<' '<<reached<<' '<<certified<<' '<<structural<<' '<<supported<<'\n';
        }else throw std::runtime_error("unknown input");
    }
}
