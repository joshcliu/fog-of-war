"""Budget-limited complete-belief tactical check, applied to the hash-verified RC13 source."""
from pathlib import Path


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Unexpected native source near ' + old[:70])
    return text.replace(old, new)


def patch_candidate(text):
    changes = [
        ('const int deep_depth=', 'bool complete_support=setting("FOW_COMPLETE_SUPPORT",0.)>0.;\n        const int deep_depth='),
        ('Metrics m;std::string choice="-";', '''Metrics m;std::string choice="-";
            double verify_slice=0.,verify_deadline=0.;
            bool king_override=false;'''),
        ('const double part=prefix?whole:whole/double(extras.size()+1);', '''if(complete_support && deep_depth>0 && !prefix && rounds==0 && extras.empty() &&
                           seq>=12 && bank>=12. && current>0 && current<=32){
                            verify_slice=std::min(.6,.25*whole);
                            verify_deadline=std::min(deadline-.25,now()+whole);
                        }
                        const double part=prefix?whole:(whole-verify_slice)/double(extras.size()+1);'''),
        ('m.flag("kingOverride",replace);', 'm.flag("kingOverride",replace);king_override=replace;'),
        ('if(deep_depth>0 && !empty', '''if(complete_support && verify_slice>0.){
                    m.set("completeSupportSlice",verify_slice);m.set("completeSupportWorlds",current);
                }
                if(deep_depth>0 && (!complete_support || (verify_slice>0. && !king_override && now()<verify_deadline)) && !empty'''),
        ('stop=std::min(deadline-.25,began+deep_seconds);','stop=complete_support?std::min(verify_deadline,began+verify_slice):std::min(deadline-.25,began+deep_seconds);'),
        ('if(mass>0.&&chosen<actions.size()){', '''const bool all_done=mass>0. && chosen<actions.size() && used==states.size() &&
                            picks.size()==std::min<size_t>(4,actions.size()) && now()<stop;
                        if(complete_support)m.flag("completeSupportDone",all_done);
                        if(mass>0.&&chosen<actions.size()&&(!complete_support||all_done)){'''),
        ('if(replace&&weighted&&now()<deadline-.1){', '''if(complete_support && replace){
                                double difference=0.;
                                for(size_t i=0;i<states.size();i++){
                                    policy::KingWatch watch(states[i],side);
                                    const bool was=policy::king_falls(states[i],watch,actions[picks[0]],side);
                                    const bool would=policy::king_falls(states[i],watch,actions[picks[best]],side);
                                    difference+=(weighted?double(weights[i]):1.)*(int(would)-int(was));
                                }
                                if(difference>0. || now()>=stop)replace=false;
                            }
                            if(!complete_support&&replace&&weighted&&now()<deadline-.1){'''),
        ('if(best!=0&&table.size()==actions.size()','if(!complete_support&&best!=0&&table.size()==actions.size()'),
        ('m.flag("deepOverride",replace);','if(complete_support&&now()>=stop)replace=false;\n                            m.flag("deepOverride",replace);'),
    ]
    for old,new in changes:
        text=once(text,old,new)
    return text


def patch_lab(text, native, snapshot):
    # The transport exists only in the separate laboratory binary. Both descendants
    # retain their solver, belief, and native caches, and restart external engines.
    header=once(snapshot,'inline void snapshot(','template<class Restore> inline void snapshot(')
    header=once(header,'Fallback& fallback,bool empty){','Fallback& fallback,bool empty,Restore restore){')
    header=once(header,'if(agent)for(auto& e:agent->evaluators)e->restart();',
                'if(agent)for(auto& e:agent->evaluators)e->restart();\n    restore();')
    (native/'snapshot.hpp').write_text(header)
    text=once(text,'using namespace obscuro;','#include "snapshot.hpp"\nusing namespace obscuro;')
    hook='''            if(line=="LABVERIFY"){
                complete_support=true;
                std::cout<<"{\\"armed\\":true}"<<std::endl;continue;
            }
            if(line.rfind("LABSNAP ",0)==0){
                const bool has_model=bool(model);
                const bool bound=has_model && bot && bot->search && bot->search->sampler_client==model.get();
                std::vector<std::string> history;
                if(has_model){history=std::move(model->events);model.reset();}
                lab::snapshot(line.substr(8),bot.get(),fallback,empty,[&](){
                    if(has_model){
                        model=std::make_unique<PlacementClient>(side);
                        model->events=std::move(history);
                        if(!model->events.empty())model->evaluate({Placement{}},now()+60.);
                        if(bound)bot->search->sampler_client=model.get();
                    }
                });
                continue;
            }
'''
    # Control and prefix keep RC13's original depth-0 behavior even though the
    # diagnostic clone will turn the depth-6 verifier on after the fork.
    text=once(text,'if(deep_depth>0 && (!complete_support','if(complete_support && deep_depth>0 && (!complete_support')
    return once(text,'            size_t seq,count;',hook+'            size_t seq,count;')

