"""Exercise an installed Benchmark wheel with the frozen minimal world."""
from hashlib import sha256
import json
from random import Random

from megumi import World
from megumi.replay.bundle import history_fingerprint, import_bundle, replay_bundle
from megumi_benchmark import compute, make
from megumi_benchmark.strategy import bind, policy


def test_policy_shards(tmp_path):
    world = "vendor/minimal.yaml"
    plan = policy([{"0": ["send"], "1": ["idle"], "2": ["idle"]}], [1])
    seeds = (42, 43)
    spec = json.dumps([plan, seeds], sort_keys=True)
    semantics = "minimal/v1/" + sha256(spec.encode()).hexdigest()

    def episode(i):
        env = make(world, role="sender")
        try:
            act = bind(json.loads(spec)[0], Random(seeds[i]))
            obs, _ = env.reset(seed=seeds[i])
            while env.legal_actions():
                obs, _, _, _, _ = env.step(act(str(obs["turn"]), env.legal_actions()))
            return json.dumps(env.replay(), sort_keys=True).encode()
        finally:
            env.close()

    hashes = compute.reference(semantics, len(seeds), episode)
    rows = compute.run(tmp_path, semantics, hashes, [compute.cpu(semantics, episode)] * 2)
    compiled = World.load(world)
    sends = 0
    for seed, row in zip(seeds, rows, strict=True):
        bundle = json.loads(row)
        assert bundle["master_seed"] == seed
        actions = [a for _, seat, a in bundle["actions"] if seat == 0]
        assert actions == [["send"], ["idle"], ["idle"]]
        history = replay_bundle(import_bundle(bundle), compiled.bindings,
                                config_hash=compiled.config_hash,
                                interventions=compiled.interventions)
        assert history_fingerprint(history) == bundle["fingerprint"]
        sends += actions.count(["send"])
    assert sends == 2
