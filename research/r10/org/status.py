import json, sys, datetime, time, os
started=time.time()
from pathlib import Path
root=Path.cwd()
root=Path(os.environ.get("R10_RESULTS_ROOT",root))
def status(stage,total=4096,counts=None):
    folder=root/"status"
    folder.mkdir(parents=True,exist_ok=True)
    fleet={}
    try:
        inputs=[t for t in json.loads((folder/"fleet.json").read_bytes())["tasks"] if t["id"] in (91,93)]
        fleet={k:sum(t.get(k,0) or 0 for t in inputs) for k in ("failed","retries")}
        fleet.update({k:max((t.get(k,0) or 0 for t in inputs),default=0) for k in ("eta_s","elapsed_s")})
    except (OSError,StopIteration,ValueError,KeyError):
        pass
    tasks=[dict(id=str(i),name=n,done=counts[j] if counts else 0,total=total//4,unit="片",state="done" if counts and counts[j]==total//4 else "running",elapsed_s=fleet.get("elapsed_s",time.time()-started),failed=fleet.get("failed",0),retries=fleet.get("retries",0),eta_s=fleet.get("eta_s"),note="") for j,(i,n) in enumerate(zip((1,2,5,6),"内生组织 实际权力 人员策略 冲击恢复".split()))]
    tmp=folder/"org.tmp"
    tmp.write_text(json.dumps(dict(tasks=tasks,stage=stage,updated=datetime.datetime.now().isoformat(timespec="seconds")),ensure_ascii=False),"utf8")
    tmp.replace(folder/"org.json")
if __name__=="__main__": status(sys.argv[1])



