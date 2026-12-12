// Research worker. Only the supervisor can commit a move to the referee.
#include "belief.cpp"
#include "adaptive.hpp"
#include "decision_layer.hpp"

using namespace obscuro;
int main(int argc,char** argv) {
    try {
        if(argc!=6)throw std::runtime_error("role side seed engine fixed-rounds required");
        initialize();std::string role=argv[1];
        bool side=std::string(argv[2])=="w";
        Options opt;opt.seed=std::stoull(argv[3]);opt.engine=argv[4];opt.rounds=std::stoi(argv[5]);
        opt.paper_v2=true;opt.worlds=256;opt.capacity=4000000;opt.overflow_sample=262144;
        opt.parallel=!opt.rounds;opt.deep_reserve=role=="candidate";
        std::unique_ptr<PlacementClient> model;
        const char* mode=std::getenv("FOW_TACTICAL32");
        auto setting=[](const char* name,double fallback){const char* text=std::getenv(name);return text?std::stod(text):fallback;};
        LayerOptions layer;layer.enabled=setting("FOW_LAYER",0.)>0.;
        layer.king_scale=setting("FOW_LAYER_KING",1.);layer.attack_scale=setting("FOW_LAYER_ATTACK",1.);
        layer.hang_scale=setting("FOW_LAYER_HANG",1.);layer.gap=setting("FOW_LAYER_GAP",.02);
        layer.expose_scale=setting("FOW_LAYER_EXPOSE",0.);
        layer.see_scale=setting("FOW_LAYER_SEE",0.);layer.see_turns=size_t(setting("FOW_LAYER_SEE_TURNS",0.));
        layer.hide_scale=setting("FOW_LAYER_HIDE",0.);layer.hide_turns=size_t(setting("FOW_LAYER_HIDE_TURNS",0.));
        const double search_cap=setting("FOW_SEARCH_CAP",1.),early_cap=setting("FOW_SEARCH_CAP_EARLY",search_cap);
        const double mid_cap=setting("FOW_SEARCH_CAP_MID",search_cap);
        const size_t early_turns=size_t(setting("FOW_SEARCH_EARLY_TURNS",0.)),mid_turns=size_t(setting("FOW_SEARCH_MID_TURNS",0.));
        const size_t roots_early=size_t(setting("FOW_ROOTS_EARLY",0.)),roots_mid=size_t(setting("FOW_ROOTS_MID",0.));
        const double expand_pause=setting("FOW_EXPAND_PAUSE",0.);
        const size_t max_nodes=size_t(setting("FOW_MAX_NODES",0.)),max_rss_mib=size_t(setting("FOW_MAX_RSS_MIB",0.));
        const double leaf_see=setting("FOW_LEAF_SEE",0.),leaf_hide=setting("FOW_LEAF_HIDE",0.);
        // fast84 (fast_eval/leaf_hide_install.py): FOW_LEAF_HIDE_AFTER=n applies the hide term only from our move n+1 on;
        // FOW_LEAF_HIDE_PAWNS=0 leaves pawns out of its count; FOW_LEAF_HIDE_ROOM=1 scales the charge by 1 - value^2.
        const size_t hide_after=size_t(setting("FOW_LEAF_HIDE_AFTER",0.));
        // fast85 (fast_eval/see_gate_install.py): FOW_LEAF_SEE_AFTER=n applies the see term only from our move n+1 on.
        const size_t see_after=size_t(setting("FOW_LEAF_SEE_AFTER",0.));
        // fast87 (fast_eval/shelter_install.py): price per open line at our king inside the search, credit per open
        // line at theirs, both only from our move FOW_LEAF_SHELTER_AFTER+1 on.
        const double leaf_shelter=setting("FOW_LEAF_SHELTER",0.),leaf_shelter_theirs=setting("FOW_LEAF_SHELTER_THEIRS",0.);
        const size_t shelter_after=size_t(setting("FOW_LEAF_SHELTER_AFTER",0.));
        // fast90 (fast_eval/run_install.py): credit for our advanced pawns the opponent does not see, price on theirs.
        const double leaf_run=setting("FOW_LEAF_RUN",0.),leaf_run_theirs=setting("FOW_LEAF_RUN_THEIRS",0.);
        const bool hide_pawns=setting("FOW_LEAF_HIDE_PAWNS",1.)!=0.,hide_room=setting("FOW_LEAF_HIDE_ROOM",0.)!=0.;
        const double pause_cap=setting("FOW_EXPAND_PAUSE_CAP",.005),solve_tail=setting("FOW_SOLVE_TAIL",0.);
        const double adaptive_base=setting("FOW_ADAPTIVE_BASE",0.),adaptive_hold=setting("FOW_ADAPTIVE_HOLD",.4);
        // Clock guard for long searches: above the one-second base, a search may use at most
        // (bank - FOW_CLOCK_RESERVE) / FOW_CLOCK_SHARE seconds, so long thinking stops as the bank drains.
        const double clock_reserve=setting("FOW_CLOCK_RESERVE",0.),clock_share=setting("FOW_CLOCK_SHARE",0.);
        const bool budget_from_start=setting("FOW_BUDGET_FROM_START",0.)>0.,hold_choice=setting("FOW_HOLD_CHOICE",0.)>0.;
        const char* truth_text=std::getenv("FOW_TRUTH_FILE");const std::string truth_file=truth_text?truth_text:"";
        const double truth_share=setting("FOW_TRUTH_SHARE",0.),truth_mass=setting("FOW_TRUTH_MASS",1.);
        const size_t roots_on_cap=size_t(setting("FOW_ROOTS_ON_CAP",0.)),roots_off_cap=size_t(setting("FOW_ROOTS_OFF_CAP",0.));
        const double roots_off_ratio=setting("FOW_ROOTS_OFF_RATIO",0.);
        const double truth_boost=setting("FOW_TRUTH_BOOST",1.);
        const double truth_lift=setting("FOW_TRUTH_LIFT",1.);
        const double roots_even=setting("FOW_ROOTS_EVEN",0.);
        const double model_mix=std::min(1.,std::max(0.,setting("FOW_MODEL_MIX",0.)));
        const double model_cut=std::max(0.,setting("FOW_MODEL_CUT",.05));
        const double model_attack=std::min(1.,std::max(0.,setting("FOW_MODEL_ATTACK",0.)));
        const double attack_from=setting("FOW_MODEL_ATTACK_FROM",0.),attack_full=setting("FOW_MODEL_ATTACK_FULL",0.);
        const double like_temp=setting("FOW_LIKE_TEMP",.1),like_memory=setting("FOW_LIKE_MEMORY",.5);
        const size_t belief_threads=size_t(setting("FOW_BELIEF_THREADS",0.));const double belief_rate=setting("FOW_BELIEF_RATE",0.);
        const bool belief_verify=setting("FOW_BELIEF_VERIFY",0.)>0.;
        const bool belief_repair=setting("FOW_BELIEF_REPAIR",0.)>0.;
        const double prior_reach=setting("FOW_PRIOR_REACH",.5),prior_like=setting("FOW_PRIOR_LIKE",0.);
        const double selector_mix=setting("FOW_SELECTOR_MIX",0.);
        const double frontier_seconds=setting("FOW_FRONTIER",0.);
        const double king_watch=setting("FOW_KING_WATCH",1.);const size_t king_extra=size_t(setting("FOW_KING_EXTRA",0.));
        const double leaf_silent=setting("FOW_LEAF_SILENT",0.);
        // fast91 (fast_eval/slip_install.py): with FOW_SLIP=1 a node where the opponent must answer an attack on its
        // king that it cannot see is worth FOW_LEAF_SILENT of a won game plus the rest of its replies, expanded or not.
        // The chance rises with the game: none before our move FOW_SLIP_FROM (8), all of it from FOW_SLIP_FULL (24).
        const bool slip_on=setting("FOW_SLIP",0.)>0.;
        // fast92 (fast_eval/fogvalue_install.py): share of a leaf's value taken from the fit to fog games' results; form 2
        // is the fit without fog terms.
        const double fog_blend=std::max(0.,std::min(1.,setting("FOW_FOG_VALUE",0.)));const int fog_form=int(setting("FOW_FOG_FORM",1.));
        const double slip_from=setting("FOW_SLIP_FROM",8.),slip_full=setting("FOW_SLIP_FULL",24.);
        // FOW_LEAF_BLIND=d: in the tree, a reply that attacks our king from a square we cannot see costs the share d of the
        // way to a lost game (see fast_eval/leaf_blind_install.py). 0 off.
        const double leaf_blind=setting("FOW_LEAF_BLIND",0.);
        // fast82 (fast_eval/mirror_install.py). FOW_MIRROR=k: at the opponent's nodes up to k boards it cannot tell from the
        // node's own (one of our unseen men a move away); FOW_MIRROR_SHARE=x: their share of the weight in its regrets;
        // FOW_MIRROR_DEPTH=d: at nodes at most d plies below the roots; FOW_MIRROR_MIN=s: only men whose move changes that much. 0 off.
        const size_t mirror_count=size_t(setting("FOW_MIRROR",0.));const double mirror_share=setting("FOW_MIRROR_SHARE",.5);
        const int mirror_depth=int(setting("FOW_MIRROR_DEPTH",3.)),mirror_min=int(setting("FOW_MIRROR_MIN",1.));
        // FOW_GADGET_KL=l: the opponent may shift weight between its root information sets at l per nat (0: Obscuro's free choice).
        const double gadget_kl=setting("FOW_GADGET_KL",0.);
        // fast85 (fast_eval/recipe_gate_install.py): FOW_RECIPE_AFTER=n keeps rc11's roots and the free choice for our
        // moves 1 to n; the recipe settings given in the environment apply from move n+1.
        const size_t recipe_after=size_t(setting("FOW_RECIPE_AFTER",0.)),recipe_early_top=size_t(setting("FOW_RECIPE_EARLY_TOP",96.));
        const int final_rule=int(setting("FOW_FINAL_RULE",0.));const double final_floor=setting("FOW_FINAL_FLOOR",.2);
        const size_t ensemble=std::max(size_t(1),size_t(setting("FOW_ENSEMBLE",1.)));
        const char* root_log_text=std::getenv("FOW_ROOT_LOG");const std::string root_log=root_log_text?root_log_text:"";
        const double scan_share=setting("FOW_SCAN_SHARE",0.);
        const size_t scan_limit=size_t(setting("FOW_SCAN_LIMIT",4000.)),scan_keep=size_t(setting("FOW_SCAN_KEEP",64.)),scan_top=size_t(setting("FOW_SCAN_TOP",32.));
        Vec board_weights;
        if(const char* text=std::getenv("FOW_BOARD_MODEL")){std::istringstream in(text);std::string item;while(std::getline(in,item,','))board_weights.push_back(std::stod(item));}
        // Move model (see prepare.py). Relative FOW_POLICY_FILE and FOW_BOOK_FILE are looked up from the package folder.
        static policy::Table move_table;static policy::Book move_book;
        auto packaged=[](std::string path){
            if(!path.empty()&&path[0]!='/'){
                char self[4096];ssize_t got=readlink("/proc/self/exe",self,sizeof(self)-1);
                if(got>0){
                    std::string exe(self,size_t(got));auto bin=exe.rfind('/');
                    auto root=bin==std::string::npos||bin==0?std::string::npos:exe.rfind('/',bin-1);
                    if(root!=std::string::npos)path=exe.substr(0,root+1)+path;
                }
            }
            return path;
        };
        if(const char* text=std::getenv("FOW_POLICY_FILE")){
            std::string path=packaged(text);
            if(!path.empty()&&!move_table.load(path))std::cerr<<"brain: move model not loaded from "<<path<<"; playing without it"<<std::endl;
        }
        if(const char* text=std::getenv("FOW_BOOK_FILE")){
            std::string path=packaged(text);
            if(!path.empty()&&!move_book.load(path))std::cerr<<"brain: opening book not loaded from "<<path<<"; playing without it"<<std::endl;
            move_book.cap=float(setting("FOW_BOOK_CAP",.8));
        }
        // FOW_HISTORY_FILE: weights for how a move relates to the mover's last four moves (see policy.hpp).
        static policy::History move_history;
        if(const char* text=std::getenv("FOW_HISTORY_FILE")){
            std::string path=packaged(text);
            if(!path.empty()&&!move_history.load(path))std::cerr<<"brain: move history weights not loaded from "<<path<<"; playing without them"<<std::endl;
        }
        const double policy_mix=setting("FOW_POLICY_MIX",.1);
        const double keep_rate=setting("FOW_KEEP_RATE",0.);
        const size_t belief_keep=size_t(setting("FOW_BELIEF_KEEP",0.)),weight_roots=size_t(setting("FOW_WEIGHT_ROOTS",256.)),weight_top=size_t(setting("FOW_WEIGHT_TOP",0.));
        // Hybrid (FOW_WEIGHT_HYBRID=1): keep v9's carried boards and their engine plausibility, add the boards drawn by weight, and give
        // FOW_PRIOR_WEIGHT of the prior to those in proportion to the weight each stands for.
        const bool weight_hybrid=setting("FOW_WEIGHT_HYBRID",0.)>0.;const double prior_weight=setting("FOW_PRIOR_WEIGHT",0.);
        // Engine values in the belief update (see prepare.py).
        const size_t engine_top=size_t(setting("FOW_ENGINE_TOP",0.));const double engine_seconds=setting("FOW_ENGINE_SECONDS",.8);
        float engine_terms[4]={1.41f,-3.98f,.01f,.18f};
        if(const char* text=std::getenv("FOW_ENGINE_TERMS")){
            std::istringstream parts(text);std::string part;int k=0;
            while(k<4&&std::getline(parts,part,','))engine_terms[k++]=std::stof(part);
        }
        // Deep check on the heaviest boards (see prepare.py).
        const int deep_depth=int(setting("FOW_DEEP_DEPTH",0.));
        // fast78 (fast_eval/deep_gate_install.py). FOW_DEEP_MAX=n: only when the belief has at most n boards (0: every turn).
        // FOW_DEEP_BANK=s: only with at least s seconds left on the clock.
        const size_t deep_max=size_t(setting("FOW_DEEP_MAX",0.));const double deep_bank=setting("FOW_DEEP_BANK",0.);
        const size_t deep_sample=size_t(setting("FOW_DEEP_SAMPLE",0.));   // fast81: boards drawn evenly from the rest of a large belief (fast_eval/deep_sample_install.py)
        const double deep_even=setting("FOW_DEEP_EVEN",0.);   // fast80: share of the weight spread evenly in the deep mean (fast_eval/deep_even_install.py)
        const bool deep_dump=setting("FOW_DEEP_DUMP",0.)!=0.;   // fast79: write the deep check's table into the metrics (fast_eval/deep_dump_install.py)
        const size_t deep_moves=size_t(setting("FOW_DEEP_MOVES",4.)),deep_boards=size_t(setting("FOW_DEEP_BOARDS",16.));
        const double deep_seconds=setting("FOW_DEEP_SECONDS",1.),deep_blend=setting("FOW_DEEP_BLEND",.5),deep_gap=setting("FOW_DEEP_GAP",.03);
        const size_t deep_scan=size_t(setting("FOW_DEEP_SCAN",0.)),deep_scan_boards=size_t(setting("FOW_DEEP_SCAN_BOARDS",8.));
        const int deep_scan_depth=int(setting("FOW_DEEP_SCAN_DEPTH",4.));
        const double unpredict_floor=setting("FOW_UNPREDICT",0.),unpredict_slack=setting("FOW_UNPREDICT_SLACK",.02),unpredict_ratio=setting("FOW_UNPREDICT_RATIO",.7);
        const size_t unpredict_boards=size_t(setting("FOW_UNPREDICT_BOARDS",8.));
        const size_t stealth_moves=size_t(setting("FOW_STEALTH_MOVES",0.));const double stealth_slack=setting("FOW_STEALTH_SLACK",.04);
        const bool stealth_setup=setting("FOW_STEALTH_SETUP",0.)>0.,stealth_fresh=setting("FOW_STEALTH_FRESH",0.)>0.;
        const double deep_broad=setting("FOW_DEEP_BROAD",.01),deep_tail=setting("FOW_DEEP_TAIL",1.),deep_tail_drop=setting("FOW_DEEP_TAIL_DROP",.25);
        const double king_check=setting("FOW_KING_CHECK",0.),king_gap=setting("FOW_KING_GAP",.02);
        const double no_repeat=setting("FOW_NO_REPEAT",0.),no_repeat_slack=setting("FOW_NO_REPEAT_SLACK",.05),no_repeat_floor=setting("FOW_NO_REPEAT_FLOOR",-.15);
        // FOW_KING_AVERSION: extra cost per unit chance of losing the king at once. FOW_KING_PESSIMIST=1: that chance is the
        // larger of the whole-belief share and the share on the search boards (in games the first ran at about half the true rate).
        const double king_aversion=setting("FOW_KING_AVERSION",0.);const bool king_pessimist=setting("FOW_KING_PESSIMIST",0.)>0.;
        // FOW_KING_COUNT=c: the chance is the larger of the weight share and c times the plain share of compatible boards.
        const double king_count=setting("FOW_KING_COUNT",0.);
        // FOW_KING_SELF=s: extra cost s per unit of the chance a move adds over leaving the king where it is.
        const double king_self=setting("FOW_KING_SELF",0.);
        // fast89 (fast_eval/king_step_install.py): FOW_KING_STEP=x adds to the chance of losing the king the arena's rate
        // per line left open at our king after the move (2.2% a line for a king move, 0.6% otherwise, times x).
        const double king_step=setting("FOW_KING_STEP",0.);
        // In our own turns 1 to FOW_KING_OPENING: its own aversion and gap, and the trap exposure (trap_install.py).
        const double king_open_turns=setting("FOW_KING_OPENING",0.),king_open_aversion=setting("FOW_KING_OPENING_AVERSION",10.);
        const double king_open_gap=setting("FOW_KING_OPENING_GAP",.003),king_trap=setting("FOW_KING_TRAP",0.);
        const size_t king_trap_boards=size_t(setting("FOW_KING_TRAP_BOARDS",2000.));
        const double king_open_count=setting("FOW_KING_OPENING_COUNT",0.);
        // FOW_PIECE_CHECK: the king check's counterpart for material (see fast_eval/piece_install.py). 0 off, -1 measure only, 1 may replace.
        const double piece_check=setting("FOW_PIECE_CHECK",0.),piece_gap=setting("FOW_PIECE_GAP",.75),piece_unit=setting("FOW_PIECE_UNIT",.165);
        // FOW_PIECE_AVERSION: every root move pays this many times the pawns the reply can win at once over the whole belief
        // (see fast_eval/piece_aversion_install.py). 0 off. FOW_PIECE_LESS: the least such loss a replacement must save, in pawns.
        const double piece_aversion=setting("FOW_PIECE_AVERSION",0.),piece_less=setting("FOW_PIECE_LESS",1.);
        // FOW_PIECE_NET (1): with the aversion on, the loss is net of what the move itself takes; 0 gives fast73.
        const double piece_net=setting("FOW_PIECE_NET",1.);
        // FOW_PIECE_FLOOR (0 = off): with the aversion on, a board's net loss below this many pawns counts as none.
        const double piece_floor=setting("FOW_PIECE_FLOOR",0.);
        const double piece_seconds=setting("FOW_PIECE_SECONDS",.15);const size_t piece_cap=size_t(std::max(0.,setting("FOW_PIECE_CAP",3000.)));
        const size_t batch_limit=size_t(setting("FOW_EXPAND_BATCH",0.));const double batch_factor=setting("FOW_EXPAND_BATCH_FACTOR",0.);
        auto guarded=[&](double limit,double bank){
            if(clock_share<=0.||limit<=1.)return limit;
            return std::max(1.,std::min(limit,(bank-clock_reserve)/clock_share));
        };
        bool tactical=mode&&std::string(mode)=="tactical";
        if(role=="candidate" && (tactical || (mode&&std::string(mode)=="current"))){
            opt.worlds=32;model=std::make_unique<PlacementClient>(side);
        }
        Fallback fallback(side,opt.seed);
        std::unique_ptr<Agent> bot;
        if(role!="standby"){
            bot=std::make_unique<Agent>(side,opt);
            bot->belief.threads=belief_threads;bot->belief.verify=belief_verify;bot->belief.repair=belief_repair;
            if(move_table.ready()&&role=="candidate"){bot->belief.table=&move_table;bot->belief.mix=float(policy_mix);bot->belief.keep=belief_keep;if(move_book.ready())bot->belief.book=&move_book;if(move_history.ready()){bot->belief.history=&move_history;bot->belief.history_share=float(setting("FOW_HISTORY_SHARE",0.));}}
            if(move_table.ready()&&role=="candidate"&&engine_top>0){
                bot->belief.engine_top=engine_top;bot->belief.engine_seconds=engine_seconds;
                for(int k=0;k<4;k++)bot->belief.engine_terms[k]=engine_terms[k];
                Agent* agent=bot.get();
                for(size_t e=0;e<bot->evaluators.size();e++)
                    bot->belief.engines.push_back([agent,e](const State& s,const std::vector<Move>& list,std::vector<float>& out){
                        // The mover is the opponent. A board on which it could take our king is left to the table.
                        U king=s.pieces[5]&s.colors[!s.turn];
                        if(!king||attacked(s,__builtin_ctzll(king),s.turn))return false;
                        std::vector<State> boards;boards.reserve(list.size());
                        for(const Move& m:list)boards.push_back(apply(s,m));
                        Vec values=agent->evaluators[e]->children(s,list,boards,now()+.25);
                        const double sign=s.turn?1.:-1.;
                        out.resize(values.size());
                        for(size_t i=0;i<values.size();i++)out[i]=float(sign*values[i]);
                        return true;
                    });
            }
            if(bot->spare)bot->belief.spare_limit=opt.overflow_sample;
        }
        bool empty=false;
        // Independent extra searches (FOW_ENSEMBLE > 1): each has its own tree and history table.
        const char* raw_posterior=std::getenv("FOW_POSTERIOR_ROOTS");
        const std::string posterior_name=raw_posterior?raw_posterior:"off";
        if(posterior_name!="off"&&posterior_name!="warm"&&posterior_name!="cold")
            throw std::runtime_error("invalid FOW_POSTERIOR_ROOTS");
        const int posterior_mode=posterior_name=="warm"?1:posterior_name=="cold"?2:0;
        uint64_t posterior_seed=opt.seed^(side?0x9e3779b97f4a7c15ULL:0);
        std::vector<std::string> event_log;
        std::vector<std::string> own_trail;   // our own men's placement at the start of each of our turns
        struct Extra {std::unique_ptr<Recall> recall;std::unique_ptr<Search> search;Hist history=0;size_t seen=0;};
        std::vector<Extra> extras(bot&&role=="candidate"?ensemble-1:0);
        auto renew=[&](Extra& x){
            x.search.reset();x.recall=std::make_unique<Recall>();x.history=0;x.seen=0;
            x.search=std::make_unique<Search>(side,*x.recall,bot->evaluators,bot->rng,opt.worlds);
            x.search->paper_v2=opt.paper_v2;x.search->king_sampling=opt.king_roots;x.search->threat_search=opt.threat_search;
        };
        for(auto& x:extras)renew(x);
        std::cout<<"READY"<<std::endl;
        std::string line;
        while(std::getline(std::cin,line)){
            size_t seq,count;double bank,deadline;
            std::string actual,forced,view;
            std::istringstream in(line);
            if(!(in>>seq>>actual>>forced>>bank>>deadline>>count)||count>2)throw std::runtime_error("bad turn");
            // "?move": a move the wrapper proposes (line_veto_install.py); the king check reports its risk.
            std::string proposal;if(forced.size()>1&&forced[0]=='?'){proposal=forced.substr(1);forced="-";}
            timespec stamp{};
            if(clock_gettime(CLOCK_MONOTONIC,&stamp))throw std::runtime_error("monotonic clock");
            deadline=now()+(deadline-(double(stamp.tv_sec)+stamp.tv_nsec*1e-9));
            if(actual!="-"){
                event_log.push_back("a:"+actual);
                    if(posterior_mode)posterior_seed=(posterior_seed^Recall::digest(event_log.back()))*1099511628211ULL;
                if(model)model->events.push_back(actual);
                if(bot){
                    if(!empty)bot->record_move(parse_move(actual));
                    else {
                        bot->spare->record(true,actual);
                        bot->history=bot->recall.append(bot->history,"a:"+actual);
                        bot->own_moves++;
                    }
                }else fallback.record(parse_move(actual));
            }
            std::vector<std::string> views;
            for(size_t i=0;i<count;i++){
                if(!std::getline(std::cin,view)||view.size()!=64)throw std::runtime_error("bad view");
                views.push_back(view);
                if(model)model->events.push_back(view);
            }
            std::string own_now;
            if(!views.empty()){
                own_now=views.back();
                for(char& c:own_now)if(!(side?(c>='A'&&c<='Z'):(c>='a'&&c<='z')))c='-';
                own_trail.push_back(own_now);
            }
            Metrics m;std::string choice="-";
            const bool prefix=forced!="-", plain=role=="plain";
            if(!bot){
                for(const auto& v:views)fallback.observe(v);
                choice=prefix?forced:uci(fallback.choose());
                if(prefix)fallback.record(parse_move(forced));
            }else if(plain){
                for(const auto& v:views)bot->observe(v);
                bot->options.rounds=prefix?4:opt.rounds;bot->options.parallel=!bot->options.rounds;
                auto selected=bot->choose(bank); choice=prefix?forced:uci(selected);
                bot->record_move(parse_move(choice));m=bot->last_metrics;
            }else{
                auto started=now();
                for(const auto& v:views){
                    bot->spare->record(false,v);
                    if(!empty){
                        auto over=bot->belief.overflow_updates;
                        // Keep fewer boards when the clock is low, so one update cannot cost a large share of it.
                        if(keep_rate>0.&&belief_keep)bot->belief.keep=std::min(belief_keep,std::max<size_t>(5000,size_t(keep_rate*std::max(1.,bank-(now()-started)))));
                        if(belief_rate>0.)bot->belief.capacity=std::max(opt.overflow_sample,
                            std::min(opt.capacity,size_t(belief_rate*std::max(1.,bank-(now()-started)))));
                        if(fb_observe(&bot->belief,v.c_str(),0.)){
                            if(bot->belief.error!="empty")throw std::runtime_error(bot->belief.error);
                            empty=true;bot->belief.states.clear();bot->belief.weights.clear();
                        }else if(bot->belief.overflow_updates!=over)bot->spare->snapshot(bot->belief);
                        bot->peak=std::max(bot->peak,bot->belief.states.size());
                    }
                    bot->history=bot->recall.append(bot->history,"o:"+v);
                    event_log.push_back("o:"+v);
                    if(posterior_mode)posterior_seed=(posterior_seed^Recall::digest(event_log.back()))*1099511628211ULL;
                }
                if(empty && !bot->spare->anchor.states.empty() && now()<deadline){
                    if(bot->spare->restore(bot->belief,deadline-now())){
                        empty=false;bot->belief.weights.clear();auto gen=bot->search->generation;bot->reset_search();bot->search->generation=gen;
                        for(auto& x:extras)renew(x);
                    }
                }
                double elapsed=now()-started;
                const size_t current=bot->belief.states.size();
                if(!empty && now()<deadline){
                    try{
                        int rounds=prefix?4:opt.rounds;
                        bot->search->sampler_client=model.get();bot->search->tactical_enabled=tactical;
                        {size_t roots=seq<=early_turns?roots_early:seq<=mid_turns?roots_mid:0;
                         bot->search->min_worlds=roots?roots:opt.worlds;}
                        bot->search->expand_pause=expand_pause;bot->search->max_nodes=max_nodes;bot->search->max_rss_mib=max_rss_mib;
                        bot->search->leaf_see=size_t(seq)>see_after?leaf_see:0.;bot->search->leaf_hide=size_t(seq)>hide_after?leaf_hide:0.;bot->search->leaf_run=leaf_run;bot->search->leaf_run_theirs=leaf_run_theirs;bot->search->leaf_shelter=size_t(seq)>shelter_after?leaf_shelter:0.;bot->search->leaf_shelter_theirs=size_t(seq)>shelter_after?leaf_shelter_theirs:0.;bot->search->hide_pawns=hide_pawns;bot->search->hide_room=hide_room;
                        bot->search->expand_pause_cap=pause_cap;bot->search->solve_tail=solve_tail;
                        bot->search->adaptive_base=seq<=early_turns||seq<=mid_turns?adaptive_base:0.;
                        bot->search->adaptive_hold=adaptive_hold;bot->search->budget_from_start=budget_from_start;bot->search->hold_choice=hold_choice;
                        bot->search->truth_file=truth_file;bot->search->truth_share=truth_share;bot->search->truth_mass=truth_mass;
                        bot->search->roots_on_cap=roots_on_cap;bot->search->roots_off_cap=roots_off_cap;bot->search->roots_off_ratio=roots_off_ratio;
                        bot->search->batch_limit=batch_limit;bot->search->batch_factor=batch_factor;bot->search->truth_boost=truth_boost;bot->search->truth_lift=truth_lift;bot->search->roots_even=size_t(seq)>recipe_after?roots_even:0.;bot->search->piece_measure=piece_check!=0.||piece_aversion>0.;bot->search->piece_net=piece_net!=0.&&piece_aversion>0.;bot->search->piece_floor=piece_aversion>0.?piece_floor:0.;
                        if((model_mix>0.||model_attack>0.)&&move_table.ready()){
                            bot->search->model_table=&move_table;bot->search->model_mix=model_mix;
                            bot->search->model_attack=model_attack*(double(seq)<attack_from?0.:attack_full>attack_from?std::min(1.,(double(seq)-attack_from)/(attack_full-attack_from)):1.);bot->search->model_even=float(policy_mix);
                            for(int k=0;k<4;k++)bot->search->model_terms[k]=engine_top>0?engine_terms[k]:0.f;
                            tree_model_mix=model_mix;tree_model_me=side;tree_model_cut=model_cut;
                        }
                        bot->search->like_temp=like_temp;bot->search->like_memory=like_memory;bot->search->prior_reach=prior_reach;bot->search->prior_like=prior_like;bot->search->selector_mix=selector_mix;bot->search->frontier_seconds=frontier_seconds;bot->search->king_watch=king_watch;bot->search->king_extra=king_extra;bot->search->leaf_silent=slip_on?leaf_silent*std::max(0.,std::min(1.,(double(seq)-slip_from)/std::max(1.,slip_full-slip_from))):leaf_silent;bot->search->slip_on=slip_on;bot->search->fog_blend=fog_blend;bot->search->fog_form=fog_form;bot->search->leaf_blind=leaf_blind;bot->search->mirror_count=mirror_count;bot->search->mirror_share=mirror_share;bot->search->mirror_depth=mirror_depth;bot->search->mirror_min=mirror_min;bot->search->gadget_kl=size_t(seq)>recipe_after?gadget_kl:0.;bot->search->final_rule=final_rule;bot->search->final_floor=final_floor;bot->search->root_log=root_log;bot->search->board_weights=board_weights;bot->search->weight_roots=weight_roots;bot->search->weight_top=size_t(seq)>recipe_after?weight_top:recipe_early_top;bot->search->weight_hybrid=weight_hybrid;bot->search->prior_weight=prior_weight;
                        bot->search->posterior_mode=size_t(seq)>recipe_after?posterior_mode:0;bot->search->posterior_seed=posterior_seed;
                        const double whole=std::min(guarded(seq<=early_turns?early_cap:seq<=mid_turns?mid_cap:search_cap,belief_rate>0.?bank-elapsed:bank),std::max(.01,(bank-elapsed-.5)/2));
                        const double part=prefix?whole:whole/double(extras.size()+1);
                        bot->search->scan_seconds=prefix?0.:scan_share*part;bot->search->scan_limit=scan_limit;bot->search->scan_keep=scan_keep;bot->search->scan_top=scan_top;
                        auto result=bot->search->solve(bot->belief,bot->history,part,rounds,!rounds,deadline);
                        choice=uci(result.first);m=std::move(result.second);
                        if(!bot->belief.states.empty())m.set("shelterUnits",bot->search->shelter_units(bot->belief.states[0],bot->search->me));
                        if(!bot->belief.states.empty()){m.set("runUnits",bot->search->run_units(bot->belief.states[0],bot->search->me));m.set("runUnitsTheirs",bot->search->run_units(bot->belief.states[0],!bot->search->me));}
                        if(!extras.empty()&&!prefix){
                            // The other trees search the same position from their own board samples; the move with the
                            // most weight in the summed averaged strategies is played.
                            Vec combined=bot->search->root_mean;std::string picks=choice;bool agree=true;
                            for(auto& x:extras){
                                try{
                                    while(x.seen<event_log.size())x.history=x.recall->append(x.history,event_log[x.seen++]);
                                    x.search->copy_settings(*bot->search);
                                    auto more=x.search->solve(bot->belief,x.history,part,rounds,!rounds,deadline);
                                    std::string pick=uci(more.first);picks+=","+pick;agree=agree&&pick==choice;
                                    const Vec& mean=x.search->root_mean;
                                    if(mean.size()==combined.size())for(size_t a=0;a<mean.size();a++)combined[a]+=mean[a];
                                }catch(const Deadline&){renew(x);}
                            }
                            if(!combined.empty()&&combined.size()==bot->search->root_actions.size()){
                                size_t best=size_t(std::max_element(combined.begin(),combined.end())-combined.begin());
                                choice=uci(bot->search->root_actions[best]);
                            }
                            m.set("ensemble",extras.size()+1);m.text("ensemblePicks",picks);m.flag("ensembleAgree",agree);
                        }
                    }catch(const Deadline&){bot->reset_search();}
                }
                if(!empty && !prefix && choice!="-" && !bot->search->root_actions.empty()
                   && bot->belief.weights.size()==bot->belief.states.size() && bot->search->root_king_sample.size()==bot->search->root_actions.size()
                   && bot->search->root_values.size()==bot->search->root_actions.size()){
                    // King check. The search sees a move lose the king only on the boards it drew. Over every
                    // compatible board, by weight, the same event is measured exactly; a move's value is then
                    // re-read as (chance of losing the king at once) * -1 + (the rest) * (the search's value on
                    // the boards where the king survives).
                    try{
                    const auto& actions=bot->search->root_actions;const Vec& value=bot->search->root_values;
                    const Vec& sample=bot->search->root_king_sample;size_t scanned=0;
                    const double check_start=now();
                    Vec counts;const double scan_until=std::max(now()+.01,std::min(deadline-.05,now()+.2));
                    const bool king_opening=king_open_turns>0.&&double(seq)<=king_open_turns;
                    const double count_now=king_opening?std::max(king_count,king_open_count):king_count;
                    Vec whole=count_now>0.?bot->search->king_loss_both(bot->belief,scan_until,scanned,counts):bot->search->king_loss_shares(bot->belief,scan_until,scanned);
                    const Vec weight_share=whole;
                    if(counts.size()==whole.size())for(size_t a=0;a<whole.size();a++)whole[a]=std::max(whole[a],std::min(1.,count_now*counts[a]));
                    const double aversion_now=king_opening?std::max(king_aversion,king_open_aversion):king_aversion;
                    const double gap_now=king_opening?std::min(king_gap,king_open_gap):king_gap;
                    Vec trap(whole.size(),0.);size_t trap_scanned=0;double trap_seconds=0.;
                    if(king_opening&&king_trap>0.&&bot->search->root_choice<actions.size()&&scanned){
                        const double trap_start=now(),trap_until=std::max(now()+.01,std::min(deadline-.05,now()+.3));
                        const size_t first=bot->search->root_choice;
                        Vec measured=bot->search->trap_exposure(bot->belief,std::vector<size_t>{first},king_trap_boards,trap_until,trap_scanned);
                        const double mine=std::max(0.,measured[first]);trap[first]=mine;
                        if(mine>=.01){
                            std::vector<size_t> others;for(size_t a=0;a<actions.size();a++)if(a!=first)others.push_back(a);
                            std::sort(others.begin(),others.end(),[&](size_t x,size_t y){return value[x]>value[y];});
                            size_t ignored=0;measured=bot->search->trap_exposure(bot->belief,others,king_trap_boards,trap_until,ignored);
                            for(size_t a:others)trap[a]=measured[a]<0.?mine:measured[a];
                        }
                        trap_seconds=now()-trap_start;
                    }
                    Vec step(whole.size(),0.);
                    if(king_step>0.&&!bot->belief.states.empty()){
                        const size_t step_boards=std::min<size_t>(bot->belief.states.size(),12);
                        const int step_king=policy::KingWatch(bot->belief.states[0],bot->search->me).king;
                        for(size_t a=0;a<actions.size();a++){
                            double units=0.;size_t n=0;
                            for(size_t i=0;i<step_boards;i++){
                                try{units+=bot->search->shelter_units(::apply(bot->belief.states[i],actions[a]),bot->search->me);n++;}catch(const std::exception&){}
                            }
                            if(n)step[a]=std::min(.5,king_step*(actions[a].from==step_king?.022:.006)*units/double(n));
                        }
                    }
                    auto risk=[&](size_t a){const double base=std::min(1.,(king_pessimist?std::max(whole[a],sample[a]):whole[a])+king_trap*trap[a]);return 1.-(1.-base)*(1.-step[a]);};
                    // The chance of losing the king when it stays put and no line is opened: the median over the moves of other men.
                    double king_base=0.;
                    if(king_self>0.&&!bot->belief.states.empty()){
                        const int own_king=policy::KingWatch(bot->belief.states[0],bot->search->me).king;
                        Vec quiet;for(size_t a=0;a<actions.size();a++)if(actions[a].from!=own_king)quiet.push_back(whole[a]);
                        if(!quiet.empty()){std::nth_element(quiet.begin(),quiet.begin()+quiet.size()/2,quiet.end());king_base=quiet[quiet.size()/2];}
                    }
                    auto excess=[&](size_t a){return std::max(0.,whole[a]-king_base);};
                    auto reread=[&](size_t a){
                        double rest=std::max(-1.,std::min(1.,(value[a]+sample[a])/std::max(1e-6,1.-sample[a])));
                        return -risk(a)+(1.-risk(a))*rest-aversion_now*risk(a)-king_self*excess(a);
                    };
                    size_t searched=bot->search->root_choice,best=searched;
                    if(searched<actions.size()&&scanned){
                        double least=1.;for(double x:whole)least=std::min(least,x);
                        for(size_t a=0;a<actions.size();a++)if(reread(a)>reread(best))best=a;
                        const bool understated=whole[searched]-sample[searched]>=gap_now;
                        // As first tested: only when the search understated the chance. With aversion or the pessimistic
                        // reading: whenever the searched move carries a real chance and a safer move re-reads better.
                        const bool plain_rule=aversion_now<=0.&&!king_pessimist;
                        const bool self_rule=king_self>0.&&excess(searched)>=king_gap&&whole[best]<whole[searched];
                        const bool step_rule=king_step>0.&&step[searched]-step[best]>=gap_now&&risk(best)<risk(searched);
                        const bool replace=king_check>0.&&best!=searched&&reread(best)>reread(searched)+gap_now
                            &&(plain_rule?(understated||self_rule||step_rule):(risk(searched)>=gap_now&&risk(best)<risk(searched)));
                        m.set("kingRiskUsed",risk(searched));m.set("kingRiskBestUsed",risk(best));
                        m.set("kingRiskWhole",whole[searched]);m.set("kingRiskSample",sample[searched]);m.set("kingRiskLeast",least);
                        if(counts.size()==whole.size()){m.set("kingRiskCount",counts[searched]);m.set("kingRiskWeight",weight_share[searched]);}
                        if(king_self>0.){m.set("kingBase",king_base);m.set("kingExcess",excess(searched));m.flag("kingSelfRule",self_rule&&replace);}
                        m.set("kingRiskBestWhole",whole[best]);m.set("kingValueSearched",value[searched]);m.set("kingRereadSearched",reread(searched));
                        m.set("kingRereadBest",reread(best));m.set("kingScanned",scanned);m.set("kingCheckSeconds",now()-check_start);
                        m.flag("kingUnderstated",understated);m.flag("kingOverride",replace);
                        if(king_step>0.){m.set("kingStep",step[searched]);m.set("kingStepBest",step[best]);m.flag("kingStepRule",step_rule&&replace&&!understated);}
                        if(king_opening){m.flag("kingOpening",true);m.set("kingTrap",trap[searched]);m.set("kingTrapBest",trap[best]);
                            m.set("kingTrapScanned",trap_scanned);m.set("kingTrapSeconds",trap_seconds);}
                        if(replace){m.text("kingSearchedMove",choice);choice=uci(actions[best]);}
                        if(!proposal.empty()){
                            size_t p=actions.size();
                            for(size_t a=0;a<actions.size();a++)if(uci(actions[a])==proposal){p=a;break;}
                            if(p<actions.size()){
                                if(king_opening&&king_trap>0.&&p!=bot->search->root_choice){
                                    size_t ignored=0;const double until=std::max(now()+.01,std::min(deadline-.05,now()+.1));
                                    const Vec measured=bot->search->trap_exposure(bot->belief,std::vector<size_t>{p},king_trap_boards,until,ignored);
                                    if(measured[p]>=0.)trap[p]=measured[p];
                                }
                                double safest=1.;for(size_t a=0;a<actions.size();a++)safest=std::min(safest,risk(a));
                                m.set("lineRisk",risk(p));m.set("lineRiskLeast",safest);m.set("lineRiskWhole",whole[p]);m.set("lineTrap",trap[p]);
                                if(counts.size()==whole.size())m.set("lineRiskCount",counts[p]);
                            }else m.flag("lineUnknown",true);
                        }
                        if((piece_check!=0.||piece_aversion>0.)&&bot->search->root_piece_sample.size()==actions.size()){
                            // Piece check: what the reply can win at once after each move, over the whole belief by weight,
                            // against the same on the search's own boards by their prior.
                            const size_t current=replace?best:searched;size_t piece_scanned=0;const double piece_start=now();
                            const Vec piece_whole=bot->search->piece_loss_shares(bot->belief,std::max(now()+.01,std::min(deadline-.05,now()+piece_seconds)),piece_scanned,piece_cap);
                            const Vec& piece_sample=bot->search->root_piece_sample;
                            if(piece_scanned){
                                auto piece_reread=[&](size_t a){return reread(a)-piece_unit*std::max(0.,piece_whole[a]-piece_sample[a])-piece_aversion*piece_unit*piece_whole[a];};
                                size_t piece_best=current;
                                for(size_t a=0;a<actions.size();a++)if(piece_reread(a)>piece_reread(piece_best))piece_best=a;
                                const bool piece_understated=piece_whole[current]-piece_sample[current]>=piece_gap;
                                const bool piece_averse=piece_aversion>0.&&piece_whole[current]-piece_whole[piece_best]>=piece_less;
                                const bool piece_replace=((piece_check>0.&&piece_understated)||piece_averse)&&piece_best!=current
                                    &&piece_reread(piece_best)>piece_reread(current)+king_gap&&whole[piece_best]<=whole[current]+king_gap;
                                m.set("pieceLossWhole",piece_whole[current]);m.set("pieceLossSample",piece_sample[current]);
                                m.set("pieceLossBestWhole",piece_whole[piece_best]);m.set("pieceLossBestSample",piece_sample[piece_best]);
                                m.set("pieceRereadSearched",piece_reread(current));m.set("pieceRereadBest",piece_reread(piece_best));
                                m.set("pieceScanned",piece_scanned);m.set("pieceCheckSeconds",now()-piece_start);
                                m.flag("pieceUnderstated",piece_understated);m.flag("pieceAverse",piece_averse);m.flag("pieceOverride",piece_replace);
                                if(piece_replace){m.text("pieceSearchedMove",choice);choice=uci(actions[piece_best]);}
                            }
                        }
                    }
                    }catch(const std::exception&){m.flag("kingCheckFailed",true);}   // the searched move stands
                }
                if(deep_depth>0 && (deep_max==0||bot->belief.states.size()<=deep_max) && (deep_bank<=0.||bank-(now()-started)>=deep_bank)
                   && !empty && !prefix && choice!="-" && bot->search->root_actions.size()>1
                   && bot->search->root_values.size()==bot->search->root_actions.size() && !bot->belief.states.empty() && now()<deadline-.4){
                    // Deep check. The search looks about two plies ahead on each board; here its best few moves are
                    // searched by the engine to a fixed depth on the heaviest boards, as if both sides saw everything.
                    try{
                        const auto& actions=bot->search->root_actions;const Vec& value=bot->search->root_values;
                        const double began=now(),stop=std::min(deadline-.25,began+deep_seconds);
                        std::vector<size_t> order(actions.size());
                        for(size_t a=0;a<order.size();a++)order[a]=a;
                        std::sort(order.begin(),order.end(),[&](size_t a,size_t b){return value[a]>value[b];});
                        size_t chosen=actions.size();
                        for(size_t a=0;a<actions.size();a++)if(uci(actions[a])==choice)chosen=a;
                        std::vector<size_t> picks;
                        if(chosen<actions.size())picks.push_back(chosen);
                        for(size_t a:order){if(picks.size()>=std::max<size_t>(2,deep_moves))break;if(a!=chosen)picks.push_back(a);}
                        const auto& states=bot->belief.states;const auto& weights=bot->belief.weights;
                        const bool weighted=weights.size()==states.size();
                        const size_t take=std::min(states.size(),std::max<size_t>(1,deep_boards));
                        std::vector<size_t> boards(states.size());
                        for(size_t i=0;i<boards.size();i++)boards[i]=i;
                        if(weighted&&(take<boards.size()||deep_max>0))
                            std::partial_sort(boards.begin(),boards.begin()+take,boards.end(),[&](size_t a,size_t b){return weights[a]>weights[b];});
                        std::vector<double> deep_weight;size_t deep_drawn=0;
                        if(deep_sample>0&&weighted&&take<boards.size()&&take>1){
                            const size_t n=std::min(deep_sample,take-1),heavy=take-n;
                            std::mt19937_64 pick(0x9E3779B97F4A7C15ULL*(uint64_t(seq)+1)^uint64_t(states.size()));
                            for(size_t j=0;j<n;j++){
                                const size_t at=heavy+j,from=at+size_t(pick()%(boards.size()-at));
                                std::swap(boards[at],boards[from]);
                            }
                            double rest=0.;
                            for(size_t i=heavy;i<boards.size();i++)rest+=double(weights[boards[i]]);
                            deep_weight.resize(take);
                            for(size_t i=0;i<take;i++)deep_weight[i]=i<heavy?double(weights[boards[i]]):rest/double(n);
                            deep_drawn=n;
                        }
                        const double mine=side?1.:-1.;
                        size_t scanned_moves=0;
                        if(deep_scan>0&&now()<stop-.2){
                            // Scan: every legal move at a small depth on the few heaviest boards, so that a move the search
                            // undervalues (it looks two plies ahead) can still become a candidate.
                            const size_t few=std::min(take,std::max<size_t>(1,deep_scan_boards));
                            const double scan_stop=std::min(stop-.15,began+.4*deep_seconds);
                            std::vector<std::vector<double>> seen(few,std::vector<double>(actions.size(),-2.));
                            std::vector<std::pair<size_t,size_t>> asks;std::vector<State> asked;
                            for(size_t b=0;b<few;b++){
                                const State& s=states[boards[b]];
                                for(size_t a=0;a<actions.size();a++){
                                    const Move wanted=actions[a];bool legal=false;
                                    moves(s,s.turn,[&](Move x){legal|=x.from==wanted.from&&x.to==wanted.to&&x.promotion==wanted.promotion;});
                                    if(!legal)continue;
                                    State child=apply(s,wanted);
                                    if(!(child.pieces[5]&child.colors[!side])){seen[b][a]=1.;continue;}
                                    if(auto over=terminal(child)){seen[b][a]=mine*(*over);continue;}
                                    asks.emplace_back(b,a);asked.push_back(child);
                                }
                            }
                            std::atomic<size_t> at{0};std::atomic<bool> cut{false};
                            auto scan=[&](size_t e){
                                for(;;){
                                    size_t j=at.fetch_add(1);
                                    if(j>=asks.size())break;
                                    if(now()>=scan_stop){cut=true;break;}
                                    try{
                                        if(auto v=bot->evaluators[e]->deep(asked[j],deep_scan_depth,scan_stop))seen[asks[j].first][asks[j].second]=mine*(*v);
                                    }catch(...){cut=true;}
                                }
                            };
                            std::vector<std::thread> scouts;
                            for(size_t e=1;e<bot->evaluators.size();e++)scouts.emplace_back(scan,e);
                            scan(0);
                            for(auto& member:scouts)member.join();
                            if(!cut.load()){
                                // Mean over the scanned boards, by weight; a move unknown on any of them is left out.
                                std::vector<std::pair<double,size_t>> ranked;
                                for(size_t a=0;a<actions.size();a++){
                                    double sum=0.,mass=0.;bool whole=true;
                                    for(size_t b=0;b<few;b++){
                                        if(seen[b][a]<-1.5){whole=false;break;}
                                        const double w=weighted?double(weights[boards[b]]):1.;
                                        sum+=w*seen[b][a];mass+=w;
                                    }
                                    if(whole&&mass>0.)ranked.emplace_back(sum/mass,a);
                                }
                                std::sort(ranked.begin(),ranked.end(),[](const auto& x,const auto& y){return x.first>y.first;});
                                for(auto& entry:ranked){
                                    if(scanned_moves>=deep_scan)break;
                                    if(std::find(picks.begin(),picks.end(),entry.second)!=picks.end())continue;
                                    picks.push_back(entry.second);scanned_moves++;
                                }
                            }
                        }
                        m.set("deepScanMoves",scanned_moves);
                        boards.resize(take);
                        // One row per board, one entry per candidate: its value for us on that board, once known.
                        struct Cell{State child;double result=0.;bool known=false,ask=false;};
                        std::vector<std::vector<Cell>> cells(boards.size(),std::vector<Cell>(picks.size()));
                        std::vector<std::pair<size_t,size_t>> jobs;
                        for(size_t b=0;b<boards.size();b++){
                            const State& s=states[boards[b]];
                            policy::KingWatch deep_watch(s,side);
                            for(size_t k=0;k<picks.size();k++){
                                const Move wanted=actions[picks[k]];bool legal=false;
                                moves(s,s.turn,[&](Move x){legal|=x.from==wanted.from&&x.to==wanted.to&&x.promotion==wanted.promotion;});
                                if(!legal)continue;
                                Cell& cell=cells[b][k];cell.child=apply(s,wanted);
                                if(!(cell.child.pieces[5]&cell.child.colors[!side])){cell.result=1.;cell.known=true;continue;}
                                if(deep_max>0&&policy::king_falls(s,deep_watch,wanted,side)){cell.result=-1.;cell.known=true;continue;}   // our king can be taken at once
                                if(auto over=terminal(cell.child)){cell.result=mine*(*over);cell.known=true;continue;}
                                cell.ask=true;jobs.emplace_back(b,k);
                            }
                        }
                        std::atomic<size_t> turn{0};
                        auto work=[&](size_t e){
                            for(;;){
                                size_t j=turn.fetch_add(1);
                                if(j>=jobs.size()||now()>=stop)break;
                                Cell& cell=cells[jobs[j].first][jobs[j].second];
                                try{
                                    if(auto v=bot->evaluators[e]->deep(cell.child,deep_depth,stop)){cell.result=mine*(*v);cell.known=true;}
                                }catch(...){}
                            }
                        };
                        std::vector<std::thread> crew;
                        for(size_t e=1;e<bot->evaluators.size();e++)crew.emplace_back(work,e);
                        work(0);
                        for(auto& member:crew)member.join();
                        // Only boards finished for every candidate count, so that the candidates are compared on the same boards.
                        Vec deep(picks.size(),0.);double mass=0.;size_t used=0;
                        for(size_t b=0;b<boards.size();b++){
                            bool complete=true;
                            for(size_t k=0;k<picks.size();k++)complete=complete&&cells[b][k].known;
                            if(!complete)continue;
                            const double w=!deep_weight.empty()?deep_weight[b]:weighted?double(weights[boards[b]]):1.;
                            for(size_t k=0;k<picks.size();k++)deep[k]+=w*cells[b][k].result;
                            mass+=w;used++;
                        }
                        if(deep_even>0.&&mass>0.&&used>0){
                            Vec plain(picks.size(),0.);
                            for(size_t b=0;b<boards.size();b++){
                                bool complete=true;
                                for(size_t k=0;k<picks.size();k++)complete=complete&&cells[b][k].known;
                                if(!complete)continue;
                                for(size_t k=0;k<picks.size();k++)plain[k]+=cells[b][k].result;
                            }
                            // deep[k] is still a sum by weight here and is divided by mass below.
                            for(size_t k=0;k<picks.size();k++)deep[k]=(1.-deep_even)*deep[k]+deep_even*mass*plain[k]/double(used);
                            m.set("deepEven",deep_even);
                        }
                        m.set("deepBoards",used);m.set("deepJobs",jobs.size());m.set("deepSeconds",now()-began);
                        if(deep_dump){
                            std::ostringstream names,searched,table;table.precision(4);searched.precision(4);
                            for(size_t k=0;k<picks.size();k++){names<<(k?" ":"")<<uci(actions[picks[k]]);searched<<(k?" ":"")<<value[picks[k]];}
                            for(size_t b=0;b<boards.size();b++){
                                bool complete=true;
                                for(size_t k=0;k<picks.size();k++)complete=complete&&cells[b][k].known;
                                if(!complete)continue;
                                table<<(!deep_weight.empty()?(b+deep_drawn>=boards.size()?-deep_weight[b]:deep_weight[b]):weighted?double(weights[boards[b]]):1.);
                                for(size_t k=0;k<picks.size();k++)table<<","<<cells[b][k].result;
                                table<<";";
                            }
                            double whole_weight=0.;
                            for(size_t i=0;i<states.size();i++)whole_weight+=weighted?double(weights[i]):1.;
                            m.text("deepMoves",names.str());m.text("deepSearch",searched.str());m.text("deepTable",table.str());
                            m.set("deepWhole",whole_weight);m.set("deepMass",mass);m.set("deepDrawn",double(deep_drawn));
                        }
                        if(mass>0.&&chosen<actions.size()){
                            for(auto& x:deep)x/=mass;
                            auto blend=[&](size_t k){return (1.-deep_blend)*value[picks[k]]+deep_blend*deep[k];};
                            size_t best=0;
                            for(size_t k=1;k<picks.size();k++)if(blend(k)>blend(best))best=k;
                            m.set("deepChosen",deep[0]);m.set("deepBest",deep[best]);m.set("deepChosenSearch",value[picks[0]]);m.set("deepBestSearch",value[picks[best]]);
                            bool replace=best!=0&&blend(best)>blend(0)+deep_gap&&deep[best]>deep[0]+.5*deep_gap;   // the deep values must prefer it too
                            m.flag("deepFromScan",replace&&best>=picks.size()-scanned_moves);
                            if(replace&&weighted&&now()<deadline-.1){
                                // Never into a move that loses the king at once more often over the whole belief.
                                size_t scanned=0;
                                Vec whole=bot->search->king_loss_shares(bot->belief,std::max(now()+.01,std::min(deadline-.05,now()+.2)),scanned);
                                if(scanned&&whole.size()==actions.size()&&whole[picks[best]]>whole[picks[0]]+.02)replace=false;
                            }
                            {
                                // Veto: over all of the search's boards the replacement must not be worse than the move it replaces.
                                const auto& table=bot->search->root_board_values;const Vec& share=bot->search->root_board_weights;
                                if(best!=0&&table.size()==actions.size()&&!share.empty()
                                   &&table[picks[best]].size()==share.size()&&table[picks[0]].size()==share.size()){
                                    double broad=0.,tail=0.;
                                    for(size_t i=0;i<share.size();i++){
                                        const double d=table[picks[best]][i]-table[picks[0]][i];
                                        broad+=share[i]*d;
                                        if(d<=-deep_tail_drop)tail+=share[i];
                                    }
                                    m.set("deepBroad",broad);m.set("deepTail",tail);m.set("deepBroadBoards",share.size());
                                    const bool veto=replace&&((deep_broad>=0.&&broad<-deep_broad)||tail>deep_tail);
                                    m.flag("deepVeto",veto);
                                    if(veto)replace=false;
                                }
                            }
                            m.flag("deepOverride",replace);
                            if(replace){m.text("deepSearchedMove",choice);choice=uci(actions[picks[best]]);}
                        }
                    }catch(const std::exception&){m.flag("deepCheckFailed",true);}   // the chosen move stands
                }
                if((unpredict_floor>0.||(stealth_moves>0&&seq<=stealth_moves)) && !empty && !prefix && choice!="-" && move_table.ready() && bot->search->root_actions.size()>1
                   && bot->search->root_mean.size()==bot->search->root_actions.size() && bot->search->root_values.size()==bot->search->root_actions.size()
                   && !bot->belief.states.empty() && now()<deadline-.3){
                    // Unpredictability. Among the moves the search itself mixes over, play the one an opponent's move model
                    // finds least likely on the boards we think most likely, so that its picture of our position degrades.
                    try{
                        const auto& actions=bot->search->root_actions;const Vec& value=bot->search->root_values;const Vec& mean=bot->search->root_mean;
                        size_t chosen=actions.size();
                        for(size_t a=0;a<actions.size();a++)if(uci(actions[a])==choice)chosen=a;
                        double top=0.;
                        for(double x:mean)top=std::max(top,x);
                        std::vector<size_t> open;
                        // Stealth opening: on our first moves every move valued within the slack is open, whatever its share.
                        const bool stealth=stealth_moves>0&&seq<=stealth_moves;
                        // Setup (FOW_STEALTH_SETUP=1): only the moves of a fixed hidden set-up are open on stealth turns: both
                        // fianchettoes, e3 and d3, the knights behind them, a3, h3 and short castling (mirrored for Black).
                        const bool setup=stealth&&stealth_setup;
                        auto scripted=[&](Move x){
                            static const int plan[11][3]={{9,17,0},{14,22,0},{2,9,2},{5,14,2},{12,20,0},{11,19,0},{6,12,1},{1,11,1},{8,16,0},{15,23,0},{4,6,5}};
                            const State& s=bot->belief.states.front();
                            for(auto& step:plan){
                                const int from=side?step[0]:step[0]^56,to=side?step[1]:step[1]^56;
                                if(x.from==from&&x.to==to&&x.promotion<0&&s.kind(from)==step[2]&&(s.colors[side]&bit(from)))return true;
                            }
                            return false;
                        };
                        // Fresh (FOW_STEALTH_FRESH=1): on stealth turns only a man still on its starting square may move, and the king
                        // only to castle, so that every man develops once and nothing shuffles.
                        auto fresh=[&](Move x){
                            if(!stealth_fresh)return true;
                            const State& s=bot->belief.states.front();
                            const int from=side?x.from:x.from^56,to=side?x.to:x.to^56;
                            switch(s.kind(x.from)){
                                case 0:return from/8==1;
                                case 1:return from==1||from==6;
                                case 2:return from==2||from==5;
                                case 3:return from==0||from==7;
                                case 4:return from==3;
                                case 5:return from==4&&(to==6||to==2);
                            }
                            return false;
                        };
                        if(chosen<actions.size())for(size_t a=0;a<actions.size();a++)
                            if(a==chosen||(setup?(scripted(actions[a])&&value[a]>=value[chosen]-stealth_slack)
                                 :stealth?(fresh(actions[a])&&value[a]>=value[chosen]-stealth_slack)
                                         :(unpredict_floor>0.&&mean[a]>=unpredict_floor*top&&value[a]>=value[chosen]-unpredict_slack)))open.push_back(a);
                        m.set("unpredictOpen",open.size());m.flag("stealthTurn",stealth);
                        if(open.size()>1){
                            const auto& states=bot->belief.states;const auto& weights=bot->belief.weights;
                            const bool weighted=weights.size()==states.size();
                            const size_t take=std::min(states.size(),std::max<size_t>(1,unpredict_boards));
                            std::vector<size_t> boards(states.size());
                            for(size_t i=0;i<boards.size();i++)boards[i]=i;
                            if(weighted&&take<boards.size())
                                std::partial_sort(boards.begin(),boards.begin()+take,boards.end(),[&](size_t a,size_t b){return weights[a]>weights[b];});
                            boards.resize(take);
                            Vec likely(actions.size(),0.),shown(actions.size(),0.);double mass=0.;
                            const double mine=side?1.:-1.;
                            for(size_t b:boards){
                                const State& s=states[b];
                                Move list[256];int count=0;
                                moves(s,s.turn,[&](Move x){if(count<256)list[count++]=x;});
                                if(count<2)continue;
                                std::vector<Move> all(list,list+count);std::vector<State> kids;kids.reserve(size_t(count));
                                for(int i=0;i<count;i++)kids.push_back(apply(s,list[i]));
                                Vec engine;bool have=false;
                                U theirs=s.pieces[5]&s.colors[!side];
                                if(theirs&&!attacked(s,__builtin_ctzll(theirs),side)){
                                    try{engine=bot->evaluators[0]->children(s,all,kids,now()+.2);have=engine.size()==size_t(count);}catch(...){have=false;}
                                }
                                policy::Context context(s,-1);
                                float z[256],best=-2.f,peak=-1e30f,total=0.f;
                                if(have)for(int i=0;i<count;i++)best=std::max(best,float(mine*engine[size_t(i)]));
                                for(int i=0;i<count;i++){
                                    int f[policy::SLOTS];policy::features(s,context,list[i],f);
                                    z[i]=move_table.score(f);
                                    if(have){
                                        const float v=float(mine*engine[size_t(i)]);
                                        z[i]+=engine_terms[0]*v+engine_terms[1]*std::min(best-v,.3f)
                                             +engine_terms[2]*(v>=best-1e-6f?1.f:0.f)+engine_terms[3]*(v>=best-.03f?1.f:0.f);
                                    }
                                    peak=std::max(peak,z[i]);
                                }
                                for(int i=0;i<count;i++){z[i]=std::exp(z[i]-peak);total+=z[i];}
                                for(int i=0;i<count;i++)z[i]/=total;
                                if(move_book.ready())if(const auto* entry=move_book.find(s))move_book.blend(*entry,list,count,z);
                                const double w=weighted?double(weights[b]):1.;
                                for(size_t a:open)for(int i=0;i<count;i++)
                                    if(list[i].from==actions[a].from&&list[i].to==actions[a].to&&list[i].promotion==actions[a].promotion){
                                        likely[a]+=w*double(z[i]);
                                        // would the opponent see the move: a capture, or a man on a square it looks at afterwards
                                        const bool capture=(s.colors[!side]&bit(list[i].to))!=0;
                                        if(capture||(::visible(kids[size_t(i)],!side)&bit(list[i].to)))shown[a]+=w;
                                        break;
                                    }
                                mass+=w;
                            }
                            if(mass>0.){
                                size_t pick=chosen;
                                if(setup){
                                    // The least likely of the set-up's moves that are open now (the chosen move stands only if it is one of them).
                                    bool have=scripted(actions[chosen]);
                                    for(size_t a:open){
                                        if(a==chosen)continue;
                                        if(!have||likely[a]<likely[pick]){pick=a;have=true;}
                                    }
                                }else if(stealth){
                                    // Prefer a move the opponent would not see on (nearly) any of these boards, then the least likely one.
                                    auto hidden=[&](size_t a){return shown[a]<=.05*mass;};
                                    for(size_t a:open){
                                        if(hidden(a)!=hidden(pick)){if(hidden(a))pick=a;continue;}
                                        if(likely[a]<likely[pick])pick=a;
                                    }
                                    m.set("stealthShown",shown[pick]/mass);
                                }else for(size_t a:open)if(likely[a]<likely[pick])pick=a;
                                m.set("unpredictChosen",likely[chosen]/mass);m.set("unpredictPick",likely[pick]/mass);
                                bool swap=pick!=chosen&&(setup||likely[pick]<unpredict_ratio*likely[chosen]||(stealth&&shown[pick]<=.05*mass&&shown[chosen]>.05*mass));
                                if(swap&&weighted&&now()<deadline-.1){
                                    size_t scanned=0;
                                    Vec whole=bot->search->king_loss_shares(bot->belief,std::max(now()+.01,std::min(deadline-.05,now()+.2)),scanned);
                                    if(scanned&&whole.size()==actions.size()&&whole[pick]>whole[chosen]+.005)swap=false;
                                }
                                m.flag("unpredictSwitch",swap);
                                if(swap){m.text("unpredictSearchedMove",choice);choice=uci(actions[pick]);}
                            }
                        }
                    }catch(const std::exception&){m.flag("unpredictFailed",true);}   // the chosen move stands
                }
                if(layer.enabled && !empty && !prefix && choice!="-" && !bot->search->root_actions.empty()){
                    layer.sampled_belief=bot->belief.overflow_updates>0;
                    auto found=decision_layer(bot->belief.states,side,bot->search->root_actions,bot->search->root_values,
                                              bot->search->root_choice,seq,layer,
                                              std::max(now()+.02,std::min(deadline-.05,now()+.25)));
                    m.set("layerSearchedScore",found.searched_score);m.set("layerBestScore",found.best_score);
                    m.set("layerSearchedValue",found.searched_value);m.set("layerBestValue",found.best_value);
                    m.set("ownRiskSearched",found.searched_loss);m.set("ownRiskBest",found.best_loss);
                    m.set("ownRiskLeast",found.least_loss);m.set("ownRiskSafeMoves",found.safe_actions);
                    m.set("attackSearched",found.searched_attack);m.set("attackBest",found.best_attack);
                    m.set("attackBestHang",found.best_hang);m.set("layerBoards",found.boards);
                    m.set("exposureSearched",found.searched_exposure);m.set("exposureBest",found.best_exposure);
                    m.set("seenSearched",found.searched_seen);m.set("seenBest",found.best_seen);
                    m.set("shownSearched",found.searched_shown);m.set("shownBest",found.best_shown);
                    m.set("layerValueSpread",found.value_spread);m.set("layerSearchedRank",found.searched_rank);
                    m.set("layerDistinctValues",found.distinct_values);
                    m.set("legalMoves",found.actions);m.flag("layerOverride",found.overridden);
                    if(found.overridden){m.text("layerSearchedMove",choice);choice=uci(found.move);}
                }
                if(no_repeat>0. && !empty && !prefix && choice!="-" && !own_now.empty() && bot->search->root_actions.size()>1
                   && bot->search->root_values.size()==bot->search->root_actions.size()){
                    // No repeat. A game is drawn when the true position stands a third time, and that needs our own men
                    // to stand a third time as they did. The search does not see the game's past, so here: when the
                    // chosen move would set our men as they stood at the start of no_repeat or more of our earlier turns
                    // and we are not clearly worse, play instead the best move that does not, if its value re-read with
                    // its exact chance of losing the king is within the slack and that chance is no higher.
                    try{
                        const auto& actions=bot->search->root_actions;const Vec& value=bot->search->root_values;
                        auto placed=[&](const Move& mv){
                            std::string s=own_now;const char man=s[mv.from];s[mv.from]='-';
                            char put=man;
                            if(mv.promotion>=0){put=symbols[mv.promotion];if(put>='a'&&put<='z'&&side)put=char(put-'a'+'A');if(put>='A'&&put<='Z'&&!side)put=char(put-'A'+'a');}
                            s[mv.to]=put;
                            if((man=='K'||man=='k')&&std::abs(mv.to%8-mv.from%8)==2){
                                const int rank=mv.from/8*8;const bool short_side=mv.to%8>mv.from%8;
                                const int rook_from=rank+(short_side?7:0),rook_to=rank+(short_side?5:3);
                                s[rook_to]=s[rook_from];s[rook_from]='-';
                            }
                            return s;
                        };
                        auto times=[&](const std::string& s){size_t n=0;for(const auto& t:own_trail)n+=t==s;return n;};
                        size_t chosen=actions.size();
                        for(size_t a=0;a<actions.size();a++)if(uci(actions[a])==choice)chosen=a;
                        if(chosen<actions.size()){
                            const size_t seen=times(placed(actions[chosen]));
                            m.set("repeatSeen",double(seen));
                            if(double(seen)>=no_repeat&&value[chosen]>=no_repeat_floor
                               &&bot->belief.weights.size()==bot->belief.states.size()&&now()<deadline-.08){
                                size_t scanned=0;
                                const Vec whole=bot->search->king_loss_shares(bot->belief,std::max(now()+.01,std::min(deadline-.05,now()+.15)),scanned);
                                if(scanned&&whole.size()==actions.size()){
                                    auto reread=[&](size_t a){return -whole[a]+(1.-whole[a])*value[a];};
                                    size_t pick=chosen,open=0;double best=-2.;
                                    for(size_t a=0;a<actions.size();a++){
                                        if(a==chosen||double(times(placed(actions[a])))>=no_repeat)continue;
                                        if(whole[a]>whole[chosen]+.005||reread(a)<reread(chosen)-no_repeat_slack)continue;
                                        open++;if(reread(a)>best){best=reread(a);pick=a;}
                                    }
                                    m.set("repeatOpen",double(open));
                                    if(pick!=chosen){
                                        m.flag("repeatAvoided",true);m.text("repeatMove",choice);m.set("repeatCost",reread(chosen)-best);
                                        choice=uci(actions[pick]);
                                    }
                                }
                            }
                        }
                    }catch(const std::exception&){m.flag("repeatFailed",true);}   // the chosen move stands
                }
                if(prefix){
                    if(empty || choice=="-")throw std::runtime_error("prefix failed");
                    bot->record_move(parse_move(forced));choice=forced;
                    if(model)model->events.push_back(forced);
                }
                m.set("beliefSeconds",elapsed);m.set("beliefKeep",bot->belief.keep);m.set("beliefTrims",bot->belief.trims);m.set("beliefWeightedSeconds",bot->belief.weighted_seconds);m.set("beliefWeightedFailures",bot->belief.weighted_failures);m.set("engineBoards",bot->belief.engine_last);m.set("engineBoardsAll",bot->belief.engine_parents);m.set("engineFailures",bot->belief.engine_failures);m.set("engineSeconds",bot->belief.engine_time);m.set("beliefCapacity",bot->belief.capacity);m.set("beliefVerified",bot->belief.verified);m.set("beliefRepairs",bot->belief.repairs);m.set("beliefFastSeconds",bot->belief.fast_seconds);m.set("beliefPlainSeconds",bot->belief.plain_seconds);m.set("positions",current);m.flag("empty",empty);
                bot->last_metrics=m;bot->add_metrics();m=bot->last_metrics;
            }
            m.set("seq",seq);m.text("choice",choice);std::cout<<m.json()<<std::endl;
        }
    }catch(const std::exception& e){std::cerr<<"brain: "<<e.what()<<std::endl;return 1;}
}
