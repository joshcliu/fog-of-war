    int proof_mode=0;
    uint64_t proofs=0, corrected_proofs=0, scanned_roots=0, targeted_expansions=0;

    void select_frontier_roots(Hist history,std::vector<NodePtr>& pool) {
        RNG sample(0xba139b29ull ^ uint64_t(generation));
        size_t seen=0;
        for(const auto& g:groups)for(const auto& root:g.roots){
            if(root.node->histories[me]!=history)continue;
            ++seen;
            if(pool.size()<64)pool.push_back(root.node);
            else {
                auto index=std::uniform_int_distribution<size_t>(0,seen-1)(sample);
                if(index<64)pool[index]=root.node;
            }
        }
        std::shuffle(pool.begin(),pool.end(),sample);
    }

    void probe_frontier(const NodePtr& root,Evaluator& evaluator) {
        NodePtr opponent;
        {
            std::lock_guard<std::mutex> guard(mutex);
            if(!root->info || root->children.empty())return;
            const auto& p=root->info->rm.strategy;
            opponent=root->children[std::max_element(p.begin(),p.end())-p.begin()];
            if(opponent->terminal || opponent->expanding || !opponent->children.empty())return;
        }
        ++scanned_roots; // Only worker zero executes this path; solve reads after join.
        if(has_winning_threat(opponent->board) && expand(opponent,evaluator))++targeted_expansions;
    }
