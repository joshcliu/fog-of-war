"""Reject unsuitable histories before any remote work or experimental outcome."""
import math

def validate(case):
    if case.get('side') not in ('white','black'):raise ValueError('Invalid private side')
    if not isinstance(case.get('increment'),(int,float)) or not math.isfinite(case['increment']) or case['increment']<0:
        raise ValueError('Missing/invalid increment')
    events=case.get('events');prompts=0
    if not events or events[0].get('kind')!='initial':raise ValueError('Missing initial observation')
    for i,event in enumerate(events):
        if event.get('kind') not in ('initial','own','opponent'):raise ValueError('Invalid event kind')
        obs=event.get('observation','')
        if len(obs)!=64 or set(obs)-set('?-PNBRQKpnbrqk'):raise ValueError('Invalid private observation')
        if event['kind']=='own' and not event.get('ownMove'):raise ValueError('Missing recorded own move')
        if 'clock' in event:
            if not isinstance(event['clock'],(int,float)) or not math.isfinite(event['clock']) or event['clock']<=0:raise ValueError('Invalid prompt clock')
            if i%2 != (case['side']=='black'):raise ValueError('Clock prompt on wrong private ply')
            prompts+=1
    if not prompts:raise ValueError('History contains no timed decisions')
    return prompts
