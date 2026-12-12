// Per-square overapproximation of all enemy layouts reachable in the observed game.
#include "../../native/belief.cpp"
#include <cctype>

namespace symbolic {
enum Kind { Empty, Pawn, Knight, Bishop, Rook, Queen, King };
using Domains = std::array<U, 7>;

struct Sight {
    Domains allowed{};
    U own = 0;
    explicit Sight(const char *view, bool white) {
        for (int s = 0; s < 64; ++s) {
            const char c = view[s];
            if (c == '?') {
                for (U &mask : allowed) mask |= bit(s);
                continue;
            }
            if (c == '-' || bool(std::isupper(c)) == white) {
                allowed[Empty] |= bit(s);
                if (c != '-') own |= bit(s);
            } else {
                const char *p = std::strchr(symbols, std::tolower(c));
                if (!p) throw std::runtime_error("unknown private view character");
                allowed[1 + p - symbols] |= bit(s);
            }
        }
        const int forward = white ? 8 : -8;
        for (int s = 0; s < 64; ++s) {
            if (view[s] != (white ? 'P' : 'p')) continue;
            U diagonals = pawns[white][s];
            while (diagonals) {
                int t = pop(diagonals);
                if (view[t] == '?') for (int k = Pawn; k <= King; ++k) allowed[k] &= ~bit(t);
            }
            int t = s + forward;
            if (t < 0 || t >= 64) continue;
            if (view[t] == '?') allowed[Empty] &= ~bit(t);
            if (s / 8 == (white ? 1 : 6) && view[t] == '-' && view[t + forward] == '?')
                allowed[Empty] &= ~bit(t + forward);
        }
    }
};

U occupied_options(const Domains &d) {
    U occupied = 0;
    for (int k = Pawn; k <= King; ++k) occupied |= d[k];
    return occupied;
}

void assign(Domains &d, U squares, int kind) {
    for (U &m : d) m &= ~squares;
    d[kind] |= squares;
}

// With known enemy count, some marginal contents can be ruled out soundly.
bool reduce(Domains &d, int remaining) {
    for (int iteration = 0; iteration < 3; ++iteration) {
        U possible = occupied_options(d), necessary = ~d[Empty];
        if ((possible | d[Empty]) != ~U(0) || !d[King] ||
            __builtin_popcountll(possible) < remaining || __builtin_popcountll(necessary) > remaining)
            return false;
        U others = d[Empty];
        for (int k = Pawn; k < King; ++k) others |= d[k];
        U fixedKing = ~others;
        if (__builtin_popcountll(fixedKing) > 1) return false;
        if (fixedKing) d[King] &= fixedKing;
        if (__builtin_popcountll(d[King]) == 1) assign(d, d[King], King);
        if (__builtin_popcountll(possible) == remaining) d[Empty] &= ~possible;
        if (__builtin_popcountll(necessary) == remaining)
            for (int k = Pawn; k <= King; ++k) d[k] &= necessary;
    }
    return (occupied_options(d) | d[Empty]) == ~U(0) && d[King];
}

struct History {
    bool white;
    int remaining = 16, ep = -1;
    Domains d{};
    History(bool side) : white(side) {
        initialize();
        const auto board = from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        d[Empty] = ~board.colors[!white];
        for (int k = Pawn; k <= King; ++k) d[k] = board.pieces[k-1] & board.colors[!white];
    }
    void own(const char *before, Move m, const Sight &next) {
        const bool pawn = std::tolower(before[m.from]) == 'p';
        const U dest = bit(m.to);
        if (before[m.to] == '?') throw std::runtime_error("hidden own move destination");
        const bool enPassant = pawn && m.from%8 != m.to%8 && before[m.to] == '-';
        if (enPassant || before[m.to] != '-') --remaining;
        if (enPassant) assign(d, bit(m.to + (white ? -8 : 8)), Empty);
        assign(d, dest, Empty);
        ep = pawn && std::abs(m.from-m.to) == 16 ? (m.from+m.to)/2 : -1;
        for (int k = Empty; k <= King; ++k) d[k] &= next.allowed[k];
        if (!reduce(d, remaining)) throw std::runtime_error("inconsistent own update");
    }
    void opposing(const Sight &prior, const Sight &next) {
        const U lost = prior.own & ~next.own;
        if (__builtin_popcountll(lost)>1 || (next.own & ~prior.own)) throw std::runtime_error("own pieces changed unexpectedly");
        Domains common{}, joined{};
        for (int k = Empty; k <= King; ++k) common[k] = d[k] & next.allowed[k];
        const U unexplained = ~(occupied_options(common) | common[Empty]);
        const U blockers = ~d[Empty] | prior.own;
        auto admit = [&](U emptied, int dest, int role, U emptyPath, U captured, int rookDest = -1) {
            U filling = bit(dest) | (rookDest < 0 ? 0 : bit(rookDest));
            U touched = emptied | filling;
            if (captured != lost || (unexplained & ~touched) || (emptyPath & blockers) ||
                (emptied & ~next.allowed[Empty]) || !(filling & bit(dest) & next.allowed[role]) ||
                (rookDest >= 0 && !(bit(rookDest) & next.allowed[Rook]))) return;
            Domains branch = common;
            // A traversed square which is not filled was empty both before and after the move.
            U path = emptyPath & ~filling;
            if (path & ~next.allowed[Empty]) return;
            assign(branch, emptied | path, Empty);
            assign(branch, bit(dest), role);
            if (rookDest >= 0) assign(branch, bit(rookDest), Rook);
            if (!reduce(branch, remaining)) return;
            for (int k = Empty; k <= King; ++k) joined[k] |= branch[k];
        };
        const bool enemyWhite = !white;
        for (int k=Pawn; k<=King; ++k) {
            U origins = d[k];
            while (origins) {
                int s = pop(origins);
                if (k == Pawn) {
                    int step = enemyWhite ? 8 : -8, t=s+step;
                    if (t<0 || t>=64) continue;
                    auto pawnMove = [&](int square,U path,U cap) {
                        if (square/8==0 || square/8==7) {
                            for (int promo=Knight;promo<=Queen;++promo) admit(bit(s),square,promo,path,cap);
                        } else admit(bit(s),square,Pawn,path,cap);
                    };
                    pawnMove(t,bit(t),0);
                    if (s/8==(enemyWhite?1:6)) pawnMove(s+2*step,bit(t)|bit(s+2*step),0);
                    U captures = pawns[enemyWhite][s] & prior.own;
                    while(captures) { int dest=pop(captures); pawnMove(dest,0,bit(dest)); }
                    if (ep>=0 && (pawns[enemyWhite][s]&bit(ep))) pawnMove(ep,bit(ep),bit(ep-step));
                    continue;
                }
                U targets = k==King?kings[s]:k==Knight?knights[s]:slides(s,blockers,k!=Rook,k!=Bishop);
                while (targets) {
                    const int t=pop(targets);
                    const U cap=bit(t)&prior.own;
                    if (!cap && !(bit(t)&d[Empty])) continue;
                    U path=0;
                    if (k==Bishop || k==Rook || k==Queen) {
                        int dx=(t%8>s%8)-(t%8<s%8),dy=(t/8>s/8)-(t/8<s/8);
                        for(int i=s+8*dy+dx;i!=t;i+=8*dy+dx) path|=bit(i);
                    }
                    admit(bit(s),t,k,path,cap);
                }
                if (k==King && s==(enemyWhite?4:60)) {
                    for (int dir : {-1,1}) {
                        int r=s+(dir==1?3:-4);
                        if (!(d[Rook]&bit(r))) continue;
                        U path=bit(s+dir)|bit(s+2*dir);
                        if (dir<0) path|=bit(s-3);
                        admit(bit(s)|bit(r),s+2*dir,King,path,0,s+dir);
                    }
                }
            }
        }
        if (!reduce(joined, remaining)) throw std::runtime_error("no possible opponent transition");
        d=joined;
        ep=-1;
    }
};

Move parse(const char *uci) {
    auto sq=[](const char *s){return 8*(s[1]-'1')+s[0]-'a';};
    return {sq(uci),sq(uci+2)};
}
} // namespace symbolic

extern "C" {
void *sh_new(int side) { try {return new symbolic::History(side!=0);} catch (...) {return nullptr;} }
void sh_delete(void *ptr) {delete static_cast<symbolic::History*>(ptr);}
int sh_step(void *ptr,const char *before,const char *after,const char *ownMove) {
    try {
        auto &h=*static_cast<symbolic::History*>(ptr);
        symbolic::Sight next(after,h.white);
        if (ownMove) h.own(before,symbolic::parse(ownMove),next);
        else h.opposing(symbolic::Sight(before,h.white),next);
        return 1;
    } catch (...) {return 0;}
}
void sh_masks(const void *ptr,U *out) {
    const auto &d=static_cast<const symbolic::History*>(ptr)->d;
    std::copy(d.begin(),d.end(),out);
}
void sh_view(const char *view,int side,U *out) {
    symbolic::Sight sight(view,side!=0);
    std::copy(sight.allowed.begin(),sight.allowed.end(),out);
}
}

// 0 = certainly safe for this ply, 1 = unresolved, 2 = certainly exposed.
extern "C" int sh_threat(const U *masks, const char *view, int side, const char *uci) {
    using namespace symbolic;
    const bool white = side != 0;
    Move m = parse(uci);
    U ours = 0;
    int king = -1;
    for (int i=0; i<64; ++i) {
        if (std::isalpha(view[i]) && bool(std::isupper(view[i]))==white) ours |= bit(i);
        if (view[i]==(white?'K':'k')) king = i;
    }
    if (king < 0) return -1;
    U removed = bit(m.to);
    if (std::tolower(view[m.from])=='p' && m.from%8!=m.to%8 && view[m.to]=='-')
        removed |= bit(m.to+(white?-8:8));
    ours = (ours & ~bit(m.from)) | bit(m.to);
    if (king==m.from) {
        king=m.to;
        if (std::abs(m.from-m.to)==2) {
            int dir = m.from<m.to ? 1 : -1;
            ours = (ours & ~bit(m.from+(dir==1?3:-4))) | bit(m.from+dir);
        }
    }
    U possibleEnemy=0;
    for(int k=Pawn;k<=King;++k) possibleEnemy|=masks[k];
    const U forcedBlock = ours | (~masks[Empty] & ~removed);
    const U maybeBlock = ours | (possibleEnemy & ~removed);
    bool possible=false;
    for(int certainty=0;certainty<=1;++certainty) {
        const U block=certainty?maybeBlock:forcedBlock;
        const U diagonal=slides(king,block,true,false), straight=slides(king,block,false,true);
        const U attackByKind[]={0,pawns[white][king],knights[king],diagonal,straight,
                                diagonal|straight,kings[king]};
        U canAttack=0, canMiss=masks[Empty]|removed;
        for(int k=Pawn;k<=King;++k) {
            canAttack |= masks[k] & attackByKind[k] & ~removed;
            canMiss |= masks[k] & ~attackByKind[k];
        }
        if (!certainty) possible = canAttack!=0;
        else if (~canMiss) return 2;
    }
    return possible ? 1 : 0;
}
