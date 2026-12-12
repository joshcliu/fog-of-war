    struct ParentSet {
        std::vector<Node*> nodes;
        size_t cursor=0;
    };
    struct PairJob {
        Node* origin=nullptr;
        Node* companion=nullptr;
        size_t action=0;
    };
    const bool common_action = std::getenv("FOW_COMMON_ACTION") &&
        std::string(std::getenv("FOW_COMMON_ACTION"))=="1";
    const bool pair_witness = std::getenv("FOW_PAIR_WITNESS")!=nullptr;
    std::unordered_map<Info*,ParentSet> parent_sets;
    std::deque<PairJob> pair_queue;
    uint64_t pair_published=0, pair_changed=0, pair_lost_races=0, pair_below_root=0;
    int pair_root_ply=0;
    Metrics witness;

    void start_pair_index(int root_ply) {
        // Every indexed node is kept alive by roots until reconstruction starts.
        pair_queue.clear();
        parent_sets.clear();
        pair_root_ply=root_ply;
        pair_published=pair_changed=pair_lost_races=pair_below_root=0;
        witness.fields.clear();
    }
    void index_parent(const NodePtr& parent) {
        if(common_action) parent_sets[parent->info.get()].nodes.push_back(parent.get());
    }
    void offer_pair(Node* origin,size_t action) {
        if(!origin || pair_queue.size()>=2) return;
        auto& parents=parent_sets.at(origin->info.get());
        size_t tries=std::min(size_t(8),parents.nodes.size());
        for(size_t i=0;i<tries;++i){
            if(parents.cursor==parents.nodes.size()) parents.cursor=0;
            Node* other=parents.nodes[parents.cursor++];
            if(other->fresh || (other->board.pieces==origin->board.pieces &&
                                other->board.colors==origin->board.colors)) continue;
            const auto& child=other->children.at(action);
            if(child->terminal || child->expanding || !child->children.empty()) continue;
            bool queued=false;
            for(const auto& pending:pair_queue)
                queued|=pending.companion==other && pending.action==action;
            if(queued) continue;
            pair_queue.push_back({origin,other,action});
            return;
        }
    }
    bool take_pair(Evaluator& evaluator) {
        PairJob task;
        NodePtr child;
        double previous=0.;
        {
            std::lock_guard<std::mutex> guard(mutex);
            while(!pair_queue.empty()){
                task=pair_queue.front();pair_queue.pop_front();
                const auto& target=task.companion->children.at(task.action);
                if(target->expanding || !target->children.empty()) continue;
                child=target;previous=target->value;break;
            }
        }
        if(!child) return false;
        const bool published=expand(child,evaluator);
        std::lock_guard<std::mutex> guard(mutex);
        if(!published){++pair_lost_races;return true;}
        ++pair_published;
        pair_changed+=std::abs(child->value-previous)>1e-6;
        pair_below_root+=ply(task.origin->board)>pair_root_ply;
        if(pair_witness && witness.fields.empty()){
            const bool actor=task.origin->board.turn;
            witness.text("origin",to_fen(task.origin->board));
            witness.text("companion",to_fen(task.companion->board));
            witness.text("action",uci(task.origin->info->actions[task.action]));
            witness.set("originHistory",task.origin->histories[actor]);
            witness.set("companionHistory",task.companion->histories[actor]);
            witness.set("rootPly",pair_root_ply);
            witness.set("parentPly",ply(task.origin->board));
            witness.set("beforeLeaf",previous);
            witness.set("afterExpansion",child->value);
        }
        return true;
    }
