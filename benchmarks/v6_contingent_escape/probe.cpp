// Evaluate a defender's two-turn plan on private hypotheses supplied by the caller.
#include "belief.cpp"
#include "runtime.hpp"
#include <iterator>

using ActionSet = std::set<std::string>;
using StateMenus = std::map<size_t, ActionSet>;

bool exposes_king(const State& after) {
    const U king = after.pieces[5] & after.colors[!after.turn];
    return !king || attacked(after, __builtin_ctzll(king), after.turn);
}

struct Constraint {
    std::map<std::string, unsigned> votes;
    StateMenus menus;
    ActionSet legal;
};

void survey(const std::vector<State>& worlds, const std::string& action) {
    const auto first = parse_move(action);
    std::vector<bool> immediate(worlds.size()), forced(worlds.size()), failed(worlds.size());
    std::map<std::string, Constraint> observations;
    size_t branches = 0;
    for (size_t i = 0; i < worlds.size(); ++i) {
        const auto& world = worlds[i];
        const auto menu = obscuro::actions(world);
        if (std::none_of(menu.begin(), menu.end(), [&](Move m) { return uci(m) == action; }))
            throw std::runtime_error("Intervention is outside the private legal menu.");
        const auto child = apply(world, first);
        if (exposes_king(child)) {
            immediate[i] = forced[i] = failed[i] = true;
            continue;
        }
        const bool our_side = world.turn;
        const auto seen = observation(child, our_side);
        moves(child, child.turn, [&](Move reply) {
            const auto next = apply(child, reply);
            if (exposes_king(next)) return;
            ++branches;
            const auto key = seen + observation(next, our_side);
            ActionSet safe, legal;
            moves(next, our_side, [&](Move response) {
                legal.insert(uci(response));
                if (!exposes_king(apply(next, response))) safe.insert(uci(response));
            });
            if (safe.empty()) forced[i] = true;
            if (legal.empty()) return;
            auto& group = observations[key];
            if (group.menus.empty()) group.legal = legal;
            if (group.legal != legal) throw std::runtime_error("Legal menus differ in one private history.");
            auto& menus = group.menus;
            auto found = menus.find(i);
            if (found == menus.end()) {
                menus.emplace(i, std::move(safe));
            } else {
                ActionSet common;
                std::set_intersection(safe.begin(), safe.end(), found->second.begin(), found->second.end(),
                                      std::inserter(common, common.end()));
                found->second = std::move(common);
            }
        });
    }
    failed = forced;
    size_t empty_intersections = 0;
    for (auto& entry : observations) {
        auto& group = entry.second;
        for (const auto& [world, safe] : group.menus) {
            if (forced[world]) continue;
            if (safe.empty()) ++empty_intersections;
            for (const auto& move : safe) ++group.votes[move];
        }
        std::string choice = *group.legal.begin();
        unsigned best = 0;
        for (const auto& [move, votes] : group.votes) {
            if (votes > best) { best = votes; choice = move; }
        }
        for (const auto& [world, safe] : group.menus) {
            if (!safe.count(choice)) failed[world] = true;
        }
    }
    auto count = [](const auto& xs) { return std::count(xs.begin(), xs.end(), true); };
    std::cout << action << ' ' << worlds.size() << ' ' << count(immediate) << ' '
              << count(forced) << ' ' << count(failed) << ' ' << observations.size() << ' '
              << empty_intersections << ' ' << branches << '\n';
}

int main(int argc, char** argv) {
    initialize();
    std::vector<State> worlds;
    std::string fen;
    while (std::getline(std::cin, fen)) if (!fen.empty()) worlds.push_back(from_fen(fen));
    if (worlds.empty() || argc < 2) return 2;
    for (int i = 1; i < argc; ++i) survey(worlds, argv[i]);
}
