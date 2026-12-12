"""Build an ordinary stdin/stdout research player using the same private lookup as evaluation."""
import argparse
from pathlib import Path
from zipfile import ZipFile

from benchmarks.v6_live_forks.controller import replace

ROOT=Path(__file__).resolve().parents[2]


def build(out):
    with ZipFile(ROOT/'dist/fogitos-v7-tactical32.zip') as z:
        source=z.read('player.py').decode()
    policy=Path(__file__).with_name('policy.py').read_text()
    source=replace(source,'def play(args):',policy+'\n\ndef play(args):')
    source=replace(source,"    brain=Worker(args,args.role,side)",'''    os.environ['FOGITOS_TARGET_ACTOR']='1'
    color={'w':'white','b':'black'}[side]
    with open(args.policy) as f:
        planner=OpeningPolicy(color,{},json.load(f)[color])
    brain=Worker(args,args.role,side)''')
    marker="            actual='-' if prefix"
    source=replace(source,marker,'''            if not prefix:
                native=choice
                choice=planner.choose(views,actual,seq,choice,info.get('targetMenu') if source=='search' else None)
                info['bookNative']=native
                info['bookChanged']=choice!=native
'''+marker)
    source=replace(source,"    play(p.parse_args())", "    p.add_argument('--policy',required=True)\n    play(p.parse_args())")
    compile(source,str(out),'exec')
    with out.open('x') as f:f.write(source)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    build(p.parse_args().out)
