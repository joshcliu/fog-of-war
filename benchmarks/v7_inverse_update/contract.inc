#include <iostream>

static void require_inverse(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

static int inverse_contract() {
    initialize();
    size_t pairs=0, certified=0, rejected=0, castles=0, eps=0, promotions=0;
    for (const char* fen : {
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
        "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
        "4k3/8/8/2PpP3/8/8/8/4K3 w - d6 0 4",
        "4k3/8/8/8/2pPp3/8/8/4K3 b - d3 0 4",
        "1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1",
        "4k3/8/8/8/8/8/p7/1R2K3 b - - 0 1",
        "4k3/8/8/8/3q~4/8/R7/4K3 w - - 99 8",
        "4k3/8/3r4/1R6/4P3/8/4K3/8 b - - 0 37"
    }) {
        const State parent=from_fen(fen);
        const bool observer=!parent.turn;
        std::vector<Move> legal;
        std::set<std::string> views;
        views.insert(observation(parent,observer));
        moves(parent,parent.turn,[&](Move move) {
            legal.push_back(move);
            const auto child=apply(parent,move);
            const std::string view=observation(child,observer);
            views.insert(view);
            for(int sq=0;sq<64;sq++) {
                auto changed=view;
                changed[sq]=changed[sq]=='?'?'-':'?';
                views.insert(changed);
            }
            castles += parent.kind(move.from)==5 && std::abs(move.to-move.from)==2;
            eps += parent.kind(move.from)==0 && move.to==parent.ep && !(parent.occupied()&bit(move.to));
            promotions += move.promotion>=0;
        });
        for(const auto& view : views) {
            Evidence baseline(view,observer);
            InverseObservation inv(view.c_str(),observer);
            U mismatch=inv.disagreements(parent);
            for(const Move move : legal) {
                const State child=apply(parent,move);
                const bool permits=inv.permits(parent,move,mismatch);
                const bool expected=baseline.matches(child) && survived(child,parent.turn) && child.halfmove<100;
                const bool got=permits && inv.accepts(child,true,parent.turn);
                require_inverse(got==expected,"inverse filter changed a compatible child");
                pairs++; certified+=expected; rejected+=!permits;
            }
        }
    }
    require_inverse(castles>=4 && eps>=4 && promotions>=16 && certified && rejected,"missing fixture");
    State start=Pool(false,2).states.front();
    std::string view=observation(apply(start,parse_move("a2a3")),false);
    std::vector<State> active,spare;
    uint64_t generated=0;
    for (const char* mode: {"native","compiled","inverse"}) {
        setenv("FOGITOS_INVERSE_UPDATE",mode,1);
        Pool pool(false,2);
        pool.started=true; pool.overflow_sample=4; pool.spare_limit=3; pool.overflow_seed=211;
        pool.states.assign(400,start);
        const auto initial=pool.states;
        require_inverse(fb_observe(&pool,view.c_str(),1e-12)!=0 && pool.error=="deadline","missing deadline");
        require_inverse(pool.states==initial && pool.spare_boards.empty() && pool.overflow_updates==0 &&
                        pool.started && !pool.pending,"deadline published partial state");
        require_inverse(fb_observe(&pool,view.c_str(),0.)==0,"retry failed");
        require_inverse(pool.overflow_updates==1 && pool.spare_boards.size()==3,"missing overflow/reserve");
        if(active.empty()) { active=pool.states;spare=pool.spare_boards;generated=pool.generated; }
        require_inverse(active==pool.states && spare==pool.spare_boards && generated==pool.generated,"overflow order changed");
    }
    std::cout<<pairs<<" "<<certified<<" "<<rejected<<" "<<castles<<" "<<eps<<" "<<promotions<<"\n";
    return 0;
}
