// Research worker. Only the supervisor can commit a move to the referee.
#include "belief.cpp"
#include "adaptive.hpp"
#include "pressure.hpp"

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
        bool tactical=mode&&std::string(mode)=="tactical";
        if(role=="candidate" && (tactical || (mode&&std::string(mode)=="current"))){
            opt.worlds=32;model=std::make_unique<PlacementClient>(side);
        }
        Fallback fallback(side,opt.seed);
        std::unique_ptr<Agent> bot;
        if(role!="standby"){
            bot=std::make_unique<Agent>(side,opt);
            if(bot->spare)bot->belief.spare_limit=opt.overflow_sample;
        }
        bool empty=false;
        const char* setting=std::getenv("FOGITOS_HIDDEN_MOBILITY");
        const bool forecast_enabled=setting && std::string(setting)=="1";
        PressureForecast forecast(side);
        std::cout<<"READY"<<std::endl;
        std::string line;
        while(std::getline(std::cin,line)){
            size_t seq,count;double bank,deadline;
            std::string actual,forced,view;
            std::istringstream in(line);
            if(!(in>>seq>>actual>>forced>>bank>>deadline>>count)||count>2)throw std::runtime_error("bad turn");
            timespec stamp{};
            if(clock_gettime(CLOCK_MONOTONIC,&stamp))throw std::runtime_error("monotonic clock");
            deadline=now()+(deadline-(double(stamp.tv_sec)+stamp.tv_nsec*1e-9));
            if(actual!="-"){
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
                        if(fb_observe(&bot->belief,v.c_str(),0.)){
                            if(bot->belief.error!="empty")throw std::runtime_error(bot->belief.error);
                            empty=true;bot->belief.states.clear();
                        }else if(bot->belief.overflow_updates!=over)bot->spare->snapshot(bot->belief);
                        bot->peak=std::max(bot->peak,bot->belief.states.size());
                    }
                    bot->history=bot->recall.append(bot->history,"o:"+v);
                }
                if(empty && !bot->spare->anchor.states.empty() && now()<deadline){
                    if(bot->spare->restore(bot->belief,deadline-now())){
                        empty=false;auto gen=bot->search->generation;bot->reset_search();bot->search->generation=gen;
                    }
                }
                double elapsed=now()-started;
                const size_t current=bot->belief.states.size();
                double pressure=0.;
                if(forecast_enabled){
                    forecast.observe(views);
                    if(!views.empty() && seq+int(!side)>1)
                        pressure=forecast.probability(views.back(),seq,current);
                    bot->search->pressure_allowed=pressure>=pressure_threshold;
                }
                if(!empty && now()<deadline){
                    try{
                        int rounds=prefix?4:opt.rounds;
                        bot->search->sampler_client=model.get();bot->search->tactical_enabled=tactical;
                        auto result=bot->search->solve(bot->belief,bot->history,std::min(1.,std::max(.01,(bank-elapsed-.5)/2)),
                                                      rounds,!rounds,deadline);
                        choice=uci(result.first);m=std::move(result.second);
                    }catch(const Deadline&){bot->reset_search();}
                }
                if(prefix){
                    if(empty || choice=="-")throw std::runtime_error("prefix failed");
                    bot->record_move(parse_move(forced));choice=forced;
                    if(model)model->events.push_back(forced);
                }
                if(forecast_enabled){
                    m.set("opponentLargePoolProbability",pressure);
                    m.flag("pressureForecastActive",pressure>=pressure_threshold);
                }
                m.set("beliefSeconds",elapsed);m.set("positions",current);m.flag("empty",empty);
                bot->last_metrics=m;bot->add_metrics();m=bot->last_metrics;
            }
            m.set("seq",seq);m.text("choice",choice);std::cout<<m.json()<<std::endl;
        }
    }catch(const std::exception& e){std::cerr<<"brain: "<<e.what()<<std::endl;return 1;}
}
