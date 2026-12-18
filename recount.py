"""Offline public check. Python 3.11+, no imports of downloaded code or SDK needed."""
import hashlib
import itertools
import json
from pathlib import Path

root = Path(__file__).resolve().parent
if not __debug__:
    raise SystemExit("Don't use -O")
for row in (root/"SHA256SUMS").read_text("ascii").splitlines():
    h, name = row.split("  ")
    assert Path(name).name == name and hashlib.sha256((root/name).read_bytes()).hexdigest() == h, name

raw = (root/"snapshot.json").read_bytes()
a,b,c = (root/"games.js").read_text("utf8").splitlines()
assert a=="const SNAP="+raw.decode()+";"
assert c=="const SNAP_HASH='"+hashlib.sha256(raw).hexdigest()+"';"
tables=json.loads(b.removeprefix("const TABLE=").removesuffix(";"))
data=json.loads(raw)
sides=["red","blue"]
for key,event in data["events"].items():
    table=tables[key]
    topic=event["topic"]
    moves=topic["moves"]
    drivers=set(data["drivers"])
    total={k:[0,0,0] for k in drivers}
    pairs=set(itertools.permutations(drivers,2))
    leaves=0
    for path,node in table.items():
        if "views" in node:
            assert len(path)<topic["rounds"]*2
            for r,s in itertools.product(*(v["legal"] for v in node["views"])):
                assert path+str(r)+str(s) in table
        else:
            leaves+=1
            assert len(path)==topic["rounds"]*2
    assert leaves==event["paths"]
    for match in event["matches"]:
        pair=tuple(match["seats"][s] for s in sides)
        pairs.remove(pair)
        path=""
        assert len(match["rounds"])==topic["rounds"]
        for n,turn in enumerate(match["rounds"],1):
            assert turn["number"]==n
            for s,k,view in zip(sides,pair,table[path]["views"],strict=True):
                record=turn["seats"][s]
                ix=view["rule"][k]
                assert [moves[i] for i in view["legal"]]==record["legal"]
                assert ix in view["legal"] and record["action"]==moves[ix]
                assert record["power"]==view["left"]
                assert (view["heard"][-1] if view["heard"] else None)==record["signal"]
                path+=str(ix)
            assert [turn["score"][side] for side in sides]==table[path]["scores"]
        x,y=table[path]["scores"]
        winner=None if x==y else pair[int(y>x)]
        assert winner==match["winner"]
        for player in pair:
            total[player][1 if winner is None else 0 if winner==player else 2]+=1
    assert not pairs
    points={p:w*3+d for p,(w,d,l) in total.items()}
    ranking=[dict(player=k,win=total[k][0],draw=total[k][1],loss=total[k][2],points=points[k],
                  rank=1+sum(value>points[k] for value in points.values()))
             for k in sorted(drivers,key=lambda k:(-points[k],k))]
    assert ranking==event["ranking"]
    print(key,leaves,"paths",len(event["matches"]),"matches",points)
print("PASS public data consistency, not provider attestation")
