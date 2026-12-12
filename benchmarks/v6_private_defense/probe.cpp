#include "belief.cpp"
#include <array>
#include <iomanip>
#include <iostream>
#include <map>

// Loss of attainable king safety when the next action must be shared within a private view.
struct Group {
    std::vector<int> menu;
    std::vector<double> safe_mass;
    double mass = 0, oracle = 0;
};

struct Event {
    std::string views;
    std::vector<std::pair<int, bool>> actions;
    bool winning = false, threatening = false;
};

struct Risk {
    double loss = 0, conflict = 0;
};

int code(Move m) {
    return ((m.from * 64 + m.to) * 8) + m.promotion + 1;
}

std::array<Risk, 2> evaluate(const Pool& pool, Move move) {
    std::array<std::map<std::string, Group>, 2> groups;
    std::array<Risk, 2> out;
    const bool side = pool.side;
    const double root_mass = 1.0 / pool.states.size();
    for (const auto& board : pool.states) {
        auto after = apply(board, move);
        if (!(after.pieces[5] & after.colors[!side])) continue;
        if (!survived(after, side)) {
            for (auto& risk : out) risk.loss += root_mass;
            continue;
        }
        auto sight = observation(after, side);
        std::vector<Event> replies;
        int attacks = 0, surviving = 0;
        moves(after, !side, [&](Move reply) {
            auto child = apply(after, reply);
            Event e;
            e.winning = !survived(child, !side);
            if (!e.winning) {
                ++surviving;
                e.threatening = !survived(child, side);
                attacks += e.threatening;
                e.views = sight + observation(child, side);
                moves(child, side, [&](Move defense) {
                    auto end = apply(child, defense);
                    e.actions.emplace_back(code(defense), survived(end, side));
                });
                std::sort(e.actions.begin(), e.actions.end());
            }
            replies.push_back(std::move(e));
        });
        for (const auto& e : replies) {
            if (e.winning) continue;
            for (int k = 0; k < 2; ++k) {
                if (k == 1 && attacks && !e.threatening) continue;
                const auto count = k == 0 ? replies.size() : size_t(attacks ? attacks : surviving);
                const auto mass = root_mass / count;
                auto& group = groups[k][e.views];
                if (!group.mass) {
                    for (auto a : e.actions) group.menu.push_back(a.first);
                    group.safe_mass.resize(e.actions.size());
                }
                if (group.menu.size() != e.actions.size()) throw std::logic_error("menu size");
                bool any_safe = false;
                for (size_t i = 0; i < e.actions.size(); ++i) {
                    if (group.menu[i] != e.actions[i].first) throw std::logic_error("private menu");
                    if (e.actions[i].second) {
                        any_safe = true;
                        group.safe_mass[i] += mass;
                    }
                }
                group.mass += mass;
                if (any_safe) group.oracle += mass;
            }
        }
    }
    for (size_t k = 0; k < 2; ++k) {
        for (const auto& entry : groups[k]) {
            const auto& g = entry.second;
            const auto best = g.safe_mass.empty() ? 0.0 : *std::max_element(g.safe_mass.begin(), g.safe_mass.end());
            out[k].loss += g.mass - best;
            out[k].conflict += g.oracle - best;
        }
    }
    return out;
}

void write_fens(const Pool& pool) {
    std::vector<std::string> fens;
    for (const auto& s : pool.states) fens.push_back(to_fen(s));
    std::sort(fens.begin(), fens.end());
    for (const auto& fen : fens) std::cout << '\t' << fen;
}

int main() {
    initialize();
    std::cout << std::setprecision(14);
    int id, plies, white;
    while (std::cin >> id >> white >> plies) {
        Pool pool(white, 4096);
        bool overflow = false;
        for (int i = 0; i < plies; ++i) {
            std::string view, action;
            if (!(std::cin >> view >> action) || view.size() != 64) return 2;
            if (action != "-" && (i%2 != int(!white))) return 2;
            if (!overflow && fb_observe(&pool, view.c_str(), 0.)) {
                if (pool.error != "capacity") throw std::runtime_error(pool.error);
                overflow = true;
            }
            if (action == "-") continue;
            if (i >= 2 && i/2 < 5) {
                std::cout << id << '\t' << i << '\t' << action << '\t';
                if (overflow || pool.states.size() > 16) {
                    std::cout << (overflow ? "overflow" : "large") << '\n';
                } else {
                    const auto m = parse_move(action);
                    const auto risk = evaluate(pool, m);
                    bool flag = risk[0].conflict + 1e-10 >= .01 && risk[1].conflict + 1e-10 >= .05;
                    std::cout << (flag ? "flag" : "scored") << '\t' << pool.states.size();
                    for (const auto& estimate : risk) std::cout << '\t' << estimate.loss << '\t' << estimate.conflict;
                    std::string choices;
                    if (flag) {
                        moves(pool.states.front(), white, [&](Move other) {
                            const auto value = evaluate(pool, other);
                            if (value[0].loss < 1e-9 && value[1].loss < 1e-9) {
                                if (!choices.empty()) choices += ',';
                                choices += uci(other);
                            }
                        });
                    }
                    std::cout << '\t' << (choices.empty() ? "-" : choices);
                    write_fens(pool);
                    std::cout << '\n';
                }
            }
            if (!overflow && fb_move(&pool, action.c_str())) throw std::runtime_error(pool.error);
        }
    }
}

