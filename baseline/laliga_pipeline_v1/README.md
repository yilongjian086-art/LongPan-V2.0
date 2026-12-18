# 龙盘 V2.0 — 西甲纯基本面概率链路 V1.0

## 目标
跑通历史赛果读取、清洗、联合攻防参数训练、预期进球 λ、Poisson 比分矩阵，以及从同一矩阵求胜平负。

本基线不读取赔率，不包含伤停、首发、阵容和战术。先验证基础概率链路，再扩展模型。

## 数据
- 来源：openfootball/football.json
- 联赛：西班牙 La Liga（es.1.json）
- 赛季：2015-16 至 2020-21
- 许可：CC0 1.0
- λ 是基于历史进球数据拟合的模型预期进球，不是射门级供应商 xG。

## 运行
Windows 10/11，Python 3.10+。双击 run_windows.bat，或执行：

```bash
pip install -r requirements.txt
python -m unittest test_engine.py
python run_pipeline.py
```

## 输出
- outputs/laliga_matches_clean.csv
- outputs/match_predictions.csv
- outputs/backtest_summary.csv

## 模型
联合 Poisson 攻防模型：
- log(lambda_home) = mu + home_advantage + attack_home - defence_away
- log(lambda_away) = mu + attack_away - defence_home

球队进攻和防守参数采用和为零约束及 L2 正则化。

## 时间切分
- 训练：2015-16 至 2018-19
- 验证：2019-20
- 测试：2020-21

## 概率一致性
比分矩阵由主客队 Poisson 分布外积得到；主胜、平局、客胜严格从同一矩阵分区求和。每场执行非负性、矩阵归一化、胜平负归一化及分区一致性断言。

## 限制
这是基础 Poisson 基线，不代表已具备预测优势或盈利能力。当前数据为赛果级数据，不能训练真正的射门级 xG 模型。升班马/新球队使用中性先验。后续需在样本外验证后再考虑 Dixon-Coles、阵容、伤停和战术。

数据源：https://github.com/openfootball/football.json
许可：https://github.com/openfootball/football.json/blob/master/LICENSE.md


## V1.1 滚动回测与概率校准

在完成基础六赛季回测后，可继续执行扩展窗口滚动回测：

```bash
python run_pipeline.py
python rolling_backtest.py
python -m unittest discover -v
```

新增输出：
- `outputs/rolling_predictions.csv`
- `outputs/rolling_fold_details.csv`
- `outputs/rolling_summary_by_season.csv`
- `outputs/rolling_summary_overall.csv`
- `outputs/calibration_diagnostics.csv`

校准对完整比分矩阵做温度变换，再从该矩阵推导胜平负，以保持概率一致性。每个评估赛季的校准参数只使用之前赛季的滚动样本外预测。

本轮结果未显示校准带来整体改善，因此当前推荐继续使用未校准的 Poisson 基线。详细数据见 [ROLLING_BACKTEST_REPORT.md](ROLLING_BACKTEST_REPORT.md)。


## V1.2 Dixon-Coles 对照实验

执行：

```bash
python dixon_coles_compare.py
```

新增输出：
- `outputs/dixon_coles_predictions.csv`
- `outputs/dixon_coles_fold_details.csv`
- `outputs/dixon_coles_summary_by_season.csv`
- `outputs/dixon_coles_summary_overall.csv`
- `outputs/dixon_coles_bootstrap.csv`

Dixon-Coles 与独立 Poisson 使用相同的扩展窗口滚动切分。低比分相关参数 rho 与攻防参数联合拟合，低比分修正后重新归一化整张比分矩阵。

当前六赛季样本中，Dixon-Coles 的评分改善极小，配对 Bootstrap 95% 区间跨 0，因此暂不替换独立 Poisson 主基线。详细结果见 [DIXON_COLES_REPORT.md](DIXON_COLES_REPORT.md)。
