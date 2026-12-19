# LongPan V2.0｜龙盘足球分析模型

龙盘 V2.0 是一个以真实比赛数据为基础、独立清洗与建模的足球概率分析项目。当前阶段优先保证数据质量、时间序列验证和概率计算一致性，不使用外部分析师的单场预测结论。

## 当前开发阶段

### V1.0 基础概率链路
已跑通历史赛果 → 联合攻防强度 → 预期进球 λ → Poisson 比分矩阵 → 胜平负概率。
- 西甲 2015-16 至 2020-21，共 2,280 场历史比赛。
- 首轮固定时间切分完成：训练 1,520 场、验证 380 场、测试 380 场。
- 比分矩阵与胜平负通过数值一致性复核。

### V1.1 滚动回测与概率校准
- 扩展窗口滚动回测：2017-18 至 2020-21，合计 1,520 场样本外预测。
- 完成整张比分矩阵的温度校准实验，胜平负继续从校准矩阵推导。
- 当前样本中，校准没有改善整体 Log Loss 与 Brier，因此生产基线保留未校准 Poisson 概率。
- 4 项基础单元测试和 3 项滚动校准测试纳入自动化测试。

### V1.2 Dixon-Coles 对照
- 在相同四折时间滚动回测上完成 Dixon-Coles 联合参数拟合。
- 对照 1,520 场样本外预测，Log Loss/Brier 仅有极小改善，Bootstrap 区间跨 0。
- 暂不替换独立 Poisson 生产基线；10 项自动化测试全部通过。

代码与报告：
- [V1.0 / V1.1 代码与说明](baseline/laliga_pipeline_v1/)
- [首轮六赛季回测报告](baseline/laliga_pipeline_v1/REPORT.md)
- [滚动回测与概率校准报告](baseline/laliga_pipeline_v1/ROLLING_BACKTEST_REPORT.md)
- [Dixon-Coles 对照实验报告](baseline/laliga_pipeline_v1/DIXON_COLES_REPORT.md)

## 当前原则

1. 稳定性优先，严格模式处理数据。
2. 预测目标先限定为 90 分钟胜平负与比分概率。
3. 赔率与基本面模型分开，先形成纯基本面概率，再独立评估市场信息。
4. 禁止未来信息泄漏，采用按时间顺序的训练、验证和测试。
5. 每场比赛的胜平负概率必须由同一张比分矩阵求和得到。
6. 基础模型通过多联赛、多赛季验证前，不贸然加入阵容、伤停和战术变量。

## V1.3 / V1.4：跨联赛验证与基准对照（已完成）

- 英超、德甲 2015-16 至 2020-21 共 12 个赛季通过严格审计：4,116 场比赛，FT 比分完整，审计问题为 0。
- 扩展窗口滚动样本外回测：英超 1,520 场、德甲 1,224 场，合计 2,744 场。
- 每折建立只使用训练期胜平负频率的 Laplace 平滑基准，未使用评估赛季赛果。
- LongPan Poisson 相比该简单基准，在两个联赛的总体 Log Loss 与 Brier 均有统计上明确的改善（配对 Bootstrap 95% CI 均低于 0）。
- 个别赛季的区间跨 0，模型仍需在更多联赛和更新赛季验证；本结果不代表优于博彩市场赔率，也不代表可盈利。

关键结果：总体 Poisson Log Loss 0.9972（基准 1.0705），Brier 0.5945（基准 0.6480），胜平负准确率 51.20%（基准 43.70%）。

- [跨联赛计划与阶段进度](baseline/multileague_validation_v1/PLAN.md)
- [V1.4 基准对照报告](baseline/multileague_validation_v1/V1_4_BENCHMARK_REPORT.md)
- [通用多联赛清洗与滚动回测程序](baseline/multileague_validation_v1/run_multileague.py)
- [基准对照与配对 Bootstrap 程序](baseline/multileague_validation_v1/benchmark_comparison.py)
- [严格审计与基准比较自动化工作流](.github/workflows/multileague-validation.yml)
- [逐场样本外预测与基准概率](baseline/multileague_validation_v1/outputs/multileague_rolling_predictions.csv)
- [联赛及赛季基准对照结果](baseline/multileague_validation_v1/outputs/multileague_benchmark_comparison.csv)

当前继续保留独立 Poisson 为生产基线。下一阶段先扩大跨联赛和跨时间验证，并检查概率校准；暂不加入赔率、盘口、阵容、伤停和战术变量。

## V1.5：Elo 基准与概率校准（已完成）

在 V1.4 频率基准之上，新增动态 Elo 三分类基准，并对 Poisson 概率执行严格 walk-forward 温度校准：
- Elo 初始评级 1500、主场优势 65、K 因子 20；参数固定，不使用评估赛季调参。
- Davidson 平局参数按滚动折仅使用训练期比赛拟合。
- 评级按日期更新；同日比赛先预测、后统一更新，避免源数据缺少开球时间时产生同日泄漏。
- 温度校准每个联赛独立进行，只使用更早的 OOS 赛季；首个 OOS 赛季保持温度 1.0。
- 同场比较 Poisson、Elo、训练期频率基准和校准 Poisson，并输出可靠性分箱与配对 Bootstrap 区间。
- V1.5 自动化验证成功：新增 6 项测试通过，原有审计与测试通过，2,744 场 OOS 比较和全部 CSV/报告均归档 GitHub。
- 总体 Poisson Log Loss / Brier：0.997248 / 0.594472；Elo：0.990123 / 0.589305。
- Poisson-Elo Log Loss 差值 +0.007125，95% CI [-0.000165, 0.014474]，区间跨 0；Brier 差值 +0.005167，95% CI [0.000209, 0.010091]，整体 Brier 有利于 Elo。
- 分联赛证据不一致：英超两项差异区间均跨 0；德甲 Brier 有利于 Elo。暂不宣布 Elo 全面优于 Poisson。
- Walk-forward 温度校准整体略差于原始 Poisson，差异区间跨 0；继续保留原始 Poisson 概率。
- Elo 目前只输出 W/D/L 概率，没有比分矩阵；生产比分预测仍由 Poisson 负责。当前生产基线不变。

新增程序与实验说明：
- [V1.5 Elo / 校准程序](baseline/multileague_validation_v1/elo_calibration.py)
- [V1.5 Elo / 校准测试](baseline/multileague_validation_v1/test_elo_calibration.py)
- [V1.5 实验协议与验收结果](baseline/multileague_validation_v1/PLAN.md)
- [V1.5 完整报告](baseline/multileague_validation_v1/V1_5_ELO_CALIBRATION_REPORT.md)
- [V1.5 逐场预测](baseline/multileague_validation_v1/outputs/multileague_v15_predictions.csv)
- [V1.5 模型比较与 Bootstrap 区间](baseline/multileague_validation_v1/outputs/multileague_v15_comparison.csv)
- [V1.5 概率可靠性分箱](baseline/multileague_validation_v1/outputs/multileague_v15_reliability.csv)
- [V1.5 自动化验证工作流](https://github.com/yilongjian086-art/LongPan-V2.0/actions/runs/50424706183)



## GitHub 文件归档规则

**本仓库是龙盘项目的唯一主档案库。** 代码、原始数据、清洗数据、预测结果、回测 CSV、配置、测试和报告统一在 GitHub 保存，不再以聊天附件或本地 ZIP 作为唯一交付。

目录约定：

```text
LongPan-V2.0/
├── .github/workflows/          # 自动测试、数据流水线和回测工作流
├── baseline/
│   └── laliga_pipeline_v1/
│       ├── data/               # 原始赛季 JSON 数据
│       ├── outputs/            # 清洗数据、预测 CSV、评分结果
│       ├── *.py                # 模型、回测、校准、对照和测试代码
│       ├── *.json              # 模型配置
│       └── *_REPORT.md         # 各阶段实验报告
└── README.md                   # 项目总说明和阶段状态
```

每次 GitHub Actions 完成数据下载与回测后，会自动把原始 JSON 和生成的 CSV 提交回仓库；Actions Artifact 只作为额外备份，不作为唯一存档。原始数据、模型输出和代码分别管理，避免文件混杂。


## V1.6：扩展至 2024-25 与赛季区块 Bootstrap（已完成）

本阶段把英超、德甲的历史范围从 2015-16 至 2020-21 延伸到 2024-25，并在同一批样本外比赛上加入按完整赛季分组的配对 Bootstrap。

- 十赛季严格审计：英超 3,800 场、德甲 3,060 场，总计 6,860 场；20 个 league-season 全部通过，审计问题 0。
- 扩展窗口 OOS 共 5,488 场（英超 3,040、德甲 2,448）。
- 按完整 league-season 区块进行 20,000 次配对 Bootstrap；每联赛 8 个 OOS 赛季区块，整体 16 个分层区块。
- 总体 Poisson Log Loss / Brier：1.002450 / 0.598122；Elo：0.986467 / 0.587222；频率基准：1.068768 / 0.646737。
- 赛季区块 Bootstrap 显示 Elo 的 W/D/L Log Loss 与 Brier 在总体、英超、德甲均优于 Poisson，三个范围的 95% 区间均不跨 0。
- Poisson 仍明显优于训练期频率基准；walk-forward 温度校准没有显示可靠改善。
- Elo 只输出 W/D/L，不提供比分矩阵；不能直接替换 Poisson W/D/L，否则会违反“胜平负必须从同一张比分矩阵汇总”的约束。生产比分模型继续保留 Poisson。
- 所有 V1.6 测试、严格审计、5,488 场回测、比较、区块 Bootstrap、GitHub 输出归档及 Artifact 备份均通过。V1.3–V1.5 历史输出未被覆盖。

主要结果与代码：
- [V1.6 完整实验报告](baseline/multileague_validation_v1/V1_6_ELO_CALIBRATION_REPORT.md)
- [V1.6 实验协议与验收记录](baseline/multileague_validation_v1/PLAN.md)
- [V1.6 逐场预测数据](baseline/multileague_validation_v1/outputs/multileague_v16_predictions.csv)
- [V1.6 模型比较](baseline/multileague_validation_v1/outputs/multileague_v16_comparison.csv)
- [V1.6 赛季区块 Bootstrap 区间](baseline/multileague_validation_v1/outputs/multileague_v16_season_block_bootstrap.csv)
- [V1.6 严格数据审计](baseline/multileague_validation_v1/outputs/multileague_v16_data_audit.csv)
- [V1.6 原始赛季数据](baseline/multileague_validation_v1/data/)
- [成功的自动化验证记录](https://github.com/yilongjian086-art/LongPan-V2.0/actions/runs/50426153020)

下一阶段建议：研究将动态 Elo 强度作为输入融入进球强度模型，构建保持比分矩阵与 W/D/L 一致性的混合模型；新增 2025-26 完整赛季可考虑作为锁定的时间外检验集，不用于开发调参。


## V1.7：动态 Elo 融合比分模型（实验开发中）

V1.6 的 Elo W/D/L 基准表现优于 Poisson，但不能直接替换生产 W/D/L，因为项目要求胜平负必须由比分矩阵推导。V1.7 因此将赛前动态 Elo 差加入双方进球强度的对数线性方程，联合拟合 Elo 系数与球队攻防参数，再由新比分矩阵统一生成比分和胜平负。

- Elo 特征只使用比赛日期之前的结果；同日比赛先统一生成特征，之后统一更新评级。
- 每个滚动折的 Elo 系数只用训练赛季拟合；评估赛季不参与拟合或调参。
- 在与 V1.6 完全相同的 OOS fixture 上比较胜平负 Log Loss/Brier、精确比分 Log Loss、比分矩阵 Brier 和最高概率比分命中率。
- 使用完整 league-season 区块进行 20,000 次配对 Bootstrap。
- 新代码、测试、报告和输出均使用 V1.7 独立文件名；V1.6 生产基线和历史结果保持不变。
- 当前 V1.7 仍为实验分支，必须等待自动化测试和完整回测通过，并审阅两个联赛的结果后，才讨论是否升级生产模型。

代码与实验协议：
- [V1.7 动态 Elo 融合比分模型](baseline/multileague_validation_v1/elo_integrated_scoreline_v17.py)
- [V1.7 防泄漏与矩阵一致性测试](baseline/multileague_validation_v1/test_elo_integrated_scoreline_v17.py)
- [V1.7 实验协议](baseline/multileague_validation_v1/PLAN.md)
