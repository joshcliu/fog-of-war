// Opt-in separation of exact Fog of War outcomes from heuristic leaf values.
// Include this in the experimental search snapshot; the incumbent is unchanged.
#pragma once

namespace obscuro {

inline constexpr double nonterminal_leaf_scale = 0.5;

// Input is the raw White-perspective evaluator result, including a Stockfish
// mate score when native Fog of War rules have not established a terminal.
// Keep evaluator caches raw. Apply once when assigning a new leaf, not during
// CFR backup, regret updates, or final-policy selection.
inline double search_leaf_value(double raw_white, bool me, bool enabled = false) noexcept {
    const double heuristic = enabled ? nonterminal_leaf_scale * raw_white : raw_white;
    return heuristic * (me ? 1 : -1);
}

// Native leaf construction has already assigned exact terminals (including
// history-dependent repetition draws). Preserve that value without even
// inspecting the evaluator result. Reassignments use raw input, never the
// previous child value, so retries do not accidentally compound the scale.
template<class Leaf>
inline void assign_search_leaf_value(Leaf& child, double raw_white, bool me,
                                    bool enabled = false) noexcept {
    if (!child.terminal) child.value = search_leaf_value(raw_white, me, enabled);
}

} // namespace obscuro
