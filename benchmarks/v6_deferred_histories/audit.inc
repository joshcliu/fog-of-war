// Optional verification pass outside measured runs. Read pending edges without interning them.
std::string history_tree_receipt() const {
    using Word = uint64_t;
    auto mix = [](Word hash, Word value) {
        for (int i = 0; i < 8; ++i) {
            hash = (hash ^ (value & 255)) * 1099511628211ULL;
            value >>= 8;
        }
        return hash;
    };
    auto event = [&](Word h, const std::string& text) {
        h = mix(h, text.size());
        for (unsigned char c : text) h = (h ^ c) * 1099511628211ULL;
        return h;
    };
    std::vector<Word> paths(recall.next, 0);
    std::vector<const std::string*> events(recall.next, nullptr);
    std::vector<Hist> parents(recall.next, 0);
    paths[0] = 14695981039346656037ULL;
    for (const auto& [edge, id] : recall.links) {
        parents.at(id) = edge.first;
        events.at(id) = &edge.second;
    }
    for (Hist id = 1; id < recall.next; ++id) {
        if (!events[id]) continue;
        if (!paths.at(parents[id])) throw std::runtime_error("Missing exact history parent");
        paths[id] = event(paths[parents[id]], *events[id]);
    }
    Word h = paths[0];
    auto number = [&](double value) {
        Word bits;
        std::memcpy(&bits, &value, sizeof(bits));
        h = mix(h, bits);
    };
    std::function<void(const NodePtr&)> visit = [&](const NodePtr& n) {
        h = event(h, to_fen(n->board));
        std::array<Word,2> ids{paths.at(n->histories[0]), paths.at(n->histories[1])};
        if (!ids[0] || !ids[1]) throw std::runtime_error("Pruned live history");
        if (n->deferred_move.from >= 0) {
            auto mover = !n->board.turn;
            ids[mover] = event(ids[mover], "a:" + uci(n->deferred_move));
            for (bool side : {false,true}) ids[side] = event(ids[side], "o:" + observation(n->board,side));
        }
        for (Word id : ids) h = mix(h,id);
        number(n->value);
        h = mix(h,n->terminal);
        h = mix(h,n->children.size());
        if (!n->children.empty()) {
            for (auto action : n->info->actions) h = event(h,uci(action));
            for (double prob : n->info->rm.strategy) number(prob);
        }
        for (auto& child : n->children) visit(child);
    };
    for (const auto& group : groups) {
        number(group.reach);
        number(group.alt);
        for (auto prob : group.chance) number(prob);
        for (const auto& root : group.roots) visit(root.node);
    }
    return std::to_string(h);
}
