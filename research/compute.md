# 可恢复的确定性分片

安装后用下面的小例子检查本机执行。分片号从零开始。语义名应包括输入版本、随机种子方案与编码版本。批量后端按传入顺序逐项返回 bytes。

~~~python
from megumi_benchmark.compute import Worker, cpu, reference, run

def scalar(i):
    return str(i ** 2).encode()

name = "square/v1"
batch = Worker("local", name, 4, lambda ids: [str(i*i).encode() for i in ids])
hashes = reference(name, 9, scalar, [batch])
rows = run(".megumi_runs/square", name, hashes, [cpu(name, scalar), batch])
assert rows[-1] == b"64"
~~~

reference 会先执行完整标量任务，再逐批检查候选实现，适合小型一致性测试。大规模复现应传入已有的可信 SHA256 列表。run 使用本地目录锁、每个后端一个线程和动态任务队列。设备忙、通信或运行时故障会撤下该后端，其余后端可接手。全部失效后重新调用即可。校验失败立即报错，文件缺失或损坏在恢复时重算。计划变化、已有 .bin 但缺少 plan.json 或存在计划外 .bin 时拒绝恢复。保留原目录，另建空目录运行。返回值按分片号排列，所有结果须能放入内存。

## R10

在此仓库根目录导入 research.r10.fleet.run 作为 fleet。使用上下文管理器 r10(fleet, root, key, config) 获取 (name, hashes, workers)，在上下文内调用 run(root, name, hashes, workers) 会执行整个指定实验。config 省略时使用本地卡 0，多机使用[原有设备配置](r10/fleet/README.md)和受信任 SSH 别名。配置与凭据均保留在 Git 外。

仅支持 LOCK 中的固定 CUDA 核，沿用其源码、编译参数、批量上限与逐片字节校验。没有通用 SDK 世界的 CUDA 实现。离线测试只生成源码、验证清单并模拟设备响应，不测 GPU 性能或 SSH 连通性。
