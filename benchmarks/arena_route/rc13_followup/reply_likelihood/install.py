"""Cache the evaluation assigned at birth and optionally use it for carried-board likelihoods."""
import hashlib
from pathlib import Path
import shutil


def edit(path, expected, replacements):
    if path.is_symlink() or path.stat().st_nlink != 1 or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Unexpected parent source: {path}")
    source = path.read_text()
    for before, after in replacements:
        if source.count(before) != 1:
            raise ValueError(f"Missing or ambiguous insertion: {before}")
        source = source.replace(before, after)
    path.write_text(source)


def install(native):
    edit(native / "search.hpp", "95ac31ab3449db25966da2d56ba365f6f42c5d6c0dc380f115434474e6087f87", [
        ("double value=0.;\n    bool terminal", "double value=0., initial_value=0.;\n    bool terminal"),
        ("node->value=result.value_or", "node->initial_value=node->value=result.value_or"),
        ("children[i]->value=leaf;", "children[i]->initial_value=children[i]->value=leaf;"),
        ("children[i]->value=worth;", "children[i]->initial_value=children[i]->value=worth;"),
        ("int final_rule=0;", "bool fixed_likelihood_depth=false;\n    int final_rule=0;"),
        ("budget_from_start=o.budget_from_start;", "fixed_likelihood_depth=o.fixed_likelihood_depth;budget_from_start=o.budget_from_start;"),
        ("    std::vector<Root> harvest(int target_ply,Hist actual_history) {", """    Vec opponent_likelihood(const NodePtr& node, bool fixed_depth) const {
        Vec scores;
        scores.reserve(node->children.size());
        for(const auto& child:node->children)scores.push_back(-(fixed_depth?child->initial_value:child->value));
        if(scores.empty() || like_temp<=0.)throw std::logic_error("No reply likelihood available");
        const double best=*std::max_element(scores.begin(),scores.end());
        double total=0.;
        for(double& score:scores){score=std::exp((score-best)/like_temp);total+=score;}
        for(double& score:scores)score=.9*score/total+.1/scores.size();
        return scores;
    }
    std::vector<Root> harvest(int target_ply,Hist actual_history) {"""),
        ("""            size_t n=node->children.size();Vec result(n);double best=-infinity;
            for(auto& child:node->children)best=std::max(best,-child->value);
            double total=0.;
            for(size_t i=0;i<n;i++){result[i]=std::exp((-node->children[i]->value-best)/like_temp);total+=result[i];}
            for(auto& x:result)x=.9*x/total+.1/n;
            return result;""", "            return opponent_likelihood(node,fixed_likelihood_depth);"),
    ])
    edit(native / "brain.cpp", "64aa4c11cf61dd5ec6493253a0e3d034fa9f4732f86c94daa604b404978d7eb8", [
        ("using namespace obscuro;", '#ifdef FOW_REPLY_LIKELIHOOD_LAB\n#include "readout.hpp"\n#endif\nusing namespace obscuro;'),
        ("const double leaf_silent=setting(", 'const bool fixed_likelihood_depth=setting("FOW_LIKELIHOOD_FIXED_DEPTH",0.)!=0.;\n        const double leaf_silent=setting('),
        ("bot->search->leaf_silent=leaf_silent;", "bot->search->fixed_likelihood_depth=fixed_likelihood_depth;bot->search->leaf_silent=leaf_silent;"),
        ("            size_t seq,count;", """#ifdef FOW_REPLY_LIKELIHOOD_LAB
            if(line.rfind("LIKELIHOOD ",0)==0){
                std::istringstream query(line.substr(11));std::string move,view;
                if(!(query>>move>>view)||view.size()!=64)throw std::invalid_argument("malformed private query");
                if(!bot||empty||!bot->search||!bot->search->actual)std::cout<<"{}"<<std::endl;
                else std::cout<<reply_likelihood::predict(*bot,move,view).json()<<std::endl;
                continue;
            }
#endif
            size_t seq,count;"""),
    ])
    shutil.copyfile(Path(__file__).with_name("readout.hpp"), native/"readout.hpp")
