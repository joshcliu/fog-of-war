// The build exposes the existing exhaustive rules traversal from census.cpp.
#include "opening_census.hpp"
#include <sstream>
#include <cstdio>

std::string full_token(const Census& census, uint32_t token) {
    if (!(token & 0x80000000u)) return census.views.at(token);
    return uci({int(token & 63), int((token >> 6) & 63), int((token >> 12) & 7) - 1});
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    int depth = std::stoi(argv[1]);
    if (depth < 0 || depth > 5) return 2;
    initialize();
    Census census(depth);
    Pool initial(true, 4000000);
    census.visit(initial.states.at(0), 0, 0);
    std::sort(census.members.begin(), census.members.end());
    census.members.erase(std::unique(census.members.begin(), census.members.end()), census.members.end());
    gzFile out = gzopen(argv[2], "wb3");
    if (!out) throw std::runtime_error("cannot open census output");
    for (size_t i = 0; i < census.members.size();) {
        uint32_t leaf = census.members[i] >> 32;
        std::vector<std::string> events;
        for (uint32_t at=leaf; at; ) {
            auto edge = census.edges.at(at-1);
            events.push_back(full_token(census, uint32_t(edge)));
            at = edge >> 32;
        }
        std::ostringstream line;
        for (auto it=events.rbegin(); it!=events.rend(); ++it) line << *it << ' ';
        line << '\t';
        size_t end = i + 1;
        while (end < census.members.size() && census.members[end] >> 32 == leaf) ++end;
        const auto& representative = census.boards.at(uint32_t(census.members[i]));
        std::vector<Move> actions;
        moves(representative, census.actor, [&](Move m) {actions.push_back(m);});
        if (actions.empty()) throw std::runtime_error("empty live menu");
        for (auto action : actions) {
            // Legal menus are private-observation determined in this rule set.
            // A single surviving world suffices to rule out a *certain* immediate loss.
            bool always_loses = true;
            for (size_t j=i; j<end && always_loses; ++j) {
                const auto& world = census.boards.at(uint32_t(census.members[j]));
                const State child = apply(world, action);
                always_loses = !survived(child, census.actor);
            }
            line << uci(action) << (always_loses ? '!' : '.') << ' ';
        }
        line << '\t' << (end-i) << '\n';
        const std::string data = line.str();
        if (gzwrite(out, data.data(), data.size()) != int(data.size())) throw std::runtime_error("write failed");
        i = end;
    }
    if (gzclose(out)!=Z_OK) throw std::runtime_error("gzip close failed");
}
