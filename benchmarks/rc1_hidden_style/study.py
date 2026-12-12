"""Fit the two independent domains, then seal blind forecasts before grading."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.rc1_hidden_style.model import Head, Observer, PIECES, context, event, levels
from benchmarks.submission_composition.study import read, save, sha

ID = 'local-rc1-hidden-reply-style-2026-11-19-v1'
PLAN = ROOT / 'benchmarks/plans' / (ID + '.json')
OUT = ROOT / 'results' / ID
COLORS = ('white', 'black')


def load_game(path):
    with (gzip.open if path.suffix == '.gz' else open)(path, 'rt') as file:
        return json.load(file)


def cohort(domain):
    specs = []
    if domain == 'public':
        manifest = read(ROOT / read(PLAN)['public'])
        assert manifest['bothTop20'] and manifest['publicOnly']
        for g in manifest['games']:
            teams = [g[c+'PlayerId'] for c in COLORS]
            group = '|'.join(sorted(teams))
            split = 'test' if int(sha256((ID+'|'+group).encode()).hexdigest(), 16) % 4 == 0 else 'fit'
            heads = [str(t)+'@'+str(g[c+'Version']) for c,t in zip(COLORS, teams)]
            specs.append(dict(game=g['id'], group=group, split=split, path=g['path'],
                              fileHash=g['sha256'], actors=heads))
    else:
        for split, batch in [('fit','population'), ('test','replication')]:
            base = ROOT / 'results' / ('sketch5-rc1-historical-'+batch+'-2026-11-19-v1/match')
            files = sorted(base.glob('*/spec.json'))
            assert len(files) == 144
            for path in files:
                s = read(path)
                replay = path.with_name('replay.json.gz')
                actors = [None,None]
                actors[1-COLORS.index(s['color'])] = s['opponent']
                specs.append(dict(game=s['id'], group=str(s['seed']), split=split,
                                  path=str(replay.relative_to(ROOT)), fileHash=sha(replay), actors=actors))
    for s in specs:
        path = ROOT/s['path']
        assert sha(path) == s['fileHash']
        frames = load_game(path)['frames']
        s['opening'] = sha256(' '.join(f['move'] for f in frames[1:9]).encode()).hexdigest()
    holdout = {s['opening'] for s in specs if s['split']=='test'}
    for s in specs:
        if s['split']=='fit' and s['opening'] in holdout:
            s['split']='excluded'
    return specs


def label(frame, following, actor):
    uci = following['move']
    def index(square):
        return ord(square[0])-97+8*(int(square[1])-1)
    piece = frame['board'][index(uci[:2])]
    assert piece in (PIECES if actor else PIECES.upper())
    dst = index(uci[2:4])
    rank = dst//8 if not actor else 7-dst//8
    return PIECES.index(piece.lower())*4 + 2*(rank>=4) + int(dst%8>=4)


def fit(specs, styles):
    events, moves = Head(15,len(styles)), Head(24,len(styles))
    for s in specs:
        if s['split'] != 'fit':
            continue
        frames = load_game(ROOT/s['path'])['frames']
        for ply in range(len(frames)-2):
            actor = ply%2
            name = s['actors'][actor]
            if name is None:
                continue
            side = COLORS[1-actor]
            f, n = frames[ply:ply+2]
            key = context(f[side], actor, ply)
            e = event(f[side],n[side],actor)
            events.record(key,styles.index(name),e)
            if e == 0:
                moves.record(key,styles.index(name),label(f,n,actor))
    return events,moves


def input_stream(frames, side):
    # This boundary discards true boards, move labels and player IDs before forecasts.
    return [frame[side] for frame in frames]


def predict(views, actor, events, moves):
    observer = Observer(events,moves)
    for ply in range(actor,len(views)-2,2):
        scores = observer.observe(views[ply],views[ply+1],actor,ply,ply>=12 and ply//2>=4)
        if scores is not None:
            yield ply,[v.tolist() for v in scores]


def main():
    OUT.mkdir(exist_ok=False)
    for domain in ('public','linux'):
        specs=cohort(domain)
        styles=sorted({a for s in specs if s['split']=='fit' for a in s['actors'] if a is not None})
        events,moves=fit(specs, styles)
        save(OUT/(domain+'-inventory.json'),specs)
        def counts(head):
            return [{'key':k, 'count':v.tolist()} for k,v in sorted(head.counts.items()) if v.any()]
        save(OUT/(domain+'-model.json'),dict(styles=styles,events=counts(events),moves=counts(moves)))
        path=OUT/(domain+'-forecasts.jsonl.gz')
        with gzip.open(path,'xt',compresslevel=3) as out:
            for s in specs:
                if s['split'] != 'test':
                    continue
                frames=load_game(ROOT/s['path'])['frames']
                for actor in (0,1):
                    if s['actors'][actor] is None:
                        continue
                    views=input_stream(frames,COLORS[1-actor])
                    for ply,score in predict(views,actor,events,moves):
                        out.write(json.dumps([s['game'],ply,score],separators=(',',':'))+'\n')
        print(domain, len(specs), len(styles), 'forecast seal', sha(path),flush=True)
    save(OUT/'forecast-receipt.json',{p.name:sha(p) for p in [*sorted(OUT.iterdir()),PLAN,Path(__file__),Path(__file__).with_name('model.py')]})


if __name__ == '__main__':
    main()
