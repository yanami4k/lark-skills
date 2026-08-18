# 从零创建模式

适用于只有主题、目标读者和目标目录，或没有可复用正文的任务。

## 输入与只读检查

- 确认 scope、target_reader、technical_version、host_environment、document_role 和 explicit_exclusions。
- 只读检查目标知识库父节点、相邻文档、命名和重复主题；不从空白目录推断知识完整。
- 若消费 observe handoff，复用 completed_stages、selected_slices 和 evidence_ledger，只补 unknowns。

## 产出顺序

1. 从适用官方来源建立 source coverage 候选。
2. 建立 concept inventory，合并无独立认知责任的 weight 1 碎片。
3. 形成章节主干、概念/来源/视觉映射和阅读顺序。
4. 写正文、可视化、逐阶段走读和官方来源区。
5. 校验 JSON 工件和 DocxXML，完成内部语义复审。
6. 只有有授权且 write_owner 正确时，使用 Lark CLI 创建一次。

## 完成门槛

applicable 来源无 unmapped；每个 included 概念有 primary source、认知责任和正文定位；root/index/core 角色准确；写入后完成结构回读与浏览器视觉验收。未真实写入或未浏览器验收时明确标记。

