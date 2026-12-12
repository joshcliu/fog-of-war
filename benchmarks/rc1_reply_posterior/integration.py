"""Apply the playable latest-reply experiment to a separate copy of frozen RC1."""
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent

def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError(f"unexpected frozen source at {old}")
    return text.replace(old, new)


def adapt(src, model):
    shutil.copyfile(model/'frozen_policy.hpp', src/'frozen_policy.hpp')
    values = (model/'weights.txt').read_text().splitlines()
    assert len(values) == 4096 + 1620
    (src/'reply_parameters.hpp').write_text(
        'constexpr double logits[] = {' + ',\n'.join(values[:4096]) + '};\n'
        'constexpr double head_parameters[] = {' + ',\n'.join(values[4096:]) + '};\n')
    shutil.copyfile(HERE/'reply.hpp', src/'reply.hpp')
    path = src/'search.hpp'
    code = replace(path.read_text(), '#include "threat_search.hpp"', '#include "threat_search.hpp"\n#include "reply.hpp"')
    code = replace(code, '    bool king_sampling=false;', '    ReplyWeights reply;\n    bool king_sampling=false;')
    code = replace(code, '        carried=next.size();', '        reply.weight(belief,picked,hard_deadline);\n        carried=next.size();')
    code = replace(code, '(king_sampling||opponent_weights)?', '(reply.applied||king_sampling||opponent_weights)?',2)
    code = replace(code, '        double loop_end=', '        seconds=std::max(0.,seconds-reply.seconds);\n        double loop_end=')
    path.write_text(code)
    path = src/'brain.cpp'
    code = replace(path.read_text(), '        bool empty=false;', '''        const char* enabled=std::getenv("FOGITOS_LAST_REPLY_WEIGHTS");
        const bool use_reply=enabled && std::string(enabled)=="1";
        size_t previous_count=0;
        bool empty=false;''')
    code = replace(code,'                auto started=now();','''                auto started=now();
                bot->search->reply=ReplyWeights{};''')
    code = replace(code,'                        auto over=bot->belief.overflow_updates;', '''                        auto& pool=bot->belief;
                        if(use_reply && !prefix && &v==&views.back() && previous_count && previous_count<=8192 &&
                           pool.started && !pool.pending && !pool.overflow_updates && pool.states.size()<=8192 &&
                           now()+.05<deadline){
                            auto snapshot=now();
                            bot->search->reply.parents=pool.states;
                            bot->search->reply.seconds=now()-snapshot;
                        }
                        auto over=bot->belief.overflow_updates;''')
    code = replace(code,'                if(prefix){\n                    if(empty', '''                auto& reply=bot->search->reply;
                if(use_reply){
                    m.set("replyParents",reply.parents.size());m.set("replyWeightSeconds",reply.seconds);
                    m.set("replyVariation",reply.variation);m.flag("replyApplied",reply.applied);
                    m.flag("replyAttempted",reply.attempted);m.flag("replyExpired",reply.expired);
                }
                reply=ReplyWeights{};
                previous_count=(!empty && choice!="-")?current:0;
                if(prefix){
                    if(empty''')
    path.write_text(code)
