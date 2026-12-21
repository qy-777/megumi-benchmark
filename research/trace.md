# 机制核查

按 README 安装后运行 `python -I -m pytest -q tests/test_trace.py`。参见该文件中的完整调用。

1. 用 RESEARCH.md 的世界、可见性、决策、结算和计算清单冻结 scenario。至少绑定世界摘要、SDK 语义版本、种子、策略和干预。更换世界须另立对照组。
2. 每个 Claim 写理论、可证伪机制、声明位置、触发谓词、预期步数及无法解释的偏差。手写脚本用 assumption。solver 的 rationale 要列出算法、输入收益、解和残差检验来源。此字段是研究者声明，核查器不会代为证明均衡。
3. 每组生成一次 secrets.token_bytes(32)，仅在受信环境保存。为每个后端调用 record，逐步提交连续零基步号、非空 JSON 对象和是否触发。统一字符串键、单位、字段和顺序。禁止用占位步补齐。未实现的后端传空序列和 status="unsupported"，人工向量标 fixture。
4. 只持久化 Trace.model_dump_json()，用 Trace.model_validate_json 读回。后端名用公开标识。证据和触发标志均以带密钥摘要记录。相同组内摘要可关联，轨迹长度可见。原始帧、密钥、包含触发次数和首次偏差的 audit 报告仅供获授权的离线核查者，不能发送给策略。
5. audit(claim, reference, *others, key=key, scenario=scenario) 校验组别、封签和每一步。须列出所有计划后端。至少两份执行轨迹、触发非零且完全一致才通过。首次偏差从零计数。缺步、乱序或封签损坏抛错。检查只覆盖适配器提交的字段，信任采集端和持密钥者。

## 复现与边界

共享表达固定发送两次。expression_frames 核对动作与信道轨迹，要求编译元数据指定共享发送者且同一具体事件进入两席信道。按锁定 SDK 语义仅 out 层复用抽样坐标，base 和 in 仍按席。关闭共享的同参对照即使两席符号相等也记零触发。此检查依赖 SDK 契约，没有直接观测随机数调用。会话和重放共用内核，不能推断 GPU 等价。

组织例中两根节点先申请、次轮同意、最后退出。forest_frames 记录动作、事件、父节点和向下许可变化，核查授权仅新增一次。
两席独立状态机提供参考，只覆盖无竞争的单次申请、接受与退出。任命产生的向上权限不计入向下授权。这里没有验证多上级竞争、寻优或联盟形成。

按 [GPU 安装说明](../GPU.md) 配置 CUDA 后运行 `python -I -m pytest -q -rs tests/test_trace.py tests/test_gpu.py`。没有 CUDA 时，跳过的用例不构成 GPU 证据。两种跨模块对照都使用 dev8 和固定种子 5，各 4 个 episode、6 轮，按步对照 Core 与 CUDA 动作、成本、余额和事件路径。

* test_forest_gates_on_shared_gpu_world 在批前算好许可，下一轮生效。只控制 a 能否提交动作，不改变任何收件边。触发条件为至少一次送达。
* test_feedback_dispatch 将 b 的边改为发往 a。b 收到首轮信号后申请，a 收到第二轮信号且有待处理申请时批准。可信主机按 a、b、c 顺序收集决定，在 c 决定后结算 Forest。a 从第三轮起必须有上一轮结算后的下行许可才可发信。另跑禁止批准的 Core 对照，核对第一个 episode 第四轮从发信变为空闲。轨迹额外核对授权、组织事件、父节点与待处理申请。逐步相等但没有授权发信的 episode 不能通过机制核查。
* 两端使用各自独立的同一主机策略与 Forest 实现。组织结算仍在 CPU，信道网络静态，未验证动态重连、任意策略或所有世界。运行 `python -I examples/gpu_compare.py` 只计量无主机回调的批处理，不能据此估算闭环加速。
