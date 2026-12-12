// Inverse planning from one private turn to the next. The opponent's policy
// sees only that opponent's hypothetical view and the corresponding legal menu.
#include "history.cpp"

namespace {
U piece_pressure(int piece, int square, bool white, U blockers) {
    switch (piece) {
        case 0: return pawns[white][square];
        case 1: return knights[square];
        case 5: return kings[square];
        default: return slides(square, blockers, piece != 3, piece != 2);
    }
}

std::vector<double> hunting(const std::string& view, bool white,
                            const std::vector<Move>& menu, const std::vector<double>& base) {
    U occupied = 0, unknown = 0, home = 0, likely = 0;
    const int rank = white ? 7 : 0;
    for (int sq = 0; sq < 64; ++sq) {
        if (view[sq] == '?') unknown |= bit(sq);
        else if (view[sq] != '-') occupied |= bit(sq);
        if (sq/8 == rank) {
            home |= bit(sq);
            if (sq%8 == 2 || sq%8 == 4 || sq%8 == 6) likely |= bit(sq);
        }
    }
    auto mass = [&](U squares) {
        return __builtin_popcountll(squares) + __builtin_popcountll(squares & home)
             + 6 * __builtin_popcountll(squares & likely);
    };
    const auto king = view.find(white ? 'k' : 'K');
    const U targets = king == std::string::npos ? unknown : bit(static_cast<int>(king));
    const int total = mass(targets);
    if (!total) return base;
    std::vector<double> result;
    double norm = 0;
    for (size_t i = 0; i < menu.size(); ++i) {
        Move m = menu[i];
        const int mover = std::strchr(symbols, std::tolower(view[m.from])) - symbols;
        U blockers = (occupied & ~bit(m.from)) | bit(m.to);
        if (mover == 5 && std::abs(m.to-m.from)==2) {
            blockers &= ~bit(m.to>m.from ? m.from+3 : m.from-4);
            blockers |= bit((m.from+m.to)/2);
        }
        if (mover==0 && m.from%8!=m.to%8 && view[m.to]=='-')
            blockers &= ~bit(m.to+(white?-8:8));
        const U covered = piece_pressure(m.promotion >= 0 ? m.promotion : mover, m.to, white, blockers);
        const double tilt = std::exp(3. * std::sqrt(double(mass(targets & covered))/total));
        result.push_back(base[i]*tilt);
        norm += result.back();
    }
    for (size_t i=0; i<menu.size(); ++i) result[i]=.95*result[i]/norm+.05*base[i];
    return result;
}
}

// Per type: total probability of this observed transition followed by the
// joint masses for observation AND immediate exposure on each proposed action.
extern "C" int king_hunt_parent(const char* fen, const char* previous, const char* own,
                                const char* intermediate, const char* current,
                                const double* logits, const double* head,
                                const char** actions, int count, double* totals) {
    try {
        if (count<0 || count>4) return -1;
        initialize();
        auto origin=from_fen(fen);
        const bool us=origin.turn;
        if (observation(origin,us)!=previous || !live(origin)) return 0;
        auto played=parse_move(own);
        bool legal=false;
        moves(origin,us,[&](Move m){ legal |= uci(m)==own; });
        if (!legal) return 0;
        auto after=::apply(origin,played);
        if (observation(after,us)!=intermediate || !live(after)) return 0;
        std::vector<Move> replies, proposals;
        moves(after,!us,[&](Move m){replies.push_back(m);});
        for (int i=0; i<count; ++i) proposals.push_back(parse_move(actions[i]));
        const auto view=observation(after,!us);
        const auto base=policy(view,!us,replies,logits,head);
        const auto hunt=hunting(view,!us,replies,base);
        const Evidence endpoint(current,us);
        int paths=0;
        for (size_t i=0; i<replies.size(); ++i) {
            auto child=::apply(after,replies[i]);
            if (!endpoint.matches(child) || !live(child)) continue;
            std::array<bool,4> possible{}, risk{};
            moves(child,us,[&](Move m){
                for (int j=0; j<count; ++j) {
                    const auto want=proposals[j];
                    if (m.from==want.from && m.to==want.to && m.promotion==want.promotion)
                        possible[j]=true;
                }
            });
            for (int j=0; j<count; ++j) {
                // Castling/en-passant rights can distinguish identical board views.
                // Keep a question-specific denominator for legal worlds.
                if (!possible[j]) continue;
                const auto next=::apply(child,proposals[j]);
                risk[j]=(next.pieces[5]&next.colors[!us]) && !survived(next,us);
            }
            ++paths;
            const double weights[3]={1./replies.size(),base[i],hunt[i]};
            for (int t=0; t<3; ++t) {
                double* sum=totals+t*(1+2*count);
                sum[0]+=weights[t];
                for (int j=0; j<count; ++j) {
                    if (possible[j]) sum[1+j]+=weights[t];
                    if (risk[j]) sum[1+count+j]+=weights[t];
                }
            }
        }
        return paths;
    } catch (const std::exception&) { return -1; }
}
