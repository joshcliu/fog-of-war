// A bounded adversarial material search using the rules in the frozen checkpoint.
#include "belief.cpp"
#include "runtime.hpp"
#include <set>
using namespace obscuro;

namespace {
constexpr int values[] = {1, 3, 3, 5, 9, 0};
int gain(const State& s, Move a) {
    int victim = s.kind(a.to);
    int v = victim < 0 ? 0 : values[victim];
    if (s.kind(a.from) == 0 && victim < 0 && a.to == s.ep && a.from%8 != a.to%8) ++v;
    if (a.promotion >= 0) v += values[a.promotion] - 1;
    return v;
}
bool wins(double white, bool actor) { return actor ? white > 0 : white < 0; }

// Can the opponent refute the material floor on its very next move?
bool secured(const State& s, Move a, int prior) {
    int balance = prior + gain(s,a);
    State after = ::apply(s,a);
    if (auto v = terminal(after)) return wins(*v,s.turn);
    bool good = true;
    moves(after,after.turn,[&](Move defense) {
        if (!good) return;
        auto end = terminal(::apply(after,defense));
        good = end ? wins(*end,s.turn) : balance-gain(after,defense) >= 3;
    });
    return good;
}

using Replies = std::map<std::string,std::set<std::string>>;
// If requested, preserve observation-equivalent choices even within a single board.
bool setup(const State& s, Move a, Replies* mapping) {
    if (s.halfmove > 5 || gain(s,a) || a.promotion >= 0) return false;
    State after = ::apply(s,a);
    if (terminal(after)) return false;
    bool good = true;
    std::string own_view = mapping ? observation(after,s.turn) : "";
    moves(after,after.turn,[&](Move defense) {
        if (!good) return;
        State next = ::apply(after,defense);
        if (auto v = terminal(next)) {good = wins(*v,s.turn); return;}
        int paid = gain(after,defense);
        std::set<std::string> compatible;
        bool found = false;
        moves(next,s.turn,[&](Move take) {
            if ((found && !mapping) || gain(next,take) == 0) return;
            if (!secured(next,take,-paid)) return;
            found = true;
            if (mapping) compatible.insert(uci(take));
        });
        if (!found) {good=false;return;}
        if (!mapping) return;
        std::string view = own_view + observation(next,s.turn);
        auto [it,fresh] = mapping->emplace(view,compatible);
        if (!fresh) {
            std::set<std::string> common;
            std::set_intersection(it->second.begin(),it->second.end(),compatible.begin(),compatible.end(),std::inserter(common,common.end()));
            it->second.swap(common);
            good = !it->second.empty();
        }
    });
    return good;
}
bool ready(const State& s) {
    bool found = false;
    moves(s,s.turn,[&](Move a) {
        if (found) return;
        if (gain(s,a)) found=secured(s,a,0);
        else if (auto end=terminal(::apply(s,a))) found=wins(*end,s.turn);
    });
    return found;
}

void census(const State& s) {
    if (s.halfmove>5 || terminal(s)) throw std::runtime_error("ineligible census board");
    bool immediate=ready(s);
    std::ostringstream actions;
    if (!immediate) moves(s,s.turn,[&](Move a){if(setup(s,a,nullptr)) actions<<" "<<uci(a);});
    std::cout<<(immediate?"immediate":"searched")<<actions.str()<<"\n";
}
void private_plan(const Pool& pool, RNG& rng) {
    auto draw=sample_indices(pool.states.size(),std::min<size_t>(48,pool.states.size()),rng);
    std::vector<const State*> states;
    int immediate=0;
    for (size_t i:draw) {
        auto& s=pool.states[i];states.push_back(&s);
        immediate+=s.halfmove<=5 && ready(s);
    }
    size_t best=0;std::string choice="-";
    std::map<std::string,std::string> policy;
    for (Move a:actions(*states.front())) {
        if (gain(*states.front(),a) || immediate*2>=int(states.size())) continue;
        std::vector<Replies> worlds;
        std::map<std::string,std::map<std::string,int>> votes;
        for (auto s:states) {
            Replies req;
            if (!setup(*s,a,&req)) continue;
            for (auto& [view,menu]:req) for(auto& move:menu) ++votes[view][move];
            worlds.push_back(std::move(req));
        }
        if(worlds.size()<=best) continue;
        std::map<std::string,std::string> selected;
        for(auto& [view,scores]:votes) {
            int high=0;
            for(auto& [move,count]:scores) if(count>high) {high=count;selected[view]=move;}
        }
        size_t pass=0;
        for(auto& req:worlds) {
            bool valid=std::all_of(req.begin(),req.end(),[&](auto& v){return v.second.count(selected.at(v.first))!=0;});
            pass+=valid;
        }
        if(pass>best) {best=pass;choice=uci(a);policy=std::move(selected);}
    }
    if (best*2<states.size()) {choice="-";policy.clear();}
    std::cout<<pool.states.size()<<" "<<states.size()<<" "<<immediate<<" "<<best<<" "<<choice<<"\n";
    for(auto& [view,move]:policy) std::cout<<view<<" "<<move<<"\n";
}
} // namespace

int main(int argc,char** argv) {
    initialize();
    if(argc==2 && std::string(argv[1])=="census") {
        std::string fen;while(std::getline(std::cin,fen)) census(from_fen(fen));
    } else if(argc==4 && std::string(argv[1])=="private") {
        Pool pool(std::string(argv[2])=="white",131072);RNG rng(std::stoull(argv[3]));
        std::string op,data;
        while(std::cin>>op>>data) {
            int rc=op=="view"?fb_observe(&pool,data.c_str(),3):op=="move"?fb_move(&pool,data.c_str()):-2;
            if(rc) {std::cerr<<pool.error<<"\n";return rc==-2?3:2;}
        }
        private_plan(pool,rng);
    } else return 1;
}
