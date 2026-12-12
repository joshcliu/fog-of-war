// Use the generated fog-legal moves both to build the mask and to evaluate the policy.
// Token indices are ordered by the private policy's trained alphabet.
std::vector<Reply> responses(const State& board, const std::vector<Move>& choices,
                             const double* logits, const double* head) {
    const bool side = board.turn;
    const int flip = side ? 0 : 56;
    U known = board.colors[side];
    for (const Move move : choices) {
        known |= bit(move.to);
        if ((board.pieces[0] & bit(move.from)) && move.to == board.ep &&
            !(board.occupied() & bit(move.to)) && move.from % 8 != move.to % 8)
            known |= bit(move.to + (side ? -8 : 8));
    }
    // Precompute the padded 3x3 address of each feature, including the edge token.
    static const auto neighbors = [] {
        std::array<std::array<int,9>,64> ids{};
        for (int square=0; square<64; ++square)
            for (int j=0; j<9; ++j) {
                const int x=square%8+j%3-1, y=square/8+j/3-1;
                ids[square][j]=(x<0 || x>=8 || y<0 || y>=8) ? 64 : 8*y+x;
            }
        return ids;
    }();
    std::array<int,65> tokens;
    tokens.fill(12); tokens[64]=14;
    for (U empty=known & ~board.occupied(); empty;) tokens[pop(empty)^flip]=13;
    for (int kind=0; kind<6; ++kind) {
        for (U own=board.pieces[kind]&board.colors[side]; own;) tokens[pop(own)^flip]=kind;
        for (U opp=board.pieces[kind]&board.colors[!side]&known; opp;) tokens[pop(opp)^flip]=6+kind;
    }
    std::vector<Reply> out;
    out.reserve(choices.size());
    std::vector<double> masses;
    masses.reserve(choices.size());
    double top=-std::numeric_limits<double>::infinity();
    for (const Move move : choices) {
        int from=move.from^flip, to=move.to^flip;
        const double* feature=head+tokens[from]*2*9*15;
        double v=logits[from+64*to];
        for (int center : {from,to})
            for (int pos : neighbors[center]) { v+=feature[tokens[pos]]; feature+=15; }
        masses.push_back(v);
        top=std::max(top,v);
    }
    double sum=0.;
    for (double& value : masses) { value=std::exp(value-top); sum+=value; }
    double surviving=0.;
    for (size_t i=0; i<choices.size(); ++i) {
        const Move move=choices[i];
        State child=::apply(board,move);
        masses[i]=.95*masses[i]/sum+.05/choices.size();
        const double w=known_exposed(child,side,known|bit(move.from)|bit(move.to)) ? 0. : masses[i];
        out.push_back({child,w});
        surviving+=w;
    }
    for (size_t i=0; i<out.size(); ++i) out[i].mass=surviving>0. ? out[i].mass/surviving : masses[i];
    return out;
}
