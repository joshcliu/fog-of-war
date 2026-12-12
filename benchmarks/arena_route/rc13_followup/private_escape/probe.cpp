#include "belief.cpp"
#include "runtime.hpp"
#include <set>
#include <map>

using Counts = std::unordered_map<State, int, Hash>;
using Moves = std::set<std::string>;
struct World { State board; State key; };

std::optional<double> ending(const State& s, const State& key, const Counts& history,
                             std::initializer_list<const State*> tail) {
    U king = s.pieces[5] & s.colors[!s.turn];
    if (!king || attacked(s, __builtin_ctzll(king), s.turn)) return s.turn ? 1. : -1.;
    auto known = history.find(key);
    int count = known == history.end() ? 1 : 1 + known->second;
    for (auto other : tail) count += key == *other;
    if (count >= 3) return 0.;
    return obscuro::terminal(s);
}

bool loses(double result, bool us) { return result == (us ? -1. : 1.); }

struct Answers {
    Moves oracle, private_view;
};

Answers grade(const std::vector<World>& worlds, const Counts& counts) {
    bool us = worlds.front().board.turn;
    Answers out;
    for (auto ours : obscuro::actions(worlds.front().board)) {
        std::map<std::string, Moves> policies;
        bool feasible = true, shared = true;
        const std::string choice = uci(ours);
        for (const auto& w : worlds) {
            bool legal = false;
            moves(w.board, us, [&](Move m) { legal |= uci(m) == choice; });
            if (!legal) { feasible=false; break; }
            auto after = ::apply(w.board, ours);
            auto after_key = obscuro::repetition_key(after);
            auto end = ending(after, after_key, counts, {&w.key});
            if (end) {
                if (loses(*end, us)) { feasible=false; break; }
                continue;
            }
            const auto first_view = observation(after, us);
            for (auto enemy : obscuro::actions(after)) {
                auto reply = ::apply(after, enemy);
                auto reply_key = obscuro::repetition_key(reply);
                auto terminal = ending(reply, reply_key, counts, {&w.key,&after_key});
                if (terminal) {
                    if (loses(*terminal,us)) { feasible=false; break; }
                    continue;
                }
                Moves survives;
                moves(reply, us, [&](Move m) {
                    State child = ::apply(reply, m);
                    U king = child.pieces[5] & child.colors[us];
                    // After our response, only an immediately capturable own king
                    // can award the opponent the game under the course rules.
                    if (king && !attacked(child, __builtin_ctzll(king), !us)) survives.insert(uci(m));
                });
                if (survives.empty()) { feasible=false; break; }
                if (shared) {
                    const auto key = first_view + observation(reply, us);
                    auto [it, added] = policies.emplace(key, survives);
                    if (!added) {
                        Moves both;
                        std::set_intersection(it->second.begin(),it->second.end(),survives.begin(),survives.end(),
                                              std::inserter(both,both.end()));
                        it->second.swap(both);
                        if (it->second.empty()) shared=false;
                    }
                }
            }
            if (!feasible) break;
        }
        if (feasible) {
            out.oracle.insert(choice);
            if (shared) out.private_view.insert(choice);
        }
    }
    return out;
}

int main() {
    initialize();
    std::string id, white, black, token;
    while (std::cin >> id) {
        State board = from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        Counts counts;
        while (std::cin >> white >> black >> token) {
            if (white != observation(board,true) || black != observation(board,false))
                throw std::runtime_error("private transcript mismatch " + id);
            ++counts[obscuro::repetition_key(board)];
            if (token=="ANCHOR") break;
            auto actions=obscuro::actions(board);
            if (std::none_of(actions.begin(),actions.end(),[&](Move m){return uci(m)==token;}))
                throw std::runtime_error("invalid move " + id);
            board=::apply(board,parse_move(token));
        }
        std::string move, view;
        if (!(std::cin>>move>>view)) throw std::runtime_error("truncated anchor");
        const bool us=!board.turn;
        std::vector<World> worlds, truth;
        for (auto opponent : obscuro::actions(board)) {
            auto next=::apply(board,opponent);
            if (observation(next,us)!=view) continue;
            auto key=obscuro::repetition_key(next);
            if (ending(next,key,counts,{})) continue;
            worlds.push_back({next,key});
            if (uci(opponent)==move) truth.push_back(worlds.back());
        }
        if (truth.size()!=1) throw std::runtime_error("real continuation missing " + id);
        const auto single=grade(truth,counts), all=grade(worlds,counts);
        std::cout<<id<<' '<<worlds.size();
        for (const auto* set:{&single.oracle,&single.private_view,&all.oracle,&all.private_view}) {
            std::cout<<' ';
            if (set->empty()) std::cout<<'-';
            else for (const auto& m:*set) std::cout<<m<<',';
        }
        std::cout<<'\n';
    }
}
