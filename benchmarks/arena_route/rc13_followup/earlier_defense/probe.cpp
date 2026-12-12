#include "belief.cpp"
#include "runtime.hpp"
#include <map>

struct ObservationBucket {
    std::vector<std::string> actions;
    std::vector<double> safe_weight;
    double oracle_weight = 0.;
};

struct Audit {
    double immediate = 0., oracle_loss = 0., private_loss = 0.;
};

std::vector<std::string> menu(const State& board) {
    std::vector<std::string> result;
    moves(board, board.turn, [&](Move action) { result.push_back(uci(action)); });
    std::sort(result.begin(), result.end());
    return result;
}

bool loses(double terminal, bool us) { return terminal == (us ? -1. : 1.); }

Audit evaluate(const std::vector<State>& roots, Move action) {
    std::map<std::string, ObservationBucket> buckets;
    Audit result;
    const bool us = roots.front().turn;
    double mass = 1. / roots.size();
    for (const State& root : roots) {
        const State child = ::apply(root, action);
        if (auto t = obscuro::terminal(child)) {
            if (loses(*t, us)) result.immediate += mass;
            continue;
        }
        const std::string first_view = observation(child, us);
        auto replies = obscuro::actions(child);
        const double weight = mass / replies.size();
        for (Move reply : replies) {
            const State next = ::apply(child, reply);
            if (auto t = obscuro::terminal(next)) {
                if (loses(*t, us)) result.oracle_loss += weight;
                continue;
            }
            auto& bucket = buckets[first_view + observation(next, us)];
            const auto choices = obscuro::actions(next);
            if (bucket.actions.empty()) {
                for (auto m : choices) bucket.actions.push_back(uci(m));
                bucket.safe_weight.resize(choices.size());
            }
            if (choices.size() != bucket.actions.size()) throw std::runtime_error("action counts disagree");
            bool can_save = false;
            for (size_t j = 0; j < choices.size(); ++j) {
                if (uci(choices[j]) != bucket.actions[j]) throw std::runtime_error("private action menus disagree");
                const State after = ::apply(next, choices[j]);
                const U king = after.pieces[5] & after.colors[us];
                if (king && !attacked(after, __builtin_ctzll(king), !us)) {
                    bucket.safe_weight[j] += weight;
                    can_save = true;
                }
            }
            if (can_save) bucket.oracle_weight += weight;
            else result.oracle_loss += weight;
        }
    }
    result.oracle_loss += result.immediate;
    result.private_loss = result.oracle_loss;
    for (const auto& entry : buckets) {
        const auto& b = entry.second;
        result.private_loss += b.oracle_weight - *std::max_element(b.safe_weight.begin(), b.safe_weight.end());
    }
    if (result.private_loss < result.oracle_loss - 1e-8 || result.private_loss > 1.+1e-8)
        throw std::runtime_error("inconsistent safety mass");
    return result;
}

int main() {
    initialize();
    std::string id;
    bool us;
    int count;
    while (std::cin >> id >> us >> count) {
        Pool pool(us, 8192);
        pool.overflow_sample = 1024;
        pool.overflow_seed = 732679;
        bool complete = true;
        for (int p = 0; p < count; ++p) {
            std::string view, own;
            if (!(std::cin >> view >> own) || view.size() != 64) throw std::runtime_error("malformed transcript");
            if (!complete) continue;
            if (fb_observe(&pool, view.c_str(), 0.) != 0) {
                if (pool.error != "empty") throw std::runtime_error(pool.error);
                complete = false;
            }
            if (complete && own != "-" && fb_move(&pool,own.c_str()) != 0) throw std::runtime_error(pool.error);
        }
        obscuro::Metrics data;
        data.text("id",id);
        data.set("overflows",pool.overflow_updates);
        data.flag("served",complete);
        if (complete) {
            auto& roots = pool.states;
            data.set("pool",roots.size());
            auto less = [](const State& a, const State& b) {
                const auto ha = Hash{}(a), hb = Hash{}(b);
                return ha == hb ? to_fen(a) < to_fen(b) : ha < hb;
            };
            const auto n = std::min<size_t>(32, roots.size());
            std::partial_sort(roots.begin(), roots.begin()+n, roots.end(), less);
            roots.resize(n);
            auto actions = menu(roots.front());
            for (const auto& r : roots) if (menu(r)!=actions) throw std::runtime_error("inconsistent root menu");
            std::string fens;
            for (const auto& r : roots) {
                if (!fens.empty()) fens += ",";
                fens += obscuro::quote(to_fen(r));
            }
            data.fields["roots"] = "["+fens+"]";
            std::string scores;
            for (const auto& name : actions) {
                auto values = evaluate(roots,parse_move(name));
                if (!scores.empty()) scores += ",";
                scores += obscuro::quote(name)+":"+obscuro::array_json({values.immediate,values.oracle_loss,values.private_loss});
            }
            data.fields["scores"] = "{"+scores+"}";
        }
        std::cout << data.json() << std::endl;
    }
}
