"""Install the experimental opponent policy into an extracted, hash-checked RC12c."""
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent


def replace(text, before, after, count=1):
    if text.count(before) != count:
        raise ValueError(f"Parent source mismatch near {before[:80]}")
    return text.replace(before, after)


def install(package):
    native = package / 'native'
    shutil.copy2(HERE/'private_features.hpp', native/'private_features.hpp')
    search = native/'search.hpp'
    src = replace(search.read_text(), 'namespace obscuro {', '#include "private_features.hpp"\n\nnamespace obscuro {')
    src = replace(src, '    Vec exploration(const Vec* strategy=nullptr) const {', '''
    // The strategic policy maximizes the opponent's utility on its free share.
    // Values, realizations and simulated replies use the full mixture.
    Vec model_reply, realized_reply;
    double model_share=0.;
    const Vec& played() const { return model_reply.empty()?rm.strategy:realized_reply; }

    void refresh_reply() {
        if(model_reply.empty())return;
        realized_reply.resize(model_reply.size());
        for(size_t i=0;i<model_reply.size();++i)
            realized_reply[i]=(1.-model_share)*rm.strategy[i]+model_share*model_reply[i];
    }

    void set_reply(const std::string& view,int fullmove,const policy::Table& table,double share) {
        auto features=move_memory::describe(view,player,fullmove,actions,{},table);
        Vec probabilities;
        for(const auto& feature:features)probabilities.push_back(feature.probability);
        Vec ranked=probabilities;
        size_t cutoff=std::min<size_t>(4,ranked.size())-1;
        std::nth_element(ranked.begin(),ranked.begin()+cutoff,ranked.end(),std::greater<double>());
        for(auto& p:probabilities)if(p<ranked[cutoff])p=0.;
        model_reply=normalized(std::move(probabilities));
        model_share=share;
        refresh_reply();
    }

    Vec exploration(const Vec* strategy=nullptr) const {''')
    src = replace(src, 'if(update)info.rm.observe(entry.utility);',
                  'if(update){info.rm.observe(entry.utility);info.refresh_reply();}')
    src = replace(src, 'node->info->rm.strategy[i]', 'node->info->played()[i]', 2)
    src = replace(src, 'const auto& p=info.rm.strategy;', 'const auto& p=info.played();')
    src = replace(src, 'dot(info.rm.strategy,info.cf_values)', 'dot(info.played(),info.cf_values)')
    src = replace(src, 'double p=info.rm.strategy[i];','double p=info.played()[i];')
    src = replace(src, 'info.exploration():info.rm.strategy','info.exploration():info.played()',2)
    src = replace(src, '    double leaf_silent=0.;','''    double reply_share=0.;
    const policy::Table* reply_table=nullptr;
    size_t reply_sets=0;
    double leaf_silent=0.;''')
    src = replace(src, 'leaf_silent=o.leaf_silent;', 'leaf_silent=o.leaf_silent;reply_share=o.reply_share;reply_table=o.reply_table;')
    src = replace(src,'                entry=infos.emplace(id,std::move(info)).first;', '''                if(reply_share>0. && info->player!=me && info->actions.size()>1){
                    info->set_reply(::observation(node->board,info->player),node->board.fullmove,*reply_table,reply_share);
                    ++reply_sets;
                }
                entry=infos.emplace(id,std::move(info)).first;''',2)
    src = replace(src,'        m.set("sampleCandidates",','        if(reply_share>0.)m.set("privateReplySets",reply_sets);\n        m.set("sampleCandidates",')
    search.write_text(src)
    brain = native/'brain.cpp'
    src = replace(brain.read_text(),'        if(const char* text=std::getenv("FOW_BOOK_FILE")){','''        const double reply_share=setting("FOW_PRIVATE_REPLY_SHARE",0.);
        if(!std::isfinite(reply_share)||reply_share<0.||reply_share>1.||
           (reply_share>0. && move_table.weight.empty()))throw std::runtime_error("Invalid private reply model");
        if(const char* text=std::getenv("FOW_BOOK_FILE")){''')
    src = replace(src,'bot->search->leaf_silent=leaf_silent;',
                  'bot->search->leaf_silent=leaf_silent;bot->search->reply_share=reply_share;bot->search->reply_table=&move_table;')
    brain.write_text(src)
    launch=package/'launch.py'
    src=launch.read_text().replace('fogitos-v11-rc12c','fogitos-v11-rc17')
    launch.write_text(replace(src,'DEFAULTS = {','DEFAULTS = {\n    "FOW_PRIVATE_REPLY_SHARE": "0.20",'))
    with (package/'README.md').open('a') as out:
        out.write('\n## v11-RC17\nThe search models 20% of each simulated opponent decision with the frozen move table on that player’s visible board and legal menu. The remaining 80% is solved. The top four table replies, including ties, share the modeled mass.\n')
