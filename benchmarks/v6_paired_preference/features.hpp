#pragma once
#include <array>
#include <map>
#include <optional>

namespace preference {
using namespace obscuro;
using Features = std::array<double,17>;
using Description = std::array<double,7>;
using WeightedBoards = std::map<std::string,double>;
constexpr int piece_points[] = {1,3,3,5,9,0};

inline int capture_points(const State& board,Move move) {
    const int piece = board.kind(move.to);
    if (piece>=0) return piece_points[piece];
    return board.kind(move.from)==0 && move.to==board.ep && move.from%8!=move.to%8;
}

inline int distance(int a,int b) {
    return std::max(std::abs(a%8-b%8),std::abs(a/8-b/8));
}

inline std::optional<Description> describe(const State& board,Move action,U before_view) {
    const bool side=board.turn;
    const State after=apply(board,action);
    U ours=after.pieces[5]&after.colors[side], theirs=after.pieces[5]&after.colors[!side];
    if (!ours || !theirs) return {};
    const int king=pop(ours), enemy=pop(theirs);
    int pressure=0, mobility=0, hanging=0;
    U near_enemy=kings[enemy], near_own=kings[king]&~after.colors[side];
    while(near_enemy) pressure+=attacked(after,pop(near_enemy),side);
    while(near_own) mobility+=!attacked(after,pop(near_own),!side);
    moves(after,!side,[&](Move reply){ hanging=std::max(hanging,capture_points(after,reply)); });
    const int extra=action.promotion<0?0:piece_points[action.promotion]-1;
    return Description{double(attacked(after,king,!side)),double(capture_points(board,action)+extra),
                       double(pressure),double(__builtin_popcountll(visible(after,side)&~before_view)),
                       double(hanging),double(mobility),double(distance(action.from,enemy)-distance(action.to,enemy))};
}

inline std::optional<Features> encode(const WeightedBoards& roots,Move native,Move alternate,
                                       double utility_gap,int game_ply,double deadline) {
    std::vector<std::pair<const std::string*,double>> ordered;
    long double total=0;
    for (const auto& [fen,weight]:roots) {
        if (!std::isfinite(weight) || weight<0) return {};
        if (weight>0) { ordered.emplace_back(&fen,weight); total+=weight; }
    }
    if (ordered.empty()) return {};
    double squared_mass=0;
    for (auto& entry:ordered) {
        entry.second/=double(total);
        squared_mass+=entry.second*entry.second;
    }
    std::vector<std::pair<const std::string*,double>> selected;
    if (ordered.size()<=12) selected=ordered;
    else {
        size_t j=0;
        double cumulative=ordered[0].second;
        for(int i=0;i<12;i++) {
            const double quantile=(i+.5)/12.;
            while(cumulative<quantile && j+1<ordered.size()) cumulative+=ordered[++j].second;
            if (!selected.empty() && selected.back().first==ordered[j].first) selected.back().second+=1./12.;
            else selected.emplace_back(ordered[j].first,1./12.);
        }
    }
    Features x{};
    for (const auto& [fen,mass]:selected) {
        if (now()>=deadline) return {};
        const State board=from_fen(*fen);
        bool has_native=false,has_alternate=false;
        auto same=[](Move a,Move b){return a.from==b.from && a.to==b.to && a.promotion==b.promotion;};
        moves(board,board.turn,[&](Move m){has_native|=same(m,native);has_alternate|=same(m,alternate);});
        if (!has_native || !has_alternate || ply(board)!=game_ply) return {};
        const U view=visible(board,board.turn);
        auto a=describe(board,native,view),b=describe(board,alternate,view);
        if (!a || !b) return {};
        for (int i=0;i<7;i++) {
            const double delta=(*b)[i]-(*a)[i];
            x[i]+=mass*delta;
            x[i+7]+=mass*delta*delta;
        }
    }
    for(int i=0;i<7;i++) x[i+7]=std::sqrt(std::max(0.,x[i+7]-x[i]*x[i]));
    x[14]=utility_gap; x[15]=game_ply; x[16]=std::log1p(1./squared_mass);
    return x;
}
} // namespace preference
