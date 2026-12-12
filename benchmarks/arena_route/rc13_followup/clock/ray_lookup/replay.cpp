#include "belief.cpp"
#include <iomanip>
#include <iostream>

// Fingerprinting runs outside the timed region and includes iteration order,
// which also affects a later seeded choice of search roots.
U fingerprint(const std::vector<State>& states, const std::vector<float>* weights) {
    U result = 14695981039346656037ULL;
    for (size_t i = 0; i < states.size(); ++i) {
        result = (result ^ Hash{}(states[i])) * 1099511628211ULL;
        if (weights && !weights->empty()) {
            uint32_t bits;
            std::memcpy(&bits, &weights->at(i), sizeof(bits));
            result = (result ^ bits) * 1099511628211ULL;
        }
    }
    return result;
}

int main(int argc, char** argv) {
    if (argc != 4) return 2;
    initialize();
    policy::Table table;
    policy::Book book;
    if (!table.load(argv[1]) || !book.load(argv[2])) return 3;
    Pool pool(std::string(argv[3]) == "white", 4000000);
    pool.table = &table;
    pool.book = &book;
    pool.keep = 100000;
    pool.overflow_sample = pool.spare_limit = 262144;
    pool.threads = 1;
    pool.repair = true;
    std::string line;
    size_t event = 0;
    while (std::getline(std::cin, line)) {
        if (line.size() < 3 || (line[0] != 'A' && line[0] != 'O')) return 4;
        const bool observe = line[0] == 'O';
        const char* payload = line.c_str() + 2;
        const auto start = Clock::now();
        const int error = observe ? fb_observe(&pool, payload, 0.) : fb_move(&pool, payload);
        const double seconds = std::chrono::duration<double>(Clock::now() - start).count();
        if (error) {std::cerr << pool.error << '\n'; return 5;}
        if (!pool.weights.empty() && pool.weights.size() != pool.states.size()) return 6;
        std::cout << ++event << ' ' << line[0] << ' ' << pool.states.size() << ' '
                  << fingerprint(pool.states, &pool.weights) << ' ' << pool.weights.size() << ' '
                  << fingerprint(pool.spare_boards, nullptr) << ' ' << pool.spare_boards.size() << ' '
                  << pool.generated << ' ' << pool.repairs << ' ' << pool.trims << ' '
                  << pool.weighted_failures << ' ' << std::setprecision(10) << seconds << '\n';
    }
    return event == 0;
}
