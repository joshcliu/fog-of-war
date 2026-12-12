// Counts use the production State hash and equality, including the rule state.
struct CarryAudit {
    struct Counts {
        size_t states_selected=0, matching_before=0, expanded_before=0;
        size_t lost_expanded=0, fresh_expanded=0, retained_leaf=0, fresh_leaf=0;
        size_t duplicate_kept=0, rich_expanded=0, rich_nodes=0, truncated=0;
    } counts;
    struct Prior {
        std::vector<NodePtr> expanded;
        size_t kept=0, kept_expanded=0;
    };
    std::unordered_map<State,Prior,Hash> by_board;
    void clear(){counts={};by_board.clear();}
    template<class Selected>
    void before(const std::vector<Root>& roots,Hist history,bool me,const Selected& selected){
        counts.states_selected=selected.size();
        for(const auto& r:roots){
            if(r.node->histories[me]!=history || !selected.count(r.node->board))continue;
            auto& prior=by_board[r.node->board];
            if(!r.node->children.empty())prior.expanded.push_back(r.node);
        }
        counts.matching_before=by_board.size();
        for(const auto& kv:by_board)counts.expanded_before+=!kv.second.expanded.empty();
    }
    struct Work {size_t expanded=0,nodes=0;bool cut=false;};
    static Work size(const NodePtr& root){
        Work work;
        std::unordered_set<const Node*> seen;
        std::vector<const Node*> queue{root.get()};
        while(!queue.empty()){
            const auto* node=queue.back();queue.pop_back();
            if(!seen.insert(node).second)continue;
            if(work.nodes>=4096 || (!node->children.empty() && work.expanded>=512)){
                work.cut=true;break;
            }
            ++work.nodes;
            if(!node->children.empty())++work.expanded;
            for(const auto& child:node->children)queue.push_back(child.get());
        }
        return work;
    }
    template<class Picked>
    void after(const std::vector<Root>& retained,Hist history,bool me,const Picked& picked,const Pool& pool){
        for(const auto& r:retained){
            if(r.node->histories[me]!=history)continue;
            auto it=by_board.find(r.node->board);if(it==by_board.end())continue;
            ++it->second.kept;
            it->second.kept_expanded+=!r.node->children.empty();
        }
        std::unordered_set<State,Hash> fresh;
        for(const auto& sample:picked)fresh.insert(pool.states[sample.index]);
        for(const auto& kv:by_board){
            const auto& b=kv.second;bool rebuilt=fresh.count(kv.first)>0;
            if(rebuilt!=(b.kept==0))throw std::runtime_error("carry audit fresh state imbalance");
            if(b.expanded.empty()){counts.fresh_leaf+=rebuilt;continue;}
            if(b.kept_expanded){
                counts.duplicate_kept+=b.kept_expanded<b.expanded.size();
                continue;
            }
            ++counts.lost_expanded;
            if(!rebuilt){++counts.retained_leaf;continue;}
            ++counts.fresh_expanded;
            Work richest;
            bool clipped=false;
            for(const auto& n:b.expanded){
                Work measured=size(n);clipped=clipped||measured.cut;
                if(std::make_pair(measured.expanded,measured.nodes)>std::make_pair(richest.expanded,richest.nodes))richest=measured;
            }
            counts.rich_expanded+=richest.expanded;counts.rich_nodes+=richest.nodes;
            counts.truncated+=clipped;
        }
        by_board.clear();
    }
    void note(Metrics& m) const {
        const auto& c=counts;
        m.set("auditSelected",c.states_selected);m.set("auditMatchingBefore",c.matching_before);
        m.set("auditExpandedBefore",c.expanded_before);m.set("auditLastExpandedLost",c.lost_expanded);
        m.set("auditFreshExpanded",c.fresh_expanded);m.set("auditRetainedLeaf",c.retained_leaf);
        m.set("auditFreshLeaf",c.fresh_leaf);m.set("auditLostDuplicateWithExpandedSurvivor",c.duplicate_kept);
        m.set("auditRichExpanded",c.rich_expanded);m.set("auditRichNodes",c.rich_nodes);m.set("auditTruncated",c.truncated);
    }
};
