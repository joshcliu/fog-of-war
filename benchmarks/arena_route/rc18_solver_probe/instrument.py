"""Add read-only counters to predictive regret matching on an extracted stock package."""
import hashlib


def install(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != '95ac31ab3449db25966da2d56ba365f6f42c5d6c0dc380f115434474e6087f87':
        raise ValueError('Unexpected stock search source')
    source = path.read_text()
    changes = {
        'struct PRM {': '''struct ResetCounts {
    uint64_t updates=0, zero=0, meaningful=0, late=0, last_zero=0, last_meaningful=0;
};
inline thread_local ResetCounts probe_root, probe_inside;
inline thread_local const void* probe_actual=nullptr;
struct PRM {
    bool probe_last_zero=false;''',
        'strategy=normalized(std::move(positive));updates++;': '''probe_last_zero = std::all_of(positive.begin(),positive.end(),[](double p){return p<=0.;});
        strategy=normalized(std::move(positive));updates++;''',
        'if(update)info.rm.observe(entry.utility);': '''if(update){
            const auto strongest=*std::max_element(info.rm.strategy.begin(),info.rm.strategy.end());
            const uint64_t prior_updates=info.rm.updates;
            info.rm.observe(entry.utility);
            if(info.rm.strategy.size()>1){
                auto& counter=probe_actual==&info?probe_root:probe_inside;
                counter.updates++;
                counter.last_zero=info.rm.probe_last_zero;
                counter.last_meaningful=0;
                if(info.rm.probe_last_zero){
                    counter.zero++;
                    auto limits=std::minmax_element(info.utilities.begin(),info.utilities.end());
                    if((*limits.second-*limits.first)>.05 &&
                       strongest-1./info.rm.strategy.size()>=.20){
                        counter.meaningful++;
                        counter.last_meaningful=1;
                        if(prior_updates>=10)counter.late++;
                    }
                }
            }
        }''',
        'construct(belief,history);phase="solve";double constructed=now();': '''construct(belief,history);phase="solve";double constructed=now();
        probe_root={};probe_inside={};probe_actual=actual.get();''',
        'Metrics m;m.text("implementation","cpp");': '''Metrics m;m.text("implementation","cpp");
        for(bool root:{false,true}){
            const auto& c=root?probe_root:probe_inside;
            const std::string prefix=root?"rootProbe":"interiorProbe";
            m.set(prefix+"Updates",c.updates);m.set(prefix+"Zero",c.zero);
            m.set(prefix+"Meaningful",c.meaningful);m.set(prefix+"Late",c.late);
            if(root){
                m.set(prefix+"LastZero",c.last_zero);
                m.set(prefix+"LastMeaningful",c.last_meaningful);
            }
        }'''
    }
    for old, new in changes.items():
        if source.count(old) != 1:
            raise ValueError(('Unexpected edit site', old))
        source = source.replace(old, new)
    path.write_text(source)
