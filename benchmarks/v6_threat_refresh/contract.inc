void refresh_contract(){
    initialize();
    Recall recall;RNG rng(713);
    std::vector<std::unique_ptr<Evaluator>> eval;
    Search search(true,recall,eval,rng);
    Pool pool(true,1024);
    // On the common white private view, Ka2 is unsafe to an unseen rook on h2.
    // The visible menu includes Ka2 from a1 on every world.
    auto safe=from_fen("7k/8/8/8/8/8/8/K7 w - - 0 1");
    auto danger=from_fen("7k/8/8/8/8/8/7r/K7 w - - 0 1");
    if(observation(safe,true)!=observation(danger,true))throw std::logic_error("fixture private view");
    std::vector<Root> roots;
    std::unordered_set<State,Hash> old;
    for(int i=0;i<256;i++){
        State board=safe;board.fullmove=i+1;old.insert(board);
        auto n=std::make_shared<Node>();n->board=board;n->histories[true]=17;roots.emplace_back(n);
    }
    pool.states.clear();
    for(int i=0;i<512;i++){auto board=danger;board.fullmove=i+1;pool.states.push_back(board);}
    std::vector<SampledState> drawn;
    auto before=rng;
    search.challenge(pool,17,roots,old,256,drawn);
    if(!search.refresh.triggered || drawn.size()!=128 || !(rng==before))throw std::logic_error("positive challenge");
    std::unordered_set<size_t> unique;
    for(auto s:drawn)if(!unique.insert(s.index).second || old.count(pool.states.at(s.index)))
        throw std::logic_error("not an independent distinct top up");
    search.refresh={};drawn.clear();
    std::fill(pool.states.begin(),pool.states.end(),safe);
    search.challenge(pool,17,roots,old,256,drawn);
    if(search.refresh.triggered || !drawn.empty())throw std::logic_error("harmless support");
    search.refresh={};search.hard_deadline=now();
    search.challenge(pool,17,roots,old,256,drawn);
    if(search.refresh.sampled || !drawn.empty())throw std::logic_error("deadline");
    std::cout<<"PASS"<<std::endl;
}
