// Native port of reference/search.py. Values are from the searching player's side.
#pragma once
#include "client.hpp"
#include "sampler.hpp"
#include "sampling.hpp"
#include "threat_search.hpp"

namespace obscuro {
struct Recall {
    // Histories are interned by parent id and a 64-bit hash of the event text. Submitted v7 keyed a
    // std::map by the text itself, about 200 bytes an entry with a string comparison per level, and
    // its prune could not finish inside its 50 ms allowance once the table held millions of entries,
    // so the table only grew. Parents are kept in a vector indexed by id; ids are never reused.
    struct Key {
        Hist parent;uint64_t event;
        bool operator==(const Key& other) const {return parent==other.parent&&event==other.event;}
    };
    struct KeyHash {
        size_t operator()(const Key& key) const {
            uint64_t x=uint64_t(key.parent)*0x9e3779b97f4a7c15ULL^key.event;
            x^=x>>32;x*=0xd6e8feb86659fd93ULL;x^=x>>32;return size_t(x);
        }
    };
    std::unordered_map<Key,Hist,KeyHash> links;
    std::vector<Hist> parents{Hist(0)};
    Hist next=1;
    static uint64_t digest(const std::string& text) {
        uint64_t hash=1469598103934665603ULL;
        for(unsigned char c:text){hash^=c;hash*=1099511628211ULL;}
        return hash;
    }
    Hist append(Hist parent,const std::string& event) {
        auto [it,inserted]=links.emplace(Key{parent,digest(event)},next);
        if(inserted){parents.push_back(parent);next++;}
        return it->second;
    }
    void prune(const std::vector<Hist>& active,double deadline=infinity) {
        // Preserve complete ancestor chains, including the intermediate own
        // action before each observation.
        uint64_t work=0;
        // One bit per id ever issued: marking a million live histories takes a few milliseconds,
        // where a hash set took most of the allowance and the table was then left to grow.
        std::vector<bool> keep(size_t(next),false);
        for(Hist id:active)while(id&&!keep[size_t(id)]){
            if((++work&4095)==0&&now()>=deadline)return;
            keep[size_t(id)]=true;id=parents.at(size_t(id));
        }
        for(auto it=links.begin();it!=links.end();){
            if((++work&1023)==0&&now()>=deadline)return;
            if(!keep[size_t(it->second)])it=links.erase(it);else ++it;
        }
    }
};
struct PRM {
    Vec q,pred,strategy;
    uint64_t updates=0;
    explicit PRM(size_t n,int seed=-1):q(n),pred(n),strategy(n,1./n) {
        if(seed>=0){std::fill(strategy.begin(),strategy.end(),0.);strategy.at(size_t(seed))=1.;}
    }
    void observe(const Vec& utility) {
        double v=dot(strategy,utility);Vec positive(q.size());
        for(size_t a=0;a<q.size();a++){
            pred[a]=utility[a]-v;q[a]=std::max(0.,q[a]+pred[a]);
            positive[a]=std::max(0.,q[a]+pred[a]);
        }
        strategy=normalized(std::move(positive));updates++;
    }
};
using Identity=std::pair<bool,Hist>;
struct Info {
    Identity identity;
    bool player;
    std::vector<Move> actions;
    PRM rm;
    Vec utilities,cf_values,count,mean,m2,selected;
    std::unique_ptr<ThreatAggregate> threats;
    uint64_t visits=0;
    Info(Identity id,std::vector<Move> actions_):identity(id),player(id.first),
        actions(std::move(actions_)),rm(actions.size()),utilities(actions.size()),cf_values(actions.size()),
        count(actions.size(),2.),mean(actions.size()),m2(actions.size(),2.),selected(actions.size()){}
    Vec exploration(const Vec* strategy=nullptr) const {
        Vec support;
        for(double p:strategy?*strategy:rm.strategy)support.push_back(p>0?1.:0.);
        support=normalized(std::move(support));size_t best=0;double bestq=-infinity;
        for(size_t a=0;a<support.size();a++){
            double q=utilities[a]+(m2[a]/count[a])*std::sqrt(double(visits))/(1+selected[a]);
            if(q>bestq){bestq=q;best=a;}
        }
        for(size_t a=0;a<support.size();a++)support[a]=.5*support[a]+.5*(a==best);
        return support;
    }
    void visit(size_t action) {
        visits++;selected.at(action)++;
        for(size_t a=0;a<utilities.size();a++){
            count[a]++;double delta=utilities[a]-mean[a];
            mean[a]+=delta/count[a];m2[a]+=delta*(utilities[a]-mean[a]);
        }
    }
};
struct Node;
using NodePtr=std::shared_ptr<Node>;
struct Node {
    // Live nodes across the whole tree, so growth can stop before memory runs out.
    static inline std::atomic<size_t> live{0};
    Node(){live.fetch_add(1,std::memory_order_relaxed);}
    ~Node(){live.fetch_sub(1,std::memory_order_relaxed);}
    State board;
    std::array<Hist,2> histories{};
    std::shared_ptr<const Trail> trail;
    double value=0.;
    bool terminal=false,fresh=true,expanding=false;
    std::shared_ptr<Info> info;
    std::vector<NodePtr> children; // Empty means unexpanded.
    std::unique_ptr<ThreatNode> threats;
    std::vector<float> model;      // the move model's probability of each action here (opponent nodes, when the mix is on)
    float mix=0.f;                 // share of the opponent's play taken from the model at this node
    float slip=0.f;                // fast91: chance that the opponent, to move here under an attack on its king it cannot see, does not answer it
    int arrived=-1;                // square the move into this node landed on
    std::vector<std::vector<float>> mirrors;   // fast82: each reply's value on boards the opponent cannot tell from this one
};
struct Root {
    NodePtr node;
    double counter_reach=1.,opponent_reach=1.,gift=0.,sampling_mass=1.;
    double like=1.;   // plausibility of the opponent's moves leading to this board, 1 = average
    double mass=0.;   // hybrid: the belief weight this board stands for when it was drawn by weight (1 = an even share)
    bool by_weight=false;   // hybrid: new this search, drawn by weight; it takes no part of the plausibility or reach shares
    bool scanned=false;   // brought in from the belief by the board model's scan
    double scan_score=0.;bool scan_weighted=false;   // its log weight when it stands for a share of the boards not added
    std::optional<double> alternate;
    bool fresh=false;
    explicit Root(NodePtr n):node(std::move(n)){}
};
struct Group {
    std::vector<Root> roots;
    Vec chance;
    double alt=0.,prior=0.,reach=0.,value=0.,value_sum=0.,weight_sum=0.;
    PRM enter{2};
};
// Restricted response: at the opponent's nodes part of its play can come from the fitted move model.
inline double tree_model_mix=0.;inline bool tree_model_me=true;
inline double tree_model_cut=0.;   // model moves with a smaller chance are stood for by one of them, drawn at each visit
inline double tree_mirror_weight=0.;   // fast82: weight of a node's mirror boards together in the opponent's regrets, the real board being 1
inline thread_local uint64_t tree_model_dice=0x853c49e6748fea9bULL;
inline double model_uniform(){
    uint64_t x=tree_model_dice;x^=x>>12;x^=x<<25;x^=x>>27;tree_model_dice=x;
    return double((x*0x2545F4914F6CDD1DULL)>>11)*(1./9007199254740992.);
}
// The model's share of each move at one visit (at most 256 moves, as set_model allows).
inline void model_shares(const Node& node,double* out){
    const size_t n=node.model.size();double tail=0.;size_t pick=n;
    for(size_t a=0;a<n;a++){
        const double q=node.model[a];
        if(q>=tree_model_cut){out[a]=q;continue;}
        out[a]=0.;
        if(q>0.){tail+=q;if(model_uniform()*tail<q)pick=a;}
    }
    if(pick<n)out[pick]=tail;
}
inline bool model_mixed(const Node& node){return node.mix>0.f&&node.info->player!=tree_model_me&&node.model.size()==node.children.size();}
inline Vec model_walk(const Node& node,bool exploring){
    const auto& p=node.info->rm.strategy;Vec blend(p.size());
    for(size_t a=0;a<blend.size();a++)blend[a]=(1.-node.mix)*p[a]+node.mix*node.model[a];
    return exploring?node.info->exploration(&blend):blend;
}
inline double value_visit(const NodePtr& node,double deadline,uint64_t& visited) {
    if((++visited&1023)==0)check_time(deadline);
    if(node->children.empty())return node->value;
    double result=0.;const bool mixed=model_mixed(*node);
    double share[256];if(mixed)model_shares(*node,share);
    for(size_t i=0;i<node->children.size();i++){
        const double p=mixed?(1.-node->mix)*node->info->rm.strategy[i]+node->mix*share[i]:node->info->rm.strategy[i];
        if(p>0)result+=p*value_visit(node->children[i],deadline,visited);
    }
    return node->slip>0.f?node->slip+(1.-node->slip)*result:result;   // fast91
}
inline double value(const NodePtr& node,double deadline=infinity) {
    check_time(deadline);uint64_t visited=0;return value_visit(node,deadline,visited);
}
using WeightedRoots=std::vector<std::pair<NodePtr,double>>;
inline void cfr_pass(const WeightedRoots& roots,bool player,bool me,bool update=true,double deadline=infinity) {
    struct Accum {Info* info;Vec utility;double mass=0.;};
    std::vector<Accum> accum;std::unordered_map<Info*,size_t> indices;
    double sign=player==me?1.:-1.;uint64_t visited=0;
    std::function<double(const NodePtr&,double)> descend=[&](const NodePtr& node,double reach){
        if((++visited&1023)==0)check_time(deadline);
        node->fresh=false;
        if(node->children.empty())return node->value;
        auto& info=*node->info;const auto& p=info.rm.strategy;
        if(info.player==player){
            Vec action_values;action_values.reserve(p.size());
            for(auto& child:node->children)action_values.push_back(descend(child,reach));
            auto [it,inserted]=indices.emplace(&info,accum.size());
            if(inserted)accum.push_back({&info,Vec(p.size()),0.});
            auto& entry=accum[it->second];entry.mass+=reach;
            for(size_t a=0;a<p.size();a++)entry.utility[a]+=sign*reach*action_values[a];
            if(update&&player!=me&&tree_mirror_weight>0.&&!node->mirrors.empty()){
                // fast82: the opponent cannot tell these boards from the real one, so its regrets count them too.
                const double w=reach*tree_mirror_weight/double(node->mirrors.size());
                for(auto& row:node->mirrors)if(row.size()==p.size()){
                    entry.mass+=w;
                    for(size_t a=0;a<p.size();a++)entry.utility[a]+=sign*w*double(row[a]);
                }
            }
            {const double held=dot(p,action_values);return node->slip>0.f?node->slip+(1.-node->slip)*held:held;}   // fast91
        }
        double result=0.;const bool mixed=player==me&&model_mixed(*node);
        double share[256];if(mixed)model_shares(*node,share);
        for(size_t a=0;a<p.size();a++){
            const double pa=mixed?(1.-node->mix)*p[a]+node->mix*share[a]:p[a];
            if(pa>0)result+=pa*descend(node->children[a],reach*pa);
        }
        return node->slip>0.f?node->slip+(1.-node->slip)*result:result;   // fast91
    };
    for(auto& [node,reach]:roots)if(reach>0)descend(node,reach);
    for(auto& entry:accum){
        auto& info=*entry.info;info.cf_values=entry.utility;
        for(size_t a=0;a<entry.utility.size();a++)info.utilities[a]=entry.mass?entry.utility[a]/entry.mass:0.;
        if(update)info.rm.observe(entry.utility);
    }
}
inline Vec purified(const Vec& strategy,const std::vector<bool>& stable,bool safe) {
    size_t top=size_t(std::max_element(strategy.begin(),strategy.end())-strategy.begin());
    Vec played(strategy.size());
    if(!safe){played[top]=1.;return played;}
    std::vector<size_t> ranked(strategy.size());std::iota(ranked.begin(),ranked.end(),0);
    std::stable_sort(ranked.begin(),ranked.end(),[&](size_t a,size_t b){return strategy[a]>strategy[b];});
    played[top]=strategy[top];int kept=1;
    for(size_t a:ranked)if(a!=top&&stable[a]&&strategy[a]>0&&kept<3){played[a]=strategy[a];kept++;}
    played[top]+=1.-std::accumulate(played.begin(),played.end(),0.);return played;
}

class Search {
    // Every tree read/write is under this mutex while expansion workers run.
    // Stockfish evaluations run outside it. Publication and CFR are serialized.
    mutable std::mutex mutex;
    std::exception_ptr worker_error;
    std::atomic<bool> stop{false};
    // Expansion workers announce that they want the tree lock so the solver can step aside.
    mutable std::atomic<int> waiting{0};
    mutable std::atomic<uint64_t> ns_lock{0},ns_engine{0},ns_build{0},ns_intern{0},ns_publish{0},ns_walk{0},fresh_hits{0},busy_hits{0};
    double pass_total=0.,pause_total=0.;
    static uint64_t nanos(double seconds){return uint64_t(std::max(0.,seconds)*1e9);}
    struct Turn {
        const Search& search;
        explicit Turn(const Search& s):search(s){
            double asked=now();search.waiting.fetch_add(1);search.mutex.lock();search.waiting.fetch_sub(1);
            search.ns_lock.fetch_add(nanos(now()-asked),std::memory_order_relaxed);
        }
        ~Turn(){search.mutex.unlock();}
    };
public:
    // Seconds the solver stays off the tree after each pass, as a multiple of that pass (0 = as submitted).
    double expand_pause=0.,last_pass_seconds=0.;
    // Memory guard. Most memory is the table of remembered observation histories (millions of
    // entries in a long game) plus the tree. Expansion stops for the rest of a search once their
    // combined count reaches max_nodes or the process resident size reaches max_rss_mib.
    size_t max_nodes=0,max_rss_mib=0;
    double leaf_see=0.,leaf_hide=0.;   // per-square and per-piece information terms added to leaf values
    double leaf_shelter=0.,leaf_shelter_theirs=0.;   // fast87: price per open line at our king, credit per open line at theirs
    double leaf_run=0.,leaf_run_theirs=0.;   // fast90: credit for our advanced pawns out of the opponent's sight, price on theirs
    bool hide_pawns=true,hide_room=false;   // fast84: form of the hide term (see fast_eval/leaf_hide_install.py)
    std::atomic<bool> full{false};
    // True while the sampled boards themselves are being expanded: those are never refused.
    bool building=false;
    static size_t resident_mib(){
        std::ifstream statm("/proc/self/statm");size_t total=0,resident=0;statm>>total>>resident;
        return resident*size_t(sysconf(_SC_PAGESIZE))/(size_t(1)<<20);
    }
    // Longer searches. expand_pause_cap bounds the stay-off time after a pass (the first release
    // capped it at 5 ms, which let the solver crowd the workers out again once a pass took longer).
    // solve_tail is the last share of a search spent solving only. adaptive_base > 0 lets a search
    // end early once the preferred move has been unchanged for adaptive_hold of the time so far.
    double expand_pause_cap=.005,solve_tail=0.,adaptive_base=0.,adaptive_hold=.4;
    std::atomic<bool> growing{true};
    bool stopped_early=false,budget_from_start=false,hold_choice=false;
    int final_rule=0;double final_floor=.2;
    Vec root_mean;      // averaged root strategy of the last search, one entry per root move
    std::string root_log;
    // Board model (see prepare.py): features of one search board, as logged for training and as scored in play.
    Vec board_weights;
    double scan_seconds=0.;size_t scan_limit=4000,scan_keep=64,scan_top=32,scan_done=0,scan_added=0;
    std::array<double,14> board_features(const Root& r,double reach_lift,double prior_lift) const {
        static const double worth[6]={1.,3.,3.,5.,9.,0.};
        auto attackers_of=[](const State& s,int q,bool by){
            U own=s.colors[by],occupied=s.occupied();
            return ((pawns[!by][q]&s.pieces[0])|(knights[q]&s.pieces[1])|(kings[q]&s.pieces[5])|
                    (slides(q,occupied,true,false)&(s.pieces[2]|s.pieces[4]))|
                    (slides(q,occupied,false,true)&(s.pieces[3]|s.pieces[4])))&own;
        };
        const State& s=r.node->board;
        U seen=::visible(s,me),ours=s.colors[me],theirs=s.colors[!me];
        double hit=0.,loose=0.,loose_worth=0.;
        for(U rest=ours&~s.pieces[5];rest;){
            int q=pop(rest);U attackers=attackers_of(s,q,!me);
            if(!attackers||(attackers&seen))continue;
            hit++;
            if(!attackers_of(s,q,me)){loose++;loose_worth=std::max(loose_worth,worth[s.kind(q)]);}
        }
        int home=me?56:0;       // the enemy back rank
        double undeveloped=__builtin_popcountll(theirs&(s.pieces[1]|s.pieces[2]|s.pieces[3]|s.pieces[4])&(U(0xef)<<home));
        double king_home=(s.pieces[5]&theirs&bit(home+4))?1.:0.;
        double pressure=0.;
        if(U king=s.pieces[5]&ours){
            for(U ring=kings[__builtin_ctzll(king)];ring;)pressure+=attacked(s,pop(ring),!me);
        }
        return {r.like,r.sampling_mass,r.fresh?1.:0.,reach_lift,r.node->value,silent_attack(s)?1.:0.,hit,loose,loose_worth,
                undeveloped,king_home,pressure,prior_lift,double(__builtin_popcountll(theirs&~seen))};
    }
    // The fitted model's score for those features (the transforms match analysis/board_model_fit.py).
    double board_score(const std::array<double,14>& x,bool scanned=false) const {
        if(board_weights.size()==11){
            // The model over the whole belief: a scanned-in board is scored as a board outside the search.
            const double r=scanned?0.:1.;
            const double g[11]={r,r*std::log(std::max(1e-4,std::min(1e4,x[0]))),x[4],x[5],x[6],x[7],x[8]/9.,x[9]/7.,x[10],x[11]/8.,r*(1.-x[2])};
            double total=0.;for(size_t j=0;j<11;j++)total+=board_weights[j]*g[j];
            return total;
        }
        const double f[12]={std::log(std::max(1e-4,std::min(1e4,x[0]))),std::log(std::max(1e-3,std::min(1e3,x[1]))),x[2],
                            std::log(std::max(1e-3,std::min(1e3,x[3]))),x[4],x[5],x[6],x[7],x[8]/9.,x[9]/7.,x[10],x[11]/8.};
        double score=0.;
        for(size_t j=0;j<12&&j<board_weights.size();j++)score+=board_weights[j]*f[j];
        return score;
    }
    void copy_settings(const Search& o){
        posterior_mode=o.posterior_mode;posterior_seed=o.posterior_seed;truth_lift=o.truth_lift;if(truth_lift!=1.)truth_file=o.truth_file;piece_measure=o.piece_measure;piece_net=o.piece_net;piece_floor=o.piece_floor;roots_even=o.roots_even;model_table=o.model_table;model_mix=o.model_mix;model_attack=o.model_attack;model_even=o.model_even;for(int k=0;k<4;k++)model_terms[k]=o.model_terms[k];
        sampler_client=o.sampler_client;tactical_enabled=o.tactical_enabled;min_worlds=o.min_worlds;
        expand_pause=o.expand_pause;max_nodes=o.max_nodes;max_rss_mib=o.max_rss_mib;leaf_see=o.leaf_see;leaf_hide=o.leaf_hide;leaf_shelter=o.leaf_shelter;leaf_shelter_theirs=o.leaf_shelter_theirs;leaf_run=o.leaf_run;leaf_run_theirs=o.leaf_run_theirs;hide_pawns=o.hide_pawns;hide_room=o.hide_room;
        expand_pause_cap=o.expand_pause_cap;solve_tail=o.solve_tail;adaptive_base=o.adaptive_base;adaptive_hold=o.adaptive_hold;
        budget_from_start=o.budget_from_start;hold_choice=o.hold_choice;roots_on_cap=o.roots_on_cap;roots_off_cap=o.roots_off_cap;
        roots_off_ratio=o.roots_off_ratio;batch_limit=o.batch_limit;batch_factor=o.batch_factor;like_temp=o.like_temp;
        like_memory=o.like_memory;prior_reach=o.prior_reach;prior_like=o.prior_like;selector_mix=o.selector_mix;
        frontier_seconds=o.frontier_seconds;king_watch=o.king_watch;king_extra=o.king_extra;leaf_silent=o.leaf_silent;fog_blend=o.fog_blend;fog_form=o.fog_form;slip_on=o.slip_on;gadget_kl=o.gadget_kl;leaf_blind=o.leaf_blind;mirror_count=o.mirror_count;mirror_share=o.mirror_share;mirror_depth=o.mirror_depth;mirror_min=o.mirror_min;
        final_rule=o.final_rule;final_floor=o.final_floor;board_weights=o.board_weights;
        scan_seconds=o.scan_seconds;scan_limit=o.scan_limit;scan_keep=o.scan_keep;scan_top=o.scan_top;
    }
    bool me;
    Recall& recall;
    std::vector<std::unique_ptr<Evaluator>>& evaluators;
    RNG& rng;
    size_t min_worlds;
    bool paper_v2=false;
    bool king_sampling=false;
    bool threat_search=false;
    const StateWeights* opponent_weights=nullptr;
    // Move model (see prepare.py): the belief's own weights choose and weigh the search boards.
    const Pool* weight_pool=nullptr;size_t weight_roots=256,weight_top=0,weight_dropped=0;bool weighted_now=false,weight_hybrid=false;double prior_weight=0.;
    std::unordered_map<State,std::pair<double,size_t>,Hash> weight_selected;   // board -> (weight it stands for, index in the belief)
    std::vector<float> weight_adjust;   // per board of the belief: a factor on its weight when the roots are drawn
    double truth_lift=1.;bool truth_lifted=false;
    double roots_even=0.;   // share of the sampled part of the root draw that is spread evenly over the boards
    const policy::Table* model_table=nullptr;float model_terms[4]={0.f,0.f,0.f,0.f};double model_mix=0.,model_attack=0.;float model_even=.1f;uint64_t model_nodes=0,model_attack_nodes=0;
    // The move model's probabilities of the opponent's moves at a node that has just been expanded.
    void set_model(const NodePtr& node){
        const size_t n=node->children.size();
        if(!model_table||(model_mix<=0.&&model_attack<=0.)||node->board.turn==me||n<2||n>256)return;
        const State& s=node->board;const auto& list=node->info->actions;
        policy::Context context(s,node->arrived);
        // With only the attack share set, a model is needed where the mover's king is attacked and nowhere else.
        if(model_mix<=0.&&!context.king_attacked)return;
        float z[256],v[256],base[256],best=-2.f,top=-1e30f,total=0.f,open_sum=0.f;bool blind[256];size_t blinds=0,open=0;
        for(size_t i=0;i<n;i++){
            int f[policy::SLOTS];policy::features(s,context,list[i],f);
            base[i]=model_table->score(f);blind[i]=f[policy::SLOTS-1]==policy::K0+1;   // leaves the king to men the mover cannot see
            v[i]=float(-node->children[i]->value);                                     // the mover is the opponent
            if(blind[i])blinds++;else{open_sum+=v[i];open++;}
        }
        // Attacked blind: 40% or more of the moves leave the king to unseen men. The mover's engine does not know
        // those moves lose the king, so its terms read them at the mean value of the other moves.
        const bool attack=model_attack>0.&&blinds*5>=n*2;
        if(attack){const float typical=open?open_sum/float(open):0.f;for(size_t i=0;i<n;i++)if(blind[i])v[i]=typical;}
        node->mix=float(attack?std::max(model_mix,model_attack):model_mix);
        if(node->mix<=0.f)return;
        for(size_t i=0;i<n;i++)best=std::max(best,v[i]);
        for(size_t i=0;i<n;i++){
            z[i]=base[i]+model_terms[0]*v[i]+model_terms[1]*std::min(best-v[i],.3f)
                +model_terms[2]*(v[i]>=best-1e-6f?1.f:0.f)+model_terms[3]*(v[i]>=best-.03f?1.f:0.f);
            top=std::max(top,z[i]);
        }
        for(size_t i=0;i<n;i++){z[i]=std::exp(z[i]-top);total+=z[i];}
        node->model.resize(n);
        for(size_t i=0;i<n;i++)node->model[i]=(1.f-model_even)*z[i]/total+model_even/float(n);
        model_nodes++;if(attack)model_attack_nodes++;
    }
    double truth_weight=-1.,belief_effective=0.,truth_prior_all=-1.;long truth_rank=-1;size_t truth_copies=0;
    std::vector<Root> roots;
    std::map<Identity,std::shared_ptr<Info>> infos;
    std::vector<Group> groups;
    std::shared_ptr<Info> actual,selector;
    double previous_value=infinity,hard_deadline=infinity,pmax=0.;
    std::vector<Move> root_actions;Vec root_values;size_t root_choice=0;
    Vec root_king_sample;   // per root move: share of the search's own board weight on which it leaves our king capturable
    Vec root_piece_sample;  // per root move: pawns the reply can win at once, averaged over the search's own boards by their prior
    bool piece_measure=false;
    bool piece_net=false;   // fast74: the loss is read net of what the move itself takes (see fast_eval/piece_net_install.py)
    double piece_floor=0.;  // fast75: a board's net loss below this many pawns counts as none (fast_eval/piece_floor_install.py)
    // The most the reply can win at once on this board after our move, in pawns (one exchange deep).
    static double hang_after(const State& before,Move m,bool side,bool net=false,double least=0.){
        static const double worth[6]={1.,3.,3.,5.,9.,0.},attacker[6]={0.,1.,3.,5.,9.,100.};
        try{
            const State s=apply(before,m);
            const policy::Attack theirs=policy::attack_maps(s,!side),ours=policy::attack_maps(s,side);
            double worst=0.;
            for(int p=0;p<5;p++){
                U men=s.pieces[p]&s.colors[side]&theirs.one;
                while(men){
                    const int q=pop(men);const double cheapest=attacker[theirs.lowest(q)];
                    const double loss=!(ours.one&bit(q))?worth[p]:(cheapest<worth[p]?worth[p]-cheapest:0.);
                    worst=std::max(worst,loss);
                }
            }
            if(net&&worst>0.){
                double gain=0.;const U target=bit(m.to);
                for(int p=0;p<5;p++)if(before.pieces[p]&before.colors[!side]&target)gain=worth[p];
                if(gain==0.&&(before.pieces[0]&before.colors[side]&bit(m.from))&&((m.from^m.to)&7))gain=1.;   // taken in passing
                if(m.promotion>=1&&m.promotion<=4)gain+=worth[m.promotion]-1.;   // fast76: a promotion wins the new man less the pawn
                worst=std::max(0.,worst-gain);
            }
            if(worst<least)worst=0.;
            return worst;
        }catch(const std::exception&){return 0.;}
    }
    // The same over the whole belief, by weight: every board up to the cap; above it the heaviest half of the cap
    // for certain and every k-th of the rest counted k times. Stops at the deadline with what it has.
    Vec piece_loss_shares(const Pool& belief,double deadline,size_t& scanned,size_t cap) const {
        Vec loss(root_actions.size());double total=0.;scanned=0;
        const size_t n=belief.states.size();const bool weighted=belief.weights.size()==n;
        double heavy=-1.;size_t stride=1;
        if(cap&&n>cap&&weighted){
            std::vector<float> order(belief.weights);
            std::nth_element(order.begin(),order.begin()+cap/2,order.end(),std::greater<float>());
            heavy=order[cap/2];stride=std::max<size_t>(1,(n-cap/2)/std::max<size_t>(1,cap/2));
        }else if(cap&&n>cap)stride=(n+cap-1)/cap;
        for(size_t i=0;i<n;i++){
            double w=weighted?belief.weights[i]:1.;
            if(w<=0.)continue;
            if(stride>1&&!(heavy>=0.&&w>heavy)){if(i%stride)continue;w*=double(stride);}
            if((scanned&63)==0&&now()>=deadline)break;
            const State& s=belief.states[i];total+=w;scanned++;
            for(size_t a=0;a<root_actions.size();a++)loss[a]+=w*hang_after(s,root_actions[a],me,piece_net,piece_floor);
        }
        if(total>0.)for(auto& x:loss)x/=total;
        return loss;
    }
    std::vector<Vec> root_board_values;Vec root_board_weights;   // per root move, the value the tree holds on each search board; the boards' prior weights
    // As king_loss_shares, and in the same pass the plain share of boards (each counting the same) into `counts`.
    Vec king_loss_both(const Pool& belief,double deadline,size_t& scanned,Vec& counts) const {
        Vec loss(root_actions.size());counts.assign(root_actions.size(),0.);double total=0.;scanned=0;
        const bool weighted=belief.weights.size()==belief.states.size();
        for(size_t i=0;i<belief.states.size();i++){
            if((i&1023)==0&&now()>=deadline)break;
            const double w=weighted?belief.weights[i]:1.;
            if(w<=0.)continue;
            const State& s=belief.states[i];
            policy::KingWatch watch(s,me);total+=w;scanned++;
            for(size_t a=0;a<root_actions.size();a++)if(policy::king_falls(s,watch,root_actions[a],me)){loss[a]+=w;counts[a]+=1.;}
        }
        if(total>0.)for(auto& x:loss)x/=total;
        if(scanned)for(auto& x:counts)x/=double(scanned);
        return loss;
    }
    // The same share over every compatible board, by belief weight. Stops at the deadline with what it has.
    Vec king_loss_shares(const Pool& belief,double deadline,size_t& scanned) const {
        Vec loss(root_actions.size());double total=0.;scanned=0;
        const bool weighted=belief.weights.size()==belief.states.size();
        for(size_t i=0;i<belief.states.size();i++){
            if((i&1023)==0&&now()>=deadline)break;
            const double w=weighted?belief.weights[i]:1.;
            if(w<=0.)continue;
            const State& s=belief.states[i];
            policy::KingWatch watch(s,me);total+=w;scanned++;
            for(size_t a=0;a<root_actions.size();a++)if(policy::king_falls(s,watch,root_actions[a],me))loss[a]+=w;
        }
        if(total>0.)for(auto& x:loss)x/=total;
        return loss;
    }
    // Trap exposure (FOW_KING_TRAP, see trap_install.py). For each listed root move: the weight share of the
    // boards on which the opponent can then give a check we would not see, less the largest share a single
    // reply of ours answers (we cannot tell the boards apart, the opponent picks the check). -1: not measured.
    Vec trap_exposure(const Pool& belief,const std::vector<size_t>& which,size_t limit,double deadline,size_t& scanned) const {
        Vec out(root_actions.size(),-1.);scanned=0;
        const bool weighted=belief.weights.size()==belief.states.size();
        const size_t stride=std::max<size_t>(1,limit?(belief.states.size()+limit-1)/limit:1);
        std::vector<double> answered(4096);std::vector<uint16_t> good,safe,both;std::vector<State> checks;
        for(size_t a:which){
            if(a>=root_actions.size()||now()>=deadline)break;
            std::fill(answered.begin(),answered.end(),0.);double open=0.,total=0.;size_t count=0;
            for(size_t i=0;i<belief.states.size();i+=stride){
                if((count&31)==0&&now()>=deadline)break;
                const double w=weighted?belief.weights[i]:1.;
                if(w<=0.)continue;
                const State& s=belief.states[i];
                if(!(s.colors[me]&bit(root_actions[a].from))||s.turn!=me)continue;
                total+=w;count++;
                const State after=::apply(s,root_actions[a]);
                const U king=after.pieces[5]&after.colors[me];
                if(!king||attacked(after,__builtin_ctzll(king),!me))continue;   // lost at once: the king check counts it
                checks.clear();
                ::moves(after,!me,[&](Move r){
                    State next=::apply(after,r);
                    if((next.pieces[5]&next.colors[me])&&silent_attack_on(next,me))checks.push_back(next);
                });
                if(checks.empty())continue;
                open+=w;bool first=true;good.clear();
                for(const State& c:checks){
                    safe.clear();
                    ::moves(c,me,[&](Move r){
                        const State reply=::apply(c,r);
                        const U k=reply.pieces[5]&reply.colors[me];
                        if(k&&!attacked(reply,__builtin_ctzll(k),!me))safe.push_back(uint16_t(r.from*64+r.to));
                    });
                    std::sort(safe.begin(),safe.end());
                    if(first){good=safe;first=false;}
                    else{
                        both.clear();size_t x=0,y=0;
                        while(x<good.size()&&y<safe.size()){
                            if(good[x]<safe[y])x++;else if(safe[y]<good[x])y++;else{both.push_back(good[x]);x++;y++;}
                        }
                        good.swap(both);
                    }
                    if(good.empty())break;
                }
                uint16_t last=65535;
                for(uint16_t g:good)if(g!=last){answered[g]+=w;last=g;}
            }
            if(a==which.front())scanned=count;
            if(total>0.){double best=0.;for(double x:answered)best=std::max(best,x);out[a]=std::max(0.,(open-best)/total);}
        }
        return out;
    }
    uint64_t generation=0,iterations=0,expansions=0,step=0;
    uint64_t threat_attempts=0,threat_choices=0,threat_expansions=0,threat_terminals=0;
    uint64_t threat_wins=0,threat_losses=0,threat_draws=0;
    int threat_root_ply=0,threat_max_depth=0;
    size_t carried=0,outside_actual=0,fresh_roots=0;
    // What-if test: the match runner may tell the search the true board (see prepare.py).
    std::string truth_file;double truth_share=0.,truth_mass=1.;
    // Limits on boards carried over from the previous tree (0 = none, as submitted).
    size_t roots_on_cap=0,roots_off_cap=0,dropped_on=0,dropped_off=0;double roots_off_ratio=0.;
    bool truth_known=false,truth_in_belief=false,truth_sampled=false,truth_added=false;
    State truth_board;double truth_boost=1.,truth_prior=-1.,truth_reach_share=-1.;size_t truth_groups=0;
    double truth_like_share=-1.,like_temp=.1,like_memory=.5,prior_reach=.5,prior_like=0.,selector_mix=0.,frontier_seconds=0.;
    double king_watch=1.,silent_prior=0.,silent_share=0.,silent_target=0.;size_t king_extra=0,silent_roots=0,silent_added=0;
    // Is our king attacked on this board by enemy men none of which we can see?
    // fast87 (fast_eval/shelter_install.py). Lines to this side's king on which a man it does not see could stand.
    // The square next to the king is always in its sight, so the first hidden square is at distance two or more.
    static double shelter_units(const State& s,bool side) {
        U king=s.pieces[5]&s.colors[side];if(!king)return 0.;
        const int k=__builtin_ctzll(king),f0=k%8,r0=k/8;
        const U own=s.colors[side],enemy=s.colors[!side],seen=::visible(s,side);
        // A square one of the side's pawns attacks shows any man standing on it, so unseen it is known to be empty.
        U guarded=0;for(U p=s.pieces[0]&own;p;){int from=pop(p);guarded|=pawns[side][from];}
        const U known=seen|guarded,hidden_men=enemy&~seen;
        const U line_men=s.pieces[3]|s.pieces[4],diag_men=s.pieces[2]|s.pieces[4];
        const double straight=(hidden_men&line_men)?1.:(enemy&line_men)?.4:0.;
        const double diagonal=(hidden_men&diag_men)?1.:(enemy&diag_men)?.4:0.;
        static const int dirs[8][2]={{1,0},{-1,0},{0,1},{0,-1},{1,1},{1,-1},{-1,1},{-1,-1}};
        double units=0.;
        for(int d=0;d<8;d++){
            const double kind=d<4?straight:diagonal;if(kind==0.)continue;
            int f=f0+dirs[d][0],r=r0+dirs[d][1];
            for(int step=1;f>=0&&f<8&&r>=0&&r<8;step++,f+=dirs[d][0],r+=dirs[d][1]){
                const U b=bit(r*8+f);
                if(own&b)break;
                if(!(known&b)){units+=kind*(step<=2?1.:.3);break;}
                if(enemy&b)break;
            }
        }
        if(hidden_men&s.pieces[1])units+=.15*__builtin_popcountll(knights[k]&~known&~own);
        return units;
    }
    // fast90 (fast_eval/run_install.py). This side's pawns well on their way, weighted by how far, whether they are
    // passed, blocked, and seen by the other side; scaled down while the other side still has many pieces.
    static double run_units(const State& s,bool side) {
        const U own=s.colors[side],enemy=s.colors[!side],occupied=own|enemy;
        const int points=3*__builtin_popcountll((s.pieces[1]|s.pieces[2])&enemy)+5*__builtin_popcountll(s.pieces[3]&enemy)+9*__builtin_popcountll(s.pieces[4]&enemy);
        const double phase=points<=8?1.:points>=20?0.:(20-points)/12.;
        if(phase==0.)return 0.;
        U mine=s.pieces[0]&own;
        bool any=false;
        for(U p=mine;p;){const int from=pop(p),r=from/8;if((side?r-1:6-r)>=3){any=true;break;}}
        if(!any)return 0.;
        const U their_pawns=s.pieces[0]&enemy,seen=::visible(s,!side);
        double units=0.;
        while(mine){
            const int from=pop(mine),f=from%8,r=from/8,steps=side?r-1:6-r;
            if(steps<3)continue;
            double w=steps==3?.2:steps==4?.5:1.;
            bool passed=true;
            for(U q=their_pawns;q;){const int t=pop(q),df=t%8-f;if(df>=-1&&df<=1&&(side?t/8>r:t/8<r)){passed=false;break;}}
            if(!passed)w*=.4;
            const int ahead=from+(side?8:-8);
            if(ahead>=0&&ahead<64&&(occupied&bit(ahead)))w*=.3;
            if(seen&bit(from))w*=.25;
            units+=w;
        }
        return phase*units;
    }
    bool silent_attack(const State& s) const {return silent_attack_on(s,me);}
    // Is this side's king attacked by enemy men none of which it can see?
    bool silent_attack_on(const State& s,bool victim) const {
        U king=s.pieces[5]&s.colors[victim];if(!king)return false;
        int k=__builtin_ctzll(king);U theirs=s.colors[!victim],occupied=s.occupied();
        U attackers=((pawns[victim][k]&s.pieces[0])|(knights[k]&s.pieces[1])|(kings[k]&s.pieces[5])|
                     (slides(k,occupied,true,false)&(s.pieces[2]|s.pieces[4]))|
                     (slides(k,occupied,false,true)&(s.pieces[3]|s.pieces[4])))&theirs;
        return attackers&&!(attackers&::visible(s,victim));
    }
    double leaf_silent=0.;double gadget_kl=0.;
    double fog_blend=0.;int fog_form=1;std::atomic<size_t> fog_leaves{0};   // fast92: leaf values learned from fog games
    bool slip_on=false;std::atomic<size_t> slip_made{0};   // fast91: the unanswered check keeps its chance in expanded nodes
    double leaf_blind=0.;   // fast77: charge for a reply that attacks our king unseen (see fast_eval/leaf_blind_install.py)
    // fast82 (fast_eval/mirror_install.py). Mirror boards: at an opponent's node up to mirror_count boards it cannot tell
    // from the node's own. One of our men it does not see stands one of its own moves away, on another square it
    // does not see. Each of its replies is valued on them, and its regrets weigh them beside the real board (cfr_pass).
    size_t mirror_count=0;double mirror_share=.5;int mirror_depth=3,mirror_min=1;
    std::atomic<uint64_t> mirror_nodes{0},mirror_made{0},mirror_failed{0};
    std::mutex mirror_lock;std::string mirror_error;   // fast83: the first failure of a search, for the metrics
    std::vector<std::vector<float>> mirror_values(const State& s,const std::vector<Move>& list,Evaluator& evaluator) {
        std::vector<std::vector<float>> result;
        if(s.turn==me||list.empty()||ply(s)-threat_root_ply>mirror_depth)return result;
        const bool opp=!me;const U seen=::visible(s,opp),occupied=s.occupied();
        const U marks=s.colors[opp]|(s.colors[me]&seen);   // their men, and our men they can take
        const U enemy_king=s.pieces[5]&s.colors[opp];
        struct Option {int score,from,to,kind;};std::vector<Option> options;
        auto reach=[&](int kind,int square,U occ){
            return kind==1?knights[square]:slides(square,occ,kind==2||kind==4,kind==3||kind==4);
        };
        U hidden=s.colors[me]&~seen&(s.pieces[1]|s.pieces[2]|s.pieces[3]|s.pieces[4]);
        while(hidden){
            const int from=pop(hidden),kind=s.kind(from);
            if(s.rights&bit(from))continue;   // a rook that still carries a castling right stays
            const U here=reach(kind,from,occupied)&marks;
            U steps=reach(kind,from,occupied)&~occupied&~seen;
            Option best{0,from,-1,kind};
            while(steps){
                const int to=pop(steps);
                const U changed=here^(reach(kind,to,(occupied&~bit(from))|bit(to))&marks);
                const int score=__builtin_popcountll(changed)+((changed&enemy_king)?8:0);
                if(score>best.score)best=Option{score,from,to,kind};
            }
            if(best.to>=0&&best.score>=mirror_min)options.push_back(best);
        }
        if(options.empty())return result;
        std::stable_sort(options.begin(),options.end(),[](const Option& a,const Option& b){return a.score>b.score;});
        const std::string view=observation(s,opp);
        for(auto& option:options){
            if(result.size()>=mirror_count)break;
            State mirror=s;const bool promoted=(s.promoted&bit(option.from))!=0;
            mirror.erase(option.from);mirror.put(option.to,option.kind,me,promoted);
            if(observation(mirror,opp)!=view)continue;
            auto replies=actions(mirror);
            if(replies.size()!=list.size())continue;
            bool same=true;
            for(size_t i=0;i<list.size()&&same;i++)
                same=replies[i].from==list[i].from&&replies[i].to==list[i].to&&replies[i].promotion==list[i].promotion;
            if(!same)continue;
            std::vector<State> boards;boards.reserve(list.size());
            for(auto move:list)boards.push_back(::apply(mirror,move));
            try{
                auto values=evaluator.children(mirror,list,boards,hard_deadline);
                std::vector<float> row(values.size());
                for(size_t i=0;i<values.size();i++)row[i]=float(values[i]*(me?1:-1));
                result.push_back(std::move(row));
            }catch(const Deadline&){throw;}
            catch(const std::exception& error){
                // A mirror the engine cannot value is dropped; the engine is started again if the failure stopped it.
                mirror_failed.fetch_add(1,std::memory_order_relaxed);
                {std::lock_guard<std::mutex> hold(mirror_lock);if(mirror_error.empty())mirror_error=std::string(error.what())+" @ "+to_fen(mirror);}
                evaluator.restart(hard_deadline);
            }
        }
        if(!result.empty()){
            mirror_nodes.fetch_add(1,std::memory_order_relaxed);mirror_made.fetch_add(result.size(),std::memory_order_relaxed);
        }
        return result;
    }
    std::string phase="idle";
    Search(bool side,Recall& history,std::vector<std::unique_ptr<Evaluator>>& eval,RNG& random,size_t worlds=256):
        me(side),recall(history),evaluators(eval),rng(random),min_worlds(worlds){}

    NodePtr leaf(const State& board,std::array<Hist,2> histories,std::shared_ptr<const Trail> parent={}) {
        auto node=std::make_shared<Node>();node->board=board;node->histories=histories;
        node->trail=std::make_shared<Trail>(Trail{board,parent,parent?parent->depth+1:0});
        auto result=terminal(board);
        if(!result&&repeated(node->trail))result=0.;
        node->value=result.value_or(0.)*(me?1:-1);node->terminal=result.has_value();
        if(threat_search&&!node->terminal){
            check_time(hard_deadline);node->threats=std::make_unique<ThreatNode>();
            node->threats->position=threat_position(board);
        }
        return node;
    }
    bool expand(const NodePtr& node,Evaluator& evaluator) {
        check_time(hard_deadline);
        std::vector<Move> list;std::vector<NodePtr> children;std::vector<State> boards;Vec threat_scores;
        {
            Turn guard(*this);
            if(node->terminal||!node->children.empty()||node->expanding)return false;
            if(!building&&full.load(std::memory_order_relaxed))return false;
            if(!building&&((max_nodes&&recall.links.size()+Node::live.load(std::memory_order_relaxed)>=max_nodes)||
               (max_rss_mib&&(expansions&127)==0&&resident_mib()>=max_rss_mib))){full=true;return false;}
            node->expanding=true;
        }
        try {
            double t0=now(),t1=0.;
            list=actions(node->board);
            // Build the children's boards and observation texts before taking the lock; only the
            // interning and node creation below need it.
            std::vector<std::array<std::string,3>> events;events.reserve(list.size());boards.reserve(list.size());
            for(auto move:list){
                State board=::apply(node->board,move);
                events.push_back({"a:"+uci(move),"o:"+observation(board,false),"o:"+observation(board,true)});
                boards.push_back(board);
            }
            // Interning histories is also protected; no mutable recall state
            // escapes into the engine call.
            ns_build.fetch_add(nanos(now()-t0),std::memory_order_relaxed);
            {
                Turn guard(*this);t1=now();
                for(size_t child_index=0;child_index<list.size();child_index++){
                    const State& board=boards[child_index];auto histories=node->histories;
                    histories[node->board.turn]=recall.append(histories[node->board.turn],events[child_index][0]);
                    for(bool side:{false,true})histories[side]=recall.append(histories[side],events[child_index][side?2:1]);
                    children.push_back(leaf(board,histories,node->trail));children.back()->arrived=list[child_index].to;
                    if(threat_search){
                        // Terminal values are already exact, so deeper expansion
                        // cannot improve them. Keep all their priority mass zero.
                        auto& child=children.back();
                        threat_scores.push_back(child->terminal?0.:threat_transition(node->threats->position,child->threats->position));
                    }
                }
            }
            double t2=now();ns_intern.fetch_add(nanos(t2-t1),std::memory_order_relaxed);
            auto values=evaluator.children(node->board,list,boards,hard_deadline);
            std::vector<std::vector<float>> mirrors;
            if(mirror_count>0)mirrors=mirror_values(node->board,list,evaluator);
            ns_engine.fetch_add(nanos(now()-t2),std::memory_order_relaxed);
            for(size_t i=0;i<children.size();i++)if(!children[i]->terminal){
                double leaf=values[i]*(me?1:-1);
                if(fog_blend>0.){leaf=fog_value(boards[i],me,leaf,fog_blend,fog_form,slip_on&&leaf_silent>0.);fog_leaves.fetch_add(1,std::memory_order_relaxed);}   // fast92
                if(leaf_see!=0.||leaf_hide!=0.){
                    // Information terms inside the search: squares we see minus squares the opponent sees,
                    // and our pieces the opponent sees. The engine value is perfect-information.
                    U mine=::visible(boards[i],me),theirs=::visible(boards[i],!me);
                    leaf+=leaf_see*(__builtin_popcountll(mine)-__builtin_popcountll(theirs))
                         -leaf_hide*(hide_room?1.-leaf*leaf:1.)*__builtin_popcountll(theirs&boards[i].colors[me]&(hide_pawns?~U(0):~boards[i].pieces[0]));
                    leaf=std::max(-.999,std::min(.999,leaf));
                }
                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(boards[i],!me)){leaf=std::min(.999,leaf+leaf_silent*(1.-leaf));if(slip_on){children[i]->slip=float(leaf_silent);slip_made.fetch_add(1,std::memory_order_relaxed);}}
                if(leaf_blind>0.&&node->board.turn!=me&&silent_attack_on(boards[i],me))leaf=std::max(-.999,leaf-leaf_blind*(1.+leaf));
                if(leaf_shelter>0.)leaf=std::max(-.999,leaf-leaf_shelter*(1.+leaf)*shelter_units(boards[i],me));
                if(leaf_shelter_theirs>0.)leaf=std::min(.999,leaf+leaf_shelter_theirs*(1.-leaf)*shelter_units(boards[i],!me));
                if(leaf_run>0.)leaf=std::min(.999,leaf+leaf_run*(1.-leaf)*run_units(boards[i],me));
                if(leaf_run_theirs>0.)leaf=std::max(-.999,leaf-leaf_run_theirs*(1.+leaf)*run_units(boards[i],!me));
                children[i]->value=leaf;
            }
            Turn guard(*this);double t3=now();
            Identity id{node->board.turn,node->histories[node->board.turn]};
            auto entry=infos.find(id);double sign=node->board.turn==me?1.:-1.;
            size_t best=0;
            for(size_t i=1;i<children.size();i++)if(sign*children[i]->value>sign*children[best]->value)best=i;
            if(entry==infos.end()){
                auto info=std::make_shared<Info>(id,list);info->rm=PRM(list.size(),int(best));
                entry=infos.emplace(id,std::move(info)).first;
            }else{
                auto& old=entry->second->actions;
                if(old.size()!=list.size())throw std::runtime_error("Inconsistent infoset actions");
                for(size_t i=0;i<old.size();i++)if(uci(old[i])!=uci(list[i]))throw std::runtime_error("Inconsistent infoset actions");
            }
            node->info=entry->second;node->value=children[best]->value;
            if(threat_search){
                node->threats->scores=std::move(threat_scores);
                if(!node->info->threats)node->info->threats=std::make_unique<ThreatAggregate>(list.size());
                node->info->threats->add(node->board,node->threats->scores);
            }
            node->mirrors=std::move(mirrors);
            node->fresh=true;node->children=std::move(children);set_model(node);node->expanding=false;expansions++;
            ns_publish.fetch_add(nanos(now()-t3),std::memory_order_relaxed);return true;
        }catch(...){
            Turn guard(*this);node->expanding=false;throw;
        }
    }
    WeightedRoots weighted_roots(bool gadget) const {
        WeightedRoots result;
        for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++)result.emplace_back(g.roots[i].node,g.chance[i]*(gadget?g.reach:1.));
        return result;
    }
    std::vector<Root> harvest(int target_ply,Hist actual_history) {
        if(paper_v2){
            // An opponent infoset with zero new counterfactual reach has zero gift.
            // cfr_pass only visits positive-reach branches of our own strategy.
            for(auto& entry:infos)if(entry.second->player!=me){
                auto& values=entry.second->cf_values;
                std::fill(values.begin(),values.end(),0.);
            }
        }
        cfr_pass(weighted_roots(false),!me,me,false,hard_deadline);
        Vec margins;double root_value=0.;
        for(auto& g:groups){
            double margin=-g.alt;
            for(size_t i=0;i<g.roots.size();i++)margin+=g.chance[i]*value(g.roots[i].node,hard_deadline);
            margins.push_back(margin);root_value+=g.reach*margin;
        }
        std::vector<Root> candidates;
        uint64_t visited=0;
        // How plausible is each of the opponent's moves on this very board? A softmax of the engine's
        // values for the positions they lead to, seen from the opponent's side, mixed with an even spread.
        auto plausible=[&](const NodePtr& node){
            size_t n=node->children.size();Vec result(n);double best=-infinity;
            for(auto& child:node->children)best=std::max(best,-child->value);
            double total=0.;
            for(size_t i=0;i<n;i++){result[i]=std::exp((-node->children[i]->value-best)/like_temp);total+=result[i];}
            for(auto& x:result)x=.9*x/total+.1/n;
            return result;
        };
        std::function<void(const NodePtr&,double,double,double,double)> walk=
        [&](const NodePtr& node,double reach_me,double reach_opp,double gift,double like){
            if((++visited&1023)==0)check_time(hard_deadline);
            if(ply(node->board)==target_ply){
                if(!node->terminal){
                    Root r(node);r.counter_reach=reach_me;r.opponent_reach=reach_opp;r.like=like;
                    r.gift=gift;r.alternate=value(node,hard_deadline)-gift;candidates.push_back(std::move(r));
                }return;
            }
            if(node->children.empty()||ply(node->board)>target_ply)return;
            auto& info=*node->info;double baseline=dot(info.rm.strategy,info.cf_values);
            Vec chosen;if(info.player!=me&&like_temp>0.&&reach_me>0.&&(!weighted_now||weight_hybrid))chosen=plausible(node);
            for(size_t i=0;i<node->children.size();i++){
                double p=info.rm.strategy[i];
                if(info.player==me)walk(node->children[i],reach_me*p,reach_opp,gift,like);
                else walk(node->children[i],reach_me,reach_opp*p,gift+std::max(0.,baseline-info.cf_values[i]),
                          chosen.empty()?like:like*chosen[i]*double(chosen.size()));
            }
        };
        for(size_t gi=0;gi<groups.size();gi++){
            auto& g=groups[gi];
            for(size_t i=0;i<g.roots.size();i++)
                walk(g.roots[i].node,g.chance[i],g.reach,std::max(0.,margins[gi]-root_value),(weighted_now&&!weight_hybrid)?1.:std::pow(std::max(1e-9,g.roots[i].like),like_memory));
        }
        weight_dropped=0;
        if(posterior_mode) return posterior_harvest(std::move(candidates),actual_history);
        if(weighted_now&&weight_pool){
            // Move model: the search boards are a draw from the whole belief by weight. A carried board
            // stays only if it was drawn; its plausibility is the weight it stands for (1 = an even share),
            // shared when the same board was reached along several of the opponent's histories.
            weight_select(*weight_pool,weight_roots,weight_top);
            std::unordered_map<State,size_t,Hash> copies;
            for(auto& r:candidates)if(r.node->histories[me]==actual_history&&weight_selected.count(r.node->board))copies[r.node->board]++;
            std::vector<Root> drawn;drawn.reserve(candidates.size());
            for(auto& r:candidates){
                if(r.node->histories[me]!=actual_history){drawn.push_back(std::move(r));continue;}
                auto it=weight_selected.find(r.node->board);
                if(it==weight_selected.end()){
                    // Hybrid: a carried board that was not drawn stays, on v9's terms (its engine plausibility).
                    if(weight_hybrid){r.mass=0.;drawn.push_back(std::move(r));}else weight_dropped++;
                    continue;
                }
                const double stands=it->second.first/double(copies[r.node->board]);
                if(weight_hybrid)r.mass=stands;else r.like=stands;
                drawn.push_back(std::move(r));
            }
            candidates=std::move(drawn);
        }
        dropped_on=dropped_off=0;
        // Likelihood of a carried board under the previous solution: our reach times the opponent's.
        auto weight=[](const Root& r){return r.counter_reach*r.opponent_reach;};
        auto keep_best=[&](std::vector<Root>& list,bool on_path,size_t limit){
            std::vector<size_t> chosen;
            for(size_t i=0;i<list.size();i++)if((list[i].node->histories[me]==actual_history)==on_path)chosen.push_back(i);
            if(chosen.size()<=limit)return size_t(0);
            std::nth_element(chosen.begin(),chosen.begin()+limit,chosen.end(),
                             [&](size_t a,size_t b){return weight(list[a])>weight(list[b]);});
            std::vector<bool> drop(list.size(),false);
            for(size_t k=limit;k<chosen.size();k++)drop[chosen[k]]=true;
            std::vector<Root> rest;rest.reserve(list.size()-(chosen.size()-limit));
            for(size_t i=0;i<list.size();i++)if(!drop[i])rest.push_back(std::move(list[i]));
            list=std::move(rest);return chosen.size()-limit;
        };
        if(roots_on_cap){
            if(prior_like>0.){
                // Keep the most plausible consistent boards.
                std::vector<size_t> chosen;
                for(size_t i=0;i<candidates.size();i++)if(candidates[i].node->histories[me]==actual_history)chosen.push_back(i);
                if(chosen.size()>roots_on_cap){
                    std::nth_element(chosen.begin(),chosen.begin()+roots_on_cap,chosen.end(),
                                     [&](size_t a,size_t b){return candidates[a].like>candidates[b].like;});
                    std::vector<bool> drop(candidates.size(),false);
                    for(size_t k=roots_on_cap;k<chosen.size();k++)drop[chosen[k]]=true;
                    std::vector<Root> rest;
                    for(size_t i=0;i<candidates.size();i++)if(!drop[i])rest.push_back(std::move(candidates[i]));
                    dropped_on=chosen.size()-roots_on_cap;candidates=std::move(rest);
                }
            }else dropped_on=keep_best(candidates,true,roots_on_cap);
        }
        std::unordered_set<Hist> keys;
        for(auto& r:candidates)if(r.node->histories[me]==actual_history)keys.insert(r.node->histories[!me]);
        std::vector<Root> kept;
        for(auto& r:candidates)if(keys.count(r.node->histories[!me]))kept.push_back(std::move(r));
        if(roots_off_cap||roots_off_ratio>0.){
            size_t on_count=0;for(auto& r:kept)if(r.node->histories[me]==actual_history)on_count++;
            size_t limit=roots_off_cap?roots_off_cap:SIZE_MAX;
            if(roots_off_ratio>0.)limit=std::min(limit,std::max(size_t(64),size_t(roots_off_ratio*on_count)));
            dropped_off=keep_best(kept,false,limit);
        }
        {
            // Scale so that the boards consistent with what we have seen average 1.
            double sum=0.;size_t count=0;
            for(auto& r:kept)if(r.node->histories[me]==actual_history){sum+=r.like;count++;}
            if(count&&sum>0.&&(!weighted_now||weight_hybrid))for(auto& r:kept)r.like=std::max(1e-6,std::min(1e6,r.like*count/sum));
        }
        return kept;
    }
#include "posterior_roots.inc"
#include "live.inc"
    // The search boards, drawn from the whole belief by weight. The `top` heaviest boards are taken for
    // certain and stand for their own weight. The remaining places are filled by priority sampling on the
    // rest: board i gets priority w_i/u_i, the highest are taken, and each stands for max(w_i, the first
    // priority left out), so that together they stand for all the weight not taken for certain.
    // Masses are relative to an even share of the belief.
    void weight_select(const Pool& belief,size_t count,size_t top,RNG* private_draw=nullptr){
        weight_selected.clear();
        const size_t n=belief.states.size();
        if(!n||!count)return;
        const double scale=double(n);
        auto board_weight=[&](size_t i){return (belief.weights.size()==n?double(belief.weights[i]):1./scale)*(weight_adjust.size()==n?double(weight_adjust[i]):1.);};
        const size_t k=std::min(count,n),certain=std::min(top,k);
        std::vector<std::pair<double,size_t>> keys;keys.reserve(n);
        for(size_t i=0;i<n;i++)keys.emplace_back(board_weight(i),i);
        weight_selected.reserve(2*k);
        if(certain&&certain<n)std::nth_element(keys.begin(),keys.begin()+certain,keys.end(),std::greater<>());
        for(size_t j=0;j<certain;j++)
            weight_selected.emplace(belief.states[keys[j].second],std::make_pair(std::max(1e-12,keys[j].first*scale),keys[j].second));
        if(k==certain)return;
        // A board is drawn in proportion to its size: its weight, or a mix of its weight and the mean weight.
        double even_size=0.;const double by_weight=1.-std::min(1.,std::max(0.,roots_even));
        if(by_weight<1.){
            double tail=0.;for(size_t j=certain;j<n;j++)tail+=keys[j].first;
            even_size=(1.-by_weight)*tail/double(n-certain);
        }
        auto size_of=[&](size_t i){return by_weight*board_weight(i)+even_size;};
        for(size_t j=certain;j<n;j++){
            if((j&4095)==0)check_time(hard_deadline);
            keys[j].first=(by_weight*keys[j].first+even_size)/std::max(1e-12,std::generate_canonical<double,53>(private_draw?*private_draw:rng));
        }
        const size_t drawn=k-certain;double tau=0.;
        if(n-certain>drawn){
            std::nth_element(keys.begin()+certain,keys.begin()+certain+drawn,keys.end(),std::greater<>());
            tau=keys[certain+drawn].first;
        }
        for(size_t j=certain;j<certain+drawn;j++){
            size_t i=keys[j].second;
            // It stands for its weight over its chance of being drawn, min(1, size / threshold).
            weight_selected.emplace(belief.states[i],std::make_pair(std::max(1e-12,(by_weight<1.?board_weight(i)*std::max(1.,tau/std::max(1e-300,size_of(i))):std::max(board_weight(i),tau))*scale),i));
        }
    }
    void construct(const Pool& belief,Hist history) {
        sample_seconds=0.;sample_expired=false;sample_candidates=0;sample_swaps=0;
        generation++;
        weight_pool=&belief;weighted_now=belief.weights.size()==belief.states.size()&&belief.states.size()>1;
        weight_adjust.clear();truth_lifted=false;
        if(truth_lift!=1.&&weighted_now&&!truth_file.empty()){
            // What-if only: the true board counts truth_lift times when the roots are drawn.
            std::ifstream in(truth_file);std::string fen;
            if(std::getline(in,fen)&&!fen.empty()){
                const State wanted=from_fen(fen);
                if(wanted.turn==me)for(size_t i=0;i<belief.states.size();i++){
                    const State& s=belief.states[i];
                    if(s.pieces==wanted.pieces&&s.colors==wanted.colors&&s.turn==wanted.turn){
                        weight_adjust.assign(belief.states.size(),1.f);weight_adjust[i]=float(truth_lift);truth_lifted=true;break;
                    }
                }
            }
        }
        phase="harvest";
        auto next=harvest(ply(belief.states.at(0)),history);
        phase="sample";
        std::unordered_set<State,Hash> represented;size_t in_actual=0;
        for(auto& r:next)if(r.node->histories[me]==history){represented.insert(r.node->board);in_actual++;}
        size_t goal=std::min(belief.states.size(),min_worlds);
        auto accept=[&](size_t index){return !represented.count(belief.states[index]);};
        size_t wanted=goal>in_actual?goal-in_actual:0;
        std::vector<SampledState> picked;
        if(weighted_now||posterior_mode){for(auto& entry:weight_selected)if(!represented.count(entry.first))picked.push_back({entry.second.second,entry.second.first});}
        else if(sampler_client && wanted)picked=learned_draw(belief,wanted,accept);
        else if(opponent_weights&&!opponent_weights->empty()&&wanted)
            picked=model_sample(belief.states,wanted,*opponent_weights,rng,accept,hard_deadline);
        else if(king_sampling&&wanted)
            picked=king_sample(belief.states,wanted,me,rng,accept,hard_deadline);
        else for(auto index:sample_indices(belief.states.size(),wanted,rng,accept))picked.push_back({index,1.});
        if(posterior_mode)std::sort(picked.begin(),picked.end(),[](auto& a,auto& b){return a.index<b.index;});
        carried=next.size();outside_actual=carried-in_actual;fresh_roots=picked.size();
        for(auto selected:picked){
            auto& board=belief.states[selected.index];std::array<Hist,2> h{};
            h[me]=history;h[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(board));
            Root root(leaf(board,h));root.fresh=true;root.sampling_mass=(weighted_now||posterior_mode)?1.:selected.mass;
            if(posterior_mode){root.mass=selected.mass;root.by_weight=true;}
            else if(weighted_now){if(weight_hybrid){root.mass=selected.mass;root.by_weight=true;}else root.like=selected.mass;}
            next.push_back(std::move(root));
        }
        silent_added=0;silent_share=0.;silent_target=0.;
        if(king_watch>1.){
            // Share of compatible boards on which our king is under an unseen attack, from a sample of
            // the belief; up to king_extra of them join the search boards so the search can see them.
            std::unordered_set<State,Hash> have;
            for(auto& r:next)if(r.node->histories[me]==history)have.insert(r.node->board);
            size_t scanned=0,found=0;
            for(auto index:sample_indices(belief.states.size(),std::min(belief.states.size(),size_t(4096)),rng)){
                const State& board=belief.states[index];scanned++;
                if(!silent_attack(board))continue;
                found++;
                if(silent_added>=king_extra||have.count(board))continue;
                std::array<Hist,2> h{};
                h[me]=history;h[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(board));
                Root root(leaf(board,h));root.fresh=true;root.sampling_mass=1.;next.push_back(std::move(root));
                have.insert(board);silent_added++;fresh_roots++;
            }
            silent_share=scanned?double(found)/scanned:0.;
            silent_target=king_watch*silent_share/(king_watch*silent_share+1.-silent_share);
            // Give the attack boards among the search boards that total weight, however many there are.
            double attack_sum=0.,other_sum=0.;
            for(auto& r:next)if(r.node->histories[me]==history)(silent_attack(r.node->board)?attack_sum:other_sum)+=r.like;
            if(attack_sum>0.&&other_sum>0.&&silent_target>0.&&silent_target<1.){
                double factor=silent_target*other_sum/((1.-silent_target)*attack_sum);
                for(auto& r:next)if(r.node->histories[me]==history&&silent_attack(r.node->board))r.like*=factor;
            }
        }
        truth_known=truth_in_belief=truth_sampled=truth_added=false;
        if(!truth_file.empty()){
            std::ifstream in(truth_file);std::string fen;
            if(std::getline(in,fen)&&!fen.empty()){
                const State wanted=from_fen(fen);State truth=wanted;
                auto same=[&](const State& s){return s.pieces==wanted.pieces&&s.colors==wanted.colors&&s.turn==wanted.turn;};
                if(truth.turn==me){
                    truth_known=true;truth_board=wanted;
                    // The referee's FEN and our boards differ in bookkeeping (en passant square, counters),
                    // so match on the men and take our own copy of the board when we have one.
                    for(size_t i=0;i<belief.states.size();i++){
                        if((i&4095)==0)check_time(hard_deadline);
                        if(same(belief.states[i])){
                            if(!truth_in_belief||belief.states[i].rights==wanted.rights)truth=belief.states[i];
                            truth_in_belief=true;if(belief.states[i].rights==wanted.rights)break;
                        }
                    }
                    for(auto& r:next)if(r.node->histories[me]==history&&same(r.node->board)){truth_sampled=true;break;}
                    if(!truth_sampled&&truth_share>0.&&std::generate_canonical<double,53>(rng)<truth_share){
                        std::array<Hist,2> h{};
                        h[me]=history;h[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(truth));
                        Root root(leaf(truth,h));root.fresh=true;root.sampling_mass=truth_mass;next.push_back(std::move(root));
                        truth_added=true;fresh_roots++;
                    }
                }
            }
        }
        truth_weight=-1.;truth_rank=-1;belief_effective=0.;
        if(weighted_now){
            // Diagnostics: how concentrated the weights are, and where the true board stands when it is known.
            double squares=0.,mine=-1.;
            for(size_t i=0;i<belief.states.size();i++){
                double w=belief.weights[i];squares+=w*w;
                if(truth_known&&mine<0.){
                    const State& s=belief.states[i];
                    if(s.pieces==truth_board.pieces&&s.colors==truth_board.colors&&s.turn==truth_board.turn)mine=w;
                }
            }
            belief_effective=squares>0.?1./squares:0.;
            if(mine>=0.){
                truth_weight=mine*double(belief.states.size());truth_rank=0;
                for(float w:belief.weights)truth_rank+=w>mine;
            }
        }
        scan_done=scan_added=0;
        if(scan_seconds>0.&&board_weights.size()==11&&belief.states.size()>1){
            // Scan (see prepare.py): value compatible boards that are not search boards and bring in the best-scored.
            std::unordered_set<State,Hash> have;
            for(auto& r:next)if(r.node->histories[me]==history)have.insert(r.node->board);
            std::vector<size_t> order;
            if(belief.states.size()<=scan_limit){
                order.resize(belief.states.size());std::iota(order.begin(),order.end(),size_t(0));std::shuffle(order.begin(),order.end(),rng);
            }else order=sample_indices(belief.states.size(),scan_limit,rng);
            struct Probe {Root root;double score;};
            std::vector<Probe> probes;std::mutex probe_mutex;std::atomic<size_t> cursor{0};
            const double until=std::min(hard_deadline-.05,now()+scan_seconds);
            building=true;
            std::vector<std::thread> crew;
            for(auto& e:evaluators){
                auto engine=e.get();
                crew.emplace_back([&,engine](){
                    try{
                        for(size_t k;now()<until&&(k=cursor.fetch_add(1))<order.size();){
                            const State& board=belief.states[order[k]];
                            if(have.count(board))continue;
                            NodePtr node;
                            {
                                Turn guard(*this);
                                std::array<Hist,2> h{};
                                h[me]=history;h[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(board));
                                node=leaf(board,h);
                            }
                            Root probe(node);probe.fresh=true;probe.scanned=true;
                            expand(probe.node,*engine);
                            double score=board_score(board_features(probe,0.,0.),true);
                            std::lock_guard<std::mutex> hold(probe_mutex);
                            probes.push_back({std::move(probe),score});
                        }
                    }catch(...){}       // out of time: keep what was valued
                });
            }
            for(auto& member:crew)member.join();
            building=false;
            scan_done=probes.size();
            std::sort(probes.begin(),probes.end(),[](const Probe& a,const Probe& b){return a.score>b.score;});
            size_t top=std::min(std::min(scan_top,scan_keep),probes.size());
            for(size_t k=0;k<top;k++){next.push_back(std::move(probes[k].root));scan_added++;fresh_roots++;}
            if(probes.size()>top&&scan_keep>top){
                // The rest: a sample in proportion to weight, each standing for an equal share of what was not added.
                size_t outside=belief.states.size()>have.size()?belief.states.size()-have.size():probes.size();
                double best=probes[top].score,mass=0.;
                for(size_t k=top;k<probes.size();k++)mass+=std::exp(probes[k].score-best);
                double scale=double(std::max(outside,probes.size())-top)/double(probes.size()-top);
                size_t draw_count=std::min(scan_keep-top,probes.size()-top);
                std::vector<std::pair<double,size_t>> keys;
                for(size_t k=top;k<probes.size();k++){
                    double u=std::max(std::numeric_limits<double>::min(),std::generate_canonical<double,53>(rng));
                    keys.emplace_back(probes[k].score-std::log(-std::log(u)),k);
                }
                std::partial_sort(keys.begin(),keys.begin()+draw_count,keys.end(),std::greater<>());
                double each=best+std::log(mass*scale/double(draw_count));
                for(size_t j=0;j<draw_count;j++){
                    Root& chosen=probes[keys[j].second].root;chosen.scan_score=each;chosen.scan_weighted=true;
                    next.push_back(std::move(chosen));scan_added++;fresh_roots++;
                }
            }
        }
        if(next.empty())throw std::runtime_error("Empty search root");
        roots=std::move(next);infos.clear();phase="register";
        std::vector<Hist> active{history};uint64_t visited=0;
        std::function<void(const NodePtr&)> reg=[&](const NodePtr& node){
            if((++visited&1023)==0)check_time(hard_deadline);
            active.insert(active.end(),node->histories.begin(),node->histories.end());
            if(node->children.empty())return;
            if(!threat_search)infos[node->info->identity]=node->info;
            else {
                auto [entry,inserted]=infos.emplace(node->info->identity,node->info);
                // Rebuild from the retained tree: discarded worlds lose their
                // votes, and duplicated roots/history paths do not multiply one
                // board's priority. Cached scores avoid rescanning the boards.
                if(inserted)entry->second->threats=std::make_unique<ThreatAggregate>(node->info->actions.size());
                entry->second->threats->add(node->board,node->threats->scores);
            }
            for(auto& c:node->children)reg(c);
        };
        for(auto& r:roots)reg(r.node);
        // Only carried and freshly sampled nodes survive reconstruction. This
        // removes keys belonging to discarded trees without changing recall.
        if(recall.links.size()>100000 && hard_deadline-now()>.1)
            // 50 ms as submitted for searches of about a second; a tenth of the extra time beyond that.
            recall.prune(active,std::min(hard_deadline-.02,now()+std::max(.05,.1*(hard_deadline-now()-1.))));
        phase="root-evaluation";
        building=true;
        try{
            if(evaluators.size()>1&&roots.size()>=64){
                // Many boards to value before the search starts: share them between the engines.
                std::atomic<size_t> next_root{0};std::exception_ptr failure;std::mutex failure_mutex;
                std::vector<std::thread> pool;
                for(auto& e:evaluators){
                    auto engine=e.get();
                    pool.emplace_back([&,engine](){
                        try{for(size_t i;(i=next_root.fetch_add(1))<roots.size();)expand(roots[i].node,*engine);}
                        catch(...){std::lock_guard<std::mutex> hold(failure_mutex);if(!failure)failure=std::current_exception();next_root=roots.size();}
                    });
                }
                for(auto& worker:pool)worker.join();
                if(failure)std::rethrow_exception(failure);
            }else for(auto& r:roots)expand(r.node,*evaluators[0]);
        }catch(...){building=false;throw;}
        building=false;
        actual=infos.at({me,history});
        phase="gadget";
        groups.clear();std::unordered_map<Hist,size_t> grouped;
        for(auto& r:roots){
            auto [it,added]=grouped.emplace(r.node->histories[!me],groups.size());
            if(added)groups.emplace_back();
            groups[it->second].roots.push_back(r);
        }
        Vec y,coverage,likes;
        for(auto& g:groups){
            double reach=0.,mass=0.;
            {double plaus=0.;for(auto& r:g.roots)if(r.node->histories[me]==history)plaus=std::max(plaus,r.like);likes.push_back(plaus);}
            for(auto& r:g.roots){
                g.chance.push_back(r.counter_reach);
                reach=std::max(reach,r.opponent_reach*((king_sampling||opponent_weights||sampler_client)?r.sampling_mass:1.));
            }
            for(auto& r:g.roots)mass+=r.sampling_mass;
            g.chance=normalized(std::move(g.chance));
            for(size_t i=0;i<g.roots.size();i++){
                auto& r=g.roots[i];g.alt+=g.chance[i]*r.alternate.value_or(std::min(r.node->value,previous_value));
            }
            y.push_back(reach);
            // Fresh roots each form a new opponent infoset. Correct their
            // fresh-root prior for stratification. Carried groups keep
            // their original mass (1); their reach/gift machinery is unchanged.
            coverage.push_back(mass/g.roots.size());
        }
        Vec masses(groups.size(),0.);
        if(weighted_now&&weight_hybrid)for(size_t i=0;i<groups.size();i++)for(auto& r:groups[i].roots)if(r.node->histories[me]==history){
            masses[i]=r.mass;if(r.by_weight){likes[i]=0.;y[i]=0.;}break;
        }
        {double total=0.;for(double x:masses)total+=x;if(total>0.)for(auto& x:masses)x/=total;}
        y=normalized(std::move(y));
        coverage=normalized(std::move(coverage));
        if(!board_weights.empty()){
            // Board model: the plausibility share of the prior follows the fitted score of each group's board.
            double best=-infinity;Vec scores(groups.size(),-infinity);
            for(size_t i=0;i<groups.size();i++)for(auto& r:groups[i].roots)if(r.node->histories[me]==history){
                scores[i]=r.scan_weighted?r.scan_score:board_score(board_features(r,y[i]*double(groups.size()),1.),r.scanned);best=std::max(best,scores[i]);break;
            }
            for(size_t i=0;i<groups.size();i++)likes[i]=scores[i]==-infinity?0.:std::exp(std::max(-30.,scores[i]-best));
        }
        {double total=0.;for(double x:likes)total+=x;
         for(auto& x:likes)x=total>0.?x/total:1./likes.size();}
        for(size_t i=0;i<groups.size();i++)
        {
            // Hybrid: a further share of the prior goes to the boards drawn by weight, in proportion to what each stands for.
            const double by_mass=(weighted_now&&weight_hybrid)?prior_weight:0.;
            groups[i].prior=prior_reach*y[i]+prior_like*likes[i]+by_mass*masses[i]
                +(1.-prior_reach-prior_like-by_mass)*((king_sampling||opponent_weights||sampler_client)?coverage[i]:1./groups.size());
        }
        if(posterior_mode)posterior_set_priors(history);
        silent_roots=0;silent_prior=0.;
        for(auto& g:groups)for(auto& r:g.roots)if(r.node->histories[me]==history&&silent_attack(r.node->board)){silent_roots++;silent_prior+=g.prior;break;}
        truth_prior=truth_reach_share=truth_like_share=-1.;truth_groups=groups.size();
        if(truth_known){
            for(size_t i=0;i<groups.size()&&truth_prior<0.;i++)for(auto& r:groups[i].roots){
                const State& s=r.node->board;
                if(r.node->histories[me]==history&&s.pieces==truth_board.pieces&&s.colors==truth_board.colors){
                    truth_prior=groups[i].prior;truth_reach_share=y[i];truth_like_share=likes[i];
                    if(truth_boost>1.){
                        groups[i].prior*=truth_boost;double total=0.;
                        for(auto& g:groups)total+=g.prior;
                        for(auto& g:groups)g.prior/=total;
                    }
                    break;
                }
            }
        }
        truth_prior_all=-1.;truth_copies=0;
        if(truth_known)for(auto& g:groups)for(auto& r:g.roots){
            const State& s=r.node->board;
            if(r.node->histories[me]==history&&s.pieces==truth_board.pieces&&s.colors==truth_board.colors){
                truth_prior_all=std::max(0.,truth_prior_all)+g.prior;truth_copies++;break;
            }
        }
        if(!root_log.empty()&&truth_known){
            // Training data: features of the boards consistent with what we have seen, and which one is real.
            struct Row {std::array<double,14> x;bool truth;};
            std::vector<Row> rows;
            for(size_t i=0;i<groups.size();i++)for(auto& r:groups[i].roots){
                if(r.node->histories[me]!=history)continue;
                const State& s=r.node->board;Row row{};
                row.x=board_features(r,y[i]*double(groups.size()),groups[i].prior*double(groups.size()));
                row.truth=s.pieces==truth_board.pieces&&s.colors==truth_board.colors;
                rows.push_back(row);
            }
            long truth_at=-1;
            if(rows.size()>96){
                std::mt19937_64 pick(generation*0x9e3779b97f4a7c15ULL+rows.size());
                std::vector<Row> kept;
                for(auto& row:rows)if(row.truth)kept.push_back(row);
                std::shuffle(rows.begin(),rows.end(),pick);
                for(auto& row:rows)if(!row.truth&&kept.size()<96)kept.push_back(row);
                rows.swap(kept);
            }
            for(size_t k=0;k<rows.size();k++)if(rows[k].truth){truth_at=long(k);break;}
            std::ofstream out(root_log,std::ios::app);
            out<<"{\"generation\":"<<generation<<",\"belief\":"<<belief.states.size()<<",\"groups\":"<<groups.size()
               <<",\"inBelief\":"<<(truth_in_belief?"true":"false")<<",\"truth\":"<<truth_at<<",\"x\":[";
            for(size_t k=0;k<rows.size();k++){
                out<<(k?",[":"[");
                for(size_t j=0;j<rows[k].x.size();j++)out<<(j?",":"")<<rows[k].x[j];
                out<<"]";
            }
            out<<"]";
            // A sample of compatible boards that are not search boards, with the true board if it is one of them,
            // each valued like a search board: training data for choosing boards from the belief.
            if(truth_in_belief){
                std::ostringstream scan;
                std::unordered_set<State,Hash> have;
                for(auto& r:roots)if(r.node->histories[me]==history)have.insert(r.node->board);
                std::vector<const State*> picks;const State* real=nullptr;
                std::mt19937_64 dice(generation*0x2545f4914f6cdd1dULL+belief.states.size());
                size_t stride=std::max(size_t(1),belief.states.size()/200000),others=0;
                for(size_t i=0;i<belief.states.size();i++){
                    const State& s=belief.states[i];
                    bool is_real=s.pieces==truth_board.pieces&&s.colors==truth_board.colors;
                    if(!is_real&&i%stride)continue;
                    if(have.count(s))continue;
                    if(is_real){real=&s;continue;}
                    others++;
                    if(picks.size()<48)picks.push_back(&s);
                    else{size_t j=dice()%others;if(j<48)picks[j]=&s;}
                }
                if(real)picks.push_back(real);
                building=true;
                try{
                    for(size_t k=0;k<picks.size();k++){
                        std::array<Hist,2> h{};
                        h[me]=history;h[!me]=recall.append(0,"scan:"+std::to_string(generation)+":"+to_fen(*picks[k]));
                        Root probe(leaf(*picks[k],h));probe.fresh=true;
                        expand(probe.node,*evaluators[0]);
                        auto x=board_features(probe,0.,0.);
                        scan<<(k?",[":"[");
                        for(size_t j=0;j<x.size();j++)scan<<(j?",":"")<<x[j];
                        scan<<"]";
                    }
                }catch(...){building=false;out<<"}\n";throw;}
                building=false;
                out<<",\"rest\":"<<others*stride<<",\"scanTruth\":"<<(real?long(picks.size())-1:-1)<<",\"scan\":["<<scan.str()<<"]";
            }
            out<<"}\n";
        }
        selector=std::make_shared<Info>(Identity{!me,generation},std::vector<Move>(groups.size()));
        update_reaches();
    }
    void update_reaches() {
        if(gadget_kl>0.){
            // Priced choice: reach = prior * exp(-(our averaged value in the set - the lowest) / gadget_kl), normalised.
            double low=1e9,total=0.;
            auto mean=[](const Group& g){return g.weight_sum>0.?g.value_sum/g.weight_sum:0.;};
            for(auto& g:groups)low=std::min(low,mean(g));
            for(auto& g:groups){g.reach=g.prior*std::exp(-(mean(g)-low)/gadget_kl);total+=g.reach;}
            if(total>0.)for(auto& g:groups)g.reach/=total;
            pmax=1.;
            return;
        }
        pmax=0.;for(auto& g:groups)pmax=std::max(pmax,g.enter.strategy[0]);
        for(size_t i=0;i<groups.size();i++){
            double keep=std::max(0.,pmax-selector_mix);
            auto& g=groups[i];g.reach=keep*g.prior*g.enter.strategy[0]+(1-keep)*selector->rm.strategy[i];
        }
    }
    // Caller holds the tree mutex while workers run.
    void iteration() {
        check_time(hard_deadline);
        cfr_pass(weighted_roots(true),me,me,true,hard_deadline);
        Vec enters;
        for(auto& g:groups){
            double entered=0.;for(size_t i=0;i<g.roots.size();i++)entered+=g.chance[i]*value(g.roots[i].node,hard_deadline);
            enters.push_back(entered);
        }
        cfr_pass(weighted_roots(false),!me,me,true,hard_deadline);
        Vec utilities;
        for(size_t i=0;i<groups.size();i++){
            auto& g=groups[i];g.value=enters[i];g.enter.observe({-enters[i],-g.alt});
            {const double w=double(iterations+1);g.value_sum+=w*enters[i];g.weight_sum+=w;}
            utilities.push_back(g.alt-enters[i]);
        }
        selector->utilities=utilities;selector->rm.observe(utilities);update_reaches();iterations++;
    }
    void expand_once(Evaluator& evaluator,RNG& random,std::optional<bool> explorer={}) {
        if(full.load(std::memory_order_relaxed)){
            std::this_thread::sleep_for(std::chrono::microseconds(500));return;
        }
        NodePtr node;bool biased=false;
        {
            Turn guard(*this);double walk_start=now();
            auto attempt=step++;bool exploring=explorer.value_or(attempt%2==0?me:!me);
            bool priority=threat_search&&threat_attempt(attempt);
            if(priority)threat_attempts++;
            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);
            reaches=normalized(std::move(reaches));
            Vec distribution=exploring==me?reaches:selector->exploration(&reaches);
            size_t gi=draw(distribution,random);selector->visit(gi);
            auto& g=groups[gi];node=g.roots[draw(g.chance,random)].node;
            while(!node->children.empty()){
                if(node->fresh){fresh_hits.fetch_add(1,std::memory_order_relaxed);ns_walk.fetch_add(nanos(now()-walk_start),std::memory_order_relaxed);return;}
                auto& info=*node->info;
                distribution=model_mixed(*node)?model_walk(*node,info.player==exploring):(info.player==exploring?info.exploration():info.rm.strategy);
                if(priority&&!biased&&info.player==exploring&&info.threats){
                    if(auto tactical=info.threats->distribution()){
                        double difference=0.;
                        for(size_t a=0;a<distribution.size();a++)difference+=std::abs(distribution[a]-(*tactical)[a]);
                        if(difference>1e-12){distribution=std::move(*tactical);biased=true;threat_choices++;}
                    }
                }
                size_t action=draw(distribution,random);info.visit(action);node=node->children[action];
            }
            ns_walk.fetch_add(nanos(now()-walk_start),std::memory_order_relaxed);
            if(node->terminal||node->expanding){busy_hits.fetch_add(1,std::memory_order_relaxed);return;}
        }
        if(expand(node,evaluator)&&biased){
            Turn guard(*this);threat_expansions++;
            threat_max_depth=std::max(threat_max_depth,ply(node->board)-threat_root_ply);
            for(auto& child:node->children)if(child->terminal){
                threat_terminals++;
                if(child->value>0)threat_wins++;else if(child->value<0)threat_losses++;else threat_draws++;
            }
        }
    }
    // Batched expansion (see prepare.py). Settings and counters.
    size_t batch_limit=0;double batch_factor=0.;
    std::atomic<uint64_t> batch_count{0},batch_valued{0};
    struct Pending {
        NodePtr node;std::vector<Move> list;std::vector<State> boards;
        std::vector<std::array<std::string,3>> events;Vec values;bool valued=false;
        std::vector<std::vector<float>> mirrors;
    };
    // Caller holds the tree lock. One walk from a sampled board to a position worth expanding, or nothing.
    NodePtr pick_leaf(RNG& random,bool exploring,const Vec& reaches) {
        step++;
        Vec distribution=exploring==me?reaches:selector->exploration(&reaches);
        size_t gi=draw(distribution,random);selector->visit(gi);
        auto& g=groups[gi];NodePtr node=g.roots[draw(g.chance,random)].node;
        while(!node->children.empty()){
            if(node->fresh){fresh_hits.fetch_add(1,std::memory_order_relaxed);return nullptr;}
            auto& info=*node->info;
            distribution=model_mixed(*node)?model_walk(*node,info.player==exploring):(info.player==exploring?info.exploration():info.rm.strategy);
            size_t action=draw(distribution,random);info.visit(action);node=node->children[action];
        }
        if(node->terminal||node->expanding){busy_hits.fetch_add(1,std::memory_order_relaxed);return nullptr;}
        return node;
    }
    // Caller holds the tree lock. Adds the valued positions to the tree; the others stay in the batch.
    void publish(std::vector<Pending>& batch) {
        std::vector<Pending> waiting_items;
        for(auto& item:batch){
            auto& node=item.node;
            if(!item.valued){waiting_items.push_back(std::move(item));continue;}
            if(item.list.empty()){node->expanding=false;continue;}
            std::vector<NodePtr> children;children.reserve(item.list.size());
            for(size_t i=0;i<item.list.size();i++){
                auto histories=node->histories;
                histories[node->board.turn]=recall.append(histories[node->board.turn],item.events[i][0]);
                for(bool side:{false,true})histories[side]=recall.append(histories[side],item.events[i][side?2:1]);
                children.push_back(leaf(item.boards[i],histories,node->trail));children.back()->arrived=item.list[i].to;
            }
            for(size_t i=0;i<children.size();i++)if(!children[i]->terminal){
                double worth=item.values[i]*(me?1:-1);
                if(fog_blend>0.){worth=fog_value(item.boards[i],me,worth,fog_blend,fog_form,slip_on&&leaf_silent>0.);fog_leaves.fetch_add(1,std::memory_order_relaxed);}   // fast92
                if(leaf_see!=0.||leaf_hide!=0.){
                    U mine=::visible(item.boards[i],me),theirs=::visible(item.boards[i],!me);
                    worth+=leaf_see*(__builtin_popcountll(mine)-__builtin_popcountll(theirs))
                          -leaf_hide*(hide_room?1.-worth*worth:1.)*__builtin_popcountll(theirs&item.boards[i].colors[me]&(hide_pawns?~U(0):~item.boards[i].pieces[0]));
                    worth=std::max(-.999,std::min(.999,worth));
                }
                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(item.boards[i],!me)){worth=std::min(.999,worth+leaf_silent*(1.-worth));if(slip_on){children[i]->slip=float(leaf_silent);slip_made.fetch_add(1,std::memory_order_relaxed);}}
                if(leaf_blind>0.&&node->board.turn!=me&&silent_attack_on(item.boards[i],me))worth=std::max(-.999,worth-leaf_blind*(1.+worth));
                if(leaf_shelter>0.)worth=std::max(-.999,worth-leaf_shelter*(1.+worth)*shelter_units(item.boards[i],me));
                if(leaf_shelter_theirs>0.)worth=std::min(.999,worth+leaf_shelter_theirs*(1.-worth)*shelter_units(item.boards[i],!me));
                if(leaf_run>0.)worth=std::min(.999,worth+leaf_run*(1.-worth)*run_units(item.boards[i],me));
                if(leaf_run_theirs>0.)worth=std::max(-.999,worth-leaf_run_theirs*(1.+worth)*run_units(item.boards[i],!me));
                children[i]->value=worth;
            }
            Identity id{node->board.turn,node->histories[node->board.turn]};
            auto entry=infos.find(id);double sign=node->board.turn==me?1.:-1.;
            size_t best=0;
            for(size_t i=1;i<children.size();i++)if(sign*children[i]->value>sign*children[best]->value)best=i;
            if(entry==infos.end()){
                auto info=std::make_shared<Info>(id,item.list);info->rm=PRM(item.list.size(),int(best));
                entry=infos.emplace(id,std::move(info)).first;
            }else{
                auto& old=entry->second->actions;
                if(old.size()!=item.list.size())throw std::runtime_error("Inconsistent infoset actions");
                for(size_t i=0;i<old.size();i++)if(uci(old[i])!=uci(item.list[i]))throw std::runtime_error("Inconsistent infoset actions");
            }
            node->info=entry->second;node->value=children[best]->value;
            node->mirrors=std::move(item.mirrors);
            node->fresh=true;node->children=std::move(children);set_model(node);node->expanding=false;expansions++;
        }
        batch=std::move(waiting_items);
    }
    // One expansion worker's whole loop in batched mode. The worker keeps a buffer of picked positions.
    // It must have the lock only when the buffer has nothing left to value; otherwise it hands over
    // finished positions and refills the buffer whenever the lock happens to be free.
    void expand_many(Evaluator& evaluator,RNG& random,std::array<uint64_t,2>& attempts) {
        std::vector<Pending> batch;bool exploring=me;size_t next=0,ready=0;
        std::unique_lock<std::mutex> hold(mutex,std::defer_lock);
        try{
            while(!stop&&growing.load(std::memory_order_relaxed)){
                check_time(hard_deadline);
                if(next>=batch.size()){
                    double asked=now();waiting.fetch_add(1);hold.lock();waiting.fetch_sub(1);
                    ns_lock.fetch_add(nanos(now()-asked),std::memory_order_relaxed);
                }else if(ready>=std::max(size_t(2),batch_limit/4))hold.try_lock();
                if(hold.owns_lock()){
                    double held=now();
                    publish(batch);next=0;ready=0;
                    bool closed=full.load(std::memory_order_relaxed);
                    if(!closed&&((max_nodes&&recall.links.size()+Node::live.load(std::memory_order_relaxed)>=max_nodes)||
                                 (max_rss_mib&&resident_mib()>=max_rss_mib))){full=true;closed=true;}
                    if(!closed){
                        size_t want=batch_limit;
                        if(batch_factor>0.){
                            uint64_t done=batch_valued.load(std::memory_order_relaxed);
                            double each=done>20?ns_engine.load(std::memory_order_relaxed)*1e-9/done:4e-4;
                            want=std::max(size_t(2),std::min(batch_limit,size_t(batch_factor*last_pass_seconds/each)+1));
                        }
                        Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);
                        reaches=normalized(std::move(reaches));
                        size_t before=batch.size();
                        for(size_t tries=0;tries<2*want&&batch.size()<want;tries++){
                            attempts[exploring==me?0:1]++;
                            if(auto node=pick_leaf(random,exploring,reaches)){
                                node->expanding=true;batch.emplace_back();batch.back().node=std::move(node);
                            }
                            exploring=!exploring;
                        }
                        if(batch.size()>before)batch_count.fetch_add(1,std::memory_order_relaxed);
                    }
                    ns_publish.fetch_add(nanos(now()-held),std::memory_order_relaxed);
                    hold.unlock();
                }
                if(next>=batch.size()){std::this_thread::sleep_for(std::chrono::microseconds(200));continue;}
                auto& item=batch[next++];
                double t0=now();
                item.list=actions(item.node->board);
                item.events.reserve(item.list.size());item.boards.reserve(item.list.size());
                for(auto move:item.list){
                    State board=::apply(item.node->board,move);
                    item.events.push_back({"a:"+uci(move),"o:"+observation(board,false),"o:"+observation(board,true)});
                    item.boards.push_back(board);
                }
                double t1=now();ns_build.fetch_add(nanos(t1-t0),std::memory_order_relaxed);
                item.values=evaluator.children(item.node->board,item.list,item.boards,hard_deadline);
                if(mirror_count>0)item.mirrors=mirror_values(item.node->board,item.list,evaluator);
                ns_engine.fetch_add(nanos(now()-t1),std::memory_order_relaxed);
                item.valued=true;ready++;batch_valued.fetch_add(1,std::memory_order_relaxed);
            }
            hold.lock();publish(batch);
            for(auto& item:batch)item.node->expanding=false;
            hold.unlock();
        }catch(...){
            if(!hold.owns_lock())hold.lock();
            for(auto& item:batch)item.node->expanding=false;
            hold.unlock();throw;
        }
    }
    std::pair<Move,Metrics> solve(const Pool& belief,Hist history,double seconds=1.,int rounds=0,
                                 bool parallel=true,double deadline=infinity) {
        hard_deadline=deadline;double start=now();auto bi=iterations,be=expansions;
        auto bta=threat_attempts,btc=threat_choices,bte=threat_expansions,btt=threat_terminals;
        auto btw=threat_wins,btl=threat_losses,btd=threat_draws;
        threat_root_ply=ply(belief.states.at(0));threat_max_depth=0;
        construct(belief,history);phase="solve";double constructed=now();
        const uint64_t root_expansions=expansions-be;
        for(auto* counter:{&ns_lock,&ns_engine,&ns_build,&ns_intern,&ns_publish,&ns_walk,&fresh_hits,&busy_hits,&batch_count,&batch_valued})counter->store(0);
        pass_total=pause_total=0.;step=0;stop=false;worker_error=nullptr;full=false;
        tree_mirror_weight=mirror_count>0?mirror_share/std::max(1e-6,1.-mirror_share):0.;mirror_nodes=0;mirror_made=0;mirror_failed=0;
        {std::lock_guard<std::mutex> hold(mirror_lock);mirror_error.clear();}
        growing=true;stopped_early=false;size_t top_action=SIZE_MAX,top_changes=0;double top_since=constructed;
        Vec held;double held_from=constructed,held_mark=constructed;
        Vec mean;      // root strategy integrated over the second half of the search
        // With budget_from_start the allowance covers set-up as well, keeping at least 40% for the search.
        if(budget_from_start&&!rounds)seconds=std::max(.4*seconds,seconds-(constructed-start));
        if(sampler_client)seconds=std::max(.001,seconds-sample_seconds);
        double loop_end=std::min(constructed+seconds,deadline),half=constructed+seconds/2;
        int completed=0;std::vector<bool> stable;bool seen=false;
        auto record_support=[&](){
            if(rounds?completed>=rounds/2.:now()>=half){
                if(!seen){stable.assign(actual->actions.size(),true);seen=true;}
                for(size_t i=0;i<stable.size();i++)stable[i]=stable[i]&&actual->rm.strategy[i]>0;
            }
        };
        std::vector<std::array<uint64_t,2>> worker_attempts(evaluators.size(),{0,0});
        std::vector<std::thread> workers;
        auto join=[&](){stop=true;for(auto& t:workers)if(t.joinable())t.join();};
        try{
            if(parallel&&!rounds){
                for(auto& e:evaluators){
                    auto engine=e.get();auto seed=rng();
                    size_t worker=workers.size();
                    workers.emplace_back([&,engine,seed,worker](){
                        RNG random(seed);bool exploring=me;
                        try{while(!stop&&growing.load(std::memory_order_relaxed)){
                            if(batch_limit>0&&paper_v2&&!threat_search){
                                expand_many(*engine,random,worker_attempts[worker]);
                            }else if(paper_v2){
                                worker_attempts[worker][exploring==me?0:1]++;
                                expand_once(*engine,random,exploring);
                                exploring=!exploring;
                            }else expand_once(*engine,random);
                        }}
                        catch(const Deadline&){stop=true;}
                        catch(...){Turn guard(*this);worker_error=std::current_exception();stop=true;}
                    });
                }
            }
            while(completed==0||(rounds?completed<rounds:now()<loop_end)){
                {
                    std::lock_guard<std::mutex> guard(mutex);
                    if(worker_error)std::rethrow_exception(worker_error);
                    {double pass_start=now();
                     try{iteration();}catch(const Deadline&){break;}
                     last_pass_seconds=now()-pass_start;pass_total+=last_pass_seconds;}
                    completed++;record_support();
                    if(!rounds){
                        double t=now(),elapsed=t-constructed;
                        // Grow first, then solve: the last share of the search only refines the strategy.
                        if(growing&&t>=loop_end-solve_tail*seconds)growing=false;
                        {
                            // When did the preferred move last change? Reported for every search.
                            auto& policy=actual->rm.strategy;
                            size_t top=size_t(std::max_element(policy.begin(),policy.end())-policy.begin());
                            if(top!=top_action){if(top_action!=SIZE_MAX)top_changes++;top_action=top;top_since=t;}
                            // Time each move spends as the preferred move over the second half of the search.
                            if(held.size()!=policy.size()){held.assign(policy.size(),0.);held_from=t;}
                            if(mean.size()!=policy.size())mean.assign(policy.size(),0.);
                            if(elapsed>=.5*(loop_end-constructed)){
                                double span=t-std::max(held_from,held_mark);held[top]+=span;
                                for(size_t a=0;a<policy.size();a++)mean[a]+=span*policy[a];
                            }
                            held_mark=t;
                            // Think until stable: stop growing once the preferred move has held long enough.
                            if(adaptive_base>0.&&growing&&elapsed>=adaptive_base&&t-top_since>=adaptive_hold*elapsed){
                                growing=false;stopped_early=true;loop_end=std::min(loop_end,t+solve_tail*elapsed);
                            }
                        }
                    }
                }
                if(workers.empty()){
                    expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);
                }else if(expand_pause>0.&&growing.load(std::memory_order_relaxed)){
                    // Submitted v7 re-takes the lock at once, so its two expansion workers get about 40
                    // attempts a second between them. Wait while a worker is queued, then stay out a while.
                    double pause_start=now(),until=pause_start+std::min(expand_pause_cap,std::max(.0001,expand_pause*last_pass_seconds));
                    do{std::this_thread::sleep_for(std::chrono::microseconds(40));}
                    while((waiting.load()>0||now()<until)&&now()<loop_end&&!stop);
                    pause_total+=now()-pause_start;
                }else std::this_thread::yield();
            }
            join();
            if(worker_error)std::rethrow_exception(worker_error);
        }catch(...){join();throw;}
        phase="settle";double settle_end=std::min(now()+std::min(seconds,now()-constructed)*.1,deadline);
        for(int i=0;i<(rounds?10:100000);i++){
            if(now()>=deadline)break;
            try{iteration();}catch(const Deadline&){break;}
            record_support();if(!rounds&&now()>=settle_end)break;
        }
        if(!seen)stable.assign(actual->actions.size(),false);
        phase="final-policy";
        Vec played=purified(actual->rm.strategy,stable,pmax==0.);
        size_t choice=pmax==0.?draw(played,rng):size_t(std::max_element(played.begin(),played.end())-played.begin());
        // The last iterate can flip between moves many times in one search. Optionally play the move
        // that was preferred for the longest over the second half instead of the one on top at the end.
        size_t longest=choice;bool held_differs=false;
        if(pmax!=0.&&held.size()==played.size()&&*std::max_element(held.begin(),held.end())>0.){
            longest=size_t(std::max_element(held.begin(),held.end())-held.begin());held_differs=longest!=choice;
            if(hold_choice)choice=longest;
        }
        const size_t last_choice=choice;size_t mean_choice=choice;double mean_share=0.;
        if(pmax!=0.&&mean.size()==played.size()){
            double total=0.;for(double x:mean)total+=x;
            if(total>0.){
                mean_choice=size_t(std::max_element(mean.begin(),mean.end())-mean.begin());mean_share=mean[mean_choice]/total;
                if(final_rule==1)choice=mean_choice;
                else if(final_rule==2){
                    Vec kept(mean.size());double kept_total=0.;
                    for(size_t a=0;a<mean.size();a++)if(mean[a]/total>=final_floor){kept[a]=mean[a];kept_total+=mean[a];}
                    if(kept_total>0.){for(auto& x:kept)x/=kept_total;choice=draw(kept,rng);}else choice=mean_choice;
                }
            }
        }
        // Frontier (see prepare.py): make every tracked board's replies to the chosen move available next turn.
        size_t frontier_open=0;std::atomic<size_t> frontier_done{0};
        if(frontier_seconds>0.&&!rounds){
            std::vector<std::pair<double,NodePtr>> open;
            for(auto& g:groups)for(auto& r:g.roots){
                if(r.node->histories[me]!=history||r.node->children.size()<=choice)continue;
                auto& reply=r.node->children[choice];
                if(!reply->terminal&&reply->children.empty())open.emplace_back(g.prior,reply);
            }
            std::sort(open.begin(),open.end(),[](const std::pair<double,NodePtr>& a,const std::pair<double,NodePtr>& b){return a.first>b.first;});
            frontier_open=open.size();
            const double until=std::min(deadline-.05,now()+frontier_seconds);
            std::atomic<size_t> next_open{0};std::vector<std::thread> crew;
            for(auto& e:evaluators){
                auto engine=e.get();
                crew.emplace_back([&,engine](){
                    try{
                        for(size_t i;now()<until&&(i=next_open.fetch_add(1))<open.size();)
                            if(expand(open[i].second,*engine))frontier_done.fetch_add(1);
                    }catch(...){}       // out of time or memory: the frontier is optional
                });
            }
            for(auto& member:crew)member.join();
        }
        WeightedRoots weighted;Vec weights;size_t actual_count=0;
        for(auto& r:roots)actual_count+=r.node->histories[me]==history;
        for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++)if(g.roots[i].node->histories[me]==history){
            weighted.emplace_back(g.roots[i].node,g.reach*g.chance[i]);weights.push_back(g.reach*g.chance[i]);
        }
        weights=normalized(std::move(weights));previous_value=0.;
        for(size_t i=0;i<weighted.size();i++)previous_value+=weights[i]*value(weighted[i].first,hard_deadline);
        if(!root_log.empty()&&truth_known){
            // Training data, end of search: the same boards with the value the search itself reached for each.
            std::ofstream out(root_log,std::ios::app);std::ostringstream body;long truth_at=-1;size_t count=0;
            try{
                for(auto& g:groups)for(auto& r:g.roots){
                    if(count>=400||r.node->histories[me]!=history)continue;
                    auto x=board_features(r,0.,0.);
                    double searched=value(r.node,hard_deadline);
                    const State& s=r.node->board;
                    if(s.pieces==truth_board.pieces&&s.colors==truth_board.colors)truth_at=long(count);
                    body<<(count?",[":"[");
                    for(size_t j=0;j<x.size();j++)body<<(j?",":"")<<x[j];
                    body<<","<<searched<<","<<(r.scanned?1:0)<<","<<g.reach*double(groups.size())<<"]";count++;
                }
                out<<"{\"final\":true,\"generation\":"<<generation<<",\"belief\":"<<belief.states.size()<<",\"truth\":"<<truth_at<<",\"x\":["<<body.str()<<"]}\n";
            }catch(const Deadline&){}
        }
        root_board_values.assign(actual->actions.size(),Vec());root_board_weights.clear();
        {
            double total=0.;
            for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++){
                const auto& node=g.roots[i].node;
                if(node->histories[me]!=history||node->children.size()!=actual->actions.size()||i>=g.chance.size())continue;
                const double w=g.prior*g.chance[i];
                root_board_weights.push_back(w);total+=w;
                for(size_t a=0;a<actual->actions.size();a++)root_board_values[a].push_back(node->children[a]->value);
            }
            if(total>0.)for(auto& w:root_board_weights)w/=total;
        }
        root_king_sample.assign(actual->actions.size(),0.);
        for(size_t i=0;i<weighted.size();i++){
            const State& s=weighted[i].first->board;policy::KingWatch watch(s,me);
            for(size_t a=0;a<actual->actions.size();a++)if(policy::king_falls(s,watch,actual->actions[a],me))root_king_sample[a]+=weights[i];
        }
        root_piece_sample.clear();
        if(piece_measure){
            root_piece_sample.assign(actual->actions.size(),0.);double piece_total=0.;
            for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++){
                const auto& node=g.roots[i].node;
                if(node->histories[me]!=history||i>=g.chance.size())continue;
                const double w=g.prior*g.chance[i];piece_total+=w;
                for(size_t a=0;a<actual->actions.size();a++)root_piece_sample[a]+=w*hang_after(node->board,actual->actions[a],me,piece_net,piece_floor);
            }
            if(piece_total>0.)for(auto& x:root_piece_sample)x/=piece_total;else root_piece_sample.clear();
        }
        Metrics m;m.text("implementation","cpp");
        if(paper_v2){
            m.flag("paperV2",true);
            for(size_t i=0;i<worker_attempts.size();i++){
                auto label="worker"+std::to_string(i);
                m.set(label+"Own",worker_attempts[i][0]);
                m.set(label+"Opponent",worker_attempts[i][1]);
            }
        }
        if(posterior_mode)posterior_metrics(m);
        m.set("positions",belief.states.size());m.set("rootWorlds",actual_count);m.set("carriedWorlds",carried);
        m.set("offPathWorlds",outside_actual);m.set("freshWorlds",fresh_roots);m.set("infosets",infos.size());
        if(mirror_count>0){m.set("mirrorNodes",mirror_nodes.load());m.set("mirrorBoards",mirror_made.load());m.set("mirrorFailed",mirror_failed.load());
            std::lock_guard<std::mutex> hold(mirror_lock);if(!mirror_error.empty())m.text("mirrorError",mirror_error);}
        m.set("iterations",iterations-bi);m.set("expansions",expansions-be);
        m.set("constructionSeconds",constructed-start);m.set("searchSeconds",now()-start);m.set("pmax",pmax);
        m.set("recallEntries",recall.links.size());m.set("treeNodes",Node::live.load());
        m.flag("growthStopped",full.load());m.set("residentMiB",resident_mib());m.flag("stoppedEarly",stopped_early);
        m.set("topChanges",top_changes);m.set("topStableAt",top_since-constructed);m.set("loopSeconds",now()-constructed);
        m.flag("heldDiffers",held_differs);
        m.text("lastMove",uci(actual->actions.at(last_choice)));m.text("meanMove",uci(actual->actions.at(mean_choice)));
        m.text("heldMove",uci(actual->actions.at(longest)));m.set("meanShare",mean_share);m.set("lastShare",actual->rm.strategy.at(last_choice));
        m.set("sampleCandidates",sample_candidates); m.set("tacticalSwaps",sample_swaps);
        m.set("droppedOnPath",dropped_on);m.set("droppedOffPath",dropped_off);
        m.set("frontierOpen",frontier_open);m.set("frontierExpanded",frontier_done.load());
        if(slip_on)m.set("slipNodes",slip_made.load());
        if(fog_blend>0.)m.set("fogLeaves",fog_leaves.load());
        m.set("scanned",scan_done);m.set("scanAdded",scan_added);
        m.flag("truthLifted",truth_lifted);m.set("rootsEven",roots_even);m.set("modelMix",model_mix);m.set("modelCut",tree_model_cut);m.set("modelNodes",double(model_nodes));m.set("modelAttack",model_attack);m.set("modelAttackNodes",double(model_attack_nodes));m.flag("weightedBelief",weighted_now);m.set("truthBeliefLift",truth_weight);m.set("truthBeliefRank",double(truth_rank));
        m.set("beliefEffective",belief_effective);m.set("weightDropped",weight_dropped);
        m.set("truthPriorAll",truth_prior_all);m.set("truthCopies",truth_copies);
        m.set("silentRoots",silent_roots);m.set("silentPrior",silent_prior);m.set("silentAdded",silent_added);
        m.set("silentShare",silent_share);m.set("silentTarget",silent_target);
        m.set("rootExpansions",root_expansions);m.set("loopExpansions",expansions-be-root_expansions);
        m.set("workerLockWait",ns_lock.load()*1e-9);m.set("workerEngine",ns_engine.load()*1e-9);
        m.set("workerBuild",ns_build.load()*1e-9);m.set("workerIntern",ns_intern.load()*1e-9);
        m.set("workerPublish",ns_publish.load()*1e-9);m.set("workerWalk",ns_walk.load()*1e-9);
        m.set("freshHits",fresh_hits.load());m.set("busyHits",busy_hits.load());
        m.set("batches",batch_count.load());m.set("batchLimit",batch_limit);
        m.set("solverPassSeconds",pass_total);m.set("solverPauseSeconds",pause_total);
        if(truth_known){m.set("truthPrior",truth_prior);m.set("truthReachShare",truth_reach_share);m.set("truthLikeShare",truth_like_share);m.set("truthGroups",truth_groups);}
        if(truth_known){m.flag("truthInBelief",truth_in_belief);m.flag("truthSampled",truth_sampled);m.flag("truthAdded",truth_added);}
        m.set("samplerSeconds",sample_seconds); m.flag("samplerExpired",sample_expired); m.flag("tacticalEnabled",tactical_enabled);
        if(king_sampling)m.text("rootSampling","king");
        if(opponent_weights)m.text("rootSampling","opponent-mixture");
        if(threat_search){
            m.flag("threatSearch",true);m.set("threatPriorityAttempts",threat_attempts-bta);
            m.set("threatPriorityChoices",threat_choices-btc);m.set("threatPriorityExpansions",threat_expansions-bte);
            m.set("threatPriorityTerminalChildren",threat_terminals-btt);
            m.set("threatPriorityWinningTerminalChildren",threat_wins-btw);
            m.set("threatPriorityLosingTerminalChildren",threat_losses-btl);
            m.set("threatPriorityDrawTerminalChildren",threat_draws-btd);
            m.set("threatPriorityMaxExpansionDepth",threat_max_depth);
        }
        m.set("mixedActions",std::count_if(played.begin(),played.end(),[](double p){return p>0;}));
        Metrics strategy;for(size_t i=0;i<played.size();i++)if(played[i]>0)strategy.set(uci(actual->actions[i]),played[i]);
        root_actions=actual->actions;root_values=actual->utilities;root_choice=choice;
        root_mean.assign(actual->actions.size(),0.);
        {double total=0.;for(double x:mean)total+=x;
         if(pmax!=0.&&mean.size()==root_mean.size()&&total>0.)for(size_t a=0;a<mean.size();a++)root_mean[a]=mean[a]/total;
         else root_mean.at(choice)=1.;}
        m.fields["strategy"]=strategy.json();return {actual->actions.at(choice),m};
    }
};
}
