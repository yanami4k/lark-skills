# 有界知识完备性与来源覆盖

## 目录

1. 完备性边界
2. Concept Inventory
3. Source Coverage
4. 闭合与阻断规则
5. 机器文件

## 1. 完备性边界

任何“完整、系统、无遗漏”声明之前，先记录：

- scope：主题、包含能力和明确排除；
- target_reader：前置知识、目标任务和无需掌握的层级；
- technical_version：规范、语言、框架、设备或项目版本；
- host_environment：浏览器、Node.js、Unity、OS、设备或部署环境；
- document_role：root、index 或 core；
- explicit_exclusions：范围外、由父概念覆盖或交给其他文档的事项。

边界变化会改变 concept inventory 与 source coverage；不能沿用旧版本的完备性结论。

## 2. Concept Inventory

新任务使用 concept.inventory/3.x。每个概念记录：name、aliases、derived_from、source、source_url 或 stable_locator、version、section、verified_at、evidence_status、included、scope_reason，以及 weight、weight_reason、cognitive_responsibility、parent_concept、merge_candidate、main_model_or_slice_refs。

derived_from 至少有一个 primary 一手来源；若只能使用二手或项目推断，evidence_status 必须如实标记且进入 unknowns。included = false 仍需 scope_reason，不能靠删除条目制造完备。

facet.evidence 使用可验证定位器：heading、block_id 或 stable_anchor；定位必须存在且唯一。facet.source_refs 把讲解责任映射到一手来源。

## 3. Source Coverage

反向遍历每个适用的一手来源目录/章节，记录：source_id、section、status、concept_refs、reason_code、reason 和 verified_at。status 只允许：

- mapped：已映射到 included 概念；
- excluded_with_reason：有允许的排除理由；
- unmapped：适用但尚未进入知识模型；
- conflicting：来源之间或来源与项目行为冲突；
- needs_verification：版本、定位或内容尚未核验。

允许的 reason_code：out_of_scope、covered_by_parent、handed_off、version_not_applicable、missing_to_fill。missing_to_fill 仍表示未闭合，不是通过理由。

## 4. 闭合与阻断规则

- applicable 且 unmapped 的来源块阻断 completeness_claim。
- conflicting 和 needs_verification 阻断其相关结论的确定性声明。
- excluded_with_reason 只有 reason_code 与具体 reason 同时存在才通过。
- concept inventory 的 included 概念必须能反向找到 primary source 与 source coverage 条目。
- 自动校验只能证明清单闭合和定位存在，不能证明解释正确或来源集合本身充分。

## 5. 机器文件

- Concept Inventory Schema：references/schemas/concept-inventory-v3.schema.json。
- Source Coverage Schema：references/schemas/source-coverage-v1.schema.json。
- 最小示例位于 references/examples。
- 使用 scripts/validate_learning_artifact.py 分别校验；DocxXML 结构审计再通过 --concept-plan 和 --source-coverage 关联正文。
