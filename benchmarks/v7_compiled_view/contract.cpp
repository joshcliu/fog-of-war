#include <iostream>

static size_t comparisons = 0;
static size_t supported = 0;

static void compareView(const State& s, bool observer, const std::string& view) {
    const Evidence original(view, observer);
    const CompiledView compiled(view.c_str(), observer);
    const bool matches = original.matches(s);
    ++comparisons;
    supported += matches;
    if (compiled.matches(s) != matches) throw std::runtime_error("visible squares differ: " + to_fen(s));
    for (bool mover : {false, true}) {
        for (bool check : {false, true}) {
            const bool expected = s.halfmove < 100 && matches && (!check || survived(s, mover));
            if (expected != compiled.accepts(s, check, mover)) throw std::runtime_error("survival differs");
        }
    }
}

static void checkState(const State& state, bool observer, const std::string& view) {
    if (view != observation(state, observer)) throw std::runtime_error("archive and native view disagree");
    compareView(state, observer, view);
    for (int sq = 0; sq < 64; ++sq) {
        auto changed = view;
        changed[sq] = changed[sq] == '?' ? '-' : '?';
        compareView(state, observer, changed);
    }
    moves(state, state.turn, [&](Move move) {
        const State child = apply(state, move);
        compareView(child, observer, view);
        compareView(child, observer, observation(child, observer));
    });
}

static int runContract() {
    initialize();
    for (const char* fen : {
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
        "r3k2r/8/8/8/8/8/8/R3K2R b - - 0 1",
        "r3kb1r/7p/8/8/8/8/P7/RN2K2R w KQkq - 0 1",
        "4k3/8/8/2PpP3/8/8/8/4K3 w - d6 0 4",
        "4k3/8/8/8/2pPp3/8/8/4K3 b - d3 0 4",
        "4k3/2P4p/7N/8/7r/8/1p6/4K3 w - - 0 4",
        "4k3/8/8/8/3q~4/8/R7/4K3 w - - 99 8",
        "4k3/8/8/3p4/8/8/8/8 b - - 100 7",
        "8/8/8/3P4/8/8/8/3K4 w - - 0 7"
    }) {
        const State state = from_fen(fen);
        for (bool observer : {false, true}) checkState(state, observer, observation(state, observer));
    }
    State state;
    std::string move, whiteView, blackView;
    while (std::cin >> move >> whiteView >> blackView) {
        if (move == "start") state = Pool(true, 1).states.at(0);
        else state = apply(state, parse_move(move));
        checkState(state, true, whiteView);
        checkState(state, false, blackView);
    }
    std::cout << comparisons << ' ' << supported << '\n';
    return 0;
}
