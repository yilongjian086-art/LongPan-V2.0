# 回测输出目录

本目录保存由代码自动生成的 CSV 结果，不应手工编辑。

主要文件包括：

- `laliga_matches_clean.csv`：清洗后的比赛数据。
- `match_predictions.csv`、`backtest_summary.csv`：固定训练/验证/测试切分结果。
- `rolling_predictions.csv`、`rolling_fold_details.csv`：扩展窗口滚动预测及折信息。
- `rolling_summary_by_season.csv`、`rolling_summary_overall.csv`、`calibration_diagnostics.csv`：滚动评分与校准诊断。
- `dixon_coles_predictions.csv`、`dixon_coles_fold_details.csv`：Dixon-Coles 对照预测和折信息。
- `dixon_coles_summary_by_season.csv`、`dixon_coles_summary_overall.csv`、`dixon_coles_bootstrap.csv`：模型比较及配对 Bootstrap 结果。

GitHub Actions 每次完成回测后，会将 CSV 自动提交到本仓库。
