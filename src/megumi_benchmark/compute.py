"""Content-verified shard execution. One coordinator per local run directory."""
import hashlib
import json
import re
import subprocess
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Callable, Sequence
import os
import time
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Worker:
    name: str
    semantics: str
    batch: int
    execute: Callable[[tuple[int, ...]], Sequence[bytes]]

    def __post_init__(self):
        if not isinstance(self.semantics, str) or not self.semantics.strip():
            raise ValueError("empty semantics")
        if type(self.batch) is not int or self.batch < 1:
            raise ValueError("batch")


def cpu(semantics, fn):
    return Worker("cpu", semantics, 1, lambda ids: [fn(i) for i in ids])


def _digest(row):
    if type(row) is not bytes:
        raise TypeError("expected bytes")
    return hashlib.sha256(row).hexdigest()


def _check(semantics, workers):
    if not workers or any(w.semantics != semantics for w in workers):
        raise ValueError("unsupported semantics")


def reference(semantics, count, fn, candidates=()):
    """Generate scalar hashes and check all supplied batch implementations."""
    if type(count) is not int or count < 1:
        raise ValueError("count")
    candidates = tuple(candidates)
    _check(semantics, (cpu(semantics, fn), *candidates))
    hashes = tuple(_digest(fn(i)) for i in range(count))
    for worker in candidates:
        for start in range(0, count, worker.batch):
            ids = tuple(range(start, min(count, start + worker.batch)))
            _verified(worker, ids, hashes)
    return hashes


def _verified(worker, ids, hashes):
    rows = tuple(worker.execute(ids))
    if len(rows) != len(ids):
        raise ValueError("batch length mismatch")
    for i, row in zip(ids, rows, strict=True):
        if _digest(row) != hashes[i]:
            raise ValueError(f"{worker.name} mismatch at shard {i}")
    return rows


# Coordinator locking and replace protocol from research/r10/fleet/run.py.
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


def run(root, semantics, hashes, workers):
    """Resume verified shards. Retire failed devices and redistribute their work."""
    workers, hashes = tuple(workers), tuple(hashes)
    _check(semantics, workers)
    if not hashes or any(not re.fullmatch("[a-f0-9]{64}", h) for h in hashes):
        raise ValueError("invalid reference index")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    paths = [root / f"{i}.bin" for i in range(len(hashes))]
    with exclusive(root):
        manifest = root / "plan.json"
        plan = json.dumps(["v1", semantics, hashes]).encode()
        if manifest.exists() and manifest.read_bytes() != plan:
            raise ValueError("different plan")
        existing = set(root.glob("*.bin"))
        if existing and not manifest.exists():
            raise ValueError("missing plan for existing shards")
        if existing.difference(paths):
            raise ValueError("unexpected shards outside plan")
        atomic(manifest, plan)
        pending = deque(i for i, p in enumerate(paths)
                        if not p.exists() or _digest(p.read_bytes()) != hashes[i])
        lock = Lock()

        def dispatch(worker):
            while True:
                with lock:
                    if not pending:
                        return True
                    ids = tuple(pending.popleft() for _ in range(min(worker.batch, len(pending))))
                try:
                    rows = _verified(worker, ids, hashes)
                except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
                    with lock:
                        pending.extendleft(reversed(ids))
                    return exc
                for i, row in zip(ids, rows, strict=True):
                    atomic(paths[i], row)

        with ThreadPoolExecutor(len(workers)) as pool:
            while pending:
                status = list(pool.map(dispatch, workers))
                workers = [w for w, result in zip(workers, status) if result is True]
                if not workers:
                    raise RuntimeError("all workers failed") from status[-1]
        rows = tuple(p.read_bytes() for p in paths)
        if tuple(map(_digest, rows)) != hashes:
            raise ValueError("final verification failed")
        return rows


@contextmanager
def r10(fleet, root, key, config=None):
    """Bind one locked R10 kernel to validated local or SSH CUDA devices."""
    if key not in fleet.LOCK:
        raise ValueError("unsupported kernel")
    devices = fleet.devices(Path(config) if config else None)
    refs = tuple(fleet.references()[key])
    semantics = f"r10/{key}/{fleet.LOCK[key][3]}"
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)


    def bind(device, stack):
        folder = None

        def execute(ids):
            nonlocal folder
            if folder is None:
                folder, _ = fleet.build(device, source)
                stack.callback(fleet.cmd, device,
                               f"cd {folder} && rm sim sim.cu && rmdir {folder}", timeout=15)
            raw = fleet.execute(device, folder, ids)
            if raw.strip() == b"busy":
                raise TimeoutError("GPU busy")
            return fleet.unpack(raw, ids, refs)[0]

        return Worker("ssh-cuda" if device["host"] != "local" else "cuda", semantics,
                      min(device["batch"], fleet.LOCK[key][2]), execute)

    with ExitStack() as stack:
        work = stack.enter_context(TemporaryDirectory(dir=root))
        source = fleet.sources(Path(work))[key]
        workers = tuple(bind(d, stack.enter_context(ExitStack())) for d in devices)
        yield semantics, refs, workers
