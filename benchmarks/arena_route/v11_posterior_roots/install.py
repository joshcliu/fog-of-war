"""Install the research-only native patch into an extracted, pristine RC12c."""
import hashlib
import sys
from pathlib import Path


def changed(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Unexpected source around {before[:70]!r}")
    return source.replace(before, after)


def main(directory):
    native = Path(directory) / "native"
    expected = {
        "search.hpp": "95ac31ab3449db25966da2d56ba365f6f42c5d6c0dc380f115434474e6087f87",
        "brain.cpp": "64aa4c11cf61dd5ec6493253a0e3d034fa9f4732f86c94daa604b404978d7eb8",
    }
    for name, digest in expected.items():
        if hashlib.sha256((native/name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"{name} differs from frozen RC12c")
    inc = native / "posterior_roots.inc"
    if inc.exists():
        raise FileExistsError(inc)
    s = (native/"search.hpp").read_text()
    for before, after in (
        ('#include "live.inc"', '#include "posterior_roots.inc"\n#include "live.inc"'),
        ('        weight_dropped=0;\n        if(weighted_now', '        weight_dropped=0;\n        if(posterior_mode) return posterior_harvest(std::move(candidates),actual_history);\n        if(weighted_now'),
        ('void weight_select(const Pool& belief,size_t count,size_t top){',
         'void weight_select(const Pool& belief,size_t count,size_t top,RNG* private_draw=nullptr){'),
        ('        const double scale=double(n);\n        const size_t k=', '        const double scale=double(n);\n        auto board_weight=[&](size_t i){return belief.weights.size()==n?double(belief.weights[i]):1./scale;};\n        const size_t k='),
        ('keys.emplace_back(double(belief.weights[i]),i)', 'keys.emplace_back(board_weight(i),i)'),
        ('keys[j].first/=std::max(1e-12,std::generate_canonical<double,53>(rng))',
         'keys[j].first/=std::max(1e-12,std::generate_canonical<double,53>(private_draw?*private_draw:rng))'),
        ('std::max(double(belief.weights[i]),tau)', 'std::max(board_weight(i),tau)'),
        ('if(weighted_now){for(auto& entry:weight_selected)', 'if(weighted_now||posterior_mode){for(auto& entry:weight_selected)'),
        ('        carried=next.size();outside_actual=', '        if(posterior_mode)std::sort(picked.begin(),picked.end(),[](auto& a,auto& b){return a.index<b.index;});\n        carried=next.size();outside_actual='),
        ('root.sampling_mass=weighted_now?1.:selected.mass;', 'root.sampling_mass=(weighted_now||posterior_mode)?1.:selected.mass;'),
        ('            if(weighted_now){if(weight_hybrid)', '            if(posterior_mode){root.mass=selected.mass;root.by_weight=true;}\n            else if(weighted_now){if(weight_hybrid)'),
        ('        silent_roots=0;silent_prior=0.;','        if(posterior_mode)posterior_set_priors(history);\n        silent_roots=0;silent_prior=0.;'),
        ('        m.set("positions",belief.states.size());m.set("rootWorlds"', '        if(posterior_mode)posterior_metrics(m);\n        m.set("positions",belief.states.size());m.set("rootWorlds"'),
        ('        sampler_client=o.sampler_client;', '        posterior_mode=o.posterior_mode;posterior_seed=o.posterior_seed;\n        sampler_client=o.sampler_client;'),
    ):
        s=changed(s,before,after)
    b=(native/"brain.cpp").read_text()
    b=changed(b, '        std::vector<std::string> event_log;',
              '''        const char* raw_posterior=std::getenv("FOW_POSTERIOR_ROOTS");
        const std::string posterior_name=raw_posterior?raw_posterior:"off";
        if(posterior_name!="off"&&posterior_name!="warm"&&posterior_name!="cold")
            throw std::runtime_error("invalid FOW_POSTERIOR_ROOTS");
        const int posterior_mode=posterior_name=="warm"?1:posterior_name=="cold"?2:0;
        uint64_t posterior_seed=opt.seed^(side?0x9e3779b97f4a7c15ULL:0);
        std::vector<std::string> event_log;''')
    for event in ('"a:"+actual', '"o:"+v'):
        token='event_log.push_back('+event+');'
        b=changed(b,token,token+'\n                    if(posterior_mode)posterior_seed=(posterior_seed^Recall::digest(event_log.back()))*1099511628211ULL;')
    b=changed(b,'bot->search->prior_weight=prior_weight;',
              'bot->search->prior_weight=prior_weight;\n                        bot->search->posterior_mode=posterior_mode;bot->search->posterior_seed=posterior_seed;')
    inc.write_bytes(Path(__file__).with_name(inc.name).read_bytes())
    (native/"search.hpp").write_text(s)
    (native/"brain.cpp").write_text(b)


if __name__=="__main__":
    main(sys.argv[1])
