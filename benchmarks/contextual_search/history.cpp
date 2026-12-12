// Private two-ply Bayesian update. Model parameters are immutable caller-owned buffers.
#include "../../native/belief.cpp"
#include <cmath>
#include <cctype>

namespace {
constexpr const char* alphabet = "PNBRQKpnbrqk?-#";

std::vector<double> policy(const std::string& view, bool white, const std::vector<Move>& menu,
                           const double* logits, const double* head) {
    if (view.size() != 64 || menu.empty()) throw std::runtime_error("invalid private menu");
    std::array<int,64> squares{};
    int flip = white ? 0 : 56;
    for (int i=0; i<64; ++i) {
        char c=view[i ^ flip];
        if (!white && std::isalpha(static_cast<unsigned char>(c)))
            c=std::islower(static_cast<unsigned char>(c)) ? std::toupper(c) : std::tolower(c);
        const char* t=std::strchr(alphabet,c);
        if (!t || t-alphabet>=14) throw std::runtime_error("invalid private square");
        squares[i]=int(t-alphabet);
    }
    std::vector<double> logmass;
    logmass.reserve(menu.size());
    for (const auto m : menu) {
        const int from=m.from ^ flip, to=m.to ^ flip, mover=squares[from];
        if (mover>=6) throw std::runtime_error("mover absent in private view");
        double v=logits[from+64*to];
        for (int anchor=0; anchor<2; ++anchor) {
            const int center=anchor==0 ? from : to;
            for (int j=0; j<9; ++j) {
                const int x=center%8+j%3-1,y=center/8+j/3-1;
                const int token=(x<0 || y<0 || x>=8 || y>=8) ? 14 : squares[8*y+x];
                v+=head[((2*mover+anchor)*9+j)*15+token];
            }
        }
        logmass.push_back(v);
    }
    const double top=*std::max_element(logmass.begin(), logmass.end());
    double total=0;
    for (auto& v : logmass) { v=std::exp(v-top); total+=v; }
    for (auto& v : logmass) v=.95*v/total+.05/menu.size();
    return logmass;
}

bool live(const State& s) {
    if (!survived(s,!s.turn) || s.halfmove>=100) return false;
    bool has_move=false;
    moves(s,s.turn,[&](Move){has_move=true;});
    return has_move;
}
}

struct ContextChild { char fen[256]; char reply[6]; double modeled, uniform; };

extern "C" int context_menu(const char* view,int white,const uint32_t* keys,int n,
                            const double* logits,const double* head,double* out) {
    try {
        if (n<=0 || n>512) return -1;
        std::vector<Move> menu;
        for (int i=0;i<n;++i) menu.push_back({int(keys[i]&63),int((keys[i]>>6)&63),-1});
        const auto mass=policy(view, white!=0, menu, logits,head);
        std::copy(mass.begin(),mass.end(),out);
        return n;
    } catch(const std::exception&) {return -1;}
}

extern "C" int context_children(const char* fen,const char* from_view,const char* played,
                                 const char* intermediate,const char* current,
                                 const double* logits,const double* head,ContextChild* out,int capacity) {
    try {
        initialize();
        const auto origin=from_fen(fen); const bool side=origin.turn;
        if (observation(origin,side)!=from_view) return -2;
        if (!live(origin)) return 0;
        const auto own=parse_move(played);
        bool legal=false;
        moves(origin,side,[&](Move m){if (m.from==own.from && m.to==own.to && m.promotion==own.promotion) legal=true;});
        if (!legal) return 0;
        const auto after=::apply(origin,own);
        if (!live(after) || observation(after,side)!=intermediate) return 0;
        std::vector<Move> replies;
        moves(after,!side,[&](Move m){replies.push_back(m);});
        const auto mass=policy(observation(after,!side),!side,replies,logits,head);
        const Evidence endpoint(current,side);
        int n=0;
        for (size_t i=0;i<replies.size();++i) {
            const auto child=::apply(after,replies[i]);
            if (!endpoint.matches(child) || !live(child)) continue;
            if (n>=capacity) throw std::runtime_error("child buffer full");
            copy_string(to_fen(child),out[n].fen,sizeof out[n].fen);
            copy_string(uci(replies[i]),out[n].reply,sizeof out[n].reply);
            out[n].modeled=mass[i];out[n].uniform=1./replies.size();++n;
        }
        return n;
    } catch(const std::exception&) {return -1;}
}

