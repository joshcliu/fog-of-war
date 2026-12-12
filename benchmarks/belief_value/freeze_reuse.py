"""Explicit training-only reuse of failed-timing V2 plus fresh qualified holdouts.

This does not reinterpret the failed cohort as passing. Its complete, intact
played games are development data only, as declared in model protocol V2.
"""
from pathlib import Path

from benchmarks.belief_value.data import ROOT, read, sha, save, groups


def freeze(holdout_plan_path, holdout_review_path, output):
    old_plan_path=ROOT/'benchmarks/plans/sketch5-belief-value-corpus-2026-11-12-v2.json'
    old_review_path=ROOT/'results/belief-value-corpus-review-2026-11-12-v2-failed-final.json'
    old_plan=read(old_plan_path);old_review=read(old_review_path)
    assert old_review['integrityPassed'] and old_review['studyPassed'] is False
    assert old_review['trainingAdmission'] is False  # Original protocol stays failed.
    assert old_review['parentGames']==335 and old_review['unattemptedParents']==49
    assert old_review['forfeits']==old_review['parentCensored']==0
    violations={v['game'] for v in old_review['loggingViolations']};assert len(violations)==5
    fresh_plan=read(holdout_plan_path);fresh_review=read(holdout_review_path)
    assert fresh_review['passed'] and fresh_review['completed']
    assert fresh_review['study']==fresh_plan['id']=='sketch5-belief-value-holdout-2026-11-12-v1'
    assert fresh_review['parentGames']==144 and fresh_review['forfeits']==0
    files={};games=[];cohorts=[]
    for plan,plan_path,review_path,role in [(old_plan,old_plan_path,old_review_path,'development'),
                                         (fresh_plan,Path(holdout_plan_path),Path(holdout_review_path),'holdout')]:
        corpus=ROOT/plan['output'];terminal=read(corpus/'terminal.json')
        assert terminal['failed']==(role=='development') and terminal['provenancePassed']
        assert read(corpus/'inputs-before.json')==read(corpus/'inputs-after.json')
        for path in [Path(plan_path),Path(review_path)]:files[str(path.resolve().relative_to(ROOT))]=sha(path)
        for path in sorted(corpus.rglob('*')):
            if path.is_file():
                assert not path.is_symlink();files[str(path.relative_to(ROOT))]=sha(path)
        completed=[]
        for spec in plan['parents']:
            folder=corpus/('parents-'+spec['id'])
            if not folder.exists():
                assert role=='development';continue
            execution=read(folder/'execution.json');summary=read(folder/'summary.json')
            assert execution['spec']==spec and not execution['timedOut']
            assert not summary['failedSide'] and summary['result'] in ('1-0','0-1','1/2-1/2')
            if role=='development':
                assert execution['ok']==(spec['id'] not in violations)
                if not execution['ok']:
                    assert read(folder/'audit-failure.json')==dict(error="AssertionError('Logging exceeded 50ms budget')")
            else:assert execution['ok'] and spec['split'] in ('validation','test')
            replay=read(folder/'replay.json')
            games.append(dict(id=spec['id'],family=spec['family'],split='train'if role=='development'else spec['split'],
                sourceCohort=plan['id'],originalCohortSplit=spec['split'],developmentTimingFailure=spec['id'] in violations,
                folder=str(folder.relative_to(ROOT)),white=spec['white'],opponent=spec['opponent'],
                censored=summary['censored'],moves=[f['move']for f in replay['frames'][1:]]))
            completed.append(spec['id'])
        assert len(completed)==(335 if role=='development' else 144)
        cohorts.append(dict(id=plan['id'],role=role,games=len(completed),originalEngineeringStudyPassed=role=='holdout'))
    assert len(games)==len({g['id'] for g in games})==479
    assignment,grouping=groups(games)
    for g in games:
        g['nominalSplit']=g['split'];g.update(assignment[g['id']]);del g['moves']
        if g['sourceCohort']==old_plan['id']:assert g['split']=='train'
    for split,minimum in [('train',80),('validation',24),('test',24)]:
        assert grouping['groups'][split]>=minimum,(split,grouping['groups'])
    inventory=dict(corpus='development-v2-plus-fresh-holdout-v1',cohorts=cohorts,files=files,games=games,
        grouping=grouping,labelsInspectedForSelection=False,complete=True,
        originalFailedStudyReclassified=False,publicGamesIncluded=False)
    save(output,inventory);return inventory
