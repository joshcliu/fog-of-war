    Metrics proof_audit(const Pool& pool,Hist history,Move mine,Move reply) const {
        struct Totals {double available=0, forced=0, expanded=0, policy=0, utility=0, weight=0;};
        Totals full, distinct, paths, reach;
        auto classify=[&](const State& board){
            State next=::apply(board,mine);
            if(terminal(next))return 0;
            bool legal=false;
            moves(next,next.turn,[&](Move m){legal|=m.from==reply.from && m.to==reply.to && m.promotion==reply.promotion;});
            if(!legal)return 0;
            return winning_threat(next,reply)?2:1;
        };
        auto append=[](Totals& totals,int label,double w,bool expanded,double p,double v){
            totals.weight+=w;totals.available+=w*(label>0);totals.forced+=w*(label==2);
            if(label==2 && expanded){totals.expanded+=w;totals.policy+=w*p;totals.utility+=w*v;}
        };
        auto menu=actions(pool.states.front());size_t index=menu.size();
        for(size_t i=0;i<menu.size();++i)if(uci(menu[i])==uci(mine))index=i;
        if(index==menu.size())throw std::runtime_error("unknown own action");
        for(const auto& board:pool.states)append(full,classify(board),1.,false,0.,0.);
        std::unordered_set<State,Hash> unique;
        for(const auto& g:groups)for(size_t i=0;i<g.roots.size();++i){
            const auto root=g.roots[i].node;
            if(root->histories[me]!=history)continue;
            int label=classify(root->board);
            const auto& next=root->children.at(index);
            if(next->terminal)label=0; // Includes repetition on a carried history.
            bool expanded=!next->children.empty();
            double p=0.,v=0.;
            if(label==2 && expanded){
                auto& options=next->info->actions;size_t j=0;
                while(j<options.size() && uci(options[j])!=uci(reply))++j;
                if(j==options.size())throw std::logic_error("private reply menu mismatch");
                auto child=next->children.at(j);
                if(child->terminal && child->value==0.)label=1;
                p=next->info->rm.strategy.at(j);v=value(child);
            }
            if(unique.insert(root->board).second)append(distinct,label,1.,expanded,p,v);
            append(paths,label,1.,expanded,p,v);append(reach,label,g.reach*g.chance[i],expanded,p,v);
        }
        auto encode=[](Totals t){
            Metrics m;m.set("total",t.weight);m.set("available",t.available);m.set("forcing",t.forced);
            m.set("expandedForcing",t.expanded);m.set("policyMass",t.policy);m.set("focalValueMass",t.utility);
            return m.json();
        };
        Metrics result;result.fields["full"]=encode(full);result.fields["distinct"]=encode(distinct);
        result.fields["paths"]=encode(paths);result.fields["reach"]=encode(reach);
        result.set("ownPolicy",actual->rm.strategy.at(index));result.set("ownUtility",actual->utilities.at(index));
        return result;
    }
