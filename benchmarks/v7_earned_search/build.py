"""Apply the opt-in bank and decision rule to archived fast native v7."""
from pathlib import Path
import json
import shutil
import subprocess
from benchmarks.v7_fresh_growth.build import once,sha,ROOT
from benchmarks.v7_reply_allocation.build import PARENT

HERE=Path(__file__).resolve().parent
FLAG="FOGITOS_EARNED_SEARCH"


def build(plan,out):
    src=out/"sources"
    shutil.copytree(PARENT/"sources",src)
    h=src/"search.hpp"
    assert sha(h)==json.loads((PARENT/"build.json").read_bytes())["search"]
    code=once(h.read_text(),"class Search {",(HERE/"ledger.hpp").read_text()+"\nclass Search {")
    anchor="    std::pair<Move,Metrics> solve("
    code=once(code,anchor,(HERE/"search.inc").read_text()+"\n"+anchor)
    anchor='        phase="final-policy";'
    code=once(code,anchor,'''        EarnedWork earned;
        if(parallel && !rounds)spend_earned(stable,record_support,earned);
'''+anchor)
    anchor='        m.text("growthMode",growthMode);'
    code=once(code,anchor,'''        if(ledger && ledger->mode!="off"){
            m.set("earnedAllowance",earned.allowance);m.flag("earnedMeasured",earned.measured);
            m.flag("earnedExtended",earned.extended);m.set("earnedGapA",earned.means[0]);m.set("earnedGapB",earned.means[1]);
            m.text("earnedIntended",earned.intended);m.text("earnedAlternative",earned.alternative);
            m.set("earnedPanelFresh",earned.distinctFresh);m.set("earnedPanelCarried",earned.distinctCarried);
            m.set("earnedFreshDirectedEdges",earned.freshDirectedEdges);m.set("earnedPasses",earned.passes);m.set("earnedDirectedEdges",earned.directedEdges);m.set("earnedExtraEdges",earned.extraEdges);
        }
'''+anchor)
    h.write_text(code)
    brain=src/"brain.cpp"
    code=once(brain.read_text(),'    bool empty=false;',f'    EarnedLedger ledger(std::getenv("{FLAG}"));\n    bool empty=false;')
    anchor='                auto started=now();'
    code=once(code,anchor,anchor+'\n                const double oldCredit=ledger.credited, oldCharge=ledger.charged;')
    anchor='                        if(fb_observe('
    code=once(code,anchor,'''                        const bool canEarn=ledger.mode!="off" && !prefix && !opt.rounds &&
                            bot->belief.started && !bot->belief.pending;
                        const double observeStart=canEarn?now():0.;
'''+anchor)
    anchor='                        }else if(bot->belief.overflow_updates!=over)bot->spare->snapshot(bot->belief);'
    code=once(code,anchor,'''                        }else{
                            const bool overflow=bot->belief.overflow_updates!=over;
                            if(canEarn)ledger.observe(bot->belief.generated,bot->belief.states.size(),overflow,now()-observeStart);
                            if(overflow)bot->spare->snapshot(bot->belief);
                        }''')
    anchor='                        auto result=bot->search->solve'
    code=once(code,anchor,'                        bot->search->ledger=&ledger;\n'+anchor)
    anchor='                m.flag("combinedBelief",'
    code=once(code,anchor,'''                if(ledger.mode!="off"){
                    m.text("earnedMode",ledger.mode);m.set("earnedDeposit",ledger.credited-oldCredit);
                    m.set("earnedDebit",ledger.charged-oldCharge);m.set("earnedBalance",ledger.balance);
                    m.set("earnedCreditTotal",ledger.credited);m.set("earnedDebitTotal",ledger.charged);
                }
'''+anchor)
    brain.write_text(code)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",brain,"-o",out/"brain"],check=True)
    return dict(brain=sha(out/"brain"),search=sha(h),worker=sha(brain),parentSearch=sha(PARENT/"sources/search.hpp"))
