# 原始数据目录

本目录保存从 OpenFootball football.json 获取的原始赛季 JSON 文件。

- 文件命名：`laliga_2015-16.json` 至 `laliga_2020-21.json`
- 来源：https://github.com/openfootball/football.json
- 许可：CC0 1.0
- 用途：保留原始输入，保证清洗、训练和回测可追溯。
- 原始文件不应手工修改；如需修正数据，保留来源版本并在数据处理代码中记录转换规则。

GitHub Actions 每次运行数据流水线后，会将原始数据文件自动提交到本仓库。

The archive workflow syncs the latest `main` branch before pushing generated source data and result files, preventing concurrent-update push rejections.
