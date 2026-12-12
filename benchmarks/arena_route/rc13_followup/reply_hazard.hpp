#pragma once
struct ReplyHazard {
    int group = -1;  // -1 ineligible, 0 quiet king, 1 existing hidden attack
    int legal = 0, bad = 0;
    double model = 0;
    bool recorded_bad = false;
};

inline bool known_attack(const State& s, int square, bool attacker, U seen) {
    State known=s;
    // Restrict the attacker sources while retaining real occupancy as ray blockers.
    for (U& pieces : known.pieces) pieces &= ~(s.colors[attacker] & ~seen);
    return attacked(known,square,attacker);
}

// Score the probabilities on the defender's visible board. Evaluate the
// consequences of those same actions on one compatible hypothetical world.
inline ReplyHazard reply_hazard(const State& world, const policy::Table& table, const Move* recorded = nullptr) {
    const bool defender = world.turn;
    const U king = world.pieces[5] & world.colors[defender];
    if (!king || !(world.pieces[5] & world.colors[!defender])) return {};
    const U visible_before = visible(world, defender);
    State view = world;
    for (U& pieces : view.pieces) pieces &= visible_before;
    view.colors[!defender] &= visible_before;
    view.promoted &= visible_before;
    view.rights &= view.colors[defender];
    const int king_sq = __builtin_ctzll(king);
    if (known_attack(world, king_sq, !defender, visible_before)) return {};
    ReplyHazard out;
    out.group = attacked(world, king_sq, !defender) ? 1 : 0;
    std::vector<Move> choices;
    std::vector<bool> bad;
    const policy::KingWatch watch(world, defender);
    moves(world, defender, [&](Move move) {
        // A king capture wins immediately, even if a second piece covers it.
        bool captures_king = world.pieces[5] & world.colors[!defender] & bit(move.to);
        bool loses = !captures_king && policy::king_falls(world, watch, move, defender);
        if (loses) {
            State child=::apply(world,move);
            U actual_king=child.pieces[5]&child.colors[defender];
            if (actual_king && known_attack(child,__builtin_ctzll(actual_king),!defender,visible_before))
                loses=false;
        }
        choices.push_back(move); bad.push_back(loses);
        out.bad+=loses;
        if (recorded && move.from==recorded->from && move.to==recorded->to &&
            move.promotion==recorded->promotion) out.recorded_bad=loses;
    });
    out.legal=int(choices.size());
    if (!out.legal || !out.bad) {out.group=-1; return out;}
    policy::Context context(view,-1);
    std::vector<double> scores;
    for (Move move : choices) {
        int features[policy::SLOTS];
        policy::features(view,context,move,features);
        scores.push_back(table.score(features));
    }
    double top=*std::max_element(scores.begin(),scores.end()), total=0., fail=0.;
    for (size_t i=0;i<scores.size();++i) {
        double w=std::exp(scores[i]-top);
        total+=w;
        if (bad[i]) fail+=w;
    }
    out.model=.9*fail/total + .1*double(out.bad)/out.legal;
    return out;
}
