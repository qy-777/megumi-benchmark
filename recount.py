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

lock=(root/"open-plan.json").read_bytes()
plan=json.loads(lock)
evidence=(root/"model.json").read_bytes()
model=json.loads(evidence)
assert model["plan_sha256"]==hashlib.sha256(lock).hexdigest()=="02f531ab35ff14f5213846c13014ccfdf6eac244625121b01716b9bc56bf0ddc"
assert plan["snapshot_sha256"]==hashlib.sha256(raw).hexdigest()
assert plan["build"]==data["build"]
lines=(root/"model.js").read_text("utf8").splitlines()
assert lines[0]=="const OPEN="+evidence.decode()+";"
assert json.loads(lines[1].removeprefix("const PLAN=").removesuffix(";"))==plan
assert set(model)=={"plan_sha256","events"} and model["events"].keys()==plan["events"].keys()
wins=draws=losses=calls=tokens=0
for key in plan["order"]:
    ev=model["events"][key]
    assert set(ev)=={"games","revision","id","usage"}
    assert ev["revision"]==plan["events"][key]["revision"]==data["events"][key]["revision"]
    rounds=plan["events"][key]["rounds"]
    assert len(ev["usage"])==2*rounds
    for rec in ev["usage"]:
        assert set(rec)=={"prompt_tokens","completion_tokens","total_tokens"}
        assert all(type(x)==int and x>=0 for x in rec.values())
        assert rec["prompt_tokens"]+rec["completion_tokens"]==rec["total_tokens"]
        assert rec["prompt_tokens"]<=plan["input_reserve"] and rec["completion_tokens"]<=plan["max_output"]
        calls+=1
        tokens+=rec["total_tokens"]
    for game,pair in zip(ev["games"],plan["schedule"],strict=True):
        assert set(game)=={"seats","actions","scores","winner"} and game["seats"]==pair
        path=""
        assert len(game["actions"])==rounds
        for picks,scores in zip(game["actions"],game["scores"],strict=True):
            for view,slot,action in zip(tables[key][path]["views"],pair,picks,strict=True):
                assert type(action)==int and action in view["legal"]
                if slot!="A":
                    assert action==view["rule"][plan["opponent"]]
                path+=str(action)
            assert scores==tables[key][path]["scores"]
        x,y=tables[key][path]["scores"]
        win=None if x==y else pair[int(y>x)]
        assert win==game["winner"]
        wins+=win=="A"
        draws+=win is None
        losses+=win==plan["opponent"]
assert calls==plan["max_calls"]
print(plan["model"],"vs",plan["opponent"],"W/D/L",wins,draws,losses,"calls",calls,"tokens",tokens)
menus=json.loads((root/"menus.js").read_text().removeprefix("const MENUS=").removesuffix(";\n"))
assert len(menus["paths"])==120
for config,nodes in menus["paths"].items():
    _,rounds,_,route,_=config.split("-")
    assert "" in nodes
    for path,pair in nodes.items():
        assert len(pair)==2 and len(path)%2==0 and len(path)<int(rounds)*2
        views=[menus["views"][idx] for idx in pair]
        for side,view in zip(sides,views,strict=True):
            assert all(x in view["legal"] for x in view["rule"].values())
            if route in ("none", *sides) and route!=side:
                assert not view["heard"]
            for n,signal in zip(view["times"],view["heard"],strict=True):
                assert n<=len(path)//2 and type(signal)==int and signal in (0,1)
        if len(path)+2<2*int(rounds):
            assert all(path+str(a)+str(b) in nodes for a,b in itertools.product(*(v["legal"] for v in views)))
print("PASS 120 SDK menu variants")

scenes=json.loads((root/"scenes.js").read_text("utf8").removeprefix("const SCENES=").removesuffix(";\n"))
assert set(scenes)=={"court","signal"}
for key,scene in scenes.items():
    count,length=(5,12) if key=="court" else (4,16)
    assert scene["engine"]["version"]=="2.0.0rc14" and scene["seed"]==17
    seats=set(scene["roles"])
    assert len(seats)==count and all(len(gs)==4 for gs in scene["conditions"].values())
    assert set(scene["conditions"])==set(map(str,[*range(8),17]))
    for games in scene["conditions"].values():
        for g,first in zip(games,[("author","author"),("reply","author"),("reply","work"),("work","reply")],strict=True):
            assert g["players"]==dict(dict.fromkeys(seats,"author"),r0=first[0],r1=first[1])
            assert len(g["steps"])==length and g["initial"]==games[0]["initial"]
            for step in g["steps"]:
                assert set(step)==seats
                for ref in step.values():
                    assert type(ref)==int and 0<=ref<len(scene["pool"])
                    row=scene["pool"][ref]
                    assert set(row)=={"actions","after","cost"}
                    assert all(0<=v for v in row["cost"].values())
                    v=row["after"]
                    assert all(sender in seats for sender,_ in v["received"])
                    assert v["met"] is (all(x>=limit for _,x,limit in v["goals"]) if v["goals"] else None)
print("PASS 2 public projects, 72 games, 1008 steps, role objectives")
