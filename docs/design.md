# 设计与数据结构

## 读写链路

| 组件 | 职责 |
| --- | --- |
| `src/server.py` | 共用工具分派的 stdio 和无状态 HTTP MCP 服务 |
| `src/cli.py` | 本地命令行、离线看板发布，以及面板调用入口 |
| `src/store.py`、`src/schema.py` | SQLite 存储、结构版本、检索和记忆生命周期 |
| `src/projects.py` | 项目名解析、交接路径、版本检查与文件锁 |
| `src/card.py` | 渲染结构化状态与分层上下文包 |
| `src/archive.py`、`scripts/watch_archive.py` | 提取 DSH 会话摘要和交接草稿，按需或定期归档 |
| `plugin/` | 可选 DSH 面板与开场指针 |

对于有项目目录的工作，项目根 `HANDOFF.md` 是已发布的状态。`handoff_get` 先读文件，再回退到 SQLite 的交接记录。`handoff_pack` 同样优先使用文件正文，再用库中卡片与 checkpoint 组装；`checkpoint_get` 专门读取库里的结构化字段和草稿。无项目目录时，SQLite 记录提供读取来源，文件导出保存在 `DSH_RAG_HANDOFFS_ROOT`。

结构化写入先检查现有托管文件版本，随后入库、渲染并原子替换看板。MCP 和离线发布共用按看板路径派生的文件锁，参与者需要使用同一个数据目录。手工文件保留原样，发布状态单独报告。离线发布只更新 Markdown，其后首次结构化写入从提交的字段重新建立状态。

## 项目归属

`DSH_RAG_PROJECTS_ROOT` 默认是仓库父目录。项目目录用于解析已命名项目及定位看板，名称匹配可参考真实目录、登记簿、历史记忆和可选的 `data/project-aliases.json`。移除项目目录后已有记忆保留，可通过项目列表定位孤儿记录。

DSH 会话归档当前可能从内容推断 `project`。这个字段的可信度取决于会话来源。未校验时，开场包省略按项目自动注入的长期事实，检索时宜省略项目过滤。库支持显式打开归属开关，团队应先确认归档结果具备可信归属。实测背景见 [项目交接记录](../HANDOFF.md)。

## SQLite 数据模型

| 表或索引 | 内容 |
| --- | --- |
| `meta` | 数据库结构版本等元数据 |
| `projects` | 项目名、目录记录和归档标记 |
| `memories` | 交接、checkpoint、决策、事实、待办、会话摘要等 |
| `sessions` | 归档的会话、压缩和接力度量 |
| `vectors` | 按模型记录记忆向量 |
| `memories_fts` | 全文索引，中文采用 bigram |
| `pages`、`chunks` | 长文档目录项与检索段落 |

记忆状态包括 `active`（当前生效）、`superseded`（已被新记录替代）、`draft`（待确认）、`archived`（软归档）。交接和 checkpoint 可保留旧版本以便追溯。

## 上下文包

包的文本按稳定度从高到低排列。可信项目的长期事实按 ID 升序输出，状态和续接提示靠后。是否能复用提示缓存取决于客户端、模型服务与输入前缀是否一致。接口细节见 [上下文包格式](pack-format.md)。
