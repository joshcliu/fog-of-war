#include "belief.cpp"
#include <iostream>

int main() {
    initialize();
    uint64_t checks = 0;
    for (int square = 0; square < 64; ++square) {
        for (bool diagonal : {false, true}) {
            const U rays = walking_slides(square, 0, diagonal, !diagonal);
            U subset = 0;
            do {
                for (U extra : {U(0), ~rays, bit(square)}) {
                    const U occupied = subset | extra;
                    for (int flags = 0; flags < 4; ++flags) {
                        bool d = flags & 1, s = flags & 2;
                        if (walking_slides(square, occupied, d, s) != slides(square, occupied, d, s)) {
                            std::cerr << square << ' ' << occupied << ' ' << flags << '\n';
                            return 1;
                        }
                        ++checks;
                    }
                }
                subset = (subset - rays) & rays;
            } while (subset);
        }
    }
    std::cout << checks << " exact ray comparisons\n";
}
