// Laboratory-only enumeration after ordinary recovery has returned and its clock stopped.
void audit_parent(const DeepFirst& live, uint64_t limit, double seconds) {
    DeepFirst walker(1925909900ULL);
    walker.ops=live.ops;
    std::set<std::string> endpoints;
    uint64_t steps=0;
    const double start=now();
    if (live.audit_root) {
        walker.path.push_back({*live.audit_root});
        endpoints.insert(to_fen(*live.audit_first));
    }
    while (!walker.path.empty() && steps<limit && endpoints.size()<512 && now()-start<seconds) {
        ++steps;
        const auto depth=walker.path.size()-1;
        auto& frame=walker.path.back();
        if (depth==walker.ops.size()) {
            endpoints.insert(to_fen(frame.board));
            walker.path.pop_back();
            continue;
        }
        if (!frame.expanded) walker.children(frame,walker.ops[depth]);
        if (frame.next.empty()) {
            walker.path.pop_back();
        } else {
            State child=frame.next.back();
            frame.next.pop_back();
            walker.path.push_back({child});
        }
    }
    std::cout<<"{\"exhausted\":"<<(walker.path.empty()?"true":"false")
             <<",\"steps\":"<<steps<<",\"seconds\":"<<number(now()-start)
             <<",\"fens\":[";
    bool first=true;
    for (const auto& fen:endpoints) {
        if (!first) std::cout<<',';
        std::cout<<'"'<<fen<<'"';
        first=false;
    }
    std::cout<<"]}"<<std::endl;
}
