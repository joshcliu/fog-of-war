// Included inside ReserveHistory. The first path uses the normal recovery budget.
bool sibling_mode = [] {
    const char* flag = std::getenv("FOGITOS_RESERVE_SIBLINGS");
    return flag && std::string(flag) == "1";
}();
size_t sibling_count = 0;
double sibling_seconds = 0.;

std::vector<State> recover_with_siblings(double deadline) {
    using Visit = DeepFirst::Visit;
    auto boards = cursor.find(anchor, *this, deadline, 1, UINT64_MAX, Visit::keep_path);
    if (boards.empty()) return boards;

    const double start = now();
    const double widen_end = std::min(deadline, start + .15);
    // The path still holds the unexplored children of its successful ancestor.
    // Reserve time and board slots for continuing the ordinary parent traversal.
    const double sibling_end = start + .20 * std::max(0., widen_end - start);
    auto original_rng = cursor.rng;
    auto siblings = cursor.find(anchor, *this, sibling_end, 239, UINT64_MAX, Visit::same_parent);
    cursor.rng = original_rng;
    cursor.path.clear();
    sibling_seconds = now() - start;
    std::unordered_set<State, Hash> seen(boards.begin(), boards.end());
    for (const auto& board : siblings) {
        if (seen.insert(board).second) boards.push_back(board);
    }
    sibling_count = boards.size() - 1;
    auto others = cursor.find(anchor, *this, widen_end, 256 - boards.size());
    for (const auto& board : others) {
        if (seen.insert(board).second) boards.push_back(board);
    }
    return boards;
}
