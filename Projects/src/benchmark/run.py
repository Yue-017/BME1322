"""Offline by default. --review runs only the original short writing exercises."""
import argparse,csv,json,sys,os
from pathlib import Path
from datetime import date,datetime
from collections import Counter
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from part_b.matcher import compare
from part_b.advisor import review

def read(name):
    return json.loads((ROOT/name).read_text(encoding='utf-8-sig'))

def csvfile(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def build():
    profiles=read('profiles.json')
    writing=read('writing.json')
    assert len({p['source'] for p in profiles})==len(profiles)==len({p['id'] for p in profiles})
    assert all(p['source'].startswith('https://') for p in profiles+writing)
    assert all(not set(p['admit'])&set(p['reject']) for p in profiles)
    assert all(w['split']==profiles[13]['split'] for w in writing if 'MSApplication' in w['source'])
    for split in ['validation','test']:
        folder=ROOT/split
        folder.mkdir(exist_ok=True)
        group=[p for p in profiles if p['split']==split]
        docs=[w for w in writing if w['split']==split]
        results=[]
        tasks=[]
        for p in group:
            for decision in ('admit','reject'):
                for program in p[decision]:
                    results.append(dict(profile_id=p['id'],target=program,result=decision,
                        **{k:p[k] for k in ('gpa','toefl','ielts','gre','note','source_type','source')},accessed='2026-12-22'))
            # Exact scores only. Thresholds are explicitly synthetic and independent of decisions.
            for field,threshold in [('gpa',3.5),('toefl',100),('ielts',7)]:
                profile={}
                raw=p[field]
                if raw and raw.replace('.','',1).isdigit():
                    profile[field]=float(raw)
                if field=='gpa' and raw and '/' in raw:
                    profile[field],profile['scale']=map(float,raw.split('/'))
                score=profile.get(field)
                missing=score is None or (field=='gpa' and profile.get('scale')!=4)
                expected='待核实' if missing else ('达到总分线' if score>=threshold else '低于总分线')
                tasks.append(dict(id=p['id']+'-'+field,profile=profile,field=field,
                    report={'requirements':{'min_'+field:{'value':threshold},'gpa_scale':{'value':4}}},
                    expected=expected,synthetic_policy=True))
        for n in range(8 if split=="validation" else 12):
            field,threshold,step=[("gpa",3.2,0.1),("toefl",95,1),("ielts",6.5,0.5)][n%3]
            if split=="test":
                threshold={"gpa":3.6,"toefl":104,"ielts":4.5}[field]
            threshold=round(threshold+step*(n//3),2)
            for sign in [0,-1]:
                tasks.append(dict(id=f"synthetic-{split}-{n}-{abs(sign)}",
                    profile={field:round(threshold+sign*step,2),"scale":4},field=field,
                    report={"requirements":{"min_"+field:{"value":threshold},"gpa_scale":{"value":4}}},
                    expected="达到总分线" if sign==0 else "低于总分线",synthetic_policy=True))
        csvfile(folder/'outcomes.csv',results)
        csvfile(folder/'writing.csv',[dict(**{k:v for k,v in w.items() if k!='criteria'},criteria=' / '.join(w['criteria']),accessed='2026-12-22') for w in docs])
        (folder/'rules.json').write_text(json.dumps(tasks,ensure_ascii=False,indent=2),encoding='utf8')
        print(split,len(group),'profiles',Counter(x['result'] for x in results),len(tasks),'rules',len(docs),'writing')

def evaluate(split,live):
    folder=ROOT/split
    counts=Counter()
    for case in read(split+'/rules.json'):
        row=compare(case['report'],case['profile'],date(2026,12,22))['rows'][['gpa','toefl','ielts'].index(case['field'])]
        counts[case['expected']]+=1
        if row[-1]!=case['expected']:
            raise SystemExit('Mismatch '+case['id']+': '+row[-1])
    print(split,'PASS',sum(counts.values()),'missing or incomparable',counts['待核实'])
    if live:
        if not os.getenv('DEEPSEEK_API_KEY'):
            raise SystemExit('Missing DeepSeek key')
        out=folder/('reviews_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.csv')
        rows=[]
        for w in read('writing.json'):
            if w['split']!=split:continue
            answer=review(dict(kind=w['kind'],text=w['draft'],targets=[]))['answer']
            if answer.startswith(('=','-','+','@')):answer="'"+answer
            rows.append(dict(id=w['id'],model=os.getenv('DEEPSEEK_MODEL') or 'deepseek-flash',draft=w['draft'],
                             answer=answer,criteria=' / '.join(w['criteria']),issue1='',issue2='',actionable='',faithful=''))
            csvfile(out,rows)
        print(out)

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--split',choices=['validation','test'],default='validation')
    a.add_argument('--build',action='store_true')
    a.add_argument('--review',action='store_true')
    args=a.parse_args()
    if args.build:build()
    evaluate(args.split,args.review)
