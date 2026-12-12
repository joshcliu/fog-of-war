// All policy and tree reads below are made while holding the search mutex.
// Only the first worker runs this pass. The other worker and solver stay live.
struct ReplyAllocation {
    uint64_t panels=0, comparable=0, differing=0, selected=0, selectedDiffering=0;
    uint64_t probeNodes=0, followNodes=0;
    std::string initialTop;
};

size_t preferred_action(const Info& info, std::optional<size_t> exclude={}) const {
    size_t best = info.actions.size();
    for (size_t i=0; i<info.actions.size(); ++i) {
        if (exclude && i==*exclude) continue;
        if (best==info.actions.size() || info.rm.strategy[i]>info.rm.strategy[best] ||
            (info.rm.strategy[i]==info.rm.strategy[best] && info.utilities[i]>info.utilities[best]))
            best=i;
    }
    return best;
}

void allocate_replies(Evaluator& engine, RNG random, double end, bool guided,
                      ReplyAllocation& stats, uint64_t& publications) {
    auto available=[&]{return !stop && now()<end;};
    struct BoardTask {double key; std::array<NodePtr,2> alternatives;};
    struct ReplyPair {std::array<NodePtr,2> replies; bool differs;};
    std::vector<BoardTask> tasks;
    {
        std::lock_guard<std::mutex> guard(mutex);
        if (!available() || actual->actions.size()<2) return;
        const size_t first=preferred_action(*actual), second=preferred_action(*actual,first);
        stats.initialTop=uci(actual->actions[first]);
        for (const auto& group:groups) {
            if (!available()) return;
            for (size_t i=0; i<group.roots.size(); ++i) {
                const auto& n=group.roots[i].node;
                if (!n->info || n->info->identity!=actual->identity || n->children.empty()) continue;
                const double weight=group.prior*group.chance[i];
                if (weight<=0) continue;
                const double key=std::exponential_distribution<double>(weight)(random);
                tasks.push_back({key,{n->children[first],n->children[second]}});
            }
        }
    }
    std::stable_sort(tasks.begin(),tasks.end(),[](const auto& a,const auto& b){return a.key<b.key;});
    for (size_t offset=0; offset<tasks.size() && available(); offset+=8) {
        std::vector<ReplyPair> panel;
        for (size_t i=offset; i<std::min(tasks.size(),offset+8); ++i) {
            const auto& pair=tasks[i].alternatives;
            if (pair[0]->terminal || pair[1]->terminal) continue;
            for (const auto& child:pair) {
                if (!available()) return;
                if (expand(child,engine)) {++stats.probeNodes; ++publications;}
            }
            std::lock_guard<std::mutex> guard(mutex);
            if (pair[0]->children.empty() || pair[1]->children.empty()) continue;
            const auto a=preferred_action(*pair[0]->info), b=preferred_action(*pair[1]->info);
            ReplyPair prediction{{pair[0]->children[a],pair[1]->children[b]},
                uci(pair[0]->info->actions[a])!=uci(pair[1]->info->actions[b])};
            auto canGrow=[](const NodePtr& n){return !n->terminal && !n->expanding && n->children.empty();};
            if (canGrow(prediction.replies[0]) || canGrow(prediction.replies[1])) panel.push_back(prediction);
        }
        const size_t differing=std::count_if(panel.begin(),panel.end(),[](const auto& p){return p.differs;});
        ++stats.panels; stats.comparable+=panel.size(); stats.differing+=differing;
        std::shuffle(panel.begin(),panel.end(),random);
        if (guided) std::stable_partition(panel.begin(),panel.end(),[](const auto& p){return p.differs;});
        for (size_t i=0; i<differing && available(); ++i) {
            ++stats.selected; stats.selectedDiffering+=panel[i].differs;
            for (const auto& reply:panel[i].replies) {
                if (!available()) return;
                if (expand(reply,engine)) {++stats.followNodes; ++publications;}
            }
        }
    }
}
