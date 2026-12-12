#pragma once
#include "packed_page.hpp"
using namespace opening_memory;

struct Coverage {
    size_t paths = 0, expanded_roots = 0, expanded_subtree = 0;
};

static size_t index_node(const NodePtr& node, std::map<Hist, Coverage>& index) {
    size_t expanded = !node->children.empty();
    for (const auto& child : node->children)
        expanded += index_node(child, index);
    if (node->board.turn) {
        auto& stats = index[node->histories[true]];
        ++stats.paths;
        stats.expanded_roots += !node->children.empty();
        stats.expanded_subtree += expanded;
    }
    return expanded;
}

static void answer_queries(const Recall& recall, const std::vector<Root>& roots) {
    std::map<Hist, Coverage> index;
    for (const auto& root : roots)
        index_node(root.node, index);
    std::string line;
    while (std::getline(std::cin, line)) {
        std::istringstream input(line);
        Hist current = 0;
        bool known = true;
        std::string event;
        while (input >> event) {
            auto edge = recall.links.find({current, event});
            if (edge == recall.links.end()) { known = false; break; }
            current = edge->second;
        }
        Coverage hit;
        if (known && index.count(current)) hit = index.at(current);
        std::cout << hit.paths << ' ' << hit.expanded_roots << ' ' << hit.expanded_subtree << '\n';
    }
}
