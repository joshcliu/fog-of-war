// Read a finished search using the moving player's own weighted roots.
namespace line_plans {
using namespace obscuro;

struct Pressure { double prepared=0., pinned=0.; };

inline Pressure geometry(const State& board,bool us) {
    const U royal=board.colors[!us]&board.pieces[5];
    if(!royal)throw std::logic_error("missing king on a live leaf");
    const int king=__builtin_ctzll(royal);
    const U ring=kings[king],occupied=board.occupied();
    U hidden=board.colors[us]&~visible(board,!us)&(board.pieces[2]|board.pieces[3]|board.pieces[4]);
    U covered=0;
    bool prepared=false,pinned=false;
    while(hidden) {
        const int slider=pop(hidden),kind=board.kind(slider);
        const bool diag=kind!=3,straight=kind!=2;
        const U rays=slides(slider,occupied,diag,straight);
        if(rays&royal)return {1.,1.};
        covered|=rays&ring;
        if(!(slides(slider,0,diag,straight)&royal))continue;
        U blockers=rays&occupied;
        while(blockers) {
            const int blocker=pop(blockers);
            if(!(slides(slider,occupied&~bit(blocker),diag,straight)&royal))continue;
            const bool ours=bool(board.colors[us]&bit(blocker));
            if(board.kind(blocker)==5)continue;
            // A blocker must be able to leave the line without capturing the slider.
            // The defender is allowed to expose its own king under fog rules.
            moves(board,ours?us:!us,[&](Move m){
                if(m.from!=blocker || m.to==slider || m.to==king)return;
                if(slides(slider,(occupied&~bit(blocker))|bit(m.to),diag,straight)&royal) {
                    if(ours)prepared=true;else pinned=true;
                }
            });
        }
    }
    const double ring_credit=.25*__builtin_popcountll(covered)/__builtin_popcountll(ring);
    return {ring_credit+.75*prepared,ring_credit+.75*pinned};
}

inline size_t select(const Search& search,const WeightedRoots& roots,size_t native,
                     const std::string& plan,double deadline,Metrics& metrics) {
    if(plan=="ordinary")return native;
    if(plan!="prepare" && plan!="pin")throw std::invalid_argument("unknown line plan");
    const auto& info=*search.actual;
    struct Score { double pressure=0.,win=0.,loss=0.; };
    std::vector<Score> values(info.actions.size());
    for(const auto& [root,mass]:roots) {
        check_time(deadline);
        for(size_t i=0;i<values.size();i++) {
            auto child=root->children.at(i);
            auto& v=values[i];
            if(child->terminal) {
                v.win+=mass*(child->value>0.);
                v.loss+=mass*(child->value<0.);
            } else {
                auto g=geometry(child->board,search.me);
                v.pressure+=mass*(plan=="prepare"?g.prepared:g.pinned);
            }
        }
    }
    size_t best=native;
    double premium=1e-9;
    for(size_t i=0;i<values.size();i++) {
        if(values[i].loss>values[native].loss+1e-10 || values[i].win+1e-10<values[native].win)continue;
        const double extra=.20*(values[i].pressure-values[native].pressure)
            -std::max(0.,info.utilities[native]-info.utilities[i]);
        if(extra>premium){premium=extra;best=i;}
    }
    check_time(deadline);
    metrics.set("linePressure",values[best].pressure);
    metrics.set("lineNativePressure",values[native].pressure);
    return best;
}

// Offline planning control. Only transmit the selected action's simulated
// reply law. The simulated rival matches on its own sight and legal menu.
inline Metrics forecast(const Search& s,const WeightedRoots& roots,size_t i,double deadline) {
    std::map<std::string,std::map<std::string,double>> groups;
    for(const auto& [root,mass]:roots) {
        check_time(deadline);
        auto child=root->children.at(i);
        if(child->terminal)continue;
        auto menu=actions(child->board);
        if(menu.empty())throw std::logic_error("missing reply");
        auto info=child->info;
        if(!info) {
            auto found=s.infos.find({!s.me,child->histories[!s.me]});
            if(found!=s.infos.end())info=found->second;
        }
        if(info && (info->identity!=Identity{!s.me,child->histories[!s.me]} ||
                    info->actions.size()!=menu.size()))throw std::logic_error("wrong reply history");
        std::vector<std::string> names;
        for(auto m:menu)names.push_back(uci(m));
        auto sorted=names;
        std::sort(sorted.begin(),sorted.end());
        std::string key=observation(child->board,!s.me);
        for(const auto& name:sorted)key+="|"+name;
        auto& dist=groups[key];
        for(size_t j=0;j<menu.size();j++) {
            if(info && uci(info->actions[j])!=names[j])throw std::logic_error("reply order changed");
            dist[names[j]]+=mass*(info?info->rm.strategy[j]:1./menu.size());
        }
    }
    Metrics out;
    for(auto& [key,dist]:groups)out.fields[key]=committed_defender::json(dist).json();
    return out;
}

inline Move read(Agent& bot,Move native,double hard,Metrics& metrics) {
    const char* requested=std::getenv("FOW_LINE_PLAN");
    const char* readout=std::getenv("FOW_LINE_READOUT");
    if(!requested && !readout)return native;
    auto& s=*bot.search;
    if(!s.actual || s.actual->identity!=Identity{s.me,bot.history})throw std::logic_error("wrong actor history");
    if(readout && std::string(readout)=="defender") {
        Metrics legal;
        for(auto m:s.actual->actions)legal.set(uci(m),1.);
        metrics.fields["lineMenu"]=legal.json();
        return native;
    }
    auto chosen=native;
    metrics.text("lineNative",uci(native));
    const double start=now(), deadline=std::min(hard-.025,start+.100);
    try {
        auto roots=committed_defender::support(bot);
        metrics.set("lineRoots",roots.size());
        if(!roots.empty()) {
            auto base=committed_defender::index_of(*s.actual,uci(native));
            auto i=select(s,roots,base,requested?requested:"ordinary",deadline,metrics);
            chosen=s.actual->actions.at(i);
            if(readout && std::string(readout)=="actor") {
                auto law=forecast(s,roots,i,deadline);
                check_time(deadline);
                metrics.fields["lineLaw"]=law.json();
            }
        }
    } catch(const Deadline&) {metrics.flag("lineExpired",true);}
    metrics.set("lineSeconds",now()-start);
    return chosen;
}
}
