# Lark安全写入与验收流程

## 目录

1. 工具优先级
2. 只读检查
3. 写入策略
4. 中文与编码
5. 失败恢复
6. 验收

## 1. 工具优先级

1. 先检查并优先使用 Lark CLI。
2. 使用 Lark CLI 获取知识库树、读取带块 ID 的 DocxXML、移动块和更新文档。
3. 使用浏览器完成登录、授权和最终视觉验收。
4. 只有 Lark CLI 不可用、未授权或缺少必要能力时，才使用浏览器编辑；切换前说明原因。

命令参数可能随版本变化。执行前读取当前 Lark CLI 帮助或对应命令文档，不凭记忆猜测参数。

## 2. 只读检查

写入前：

- 确认目标知识库、节点和文档 token；
- 获取完整目录树；
- 以 `xml` 和 `with-ids` 读取目标文档；
- 记录标题层级、目标父章节、现有资源块和官方资料区；
- 保存章节归位表；
- 保存完整 concept inventory、source coverage、权重、认知责任、篇幅复审区间和可视化决策；
- 修改/扩写时保存 before.xml 与 change manifest；
- 确认用户授权的修改范围。

不要用浏览器复制出的局部文本代替带 ID 的完整文档结构。

## 3. 写入策略

按风险从低到高选择：

1. 移动现有块到正确父章节；
2. 局部替换明确范围的块；
3. 在准确锚点后插入新块；
4. 只有文档很短、无复杂资源且能完整恢复时才整篇覆盖。

白板、表格、代码块、链接和嵌套列表可能包含内部对象。移动完整块通常比重新生成更安全。

每次更新都检查：

- 顶层 `ok`；
- 实际结果是否为成功；
- `warnings` 是否为空；
- revision或文档状态是否发生预期变化。

## 4. 中文与编码

- DocxXML和中间稿使用UTF-8文件。
- 中文XML通过相对文件引用（例如 `@./draft.xml`）交给Lark CLI。
- 不通过PowerShell管道、`Get-Content`、标准输入或大型命令行内联字符串传递中文DocxXML。
- PowerShell 5脚本包含中文时保存为UTF-8 BOM。
- PowerShell写XML时显式指定UTF-8编码。
- 不混用系统默认ANSI编码和UTF-8。

这些规则防止中文先在本地调用链中变成问号，再被正常写入飞书。

## 5. 失败恢复

Lark更新失败或文档引擎返回临时错误时：

1. 停止当前批次；
2. 重新读取目标文档；
3. 判断哪些块已成功移动或写入；
4. 为未完成部分建立恢复列表；
5. 只重试未完成块；
6. 再次读取并验证最终结构。

不要假设失败意味着所有操作均未生效，也不要不检查就整批重跑。

需要回滚时使用文档历史版本对应的`history_version_id`，不要把普通`revision_id`当作历史版本ID。回滚后再次读取正文确认。

## 6. 验收

### 6.1 结构验收

使用带ID的最新DocxXML检查：

- 目标章节和块顺序；
- 标题层级；
- 末尾补充标记；
- 乱码；
- 重复官方链接；
- 图、表、代码块和链接数量是否异常变化。

可运行：

```powershell
python scripts/audit_docxxml.py .\latest.xml --role core --concept-plan .\concept-inventory.json --source-coverage .\source-coverage.json --require-visual --require-engineering --json
python scripts/audit_docxxml.py .\latest.xml --role core --concept-plan .\concept-inventory.json --source-coverage .\source-coverage.json --before .\before.xml --change-manifest .\change-manifest.json --json
```

第一条适用于创建/只读审计，第二条适用于更新/扩写。旧 v2 concept plan 和旧命令仍兼容。新审计还会检查来源闭合、facet 定位、primary source、视觉邻接/走读、重复文本、块 ID 保留、计划/意外删除、移动、资源与官方链接损失；目标篇幅偏离只生成复审警告。它不能替代语义审计。

### 6.2 视觉验收

使用已登录浏览器打开实际飞书页面，检查：

- 左侧知识库目录；
- 文档内目录与编号；
- 新内容所在父章节；
- 白板、表格、代码块和链接渲染；
- 中文字体、乱码、截断和异常空白；
- 最长章节的阅读节奏。

视觉抽样不能替代结构审计，结构审计也不能替代浏览器渲染检查。
