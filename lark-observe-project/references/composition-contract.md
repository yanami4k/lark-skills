# 组合与机器交接契约

## 目录

1. 角色和唯一所有权
2. 工件版本与兼容性
3. 阶段恢复和去重
4. 消费者规则
5. 校验与错误语义

## 1. 角色和唯一所有权

lark-observe-project 负责项目事实、证据账本、项目形态、候选/选中切片、状态与数据所有权、运行验证边界。lark-build-and-audit-learning-materials 负责知识模型、概念权重、教材结构、正文和最终飞书写入。

组合模式必须满足：

- producer_skill 为 lark-observe-project；
- write_owner.skill 为 lark-build-and-audit-learning-materials；
- write_owner.target 为 lark_document；
- lark-observe-project 不创建重复报告；
- 独立只读任务使用 write_owner.skill = none；
- 独立观测报告只有在用户明确授权时才使用 write_owner.skill = lark-observe-project。

并行只读阶段允许分别查项目事实和官方知识来源，但聚合者必须写进 next_actions.owner。任何可变外部状态只有 write_owner 可以修改。

## 2. 工件版本与兼容性

唯一规范 Schema 是 references/schemas/observation-artifacts-v1.schema.json。最小合法交接见 references/examples/observation-handoff.min.json。schema_version 使用 observe.handoff/MAJOR.MINOR：

- 同一 major 的新增可选字段向后兼容；消费者忽略未知字段但保留原工件。
- major 不同视为不兼容，返回 incompatible_schema_version 并停止。
- 生产者不得删除当前 major 的必填字段或改变枚举含义。
- 下游只声明接受范围，不复制 Schema。

名称迁移兼容：新工件使用 lark-observe-project 和 lark-build-and-audit-learning-materials。observe-project 与 lark-expand-learning-materials 只作为 observe.handoff/1.x 的旧机器标识继续被 Schema 接受，不再作为 Codex 调用名。

## 3. 阶段恢复和去重

artifact_id 标识一次不可变工件；task_id 关联一次用户任务；idempotency_key 由 scope、版本、选中切片和目标读者的稳定表示计算或稳定命名。相同 idempotency_key 不能产生重复写入。

completed_stages 是已经有充分证据的阶段；unknowns 是待补证问题；validation 记录静态、测试、运行和外部验证边界；next_actions 指定 owner、动作和依赖。消费者从 resume.next_stage 继续，只处理 unknowns 和未完成 next_actions。

## 4. 消费者规则

lark-build-and-audit-learning-materials：

1. 先校验 Schema、producer_skill、write_owner 和 accepted major。
2. 使用 completed_stages，禁止重做已充分完成的项目调查。
3. 把 selected_slices 和 evidence_ledger 映射到概念/章节；不足项加入 unknowns。
4. 保留 artifact_references 和证据状态，不能把推断升级成已验证。
5. 只有自己是 write_owner 时才执行飞书写入。

## 5. 校验与错误语义

运行：python scripts/validate_observation_artifact.py <artifact.json> --kind handoff --json

退出码：0 合法；1 Schema 或领域规则错误；2 文件、编码或 JSON 解析失败；3 与 --seen-index 中 artifact_id 或 idempotency_key 重复。错误包含 code、path、message，不只返回布尔值。

Schema 校验是结构下限；它不能证明事实正确、切片有代表性或运行验证已经完成。
