# MEGUMI Benchmark

[研究入口与跨模块验收](RESEARCH.md) · [Forest、共享表达与逐轮核查](research/trace.md) · [CUDA 批处理](GPU.md)

[R10 合成任务网与组织实验](research/r10/README.md) 提供结果、数据分卷校验清单和独立复算步骤。统计复算无需 GPU 或 SDK。

无头科研评测。评测器负责实验计划、并发、预算、配对统计、断点与归档。物理演化、私有投影和重放统一使用锁定版本的 MEGUMI SDK 公开接口。

## 安装与验收

请在仓库根目录使用全新 Python 3.13 虚拟环境。Benchmark 1.2.0 使用 [Engine 2.0.0 wheel](https://github.com/qy-777/megumi/releases/download/engine-v2.0.0/megumi_engine-2.0.0-py3-none-any.whl)。bootstrap.py 将 wheel 和独立锁定的 1.0.0 参考样例下载到 vendor/ 并校验，之后可用 --offline 检查缓存。发布前可预置同摘要的 wheel。请用下方 pip 命令安装 SDK。uv pip 0.10.8 安装本地 wheel 时可能不记录 archive_info.hashes，导致来源校验失败。此时用 python -m pip install --force-reinstall --no-deps --require-hashes -r requirements-sdk.txt 重新安装。复现 Engine 1.1.0 请用独立工作树检出 7634c68，按该提交的 README 安装。

~~~sh
python -I bootstrap.py
python -m pip install --no-deps --require-hashes -r requirements-sdk.txt
python -m pip install ".[test,strategy]"
python -m pip check
python -I -m pytest -q
python -m suites.handoff_qa.verify
~~~

[交接评测数据](suites/handoff_qa/)含 60 题原子标定实验的留出结果、120 题因素实验的留出结果和早期配对对照。离线命令验证原始锁定文件和表格。条件转移、迁移分析属于事后诊断。所有自动化验收均不需要 API 密钥或 GPU。

## 最小实验

~~~sh
python -m megumi_benchmark validate examples/smoke.yaml
python -m megumi_benchmark run examples/smoke.yaml --output .megumi_runs/demo
python -m megumi_benchmark verify examples/smoke.yaml --output .megumi_runs/demo
~~~

计划使用从当前工作目录解析的显式世界路径。示例包含两个种子、两档信道、四种本地策略。省略 run 的输出参数会创建独立目录。中断后用 resume 继续，report 重建统计，verify 只读校验哈希并按记录动作重放。切换输入、SDK、评测器或实验计划后请新建运行目录。

## 外部策略

~~~python
from megumi_benchmark import make

env = make("vendor/minimal.yaml", role="sender")
obs, info = env.reset(seed=42)
while env.legal_actions():
    obs, reward, done, truncated, info = env.step(env.legal_actions()[0])
bundle = env.replay()
env.close()
~~~

组合动作须在合法菜单内。紧凑菜单用 next_actions(picks) 逐步查询。每次 step 推进到该席下一次决策或终局。evaluate=False 时返回空奖励向量。

## 研究口径

- 支持多角色对照、固定对手、参数扫描和跨局接力。每个样本保留物理战报。玩家均值剔除环境席与观察席。局部 CFR+ 与局部最优响应只做单步参考。
- 同条件、同席位、同种子配对。报告样本方差、下尾 CVaR10、配对差与标准误。缺失值保留为空。模型费用按实际返回用量记录。
- 远程调用选装 llm 依赖，密钥仅从 PROVIDER_API_KEY 形式的环境变量读取，例如 DEEPSEEK_API_KEY。仅对可信世界启用本地 Python 扩展。
- run_manifest.json 绑定 SDK 版本、wheel 及实际文件摘要、评测器源码摘要和世界配置。校验失败时禁止继续旧任务。更换 SDK 时同步更新 bootstrap.py、requirements-sdk.txt 和 engine.lock.json 并复验物理指纹。
