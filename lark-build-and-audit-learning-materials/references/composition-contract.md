# 消费项目观测工件

## 目录

1. 单一规范来源
2. 消费顺序
3. 并行与聚合
4. 写入所有权
5. 失败处理

## 1. 单一规范来源

observe.handoff 的规范 Schema 只位于相邻 lark-observe-project Skill 的 references/schemas/observation-artifacts-v1.schema.json。本 Skill 不复制字段定义；accepted-handoff-versions.json 只声明兼容范围。

新工件使用 lark-observe-project 与 lark-build-and-audit-learning-materials；旧名称只作为 observe.handoff/1.x 的协议兼容别名读取，不作为新的 Codex 调用名或写入所有者输出。

## 2. 消费顺序

1. 用上游校验器验证工件，确认 schema_version major 被接受。
2. 核对 artifact_id、task_id、producer_skill、producer_version、created_at、scope 和 artifact_references。
3. 核对 write_owner；本 Skill 不是 owner 时保持只读。
4. 导入 completed_stages、project_shape、selected_slices、evidence_ledger 和 validation。
5. 把 concept_or_section_mapping 作为知识模型候选，不当作最终教材结构。
6. 只研究 unknowns 和 next_actions 中尚未完成且由本 Skill 负责的事项。
7. 将上游证据状态原样映射到 concept inventory 的 derived_from；禁止升级证据等级。

## 3. 并行与聚合

项目源码事实研究与官方知识来源覆盖可以并行，因为二者没有写依赖。并行结果必须由 next_actions.owner 指定的一个聚合者合并；聚合者负责消除重复、解决冲突和生成唯一 concept inventory/source coverage。

## 4. 写入所有权

组合默认 write_owner.skill = lark-build-and-audit-learning-materials、target = lark_document。lark-observe-project 只交付事实工件，不创建第二篇报告。本 Skill 仍需检查 authorized；owner 不等于自动获得用户写入授权。

## 5. 失败处理

- major 不兼容：停止并报告 incompatible_schema_version。
- 缺必填字段或 provenance：停止消费，不凭聊天补齐为事实。
- completed_stages 证据不足：新增 unknown，保留原状态；只补最小缺口。
- 相同 idempotency_key 已处理：复用现有草稿/文档，不重复写入。
- 上游事实与官方来源冲突：source coverage 标记 conflicting，完备性声明暂停。
