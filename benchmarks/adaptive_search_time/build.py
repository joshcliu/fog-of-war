"""Create an isolated adaptive-time candidate from the frozen anytime binary source."""
import difflib
from pathlib import Path
import shutil
from run_clock_smoke import replace_once

ROOT = Path(__file__).resolve().parents[2]
SUPPORT = Path(__file__).resolve().parent
PARENT = ROOT / 'results/sketch5-anytime-search-2026-10-27/candidate'


def patch(output):
    snapshot = output / 'candidate'
    shutil.copytree(PARENT, snapshot)
    shutil.copy2(SUPPORT / 'timing.hpp', snapshot / 'native/adaptive_search_time.hpp')

    def edit(name, replacements):
        path = snapshot / 'native' / name
        before = text = path.read_text()
        for old, new in replacements:
            text = replace_once(text, old, new)
        path.write_text(text)
        with (output / 'candidate.patch').open('a') as handle:
            handle.writelines(difflib.unified_diff(before.splitlines(True), text.splitlines(True),
                fromfile='anytime/native/' + name, tofile='adaptive-time/native/' + name))

    edit('search.hpp', [
        ('#include "anytime_policy.hpp"', '#include "anytime_policy.hpp"\n#include "adaptive_search_time.hpp"'),
        ('    bool anytime=false,reuse_valid=true,anytime_stopped=false;',
         '    bool adaptive_time=false;\n    bool anytime=false,reuse_valid=true,anytime_stopped=false;'),
        ('        hard_deadline=deadline;double start=now(),constructed=start;bool construction_done=false;',
         '''        hard_deadline=deadline;double start=now(),constructed=start;bool construction_done=false;
        SearchTimeWindow time_window{0.,0.,0.};
        double loop_elapsed=0.,settle_elapsed=0.;'''),
        ('            construct(belief,history);construction_done=true;constructed=now();phase="solve";step=0;',
         '''            construct(belief,history);construction_done=true;constructed=now();phase="solve";step=0;
            if(adaptive_time&&!rounds){
                time_window=adaptive_search_window(constructed,deadline);
                seconds=time_window.loop_seconds;
            }'''),
        ('            join();if(worker_error)std::rethrow_exception(worker_error);\n            phase="settle";',
         '            join();loop_elapsed=now()-constructed;if(worker_error)std::rethrow_exception(worker_error);\n            double settle_started=now();\n            phase="settle";'),
        ('            phase="final-policy";\n#ifdef FOW_ANYTIME_TESTS',
         '            settle_elapsed=now()-settle_started;\n            phase="final-policy";\n#ifdef FOW_ANYTIME_TESTS'),
        ('        m.flag("anytimeEnabled",true);m.flag("anytimeRescued",anytime_stopped);',
         '''        if(adaptive_time){
            m.set("adaptiveLoopSeconds",time_window.loop_seconds);
            m.set("postConstructionAvailableSeconds",time_window.available);
            m.set("searchFinishReserveSeconds",time_window.finish_reserve);
            m.set("completedLoopElapsedSeconds",loop_elapsed);
            m.set("completedSettleElapsedSeconds",settle_elapsed);
        }
        m.flag("anytimeEnabled",true);m.flag("anytimeRescued",anytime_stopped);'''),
    ])
    edit('adaptive.hpp', [
        ('    bool anytime_search=false;', '    bool anytime_search=false,adaptive_search_time=false;'),
        ('        search->anytime=options.anytime_search;',
         '        search->anytime=options.anytime_search;\n        search->adaptive_time=options.adaptive_search_time;'),
        ('        double turn_budget=std::min(std::max(0.,remaining-reserve),increment+remaining/35.);',
         '''        double turn_budget=options.adaptive_search_time?adaptive_turn_allowance(remaining,increment):
            std::min(std::max(0.,remaining-reserve),increment+remaining/35.);'''),
        ('        if(!solved)fallbacks++;',
         '''        if(options.adaptive_search_time){
            last_metrics.flag("adaptiveSearchTime",true);
            last_metrics.set("clockIncrementSeconds",increment);
            last_metrics.set("clockHorizonMoves",60);
            last_metrics.text("searchTimeMode",options.rounds?"fixed-rounds":"remaining-turn");
        }
        if(!solved)fallbacks++;'''),
    ])
    edit('obscuro.cpp', [
        ('            else if(flag=="--anytime-search")options.anytime_search=true;',
         '''            else if(flag=="--anytime-search")options.anytime_search=true;
            else if(flag=="--adaptive-search-time")options.adaptive_search_time=true;'''),
        ('        if(options.anytime_search&&!options.adaptive)',
         '''        if(options.adaptive_search_time&&(!options.adaptive||!options.anytime_search))
            throw std::runtime_error("Adaptive search time requires research mode and anytime search");
        if(options.anytime_search&&!options.adaptive)'''),
        ('                    <<"Continuation safety: --continuation-risk-cap FRACTION\\n";return 0;',
         '''                    <<"Continuation safety: --continuation-risk-cap FRACTION\\n"
                    <<"Adaptive time: --adaptive-search-time (requires research + anytime; overrides --seconds in timed search)\\n";return 0;'''),
    ])
    return snapshot
