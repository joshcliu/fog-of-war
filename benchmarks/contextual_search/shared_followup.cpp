// Look through a privately modeled reply. All boards with the same two observed
// views must use one common follow-up. This kernel is single-threaded per call.
#include "reply_views.cpp"
#include <map>
#include <limits>

namespace {
constexpr int prices[] = {1,3,3,5,9,0};

double terminal_points(int result) {
    return result==1 ? 1. : result==2 ? 0. : .5;
}

int capture_value(const State& board, Move m) {
    const int piece=board.kind(m.to);
    if (piece>=0) return prices[piece];
    return board.kind(m.from)==0 && m.to==board.ep && m.from%8!=m.to%8 ? 1 : 0;
}

double tactical_leaf(const State& board, bool hero) {
    const int result=result_for(board,hero);
    if (result) return terminal_points(result);
    int material=0;
    for (int p=0;p<5;++p) {
        const int ours=__builtin_popcountll(board.pieces[p]&board.colors[hero]);
        const int theirs=__builtin_popcountll(board.pieces[p]&board.colors[!hero]);
        material+=prices[p]*(ours-theirs);
    }
    int gain=0;
    moves(board,!hero,[&](Move m){
        const int prize=capture_value(board,m);
        if (prize<=gain) return;
        const auto after=::apply(board,m);
        const int cost=attacked(after,m.to,hero) ? prices[after.kind(m.to)] : 0;
        gain=std::max(gain,prize-cost);
    });
    return 1./(1.+std::exp(-(material-gain)/6.));
}

struct Sum {
    double weight=0., points=0.;
};

struct InfoSet {
    double weight=0.;
    std::map<int,Sum> actions;
};

int key(Move m) {
    return m.from+64*m.to+4096*(1+m.promotion);
}
}

// out: accepted prior mass, exposed mass, terminal win mass, oracle value,
// shared value, shared SD over observation/terminal outcomes, groups, reply edges.
extern "C" int shared_followup(const char* const* fens,const double* weights,int count,
                               const char* view,int is_white,const char* own,
                               const double* logits,const double* head,double* out) {
    try {
        initialize();
        const bool hero=is_white!=0;
        const Move action=parse_move(own);
        std::map<std::string,InfoSet> infos;
        double accepted=0.,exposure=0.,win_mass=0.,terminal_mass=0.;
        double oracle=0.,shared=0.,second=0.;
        int edges=0;
        auto finish=[&](int result,double w) {
            const double points=terminal_points(result);
            terminal_mass+=w; win_mass+=w*(result==1);
            shared+=w*points; oracle+=w*points; second+=w*points*points;
        };
        for (int i=0;i<count;++i) {
            const State root=from_fen(fens[i]);
            if (root.turn!=hero || observation(root,hero)!=view || result_for(root,hero)) continue;
            bool legal=false;
            moves(root,hero,[&](Move m){if (key(m)==key(action)) legal=true;});
            if (!legal) return -2;
            const double w=weights[i];
            accepted+=w;
            const auto after=::apply(root,action);
            const int own_result=result_for(after,hero);
            exposure+=w*(own_result==2 && !survived(after,hero));
            if (own_result) { finish(own_result,w);continue; }
            const auto first=observation(after,hero);
            std::vector<Move> replies;
            moves(after,!hero,[&](Move m){replies.push_back(m);});
            const auto probs=policy(observation(after,!hero),!hero,replies,logits,head);
            for (size_t j=0;j<replies.size();++j) {
                const auto child=::apply(after,replies[j]);
                const double mass=w*probs[j];
                const int result=result_for(child,hero);
                ++edges;
                if (result) {finish(result,mass);continue;}
                auto& info=infos[first+observation(child,hero)];
                info.weight+=mass;
                double highest=0.;
                moves(child,hero,[&](Move m){
                    const double points=tactical_leaf(::apply(child,m),hero);
                    auto& total=info.actions[key(m)];
                    total.weight+=mass;
                    total.points+=mass*points;
                    highest=std::max(highest,points);
                });
                oracle+=mass*highest;
            }
        }
        if (accepted==0.) return 0;
        double verified=terminal_mass;
        for (const auto& entry:infos) {
            const auto& info=entry.second;
            double best=-1.;
            for (const auto& a:info.actions) {
                const auto& v=a.second;
                if (std::abs(v.weight-info.weight)<=1e-10*info.weight)
                    best=std::max(best,v.points/info.weight);
            }
            if (best<0.) return -3;
            verified+=info.weight;
            shared+=info.weight*best;
            second+=info.weight*best*best;
        }
        if (std::abs(verified-accepted)>1e-8 || shared>oracle+1e-8) return -4;
        out[0]=accepted;out[1]=exposure/accepted;out[2]=win_mass/accepted;
        out[3]=oracle/accepted;out[4]=shared/accepted;
        out[5]=std::sqrt(std::max(0.,second/accepted-out[4]*out[4]));
        out[6]=static_cast<double>(infos.size());out[7]=edges;
        return 1;
    } catch(const std::exception&) {return -1;}
}
