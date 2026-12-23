"""Recompute scorecards with no keys. Import study only with a non-running stage."""
import sys,csv,statistics
sys.argv=['score.py','offline']
from study import *
gold['uiuc_me_ms'][0]=3.25
gold['duke_bme'][0]=3.2
def table(name,rows):
    with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
def bill(d):
    return sum((.006*x['usage'].get('prompt_cache_hit_tokens',0)+.3*x['usage'].get('prompt_cache_miss_tokens',x['usage']['prompt_tokens'])+1.2*x['usage']['completion_tokens'])/1e6 for x in d['calls'])
rows=[];details=[];reviews=[];traces=[]
for m in methods:
    for key,labels in gold.items():
        group='validation' if key in list(gold)[:2] else 'test'
        d=read(out/(key+'_'+m+'.json'))
        y=d['result']
        a=read(cache/(key+'.json'))
        pages=a['pages']
        expected=['unknown' if labels[0] is None or n is None else 'pass' if n>=labels[0] else 'fail' for n in [2.9,3.1,3.6,None]]
        for field,ref in zip(fields,labels):
            raw=y.get(field)
            v=raw.get('v') if isinstance(raw,dict) else raw
            cite=raw if isinstance(raw,dict) else {}
            given=v is not None
            ok=v==ref and (field!='gre' or type(v)==type(ref))
            evidence=bool(ok and given and valid(cite,pages) and extract.relevant(projects[key],cite['url']))
            details.append(dict(split=group,method=m,program=key,field=field,reference=ref,response=v,
                        correct=int(ok),answered=int(given),unsupported=int(given and not ok),citation_ok=int(evidence),
                        source=cite.get('url'),snippet=cite.get('quote')))
        traces.append(dict(split=group,method=m,program=key,expected='/'.join(expected),response='/'.join(y['eligibility']),
                           hits=sum(x==z for x,z in zip(expected,y['eligibility'])),calls=len(d['calls']),
                           seconds=d['seconds']+(a['seconds'] if m in ['Full','RAG'] else 0),usd_peak=bill(d)))
    for w in writing:
        d=read(out/(w['id']+'_'+m+'.json'))
        j=read(out/(w['id']+'_judge.json'))['result']
        idx=j['order'].index(m)
        reviews.append(dict(split=w['split'],method=m,case=w['id'],kind=w['kind'],score=sum(j['scores'][idx]),
                             parts=str(j['scores'][idx]),reason=j['reasons'][idx],seconds=d['seconds'],usd_peak=bill(d)))
    for group in ['validation','test']:
        def subset(xs):return [x for x in xs if x['split']==group and x['method']==m]
        dd=subset(details);tt=subset(traces);ww=subset(reviews)
        def pct(n,d):return round(100*n/d,2) if d else ''
        def count(k):return sum(x[k] for x in dd)
        def avg(xs,k):return round(statistics.mean(x[k] for x in xs),6)
        alt=[x for x in dd if not (x['program']=='uiuc_me_ms' and x['field']=='gpa')]
        rows.append(dict(split=group,method=m,accuracy=pct(count('correct'),len(dd)),
          gpa_accuracy=pct(sum(x['hits'] for x in tt),len(tt)*4),unsupported_rate=pct(count('unsupported'),count('answered')),
          citation_rate=pct(count('citation_ok'),count('answered')),
          CV=avg([x for x in ww if x['kind']=='CV'],'score'),PS=avg([x for x in ww if x['kind']=='PS'],'score'),
          sec=avg(tt,'seconds'),USD=avg(tt,'usd_peak'),n=len(dd),correct=count('correct'),answered=count('answered'),
          unsupported=count('unsupported'),cited=count('citation_ok'),without_uiuc_ms_gpa=pct(sum(x['correct'] for x in alt),len(alt)),
          known_recall=pct(sum(x['correct'] for x in dd if x['reference'] is not None),sum(x['reference'] is not None for x in dd)),
          writing_sec=avg(ww,'seconds'),writing_USD=avg(ww,'usd_peak')))
table('results.csv',rows)
table('field_audit.csv',details)
table('eligibility.csv',traces)
table('writing_scores.csv',reviews)
table('reference.csv',[dict(program=k,**dict(zip(fields,vals)),url=projects[k]['program_url'],accessed='2026-12-22') for k,vals in gold.items()])
print((out/'results.csv').read_text(encoding='utf-8-sig'))
