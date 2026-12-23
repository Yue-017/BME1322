# MSCompass · 本地硕士申请助手

面向 2027 年下半年美国、香港及新加坡工程硕士申请。可按个人背景查找项目、核对学校要求、同步申请材料和日历，并对 CV 与 PS 提供修改建议。网页和数据存储运行在本机，在线检索与模型分析需要联网。

[课程报告](report.md) · [离线交互图表](report.html) · [实验结果](results/results.csv) · [数据与授权](data.md) · [AI 使用说明](ai-usage.md)

## 先看这里

- [本地运行与排查](本地运行与排查.md) 说明启动入口、可选依赖、费用与数据保存范围。默认打开 http://127.0.0.1:8501/ 。旧版本占用该端口时可双击 `Start-8502.cmd`。
- 项目卡和多项目比较都显示日期来源及适用对象。鼠标悬停可读摘录。推荐信栏区分必交、可选、数量上下限、历史记录和冲突。进入“官网核查记录”可以看到补查主题、未能读取的页面及缺失原因。
- 本轮沿用交接版 DeepSeek 和可选 Tavily，不能假定有旧单密钥版的每日调用限额。收藏项目会尝试在线核查。没有密钥时仍可查看离线实验报告。
- 从 Projects 文件夹运行以下离线检查。第一行运行 55 个测试方法，第二行复算 22 个合成案例，第三行校验历史计数。后两行分别更新 results 下的 field_recovery.csv、report_audit.csv 和 paired_changes.csv，不会覆盖修复前对照。

~~~powershell
python -B -X utf8 -m unittest discover -s tests
python -B -X utf8 src/benchmark/field_recovery.py
python -B -X utf8 src/benchmark/audit_report.py
~~~

## 整合版入口

原侧栏是统一工作台。填写信息保存申请档案，个人已知情况展示档案与待确认课程，申请材料上传文件并在本机提取课程。项目搜索发现并收藏候选项目，展示官网来源及监测。申请建议展示申请条件、先修课、偏好匹配与多项目比较。只有用户确认加入正式申请后，统一 Task 记录才会同时显示在待办与日历。

旧版 /audit、/audit-plan、/decisions 地址会跳转到对应原有页面。既有浏览器资料、任务、日历和已保存的核查计划在首次访问时迁移到当前浏览器对应的本地 SQLite 空间。手动任务、勾选进度和手动日期保留。聊天与笔记仍沿用浏览器既有储存位置。

双击 `Start-MSCompass.cmd` 或 `启动申请助手.bat`。首次在遮罩窗口粘贴 DeepSeek Key，Tavily 可选，以后自动读取。双击 `Configure-MSCompass-Key.cmd` 更新配置，留空保留原值。密钥由 Windows 当前账号加密保存，和另一版的启动器共用。首页默认端口仍为 8501。

目录包括原来的 250 条美国记录，以及 22 条港新授课型项目。原报告和历史复现实验使用原美国数据范围。参见 [港新数据说明](data.md#港新扩展) 及 [评测差距与后续设计](src/benchmark/integration_evaluation.md)。

## 申请档案与官网条款

从首页进入「填写信息」保存同一份申请档案。改档案会对已核查的项目重新运行本地规则，官网变更会更新风险提示。候选、正式申请、已提交、已出结果是不同状态；用户确认后才会变更申请状态。官网核查只将公开目标与官网正文交给模型。

资格结论旁显示证据状态，例如官网明确无需提交、所查页面未找到明文、读不到完整官网、找到条款但个人资料或适用条件待补。招生条款优先核对对应学位的项目页与院系页，再核对明确适用的校级招生指南。南洋理工 ICME 的院系及项目页已加入，纸笔 TOEFL、旧制 iBT、新制 iBT 和 IELTS 分开处理。

## 项目比较、成绩单与官网监测

在项目搜索收藏并核查项目后，可在申请建议中查看结果，使用满足、不满足、条件性满足、非强制要求、待确认五种状态。在申请建议中从同一浏览器核查过的项目选 1–5 个，依照可比较的兴趣、就业、课程、费用、时长和培养类型等指标排序。评分与申请资格分列。

“上传成绩单提取已修课”支持可读取文字的 PDF、DOCX、TXT、CSV，单个文件最多 10 MB。文件正文在本机读取，预览后勾选课程填入表单；课程名或描述匹配仅供核对，课程等效性由校方确认。PDF 使用 `pdftotext`，普通 DOCX 使用 Python 标准库读取。

在项目详情点击“开启监测”建立已核查的官网基线。本机服务运行期间约每 24 小时自动检查，也可在项目详情点击立即检查。官网正文变化才调用 DeepSeek 重新提取；同一来源缺失或被拦截时保留旧基线。提醒和用于对照的部分结构化资料保存在本机浏览器对应的 SQLite 空间，采用站内提醒。官网变化不会替用户改写既有日期和材料。

## 队友原有启动和评测脚本

1. 在 Windows 电脑安装 Python 3（本机测试版本为 3.14）、Windows PowerShell 和浏览器。基础网页和规则计算使用 Python 标准库。
2. 双击 **启动申请助手.bat**。已有本地配置会自动读取，首次在遮罩弹窗填入密钥。Tavily 可留空。
3. 浏览器打开 [本地首页](http://127.0.0.1:8501/)。保存本科专业、GPA 和量表、语言成绩、申请目标及时区。进入申请对话，点击“根据我的背景推荐项目”，或输入“推荐机械工程 MS”。
4. 查看官网和日期依据，加入申请计划。在待办中勾选材料，切换到日历查看节点。使用同一浏览器和地址重新访问可恢复进度。

双击启动会在后台运行，关掉网页不会终止进程。希望随时停止服务时，在未启动服务的情况下从项目根目录用 PowerShell 前台运行以下命令，按 Ctrl+C 停止。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

- 更新密钥时在上述命令末尾加 `-ResetKeys`。本机使用 Windows 当前账户加密保存至 `%LOCALAPPDATA%\MSCompass`。未保存密钥时也可读取环境变量 `DEEPSEEK_API_KEY` 和 `TAVILY_API_KEY`。
- 如提示端口占用，先访问本地首页。页面仍是旧版时，在任务管理器核对 Python 进程的命令行，只结束本项目的旧服务，再重新启动。
- 常规 DOCX 读取使用内置解析器，复杂版式需核对预览。PDF 读取需要 PATH 中有 `pdftotext`，仅支持可提取文本的文件。也可以直接粘贴文本。
- 仅查看报告时，双击 `report.html`，无需 Python、网络或密钥。

## 存储与隐私

本机 SQLite 保存申请档案、项目、任务与材料；Cookie 标识当前浏览器空间。浏览器本地存储保留对话和笔记。清除网站数据、改用隐私模式或换浏览器可能无法访问旧记录。保留 `src/part_c/private/` 和 `src/part_c/progress.sqlite3`，不要随课程材料提交。对话及文书审阅会将相关内容发送给模型服务，建议先隐去身份信息。在线检索只用于查找学校资料，额外线索不会自动写入日历。

## 离线复现

在项目根目录运行以下命令。若没有 py 启动器，可将 `py -3` 换成本机 Python 3 的可执行路径。常规离线检查约需 5–15 秒，不调用外部 API。

```powershell
py -3 -B -X utf8 src/evaluate.py
py -3 -B -X utf8 src/benchmark/run.py --split validation
py -3 -B -X utf8 src/benchmark/run.py --split test
py -3 -B -X utf8 src/benchmark/feedback.py
py -3 -B -X utf8 src/benchmark/catalog_checks.py
py -3 -B -X utf8 src/benchmark/charts.py
```

预期依次得到 18、40、60 项规则通过，15 项边界检查通过，55 条目录与 8 组背景检查通过，最后用已保存的 CSV 重建 16 张 SVG、报告附录与交互页面。图表命令会重写附录，保留正文。原始结果见 [逐字段对照](results/field_audit.csv)、[GPA 判断](results/eligibility.csv)、[文书评分](results/writing_scores.csv) 和 [同步结果](results/before_after.csv)。

可选界面测试需要 Microsoft Edge 和 Playwright，使用临时数据库与模拟接口，通常约 5–20 秒，成功输出 PASS。

```powershell
py -3 -m pip install playwright
py -3 -B -X utf8 src/smoke_ai.py
```

## 联网重跑实验

下列操作消耗 API 额度。先用启动脚本保存两项密钥。四组实验按顺序执行，预计数分钟至数十分钟。新输出单独保存在 `results/rerun/`，已成功的请求会复用；如要全新运行，先将该目录另存他处。网站、模型版本和网络延迟均会变化。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\study.ps1 check
powershell -NoProfile -ExecutionPolicy Bypass -File .\study.ps1 admissions
powershell -NoProfile -ExecutionPolicy Bypass -File .\study.ps1 writing
py -3 -X utf8 src/benchmark/score.py
```

若某阶段打印请求错误，先重新运行该阶段补全结果，再评分。`study.ps1 discovery` 另测生物医学、机械、机器人三个方向的实时搜索。历史对照使用固定项目划分，文书评审顺序以题号为随机种子，模型服务未指定全局随机种子。离线绘图和规则测试不依赖随机抽样。

## 目录

| 位置 | 用途 |
|---|---|
| src/part_a | 项目目录、官网证据、检索 |
| src/part_b | 推荐、抽取、条件判断、对话与文书建议 |
| src/part_c | 本地服务器、页面、清单与用户存储 |
| src/benchmark | 评测代码、[样本说明](src/benchmark/README.md)、测试与验证集 |
| results | 本次报告的指标、逐项记录和目录核查表 |
| figures | 正式报告引用的矢量图表 |

目录核查日为 2026-12-22。常年日期仅作参考。项目须按申请季、轮次和身份要求核对，条件比较不预测录取结果。
