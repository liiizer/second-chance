# Second Chance

[打开案例档案](https://liiizer.github.io/second-chance/) · [查看云端实验](https://github.com/liiizer/second-chance/actions/workflows/retest.yml)

旧的产品障碍，值得用今天的技术重新测一次。Second Chance 记录 20 条历史 OCR 问题，匹配本地技术，并公开每一次通过、未通过或待验证的记录。

## 实验怎么做

1. 从源 issue 核对历史需求、报告的条件与失败现象。原始附件无需下载。
2. 将英文失败描述交给固定的 MiniLM INT8 模型，对预先定义的 OCR 方法做语义匹配。在打开实测结果前保存排名。
3. 用三张独立合成图复现每个可测条件的有限代理。Ubuntu CPU 上分别跑直接调用与候选方案，记录字符错误率、时间和内存。具体判据见 [首版规格](SPEC.md)。
4. 比较模型前五和全部等量随机组。结果用于检验这次筛选流程，原始 issue、真实场景和其他独立案例需要另行验证。

## 复跑

从 [Actions](https://github.com/liiizer/second-chance/actions/workflows/retest.yml) 运行 **Retest and publish**。结果和进度日志保存在当次 run 的 `retest-evidence-<attempt>` 产物。填入原运行 ID 和 attempt 可尝试恢复同一提交、同类 CPU 的完成记录。运行有固定上限，候选提取和初始化需要联网，OCR 和排名使用本地文件。

使用 Ubuntu 24.04 x86-64、Python 3.12。运行库来自固定的 Ubuntu 软件包快照，软件包、Python wheels 和模型均校验 SHA-256。

```sh
bash lab/setup-runtime.sh
bash lab/run-local.sh lab/experiment.py --run-dir .runtime/manual-run
bash lab/run-local.sh lab/publish_bundle.py .runtime/manual-run .runtime/manual-site
python3 -B -m http.server 8080 --directory .runtime/manual-site
```

为一条公开 GitHub issue 生成可审核的失败条件候选及技术推荐。

```sh
bash lab/run-local.sh lab/intake.py https://github.com/tesseract-ocr/tesseract/issues/4370
```

站点的 [原始报告](https://liiizer.github.io/second-chance/report.json) 保留每张样本的预期、实际识别文本、底层错误、引擎版本及提交。 [预先排名](https://liiizer.github.io/second-chance/plan.json) 和 [进度日志](https://liiizer.github.io/second-chance/progress.log) 可直接回查。各案例中的原始 issue 及第三方模型适用各自条款。

## 定时研究

[每日扫描](https://github.com/liiizer/second-chance/actions/workflows/scan.yml) 每天北京时间 08:17 扫描 50 个不同历史项目，完整清单和独立复核保存在 [research 分支](https://github.com/liiizer/second-chance/tree/research/maintenance)。[维护规格](maintenance/SPEC.md) 记录采样方式、日报和五日迭代的验收条件。
