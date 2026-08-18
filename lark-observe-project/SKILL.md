---
name: lark-observe-project
description: 系统观测不熟悉的软件、游戏、数据、嵌入式、基础设施或多仓库项目，产出可验证的项目事实、证据账本、项目形态、纵向切片、状态/数据所有权和验证边界；当用户要求了解、接手、梳理、解释、审计、逆向分析或记录项目时使用。可独立生成项目观测报告，也可作为 lark-build-and-audit-learning-materials 的上游：组合模式只交付 observe.handoff/1.x 机器工件并由后者唯一负责学习资料和飞书写入；不要用本 Skill 替代教材式知识建模，也不要在组合模式重复创建飞书文档。
---

# 项目观测

先建立有证据的项目模型，再决定是独立报告，还是把机器交接工件交给下游学习资料 Skill。不得把目录、README 或依赖清单冒充执行链路。

## 模式与边界

- 独立观测：完成事实、证据、切片和报告；只有用户明确授权发布时，本 Skill 才是飞书写入所有者。
- 组合观测：本 Skill 是事实层生产者，lark-build-and-audit-learning-materials 是知识建模和唯一飞书写入所有者。
- 只读观测：write_owner 仍明确记录为 none；禁止创建或修改飞书文档。
- 两个 Skill 可并行执行互不依赖的只读研究，但必须由一个明确所有者汇总；禁止两个角色各自发布同一成果。

## 按需读取

1. 任何观测先读 references/observation-framework.md。
2. 识别项目形态后，只读 references/project-shapes 中的一个主形态和必要叠加形态。
3. 选择纵向切片前读 references/slice-selection.md。
4. 组合或机器交接时读 references/composition-contract.md。
5. 独立报告起草时读 references/report-contract.md；选择图时读 references/visualization-rules.md。
6. 只有本 Skill 拥有写入权且即将操作飞书时，才读 references/lark-publishing.md。

## 工作流

### 1. 建立只读基线

确认根目录、仓库集合、版本、工作区状态、目标读者、排除范围和允许的验证深度。遵循仓库说明并保护用户改动。未经授权不安装依赖、不启动服务、不改配置、不迁移数据。

### 2. 路由项目形态

选择一个 primary shape；跨仓库、设备或基础设施等特征作为 overlays。使用项目真实入口、状态所有权和风险验证路由，不能用目录名或技术栈标签代替形态判断。产出符合机器契约的 project_shape。

### 3. 建立候选切片清单

先列候选，再按用户价值、核心状态/数据变化、跨模块代表性、失败/重试/恢复风险、外部集成风险、变更频率和证据可达性评分。通常选择 1–3 条，覆盖主要价值与最高风险；保留重要未选切片及理由。产出符合机器契约的 selected_slices。

### 4. 从入口追到可见结果

对每条切片追踪触发者、真实入口、校验/编排、领域行为、状态变化、外部边界、结果和失败恢复。记录模块职责、依赖方向、数据契约和唯一权威写入者。

### 5. 维护证据账本

只使用以下状态：verified、implemented_not_runtime_verified、documented_claim、inferred、unknown_or_blocked。每个高影响结论关联稳定定位器或命令结果；README、依赖存在、单测通过和进程启动都不能单独证明端到端可用。

### 6. 产出与续作

每次观测都生成可恢复的阶段状态、unknowns、validation 和 next_actions。组合模式必须生成 observe.handoff/1.x 工件，使用 scripts/validate_observation_artifact.py 校验，并把 completed_stages 明确传给下游，防止重复调查。

### 7. 独立报告或交接

- 独立报告按 report-contract 组织事实、证据和阅读路径；获授权后才按 lark-publishing 写入。
- 组合模式只交付工件和必要草稿引用，不创建第二篇飞书文档。下游若认为证据不足，只补 unknowns 指向的缺口，不重做 completed_stages。

## 完成门槛

- 主形态与叠加形态有证据，切片不是 README 摘要。
- 选中 1–3 条切片或解释偏离原因，且覆盖主要价值和最高风险。
- 状态/数据所有权、外部边界、验证深度和未知项清晰。
- 机器工件通过 Schema 与语义校验；schema major 不兼容时停止消费。
- 组合模式只有一个飞书写入所有者；只读模式没有外部写入。
- 最终区分已实现且已验证、已实现未真实验证、文档声明、推断、未知或受阻。
