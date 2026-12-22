# 龙盘 V2.0｜跨联赛验证计划（V1.3）

## 目标

验证 V1.2 的基础进球模型是否只适用于西甲，还是能在不同联赛结构下保持可重复的样本外表现。此阶段只验证基础模型，不加入赔率、阵容、伤停或战术变量。

## 数据源与首轮覆盖审计

统一使用 OpenFootball 的 `football.json` 赛果数据。已对以下原始 JSON 地址逐季读取并检查比赛记录数与全场（FT）比分完整数：

| 联赛 | 数据代码 | 赛季 | 每季记录数 | 每季 FT 完整数 | 六季总场次 |
|---|---|---|---:|---:|---:|
| 英格兰 Premier League | `en.1` | 2015-16 至 2020-21 | 380 | 380 | 2,280 |
| 德国 Bundesliga | `de.1` | 2015-16 至 2020-21 | 306 | 306 | 1,836 |

上述两个联赛的六个赛季均通过初步完整性审计：记录数与 FT 完整数一致。该审计只证明数据文件当前的赛果字段完整，不代表已完成球队名称、日期、重复比赛和赛程层面的全部质量检查。

数据来源：
- https://github.com/openfootball/football.json
- Premier League 示例：https://raw.githubusercontent.com/openfootball/football.json/master/2015-16/en.1.json
- Bundesliga 示例：https://raw.githubusercontent.com/openfootball/football.json/master/2015-16/de.1.json

## 固定实验设计

### 1. 每个联赛独立训练

- 英超和德甲分别拟合各自的联赛进球基线、主场优势、球队进攻与防守强度。
- 不把不同联赛的球队强度混合训练。
- 不使用外部机构或分析师的单场预测结论。
- 先冻结模型结构和超参数，不因某一联赛的测试结果临时调参。

### 2. 固定时间切分

| 阶段 | 训练数据 | 评估数据 | 英超评估场次 | 德甲评估场次 |
|---|---|---|---:|---:|
| 验证 | 2015-16 至 2018-19 | 2019-20 | 380 | 306 |
| 测试 | 2015-16 至 2019-20 | 2020-21 | 380 | 306 |
| 扩展窗口滚动回测 | 每次只用评估赛季之前的数据 | 2017-18 至 2020-21 | 1,520 | 1,224 |

滚动回测每个赛季都必须重新拟合；评估赛季的数据不得进入该折训练或校准。

### 3. 数据严格模式

在建模前必须完成并输出审计报告：

1. 每季比赛数量与联赛赛制预期相符；不满足时停止该联赛流水线，不静默跳过。
2. 全场比分必须存在、为非负整数；比分缺失或异常必须列明。
3. 日期必须可解析，且按日期排序。
4. 检查重复比赛、同队对阵自身、同一赛季球队集合及球队名称变体。
5. 球队名称标准化必须使用可审查的显式映射表；不能仅凭模糊相似度自动合并球队。
6. 升降级球队若在训练窗口中没有历史记录，按模型既定规则使用中性球队效应，并单独统计这类比赛，不得偷看未来赛果补齐球队实力。

### 4. 模型对照

在完全相同的训练/评估比赛上比较：

- 独立 Poisson：当前生产基线。
- Dixon-Coles：实验对照分支。

胜平负概率必须始终从各自同一张比分概率矩阵求和得到。比较指标至少包括 Log Loss、Brier、准确率、实际比分概率，以及按联赛和赛季拆分的结果。对模型差异做配对 Bootstrap，报告 95% 区间；不能仅凭极小的平均指标差异宣布模型胜出。

### 5. 进入下一阶段的门槛

- 两个联赛都通过严格数据质量检查，问题和排除项可追溯。
- 时间切分与滚动回测均无未来信息泄漏。
- 每个模型的比分矩阵、胜平负概率和为 1，且胜平负与矩阵求和一致。
- 报告必须同时展示各联赛、各赛季和总体结果，不能只展示总体平均值。
- 若模型优势只出现在一个联赛，结论应限定为该联赛有效；不得宣称具备跨联赛泛化能力。
- 若 Dixon-Coles 的改善区间跨 0，继续保留独立 Poisson 为生产基线。

## 当前进度

### V1.3 严格审计与滚动回测

- [x] 验证 OpenFootball 英超、德甲六赛季文件可读取。
- [x] 完成逐季比赛记录数、FT 比分、日期、球队名称、球队数量及重复 fixture 严格审计。
- [x] 将 12 份原始 JSON 归档进 GitHub。
- [x] 建立通用多联赛数据清洗与回测入口。
- [x] 加入显式球队名称映射和自动化测试。
- [x] 完成英超、德甲各四折 expanding-window 样本外回测。
- [x] 验证 2,744 场预测的比分矩阵与 W/D/L 概率均归一化。

### V1.4 基准对照与稳定性验证（本轮）

- [x] 为每个滚动折建立仅使用训练期赛果的联赛 W/D/L 频率基准，使用 Laplace +1 平滑。
- [x] 在相同 OOS 比赛上逐场比较 Poisson 与频率基准。
- [x] 增加按联赛、按赛季和总体的 Log Loss、Brier、准确率比较。
- [x] 增加配对 Bootstrap 95% 区间（20,000 次重采样）。
- [x] 运行自动化工作流：两套单元测试、严格审计、滚动回测、基准比较均通过。
- [x] 依据配对 Bootstrap 区间判断增量价值：英超和德甲联赛级 Log Loss、Brier 区间均低于 0；部分单赛季区间跨 0，详见报告。
- [x] 生成 V1.4 基准对照报告并归档逐场概率与对照 CSV。

## 本阶段边界

本阶段不加入赔率、盘口、阵容、伤停、球员犯规率、脚下技术或教练战术变量。只有基础模型在不同联赛中完成可复现验证后，才进入这些信息层。

## V1.5 Elo 基准与概率校准（已完成）

### 实验目标

在 V1.4 简单联赛频率基准之外，加入一个独立的动态球队强度基准 Elo，并检查 Poisson 概率是否需要时间安全的校准。此阶段继续使用原有英超、德甲数据和相同 expanding-window OOS 比赛。

### Elo 固定协议

- 每队初始 Elo = 1500；训练窗口中未出现的升班马保持中性评级。
- 主场优势固定为 65 Elo 分，K 因子固定为 20，不在评估赛季调参。
- 使用 Davidson 三分类形式，将主胜、平局、客胜概率直接建模；平局参数仅在每个滚动折的训练比赛中拟合。
- Elo 评级按日期推进；同一日期的比赛先全部生成赛前概率，再统一更新赛果。源数据没有可靠开球时间，因此禁止同日比赛之间互相泄漏。
- 每场 OOS 预测均在当前比赛赛果更新评级之前生成；当前赛果只影响之后日期的比赛。

### 概率校准协议

- 使用温度缩放检查 Poisson 的 W/D/L 概率。
- 每个联赛单独按赛季滚动；某评估赛季的温度参数只能用该联赛更早 OOS 赛季的预测和结果拟合。
- 每个联赛首个 OOS 赛季没有历史 OOS 校准样本，保持温度 1.0，不使用当前评估赛季拟合。
- 输出原始概率、校准概率、温度参数、校准历史样本量和 one-vs-rest 可靠性分箱。

### 主要比较

- 同一批 OOS 比赛比较 Poisson、Elo、训练期 W/D/L 频率基准和 walk-forward calibrated Poisson。
- 输出总体、联赛、联赛/赛季 Log Loss、Brier、准确率，以及 Poisson 相对其他方法的配对 Bootstrap 95% 区间。
- 校准模型只有在 OOS Log Loss、Brier 和可靠性分箱共同支持时才考虑采纳；不以准确率单项或单一 ECE 指标决定。

### 交付文件

- `elo_calibration.py`：Elo、walk-forward 温度校准、模型比较和可靠性表。
- `test_elo_calibration.py`：Elo概率、评级更新、训练拟合、滚动预测和校准防泄漏测试。
- `outputs/multileague_v15_predictions.csv`
- `outputs/multileague_v15_comparison.csv`
- `outputs/multileague_v15_reliability.csv`
- `V1_5_ELO_CALIBRATION_REPORT.md`

### V1.5 验收结果

- [x] Elo 动态评级按日期推进；同日比赛先预测再更新，避免同日结果泄漏。
- [x] Davidson 平局参数仅由每个滚动折的训练比赛拟合。
- [x] 温度校准只使用本联赛更早的 OOS 赛季，首个 OOS 赛季保持 identity。
- [x] 6 项新增 Elo/校准单元测试通过；原有严格审计、基准测试也通过。
- [x] 完成 2,744 场 Poisson、Elo、频率基准与校准 Poisson 同场比较。
- [x] 输出总体、联赛、赛季配对 Bootstrap 区间及 one-vs-rest 可靠性分箱。
- [x] 生成 V1.5 报告、预测 CSV、比较 CSV、可靠性 CSV，并归档 GitHub。
- [x] GitHub Actions run [50424706183](https://github.com/yilongjian086-art/LongPan-V2.0/actions/runs/50424706183) 全部成功。

主要发现：
- 总体 Poisson：Log Loss 0.997248、Brier 0.594472；Elo：0.990123、0.589305。
- Poisson-Elo 的 Log Loss 差值 +0.007125，95% CI [-0.000165, 0.014474]，区间跨 0。
- Poisson-Elo 的 Brier 差值 +0.005167，95% CI [0.000209, 0.010091]，整体 Brier 支持 Elo。
- 分联赛结果并不一致；英超两项差异区间均跨 0，德甲 Brier 有利于 Elo，但不能据此宣布普遍替换。
- Walk-forward 温度校准未改善整体 Log Loss/Brier，生产 Poisson 仍使用原始概率。
- Elo 当前只提供胜平负概率，不提供比分矩阵；生产比分模型继续保留 Poisson。

## V1.6 扩展赛季与赛季区块 Bootstrap（已完成）

### 目标

在不改变 Poisson 生产模型结构、超参数和既有时间顺序规则的前提下，把英超与德甲数据从 2015-16 至 2020-21 扩展到 2024-25；并用完整赛季作为重采样单位，补充 V1.4/V1.5 逐场 Bootstrap 的相关性局限。

### 新增原始数据

- OpenFootball `football.json` 新增 2021-22、2022-23、2023-24、2024-25 四个赛季。
- 英超每季 380 场、20 队；德甲每季 306 场、18 队。
- 新增原始文件 8 份，逐份初步检查比赛数、完整 FT 比分数和球队数。
- 十赛季原始数据规模：英超 3,800 场、德甲 3,060 场，总计 6,860 场。
- 严格管线仍需最终检查日期、比分、重复 fixture、队名标准化和球队数；初步文件检查不代替正式审计。

### 固定回测设计

- 赛季列表：2015-16 至 2024-25。
- Expanding-window OOS：2017-18 至 2024-25，每个联赛 8 个 OOS 赛季。
- 英超 OOS 3,040 场；德甲 OOS 2,448 场；合计 5,488 场。
- 不更改 Poisson 正则化参数 `alpha=0.08`、Elo 固定设置和校准协议；不得根据新增测试赛季调参。
- V1.6 输出使用独立文件名，保留 V1.3–V1.5 原始结果和报告，避免历史实验被覆盖。

### 赛季区块 Bootstrap

- 主要推断单位为完整的 `league-season` 区块，而不是单场比赛。
- 每个联赛内部独立、有放回地抽取 8 个 OOS 赛季；同一被抽中赛季内的所有比赛及其模型配对损失一起保留。
- 总体结果对两个联赛分别分层抽样，再按抽样得到的比赛总数合并计算。
- 20,000 次重复，输出 Poisson 相对 Elo、频率基准、校准 Poisson 的 Log Loss 和 Brier 差值及 95% 区间。
- 负的 Poisson−对照模型差值表示 Poisson 更好；正值表示对照模型更好。
- 只有 8 个赛季区块/联赛，区块 Bootstrap 比逐场独立抽样更能保留赛季内相关性，但簇数量仍有限；必须同时展示点估计、区间和样本数，不把区间当成绝对结论。

### V1.6 交付文件

- `run_multileague_v16.py`：扩展赛季严格审计与滚动预测。
- `benchmark_comparison_v16.py`：扩展赛季频率基准对照。
- `elo_calibration_v16.py`：扩展赛季 Elo 与 walk-forward 校准比较。
- `season_block_bootstrap.py`：按完整联赛赛季区块进行配对 Bootstrap。
- `test_season_block_bootstrap.py`：区块抽样单位、配对损失和边界条件测试。
- `outputs/multileague_v16_*.csv`
- `V1_6_ELO_CALIBRATION_REPORT.md`

### 当前进度

- [x] 归档 8 份新增原始赛季 JSON。
- [x] 初步检查 8 个文件的比赛数、FT 完整数和球队数。
- [x] 扩展配置至 2015-16 至 2024-25，并补充显式球队别名。
- [x] 新增版本化 V1.6 runner，避免覆盖 V1.3–V1.5 结果。
- [x] 新增赛季区块 Bootstrap 程序和单元测试。
- [x] GitHub Actions 完成十赛季严格审计与 5,488 场 OOS 回测。
- [x] 确认所有概率归一化、模型比较和区块 Bootstrap 测试通过。
- [x] 审阅逐联赛和总体区块置信区间，生产比分模型继续保留 Poisson。

### V1.6 验收结果

- [x] 20 个 league-season 原始文件全部通过严格审计：英超 3,800 场、德甲 3,060 场，总计 6,860 场；每季记录数、FT 完整数和球队数符合预期，审计问题 0。
- [x] Expanding-window OOS 共 5,488 场：英超 3,040 场，德甲 2,448 场；所有预测比分矩阵与 W/D/L 概率均保持归一化。
- [x] 原有 V1.3–V1.5 输出保留；V1.6 使用独立的 `multileague_v16_*.csv` 文件。
- [x] 新增赛季区块 Bootstrap：每联赛 8 个 OOS season clusters，整体 16 个分层 clusters，20,000 次配对重采样。
- [x] 全部自动化步骤成功：原多联赛测试、频率基准测试、Elo/校准测试、4 项区块 Bootstrap 测试、十赛季审计、回测、模型比较、区块 Bootstrap、GitHub 归档和 Artifact 备份。
- [x] GitHub Actions run [50426153020](https://github.com/yilongjian086-art/LongPan-V2.0/actions/runs/50426153020) 成功。

总体 OOS 指标（5,488 场）：
| 模型 | Log Loss | Brier | 准确率 |
|---|---:|---:|---:|
| Poisson | 1.002450 | 0.598122 | 50.38% |
| Elo | 0.986467 | 0.587222 | 52.82% |
| 训练期频率基准 | 1.068768 | 0.646737 | 44.02% |
| Walk-forward 校准 Poisson | 1.003452 | 0.598678 | 50.38% |

主要 season-block Bootstrap 结果（Poisson − 对照模型）：
- 总体 Poisson−Elo：Log Loss +0.015983，95% CI [+0.004742, +0.029178]；Brier +0.010900，95% CI [+0.003497, +0.019892]。
- 英超 Poisson−Elo：Log Loss +0.020621，95% CI [+0.001822, +0.043694]；Brier +0.014106，95% CI [+0.001383, +0.029834]。
- 德甲 Poisson−Elo：Log Loss +0.010224，95% CI [+0.002414, +0.018212]；Brier +0.006918，95% CI [+0.001722, +0.012430]。
- 正值表示 Elo 损失更低；总体及两个联赛的区块区间均支持 Elo 的 W/D/L 概率优于当前 Poisson 汇总概率。
- Poisson 相比训练期频率基准的 Log Loss/Brier 区块区间均明显低于 0；简单基准不足以替代模型。
- 校准 Poisson 与原始 Poisson 的区块区间跨 0，没有证据支持启用温度校准。

生产边界：
- Elo 当前只产生胜平负概率，没有比分矩阵；不能把 Elo 的 W/D/L 直接替换进 Poisson 比分矩阵，否则会破坏“胜平负必须由同一张比分矩阵汇总”的项目约束。
- 当前继续使用 Poisson 生成比分矩阵与其派生 W/D/L；Elo 保留为强 W/D/L 对照基准。
- 下一阶段应研究将动态 Elo 信息融入进球强度/比分矩阵的混合模型，所有 W/D/L 仍从混合模型自己的比分矩阵汇总，并采用冻结的时间外测试。

## V1.7 动态 Elo 融合比分模型（实验开发中）

### 研究问题

V1.6 显示动态 Elo 的胜平负概率在两个联赛均优于当前 Poisson 派生胜平负，但 Elo 没有比分矩阵。本阶段检验：把赛前 Elo 实力差作为输入，能否改善 Poisson 的进球强度，同时仍由同一张比分矩阵生成比分概率和胜平负概率。

### 固定模型形式

- 赛前 Elo 差：z = (Elo_home - Elo_away) / 400。Elo 的固定主场优势 65 只用于 Elo 评级更新；进球模型的主场优势由训练数据单独拟合，避免重复计入。
- 主队进球强度：log(lambda_home) = mu + home_adv + attack_home - defence_away + beta * z。
- 客队进球强度：log(lambda_away) = mu + attack_away - defence_home - beta * z。
- mu、主场优势、球队攻防效应和 Elo 系数 beta 在每个滚动训练折中联合拟合；训练目标为双边独立 Poisson 进球似然，沿用 alpha=0.08 正则化。
- Elo 仍使用固定初始评级 1500、主场优势 65、K 因子 20；不根据评估赛季调整这些参数。

### 防泄漏规则

- 每个联赛按日期排序生成赛前 Elo 特征。
- 同一日期的所有比赛先使用同一组日期前评级完成预测，之后才统一更新当天赛果。
- 每个评估折的攻防参数和 Elo 系数只由该折训练赛季拟合。
- 评估赛季中较早日期的赛果可按时间顺序更新 Elo，并影响更晚日期的赛前特征；不会影响同一天比赛。
- 不允许使用当前比赛赛果或未来比赛赛果生成当前赛前 Elo 特征。

### 评估协议

- 与 V1.6 在相同的 5,488 场 OOS fixture 上逐场对照。
- W/D/L Log Loss、Brier、准确率；精确比分 Log Loss、比分矩阵 Brier、最高概率比分命中率。
- W/D/L 必须由 V1.7 自己的比分矩阵求和，禁止混用 Elo 独立 W/D/L 概率。
- 配对 Bootstrap 以完整 league-season 为区块，在联赛内分层抽样，20,000 次。
- 主要观察总体与两个联赛的方向一致性；同时披露赛季区块数量有限的局限。

### V1.7 交付文件

- elo_integrated_scoreline_v17.py：动态 Elo 特征、联合拟合、比分矩阵预测、同场对照和区块 Bootstrap。
- test_elo_integrated_scoreline_v17.py：同日无泄漏、未来结果不影响过去特征、Elo 更新和比分矩阵一致性测试。
- outputs/multileague_v17_predictions.csv
- outputs/multileague_v17_comparison.csv
- outputs/multileague_v17_folds.csv
- outputs/multileague_v17_bootstrap.csv
- V1_7_ELO_INTEGRATED_SCORELINE_REPORT.md

### 验收结果（已完成，V1.7 暂不升级生产）

- [x] 新增独立 V1.7 实验脚本，不覆盖 V1.6 文件和结果。
- [x] 新增 5 项针对时间泄漏、Elo 更新和比分矩阵一致性的单元测试，全部通过。
- [x] 将 V1.7 测试、完整回测、报告和 CSV 归档纳入 GitHub Actions。
- [x] 与 V1.6 在完全相同的 5,488 场 OOS 比赛上完成对照；总体及分联赛/赛季结果已输出。
- [x] 完成总体、英超、德甲各自的 20,000 次 league-season 区块 Bootstrap。
- [x] GitHub Actions run [50427907643](https://github.com/yilongjian086-art/LongPan-V2.0/actions/runs/50427907643) 全部成功，输出已归档。

总体 OOS 对照（5,488 场）：

| 指标 | V1.6 Poisson | V1.7 Elo-Poisson |
|---|---:|---:|
| W/D/L Log Loss | 1.002450 | 0.993046 |
| W/D/L Brier | 0.598122 | 0.591853 |
| 精确比分 Log Loss | 3.043992 | 3.032700 |
| 比分矩阵 Brier | 0.938795 | 0.938169 |
| 最高概率比分命中率 | 11.42% | 11.68% |

按联赛观察：

- 英超（3,040 场）：W/D/L LL 0.992496 → 0.975617，Brier 0.590825 → 0.579394；精确比分 LL 2.999537 → 2.978437，比分 Brier 0.935759 → 0.934571。四项赛季区块 Bootstrap 差值的 95% CI 均高于 0，支持 V1.7 在英超改善。
- 德甲（2,448 场）：W/D/L LL 1.014812 → 1.014690，只有极小变化；W/D/L Brier 0.607182 → 0.607324、精确比分 LL 3.099199 → 3.100085、比分 Brier 0.942564 → 0.942637 均略差。四项 95% CI 均跨 0，没有稳健改善证据。
- 总体 Bootstrap 虽支持 V1.7 的四项损失指标改善，但优势主要来自英超，不能据此宣称跨联赛稳定提升。

### 生产决策

- V1.7 证明动态 Elo 融合可以在保持比分矩阵/WDL 一致性的同时改善进球强度，但跨联赛稳定性不足，因此不升级生产基线。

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

## V1.7.7 2026-27 锁定前瞻监测（初始账本已建立）

- [x] 冻结 V1.7.5 的训练边界、参数和 A/B/V1.6 三套模型；不使用 2026-27 赛果重新拟合参数。
- [x] 将 V1.7.5 的 268 场、804 条模型预测作为不可覆盖的初始种子。
- [x] 建立只追加不覆盖的增量预测账本、快照 manifest 和累计指标汇总。
- [x] 添加重复行幂等、冲突拒绝、回填拒绝、未来日期拒绝、模型三联行完整性和概率归一化测试。
- [x] 将单元测试和初始账本检查接入 GitHub Actions。
- [ ] 后续每次新增完赛比赛日，再通过冻结 A/B/V1.6 预测快照追加新场次；不自动回写历史行。

初始账本只负责不可变存储和累计评估，不会自行抓取数据，也不会为未完赛比赛生成预测。外部数据自动刷新与赛前预测快照生成留待下一阶段。

生产边界：V1.6 独立 Poisson 继续作为生产基线。Policy B 仍为实验候选。

V1.7.7 初始快照审阅：[seed report](V1_7_7_MONITORING_SEED_REPORT.md)。来源快照 SHA-256 为 `302e11d64ab9fd576a2f9d75e2ce2442f8d196763000a37254e951ac45b8357b`，V1.7.5 预测种子 SHA-256 为 `5835d690088b7550f514811c4fe20f3dda4d908ba76e79186a4bc082332b3674`。增量账本目前为空，尚未追加 2026-12-19 之后的完赛场次。

## V1.8 2026-27 前瞻数据自动刷新与预测快照（进行中）

- [x] 实现 OpenFootball 最新赛季自动下载与 SHA-256 记录。
- [x] 识别新增完赛比赛并生成冻结模型预测三联行（Policy A / B / V1.6）。
- [x] 输出可直接喂给 V1.7.7 账本的标准 CSV，并做完整性检查。
- [x] 配套 GitHub Actions workflow（支持 dry-run 与可选自动追加）。
- [x] 增加 matchday 提取、finished-match 解析与 match_id 生成的单元测试。
- [ ] 首次真实运行验证（dry-run → 有新比赛时生成预测 → 追加账本）。

生产边界保持不变：V1.6 独立 Poisson 继续作为生产基线。Policy B 仍为实验候选。
