# R10 组织、权力、策略与恢复

独立复算请从[统一入口](../README.md)开始。下述 SDK、调度与收尾命令供原研究环境使用，独立包不含 SDK 或历史研究适配器。

[方法、版本、限制与坐标](METHODS.md) · [预锁](LOCK.md) · [估计目标](ANALYSIS.md) · [跨规模](SCALE.md) · [角色边界](ROLES.md) · [强对照](OPT.md) · [正交实验](FACTOR.md)

## 无人收尾

从 Benchmark 根执行，见 research/README.md 的 dev6 环境安装。CPython 3.13.12、NumPy 2.5.5、SciPy 1.18.1、scikit-learn 1.10.0、ziglang 0.13.0，原始 GPU 计算为 CUDA C++17。无需 AI、付费调用或其他仓库源码。正常已有独立收尾进程，无需重复启动。如果进程停止可按以下命令重启，避免并发运行两份。

~~~powershell
$q=".megumi_runs/research/Scripts/python.exe"
& $q -I research/r10/org/close_org.py --raw raw --aux .megumi_runs
~~~

结果根为指定的 raw 目录。等待 20992 片，核验整数、CPU 见证、全部分析与单任务迁移面板。org-final 下有日志、audit.json、SUMMARY.md、七张表和终态标记。success.json 的 status 为 ok 才视为成功；failed.json 记录异常。缺片继续等待。结果由独立调度提供。

## 复算

第一条用收尾后随附的 panel.npz、crossed.npz、roles.npz 重建 SDK 轨迹和全部统计，不重算逐条路径。第二条读取原始分片，核验后重建面板并逐项对照。重新运行会更新指定输出内同名文件，建议另选新目录。

~~~powershell
& $q -I research/r10/org/audit.py .megumi_runs/replay-org
& $q -I research/r10/org/audit.py .megumi_runs/from-shards --raw raw --aux .megumi_runs --wait
~~~

原始根包含 results/flow2/0..4095.json、results/scale/0..12287.json、results/roles2/0..4607.json。试跑 org 和 roles 不参与。CPU 总量 opt.csv、factor.csv 在CPU 卷的 cpu/。新机器上把 --raw 改为 results 的父目录。无现成 CPU 文件时删去 --aux 和后面的路径，程序将重编译并重算。需要本机生成全部缺失片时把 --wait 换作 --fill，要求 nvcc 和本地 GPU，请用新的 --raw 根。单机串行可能耗时很长。不带这两项时缺片直接报错。audit.json 记录表格与面板内容哈希，不计压缩时间戳。

ordinary 是新参数，unseen 是保留联系图。effects 的 vs_base 用各臂减基准，rf_vs 用选择器减列名策略。tails 的 sign 表示最小端或最大端，不保证异号。factorial 的 all 行给格子均值与极值，其他行给高水平减低水平。role_effects 的 public 是三职分离减全能者集中，开关效应是二阶差。role_cases 的 found、reproduced、transferred 分别表示发现反转、新路径保持两侧符号、新参数保持两侧符号。不能把同一世界的开关当作独立样本。
