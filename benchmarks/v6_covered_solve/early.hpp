struct EarlyResult {
    bool covered=false, interrupted=false;
    Hist history{};
    int depth=0;
    uint64_t generation=0;
    double began=0,ended=0;
    std::optional<std::pair<Move,Metrics>> result;
};

EarlyResult solve_if_covered(Search& search,State witness,bool side,Hist history,
                             double deadline,double seconds,int rounds) {
    EarlyResult early;
    early.history=history;
    early.depth=ply(witness);
    early.generation=search.generation;
    if(!search.covers_endpoint(history,early.depth,deadline))return early;
    early.covered=true;
    early.began=now();
    // The witness supplies only the ply. The constructor independently enforces
    // enough carried paths to need zero samples at ANY nonempty endpoint size.
    Pool tag(side,1);
    tag.states.front()=witness;
    search.require_covered=true;
    try {
        early.result=search.solve(tag,history,seconds,rounds,!rounds,deadline);
    }catch(const Deadline&){
        early.interrupted=true;
    }
    search.require_covered=false;
    early.ended=now();
    return early;
}
