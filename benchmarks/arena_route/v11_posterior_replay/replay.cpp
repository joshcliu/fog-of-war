#include "belief.cpp"
#include "adaptive.hpp"
#include <iomanip>

using namespace obscuro;
const char* start_fen="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

void describe(const State& state,bool side,std::ostream& out){
    if(state.turn!=side)throw std::runtime_error("audit/roster side mismatch");
    U enemy=state.pieces[5]&state.colors[!side];
    if(!enemy)throw std::runtime_error("missing enemy king");
    const policy::KingWatch watch(state,side);
    std::vector<std::string> bad,legal;
    moves(state,side,[&](Move m){
        auto action=uci(m);legal.push_back(action);
        if(!(enemy&bit(m.to))&&policy::king_falls(state,watch,m,side))bad.push_back(action);
    });
    auto csv=[&](const std::vector<std::string>& items){
        if(items.empty())out<<"-";
        for(size_t i=0;i<items.size();++i)out<<(i?",":"")<<items[i];
    };
    out<<to_fen(state)<<'\t'<<__builtin_ctzll(enemy)<<'\t';csv(bad);out<<'\t';csv(legal);
}

struct Driver {
    bool side,empty=false;
    const uint64_t seed;
    policy::Table table;
    policy::Book book;
    Pool stock;
    ReserveHistory spare;
    std::vector<std::unique_ptr<Evaluator>> engines;
    Driver(std::string release,bool side_,uint64_t seed_,bool mock):
        side(side_),seed(seed_),stock(side_,4000000),spare(side_,seed_){
        if(!table.load(release+"/model/policy.bin")||!book.load(release+"/model/book.bin"))
            throw std::runtime_error("missing stock tables");
        stock.table=&table;stock.book=&book;stock.keep=100000;stock.mix=.1f;
        stock.repair=true;stock.threads=3;stock.overflow_seed=seed;stock.overflow_sample=262144;stock.spare_limit=262144;
        stock.engine_top=2000;stock.engine_seconds=.8;
        const float terms[]={2.816f,-7.948f,.032f,.358f};std::copy(terms,terms+4,stock.engine_terms);
        for(size_t i=0;i<2;++i){
            engines.push_back(std::make_unique<Evaluator>(release+"/bin/stockfish14",mock));
            stock.engines.push_back([this,i](const State& s,const std::vector<Move>& list,std::vector<float>& out){
                U king=s.pieces[5]&s.colors[!s.turn];
                if(!king||attacked(s,__builtin_ctzll(king),s.turn))return false;
                std::vector<State> boards;boards.reserve(list.size());
                for(Move m:list)boards.push_back(::apply(s,m));
                auto v=engines[i]->children(s,list,boards,now()+.25);
                out.clear();
                for(double a:v)out.push_back(float(a*(s.turn?1.:-1.)));
                return true;
            });
        }
    }
    void record(const std::string& text){
        if(!empty&&fb_move(&stock,text.c_str()))throw std::runtime_error(stock.error);
        spare.record(true,text);
    }
    std::string roster(const Pool& pool,uint64_t draw_seed){
        Recall recall;RNG random(draw_seed);Search sampled(side,recall,engines,random,128);
        sampled.weight_select(pool,128,96);
        std::vector<std::pair<size_t,double>> ordered;double sum=0.;
        for(const auto& item:sampled.weight_selected){
            ordered.emplace_back(item.second.second,item.second.first);sum+=item.second.first;
        }
        std::sort(ordered.begin(),ordered.end());
        if(ordered.size()!=std::min(size_t(128),pool.states.size())||!(sum>0.))throw std::runtime_error("invalid root draw");
        std::ostringstream out;out<<std::setprecision(17)<<ordered.size()<<'\n';
        for(const auto& [index,mass]:ordered){
            describe(pool.states.at(index),side,out);out<<'\t'<<mass/sum<<'\n';
        }
        return out.str();
    }
    size_t probabilities(ReplayHooks& hooks){
        std::cout<<"BATCH "<<hooks.selected.size()<<'\n';
        for(const auto& [id,r]:hooks.selected){
            if(r.moves.size()!=r.prior.size()||r.moves.empty())throw std::runtime_error("incomplete refined parent");
            std::cout<<id<<' '<<r.view;
            for(size_t i=0;i<r.moves.size();++i)std::cout<<' '<<r.moves[i]<<':'<<std::setprecision(9)<<r.prior[i];
            std::cout<<'\n';
        }
        std::cout<<std::flush;
        size_t identical=0;
        for(auto& item:hooks.selected){
            std::string text;
            if(!std::getline(std::cin,text))throw std::runtime_error("missing posterior probability response");
            std::istringstream input(text);size_t id;
            if(!(input>>id)||id!=item.first)throw std::runtime_error("posterior parent ID/order mismatch");
            ReplayParent& r=item.second;double total=0.,error=0.;
            for(size_t i=0;i<r.moves.size();++i){
                float q;
                if(!(input>>q)||!std::isfinite(q)||q+2e-7f<.1f/float(r.moves.size())||q>1.f)
                    throw std::runtime_error("posterior moved probability outside bounds");
                total+=q;r.prob.push_back(q);
                const float base=.9f*r.prior[i]+.1f/float(r.moves.size());
                error=std::max(error,std::abs(double(q-base)));
            }
            std::string extra;
            if(input>>extra||std::abs(total-1.)>1e-4)throw std::runtime_error("invalid posterior probability vector");
            r.identity=error<=2e-7;
            identical+=r.identity;
        }
        return identical;
    }
    void observe(const std::string& view,double bank,const std::string& marker){
        if(view.size()!=64||!std::isfinite(bank)||bank<0.)throw std::runtime_error("invalid observation");
        const bool audit=marker!="-";
        const uint64_t draw=audit?std::stoull(marker):0;
        const size_t parents=empty?0:stock.states.size();
        const bool fork=audit&&!empty;
        if(fork&&(!stock.started||stock.pending))throw std::runtime_error("fork must be on an opponent observation");
        stock.capacity=std::max(stock.overflow_sample,std::min(size_t(4000000),size_t(14000.*std::max(1.,bank))));
        ReplayHooks hooks;std::optional<Pool> learned;
        const size_t stock_threads=stock.threads;
        if(fork){stock.threads=1;learned=stock;replay_hooks=&hooks;}
        const auto failures=stock.weighted_failures, before_updates=stock.weighted_updates,over=stock.overflow_updates;
        spare.record(false,view);
        const double begin=now();
        if(!empty&&fb_observe(&stock,view.c_str(),0.)){
            if(stock.error!="empty")throw std::runtime_error("stock: "+stock.error);
            empty=true;stock.states.clear();stock.weights.clear();
        }
        const bool weighted=stock.weighted_updates>before_updates;
        if(stock.weighted_failures!=failures)throw std::runtime_error("stock weighted update error");
        if(stock.overflow_updates!=over)spare.snapshot(stock);
        if(empty&&!spare.anchor.states.empty()&&spare.restore(stock,bank)){
            empty=false;stock.weights.clear();
        }
        const double stock_time=now()-begin;
        replay_hooks=nullptr;stock.threads=stock_threads;
        bool available=fork&&weighted&&!empty&&stock.weights.size()==stock.states.size();
        size_t inactive=0,identical=0;double model_time=0.,reapply=0.,draw1=0.,draw2=0.;
        std::string a="0\n",b="0\n";
        if(audit){
            // Select before the stock filter and never refill from lower-ranked
            // parents. A parent with zero surviving children has no mass to correct.
            if(!available)hooks.selected.clear();
            else for(auto it=hooks.selected.begin();it!=hooks.selected.end();){
                if(it->second.moves.empty()){++inactive;it=hooks.selected.erase(it);}
                else ++it;
            }
            const double exchange=now();
            identical=probabilities(hooks);model_time=now()-exchange;
            if(available){
                auto started=now();
                hooks.apply=true;replay_hooks=&hooks;
                int rc=observe_weighted(*learned,view.c_str());
                replay_hooks=nullptr;
                if(rc)throw std::runtime_error("paired weighted update failed: "+learned->error);
                reapply=now()-started;
                if(identical==hooks.selected.size()&&(learned->states!=stock.states||learned->weights!=stock.weights))
                    throw std::runtime_error("identity intervention changed posterior");
                started=now();a=roster(stock,draw);draw1=now()-started;
                started=now();b=roster(*learned,draw);draw2=now()-started;
                if(identical==hooks.selected.size()&&a!=b)throw std::runtime_error("identity intervention changed draw");
            }
            std::cout<<"ARM stock "<<a<<"ARM learned "<<b;
        }
        std::cout<<std::setprecision(10)<<"DONE {\"available\":"<<(available?"true":"false")
                 <<",\"empty\":"<<(empty?"true":"false")<<",\"parents\":"<<parents
                 <<",\"refined\":"<<hooks.refined_count<<",\"rescored\":"<<hooks.selected.size()
                 <<",\"inactiveParents\":"<<inactive<<",\"identicalParents\":"<<identical<<",\"stockStates\":"<<stock.states.size()
                 <<",\"learnedStates\":"<<(available?learned->states.size():0)
                 <<",\"stockUpdateSeconds\":"<<stock_time<<",\"reapplySeconds\":"<<reapply
                 <<",\"modelWallSeconds\":"<<model_time<<",\"stockDrawSeconds\":"<<draw1
                 <<",\"learnedDrawSeconds\":"<<draw2<<"}"<<std::endl;
    }
};
int main(int argc,char** argv){
    try{
        initialize();
        if(argc==3&&std::string(argv[1])=="--audit"){
            bool side=std::string(argv[2])=="w";std::string line;
            while(std::getline(std::cin,line)){
                State s;
                if(line=="MOVES"||line.rfind("MOVES ",0)==0){
                    s=from_fen(start_fen);std::istringstream in(line.substr(5));std::string text;
                    while(in>>text){
                        auto action=parse_move(text);bool found=false;
                        moves(s,s.turn,[&](Move m){found|=uci(m)==text;});
                        if(!found)throw std::runtime_error("unplayable move in audit");
                        s=::apply(s,action);
                    }
                }else s=from_fen(line);
                describe(s,side,std::cout);std::cout<<std::endl;
            }
            return 0;
        }
        if(argc!=4&&argc!=5)throw std::runtime_error("expected release side seed");
        const std::string side=argv[2];
        if(side!="w"&&side!="b")throw std::runtime_error("expected w/b");
        const bool mock=argc==5&&std::string(argv[4])=="--fixture-zero-evaluator";
        if(argc==5&&!mock)throw std::runtime_error("bad fixture option");
        setenv("FOW_EVAL_COMMAND","evalmoves",1);setenv("FOW_CASTLE_NO_PV","1",1);
        Driver driver(argv[1],side=="w",std::stoull(argv[3]),mock);
        std::cout<<"READY"<<std::endl;std::string line;
        while(std::getline(std::cin,line)){
            std::istringstream in(line);std::string cmd,text,marker,extra;double bank;
            if(!(in>>cmd>>text))throw std::runtime_error("malformed private replay command");
            if(cmd=="M"&&!(in>>extra)){driver.record(text);std::cout<<"OK"<<std::endl;}
            else if(cmd=="O"&&(in>>bank>>marker)&&!(in>>extra))driver.observe(text,bank,marker);
            else throw std::runtime_error("unknown private replay command");
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
}
