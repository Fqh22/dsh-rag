# dsh-rag 贡献约定

- 从 [README](README.md) 了解入口。接手前用 `git status -sb` 检查分支和工作树，保留已有改动。[HANDOFF.md](HANDOFF.md) 记录项目研究与交接背景。
- 测试使用临时数据库、项目根和交接导出目录。按 [开发指南](docs/dev.md) 隔离归档状态，使用 `DSH_RAG_EMBED=off`，避免连接生产数据库或改动正在运行的 DSH 配置。
- 最小检查为 `python -B scripts/selftest_projects.py`。改动涉及存储、归档、MCP 或面板时，运行对应的离线自测。Windows 控制台可设置 `PYTHONIOENCODING=utf-8`。
- 发布交接正文前，审阅项目路径、会话指针和数据披露范围，保留已有手工看板。
