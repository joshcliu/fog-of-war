"""Install the actor between the completed search and the supervisor's normal own-action feedback."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(source, out):
    tree = out/'sources'
    shutil.copytree(source, tree)
    shutil.copyfile(HERE.parent/'v7_target_response/menu.hpp', tree/'target_menu.hpp')
    brain = tree/'brain.cpp'
    text = replace(brain.read_text(),'using namespace obscuro;', '#include "target_menu.hpp"\nusing namespace obscuro;')
    marker = 'choice=uci(result.first);m=std::move(result.second);'
    text = replace(text, marker, marker + '''
                        if(!prefix && std::getenv("FOGITOS_TARGET_ACTOR") && now()+.025<deadline)
                            m.fields["targetMenu"]=target_response::menu(*bot).fields.at("menu");''')
    brain.write_text(text)
    subprocess.run(['c++','-std=c++17','-O3','-pthread',brain,'-o',out/'brain'], check=True)
    body = replace(Path(player.__file__).read_text(), 'def play(args):',
                   (HERE/'policy.py').read_text()+'\n\ndef play(args):')
    body = replace(body, '    queued=deque();', '''    actor_weights=json.loads(os.environ['FOGITOS_TARGET_ACTOR'])
    queued=deque();''')
    body = replace(body, "            actual='-' if prefix", '''            if source=='search' and 'targetMenu' in info:
                native=choice
                choice,p,score=act(info['targetMenu'], native, seq, side=='w', actor_weights, args.seed)
                info.update(targetNative=native,targetProbability=p,targetScore=score)
            actual='-' if prefix''')
    # The referee may close the pipes immediately after accepting a terminal move.
    publish = "            print('move '+choice,flush=True)"
    metric = "            if metrics:print(json.dumps(row,separators=(',',':')),file=metrics,flush=True)"
    body = replace(body, publish+'\n'+metric, metric+'\n'+publish)
    compile(body,'target-player.py','exec')
    (out/'target-player.py').write_text(body)
