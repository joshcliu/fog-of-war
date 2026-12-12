// Inspect only after the expansion workers have joined and the move is chosen.
if (const char* audit = std::getenv("FOGITOS_FRESH_DEPTH_AUDIT"); audit && std::string(audit) == "1") {
    const double auditStart = now();
    size_t expandedRoots = 0, withReply = 0, chosenWithReply = 0, replyNodes = 0;
    for (const auto& root : roots) {
        if (!root.fresh || root.node->children.empty()) continue;
        ++expandedRoots;
        size_t expandedReplies = 0;
        for (const auto& child : root.node->children)
            expandedReplies += !child->children.empty();
        withReply += expandedReplies > 0;
        replyNodes += expandedReplies;
        chosenWithReply += !root.node->children.at(choice)->children.empty();
    }
    m.set("expandedFreshRoots", expandedRoots);
    m.set("freshRootsWithReply", withReply);
    m.set("freshRootsWithChosenReply", chosenWithReply);
    m.set("expandedFreshReplyNodes", replyNodes);
    m.set("freshDepthAuditSeconds", now() - auditStart);
}
