// Each feature is a function of the mover's own view, legal menu and prior actions.
namespace move_memory {
struct History {
    Move last{-1,-1}, previous{-1,-1};
    void record(Move m) { previous=last; last=m; }
};

inline bool same(Move a, Move b) {
    return a.from==b.from && a.to==b.to && a.promotion==b.promotion;
}
inline bool reverse(Move a, Move b) {
    return a.from==b.to && a.to==b.from && a.promotion<0 && b.promotion<0;
}
struct Features { double probability; unsigned mask; };

inline std::vector<Features> describe(const std::string& view, bool mover, int number,
                                      const std::vector<Move>& menu, const History& history,
                                      const policy::Table& table) {
    Evidence evidence(view,mover);
    State visibleBoard;
    visibleBoard.pieces=evidence.pieces;
    visibleBoard.colors=evidence.colors;
    visibleBoard.turn=mover;
    visibleBoard.fullmove=number;
    for (Move m:menu) {
        const int kind=visibleBoard.kind(m.from);
        if (kind<0 || !(visibleBoard.colors[mover]&bit(m.from)) || view[m.to]=='?')
            throw std::runtime_error("Menu inconsistent with mover's own view");
        if (kind==0 && m.from%8!=m.to%8 && view[m.to]=='-') visibleBoard.ep=m.to;
        if (kind==5 && std::abs(m.from-m.to)==2)
            visibleBoard.rights|=bit((mover?0:56)+(m.to>m.from?7:0));
    }
    const policy::Context context(visibleBoard,-1);
    std::vector<Features> result;
    double top=-1e30;
    for (Move m:menu) {
        int f[policy::SLOTS];
        policy::features(visibleBoard,context,m,f);
        const double score=table.score(f);
        top=std::max(top,score);
        int kind=visibleBoard.kind(m.from);
        bool capture=bool(visibleBoard.colors[!mover]&bit(m.to)) ||
                     (kind==0 && m.from%8!=m.to%8);
        bool attackedFrom=context.theirs.one&bit(m.from);
        bool attackedTo=context.theirs.one&bit(m.to);
        bool continued=m.from==history.last.to;
        bool back=reverse(m,history.last);
        bool cycle=back && reverse(history.last,history.previous);
        unsigned mask=unsigned(capture) | (unsigned(kind==5)<<1) | (unsigned(kind==0)<<2)
                     | (unsigned(!capture && attackedTo)<<3) | (unsigned(continued)<<4)
                     | (unsigned(back)<<5) | (unsigned(same(m,history.previous))<<6)
                     | (unsigned(cycle)<<7) | (unsigned(continued && attackedFrom)<<8)
                     | (unsigned(continued && capture)<<9) | (unsigned(back && number>=25)<<10);
        result.push_back({score,mask});
    }
    double total=0.;
    for (auto& item:result) {item.probability=std::exp(item.probability-top);total+=item.probability;}
    for (auto& item:result) item.probability=.9*item.probability/total+.1/result.size();
    return result;
}
}
