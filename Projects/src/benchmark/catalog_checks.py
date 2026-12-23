"""Date extraction replay and deterministic profile checks. --live tests discovery."""
from pathlib import Path
import sys,csv,re,os
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from part_b.recommend import catalog,recommend
from part_a.retrieval import search_candidates
from urllib.parse import urlsplit
rows={p['program_id']:p for p in catalog(include_regional=False)}
def save(name,records):
 with (root.parent/'results'/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
records=[]
for p in csv.DictReader((root.parent/'results/catalog.csv').open(encoding='utf-8-sig')):
 key=p['id'];r=rows[key]
 if p['date']:
  assert urlsplit(p['source']).hostname.endswith('.'+r['domain']) or urlsplit(p['source']).hostname==r['domain']
  assert p['date']==r['deadline'] and p['date'] in [x['date'] for x in r['deadlines']]
 else:assert not r['deadlines']
 records.append(dict(id=key,split='validation' if key.startswith(('uiuc','stanford','gatech')) else 'test',target=p['date'],first_pass=p['candidate'],status=('hit' if p['date']==p['candidate'] else 'different_round' if p['candidate'] else 'miss') if p['date'] else ('reject_year' if re.fullmatch(r'20\d\d-\d\d-\d\d',p['candidate']) else 'no_label'),source=p['source'] or p['program']))
save('date_replay.csv',records)
assert len(rows)==55 and sum(bool(p['deadline']) for p in rows.values())==25
assert all(not rows[k]['deadline'] for k in ('northwestern_me_ms_fall_2027','upenn_robotics_mse_fall_2027'))
assert len(rows['duke_me_ms_fall_2027']['deadlines'])==1
cases=[({'major':'生物医学工程'},'', 'bme'),({'major':'BME','goals':'机械工程'},'','_me_'),({'major':'电子工程'},'推荐机器人','robotics'),({'research':'医疗器械'},'','bme'),({'internships':'robotics'},'','robotics'),({'major':'机械工程'},'推荐 MEng','meng'),({'major':'ECE'},'','ece'),({'term':'2028 Fall'},'',None)]
checks=[]
for profile,q,expected in cases:
 with patch('part_b.recommend.search_candidates',return_value=[]) as search:
  result=recommend(dict(profile=profile,question=q),'2026-12-22',include_regional=False)
  ids=result['ids']
  assert (ids and all(expected in k or (expected=='ece' and 'eecs' in k) for k in ids)) if expected else not ids,(q,ids)
  assert all(rows[k]['deadline']>='2026-12-22' for k in ids)
  checks.append(dict(profile=str(profile),question=q,expected=expected,ids=' '.join(ids)))
save('profile_checks.csv',checks)
print('offline pass',len(rows),len(checks))
if '--live' in sys.argv:
 for major in ['BME','机械工程','机器人']:
  r=recommend(dict(profile={'major':major}))
  print(major,len(r['ids']),r['answer'].split('\n\n')[-1][:260])
with patch('part_b.recommend.search_candidates',return_value=[dict(url='https://example.edu/events/fair'),dict(url='https://example.edu/apply')]) as service:
 low=recommend(dict(profile=dict(major='BME',scale=4,gpa=3.1,research='private note')),'2026-12-22',include_regional=False)
 assert '低于 3.2' in low['answer'] and 'private' not in str(service.call_args)
 assert '/events/' not in low['answer'] and '/apply' in low['answer']
 assert not recommend(dict(profile=dict(major='机械')),'2027-06-01',include_regional=False)['ids']
 assert '低于 3.2' not in recommend(dict(profile=dict(major='BME',scale=100,gpa=3.1)),'2026-12-22',include_regional=False)['answer']
