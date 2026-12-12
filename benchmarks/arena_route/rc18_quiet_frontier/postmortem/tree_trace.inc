        // Post-choice diagnostic. Read only the published tree, after fixed-work search.
        if (const char* marker = std::getenv("FOW_POSTMORTEM_MARKER")) {
            std::ifstream enabled(marker);
            std::string our_uci;
            if (enabled >> our_uci) {
                std::ofstream out(std::getenv("FOW_POSTMORTEM_TSV"), std::ios::app);
                out.precision(17);
                size_t number = 0;
                for (const auto& group : groups) for (size_t i = 0; i < group.roots.size(); ++i) {
                    const auto& root = group.roots[i].node;
                    if (root->histories[me] != history) continue;
                    ++number;
                    out << "root\t" << number << '\t' << group.prior * group.chance[i] << '\t'
                        << group.reach * group.chance[i] << '\t' << to_fen(root->board) << '\n';
                    for (size_t a = 0; a < root->children.size(); ++a) {
                        Move ours = actual->actions.at(a);
                        if (uci(ours) != our_uci) continue;
                        const auto& opponent = root->children[a];
                        out << "own\t" << number << '\t' << opponent->terminal << '\t'
                            << !opponent->children.empty() << '\n';
                        if (opponent->terminal) continue;
                        auto replies = actions(opponent->board);
                        for (size_t b = 0; b < replies.size(); ++b) {
                            Move reply = replies[b];
                            if (reply.to != ours.to) continue;
                            const bool hidden = !(::visible(root->board,me) & bit(reply.from));
                            const bool expanded = !opponent->children.empty();
                            if (expanded && uci(opponent->info->actions.at(b)) != uci(reply))
                                throw std::runtime_error("reply ordering mismatch");
                            const NodePtr child = expanded ? opponent->children.at(b) : NodePtr{};
                            const State after = child ? child->board : ::apply(opponent->board,reply);
                            // Only count an answer when this game variant has a decision at the endpoint.
                            const bool finished = child ? child->terminal : terminal(after).has_value();
                            std::vector<std::string> takes;
                            if (!finished) for (Move next : actions(after))
                                if (next.to == ours.to) takes.push_back(uci(next));
                            out << "reply\t" << number << '\t' << uci(reply) << '\t' << hidden
                                << '\t' << expanded << '\t' << (child && !child->children.empty())
                                << '\t' << (expanded ? opponent->info->rm.strategy.at(b) : -1.)
                                << '\t' << finished;
                            for (const auto& take : takes) out << '\t' << take;
                            out << '\n';
                        }
                    }
                }
            }
        }
