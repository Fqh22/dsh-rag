# 日常运维

## 会话交接与归档

开场读 `handoff_pack`，收尾带最新版本写 `checkpoint_put`。手工看板由项目维护者编辑。MCP 不可用时，按 [离线发布](tools.md#离线发布) 更新托管看板。

DSH 会话归档会从本地日志提取摘要，生成可审阅的状态草稿。有 `compact-checkpoint` 时，归档可复用 DSH 已生成的压缩摘要。用 `checkpoint_get` 查看草稿，确认后再调用 `checkpoint_promote`。可通过 `archive_sessions` 手动扫描，或使用 [归档守护](install.md#会话归档) 定期扫描。

```bash
python src/cli.py doctor
python src/cli.py cache --limit 20
python src/cli.py relay --limit 100
python src/cli.py ingest --dry-run
```

`doctor` 检查数据库结构、索引和会话相关状态。`cache` 汇总上下文缓存与压缩指标，`relay` 查看会话续接指标。`ingest` 可把项目变更记录增量导入记忆库。

## 清理、备份与恢复

```bash
python src/cli.py cleanup
python src/cli.py cleanup --apply
python src/cli.py restore --id 123
```

先审阅清理计划，确认后执行软归档。需要永久清除时，先备份并复核 `cleanup --help` 或 `prune --help` 所列选项。删除项目目录后，仍带记忆的项目会标记为孤儿，记录保留在库中。

备份包括 SQLite、一并使用的项目看板和导出目录。服务使用 SQLite WAL。运行中用 SQLite 的在线备份命令或 API 取一致快照，或先停掉写入进程后做文件级备份。项目看板可用自己的 Git 历史或独立备份保存。恢复前先保留现有库，恢复后运行 `doctor` 和一次实际读取。

## 向量索引

```bash
python scripts/backfill_vectors.py
python scripts/reembed.py
```

`backfill_vectors.py` 补当前模型缺失的向量。`reembed.py` 用当前配置重算，并清理不再使用的模型向量。切换模型或维度前先阅读脚本说明、备份数据库并估算调用量。智谱后端会发送待向量化文本，见 [环境变量与隐私](install.md#环境变量与隐私)。

## 升级与回滚

升级前备份数据库、看板和 DSH profile。更新代码和虚拟环境依赖后，由维护者重启实际在运行的 stdio 或 HTTP 进程。用 `handoff_pack` 返回的进程信息核对加载结果，再运行 `doctor`。归档守护单独启动时也要检查其运行版本。

回滚时先停掉写入进程，恢复配套的代码、数据库和配置版本，再重启并检查。发生数据库迁移时使用升级前快照，确保数据格式与回退代码匹配。面板版本按 DSH profile 的依赖管理方式回退。
