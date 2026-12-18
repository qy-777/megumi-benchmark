"""Extract de-identified sender features. Only calibration rows are inspected."""
from collect_new import a,Path,json,setup
plan,pool=setup()
data=json.loads(Path('cal.json').read_bytes())
features={}
for d,r in zip(pool[:64],data):
    assert r['id']==d['id']
    s=r['atoms']['sender']
    try:x=json.loads(json.loads((Path('cache')/(s['hash']+'.json')).read_bytes())['text'])
    except ValueError:x={}
    if not isinstance(x,dict):x={}
    table=x.get('table') or []
    shared={k:x.get(k) for k in ('answer','justification','confidence','gaps')}
    cited={str(item['id']) for item in table if isinstance(item,dict) and 'id' in item}
    gold={str(i) for i,p in enumerate(d['paragraphs']) if p['is_supporting']}
    docs={str(i):p['title']+' | '+p['paragraph_text'] for i,p in enumerate(d['paragraphs'])}
    r['atoms']['full']['chars']=len(json.dumps(docs))
    r['atoms']['sufficient']['chars']=len(json.dumps({i:v for i,v in docs.items() if i in gold}))
    summary=str(x.get('summary',''))
    answers={a.normalize(v) for v in [d['answer']]+d['answer_aliases']}
    features[d['id']]=dict(conf=str(x.get('confidence','')).lower(),cited=len(cited&gold),
        answer_present=any(' '+v+' ' in ' '+a.normalize(summary)+' ' for v in answers if v),
        summary=len(summary),schema=len(json.dumps(dict(table=table,**shared))),
        masked=len(json.dumps(dict(table=table,gaps=x.get('gaps')))))
Path('features.json').write_bytes((json.dumps(features,sort_keys=True,indent=1)+'\n').encode())
Path('cal.json').write_bytes((json.dumps(data,sort_keys=True,indent=1)+'\n').encode())
