#pragma once

namespace obscuro {
// The opponent received exactly the same private history on these roots.
// Allow uncertainty across our different histories while retaining the native
// conditional distribution of worlds within each of those histories.
struct HistoryChange {
    double variation = 0.;
    double hidden_before = 0.;
    double hidden_after = 0.;
    size_t classes = 0;
};

inline HistoryChange hidden_history_chance(Vec& chance, const std::vector<Hist>& histories,
                                          Hist actual, bool apply_change) {
    HistoryChange result;
    if (histories.size() != chance.size() || chance.empty())
        throw std::runtime_error("invalid group chance dimensions");
    if (histories.size() < 2) return result;
    struct Class { size_t count = 0; double mass = 0.; };
    std::unordered_map<Hist, Class> classes;
    for (size_t i = 0; i < chance.size(); ++i) {
        auto& group = classes[histories[i]];
        ++group.count;
        group.mass += chance[i];
    }
    result.classes = classes.size();
    if (classes.size() < 2) return result;
    if (!classes.count(actual)) throw std::runtime_error("no actual history in opponent group");
    for (size_t i = 0; i < chance.size(); ++i) {
        const Class& group = classes.at(histories[i]);
        double within = group.mass > 0. ? chance[i] / group.mass : 1. / group.count;
        double revised = .875 * chance[i] + .125 * within / classes.size();
        result.variation += .5 * std::abs(revised - chance[i]);
        if (histories[i] != actual) {
            result.hidden_before += chance[i];
            result.hidden_after += revised;
        }
        if (apply_change) chance[i] = revised;
    }
    return result;
}
}
