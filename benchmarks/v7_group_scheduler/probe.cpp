// The builder includes the native engine, the sealed label helpers and group sampler first.
int main(int argc,char**argv){
    if(argc!=5)return 2;
    initialize();
    const bool us=std::string(argv[2])=="white",train=std::string(argv[1])=="fit";
    const U seed=std::stoull(argv[3]),draw=std::stoull(argv[4]);
    Pool pool(us,4000000);pool.overflow_sample=pool.spare_limit=262144;pool.overflow_seed=seed;
    std::string line;std::vector<std::string> history;
    while(std::getline(std::cin,line)&&line!="TARGET"){
        checkUpdate(pool,line);if(line.rfind("move ",0)!=0)history.push_back(line);
    }
    std::string current;std::cin>>current;
    Context ctx(current,us,history);
    if(!pool.started||pool.pending||pool.overflow_updates||history.empty())return 3;
    U prev=Evidence(history.back().c_str(),us).colors[!us];
    std::vector<group_preview::Result> runs;
    std::vector<int> order{0,1,2};
    if(!train){
        std::shuffle(order.begin(),order.end(),std::mt19937_64(draw));
        for(int mode:order)runs.push_back(group_preview::preview(pool,ctx.current,prev,draw,mode,
            groupWeights,group_preview::clockNow()+.012));
    }
    std::string action,mine,following;std::cin>>action>>mine>>following;
    Move own=parse_move(action); CompiledView afterOwn(mine.c_str(),us),next(following.c_str(),us);
    if(train){
        std::mt19937_64 rng(draw);
        size_t n=std::min(pool.states.size(),size_t(1536));
        for(size_t i=0;i<n;i++){
            size_t lo=i*pool.states.size()/n,hi=(i+1)*pool.states.size()/n;
            auto& s=pool.states[std::uniform_int_distribution<size_t>(lo,hi-1)(rng)];
            auto key=group_preview::explain(s,ctx.current,prev);
            bool survives=false,tactical=false;
            moves(s,s.turn,[&](Move m){
                auto child=apply(s,m);
                if(!ctx.current.accepts(child,true,!us))return;
                bool legal=false;moves(child,us,[&](Move a){legal|=a.from==own.from&&a.to==own.to&&a.promotion==own.promotion;});
                if(!legal)return;
                auto reply=apply(child,own);
                if(!afterOwn.accepts(reply,true,us))return;
                bool fits=false;
                moves(reply,!us,[&](Move a){if(!fits)fits=next.accepts(apply(reply,a),true,!us);});
                if(!fits)return;
                survives=true;
                // Count compatible lines in which the recorded own choice left a major piece en prise.
                U majors=reply.colors[us]&(reply.pieces[3]|reply.pieces[4]|reply.pieces[5]);
                while(majors)if(attacked(reply,pop(majors),!us))tactical=true;
            });
            std::cout<<key.code<<' '<<survives<<' '<<tactical<<'\n';
        }
        return 0;
    }
    std::string truth,truthNext;std::cin>>truth>>truthNext;
    for(size_t i=0;i<order.size();++i){
        auto& r=runs[i];
        Pool sample(us,4000000);sample.states=r.boards;sample.started=true;
        Audit before=audit(sample,truth),after{};
        // All boards rederive from a legal parent via a full rule transition; check private equality independently.
        Evidence check(current.c_str(),us);
        for(auto& b:sample.states)if(!check.matches(b)||!survived(b,!us))return 4;
        bool alive=!sample.states.empty() && !fb_move(&sample,action.c_str()) && observe(sample,mine)&&observe(sample,following);
        if(alive)after=audit(sample,truthNext);
        std::cout<<order[i]<<' '<<r.scanned<<' '<<r.expanded<<' '<<r.families<<' '<<r.boards.size()<<' '<<r.seconds<<' '<<r.first<<' '
                 <<before.placement<<' '<<before.threat<<' '<<alive<<' '<<after.placement<<' '<<after.threat<<'\n';
    }
    return 0;
}
