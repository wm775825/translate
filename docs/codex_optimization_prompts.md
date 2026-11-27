# 存量译本 Codex 优化提示词集

> 配套施工手册：[codex_translation_optimization_guide.md](codex_translation_optimization_guide.md)  
> 顶层工作流规范：[AGENTS.md](../AGENTS.md)

---

## 0. 总控持续推进提示词（按阶段自动推进全仓库）

```markdown
请先完整阅读根目录的 `AGENTS.md` 和 `docs/codex_translation_optimization_guide.md`。

任务：严格按照 `docs/codex_translation_optimization_guide.md` 第 4 节的五阶段推进顺序，持续优化除讲谈社之外的四部存量译本，直到全部目标完成（仅在缺失材料或必须由我决策的阻塞点时询问，其余可独立完成部分持续推进）。

执行纪律：
1. 每次严格按“单卷／单书闭环”推进：完成《剑桥基督教史》一卷（先清空 P0，再清 P1）或完成一本书的修订后，必须立刻按指南中的命令执行合订、试排至对应书籍 `tmp/`、自动 QA 与实际查看渲染页；确认通过后再替换正式 `output/pdf/`，同步更新该书 `README.md`、`翻译进度.json` 和校核记录，并创建一个干净的 Git 提交（不要顺带提交我工作区里未跟踪的 `kodansha/` 等无关文件）。
2. 严守全部禁改红线：仅编辑规定维护源，不破坏页锚、原注 ID、统计表、地图、书目、既定范围说明与 `依英文回译` 标注；不注水、不静默改写原书事实与写作年代。
3. 每完成一个里程碑（一卷或一书），简明汇报：修订章节、修订前后正文比与句读指标（`chars/clause`、`commas/period`、`<=5字` 占比）、自动 QA 结果、实际查看的渲染页码及对应 commit 哈希。

现在从阶段 1 的第一卷——《剑桥基督教史》第五卷 P0 章节（第 19—23 章）开始执行。
```

---

## 1. 《剑桥基督教史》单卷优化提示词（将 `<N>` 替换为卷号 1—9）

> 推荐推进顺序：**5 → 8 → 2 → 3 → 4 → 6 → 1 → 7 → 9（仅查第 15 章）**。

```markdown
请先阅读根目录的 `AGENTS.md`、`docs/codex_translation_optimization_guide.md`（重点看第 1、2 节与板块 A），以及 `cambridge_history/christianity` 下的 `README.md`、`九卷校订说明.md`、第<N>卷的 `翻译规范.md`、`翻译进度.json` 和最新校核记录。

任务目标：优化《剑桥基督教史》第<N>卷的中文分章维护稿（仅修改分章中文 `.md`，严禁修改原书 PDF 和英文底稿）。按照指南板块 A 的清单，完成第<N>卷全部 P0 与 P1 章节的修订。

必须遵守的标准与红线：
1. 彻底清除“电报式压缩体”：逐页对照对应 `（英文）.md`，补回被省略的主语、动词、虚词、限定条件、因果/转折关系与论证细节，禁止半文不白的提纲式短句。
2. 彻底清除“机械碎逗号”：去掉短主语与谓语之间、动宾之间、短定语与中心语之间不必要的逗号；目标纯正文汉字/英文词数约 1.45–1.75，平均每小句汉字数 11.0–14.5，句均逗号约 1.8–2.5，<=5 字极短小句占比降到 20% 以下（指标仅用于自检，严禁注水，必须忠于英文原意）。
3. 严禁破坏任何 `<a id="pdf-..."></a>` 页锚、原注编号与内部 ID（`[^p...]`）、图表引用、既有范围例外说明及跨卷译名统一口径。
4. 保留原书写作年代的时间指称，不静默改写原书事实。

执行与交付闭环（每完成一章立刻落盘并自检，不要只留在对话里）：
1. 按每 3–5 源页分块，对照英文修订并独立通读中文。
2. 全卷目标章节完成后，进入 `cambridge_history/christianity` 运行：
   - `python -X utf8 scripts/check_project.py`
   - `python -X utf8 scripts/book.py assemble <N>`（核对无误后同步正式合订稿）
   - `python -X utf8 scripts/book.py build <N>`（输出到 `tmp/build-output`）
   - `python -X utf8 scripts/book.py qa <N>`
   - `python -X utf8 scripts/book.py render <N> --contacts --pages 1 2 3 <修订章起始页与代表页>`
3. 实际查看渲染出的联系表与放大页，确认无排版溢界、断链、缺字后，替换 `output/pdf/` 中第<N>卷正式 PDF，同步更新本卷 `翻译进度.json`、校核记录与 `九卷校订说明.md`，最后如实汇报修订范围、前后指标、QA 结果与实际查看的页码。
```

---

## 2. 托马斯·索维尔《知识与决策》定向优化提示词

```markdown
请先阅读根目录的 `AGENTS.md`、`docs/codex_translation_optimization_guide.md`（板块 B），以及 `thomas_sowell/knowledge_and_decisions/README.md`、翻译进度与最新校核报告。

任务目标：对《知识与决策》进行定向质量提升。仅编辑 `chapters/*（中文）.md` 维护源，严禁修改原书 PDF 和 `知识与决策（英文全文）.md`。

具体修订范围：
1. 重点返工 `chapters/第09章 法律领域的趋势（中文）.md`：按 3–5 页分块逐段对照英文原文，补回可能被紧缩的法律论证、判例细节与限定条件，同时归并主谓/动宾间过碎的逗号（将 `chars/clause` 提升至 11.5+）。
2. 句读顺滑化 `chapters/第04章`、`第05章`、`第06章`、`第07章`：逐章独立通读中文并对照疑难英文段落，删去多余主谓/宾语逗号，保持索维尔犀利严密的论辩节奏。
3. 序言与全书定向清理：修复全书 3 处 `，的` 异常标点；润色少量偏欧化/直白表达（如学术语境中的“整个办法/这种办法”“内在地更开放于反馈”及 `，来` 多余逗号）。

严守红线：完整保留全部 568 个来源页锚、`<!-- source-id: ... -->`、全部 1001 条原注 ID（含已修复的底本损坏注号）及既有的底本缺损译校说明；保留 1980/1996 年写作时点。

完成后进入 `thomas_sowell/knowledge_and_decisions` 执行全闭环验证：
1. `python -X utf8 scripts/check_book.py`
2. `python -X utf8 scripts/assemble_book.py`
3. `python -X utf8 scripts/build_pdf.py`
4. `python -X utf8 scripts/qa_pdf.py`
5. `python -X utf8 scripts/render_pdf.py --contacts --pages 1 2 3 <变化页与第9章代表页>`
6. 实际查看渲染图并更新视觉核验记录后，运行 `python -X utf8 scripts/finalize_book.py` 交付正式成品并同步记录。
```

---

## 3. 《剑桥中国史》第 15 卷轻量润色提示词

```markdown
请先阅读根目录的 `AGENTS.md`、`docs/codex_translation_optimization_guide.md`（板块 C），以及 `cambridge_history/china/第十五卷/README.md`、`翻译规范.md`、`翻译进度.json` 和最新校核记录。

任务定位：《剑桥中国史》第 15 卷的学术忠实度与工程规范已经很高，严禁大拆大改或降低信息完整度。本轮仅做克制的中文表达与句读精细润色，维护源仅限 `第十五卷/` 下各分章中文 `.md`。

具体微调范围：
1. 优先通读润色逗号略密的 5 个章节：`第07章 教育（中文）.md`、`第09章 共产主义体制下的农村（中文）.md`、`第06章 中国经济政策及其成效（中文）.md`、`第04章 毛泽东的接班问题与毛主义的终结（中文）.md`、`第01章 毛泽东思想：1949—1976（补译·中文）.md`，去除短主语与谓语之间、动宾之间与短状语后多余的机械逗号。
2. 优化极少数偏直译的小节标题与短语（如第 6 章“经济中的中断，1966—1969”、第 4 章“使政权重新由非军人主导”等），遇不确定处必须回看英文提取底稿确认。

绝对保护项（严禁触动）：全部 `<a id="pdf-..."></a>` 与 `<a id="schram-pdf-..."></a>` 页锚、全部原注编号与 ID、既有 `〔译校说明〕`、`（依英文回译）` 标注、全部统计表数值、地图图像与地名对照、1,714 条参考书目，以及第 1/5/6/11 章既定范围例外说明。

完成后进入 `cambridge_history/china` 执行回归校验：
1. `python -X utf8 scripts/check_volume15.py`
2. 重新生成合订稿并调用 `scripts/build_volume15_stage.py` 输出至 `tmp/volume15/pdfs/local-review/`
3. 运行 `scripts/qa_volume15_stage.py` 验证通过，渲染并实际查看全部变化页与代表页；确认无回退后再更新 `output/pdf/` 正式 PDF 及对应 `reports/volume15/` 校核记录与哈希。
```

---

## 4. 韦伯《新教伦理与资本主义精神》规范化修订提示词

```markdown
请先阅读根目录的 `AGENTS.md`、`docs/codex_translation_optimization_guide.md`（板块 D），以及 `max_weber/protestant_ethic` 下的 `README.md`、`翻译术语表.md`、`翻译进度.json`。

任务目标：在唯一维护源 `max_weber/protestant_ethic/新教伦理与资本主义精神_中文终校稿.md` 上进行学术规范化修订。
严禁运行 `scripts/merge_*.py` 将历史分块覆盖回终校稿；严禁改动原始德文 PDF。

具体任务：
1. 统一全书残留的未汉化拉丁字母专名（全书约 548 处、387 个唯一词）：所有人名、团体名与历史专名统一译为规范中文（首现可括号附原文，后文统一用中文），消除同页混排（如 Alberti→阿尔贝蒂、Cato→老加图/加图、Brentano→布伦塔诺、Franklin→富兰克林、Varro→瓦罗、Paul Gerhardt→保罗·格哈特、Menno→门诺、George Fox→乔治·福克斯、Wesley→卫斯理、merchant adventurers→冒险商人等），并同步补充进 `翻译术语表.md`；确需保留原文的概念术语与经典外文引语须配清晰中文释义；统一宗教/文学通行译名（如天使长 Michael 改“弥迦勒”为“米迦勒”）。
2. 对照原始德文 PDF（`新教伦理与资本主义精神.pdf`）排查因德文提取稿 OCR 误识/断词（如 Seite 45 将 `ernsten` 误识为 `einsten` 译成“真正”而非“严肃的”）带入中文终校稿的误译，据原图确认后逐项修正，并将核改记录写入 `reports/`。
3. 严守全部 `## Seite 1—96` 页定位标题与脚注结构，不删减韦伯原有论述与引文。
4. （可选，按需执行）复用仓库既有 ReportLab 排版与中文断行规范，在 `max_weber/protestant_ethic/scripts/` 下编写本书专属 PDF 构建、QA 与渲染脚本，先输出至本书 `tmp/` 并通过自动校核与实际视觉检查，确认无误后交付正式成品 `max_weber/protestant_ethic/output/pdf/新教伦理与资本主义精神（中文校订版）.pdf`，并同步更新 `README.md` 与 `翻译进度.json`。
```
