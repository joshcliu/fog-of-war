// Reconstruct the recorded private endpoint. Keep the owning pool resident until release.
#include "belief.cpp"
#include "anchor.hpp"
#include <iostream>

int main(int argc, char** argv) {
    try {
        if (argc != 6) throw std::runtime_error("side, seed, turn, expected count and path required");
        initialize();
        const bool white = std::string(argv[1]) == "white";
        Pool pool(white, 4000000);
        pool.overflow_sample = pool.spare_limit = 262144;
        pool.overflow_seed = std::stoull(argv[2]);
        std::vector<std::string> events;
        std::string event;
        while (std::getline(std::cin, event) && event != "END") {
            const bool move = event.rfind("a:", 0) == 0;
            if (!move && event.rfind("o:", 0) != 0) throw std::runtime_error("bad private event");
            const char* value = event.c_str() + 2;
            if (move ? fb_move(&pool, value) : fb_observe(&pool, value, 0.))
                throw std::runtime_error(pool.error);
            events.push_back(event);
        }
        if (event != "END" || pool.states.size() != std::stoull(argv[4]))
            throw std::runtime_error("incomplete or mismatched initial pool");
        std::cout << "READY" << std::endl;
        std::string budget;
        if (!std::getline(std::cin, budget)) throw std::runtime_error("missing budget");
        std::cout << checkpoint::publish(argv[5], std::stoull(budget), std::stoull(argv[3]), pool, events)
                  << std::endl;
        std::getline(std::cin, event);
    } catch (const std::exception& e) {
        std::cerr << e.what() << std::endl;
        return 1;
    }
}
