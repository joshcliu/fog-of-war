#include "belief.cpp"
#include <iostream>

int main(int argc, char** argv) {
    if (argc != 4 || (std::string(argv[3]) != "white" && std::string(argv[3]) != "black")) return 2;
    initialize();
    policy::Table policy;
    policy::Book book;
    if (!policy.load(argv[1]) || !book.load(argv[2])) return 3;
    Pool pool(std::string(argv[3]) == "white", 4000000);
    pool.table = &policy;
    pool.book = &book;
    pool.keep = 100000;
    pool.overflow_sample = pool.spare_limit = 262144;
    pool.repair = true;
    pool.threads = 1;
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.size() < 3 || line[1] != ' ') return 4;
        int error;
        if (line[0] == 'O' && line.size() == 66)
            error = fb_observe(&pool, line.c_str() + 2, 0.);
        else if (line[0] == 'A' && (line.size() == 6 || line.size() == 7))
            error = fb_move(&pool, line.c_str() + 2);
        else return 4;
        if (error) { std::cerr << pool.error << '\n'; return 5; }
    }
    if (pool.states.empty() || (!pool.weights.empty() && pool.weights.size() != pool.states.size())) return 6;
    std::cout << pool.states.size() << ' ' << pool.weights.size() << ' ' << pool.repairs << '\n';
    for (bool weighted : {false, true}) {
        std::vector<double> cumulative;
        double total = 0.;
        for (size_t i = 0; i < pool.states.size(); ++i) {
            double weight = weighted && !pool.weights.empty() ? pool.weights[i] : 1.;
            if (!std::isfinite(weight) || weight < 0.) return 7;
            cumulative.push_back(total += weight);
        }
        if (!(total > 0.)) return 7;
        for (int i = 0; i < 32; ++i) {
            double point = total * (i + .5) / 32.;
            auto it = std::upper_bound(cumulative.begin(), cumulative.end(), point);
            if (it == cumulative.end()) return 7;
            std::cout << weighted << ' ' << to_fen(pool.states[it - cumulative.begin()]) << '\n';
        }
    }
}
