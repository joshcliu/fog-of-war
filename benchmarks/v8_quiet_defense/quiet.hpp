// Diagnostic called after the native decision, on the exact current Black belief.
namespace quiet_defense {
using namespace obscuro;
using black_defense::Trial;
using black_defense::continuation;
using black_defense::successors;

U white_attackers(const State& board, int king) {
    U occupied = board.occupied();
    return board.colors[true] & ((pawns[false][king] & board.pieces[0])
        | (knights[king] & board.pieces[1]) | (kings[king] & board.pieces[5])
        | (slides(king,occupied,true,false) & (board.pieces[2] | board.pieces[4]))
        | (slides(king,occupied,false,true) & (board.pieces[3] | board.pieces[4])));
}

bool quiet(const State& before, Move move, const State& after) {
    if (move.promotion >= 0 || (before.colors[true] & bit(move.to))) return false;
    if (before.kind(move.from) == 0 && move.from % 8 != move.to % 8) return false;
    U king = after.colors[true] & after.pieces[5];
    return king && !attacked(after,__builtin_ctzll(king),false);
}

Metrics probe(const Pool& pool, const std::string& native, uint64_t seed,
              const std::string& engine, double seconds) {
    Metrics out;
    const auto& boards = pool.states;
    out.set("panel",boards.size());
    out.text("status","outside complete belief range");
    if (pool.overflow_updates || boards.size()<2 || boards.size()>1024) return out;
    const auto& first = boards.front();
    if (first.turn) throw std::logic_error("Black to move required");
    const std::string view = observation(first,false);
    const auto menu = actions(first);
    auto selected = std::find_if(menu.begin(),menu.end(),[&](Move m){ return uci(m)==native; });
    if (selected==menu.end()) throw std::logic_error("native move outside menu");
    double deadline = now()+seconds;
    try {
        RNG rng(seed);
        std::array<std::vector<size_t>,2> strata;
        std::array<unsigned,384> support{};
        for (size_t i : sample_indices(boards.size(),boards.size(),rng)) {
            check_time(deadline);
            State after = ::apply(boards[i],*selected);
            U king = after.colors[false] & after.pieces[5];
            if (!king) throw std::logic_error("missing Black king");
            U attackers = white_attackers(after,__builtin_ctzll(king));
            strata[attackers!=0].push_back(i);
            while (attackers) {
                int sq = pop(attackers);
                if (view[sq]=='?') ++support[64*after.kind(sq)+sq];
            }
        }
        size_t key = std::max_element(support.begin(),support.end())-support.begin();
        out.set("risk",strata[1].size());
        out.set("commonBoards",support[key]);
        out.set("commonSquare",key%64);
        out.set("commonPiece",key/64);
        out.text("status","no recurrent mixed threat");
        if (strata[0].empty() || support[key]<2 || 10*support[key]<boards.size()) return out;

        Metrics risks;
        std::vector<size_t> covers;
        for (size_t j=0;j<menu.size();++j) {
            unsigned count=0;
            bool is_quiet=true;
            for (const auto& board : boards) {
                check_time(deadline);
                State after=::apply(board,menu[j]);
                count+=black_defense::loses_king(after);
                is_quiet=is_quiet && quiet(board,menu[j],after);
            }
            risks.set(uci(menu[j]),count);
            if (!count && is_quiet) covers.push_back(j);
        }
        out.fields["riskByMove"]=risks.json();
        out.set("quietCovers",covers.size());
        out.text("status","no universal quiet defense");
        if (covers.empty()) return out;
        std::vector<Trial> trials;
        for (size_t danger=0;danger<2;++danger) {
            size_t count=std::min<size_t>(strata[danger].size(),danger?4:8);
            double mass=double(strata[danger].size())/(count*boards.size());
            for (size_t k=0;k<count;++k) trials.push_back({boards[strata[danger][k]],bool(danger),mass});
        }
        Evaluator eval(engine);
        Vec rank(menu.size());
        for (const auto& t : trials) if (!t.danger) {
            Vec scores=eval.children(t.board,menu,successors(t.board,menu),deadline);
            for (size_t j : covers) rank[j]-=t.weight*scores[j];
        }
        std::stable_sort(covers.begin(),covers.end(),[&](size_t a,size_t b){return rank[a]>rank[b];});
        covers.resize(std::min<size_t>(3,covers.size()));
        auto baseline=continuation(*selected,trials,eval,deadline);
        out.set("nativeValue",baseline.first);
        Metrics tested;
        std::string best;
        double value=-std::numeric_limits<double>::infinity();
        for (size_t j : covers) {
            auto candidate=continuation(menu[j],trials,eval,deadline);
            tested.set(uci(menu[j]),candidate.first);
            if (candidate.first>value) { value=candidate.first; best=uci(menu[j]); }
        }
        check_time(deadline);
        out.fields["tested"]=tested.json();
        out.set("shallowDelta",value-baseline.first);
        out.text("alternative",best);
        out.text("status",value<baseline.first?"switch":"shallow evaluation favors or ties defense");
    } catch (const Deadline&) {
        out.text("status","incomplete");
    }
    return out;
}
}
