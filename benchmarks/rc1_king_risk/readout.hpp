// Read only after the solver has finished. Values are in the acting player's units.
#pragma once
namespace obscuro {
inline bool immediately_exposes_king(const State& after, bool mover) {
    U king = after.pieces[5] & after.colors[mover];
    return king && (after.pieces[5] & after.colors[!mover])
        && attacked(after, __builtin_ctzll(king), !mover);
}

inline std::string action_readout(const Search& search, const Pool& belief, const std::string& action) {
    if (!search.actual || belief.states.empty() || belief.overflow_updates)
        throw std::runtime_error("query requires completed exact belief and current search");
    const auto& menu = search.actual->actions;
    size_t index = 0;
    while (index < menu.size() && uci(menu[index]) != action) ++index;
    if (index == menu.size()) throw std::runtime_error("action absent from private move list");

    size_t exposed = 0, roots = 0, exposed_roots = 0;
    for (const auto& board : belief.states)
        exposed += immediately_exposes_king(::apply(board, menu[index]), search.me);
    double total = 0., exposed_mass = 0., safe_mass = 0., safe_value = 0., total_value = 0.;
    for (const auto& group : search.groups) {
        for (size_t i = 0; i < group.roots.size(); ++i) {
            const auto& node = group.roots[i].node;
            if (node->info != search.actual) continue;
            const auto& child = node->children.at(index);
            const double weight = group.reach * group.chance[i];
            const double v = value(child);
            if (!(weight >= 0. && std::isfinite(weight) && v >= -1.00000001 && v <= 1.00000001))
                throw std::runtime_error("invalid tree weight or utility");
            ++roots;
            total += weight;
            total_value += weight * v;
            if (immediately_exposes_king(child->board, search.me)) {
                if (!child->terminal || v != -1.) throw std::runtime_error("king loss without terminal utility");
                ++exposed_roots;
                exposed_mass += weight;
            } else {
                safe_mass += weight;
                safe_value += weight * v;
            }
        }
    }
    if (!roots) throw std::runtime_error("missing current search roots");
    Metrics m;
    m.set("fullWorlds", belief.states.size()); m.set("fullExposed", exposed);
    m.set("roots", roots); m.set("exposedRoots", exposed_roots);
    m.set("totalMass", total); m.set("safeMass", safe_mass);
    if (total > 0.) {
        m.set("nativeValue", total_value / total);
        m.set("searchExposure", exposed_mass / total);
        if (safe_mass > 0.) {
            const double survival = safe_value / safe_mass;
            const double q = double(exposed) / belief.states.size();
            m.set("survivalValue", survival);
            m.set("adjustedValue", (1. - q) * survival - q);
        }
    }
    return m.json();
}
}
