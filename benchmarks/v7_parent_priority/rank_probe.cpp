// The runner includes the frozen native engine and the first study's private-view helpers.
int main(int argc, char** argv) {
    if (argc != 4) return 2;
    const bool us = std::string(argv[1]) == "white";
    initialize();
    Pool origin(us, 4000000);
    origin.overflow_sample = origin.spare_limit = 262144;
    origin.overflow_seed = std::stoull(argv[2]);
    std::vector<std::string> history;
    std::string line;
    while (std::getline(std::cin, line) && line != "TARGET") {
        checkUpdate(origin, line);
        if (line.rfind("move ", 0) != 0) history.push_back(line);
    }
    std::string current;
    std::cin >> current;
    if (!origin.started || origin.pending || origin.overflow_updates)
        throw std::runtime_error("unexpected parent pool");
    Context context(current, us, history);
    const size_t quartets = origin.states.size() / 4;
    const size_t sample = std::min(size_t(256), quartets);
    if (!sample) throw std::runtime_error("no full quartet");
    std::mt19937_64 random(std::stoull(argv[3]));
    std::vector<size_t> selected;
    for (size_t j = 0; j < sample; ++j) {
        size_t lo = j * quartets / sample, hi = (j + 1) * quartets / sample;
        selected.push_back(4 * std::uniform_int_distribution<size_t>(lo, hi - 1)(random));
    }
    std::string action, ownView, nextView;
    std::cin >> action >> ownView >> nextView;
    Move own = parse_move(action);
    CompiledView afterOwn(ownView.c_str(), us), next(nextView.c_str(), us);
    for (size_t first : selected) {
        for (size_t j = 0; j < 4; ++j) {
            const auto& board = origin.states[first + j];
            for (auto feature : context.features(board)) std::cout << feature << ' ';
            std::cout << int(useful(board, context, own, afterOwn, next)) << '\n';
        }
    }
}
