# Lark Skills

一组面向飞书（Lark）项目观测与学习资料建设的 Agent Skills。两个 Skill 可以单独使用，也可以通过版本化交接工件组合使用。

## 包含的 Skill

### `lark-observe-project`

系统观测不熟悉的软件、游戏、数据、嵌入式、基础设施或多仓库项目，产出可验证的项目事实、证据账本、项目形态、纵向切片、状态与数据所有权以及验证边界。

适合以下任务：

- 接手或梳理陌生项目；
- 审计项目的真实执行链路；
- 区分已验证、仅实现、文档声明、推断和未知项；
- 为学习资料建设生成 `observe.handoff/1.x` 交接工件。

### `lark-build-and-audit-learning-materials`

创建、审计、原位修改、重组或增量扩写飞书学习资料。它以有界完备性、来源覆盖、概念权重、结构审计和视觉验收为核心，并负责组合模式中的唯一飞书写入。

适合以下任务：

- 从零创建学习资料；
- 只读审计知识完备性、详细性和可读性；
- 原位修改或重组现有飞书文档；
- 消费项目观测工件，把项目事实转化为可学习资料。

## 两者如何配合

```text
项目代码与运行证据
        │
        ▼
lark-observe-project
        │  observe.handoff/1.x
        ▼
lark-build-and-audit-learning-materials
        │
        ▼
飞书学习资料与验收结果
```

组合模式遵循两个原则：

1. 上游只负责项目事实、证据和未知项，不重复建设教材；
2. 下游复用已经完成的观测阶段，并作为唯一的飞书文档写入者。

## 安装到 Codex

先克隆仓库：

```powershell
git clone https://github.com/yanami4k/lark-skills.git yanami4k-lark-skills
```

Windows PowerShell：

```powershell
Copy-Item -Recurse -Force .\yanami4k-lark-skills\lark-observe-project "$env:USERPROFILE\.codex\skills\"
Copy-Item -Recurse -Force .\yanami4k-lark-skills\lark-build-and-audit-learning-materials "$env:USERPROFILE\.codex\skills\"
```

macOS 或 Linux：

```bash
mkdir -p ~/.codex/skills
cp -R ./yanami4k-lark-skills/lark-observe-project ~/.codex/skills/
cp -R ./yanami4k-lark-skills/lark-build-and-audit-learning-materials ~/.codex/skills/
```

复制完成后重新启动 Codex，或开启一个新任务，让 Skill 元数据重新加载。

## 使用示例

```text
使用 $lark-observe-project 只读观测这个项目，找出三条最关键的纵向切片和证据缺口。
```

```text
使用 $lark-build-and-audit-learning-materials 审计这篇飞书教材的知识完备性、详细性和可读性，只读，不修改。
```

```text
先用 $lark-observe-project 生成项目观测交接工件，再交给
$lark-build-and-audit-learning-materials 建设学习资料，由后者唯一写入飞书。
```

## 环境与依赖

- Skill 本体由 Markdown、JSON Schema 和 Python 脚本组成；
- 校验脚本仅使用 Python 标准库，建议使用 Python 3.10 或更高版本；
- 只读观测和网页资料审计不依赖 Lark CLI；
- 创建或更新飞书文档时，需要可用且已授权的 Lark CLI；
- 中文正文写入飞书时应保存为 UTF-8 XML，并通过文件参数交给 Lark CLI。

## 本地验证

```powershell
$env:PYTHONUTF8 = "1"
python -m unittest discover -s .\lark-observe-project\tests -p "test_*.py" -v
python -m unittest discover -s .\lark-build-and-audit-learning-materials\tests -p "test_*.py" -v
```

## 目录结构

```text
.
├── lark-observe-project/
│   ├── SKILL.md
│   ├── agents/
│   ├── references/
│   ├── scripts/
│   └── tests/
└── lark-build-and-audit-learning-materials/
    ├── SKILL.md
    ├── agents/
    ├── references/
    ├── scripts/
    └── tests/
```

## 说明

这两个 Skill 的流程规范本身并不限定只能由 Codex 使用；其他支持 Markdown Skill、工具调用和目录资源加载的 Agent 也可以适配。`agents/openai.yaml` 是 Codex 的界面元数据，不影响核心工作流内容。
