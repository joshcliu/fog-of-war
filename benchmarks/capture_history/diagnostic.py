"""Only private streams enter C++; referee boards are post-hoc location labels."""
import json
from sketch5_parallel import ROOT,run_logged,save,sha
from capture_history.audit import diagnostic_passed

def run(output,plan,slot_fd):
    cases=[];report=dict(complete=False,inferredHeldout=0,falseInferences=0,legalMismatches=0,missedSafeActions=0,developmentLocationPassed=False,cases=cases,strengthEvidence=False)
    for index,case in enumerate(plan['mechanismGate']['cases']):
        path=ROOT/case['source']
        if sha(path)!=case['sourceSha256']:raise ValueError('Private history changed')
        data=json.loads(path.read_text());lines=[str(int(case['color']=='white'))];positions=[]
        for i,frame in enumerate(data['frames'][:-1]):
            lines.append('observe '+frame[case['color']])
            if (frame['ply']%2==0)==(case['color']=='white'):
                lines.append('solve');positions.append(frame)
                lines.append('move '+data['frames'][i+1]['move'])
        folder=output/'diagnostic'/f'case-{index:02d}'
        execution=run_logged([output/'preflight/capture-probe'],folder,0,input_text='\n'.join(lines)+'\n',slot_fd=slot_fd,timeout=60)
        if execution['returncode']:raise ValueError('Private replay failed; no retry')
        rows=[json.loads(line) for line in (folder/'stdout.txt').read_text().splitlines()]
        if len(rows)!=len(positions):raise ValueError('Incomplete private stream')
        inferred=[]
        for row,frame in zip(rows,positions):
            if not row['sameLegalActions']:report['legalMismatches']+=1
            if row['safeActionExists'] and row['chosenThreat']:report['missedSafeActions']+=1
            if row['inferred']:
                symbol=('r' if row['kind']==3 else 'q') if case['color']=='white' else ('R' if row['kind']==3 else 'Q')
                correct=frame['board'][row['target']]==symbol
                if not correct:report['falseInferences']+=1
                inferred.append({'ply':frame['ply'],**row,'correctLocation':correct})
                if case['role']=='heldout':report['inferredHeldout']+=1
                elif frame['ply']==51 and row['source']==3 and row['target']==59 and row['kind']==3 and correct:report['developmentLocationPassed']=True
        cases.append({**case,'decisions':len(rows),'inferences':inferred,'execution':execution})
        save(output/'diagnostic-progress.json',report)
    report['complete']=True;report['passesGate']=diagnostic_passed(report)
    save(output/'diagnostic-summary.json',report)
    print('Capture-history diagnostic',json.dumps({k:v for k,v in report.items() if k!='cases'}),flush=True)
    return report
