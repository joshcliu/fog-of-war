// The input is a hypothetical search position after our attacking move.
inline double material_attack_credit(const State& board, bool us, double base) {
    constexpr int worth[] = {1,3,3,5,9};
    int margin=0;
    for(int i=0;i<5;i++) {
        margin+=worth[i]*(__builtin_popcountll(board.pieces[i]&board.colors[us])
                        -__builtin_popcountll(board.pieces[i]&board.colors[!us]));
    }
    return base*(1.-.1*std::clamp(margin,-5,5));
}
