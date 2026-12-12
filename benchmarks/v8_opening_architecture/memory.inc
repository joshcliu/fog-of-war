// A witness is one legal move history from the initial board. The opposing history
// uses precisely the same observation and own-action events as the tree expander.
struct Witness {
    std::shared_ptr<const Trail> trail;
    Hist opponent;
    double mass;
};
std::vector<Witness> witnesses;
std::unordered_map<State,std::vector<size_t>,Hash> witness_index;
RNG memory_random{1};
bool memory_started=false;
size_t inherited=0, ambiguous=0, memory_candidates=0;
double memory_seconds=0.;
void update_witnesses(const std::string& actual_move,const std::vector<std::string>& views,double deadline) {
    const double start=now();
    inherited=ambiguous=memory_candidates=0;witness_index.clear();
    const bool first=!memory_started;
    if(first){
        memory_started=true;
        auto board=Pool(me,1).states.front();
        if(views.empty() || views.front()!=observation(board,me))throw std::runtime_error("missing initial private view");
        Hist h=recall.append(0,"o:"+observation(board,!me));
        witnesses.push_back({std::make_shared<Trail>(Trail{board,nullptr,0}),h,1.});
    }
    std::vector<Witness> next;
    try{
        // White has only the initial view on its first decision. Every later turn
        // brings our post-move sighting followed by one unknown enemy move.
        if(!first || !me){
            if(views.size()!=2 || (!first && actual_move=="-"))throw std::runtime_error("incomplete private transition");
            for(const auto& old:witnesses){
                check_time(deadline);
                auto middle=old.trail;Hist h=old.opponent;
                if(!first){
                    const Move m=parse_move(actual_move);
                    auto menu=actions(middle->position);
                    if(std::none_of(menu.begin(),menu.end(),[&](Move l){return uci(l)==actual_move;}))continue;
                    State board=::apply(middle->position,m);
                    middle=std::make_shared<Trail>(Trail{board,middle,middle->depth+1});
                    if(observation(board,me)!=views[0] || terminal(board) || repeated(middle))continue;
                    h=recall.append(h,"o:"+observation(board,!me));
                }
                auto replies=actions(middle->position);
                for(auto m:replies){
                    State board=::apply(middle->position,m);
                    if(observation(board,me)!=views[1] || terminal(board))continue;
                    auto trail=std::make_shared<Trail>(Trail{board,middle,middle->depth+1});
                    if(repeated(trail))continue;
                    Hist moved=recall.append(h,"a:"+uci(m));
                    next.push_back({trail,recall.append(moved,"o:"+observation(board,!me)),old.mass/replies.size()});
                }
            }
            memory_candidates=next.size();witnesses.clear();
            if(next.size()<=256)witnesses=std::move(next);
            else{
                double total=0.;for(auto& w:next)total+=w.mass;
                const double step=total/256.;
                double slot=step*std::generate_canonical<double,53>(memory_random),sum=next[0].mass;
                size_t i=0,last=next.size();
                for(int k=0;k<256;++k,slot+=step){
                    while(i+1<next.size() && slot>=sum)sum+=next[++i].mass;
                    if(i!=last){witnesses.push_back(next[i]);witnesses.back().mass=0.;last=i;}
                    witnesses.back().mass+=step;
                }
            }
        } else if(views.size()!=1)throw std::runtime_error("unexpected initial White views");
        for(size_t i=0;i<witnesses.size();++i)witness_index[witnesses[i].trail->position].push_back(i);
    } catch(const Deadline&){witnesses.clear();witness_index.clear();}
    memory_seconds=now()-start;
}
Hist opponent_identity(const State& board,Hist fallback) {
    if(!use_memory || own_turn>8)return fallback;
    auto it=witness_index.find(board);
    if(it==witness_index.end())return fallback;
    ++inherited;const auto& indices=it->second;
    double total=0.;Hist first=witnesses[indices.front()].opponent;bool multiple=false;
    for(auto i:indices){total+=witnesses[i].mass;multiple|=witnesses[i].opponent!=first;}
    ambiguous+=multiple;
    double slot=total*std::generate_canonical<double,53>(memory_random);
    for(auto i:indices){slot-=witnesses[i].mass;if(slot<=0.)return witnesses[i].opponent;}
    return witnesses[indices.back()].opponent;
}
