# MSCompass · 硕士申请决策支持系统

BME1322 课程项目 · 马跃、王紫航、胡雨桐

[正式报告](report.md) · [系统架构图](figures/architecture.png) · [实验结果](results/results.csv) · [数据与授权](data.md) · [AI 使用声明](ai-usage.md) · [原计划书](proposal.md)

MSCompass 帮助申请人核对 2027 年秋季硕士招生条款，比较最多五个项目，并在本人确认后将材料和截止日期加入申请计划。目录含美国 250 条、香港和新加坡共 22 条记录。其中 195 条仅有历史授位依据，不能据此确认当季招生。

## 演示视频

[观看视频（约 2 分 58 秒）](video.mp4) · [视频讲解、时间索引与制作分工](https://github.com/Yue-017/BME1322/blob/988d611a6ce19df2799a4bf108def65f76451a55/Projects/video-contributions.md)

同校同专业，为什么有两条绩点线？跟随模拟申请人小林，查看助手如何核对目标学位的官网要求、在成绩更正后重新评估资格，并在用户确认后生成材料清单和申请日历。片尾对比四组实验结果，说明一次门槛误读如何导致两次资格误判。

视频剪辑与配音制作由马跃完成。官网检索与提取环节使用已保存的官网快照和历史模型结果，其他工作台操作在本地应用中录制。

## 运行应用

使用 Python 3.11 或更新版本。从仓库根目录进入 `Projects`，运行以下命令。核心应用和离线测试仅使用 Python 标准库。

```shell
python -B -X utf8 src/part_c/app.py
```

打开 [本机工作台](http://127.0.0.1:8501/)，在终端按 Ctrl+C 停止。每台电脑可独立运行，无需部署到公网。无密钥时可填写档案、浏览目录和运行下方测试。

Windows 也可双击 **启动申请助手.bat**。首次启动可按提示配置 DeepSeek，Tavily 搜索可选。运行 `.\启动申请助手.bat -Configure` 可更新当前 Windows 账号的加密配置，重启服务后生效。端口被占用时可运行 `.\启动申请助手.bat -Port 8502`。

1. 在“填写信息”保存成绩、成绩量表、课程和目标。上传成绩单后先确认课程，再写入档案。支持 TXT、CSV、DOCX 和带文本层的 PDF，单个文件不超过 10 MB。PDF 需另装可用的 `pdftotext`。
2. 在“项目搜索”收藏有招生依据的项目，在“申请建议”核对证据、申请人类别和日期。查不到条款时保留未知，不能当作免交。
3. 确认加入正式申请，再查看待办和日历。更新档案后可复核资格，已完成任务与手动安排保留。

**费用与隐私**　从终端运行时，在线功能读取环境变量 `DEEPSEEK_API_KEY` 和可选的 `TAVILY_API_KEY`。收藏核查、在线咨询和文书分析可能调用外部服务并产生费用。演示请用模拟档案。进度与档案保存在本机，切换浏览器可能进入不同工作区。请勿提交密钥、个人文件或本地数据库。

## 离线复现

在 `Projects` 内依次运行以下命令，不需要密钥。

```shell
python -B -X utf8 -m unittest discover -s tests
python -B -X utf8 src/benchmark/field_recovery.py
python -B -X utf8 src/benchmark/audit_report.py
```

| 核验内容 | 预期结果 | 对应材料 |
|---|---|---|
| 应用与状态更新 | 55 项测试通过 | [测试代码](tests/) |
| 推荐信与日期恢复 | 修复前 9/22，修复后 22/22 | [修复前](results/field_recovery_before.csv) · [修复后](results/field_recovery.csv) |
| 四组模型结果 | 测试集答对 9、7、20、22 项，共 24 项 | [逐字段记录](results/field_audit.csv) · [复算表](results/report_audit.csv) · [配对差异](results/paired_changes.csv) |
| 资格回放 | RAG 30/30，Full 28/30，本地规则 30/30 | [第 11、12 例](results/replay30.csv) |

第二条命令重建修复后记录，第三条重建复算表和配对差异。历史实验根据留存的预测记录复算，网页与模型更新后重新请求可能产生不同输出。

## 代码入口

[项目检索与目录](src/part_a/) · [证据抽取与资格规则](src/part_b/) · [网页与申请工作区](src/part_c/) · [实验脚本](src/benchmark/)

如需另行开展在线对照，在配置密钥并确认费用后依次运行 `python src/benchmark/study.py check`、`python src/benchmark/study.py admissions`、`python src/benchmark/study.py writing` 和 `python src/benchmark/score.py`。输出位于 `results/rerun/`，会复用该目录已有的缓存。评分脚本同时读取招生与文书输出。课程离线核验无需执行这组命令。
