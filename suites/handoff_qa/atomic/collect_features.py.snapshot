"""Add packet lengths without any further calls."""
from atoms import split,json,Path
rows=json.loads(Path('cal.json').read_bytes())
for r,d in zip(rows,split('cal')):
    assert r['id']==d['id']
    docs={str(i):p['title']+' | '+p['paragraph_text'] for i,p in enumerate(d['paragraphs'])}
    oracle={str(i):docs[str(i)] for i,p in enumerate(d['paragraphs']) if p['is_supporting']}
    assert len(oracle)==2
    r['atoms']['full']['chars']=len(json.dumps(docs))
    r['atoms']['sufficient']['chars']=len(json.dumps(oracle))
Path('cal.json').write_bytes((json.dumps(rows,sort_keys=True,indent=1)+'\n').encode())
