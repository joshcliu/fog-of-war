EarnedLedger* ledger=nullptr;
struct EarnedWork {
    double allowance=0., means[2]{};
    bool measured=false, extended=false;
    std::string intended,alternative;
    uint64_t passes=0, directedEdges=0, extraEdges=0;
    uint64_t distinctFresh=0, distinctCarried=0, freshDirectedEdges=0;
    std::set<const Node*> freshPanelRoots;
};

// The ordinary workers have joined. Draw two independent panels from the
// solver's weighted compatible roots; repeated paths retain their native mass.
bool compare_panels(size_t lead,size_t alt,RNG& random,double cutoff,
                    EarnedWork& work,std::vector<NodePtr>& disputed) {
    std::vector<NodePtr> eligible;
    Vec weights;
    std::vector<bool> isFresh;
    for(const auto& g:groups){
        check_time(cutoff);
        for(size_t i=0;i<g.roots.size();++i){
            if((i&127)==0)check_time(cutoff);
            const auto& n=g.roots[i].node;
            const double mass=g.reach*g.chance[i];
            if(n->info==actual && mass>0.) {eligible.push_back(n);weights.push_back(mass);isFresh.push_back(g.roots[i].fresh);}
        }
    }
    if(eligible.size()<2)return false;
    std::discrete_distribution<size_t> pick(weights.begin(),weights.end());
    std::map<size_t,double> margins;
    std::array<std::vector<NodePtr>,2> sign;
    for(size_t panel=0;panel<2;++panel){
        double sum=0.;
        for(int j=0;j<16;++j){
            const size_t i=pick(random);
            auto it=margins.find(i);
            if(it==margins.end()){
                const auto& n=eligible[i];
                if(isFresh[i]){++work.distinctFresh;work.freshPanelRoots.insert(n.get());}
                else ++work.distinctCarried;
                const double gap=value(n->children[lead],cutoff)-value(n->children[alt],cutoff);
                it=margins.emplace(i,gap).first;
                if(gap!=0.) sign[gap>0.].push_back(n);
            }
            sum+=it->second;
        }
        work.means[panel]=sum/16.;
    }
    work.measured=true;
    if(std::min(work.means[0],work.means[1])>=-.01 || std::max(work.means[0],work.means[1])<=.01) return false;
    const int first=std::uniform_int_distribution<int>(0,1)(random);
    for(size_t i=0;i<std::max(sign[0].size(),sign[1].size());++i)
        for(int j=0;j<2;++j){
            auto& bucket=sign[(first+j)%2];
            if(i<bucket.size())disputed.push_back(bucket[i]);
        }
    return true;
}

void examine_pair(Evaluator& engine,const std::vector<NodePtr>& disputed,size_t lead,
                  size_t alt,double until,EarnedWork& work) {
    size_t index=0;
    for(const auto& n:disputed){
        for(const auto move:(index%2 ? std::array<size_t,2>{alt,lead} : std::array<size_t,2>{lead,alt})){
            if(stop || now()>=until)return;
            const auto& child=n->children.at(move);
            if(child->terminal)continue;
            if(expand(child,engine)){++work.directedEdges;work.freshDirectedEdges+=work.freshPanelRoots.count(n.get());}
            NodePtr reply;
            {
                std::lock_guard<std::mutex> lock(mutex);
                if(child->children.empty())continue;
                const auto& info=*child->info;
                size_t best=0;
                for(size_t i=1;i<info.actions.size();++i)
                    if(info.rm.strategy[i]>info.rm.strategy[best] ||
                       (info.rm.strategy[i]==info.rm.strategy[best] && info.utilities[i]>info.utilities[best]))
                        best=i;
                reply=child->children.at(best);
            }
            if(stop || now()>=until)return;
            if(expand(reply,engine)){++work.directedEdges;work.freshDirectedEdges+=work.freshPanelRoots.count(n.get());}
        }
        ++index;
    }
}

template<class Record>
void spend_earned(const std::vector<bool>& stable,Record record,EarnedWork& work) {
    if(!ledger || actual->actions.size()<2)return;
    const double start=now();
    work.allowance=ledger->allowance(hard_deadline-start);
    if(!work.allowance)return;
    SearchDebit charge{*ledger,start};
    const double end=start+work.allowance;
    // Copying the production RNG preserves its ordinary draw when search stops here.
    auto choiceRng=rng;
    auto policy=purified(actual->rm.strategy,stable,pmax==0.);
    const size_t lead=pmax==0.?draw(policy,choiceRng):std::max_element(policy.begin(),policy.end())-policy.begin();
    size_t alt=lead==0?1:0;
    for(size_t i=0;i<actual->actions.size();++i)
        if(i!=lead && actual->utilities[i]>actual->utilities[alt])alt=i;
    work.intended=uci(actual->actions[lead]);work.alternative=uci(actual->actions[alt]);
    RNG testRng(choiceRng() ^ 0x67389a75d721b46fULL);
    std::vector<NodePtr> disputed;
    if(ledger->mode!="immediate"){
        try{
            if(!compare_panels(lead,alt,testRng,start+std::min(.05,.25*work.allowance),work,disputed))return;
        }catch(const Deadline&){return;}
    }
    if(now()>=end)return;
    const auto before=expansions;
    work.extended=true;
    stop=false;
    std::vector<std::thread> extra;
    auto join=[&]{stop=true;for(auto& t:extra)if(t.joinable())t.join();};
    try{
        for(size_t i=0;i<evaluators.size();++i){
            auto seed=testRng();
            extra.emplace_back([&,i,seed]{
                try{
                    RNG local(seed);
                    bool exploring=me;
                    if(i==0 && ledger->mode=="directed")examine_pair(*evaluators[i],disputed,lead,alt,end,work);
                    while(!stop && now()<end){
                        expand_once(*evaluators[i],local,exploring);
                        exploring=!exploring;
                    }
                }catch(const Deadline&){stop=true;}
                catch(...){std::lock_guard<std::mutex> lock(mutex);worker_error=std::current_exception();stop=true;}
            });
        }
        while(!stop && now()<end){
            {
                std::lock_guard<std::mutex> lock(mutex);
                if(now()>=end)break;
                iteration();
                ++work.passes;record();
            }
            std::this_thread::yield();
        }
        join();
        if(worker_error)std::rethrow_exception(worker_error);
    }catch(...){join();throw;}
    work.extraEdges=expansions-before;
}
