# 飞书发布工作流

只使用官方 `lark-cli`。把项目观测与飞书写入分成两个阶段：先完成有证据支撑的报告草稿，再修改飞书内容。进入本流程前先检查 write_owner：组合模式由 lark-build-and-audit-learning-materials 唯一写入，本 Skill 必须停止在机器交接工件，不能创建或更新第二篇文档。

## 1. 写入前检查

1. 确认 `lark-cli` 可用。
2. 执行 `lark-cli auth status --json --verify`，禁止输出密钥。
3. 访问个人云文档和知识库时显式使用 `--as user`。
4. 认证或 Scope 失败时，读取 `lark-cli skills read lark-shared` 并遵循拆分授权流程。
5. 操作文档前，读取 `lark-cli skills read lark-doc` 及其路由到的参考文件。
6. 目标为知识库 URL/token 或知识库父节点时，同时读取 `lark-cli skills read lark-wiki`，并使用相同用户身份解析目标。

## 2. 确定目标位置

按以下优先级选择：

1. 用户提供已有文档 URL/token → 原地更新。
2. 用户提供明确的文件夹或知识库父节点 URL/token → 解析后使用 `--parent-token` 在该节点下创建。
3. 用户未提供目标位置 → 使用 `--parent-position my_library` 创建到个人文档库。

禁止猜测知识库数字 `space_id`、节点 token、文件夹 token 或文档 token。禁止静默移动或重组现有资源。

## 3. 确认写入授权

- write_owner.skill 不是 lark-observe-project 时，本 Skill 不得写入；none 表示只读，lark-build-and-audit-learning-materials 表示只交接。
- 用户显式调用 `$lark-observe-project`，或明确要求把观测结果写入/发布到飞书，视为授权创建一篇报告。
- 用户明确要求更新其提供的文档，视为授权原地更新该文档。
- Skill 隐式触发且用户没有提飞书输出时，展示拟定标题和目标位置，并在首次写入前取得确认。
- 删除、移动、权限、所有权等新增高风险操作始终需要单独明确授权。

## 4. 创作文档

完整遵循飞书文档创作工作流：

```powershell
lark-cli.cmd skills read lark-doc references/lark-doc-create-workflow.md
```

使用 `presentation_mode: rich`，因为项目观测报告需要飞书原生表格和由信息关系驱动的画板。在 Presentation Decision 中只列真正需要的可视化块，并为每个块写清用途。

优先使用富文本 DocxXML。通过 `docs +script --command init-draft` 初始化草稿，只在命令返回的独占工作目录中写入；使用 `docs +script --command parse` 校验，并始终使用相对 `@./...` 路径。

使用画板前读取：

```powershell
lark-cli.cmd skills read lark-doc references/lark-doc-whiteboard.md
```

使用通过校验的发布候选稿创建新报告：

```powershell
lark-cli.cmd docs +create --as user --doc-format xml --content "@./<draft_path>" --parent-position my_library --format json
```

只有在目标明确且已解析时，才把 `--parent-position my_library` 替换为 `--parent-token <token>`。

更新已有报告时，先读取 Update 工作流并获取现有文档。优先使用针对具体内容块的更新；只有用户确实要求完全替换，且已回查确认目标文档时，才使用 overwrite。

## 5. 验证发布结果

只有同时满足以下条件才算成功：

- 命令退出码为 0，且 JSON 中 `ok: true`。
- 返回结果包含预期文档 URL/token。
- `warnings` 为空，或每条 warning 都已修复/说明。
- 使用 `docs +fetch --as user --detail with-ids` 回查标题和主要章节。
- 预期的原生表格和画板内容块真实存在。

局部资源失败时，使用飞书 Update 工作流修复刚创建的原文档。禁止为了重试局部失败而再创建一篇文档。

## 6. 清理与交付

严格按照文档创作工作流清理它创建的独占工作目录。禁止删除用户源码或使用宽泛通配符。

返回文档 URL、创建或更新状态、实际观测的项目根目录、验证深度和未解决的证据缺口。禁止输出 App Secret、Access Token 或原始凭据文件。
