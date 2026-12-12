// Research-only driver; the runner prepends the frozen exact native belief implementation.
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <random>

constexpr int featureCount = 17;
using Features = std::array<int,featureCount>;
using Indices = std::vector<size_t>;
int countBits(U x) { return __builtin_popcountll(x); }
double secondsSince(Clock::time_point t) { return std::chrono::duration<double>(Clock::now()-t).count(); }

struct Context {
    CompiledView current;
    std::array<std::array<U,6>,3> last{};
    Context(const std::string& view, bool side, const std::vector<std::string>& history): current(view.c_str(),side) {
        for(int square=0;square<64;square++) {
            int age=0;
            for(auto it=history.rbegin();it!=history.rend();++it,++age) {
                const char piece=(*it)[square];
                if(piece=='?')continue;
                if(piece!='-' && bool(std::isupper(static_cast<unsigned char>(piece)))!=side) {
                    const int kind=int(std::string(symbols).find(std::tolower(piece)));
                    last[age<2?0:age<8?1:2][kind]|=bit(square);
                }
                break;
            }
        }
    }
    Features features(const State& s) const {
        Features x{};
        const U enemy=s.colors[!current.side], observedEnemy=current.colors[!current.side];
        x[0]=countBits((s.occupied() ^ current.occupied) & current.known);
        x[1]=countBits(s.colors[current.side] ^ current.ours);
        x[2]=countBits(observedEnemy & ~enemy);
        x[3]=countBits(enemy & current.known & ~observedEnemy);
        for(int k=0;k<6;++k) {
            const U target=current.pieces[k]&observedEnemy, hypothesis=s.pieces[k]&enemy;
            x[4+k]=countBits(target ^ (hypothesis & current.known));
            for(int age=0;age<3;++age)x[10+age]+=countBits(last[age][k]&~hypothesis);
        }
        x[13]=countBits(enemy);
        const U king=enemy&s.pieces[5];
        x[14]=countBits(king&current.known);
        x[15]=countBits(enemy&s.pieces[0]&(current.side?0x0000000000ffffffULL:0xffffff0000000000ULL));
        x[16]=s.halfmove;
        return x;
    }
};

struct Node { int feature, cut, left, right; double value; };
struct Model {
    std::vector<Node> nodes;
    explicit Model(const char* path) {
        std::ifstream f(path);Node n;
        while(f>>n.feature>>n.cut>>n.left>>n.right>>n.value)nodes.push_back(n);
        if(nodes.empty())throw std::runtime_error("empty model");
    }
    double weight(const Features& x) const {
        int i=0;
        while(nodes.at(i).feature>=0){
            const auto& n=nodes[i];i=x[n.feature]<=n.cut?n.left:n.right;
        }
        return nodes[i].value;
    }
};

// Label is defined only in training. Future includes a recorded own action and
// the following two observations. At inference these fields never enter Context.
bool useful(const State& parent,const Context& ctx,Move own,const CompiledView& afterOwn,const CompiledView& following) {
    const bool us=ctx.current.side;
    bool hasContinuation=false;
    moves(parent,!us,[&](Move opponent){
        if(hasContinuation)return;
        auto child=apply(parent,opponent);
        if(!ctx.current.accepts(child,true,!us))return;
        bool legal=false;
        moves(child,us,[&](Move m){legal|=(m.from==own.from && m.to==own.to && m.promotion==own.promotion);});
        if(!legal)return;
        auto after=apply(child,own);
        if(!afterOwn.accepts(after,true,us))return;
        moves(after,!us,[&](Move reply){
            if(!hasContinuation)hasContinuation=following.accepts(apply(after,reply),true,!us);
        });
    });
    return hasContinuation;
}

struct Choice { Indices parents; double seconds=0.; };
Choice choose(const Pool& pool,const Context& ctx,const Model& model,const std::string& mode,U seed) {
    Choice c;
    if(mode=="full")return c;
    auto start=Clock::now();std::mt19937_64 rng(seed);
    c.parents.reserve((pool.states.size()+3)/4);
    for(size_t first=0;first<pool.states.size();first+=4) {
        const size_t len=std::min(size_t(4),pool.states.size()-first);
        double weights[4]={1,1,1,1},sum=0.;
        // Common randomness couples uniform, evidence-only and fitted schedules.
        const double mix=std::generate_canonical<double,53>(rng),u=std::generate_canonical<double,53>(rng);
        if(mode!="uniform" && mix>=.25) {
            for(size_t j=0;j<len;++j) {
                auto x=ctx.features(pool.states[first+j]);
                weights[j]=mode=="model"?model.weight(x):1./std::pow(1.+x[0]+x[1]+x[2]+x[3],2);
            }
        }
        for(size_t j=0;j<len;j++)sum+=weights[j];
        size_t j=0;double threshold=u*sum;
        while(j+1<len && threshold>=weights[j]){threshold-=weights[j];++j;}
        c.parents.push_back(first+j);
    }
    c.seconds=secondsSince(start);return c;
}

struct Audit {bool placement=false,king=false,threat=false;};
U attackProfile(const State& s,bool us) {
    const U king=s.pieces[5]&s.colors[us];
    U nearby=kings[__builtin_ctzll(king)]|king,attacks=0;
    while(nearby){int sq=pop(nearby);if(attacked(s,sq,!us))attacks|=bit(sq);}
    return attacks;
}
Audit audit(const Pool& p,const std::string& known) {
    Evidence e(known.c_str(),p.side);
    State truth{};truth.pieces=e.pieces;truth.colors=e.colors;
    const U realKing=truth.pieces[5]&truth.colors[!p.side];
    const U realProfile=attackProfile(truth,p.side);
    Audit a;
    for(const auto& s:p.states){
        if((s.pieces[5]&s.colors[!p.side])!=realKing)continue;
        a.king=true;
        if(!a.threat)a.threat=attackProfile(s,p.side)==realProfile;
        if(s.pieces==truth.pieces && s.colors==truth.colors){a.placement=a.threat=true;break;}
    }
    return a;
}
void checkUpdate(Pool& pool,const std::string& event) {
    int rc=event.rfind("move ",0)==0?fb_move(&pool,event.c_str()+5):engineObserve<true,true>(&pool,event.c_str(),0.);
    if(rc)throw std::runtime_error("prefix: "+pool.error);
}
bool observe(Pool& pool,const std::string& obs) {
    int rc=engineObserve<true,true>(&pool,obs.c_str(),0.);
    if(rc && pool.error!="empty")throw std::runtime_error(pool.error);
    return rc==0;
}
int main(int argc,char**argv) {
    if(argc!=6)return 2;
    std::cout<<std::setprecision(10);
    std::string stage=argv[1];bool us=std::string(argv[2])=="white";
    const auto seed=std::stoull(argv[3]); const auto draw=std::stoull(argv[4]);
    initialize();Pool origin(us,4000000);origin.overflow_sample=origin.spare_limit=262144;origin.overflow_seed=seed;
    std::vector<std::string> history;std::string line;
    while(std::getline(std::cin,line) && line!="TARGET"){
        checkUpdate(origin,line);
        if(line.rfind("move ",0)!=0)history.push_back(line);
    }
    std::string current;std::cin>>current;
    if(!origin.started||origin.pending||origin.states.empty()||origin.overflow_updates)throw std::runtime_error("target was not a pre-compression enemy step");
    auto contextStart=Clock::now();Context ctx(current,us,history);double contextCost=secondsSince(contextStart);
    std::vector<std::string> modes{"full","uniform","evidence","model"};
    std::vector<Choice> selections;
    if(stage=="test") {
        Model model(argv[5]);std::mt19937_64 order(draw);std::shuffle(modes.begin(),modes.end(),order);
        for(const auto& mode:modes)selections.push_back(choose(origin,ctx,model,mode,draw));
    }
    // All decisions about which parents receive work are frozen at this point.
    std::string action,ownView,nextView;std::cin>>action>>ownView>>nextView;
    Move own=parse_move(action);
    if(stage=="train") {
        CompiledView afterOwn(ownView.c_str(),us),following(nextView.c_str(),us);
        const auto limit=std::min(size_t(1024),origin.states.size());
        std::mt19937_64 random(draw);
        for(size_t j=0;j<limit;j++){
            size_t lo=j*origin.states.size()/limit,hi=(j+1)*origin.states.size()/limit;
            size_t idx=lo+std::uniform_int_distribution<size_t>(0,hi-lo-1)(random);
            const auto& parent=origin.states[idx];auto x=ctx.features(parent);
            for(auto f:x)std::cout<<f<<' ';
            std::cout<<int(useful(parent,ctx,own,afterOwn,following))<<'\n';
        }
        return 0;
    }
    std::string boardNow,boardNext;std::cin>>boardNow>>boardNext;
    for(size_t i=0;i<modes.size();i++) {
        auto mode=modes[i];Pool p(us,origin.capacity);
        p.started=true;p.pending=false;p.overflow_seed=origin.overflow_seed;p.overflow_sample=p.spare_limit=262144;
        if(mode=="full")p.states=origin.states;
        auto start=Clock::now();
        if(mode!="full"){
            p.states.clear();p.states.reserve(selections[i].parents.size());
            for(auto index:selections[i].parents)p.states.push_back(origin.states[index]);
        }
        const auto expanded=p.states.size();
        bool ok=observe(p,current);auto generated=p.generated;
        bool rescue=!ok;
        if(!ok && mode!="full"){
            p.states=origin.states;ok=observe(p,current);generated+=p.generated;
        }
        if(!ok)throw std::runtime_error("full reference has no current state");
        double elapsed=secondsSince(start)+selections[i].seconds+((mode=="model"||mode=="evidence")?contextCost:0.);
        const auto active=p.states.size();const auto a=audit(p,boardNow);
        auto nextStart=Clock::now(); bool survivedNext=true;
        checkUpdate(p,"move "+action);
        survivedNext=observe(p,ownView) && observe(p,nextView);
        double nextSeconds=secondsSince(nextStart);
        auto b=survivedNext?audit(p,boardNext):Audit{};
        std::cout<<mode<<' '<<origin.states.size()<<' '<<expanded<<' '<<generated<<' '<<elapsed<<' '<<active<<' '
                 <<a.placement<<' '<<a.king<<' '<<a.threat<<' '<<rescue<<' '<<survivedNext<<' '
                 <<(survivedNext?p.states.size():0)<<' '<<nextSeconds<<' '<<b.placement<<' '<<b.king<<' '<<b.threat<<' '<<selections[i].seconds<<'\n';
    }
}
