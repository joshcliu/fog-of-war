#include "belief.cpp"
#include "adaptive.hpp"
#include "escape.hpp"
#include <cassert>
using namespace obscuro;
int main() {
    initialize();
    auto safe_world=from_fen("8/8/8/8/8/8/5qK1/k7 w - - 0 1");
    auto risky_world=from_fen("5r2/8/8/8/8/8/5qK1/k7 w - - 0 1");
    auto rejected=parse_move("g2f2"), safer=parse_move("g2h1");
    assert(!loses_king_on_reply(safe_world,rejected));
    assert(loses_king_on_reply(risky_world,rejected));
    Pool pool(true,32);
    pool.states={safe_world,risky_world};
    Info info({true,0},{rejected,safer});
    info.rm.strategy={1.,0.};
    auto pick=exact_escape(pool,rejected,info,infinity);
    assert(pick.certified && pick.witnessed && uci(pick.move)=="g2h1");
    // A later board vetoes an apparent escape and one risky candidate has no replacement.
    auto horizontal=from_fen("8/8/8/8/8/8/5qK1/kr6 w - - 0 1");
    pool.states.push_back(horizontal);
    assert(!exact_escape(pool,rejected,info,infinity).certified);
    auto expired=exact_escape(pool,rejected,info,now()-1);
    assert(expired.expired && !expired.certified);
    pool.states={safe_world,risky_world};
    pool.overflow_updates=1;
    assert(exact_escape(pool,rejected,info,infinity).examined==0);
    pool.overflow_updates=0;
    assert(!exact_escape(pool,safer,info,infinity).witnessed);
    // Castling rook displacement and en passant removal can expose a line.
    assert(loses_king_on_reply(from_fen("k5r1/8/8/8/8/8/8/4K2R w K - 0 1"),parse_move("e1g1")));
    assert(loses_king_on_reply(from_fen("k7/8/8/r4pPK/8/8/8/8 w - f6 0 1"),parse_move("g5f6")));
    assert(!loses_king_on_reply(from_fen("4k3/4R3/8/8/8/8/8/1rK5 w - - 0 1"),parse_move("e7e8")));
}
