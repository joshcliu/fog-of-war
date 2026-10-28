import gzip
import json
import math
import shutil
import statistics as stats
import struct
from sketch5_parallel import ROOT,save,sha
from opponent_model.audit import fingerprint
from referee import FowBoard,observation
from .audit import ARMS

def prepare(replay,side,index,query_plies):
    color='white' if side else 'black';board=FowBoard();lines=[f'{int(side)} {index}'];labels=[];policy=[];q=0
    for i,frame in enumerate(replay['frames'][:-1]):
        if frame[color]!=observation(board,side):raise ValueError('Private/referee view mismatch')
        lines.append('observe '+frame[color]);move=replay['frames'][i+1]['move']
        if board.turn==side:
            query=q if q<len(query_plies) and frame['ply']>=query_plies[q] else -1
            lines.append(f"turn {frame['ply']} {frame['clocks'][0 if side else 1]:.6f} 2 {query}")
            if query>=0:
                fen=board.fen(en_passant='fen',promoted=True)
                labels.append({'ply':frame['ply'],'queryIndex':query,'fen':fen,'fingerprint':fingerprint(fen)});q+=1
            lines.append('move '+move)
        else:policy.append(move+' '+board.fen(en_passant='fen',promoted=True))
        board.push_uci(move)
    return '\n'.join(lines)+'\n',labels,'\n'.join(policy)+'\n'

def process(output,source,side,index,plan,execute):
    replay=json.loads(source.read_text());private,labels,policy=prepare(replay,side,index,plan['diagnosticData']['queryPlies'])
    folder=f'diagnostic/{index:02d}';base=output/folder
    save(base/'labels.json',labels)
    execute([output/'preflight/model-probe',base/'inference'],folder+'/inference',1200,private)
    # The private process has now exited; only here do truth labels join output.
    queries=[];turns=[]
    with (base/'inference/stdout.txt').open() as handle:
        for line in handle:
            row=json.loads(line)
            if row['type']=='turn':turns.append(row)
            elif row['type']=='query':queries.append(row)
            else:raise ValueError('Unexpected diagnostic record')
    if len(queries)!=len(labels):raise ValueError('Missing query output')
    rows=[];family=80001+index//4
    expected_turns=sum(((f['ply']%2==0)==side) for f in replay['frames'][:-1])
    if len(turns)!=expected_turns:raise ValueError('Missing own-turn output')
    for row,label in zip(queries,labels):
        if row['ply']!=label['ply'] or row['queryIndex']!=label['queryIndex']:raise ValueError('Query alignment mismatch')
        key=label['fingerprint'];item={k:row[k] for k in ('ply','queryIndex','valid','states')}
        item.update(family=family,trueInSharedSupport=False)
        if row['valid']:
            support=base/'inference'/f"support-{row['ply']}.bin";raw=support.read_bytes()
            if len(raw)!=8*row['states']:raise ValueError('Incomplete reference support')
            item['trueInSharedSupport']=any(h==int(key,16) for h, in struct.iter_unpack('<Q',raw))
            with gzip.open(support.with_suffix('.bin.gz'),'wb') as out:out.write(raw)
            support.unlink()
        item['I']={'hit':row.get('I',{}).get('hits',{}).get(key,0)/16}
        for arm in ARMS:
            variants=[]
            for rep in range(4):
                data=row[f'{arm}-{rep}'];sample=data.get('sampling',{});posterior=data['posterior']
                if not data['modelValid'] and posterior:raise ValueError('Invalid posterior exposed')
                if row['valid'] and sample['distinct']!=min(256,row['states']):raise ValueError('Root breadth mismatch')
                hit=sample.get('hits',{}).get(key,0)/16
                if hit and not item['trueInSharedSupport']:raise ValueError('Sample outside common reference')
                variants.append({'present':float(key in posterior),'mass':posterior.get(key,0),'hit':hit,
                    'states':data['modelStates'],'ESS':data['ESS'],'valid':data['modelValid'],
                    'proposalSeconds':sample.get('seconds',0)})
            item[arm]={k:stats.mean(r[k] for r in variants) for k in variants[0]}
            item[arm]['replicas']=variants
        rows.append(item)
    rawout=base/'inference/stdout.txt'
    with rawout.open('rb') as source_file,gzip.open(rawout.with_suffix('.txt.gz'),'wb') as dest:shutil.copyfileobj(source_file,dest)
    rawout.unlink()
    execute([output/'preflight/policy-probe','policy'],folder+'/prediction',180,policy)
    predictions=[]
    for line in (base/'prediction/stdout.txt').read_text().splitlines():
        r=json.loads(line);r.update(modeledNll=-math.log(r['probability']),uniformNll=-math.log(r['uniform']),family=family);predictions.append(r)
    result={'index':index,'family':family,'source':str(source.relative_to(ROOT)),'sourceSha256':sha(source),
        'privateInputSha256':sha(base/'inference/input.txt'),'color':'white' if side else 'black',
        'rows':rows,'turns':turns,'predictions':predictions}
    save(base/'audit.json',result);return result
