void update_reference_views(double started,double remaining) {
    bool empty=false;
    for(const auto& view:observations){
        if(spare)spare->record(false,view);
        if(!empty){
            const auto previous=belief.overflow_updates;
            if(fb_observe(&belief,view.c_str(),0.)){
                if(belief.error!="empty"||!spare||spare->anchor.states.empty())
                    throw std::runtime_error("Native belief: "+belief.error);
                empty=true;
            }else if(spare && belief.overflow_updates!=previous){
                spare->snapshot(belief);
            }
            peak=std::max(peak,belief.states.size());
        }
        history=recall.append(history,"o:"+view);
    }
    observations.clear();
    if(!empty)return;
    if(!spare->restore(belief,remaining-(now()-started)))
        throw std::runtime_error("Native belief: empty after deep reserve");
    auto generation=search->generation;
    reset_search();search->generation=generation;
}
