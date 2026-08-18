# 原位修改 / 重组模式

适用于用户授权直接修复现有资料。先完成只读审计，再最小化变更现有块。

## 写前控制面

- 保存 before.xml、带 ID 的 latest.xml、concept inventory、source coverage 和 change manifest。
- change manifest 为 delete、move、replace、split、merge、rebuild、rename_heading 记录 block_ids、from/to heading、reason。
- 未进入 manifest 的删除、资源损失、官方链接损失和错误移动均视为意外。

## 修改策略

1. 优先移动完整块和局部替换；保留正确正文、白板、表格、代码、链接和 ID。
2. 新知识归入负责概念的父章节，消除旧重复和冲突。
3. 每批写入后回读；失败只重试尚未完成的块。
4. 用 --before 和 --change-manifest 比较 preserved、moved、modified、added、planned/unexpected removals、duplicated 和 unresolved。

## 完成门槛

无意外删除/重复 ID/官方链接损失/错误移动；计划动作均有结果；JSON 与 DocxXML 审计通过；真实飞书结构和浏览器视觉已验收。若本轮只完成本地候选稿，明确未写入。

