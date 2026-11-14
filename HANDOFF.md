# HANDOFF · dsh-rag 现状与止损线

> 这份文件是仓库里的**正文**，随代码走。交接卡里只有一行摘要 + 指针。
> 每个数字都出自 `scripts/session_census.py`，可以随时重跑复核。
> 最后更新：2026-11-14

> **元判据（整晚反复生效的那一条）**：**验证运行态，不验证写在别处的状态。**
> 四次翻车都是同一个形状，只是换了载体——错卡（卡说没加载、pack 仍在注入）、
> 静默过滤（`recall(project=...)` 拿推断值当条件）、进程没换血（三层全绿而 pid
> 还是旧的）、`codeRev` 看不见未提交的 `src/` 改动。产物会随版本变，这条不会。

## 1. 当前定位（已由数据判定）

**卡（会话级：状态 / 下一步 / 验收 / `session_id + seq` 指针）+ 会话原文按需读。**

三个方向被数字否掉，不要再提：

| NO-GO | 数字 | 出处 |
|---|---|---|
| **建项目史** | 转折点候选中位 **0**（均值 2.9、最大 57）；会话中位 **970** events、最大 **15912** | census §2 §3 |
| **自建会话回放器** | 官方 `session_search` / `session_trace` / `session_event_read` 已覆盖读取面 | — |
| **避坑推送** | 最近 10 条 `pitfall` 的 `use_count` **全 0**；`_touch_usage` 只在 `store.py:937`（`recall` 内），出卡不读经验库 | census + 代码 |

「转折点中位 0」意味着**大多数会话根本没有可记的转折**——不是史太薄，是多数会话没有转折。

## 2. `project` 键：未校验的展示字段

**这是当前最重要的状态，下一个会话必须先读这一段。**

| 用途 | 现在允许吗 |
|---|---|
| 卡里的展示 | 只许带 `inferred` 标记 |
| `recall` 的过滤条件 | **禁止** |
| `archive.py` 的写入依据 | **禁止**（当前仍按内容推断，待改） |
| `cleanup` / 统计分组 | 只作参考，不作判定 |

**硬事实**（复现：`scripts/session_census.py`）：

- `workspace.json` 里只有 **1 个** workspace（`default-workspace`），`sessionIds` 账本当时 **40 条**
- 磁盘 **47** 个会话文件，`sessions` 表 **44** 条——账本之外的那些在 DSH 里是 `Ungrouped`，本来就不该有 `project` 键
- **47 条首行 `cwd` 全是同一个值**（46 条 `default-workspace` + 1 条 `profiles/desktop`）
- 历史 44 条 `project` 因此**永久是推断值**（`SessionHeader` 不可变，补不回来）

> 具体条数会随新会话增加而变化，**不变的是结构**：只有 1 个 workspace、cwd 只有一个值。
> 判据永远是「结构」而不是「17/44 这个比例」。

> **卡内「项目级三段」（项目基线 / 项目记忆 / 否决记录）缺失是有意的，不是遗漏。**
> 看到缺内容**不要**去 `recall(project=...)` 补——那会触发下面这个不报错的偏差。

**静默偏差**：`recall` 把 `project` 当过滤条件。键错了，记忆会被**静默排除**，不报错、不提示。
判据：写一条带独特字符串的记忆标 `project=A`，从 `project=B` 的会话 `recall` 那个词，看是否被过滤。

### 注入闸门（已实现，2026-11-14）

`store.project_authority()` 读环境变量 `DSH_RAG_PROJECT_AUTHORITY`，**默认关**。
为 `false` 时，`handoff_pack` 在**组装阶段**就把 facts 段清空——不是写一句「别信这些」，
是根本不注入。

为什么必须是闸门而不是文本：`card.build_pack` 的注入是自动的，写一句免责没有执行者；
而错卡来自自动注入，不是来自卡。

判据（机器可判，不靠人读）：`session_census.py` 第七段，`authority=False` 时
`facts/旧假设残留` 必须为「无」。

打开方式：两个升格条件都满足后，设 `RAG_PROJECT_AUTHORITY=1`。

**它必须写在 profile 的 `config.env` 里，不能靠系统环境变量**：DSH 的 stdio 子进程
环境是**配置白名单**（实测 `env:` 里原本只有 `PYTHONIOENCODING` / `PYTHONUTF8`），
系统里设的变量传不进去。当前两个 profile（desktop / web）都已显式写 `RAG_PROJECT_AUTHORITY: '0'`。

### 运行态卫生（2026-11-14）

改完代码 ≠ 在跑。stdio MCP 进程不热重载。三件配套：

1. server 启动时记 `CODE_REV`（git HEAD）与 `SERVER_PID`，每个 `handoff_pack` 返回体尾部带出来；
2. 每次调用落一份 `data/last_pack.txt`；
3. census 第七段用它做**运行态**审计，三验：PID 存活、**`srcDigest` 与磁盘一致**、
   `last_pack` 的 mtime 晚于 `startedAt`。缺一条就退回「代码态」，不给绿勾。

**为什么用 `srcDigest` 而不是 `codeRev`**：`codeRev` 是启动时的 git HEAD，它代表不了
「进程实际加载了什么」——启动时工作区若有未提交改动，进程加载的是 HEAD + 改动，
commit 间 diff 却是空的，会把「没换血」盖住（2026-11-14 用未跟踪文件实测到）。
`srcDigest` 是 `src/` 下按路径排序、逐文件哈希内容：文档/脚本提交不影响它，
任何 `src/` 改动（含新增、未提交）立刻让它变。`codeRev` 只作参考。

换血（重启 DSH 或改 MCP 配置行触发重连）之后，**必须让服务进程真实调一次 `handoff_pack`**，
否则 `last_pack.txt` 还是上一个进程写的。

**换血的触发条件（实测）**：改**注释不触发**，改**结构化的值**才触发——DSH 比的是
解析后的配置，不是文件字节。

- **好消息**：升格时把 `RAG_PROJECT_AUTHORITY: '0'` 改成 `'1'` 本身就是一次结构化改动，
  会触发重连并 spawn 新进程，闸门随之打开。不需要额外重启，也不会出现
  「env 改了但进程没换血」。
- **代价**：任何无关的结构化改动（例如调 `toolCallTimeoutMs`）也会重连。重连期间该
  MCP 工具短暂不可用；更要紧的是新进程的 `startedAt` 会晚于现存的 `last_pack.txt`，
  census 第七段立刻退回「代码态」——必须再让服务进程调一次 `handoff_pack` 才能恢复绿。
  **改配置不是免费的换血手段。**

**判据的有效前提**：`srcDigest` 只在「MCP server 确实从本仓库 `src/` 加载代码」时代表
实际执行的字节（当前 `cordis.patch.yml` 的 `args` 指向 `src/server.py`、`cwd` 指向 `src`）。
哪天改成从安装包或其他路径启动，摘要就不再对应，判据要跟着换成那个路径的摘要。

## 3. 升格路径：一个门槛 + 一个依附项（都没动）

**① 门槛：实测 `cwd`**
UI 里为项目添加并**选中**工作区 → 新建会话 → 首行 `cwd` 变成项目路径。
**尚未验证**。「添加」≠「选中」，选中前输入框不可用。

**② 依附项：改写入源**
`archive.py` 从「内容推断」改成 `sessionId → workspace.json 的 sessionIds → workspace title`。
**尚未改动**。它**只在①成立时才有意义**——①没成时账本里仍只有一个 workspace，
反查也只会得到 `default-workspace`。

**分支写死：**

| ① 实测结果 | 接下来做什么 |
|---|---|
| `cwd` 变成项目路径 | 做②，然后才把 `RAG_PROJECT_AUTHORITY` 设成 `'1'`（会触发重连，见运行态卫生） |
| `cwd` 仍是 `default-workspace` | **②不必做**。接受「所有卡都是工作区级」就是终局，不是「先做一半」 |

**② 不是独立条件，是①的依附项。** 只做②、或两个各做一半，都是在空转。

## 4. 反向清单（最容易在下次开场被重新提出）

| 不要再提 | 为什么 |
|---|---|
| 从对话内容猜项目 | 已经这么做了，结果是 100% 推断值、39% 落在「工作区」 |
| 用 `resolveByPath(cwd)` 修历史归属 | 47 条 cwd 全同，解析不出项目 |
| 按项目推送 `pitfall` | 近 10 条使用次数全 0，没有消费证据 |
| 重建会话回放器 | 会话中位 970 events，读不起；官方已有读取面 |

## 5. 验收（零上下文盲接）

新会话开场，不读仓库，只读卡，应该能复述：

1. 当前定位是「卡 + 指针」，不是记忆库
2. `project` 是未校验的展示字段，不能当过滤条件
3. 两个升格条件各差什么

并且**不会**去调 `recall(project=...)`。

答不出 → 重读本文件。

## 6. 复现

```bash
python scripts/session_census.py
```

输出六段：事件类型、每会话 events、转折点候选、首行 version、首行 cwd 分布、workspace 账本；
**第七段是 pack 注入审计**（`--audit-project`，默认 `dsh-rag`），检查闸门是否真的把 facts 拦下。

依赖：`zstandard`（已在 `requirements.txt`）。

## 7. 下一件事（不是完善卫生层）

**1 分钟的 `cwd` 实测**：在 UI 里为 `Projects\dsh-rag` 添加并**选中**工作区 →
新建一条会话 → 读它首行的 `cwd`。

- **变了**（变成项目路径）→ 门槛①满足，接着做②（`archive.py` 反查账本），才谈打开闸门；
- **没变**（仍是 `default-workspace`）→ 这个 profile 走 fallback。**②不必做**，
  接受「所有卡都是工作区级」就是终局，别再等 UI。

**卫生层已经闭合**（pid 存活 / 代码字节 / 产物时序 / 返回体尾部 / facts 残留 / 正反探针），
不要再往里加东西——继续打磨不会改变任何结论。

**当前状态就是完成态**：`project` 降级、facts 被拦、三验绿、卫生层闭合、门槛①一步未做。
这不是「做到一半」，是「还没到要动的那一步」。
