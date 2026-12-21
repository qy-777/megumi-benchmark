import hashlib
import argparse
import re
import os
import math
from contextlib import contextmanager
import json
import subprocess as sp
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

HERE = Path(__file__).resolve().parent
LOCK = {
    "roles2": (
        "roles2.cu",
        4608,
        8,
        "49c3b56ef01435923f2fa20ad265c88b0f02a9bcdf8eb7c9afbb54c6fc6ab2f7",
    ),
    "blind2": (
        "blind.cu",
        800,
        1,
        "2a78baad46ce4f86a000f08d14b71088dc14dd0caead97b92eedffed29e53e01",
    ),
    "flow2": (
        "flow2.cu",
        4096,
        32,
        "bdc71de8d2b73c89e2c30910f8651fa2ada40c5f97116e3e5aed20e06d20e300",
    ),
    "scale": (
        "scale.cu",
        12288,
        12,
        "8c9443a1f764ba7c46b09d7cdbb9700a6ebf6b54c770cebf978a1894c516719f",
    ),
    "network4": (
        "network.cu",
        8500,
        6,
        "d88e5c73f34b47e067ebb2b1e83cd76efb26759938cef117d6044ce58b0b9f04",
    ),
}


def approved(k, p):
    filename, _, _, expected = LOCK[k]
    src = Path(p).read_bytes()
    if (
        Path(p).name != filename
        or hashlib.sha256(src.replace(b"\r\n", b"\n")).hexdigest() != expected
    ):
        raise ValueError("unapproved source")
    return src



def devices(path):
    config = [{"card": 0}] if not path else json.loads(path.read_bytes())
    if not isinstance(config, list) or not 1 <= len(config) <= 64:
        raise ValueError("expected 1..64 devices")
    seen = set()
    for d in config:
        if not isinstance(d, dict) or set(d) - {"host", "card", "arch", "priority", "batch"}:
            raise ValueError("unexpected device fields")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", d.setdefault("host", "local")):
            raise ValueError("invalid SSH alias")
        if not re.fullmatch(r"native|sm_[0-9]{2,3}", d.setdefault("arch", "native")):
            raise ValueError("invalid architecture")
        for field, lo, hi, default in [("card", 0, 63, 0), ("batch", 1, 32, 32)]:
            val = d.setdefault(field, default)
            if type(val) is not int or not lo <= val <= hi:
                raise ValueError(field)
        key = d["host"], d["card"]
        if key in seen:
            raise ValueError("duplicate GPU")
        seen.add(key)
        order = d.setdefault("priority", [])
        if not isinstance(order, list) or not all(k in LOCK for k in order):
            raise ValueError("priority")
        d["priority"] = list(dict.fromkeys([*order, *LOCK]))
    return config


def cmd(device, code, src=b"", timeout=120):
    host = device["host"]
    if host == "local":
        args = ["sh", "-c", code]
    else:
        args = ["ssh", "-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
                "-oForwardAgent=no", "-oClearAllForwardings=yes", "-oConnectTimeout=5",
                host, code]
    out = sp.run(args, check=False, input=src, capture_output=True, timeout=timeout)
    if out.returncode:
        raise RuntimeError("worker command failed", out.returncode)
    return out.stdout


def instrument(src):

    s = src.decode().replace("int main(", "int shard_main(")
    s, n = re.subn(
        r"(?m)^ *(\w+<<<.*?>>>[^\n]*?;)\r?$",
        r" cudaEventRecord(beginKernel); \1 cudaEventRecord(endKernel);",
        s,
    )
    assert n == 1
    s, n = re.subn(
        r"(?m)^(.*cudaMemcpy\(.*;)\r?$",
        r"\1\n float ms; if(cudaEventElapsedTime(&ms,beginKernel,endKernel))return 8; gpu+=ms;",
        s,
    )
    assert n == 1
    return (
        """#include <cuda_runtime.h>
#include <time.h>
cudaEvent_t beginKernel,endKernel;
double gpu;
"""
        + s
        + r"""
int main(int argc,char**argv){
 if(cudaEventCreate(&beginKernel)||cudaEventCreate(&endKernel))return 6;
 for(int j=1;j<argc;j++){
   gpu=0;
   if(shard_main(2,argv+j-1))return 7;
   printf("%.6f %.6f\n",gpu/1000.,double(clock())/CLOCKS_PER_SEC);
   fflush(stdout);
 }
}
"""
    ).encode()


def build(device, path):
    src = approved(next(k for k, v in LOCK.items() if v[0] == Path(path).name), path)
    src = instrument(src.replace(b'\r\n', b'\n'))
    digest = hashlib.sha256(src).hexdigest()
    arch = device["arch"]
    card = device["card"]
    flags = (
        "-DH=2048 -DN=32768"
        if "flow2.cu" in str(path)
        else "-DH=2048 -DN=65536"
        if "scale.cu" in str(path)
        else "-DH=2048 -DN=4096"
        if "roles2.cu" in str(path)
        else ""
    )
    code = f"""set -e
d=$(mktemp -d /tmp/sim.XXXXXXXXXX)
cd "$d"
cat >sim.cu
echo '{digest}  sim.cu' | sha256sum -c - >/dev/null
CUDA_VISIBLE_DEVICES={card} nvcc {flags} -arch={arch} -std=c++17 -O3 sim.cu -o sim
printf %s "$d"
"""

    d = cmd(device, code, src).decode().strip()
    if not re.fullmatch("/tmp/sim[.][a-zA-Z0-9]{10}", d):
        raise ValueError("invalid temporary directory")
    return d, digest


def digest(data):
    return hashlib.sha256(data).hexdigest()


def references(smoke=False):
    if smoke:
        return {k: [digest(dummy(i)) for i in range(3)] for k in LOCK}
    expected = json.loads((HERE / "expected.json").read_bytes())
    entries = iter((HERE / "shards.sha256").read_text("ascii").splitlines())
    refs = {}
    for k in sorted(LOCK):
        refs[k] = [next(entries) for _ in range(LOCK[k][1])]
        if digest(bytes.fromhex("".join(refs[k]))) != expected[k]:
            raise ValueError("reference index mismatch")
    if next(entries, None) is not None:
        raise ValueError("extra reference")
    return refs


def sources(root):
    work = root / "build"
    work.mkdir(exist_ok=True)
    for k in ("network4", "blind2", "flow2"):
        filename = LOCK[k][0]
        src = HERE.parent / ("org" if k == "flow2" else "ai") / filename
        (work / filename).write_bytes(approved(k, src))
    for script in ("scale.py", "roles.py"):
        sp.run([sys.executable, "-I", "-X", "utf8", str(HERE.parent / "org" / script)],
               cwd=work, check=True)
    paths = {k: work / spec[0] for k, spec in LOCK.items()}
    for k, path in paths.items():
        instrument(approved(k, path).replace(b"\r\n", b"\n"))
    return paths


def atomic(path, data):
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    for attempt in range(6):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(.1)


def save(path, obj):
    atomic(path, json.dumps(obj, indent=2).encode())


@contextmanager
def exclusive(root):
    # OS releases the lock on exit, even after a coordinator crash.
    with (root / ".coordinator").open("a+b") as file:
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def dummy(i):
    return json.dumps({"id": i, "rows": [[42]], "smoke": True}).encode()


def execute(device, folder, ids):
    card = device["card"]
    return cmd(device, f"""set -e
cd {folder}
busy=$(nvidia-smi -i {card} --query-gpu=utilization.gpu --format=csv,noheader,nounits)
if [ "$busy" -ge 40 ]; then echo busy; exit; fi
CUDA_VISIBLE_DEVICES={card} timeout 85 ./sim {" ".join(map(str, ids))}""")


def unpack(raw, ids, refs):
    lines = raw.splitlines()
    if len(lines) != 2 * len(ids):
        raise ValueError("truncated response")
    gpu = 0.
    for i, row, t in zip(ids, lines[::2], lines[1::2], strict=True):
        if digest(row) != refs[i]:
            raise ValueError(f"reference mismatch at shard {i}")
        g, cpu = map(float, t.split())
        if not (math.isfinite(g) and g > 0 and math.isfinite(cpu) and cpu >= 0):
            raise ValueError("invalid timing")
        gpu += g
    return lines[::2], gpu


class Queue:
    def __init__(self, root, refs, paths, config, smoke):
        self.root, self.refs, self.paths = root, refs, paths
        self.config, self.smoke = config, smoke
        self.lock = Lock()
        self.pending, self.done = {}, {}
        self.errors = dict.fromkeys(refs, 0)
        self.stats = [{"done": 0, "state": "ready"} for _ in config]
        self.started = time.monotonic()
        for k, hashes in refs.items():
            folder = root / "results" / k
            folder.mkdir(parents=True, exist_ok=True)
            self.pending[k] = deque(i for i in range(len(hashes)) if not self.valid(k, i))
            self.done[k] = len(hashes) - len(self.pending[k])
        self.initial = self.done.copy()

    def path(self, k, i):
        return self.root / "results" / k / f"{i}.json"

    def valid(self, k, i):
        f = self.path(k, i)
        return f.exists() and digest(f.read_bytes()) == self.refs[k][i]

    def record(self, **event):
        with (self.root / "events.jsonl").open("a", encoding="ascii") as f:
            print(json.dumps(dict(at=time.time(), **event)), file=f)

    def status(self, state):
        elapsed = time.monotonic() - self.started
        rows = []
        for k, d in self.done.items():
            n = len(self.refs[k])
            rate = (d - self.initial[k]) / max(.001, elapsed)
            rows.append(dict(name=k, done=d, total=n, retries=self.errors[k],
                             eta_s=round((n-d)/rate) if rate else None))
        save(self.root / "status/fleet.json", dict(updated=time.time(), state=state,
             smoke=self.smoke, elapsed_s=round(elapsed), devices=self.stats, tasks=rows))

    def worker(self, slot):
        device = self.config[slot]
        stats = self.stats[slot]
        bins = {}
        failures = 0
        try:
            while not (self.root / "stop").exists():
                with self.lock:
                    k = next((k for k in device["priority"] if self.pending.get(k)), None)
                    if not k:
                        break
                    q = self.pending[k]
                    batch = min(device["batch"], LOCK[k][2], len(q))
                    ids = [q.popleft() for _ in range(batch)]
                    stats["state"] = "running"
                start = time.monotonic()
                try:
                    if self.smoke:
                        raw = b"".join(dummy(i) + b"\n1 1\n" for i in ids)
                    else:
                        if k not in bins:
                            bins[k], sha = build(device, self.paths[k])
                            with self.lock:
                                self.record(slot=slot, k=k, build=sha, source=LOCK[k][3])
                        raw = execute(device, bins[k], ids)
                        if raw.strip() == b"busy":
                            raise TimeoutError("device busy")
                    rows, gpu = unpack(raw, ids, self.refs[k])
                    for i, row in zip(ids, rows, strict=True):
                        atomic(self.path(k, i), row)
                except (RuntimeError, sp.SubprocessError, ValueError, OSError) as exc:
                    with self.lock:
                        missing = [i for i in ids if not self.valid(k, i)]
                        q.extendleft(reversed(missing))
                        self.done[k] += len(ids)-len(missing)
                        self.errors[k] += 1
                        self.record(k=k, retry=missing, slot=slot, error=type(exc).__name__)
                        stats["state"] = "retry"
                    failures += 1
                    if failures >= 4:
                        stats["state"] = "offline"
                        return
                    time.sleep(2 ** failures)
                    continue
                with self.lock:
                    self.done[k] += len(ids)
                    stats["done"] += len(ids)
                    self.record(slot=slot, k=k, ids=ids, gpu_s=None if self.smoke else gpu,
                                wall_s=time.monotonic()-start, sha=digest(raw))
                failures = 0
            stats["state"] = "idle"
        finally:
            for d in bins.values():
                try:
                    cmd(device, f"cd {d} && rm sim sim.cu && rmdir {d}", timeout=15)
                except (RuntimeError, sp.SubprocessError, OSError):
                    with self.lock:
                        self.record(slot=slot, cleanup="unconfirmed")

    def run(self):
        with ThreadPoolExecutor(len(self.config)) as pool:
            while any(self.pending.values()) and not (self.root / "stop").exists():
                active = [i for i, d in enumerate(self.stats) if d["state"] != "offline"]
                if not active:
                    break
                jobs = [pool.submit(self.worker, i) for i in active]
                while not all(job.done() for job in jobs):
                    with self.lock:
                        self.status("running")
                    time.sleep(.25 if self.smoke else 2)
                for job in jobs:
                    job.result()
        if any(self.pending.values()):
            self.status("paused")
            raise SystemExit("Incomplete. Inspect events.jsonl, remove stop and resume.")
        self.status("auditing")
        for k, hashes in self.refs.items():
            folder = self.root / "results" / k
            if (len(list(folder.glob("*.json"))) != len(hashes)
                    or not all(self.valid(k, i) for i in range(len(hashes)))):
                raise ValueError(f"audit failed for {k}")
        save(self.root / "fleet-audit.json", dict(final=True, smoke=self.smoke, counts=self.done,
             ordered_sha256={k:digest(bytes.fromhex("".join(v))) for k,v in self.refs.items()}))


def main():
    if not __debug__:
        raise RuntimeError("Assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["smoke", "prepare", "start"])
    parser.add_argument("root", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--cpu-volume", type=Path)
    args = parser.parse_args()
    if args.mode != "start" and (args.config or args.cpu_volume):
        parser.error("device configuration and CPU volume apply only to start")
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    smoke = args.mode == "smoke"
    marker = root / "plan.json"
    with exclusive(root):
        plan = dict(smoke=smoke, kernels=LOCK, index=digest((HERE/"expected.json").read_text("ascii").encode()))
        if marker.exists():
            if json.loads(marker.read_bytes()) != json.loads(json.dumps(plan)):
                raise ValueError("plan changed, use a new directory")
        elif any(f.name != ".coordinator" for f in root.iterdir()):
            raise ValueError("choose an empty output folder")
        else:
            save(marker, plan)
        refs = references(smoke)
        paths = sources(root)
        if args.mode == "prepare":
            print("Source and index checks passed.")
            return
        (root / "status").mkdir(exist_ok=True)
        for name in ("fleet-audit.json", "terminal.json"):
            (root / name).unlink(missing_ok=True)
        queue = Queue(root, refs, paths, devices(args.config), smoke)
        try:
            queue.run()
            if args.cpu_volume:
                queue.status("analyzing")
                sp.run([sys.executable, "-I", str(HERE/"finalize.py"), str(root),
                        str(args.cpu_volume.resolve())], check=True)
            queue.status("passed")
            save(root / "terminal.json", dict(state="passed", smoke=smoke,
                 statistics=bool(args.cpu_volume)))
        except Exception:
            queue.status("failed")
            raise
        print("Smoke passed." if smoke else "Sampling and shard audit passed.")


if __name__ == "__main__":
    main()
