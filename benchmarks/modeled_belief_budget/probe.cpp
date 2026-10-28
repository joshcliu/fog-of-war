// One shared private reference, twenty isolated filters. Truth never enters.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
uint64_t hash_state(const State& s){uint64_t h=14695981039346656037ULL;for(unsigned char c:to_fen(s)){h^=c;h*=1099511628211ULL;}return h;}
std::string key(const State& s){std::ostringstream out;out<<std::hex<<hash_state(s);return out.str();}
Metrics sampling(const Pool& pool,const StateWeights* weights,int stream,int query){
    Metrics result,hits;std::map<std::string,int> counts;size_t count=std::min(size_t(256),pool.states.size());double elapsed=0;
    for(int trial=0;trial<16;trial++){
        RNG random(801000001ULL+10000ULL*stream+100ULL*query+trial);double start=now();std::vector<SampledState> sample;
        if(weights)sample=model_unique_sample(pool.states,count,*weights,random,[](size_t){return true;},infinity);
        else for(auto i:sample_indices(pool.states.size(),count,random))sample.push_back({i,1.});
        elapsed+=now()-start;std::unordered_set<size_t> unique;
        for(auto s:sample){if(s.mass!=1.||!unique.insert(s.index).second)throw std::runtime_error("Invalid root sample");counts[key(pool.states[s.index])]++;}
        if(sample.size()!=count)throw std::runtime_error("Incomplete root sample");
    }
    for(auto& [h,n]:counts)hits.set(h,n);result.fields["hits"]=hits.json();result.set("distinct",count);result.set("seconds",elapsed/16);return result;
}
int main(int argc,char** argv){initialize();try{
    if(argc!=2)throw std::runtime_error("Expected support directory");
    int side,stream;std::cin>>side>>stream;Pool pool(side,1000000);RNG reductions(80000001ULL+stream);
    const char* names[]={"S35","S250","L35","L250","U250"};
    std::vector<std::unique_ptr<BudgetModel>> models;
    for(int rep=0;rep<4;rep++)for(int arm=0;arm<5;arm++){
        auto m=std::make_unique<BudgetModel>(side,80010001ULL+100*stream+rep);
        m->limit=arm<2?256:4096;m->cap=(arm==0||arm==2)?.035:.25;m->use_policy=arm!=4;models.push_back(std::move(m));
    }
    bool valid=true;int reduced=0;std::string error,line;std::vector<std::string> views;std::optional<Move> own;
    std::getline(std::cin,line);
    while(std::getline(std::cin,line)){
        if(line.rfind("observe ",0)==0)views.push_back(line.substr(8));
        else if(line.rfind("move ",0)==0){if(own)throw std::runtime_error("Two pending own moves");own=parse_move(line.substr(5));}
        else if(line.rfind("turn ",0)==0){
            std::istringstream input(line.substr(5));int ply,query;double remaining,increment;
            if(!(input>>ply>>remaining>>increment>>query)||views.empty())throw std::runtime_error("Malformed private turn");
            double reference_start=now();
            if(valid){
                if(own)move_pool(pool,uci(*own));
                for(auto& view:views){
                    if(!valid)break;
                    try{observe_pool(pool,view);}
                    catch(const std::runtime_error& e){
                        error=e.what();
                        if(error=="Native belief: capacity"){
                            retain(pool,4096,reductions);reduced++;
                            try{observe_pool(pool,view);}
                            catch(const std::runtime_error& retry){error=retry.what();valid=false;}
                        }else if(error=="Native belief: empty")valid=false;else throw;
                        if(!valid&&error!="Native belief: empty"&&error!="Native belief: capacity")throw;
                    }
                }
            }
            double reference_seconds=now()-reference_start;
            Metrics turn;turn.text("type","turn");turn.set("ply",ply);turn.set("remaining",remaining);turn.set("referenceSeconds",reference_seconds);
            turn.flag("validReference",valid);turn.set("referenceStates",valid?pool.states.size():0);turn.text("referenceError",error);turn.set("reductions",reduced);
            double budget=BudgetModel::turn_budget(remaining,increment);
            for(int rep=0;rep<4;rep++)for(int offset=0;offset<5;offset++){
                int arm=(offset+stream+rep)%5;auto& m=*models[rep*5+arm];
                m.begin(budget,now()+std::max(.001,.35*budget));m.update(own,views);if(valid)m.reseed(pool);
                turn.fields[std::string(names[arm])+"-"+std::to_string(rep)]=m.metrics().json();
            }
            std::cout<<turn.json()<<std::endl;views.clear();own.reset();
            if(query>=0){
                Metrics row;row.text("type","query");row.set("ply",ply);row.set("queryIndex",query);row.flag("valid",valid);row.set("states",valid?pool.states.size():0);
                if(valid){
                    std::ofstream out(std::string(argv[1])+"/support-"+std::to_string(ply)+".bin",std::ios::binary);
                    for(auto& s:pool.states){uint64_t h=hash_state(s);for(int i=0;i<8;i++)out.put(char((h>>(8*i))&255));}out.close();if(!out)throw std::runtime_error("Support output failed");
                    row.fields["I"]=sampling(pool,nullptr,stream,query).json();
                }
                for(int rep=0;rep<4;rep++)for(int arm=0;arm<5;arm++){
                    auto& m=*models[rep*5+arm];Metrics item=m.metrics(),posterior;double squares=0;
                    if(m.valid)for(auto& [s,w]:m.weights){posterior.set(key(s),w);squares+=w*w;}
                    item.fields["posterior"]=posterior.json();item.set("ESS",squares>0?1./squares:0);
                    if(valid)item.fields["sampling"]=sampling(pool,m.valid?&m.weights:nullptr,stream,query).json();
                    row.fields[std::string(names[arm])+"-"+std::to_string(rep)]=item.json();
                }
                std::cout<<row.json()<<std::endl;
            }
        }else if(!line.empty())throw std::runtime_error("Invalid private command");
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
