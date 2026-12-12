// A starting policy lasts only until this private information set receives its first solver update.
struct OpeningVotes {
    std::unordered_set<State,Hash> visited;
    Vec votes;
    explicit OpeningVotes(size_t actions): votes(actions,0.) {}
    bool add(const State& board, size_t best, Vec& strategy) {
        if (!visited.insert(board).second) return false;
        votes.at(best)++;
        strategy=normalized(votes);
        return true;
    }
};

// Average only completed solver passes on the final, stationary tree.
// Intersect with final support before using the existing purification and draw.
struct SettledPolicy {
    Vec sum;
    size_t passes=0;
    void add(const Vec& policy) {
        if (sum.empty()) sum.resize(policy.size(),0.);
        for(size_t i=0;i<policy.size();i++) sum[i]+=policy[i];
        ++passes;
    }
    Vec finish(const Vec& current) const {
        if(passes<2) return current;
        Vec supported=sum;
        double mass=0.;
        for(size_t i=0;i<current.size();i++) {
            if(current[i]<=0.) supported[i]=0.;
            mass+=supported[i];
        }
        return mass>0.?normalized(std::move(supported)):current;
    }
};
