// Run once in the extra window on worker zero. The other worker and solver continue.
struct OriginWork {
    int roots[2]{}, tested[2]{}, replies[2]{}, answers[2]{};
    double gap[2]{}, elapsed=0.;
    bool compared=false, conflict=false;
    std::string winner[2], policyLeader;
};

void verify_origin_moves(Evaluator& engine, RNG random, double end, OriginWork& stats,
                         uint64_t& publications) {
    struct Ticket { double key; NodePtr root; };
    std::array<std::vector<Ticket>,2> tickets;
    size_t choice[2]{};
    auto available=[&]{return !stop && now()<end;};
    {
        std::lock_guard<std::mutex> lock(mutex);
        const size_t count=actual->actions.size();
        std::array<Vec,2> scores{Vec(count,0.),Vec(count,0.)};
        double mass[2]{};
        for (const auto& group:groups) {
            if (!available()) return;
            for (size_t i=0;i<group.roots.size();++i) {
                const auto& root=group.roots[i];
                const double weight=group.reach*group.chance[i];
                if (root.node->info!=actual || weight<=0.) continue;
                const int s=root.fresh ? 1 : 0;
                mass[s]+=weight;
                for (size_t a=0;a<count;++a)
                    scores[s][a]+=weight*root.node->children[a]->initialScore;
                tickets[s].push_back({std::exponential_distribution<double>(weight)(random),root.node});
            }
        }
        if (!available() || mass[0]==0 || mass[1]==0) return;
        for (int s=0;s<2;++s) {
            choice[s]=std::max_element(scores[s].begin(),scores[s].end())-scores[s].begin();
            stats.roots[s]=tickets[s].size();
            stats.winner[s]=uci(actual->actions[choice[s]]);
        }
        stats.policyLeader=uci(actual->actions[std::max_element(actual->rm.strategy.begin(),actual->rm.strategy.end())-actual->rm.strategy.begin()]);
        stats.compared=true;
        for (int s=0;s<2;++s)
            stats.gap[s]=(scores[s][choice[s]]-scores[s][choice[1-s]])/mass[s];
        stats.conflict=choice[0]!=choice[1] && stats.gap[0]>1e-6 && stats.gap[1]>1e-6;
    }
    if (!stats.conflict) return;
    for (auto& cohort:tickets)
        std::stable_sort(cohort.begin(),cohort.end(),[](const auto& a,const auto& b){return a.key<b.key;});
    const int first=std::uniform_int_distribution<int>(0,1)(random);
    for (size_t i=0;i<std::min(tickets[0].size(),tickets[1].size());++i) {
        for (int j=0;j<2;++j) {
            const int s=(first+j+i)%2;
            // Root children have immutable ordering once published.
            const auto& root=tickets[s][i].root;
            bool complete=true;
            for (int k=0;k<2;++k) {
                if (!available()) return;
                const auto& child=root->children[choice[(i+j+k)%2]];
                if (child->terminal) continue;
                if (expand(child,engine)) {++stats.replies[s]; ++publications;}
                NodePtr reply;
                {
                    std::lock_guard<std::mutex> lock(mutex);
                    if (child->children.empty()) {complete=false; continue;}
                    const auto& info=*child->info;
                    size_t best=0;
                    for (size_t a=1;a<info.actions.size();++a)
                        if (info.rm.strategy[a]>info.rm.strategy[best] ||
                            (info.rm.strategy[a]==info.rm.strategy[best] && info.utilities[a]>info.utilities[best]))
                            best=a;
                    reply=child->children[best];
                }
                if (!available()) return;
                if (expand(reply,engine)) {++stats.answers[s]; ++publications;}
                std::lock_guard<std::mutex> lock(mutex);
                complete=complete && (reply->terminal || !reply->children.empty());
            }
            stats.tested[s]+=complete;
        }
    }
}
