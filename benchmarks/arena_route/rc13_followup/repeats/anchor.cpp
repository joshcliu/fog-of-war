#include "belief.cpp"
#include <iostream>
#include <optional>

// Only the anchor and the acting player's in-window information enter the probe.
static State key(State s) {
    bool ep=false;
    if (s.ep>=0) {
        moves(s,s.turn,[&](Move m) {
            if (m.to==s.ep && s.kind(m.from)==0 && m.from%8!=m.to%8 &&
                !(s.occupied()&bit(m.to))) ep=true;
        });
    }
    if (!ep) s.ep=-1;
    s.halfmove=0;
    s.fullmove=1;
    s.promoted=0;
    return s;
}

static bool at_king(const State& s) {
    U target=s.pieces[5]&s.colors[!s.turn];
    return !target || attacked(s,__builtin_ctzll(target),s.turn);
}

using Layer=std::array<std::unordered_map<State,double,Hash>,2>;

static void run_case(const std::string& id,const State& anchor,const std::array<std::string,8>& views,
                     const std::array<std::string,4>& own_moves) {
    const bool us=!anchor.turn;
    if (observation(anchor,us)!=views[0]) throw std::runtime_error("Anchor/private view mismatch: "+id);
    const State original=key(anchor);
    Layer layer;
    layer[0][anchor]=1.;
    size_t work=0,peak=1;
    double total=0., hit=0.;
    for (size_t step=1;step<=8;++step) {
        const bool ours=step%2==0;
        const bool final=step==8;
        Layer next;
        std::optional<Evidence> evidence;
        if (!final) evidence.emplace(views[step],us);
        for (int prior=0;prior<2;++prior) {
            for (const auto& [s,weight]:layer[prior]) {
                std::vector<Move> menu;
                moves(s,s.turn,[&](Move m){menu.push_back(m);});
                if (menu.empty() || at_king(s) || s.halfmove>=100) continue;
                for (auto m:menu) {
                    if (ours && uci(m)!=own_moves[step/2-1]) continue;
                    if (++work>2000000) {
                        std::cout<<id<<" work_limit "<<work<<' '<<peak<<" 0\n";
                        return;
                    }
                    auto child=::apply(s,m);
                    if (evidence && !evidence->matches(child)) continue;
                    const double w=ours?weight:weight/menu.size();
                    if (final) {
                        total+=w;
                        if (prior && !at_king(child) && key(child)==original) hit+=w;
                    } else {
                        const bool mid=step==4 ? key(child)==original : prior;
                        next[mid][child]+=w;
                        if (next[0].size()+next[1].size()>250000) {
                            std::cout<<id<<" state_limit "<<work<<" 250001 0\n";
                            return;
                        }
                    }
                }
            }
        }
        peak=std::max(peak,next[0].size()+next[1].size());
        layer=std::move(next);
    }
    if (!(total>0)) {std::cout<<id<<" empty "<<work<<' '<<peak<<" 0\n";return;}
    std::cout<<id<<" scored "<<work<<' '<<peak<<' '<<hit/total<<'\n';
}

int main() {
    initialize();
    std::string id,fen;
    std::cout.precision(16);
    while (std::getline(std::cin,id)) {
        std::getline(std::cin,fen);
        std::array<std::string,8> views;
        std::array<std::string,4> own;
        for (auto& v:views) if (!std::getline(std::cin,v) || v.size()!=64) return 2;
        for (auto& a:own) if (!std::getline(std::cin,a)) return 2;
        run_case(id,from_fen(fen),views,own);
    }
}
