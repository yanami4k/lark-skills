# 纵向切片选择规范

## 目录

1. 候选清单
2. 评分规则
3. 选择与拒绝
4. 证据与停止条件

## 1. 候选清单

先枚举候选，后选择。每个候选记录：slice_id、name、slice_type、selection_status、entry、expected_endpoint、key_states、evidence_targets、criteria_scores、total_score、priority、rationale 和 rejection_reason。

slice_type 至少区分：

- primary_value：主要用户价值正常链路；
- failure_recovery：失败、重试、回滚或恢复；
- external_integration：跨服务、设备、Provider 或协议；
- stateful_lifecycle：关键实体状态机或资源生命周期；
- operator_workflow：部署、迁移、观测或人工恢复；
- compatibility_upgrade：版本迁移或兼容边界。

## 2. 评分规则

每项 1–5 分，total_score 为七项之和，不隐藏权重：

| 维度 | 5 分含义 | 1 分含义 |
|---|---|---|
| user_value | 直接承载项目主要结果 | 仅外围便利 |
| core_state_change | 改变权威状态或核心数据 | 基本无状态变化 |
| cross_module_representativeness | 穿过关键职责边界 | 局限于单点工具 |
| failure_recovery_risk | 失败会破坏一致性且需恢复 | 失败局部且可直接重试 |
| external_integration_risk | 跨不受控系统/设备/协议 | 完全进程内 |
| change_frequency | 高频修改且容易回归 | 稳定且很少变更 |
| evidence_reachability | 入口、状态和结果均可定位 | 证据严重缺失 |

评分只是排序控制面。高价值高风险但证据不可达的候选可入选，并把缺口写入 unknowns；不能因容易证明而偏向 README 或浅表入口。

## 3. 选择与拒绝

通常选择 1–3 条：至少一条 primary_value，至少一条覆盖最高失败/外部风险；同一条可同时满足。优先形成互补切片类型，不选三条近似 happy path。

偏离 1–3 条时必须写 selection_deviation_reason。每个重要未选候选保留 selection_status = rejected 或 deferred，并写具体理由，例如证据受阻、与已选切片高度重叠、超出授权范围；禁止用“优先级低”作为唯一理由。

## 4. 证据与停止条件

每条选中切片必须从真实入口追到可见结果，记录关键状态、权威所有者、外部边界、失败/恢复和证据定位器。只有 README、目录或技术栈描述时，切片不合格。通常在选中切片覆盖主要价值与最高风险、且新增文件不再改变所有权模型时停止扩张。
