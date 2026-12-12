// Workers have joined and the production move has already been drawn. Restrict
// denominators to roots that represent this player's actual private history.
for (const bool fresh : {false, true}) {
    std::string label = fresh ? "fresh" : "carried";
    size_t eligible = 0, immediateTerminal = 0, expanded = 0, continued = 0;
    double mass = 0., expandedMass = 0., continuationMass = 0.;
    for (const auto& group : groups) {
        for (size_t i = 0; i < group.roots.size(); ++i) {
            const auto& root = group.roots[i];
            if (root.fresh != fresh || root.node->info != actual) continue;
            const auto& child = root.node->children.at(choice);
            if (child->terminal) { ++immediateTerminal; continue; }
            ++eligible;
            const double weight = group.reach * group.chance[i];
            mass += weight;
            if (child->children.empty()) continue;
            ++expanded;
            expandedMass += weight;
            const auto& policy = child->info->rm.strategy;
            const size_t reply = std::max_element(policy.begin(),policy.end()) - policy.begin();
            const auto& next = child->children.at(reply);
            if (!next->children.empty() || next->terminal) {
                ++continued;
                continuationMass += weight;
            }
        }
    }
    m.set(label+"Eligible",eligible);
    m.set(label+"Terminal",immediateTerminal);
    m.set(label+"Reply",expanded);
    m.set(label+"Continuation",continued);
    m.set(label+"Mass",mass);
    m.set(label+"ReplyMass",expandedMass);
    m.set(label+"ContinuationMass",continuationMass);
}
