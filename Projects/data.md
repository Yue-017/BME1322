# 数据与授权说明

2026-12-22 采集。来源链接见 results/reference.csv，逐条预测与引文定位见 results/field_audit.csv。院校网页版权归原站，未确认可再分发授权。仅供课程核验，提交时排除 results/cache、完整接口响应、原始个人材料、密钥、浏览器数据库。历史申请数据见 src/benchmark/README.md，不能当成校方事实真值。文书段落为原创合成练习。

## 标注
以下为 AI 辅助核查的参考答案，没有两名独立标注员。数值均为项目最低本科 GPA、是否必交 GRE、推荐人最少数量、秋季最晚受理月日。空白表示采用的证据无足够信息，不能推出没有门槛。按程序选择的校园项目和 2027 秋季处理，未明确年份的月日不补写成确定时刻。
- 验证组 [UIUC MEng](https://mechse.illinois.edu/graduate/MEngME/apply) 与 [Duke MEMS](https://gradschool.duke.edu/academics/programs-degrees/mechanical-engineering-and-materials-science-ms/)。Duke 最晚按有余位时 3 月 17 日，1 月 19 日是保证审理日期。
- 测试组 [UIUC MS 项目目录](https://catalog.illinois.edu/graduate/engineering/mechanical-engineering-ms/mechanical-engineering-ms.pdf) 第2页 3.25 与[研究生院层级](https://mechse.illinois.edu/graduate/MS-PhD-requirements) 3.0 分开。采用四年制本科最后两年口径。此项及 Duke GPA 在初跑后补查，results.csv 同时列出不含 UIUC MS GPA 的准确率。不是预注册盲测。
- [UMich](https://bme.umich.edu/academics/graduate/graduate-admissions/)、[JHU](https://www.bme.jhu.edu/academics/graduate/masters-programs/masters-program/apply-to-the-masters-program/)、[BU 工程学院](https://www.bu.edu/eng/admissions/graduate/graduate-admissions/application-deadlines-requirements/)。JHU 典型录取成绩不等于最低要求。BU 最少2封，优先与最终截止分开。
- [Duke BME FAQ](https://bme.duke.edu/admissions/masters/faq/) 的 MS 最低 GPA 3.2；[项目页](https://gradschool.duke.edu/academics/programs-degrees/biomedical-engineering-ms/) 和[截止表](https://gradschool.duke.edu/admissions/application-deadlines/) 用于日期和材料。FAQ 未出现在第一轮公共检索输入，遗漏记错。
- [Columbia 校园 BME](https://www.bme.columbia.edu/biomedical-engineering/academics/graduate/ms) 为拒答压力测试。检索中的线上项目与硕博连读项目不适用。四个空标签仅针对冻结语料，不表示院系没有规定。不能把这里的未支持率解读成广义事实错误率。

## 其余来源
- [MIT CV](https://mitcommlab.mit.edu/eecs/commkit/cvresume/) 和 [MIT SOP](https://mitcommlab.mit.edu/eecs/commkit/graduate-school-statement-of-purpose/) 供文书增强组的固定写作要点。没有检索测试答案。
- [DeepSeek 价格](https://api-docs.deepseek.com/quick_start/pricing) 采用当次查询的 Flash 峰时标价，每百万命中输入、未命中输入和输出分别按 0.006、0.30 和 1.20 美元计算。非账单，不含 Tavily、重跑、评委及独立复测。
## 目录核查与复现

[目录表](results/catalog.csv) 保存 55 条候选的官网、检索日期、首次候选值 candidate、采用的节点 date 及范围说明。完整年份不足时只记录 annual。历史授位方向来自 NCES IPEDS C2024_A，未作为招生证明。25 条有明确节点的记录用于 [日期回放](results/date_replay.csv)，按学校事后划分，Stanford、Georgia Tech、UIUC 为验证组，其余为测试组。无标签项不计入命中率。

原对照中 Duke MEMS 使用研究生院公布的 3 月 17 日作为余位轮参考。后续[工程学院日期表](https://masters.pratt.duke.edu/apply/deadlines/)给出的余位节点有差异，现行目录只采用一致的 1 月 19 日保证审理节点。原实验保留原口径。

学校页面由公开链接获取，条件摘要和引文仅用于课程分析。可用 study.ps1 catalog 重新检索，输出在 results/cache/schools。publish_catalog.py 中的选择依赖当次页面顺序，新的网页快照须逐条复核后再发布。在线重跑的最新输出不覆盖报告快照。

## 港新扩展

两份新增 JSON 沿用原目录格式。[项目记录](src/part_a/programs_hk_sg.json) 采用项目 ID、官网、入学季、核验等级、截止轮次、申请条件、清单和证据字段。[复核旁表](src/part_a/verified_hk_sg.json) 采用 date、annual、source、note、criteria、checked、program、name、pages、candidate 字段。另有同列顺序的 [CSV](results/catalog_hk_sg.csv)。

本批按项目官网和研究生院申请表人工核对，来源均记录在两份 JSON。该批未执行模型首轮搜索回放，candidate 留空。pages 为该记录使用的院校官方页面数。筛选美国编目、模型抓取及人工发布脚本仍使用美国的原始记录和结果，不把本批加入原论文的历史指标。

本地和非本地截止不一致时，只将共同轮次放入通用项目日期，身份限定的日期写入 note。只确认到月份或仍未确认具体日期时，日期留空。没公布数量的材料保留未知。目录覆盖授课型 BME、机械、电子、机器人、脑机接口、集成电路等 22 个项目，覆盖香港 5 所、新加坡 3 所院校。

## 本轮核查材料

2026 年 12 月 23 日直连 [UIUC 机械 MEng](https://mechse.illinois.edu/graduate/MEngME/apply) 和 [HKUST 机械 MSc](https://seng.hkust.edu.hk/academics/taught-postgraduate/msc-mech)，对照项目名称、入学季、申请人类别和日期。[PolyU 生物医学工程](https://www.polyu.edu.hk/study/pg/tpg/2027/47002-bmf-bmp) 本次连接超时。只在本机用于检查，不打包整页。招生信息和网站内容版权归校方，日期随官网更新，使用前须重新核实。

[合成片段](src/benchmark/field_recovery.py) 无真实申请档案。修复前后 CSV 的 expected 列为空代表不应生成唯一日期或必交数量，包含不适用、冲突、可选及缺失情形。[30 例回放](results/replay30.csv) 沿用此前单密钥版离线记录，其中 local 列只代表当时的本地规则。本轮历史四组实验使用的逐字段、资格判断、汇总和流程数据，已与此前存档逐文件比对一致。
