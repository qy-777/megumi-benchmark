"""Compare identical event frames after warm-up. No network or paid models."""
from statistics import median
from time import perf_counter

import yaml
from megumi import World
from megumi_benchmark.gpu import core_batch, run_batch


def ring(n):
    with open("examples/gpu.yaml") as f:
        data = yaml.safe_load(f)
    data["actors"] = {f"a{i}": dict(actions=["send", "idle"], budget={"slot": 3})
                      for i in range(n)}
    data["edges"] = [dict(source=f"a{i}", target=f"a{(i+j)%n}", detection=0.8)
                     for i in range(n) for j in (1, 2)]
    data["runtime"]["systems"] = {"discovery": "independent"}
    return World.from_yaml(yaml.safe_dump(data))


def measure(world, size, gate):
    gpu, cpu = [], []
    for iteration in range(4):
        start = perf_counter()
        result = run_batch(world, 5, size, require_signal=[gate])
        actual = [list(result.frames(i)) for i in range(size)]
        converted = perf_counter()
        expected = core_batch(world, 5, size, require_signal=[gate])
        finished = perf_counter()
        if actual != expected:
            raise AssertionError("event mismatch")
        if iteration:
            gpu.append(converted-start)
            cpu.append(finished-converted)
    print(len(world.rules.actors), size, "gpu", median(gpu), "core", median(cpu))


if __name__ == "__main__":
    for w, gate in [(World.load("examples/gpu.yaml"), "b"), (ring(12), "a1")]:
        for count in (8, 128):
            measure(w, count, gate)
