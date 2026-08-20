---
name: lark-build-and-audit-learning-materials
description: 一次性创建、审计、原位修改、重组或增量扩写飞书/Lark 学习资料；当用户要求生成教材、检查知识完备性、直接修订原文、把新增知识归入既有章节或自主完成验收时使用。可独立从官方来源建立有界知识模型，也可消费 lark-observe-project 的 observe.handoff/1.x：组合模式复用已完成的项目事实、切片和证据，只补 unknowns，并由本 Skill 唯一负责教材结构与飞书写入；不要用它替代一般项目观测，也不要在只读审计中修改文档。
---

# 飞书学习资料建设与审计

交付可直接学习、来源可追溯、结构可复查的资料。完备性只在声明的范围、读者、版本和宿主环境内成立，不以篇幅或关键词数量证明。

## 选择一种主模式

- 从零创建：读 references/modes/create.md。
- 只读审计：读 references/modes/audit.md；不得写入。
- 原位修改/重组：读 references/modes/update.md。
- 增量扩写：读 references/modes/expand.md。

只读取当前主模式；组合任务可再读一个真正需要的支持模式，禁止把四份模式规范全部加载后重复执行。

## 按数据依赖读取

1. 任何模式先读 references/bounded-completeness.md，建立 scope、concept-inventory 和 source-coverage。
2. 需要分配解释资源时读 references/concept-weighting.md；不要在概念集合尚未闭合前分权重。
3. 写作或语义审计时读 references/quality-standard.md。
4. 存在 visual_required 或共享视觉计划时读 references/visualization-patterns.md。
5. 组合模式读 references/composition-contract.md；先校验上游，再决定需要补证的 unknowns。
6. 只有获得写入授权且即将操作飞书时，才读 references/lark-safe-workflow.md。

## 共同不变量

- 新知识归入负责该概念的章节；禁止用文末“系统化补充”代替结构设计。
- 每个 included 概念都有来源、版本、定位、权重理由、认知责任、章节映射和可视化决策。
- 每个适用的一手来源章节都映射、带理由排除、标记冲突或待核验；applicable 的 unmapped 项会阻断完备性声明。
- 权重 4–5、流程、状态或多组件关系必须有相邻的有效可视化和图后逐阶段走读。
- 共享图必须声明 covered_concepts、sharing_reason、walkthrough_locations；共享不豁免每个概念的独立解释。
- 根页、索引页、核心正文使用不同 audit_profile；不得把核心正文标成 root/index 规避硬约束。
- 写作与可读性以 references/quality-standard.md 为规范事实源；不得通过删减认知责任换取表面简洁。
- 更新时保留块 ID、白板、表格、代码块和官方链接；计划删除、移动、拆分、合并或重建必须进入 change manifest。
- 结构脚本通过不代表语义完备；必须保留内部语义复审结论和未核验项。

## 组合模式

接受版本记录在 references/accepted-handoff-versions.json；规范 Schema 只由 lark-observe-project 持有。消费顺序：Schema/版本 → provenance → write_owner → completed_stages → selected_slices/evidence → unknowns/validation → next_actions。

本 Skill 不重做证据充分的 completed_stages。项目事实不足时只补 unknowns，并保留原证据状态。只有 write_owner.skill 为 lark-build-and-audit-learning-materials 且用户已授权时才能写入飞书；否则交付只读草稿或审计结果。

## 机器控制与审计

1. 使用 references/schemas 下的 Schema 校验 concept inventory、source coverage 和 change manifest。
2. 对核心正文运行：python scripts/audit_docxxml.py latest.xml --role core --concept-plan concept-inventory.json --source-coverage source-coverage.json --json。
3. 更新/扩写增加 --before before.xml；有计划移动或删除时再加 --change-manifest change-manifest.json。
4. 修复 errors；逐条处置 warnings；保留 info 和 internal_semantic_review_required。
5. 旧的 concept plan v2 和既有 audit 命令保持兼容，但新建/重建使用 concept.inventory/3.x。

可读性阈值只产生复审预警，不单独决定通过或失败；具体处置遵循 references/quality-standard.md 的可读性规则。

## 写入与验收边界

优先 Lark CLI，中文正文保存为 UTF-8 XML 并通过相对文件参数读取；浏览器只做登录、授权、CLI 缺失能力和最终视觉验收。失败后先回读，按块恢复，不整批盲目重试。只读审计不得创建、替换、移动或删除任何飞书内容。

## 交付

报告主模式、范围/读者/版本/宿主、概念与来源覆盖、创建或修改位置、结构审计、视觉验收、unknowns 和官方资料核验日期。明确区分本地结构验证与真实飞书写入/浏览器验收；后者未执行时不得宣称完成。
