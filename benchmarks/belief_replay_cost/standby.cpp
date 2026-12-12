// Diagnostic of the existing private-view move chooser on archived failures.
#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    initialize();
    obscuro::Fallback fallback(std::string(argv[1]) == "white", std::stoull(argv[2]));
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.rfind("move ", 0) == 0) fallback.record(parse_move(line.substr(5)));
        else fallback.observe(line);
    }
    std::cout << uci(fallback.choose()) << std::endl;
}
