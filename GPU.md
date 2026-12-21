# CUDA batch execution

Follow the SDK installation in README.md with pip, then run on a CUDA 12 host.

~~~sh
python -m pip install ".[gpu,test]"
python -I -m pytest -q tests/test_gpu.py
python -I examples/gpu_compare.py
~~~

Use megumi_benchmark.gpu.run_batch(world, seed, size, start=0, choices=None,
gates=None, require_signal=(), feedback=None). Episodes are consecutive starting at start.
Call result.frames(index) for host-only (turn, JSON state, any delivered)
tuples. The state includes all actor actions, costs and remaining resource
vectors in SDK order. Each edge includes source, destination, SDK event ID
and either an empty path for failed discovery or the input and all three
channel outputs, including discovered silence. These are private audit
records. Never pass them to an actor.

The policy proposes one configured action per actor (default first non-idle
menu item or idle), falling back to free idle on insufficient resources or
a closed gate. choices maps actor names to action IDs. gates is a Boolean
array indexed by turn, episode offset and actor. require_signal names actors
that also need a non-absent private observation on the preceding turn. Both
conditions gate the submission before costs. They do not change edge
visibility. Organization scheduling can supply the permission array when
known in advance. For interactive organization scheduling pass a trusted CPU callback
feedback(episode, turn, actor_name, inbox) returning a Python bool. It runs
once per actor in world.rules.actors order even with a closed gate or no
budget. False forces idle. A True result still requires all other gates
and affordability. inbox is an immutable tuple of (sender name, observed
symbol) pairs from the previous turn, empty initially. Undiscovered messages
and silent observations are indistinguishable. Only final observations
are copied back between turns in this mode. The callback owns organization
state. Keep a distinct state per episode and actor-private policies separate.
Freeze organization permissions throughout a turn, applying collected changes
at the next boundary. GPU execution visits turns then episodes, Core visits
episodes then turns. Create a fresh scheduler for each comparison run.
Episode numbers include start.

Supported worlds use native static edges, integral hard costs and budgets,
independent or common discovery and optionally shared expression. No custom
hooks, actor policies, joint decoding, live interventions, bundled plans,
account settlement or changing runtime rules. The module rejects unsupported
runtime options. It produces event frames only, without terminal utility or
a replay archive. Use Core for those and for other policies.

The CPU compiles SDK event coordinates and channel CDFs, supplies SDK
CoordinateRNG.uniform_batch draws and schedules rounds. GPU arrays retain
resource state and signal permission across rounds. CuPy performs policy
selection and budget settlement. A RawKernel adapted from the flat layout
in actor_cupy at 4711833 evaluates discovery and all three channel layers
per edge. Without feedback only the final arrays return to the CPU for frame conversion.

The comparison script uses identical frame outputs from a separate SDK
kernel.run policy using legal menus and private info. It measures median
wall seconds over three repetitions after one warm-up per case. World
loading and exact comparison are outside both timers. Policy preparation,
random draws, transfers, synchronization and frame conversion are included.
Core additionally constructs complete StepRecords. This is a comparison
with serial Core for this workload, not an isolated GPU speedup estimate.

## Dynamic WorldKit execution

Run from the repository root with the same pinned installation.

~~~sh
python -I examples/network_compare.py
python -I examples/network_batch.py
python -I examples/network_batch.py --noisy
~~~

The three commands emit JSON matching the layout in
[network.json](research/network.json), [network_batch.json](research/network_batch.json)
and [network_noisy.json](research/network_noisy.json). Timings will vary.
The shared [document](examples/network.json) has five seats, six turns,
one slot and seed 42. Role r1 delegates to Local or rejects whenever no8_r1_r0
is legal. Compare turn, action, view and physical with the corresponding
Godot report. View hashes use SHA-256 over compact UTF-8 JSON with sorted
keys and unescaped Unicode. Views precede decisions. Physical fingerprints
follow settlement. These exports are for trusted reviewers.

The hybrid runner calls SDK run_network with network_gpu.transform and
network_gpu.settle. CUDA resolves event recipients from scope and targets,
tests independent discovery using SDK event draws, and settles reporting
lines, prior requests, capacity, cycles and appointments before the next
decision. The CPU supplies group membership and target counts, compiles
the world, executes Local, filters dispatch, resolves bundles, costs and
scheduled effects, runs the channel layers and exports the session.
ScopeVisibility and independent MarginalDiscovery are required. The network
controller rejects multiple slots and multiple organizational commands per
seat. The lower-level transform also handles simultaneous event bundles
tested separately in tests/test_network_gpu.py.

Each sample includes world compilation through session export and CUDA
synchronization. JSON I/O and exact equality checks on the complete returned
objects are outside the timer. The first pass warms each path. Single runs
alternate order for five measured repetitions. Batch runs alternate order
for three repetitions over seeds 42 through 57. run_seeds uses asynchronous
sessions and coalesces ready transitions. Widths record actual CUDA batch
sizes for the Forest kernel. Scope results return to the CPU per turn and
discovery results per routed event. Both transfers synchronize. Only Forest
updates span sessions in one launch. All 16 default seeds produce the same
physical outcome. The separate --noisy variant changes detection to 75%
and exercises 16 distinct outcomes.

Median wall milliseconds on RTX 4070 Ti SUPER, CuPy 14.3.0 and Python 3.13.12

| Workload | Serial Core | Hybrid loop | Hybrid batch |
|---|---:|---:|---:|
| Approve | 26.56 | 37.87 | |
| Reject | 26.19 | 33.86 | |
| 16 seeds | 443.72 | 586.16 | 562.82 |
| 16 seeds with noise | 413.98 | 559.21 | 523.56 |

Hybrid execution was slower than serial Core in each case. Batching saved
time relative to sequential hybrid sessions in this sample. These timings
do not isolate transfer costs or predict performance on larger worlds.
