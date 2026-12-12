"""Outcome-blind, version-disjoint archive selection for frozen history models."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.study import read,save,sha


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    try:
        with compute_slot(plan['id']):
            assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes']
            old=read(ROOT/plan['oldInventory']);manifest=read(ROOT/plan['cache']/'manifest.json')
            cacheplan=read(ROOT/plan['cache']/'plan.json');teams={t['id'] for t in cacheplan['teams']}
            assert len(teams)==20 and manifest['bothTop20']
            versions=set();old_prefixes=set();old_full=set();old_ids=set();raws={}
            for g in old['games']:
                assert sha(ROOT/g['path'])==g['sha256']
                raw=read(ROOT/g['path']);old_ids.add(raw['id'])
                versions.update((raw[s+'PlayerId'],raw[s+'Version']) for s in ('white','black'))
                moves=tuple(f['move'] for f in raw['frames'][1:]);old_full.add(moves)
                if len(moves)>=24:old_prefixes.add(moves[:24])
            parent={g['id']:g['id'] for g in manifest['games']}
            def find(x):
                while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
                return x
            def join(a,b):
                a,b=find(a),find(b)
                if a!=b:parent[max(a,b)]=min(a,b)
            seen={};matchups=defaultdict(list);excluded=set();eligible=[];pins={}
            for g in manifest['games']:
                assert sha(ROOT/g['path'])==g['sha256'];raw=read(ROOT/g['path']);identity=raw['id'];raws[identity]=raw
                assert identity==g['id'] and all(raw[s+'PlayerId'] in teams for s in ('white','black'))
                moves=tuple(f['move'] for f in raw['frames'][1:])
                pair=tuple(sorted((raw[s+'PlayerId'],raw[s+'Version']) for s in ('white','black')))
                for key in [('full',moves)]+([('prefix24',moves[:24])] if len(moves)>=24 else []):
                    if key in seen:join(identity,seen[key])
                    else:seen[key]=identity
                matchups[pair].append((datetime.fromisoformat(raw['createdAt']).timestamp(),identity))
                if identity in old_ids or moves in old_full or moves[:24] in old_prefixes:excluded.add(identity)
                if len(moves)>=50 and all(v not in versions for v in pair):
                    eligible.append(dict(id=identity,path=g['path'],sha256=g['sha256'],pair=pair,
                        plies=len(moves),versions={s:dict(team=raw[s+'PlayerId'],version=raw[s+'Version'],name=raw[s]) for s in ('white','black')}))
                pins[g['path']]=g['sha256']
            for entries in matchups.values():
                entries.sort()
                for (ta,a),(tb,b) in zip(entries,entries[1:]):
                    if tb-ta<=1800:join(a,b)
            blocked={find(i) for i in excluded};groups=defaultdict(list)
            for item in eligible:
                item['family']=find(item['id'])
                if item['family'] not in blocked:groups[item['family']].append(item)
            rank=lambda value:hashlib.sha256(f"{plan['seed']}:{value}".encode()).hexdigest()
            selected=[];pair_counts=Counter()
            for group in sorted(groups,key=rank):
                game=min(groups[group],key=lambda g:rank(g['id']));pair=game['pair']
                if pair_counts[pair]>=plan['maximumGamesPerMatchup']:continue
                selected.append(game);pair_counts[pair]+=1
                if len(selected)==plan['games']:break
            summary=dict(oldVersions=sorted(versions),oldGames=len(old_ids),cachedGames=len(raws),
                eligibleGames=len(eligible),eligibleIndependentFamilies=len(groups),selected=selected,
                selectionUsedOutcomes=False,minimumPlies=50,excludesFullAndPrefix24Overlap=True,
                temporalGroupingSeconds=1800,passed=False)
            save(out/'selection.json',summary)
            assert len(selected)==plan['games'],f'Only {len(selected)} eligible families'
            assert len(pair_counts)>=plan['minimumMatchups']
            (out/'private').mkdir()
            for game in selected:
                raw=raws[game['id']]
                for side in ('white','black'):
                    private=dict(side=side,observations=[f[side] for f in raw['frames']],
                        ownMoves={str(f['ply']):f['move'] for f in raw['frames'][1:] if (f['ply']%2==1)==(side=='white')})
                    assert all(len(v)==64 for v in private['observations'])
                    save(out/'private'/(game['id']+'-'+side+'.json'),private)
            save(out/'review.json',dict(passed=True,games=len(selected),families=len({g['family'] for g in selected}),
                matchups=len(pair_counts),oldVersions=sorted(versions),bothVersionsDisjoint=True,
                outcomesUsed=False,modelsExecuted=False,allPublicCacheHashesVerified=True,
                scope='Held out from the frozen Current models and history-guidance development. Some archive games were used in other unrelated model studies; no universal never-inspected claim.'))
            assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes']
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()
