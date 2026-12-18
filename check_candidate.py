"""Check the shape of an untrusted nomination. Never executes the submission or posts scores."""
import json
import sys
from pathlib import Path


def require(ok):
    if not ok:
        raise ValueError("Invalid nomination or mismatched revision")


def mapping(items):
    require(len(dict(items))==len(items))
    return dict(items)


def text(v,n):
    return isinstance(v,str) and 0<len(v)<=n and v.strip()==v and v.isprintable()


def check(raw):
    require(len(raw)<=8192)
    d=json.loads(raw,object_pairs_hook=mapping)
    require(isinstance(d,dict) and set(d)=={"format","status","topic","revision","suggested"})
    require(d["format"]=="megumi-nomination/2" and d["status"]=="pending")
    require(d["suggested"]=="" or text(d["suggested"],80))
    t=d["topic"]
    require(isinstance(t,dict))
    if d["revision"] is not None:
        standard=json.loads(Path(__file__).with_name("snapshot.json").read_bytes())
        require(any(ev["revision"]==d["revision"] and
                    json.dumps(ev["topic"],sort_keys=True)==json.dumps(t,sort_keys=True)
                    for ev in standard["events"].values()))
        return "Reference verified. Pending independent host run."
    require(set(t)=={"title","moves","scores","rounds","seed","limit","route"})
    require(text(t["title"],100) and type(t["moves"])==list)
    n=len(t["moves"])
    require(n in (2,3) and all(text(x,16) for x in t["moves"]) and len(set(t["moves"]))==n)
    require(type(t["rounds"])==type(t["seed"])==type(t["limit"])==int)
    require(1<=t["limit"]<=t["rounds"]<=3 and t["seed"] in (21,42))
    require(t["route"] in ("both","none","red","blue","fog"))
    s=t["scores"]
    require(type(s)==list and len(s)==n and all(type(r)==list and len(r)==n and
            all(type(x)==int and abs(x)<=99 for x in r) for r in s))
    if t["route"]!="both":
        return "Separate channel review required. No automatic tournament."
    if all(s[i][j]==s[j][i] for i in range(n) for j in range(n)):
        return "Practice only. All scores are tied."
    return "Valid shape. Pending host review and independent run."


if __name__=="__main__":
    with Path(sys.argv[1]).open("rb") as f:
        print(check(f.read(8193)))
