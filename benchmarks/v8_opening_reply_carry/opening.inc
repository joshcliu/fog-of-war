// Counts are collected on the old tree before constructing or expanding a new root.
size_t own_turn = 0;
bool study_clock = false, branch_policy = false, opening_active = false;
double window_end = 0., fresh_root_seconds = .002;
size_t seen_paths = 0, deep_paths = 0;
std::set<std::string> seen_replies, deep_replies;

void observe_old_edge(const NodePtr& parent, size_t i, int target, Hist history) {
    const auto& child = parent->children[i];
    if (child->terminal || ply(child->board) != target || child->histories[me] != history)
        return;
    const auto reply = uci(parent->info->actions[i]);
    ++seen_paths;
    seen_replies.insert(reply);
    if (!child->children.empty()) {
        ++deep_paths;
        deep_replies.insert(reply);
    }
}

static std::string reply_list(const std::set<std::string>& replies) {
    std::string result;
    for (const auto& reply : replies) {
        if (!result.empty()) result += ' ';
        result += reply;
    }
    return result;
}

size_t opening_refill(const Pool& belief, const std::unordered_set<State,Hash>& represented,
                      size_t ordinary) const {
    if (!opening_active || !branch_policy) return ordinary;
    // Leave at least three quarters of remaining time for replies and solving.
    const double left = std::max(0., window_end - now());
    const size_t affordable = std::min(512., .25 * left / fresh_root_seconds);
    if (belief.states.size() <= 512) {
        size_t missing = 0;
        for (const auto& b : belief.states) missing += !represented.count(b);
        return std::max(ordinary, std::min(affordable, missing));
    }
    // A view reached by a leaf alone has no already evaluated next decision.
    return deep_paths == 0 ? std::max(ordinary, affordable) : ordinary;
}
