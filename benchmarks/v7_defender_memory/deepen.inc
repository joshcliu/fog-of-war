        if (deepenReply) {
            auto plans=defender_replies(rows);
            std::vector<size_t> pairs;
            for (size_t i=0;i<rows.size();i+=2) pairs.push_back(i);
            // Give high-mass paired hypotheses the first chance at a full line.
            std::stable_sort(pairs.begin(),pairs.end(),[&](size_t i,size_t j){
                return rows[i].mass/prior[0] > rows[j].mass/prior[0];
            });
            for (bool challenge : {false,true}) for (auto i : pairs) {
                if (challenge && plans[i].best==plans[i].alternative && plans[i+1].best==plans[i+1].alternative) continue;
                bool complete=true;
                int added=0;
                for (size_t j : {i,i+1}) {
                    if (stop || now()>=end) return;
                    auto b=challenge ? plans[j].alternative : plans[j].best;
                    NodePtr child=replies[j]->children.at(b);
                    added+=expand(child,engine);
                    std::lock_guard<std::mutex> guard(mutex);
                    complete=complete && (child->terminal || !child->children.empty());
                }
                if (complete) {
                    ++work.completedPairs;
                    if (added) ++work.newPairs;
                    if (challenge) ++work.alternativePairs;
                }
                work.directed+=added;
            }
            return;
        }
