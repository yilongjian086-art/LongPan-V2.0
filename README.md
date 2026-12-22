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

## V1.7：动态 Elo 融合比分模型（实验已完成，暂不升级生产）

V1.7 将赛前动态 Elo 差加入双方进球强度方程，联合拟合 Elo 系数与球队攻防参数；比分和胜平负始终由同一张比分矩阵生成。严格防泄漏规则和 5,488 场 OOS 对照均已通过自动化工作流。

总体结果（V1.6 → V1.7）：
- W/D/L Log Loss：1.002450 → 0.993046；Brier：0.598122 → 0.591853。
- 精确比分 Log Loss：3.043992 → 3.032700；比分矩阵 Brier：0.938795 → 0.938169。
- 总体赛季区块 Bootstrap 的四项损失差值 95% CI 均支持 V1.7，但分联赛后发现改善主要来自英超。

关键的跨联赛结论：
- 英超 3,040 场：W/D/L 与精确比分四项指标均改善，四项 season-block 95% CI 均高于 0。
- 德甲 2,448 场：W/D/L Log Loss 只有极小改善；W/D/L Brier 和两项比分损失点估计略差，四项区块区间均跨 0。
- 因此 V1.7 没有达到“跨联赛稳定提升”的升级标准。**V1.6 独立 Poisson 继续作为生产基线；V1.7 保留为实验分支，不用于全联赛正式预测。**

代码、测试、报告和结果：
- [V1.7 动态 Elo 融合模型](baseline/multileague_validation_v1/elo_integrated_scoreline_v17.py)
- [V1.7 防泄漏与矩阵一致性测试](baseline/multileague_validation_v1/test_elo_integrated_scoreline_v17.py)
- [V1.7 完整实验报告](baseline/multileague_validation_v1/V1_7_ELO_INTEGRATED_SCORELINE_REPORT.md)
- [V1.7 总体、联赛和赛季比较](baseline/multileague_validation_v1/outputs/multileague_v17_comparison.csv)
- [V1.7 分层赛季区块 Bootstrap](baseline/multileague_validation_v1/outputs/multileague_v17_bootstrap.csv)
- [V1.7 实验计划与生产决策](baseline/multileague_validation_v1/PLAN.md)
- [成功的自动化验证记录](https://github.com/yilongjian086-art/LongPan-V2.0/actions/runs/50427907643)

## V1.7.1：德甲 Elo 稳定性诊断（已完成）

本阶段只用训练数据诊断 V1.7 德甲 Elo 系数随 expanding window 从负转正的现象，没有根据已经使用过的 OOS 测试赛季反复调参，也没有更改 V1.6/V1.7 模型。

主要发现：
- 英超 8/8 个 expanding folds 的 Elo 系数为正，均值 +0.2881、标准差 0.0745。
- 德甲 4/8 个 expanding folds 系数为正、4/8 为负，均值 -0.0487、标准差 0.2188；系数在训练窗口纳入 2021-22 赛季后转正。
- Elo 与基础攻防强度差的平均绝对相关在英超约 0.827、德甲约 0.855，说明两类变量的信息重叠明显。
- 时间留出赛季中，德甲 Elo 与进球差残差的相关均值为 +0.0576（8 个窗口中 7 个为正），因此不能简单解释为德甲 Elo 评级方向错误；目前更像是增量信号较弱、联合拟合条件系数不稳定。该解释仍是待验证假设。
- 不修改 K 因子、Elo 主场优势、休赛期处理、正则化或 beta 约束。

代码与结果：
- [V1.7.1 训练数据诊断程序](baseline/multileague_validation_v1/diagnose_elo_stability_v171.py)
- [V1.7.1 诊断测试](baseline/multileague_validation_v1/test_elo_stability_diagnostics_v171.py)
- [V1.7.1 完整诊断报告](baseline/multileague_validation_v1/V1_7_1_TRAINING_DIAGNOSTICS_REPORT.md)
- [V1.7.1 逐滚动窗口诊断数据](baseline/multileague_validation_v1/outputs/multileague_v171_training_diagnostics.csv)
- [V1.7.1 实验计划](baseline/multileague_validation_v1/PLAN.md)
- [成功的自动化验证记录](https://github.com/yilongjian086-art/LongPan-V2.0/actions/runs/50429003778)

下一步：先审计 Elo 跨赛季评级延续和升班球队初始评级机制，只做训练数据诊断，不立即调参。当前生产决策不变：V1.6 独立 Poisson 继续作为生产基线。

## V1.7.2：Elo 跨赛季评级与球队进入机制审计（已完成）

本阶段只审计现有 Elo 评级在赛季边界的处理方式，没有改变 Elo 参数或生产模型。

主要发现：
- 休赛期评级不做回归，直接延续上赛季最后评级；样本中的赛季间隔约 48–104 天。
- 首次进入该联赛历史数据集的球队从 1500 中性评级开始；这不等同于真实升班球队实力，因为当前数据没有次级联赛评级。
- 缺席后回归球队会沿用旧评级。例：Sheffield United 在 2020-21 后缺席，2023-24 回归仍带着 1415.37；Leicester City 和 Southampton 在 2024-25 回归时仍沿用 2022-23 的评级。
- 季前参赛球队均值从 2016-17 到 2024-25 上升：英超 1514.86 → 1573.30，德甲 1509.49 → 1557.14。参赛球队每季更替，因此不能直接将该现象认定为 Elo 通胀。

代码与结果：
- [V1.7.2 赛季边界审计程序](baseline/multileague_validation_v1/audit_elo_season_boundaries_v172.py)
- [V1.7.2 审计测试](baseline/multileague_validation_v1/test_elo_season_boundaries_v172.py)
- [V1.7.2 完整审计报告](baseline/multileague_validation_v1/V1_7_2_ELO_SEASON_BOUNDARY_AUDIT_REPORT.md)
- [V1.7.2 逐队季前评级账本](baseline/multileague_validation_v1/outputs/multileague_v172_season_boundary_audit.csv)
- [V1.7.2 联赛/赛季汇总](baseline/multileague_validation_v1/outputs/multileague_v172_season_boundary_summary.csv)
- [V1.7.2 实验计划](baseline/multileague_validation_v1/PLAN.md)
- [成功的自动化验证记录](https://github.com/yilongjian086-art/LongPan-V2.0/actions/runs/50429429050)

下一步建议 V1.7.3 预注册少量赛季转换方案：当前评级延续、固定幅度休赛期回归、缺席多季回归球队评级衰减。方案只能通过训练期内部时间滚动验证选择；2025-26 若作为最终时间外测试集，必须保持锁定，不参与调参。

当前生产决策不变：V1.6 独立 Poisson 继续作为生产基线。

## V1.7.3：Elo 赛季转换机制预注册实验（进行中）

固定比较三种 Elo 赛季边界规则：
- A：赛季间原样延续评级。
- B：新赛季开始时，所有已知球队向 1500 收缩 10%。
- C：基础收缩 10%，上赛季缺席该联赛的球队额外收缩 10%（合并衰减 19%）。

使用 2015-16 至 2024-25 历史开发数据进行 expanding-window 内部滚动比较。必须注意：这些赛季曾参与 V1.7 既有回测，因此本阶段不是独立最终样本外证据。2025-26 完全排除在实验脚本之外，留作后续锁定时间外检验。V1.6 生产基线不变。

- [V1.7.3 实验程序](baseline/multileague_validation_v1/elo_season_transition_v173.py)
- [V1.7.3 实验测试](baseline/multileague_validation_v1/test_elo_season_transition_v173.py)
- [V1.7.3 实验协议](baseline/multileague_validation_v1/PLAN.md)

## V1.7.3 / V1.7.4: Elo season-transition research

V1.7.3 compared carry-forward, 10% offseason regression toward Elo 1500, and additional absence-based regression on 4,802 inner rolling-validation matches through 2024-25. The 10% regression policy is the only candidate frozen for the locked 2025-26 test; the extra absence shrinkage policy is excluded. V1.6 independent Poisson remains the production baseline.

- [V1.7.3 season-transition report](baseline/multileague_validation_v1/V1_7_3_SEASON_TRANSITION_REPORT.md)
- [V1.7.3.1 direct B/C diagnostic](baseline/multileague_validation_v1/policy_pairwise_diagnostics_v1731.py)
- [V1.7.4 frozen 2025-26 test protocol](baseline/multileague_validation_v1/V1_7_4_LOCKED_2025_26_TEST_PROTOCOL.md)
- [V1.7.4 source manifest and strict audit](baseline/multileague_validation_v1/V1_7_4_SOURCE_MANIFEST.md)
- [V1.7.4 locked holdout runner](baseline/multileague_validation_v1/locked_holdout_v174.py)

## V1.7.5: 2026-27 prospective-to-date validation

The frozen partial-season test covers 268 matches through 2026-12-18 (150 EPL, 118 Bundesliga), with training through 2025-26. Policy B (10% season regression) improved all four proper probability-loss point estimates versus A and V1.6 in both leagues; date-block intervals support the EPL gains, while Bundesliga intervals remain inconclusive. V1.6 remains the production baseline.

- [V1.7.5 prospective report](baseline/multileague_validation_v1/V1_7_5_2026_27_PROSPECTIVE_REPORT.md)
- [V1.7.5 frozen protocol](baseline/multileague_validation_v1/V1_7_5_2026_27_PROSPECTIVE_PROTOCOL.md)
- [V1.7.5.1 cutoff addendum](baseline/multileague_validation_v1/V1_7_5_1_DATA_CUTOFF_ADDENDUM.md)
- [V1.7.5.1 source manifest](baseline/multileague_validation_v1/V1_7_5_1_DATA_SOURCE_MANIFEST.md)
- [V1.7.5 runner](baseline/multileague_validation_v1/prospective_validation_v175.py)

## V1.7.6: training-only Elo coefficient stability

A/B expanding-window diagnostics use only 2015-16 through 2025-26 training data (7,546 matches), with 9 expanding windows per league and policy. No 2026-27 test results are loaded and no parameters are searched.

- Bundesliga beta standard deviation: A 0.201631, B 0.206823; both policies have one sign switch (6 positive and 3 negative windows).
- EPL beta standard deviation: A 0.106186, B 0.120467; both policies have 9/9 positive windows and no sign switch.
- Elo and fitted attack/defence intensity-gap correlations remain high (mean Pearson about 0.845 Bundesliga and 0.796 EPL).
- Decision: 10% season regression did not improve beta stability. Policy B remains an experimental candidate only because of the separate V1.7.5 prospective forecast results; V1.6 remains production.

- [V1.7.6 report](baseline/multileague_validation_v1/V1_7_6_TRAINING_ONLY_BETA_STABILITY_REPORT.md)
- [V1.7.6 protocol](baseline/multileague_validation_v1/V1_7_6_TRAINING_ONLY_BETA_STABILITY_PROTOCOL.md)
- [V1.7.6 diagnostic runner](baseline/multileague_validation_v1/diagnose_policy_beta_stability_v176.py)
- [V1.7.6 expanding-window results](baseline/multileague_validation_v1/outputs/multileague_v176_training_beta_folds.csv)

## V1.7.7: 2026-27 locked prospective monitoring

The append-only monitoring ledger is seeded from the immutable V1.7.5 snapshot: 268 fixtures and 804 predictions across Policy A, Policy B, and V1.6. New rows must be later than the prior cutoff; identical repeats are idempotent and conflicts or backdated fixtures are rejected. The initial ledger does not download live sources or create post-match predictions; new pre-match snapshots must be generated separately using the frozen models.

- [V1.7.7 monitoring protocol](baseline/multileague_validation_v1/V1_7_7_PROSPECTIVE_MONITORING_PROTOCOL.md)
- [V1.7.7 append-only ledger runner](baseline/multileague_validation_v1/prospective_monitoring_v177.py)
- [V1.7.7 ledger tests](baseline/multileague_validation_v1/test_prospective_monitoring_v177.py)
- [V1.7.7 seed report and CI result](baseline/multileague_validation_v1/V1_7_7_MONITORING_SEED_REPORT.md) · [GitHub Actions run](https://github.com/yilongjian086-art/LongPan-V2.0/actions/runs/50436772828)

## V1.8：2026-27 前瞻数据自动刷新与预测快照（进行中）

在 V1.7.7 只追加监测账本的基础上，新增外部数据自动获取与冻结模型赛前预测快照生成能力。

- 自动从 OpenFootball 拉取最新 `2026-27/en.1.json` 与 `de.1.json`。
- 仅处理上一次监测 cutoff 之后新完成的比赛。
- 使用严格截止至 2025-26 的训练数据拟合 Policy A、Policy B 与 V1.6，生成完整比分矩阵与胜平负概率三联行。
- 输出可直接喂给 `prospective_monitoring_v177.py` 的标准 CSV。
- 配套 GitHub Actions workflow 支持手动触发、dry-run 与可选自动追加账本。

生产决策不变：V1.6 独立 Poisson 继续作为生产基线；Policy B 仍为实验候选。

- [V1.8 刷新脚本](baseline/multileague_validation_v1/prospective_refresh_v18.py)
- [V1.8 GitHub Actions](.github/workflows/v18-prospective-refresh.yml)
- [V1.8 单元测试](baseline/multileague_validation_v1/test_prospective_refresh_v18.py)
