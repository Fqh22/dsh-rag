"""会话事件普查：一次输出判定「该不该建项目史」的六个数字。

只读 DSH 的 session 文件（zstd JSONL），不改任何东西。

用法：
    python scripts/session_census.py
    python scripts/session_census.py --sessions "$DSH_HOME/sessions"

为什么留着这个脚本：HANDOFF.md 里的每个数字都出自它。没有它，
下一个会话只能重新论证一遍「转折点到底有多少」。
"""
from __future__ import annotations

import argparse
import collections
import json
import statistics
from pathlib import Path

try:
    import zstandard as zstd
except ImportError:  # pragma: no cover
    raise SystemExit("需要 zstandard：pip install zstandard")


def read_text(path: Path) -> str:
    if path.suffix == ".zstd" or path.name.endswith(".zstd"):
        with open(path, "rb") as fh:
            dctx = zstd.ZstdDecompressor()
            with dctx.stream_reader(fh) as r:
                return r.read().decode("utf-8", "replace")
    return path.read_text(encoding="utf-8", errors="replace")


def pack_audit(project: str, budget: int = 1200) -> None:
    """第七段：pack 实际注入了什么。闸门是否生效，要有机器判据。"""
    print("\n== 7. pack 注入审计（project=%s）==" % project)
    try:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
        import store as store_mod

        s = store_mod.Store()
        pack = s.handoff_pack(project, budget_tokens=budget)
    except Exception as e:  # noqa: BLE001
        print("  跳过：%s" % e)
        return

    auth = pack.get("projectAuthority")
    print("  projectAuthority = %s" % auth)
    print("  factCount        = %s" % pack.get("factCount"))
    text = pack.get("text") or ""
    hits = [p for p in ("[decision]", "[pitfall]", "[fact]", "[todo]",
                        "目录名为权威", "以 Projects") if p in text]
    print("  facts/旧假设残留 = %s" % ("无" if not hits else ", ".join(hits)))
    if auth:
        print("  判据: authority=True，facts 允许注入")
    else:
        print("  判据: authority=False 时残留必须为「无」，否则闸门没生效")


def main() -> None:
    ap = argparse.ArgumentParser()
    home = Path.home() / ".dsh"
    ap.add_argument("--sessions", default=str(home / "sessions"))
    ap.add_argument("--workspace-json", default=str(home / "storages" / "workspace.json"))
    ap.add_argument("--audit-project", default="dsh-rag",
                    help="第七段审计用的项目名；传空串跳过")
    args = ap.parse_args()

    files = sorted(Path(args.sessions).rglob("session*.jsonl*"))
    types: collections.Counter = collections.Counter()
    versions: collections.Counter = collections.Counter()
    cwds: collections.Counter = collections.Counter()
    per_session: list[int] = []
    turns: list[int] = []
    parse_fail = 0

    for f in files:
        try:
            text = read_text(f)
        except Exception:  # noqa: BLE001
            parse_fail += 1
            continue
        n = cand = 0
        first = True
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except Exception:  # noqa: BLE001
                parse_fail += 1
                continue
            n += 1
            t = str(ev.get("type") or "?")
            types[t] += 1
            if first:
                versions[str(ev.get("version"))] += 1
                cwds[str(ev.get("cwd") or "(无)")] += 1
                first = False
            if t == "assistant/attempt":
                cand += 1
            elif t == "tool/result" and ev.get("error"):
                cand += 1
            elif t == "turn/end":
                r = str(ev.get("reason") or "").lower()
                if r and r != "completed":
                    cand += 1
        per_session.append(n)
        turns.append(cand)

    print("== 1. 事件类型（%d 个文件）==" % len(files))
    for t, n in types.most_common(12):
        print("  %-28s %d" % (t, n))
    for k in ("tool/call", "tool/result", "assistant/attempt", "compaction/summary"):
        print("  [关键] %-20s %s" % (k, types.get(k, 0)))

    if per_session:
        print("\n== 2. 每会话 events ==")
        print("  中位 %d / 均值 %.0f / 最小 %d / 最大 %d" % (
            statistics.median(per_session), statistics.mean(per_session),
            min(per_session), max(per_session)))
        print("  解析失败行/文件: %d" % parse_fail)

    if turns:
        print("\n== 3. 转折点候选 ==")
        print("  中位 %.0f / 均值 %.1f / 最大 %d" % (
            statistics.median(turns), statistics.mean(turns), max(turns)))
        print("  （中位 0 = 一半以上会话没有尝试失败/报错/非正常结束）")

    print("\n== 4. 首行 version ==")
    for v, n in versions.most_common():
        print("  version=%s  %d" % (v, n))

    print("\n== 5. 首行 cwd 分布 ==")
    for c, n in cwds.most_common(5):
        print("  %-3d %s" % (n, c))

    print("\n== 6. workspace 账本 ==")
    wj = Path(args.workspace_json)
    if not wj.exists():
        print("  找不到 %s" % wj)
        return
    data = json.loads(wj.read_text(encoding="utf-8"))
    ws = (data.get("tables") or {}).get("workspaces") or {}
    print("  workspace 数: %d" % len(ws))
    for wid, w in ws.items():
        print("    %-38s %s  sessions=%d" % (
            wid, w.get("title"), len(w.get("sessionIds") or [])))
    print("  提示：cwd 分布只有 1 个值时，resolveByPath 解析不出项目——")
    print("        项目归属在任何权威数据源里都不存在，只能标 inferred/unscoped。")

    if args.audit_project:
        pack_audit(args.audit_project)


if __name__ == "__main__":
    main()
