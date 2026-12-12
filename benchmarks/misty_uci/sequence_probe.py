"""Sequential private histories preserve evaluator lifecycle; diagnostic only."""
import argparse,importlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))


def run(plan,package,stockfish,output):
    module=importlib.import_module(package+'.adapter');module.configure(stockfish)
    import chess
    rows=[]
    with output.open('x') as log:
        for i,spec in enumerate(plan['sequenceCases']):
            case=json.loads((ROOT/spec['path']).read_text());c=module.Controller(case['side']=='white',plan['diagnosticSeed']+100+i)
            pending=[]
            try:
                for event in case['events']:
                    if event['kind']=='own':c.own=chess.Move.from_uci(event['ownMove'])
                    pending.append(event['observation'])
                    if 'clock' not in event:continue
                    move,row=c.play(pending,event['clock'],case['increment']);pending.clear()
                    assert move in c.history.legal_moves()
                    sf=c.strategy._engine._stockfish
                    row.update(case=case['id'],group=spec['group'],restarts=sf.restart_count,
                        evaluatorPid=sf._engine.p.pid,evaluatorExit=sf._engine.p.poll(),strengthEvidence=False)
                    log.write(json.dumps(row)+'\n');log.flush();rows.append(row)
            finally:c.close()
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--package')
    p.add_argument('--stockfish');p.add_argument('--output',type=Path)
    a=p.parse_args();run(json.loads(a.plan.read_text()),a.package,a.stockfish,a.output)
