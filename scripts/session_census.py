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
import os
import re
import statistics
import subprocess
import time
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


def _head_rev(repo: Path) -> str:
    try:
        import subprocess
        out = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=3)
        return (out.stdout or "").strip() or "?"
    except Exception:  # noqa: BLE001
        return "?"


def _src_digest(src_dir: Path) -> str:
    """与 server._src_digest 同口径：按路径排序、逐文件哈希内容。

    为什么不用 commit 比：启动时工作区若有未提交改动，进程加载的是 HEAD+改动，
    commit 间 diff 会是空的，判成「等价」——那正是要防的静默状态。

    覆盖 src/ 下**所有文件**（不只 .py），只排除缓存与备份
    （__pycache__ / *.pyc / *.bak*）：它们不被进程加载，纳入只会制造噪声。
    路径不存在返回 "?"，不能伪装成「摘要不一致」让人误以为要换血。
    """
    def _digestable(p: Path) -> bool:
        return not (
            "__pycache__" in p.parts
            or p.suffix == ".pyc"
            or ".bak" in p.name
        )

    try:
        if not Path(src_dir).is_dir():
            return "?"
        import hashlib
        h = hashlib.sha256()
        files = sorted(p for p in Path(src_dir).rglob("*") if p.is_file() and _digestable(p))
        for p in files:
            h.update(p.relative_to(src_dir).as_posix().encode())
            h.update(p.read_bytes())
        return h.hexdigest()[:12]
    except Exception:  # noqa: BLE001
        return "?"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"],
                                 capture_output=True, text=True, timeout=5)
            return str(pid) in (out.stdout or "")
        os.kill(pid, 0)
        return True
    except Exception:  # noqa: BLE001
        return False


def pack_audit(project: str, data_dir: Path) -> None:
    """第七段：pack 到底注入了什么，以及**服务进程是不是新代码**。

    两个来源要分清：
      - 运行态：server 每次 handoff_pack 会落一份 data/last_pack.txt；
      - 代码态：本地 import 新代码、自己组装一份。
    只有前者能回答「线上对不对」。
    """
    print("\n== 7. pack 注入审计（project=%s）==" % project)
    repo = Path(__file__).resolve().parent.parent
    head = _head_rev(repo)
    live = Path(data_dir) / "last_pack.txt"

    if live.exists():
        text = live.read_text(encoding="utf-8", errors="replace")
        m_pid = re.search(r"server pid=(\d+)", text)
        m_rev = re.search(r"codeRev=([0-9a-f?]{4,})", text)
        m_dig = re.search(r"srcDigest=([0-9a-f?]{6,})", text)
        m_start = re.search(r"startedAt=(\d+)", text)
        m_auth = re.search(r"authority=(on|off)", text)
        pid = int(m_pid.group(1)) if m_pid else 0
        rev = m_rev.group(1) if m_rev else "?"
        started = int(m_start.group(1)) if m_start else 0
        mtime = live.stat().st_mtime

        # 三验。核心是 srcDigest——它比 commit 更接近「进程到底加载了什么」：
        # 文档/脚本提交不影响它；任何 src/ 改动（含新增文件、未提交）立刻让它变。
        local_digest = _src_digest(repo / "src")
        got_digest = m_dig.group(1) if m_dig else "?"
        same = bool(got_digest != "?" and local_digest != "?" and got_digest == local_digest)
        # 上限必须保留：startedAt 与 mtime 同源于这个 live 文件（自证），
        # 只判「晚于启动」会让几天前写的 pack 也算新鲜——正是要防的形状。
        age_min = (time.time() - mtime) / 60.0
        fresh = bool(started and mtime > started and age_min <= 30)
        checks = [
            ("PID 存活", _pid_alive(pid), str(pid)),
            ("srcDigest 与磁盘一致", same,
             "%s / %s" % (got_digest, local_digest)),
            ("last_pack 新鲜（晚于启动且 ≤30min）", fresh,
             ("%s vs %s（%.0f 分钟前）" % (time.strftime("%H:%M:%S", time.localtime(mtime)),
                                          time.strftime("%H:%M:%S", time.localtime(started)),
                                          age_min))
             if started else "无 startedAt"),
        ]
        ok = all(c[1] for c in checks)
        print("  来源: %s" % ("运行态（三验通过）" if ok else "⚠ 文件存在但校验未过"))
        for name, good, detail in checks:
            print("    %s %-26s %s" % ("✓" if good else "✗", name, detail))
        print("  codeRev = %s（参考；HEAD = %s）" % (rev, head))
        print("  authority = %s" % (m_auth.group(1) if m_auth else "?"))
        hits = [p for p in ("[decision]", "[pitfall]", "[fact]", "[todo]") if p in text]
        print("  facts 段残留 = %s" % ("无" if not hits else ", ".join(hits)))
        if not ok:
            print("  判据: 校验未过时不当运行态用；让服务进程再调一次 handoff_pack")
    else:
        print("  来源: 代码态（本地 import，⚠ 不是服务进程）")
        try:
            import sys
            sys.path.insert(0, str(repo / "src"))
            import store as store_mod

            s = store_mod.Store()
            pack = s.handoff_pack(project, budget_tokens=1200)
            print("  projectAuthority = %s" % pack.get("projectAuthority"))
            print("  factCount        = %s" % pack.get("factCount"))
            text = pack.get("text") or ""
            hits = [p for p in ("[decision]", "[pitfall]", "[fact]", "[todo]",
                                "目录名为权威", "以 Projects") if p in text]
            print("  facts/旧假设残留 = %s" % ("无" if not hits else ", ".join(hits)))
        except Exception as e:  # noqa: BLE001
            print("  跳过：%s" % e)
        print("  提示: 让服务进程调一次 handoff_pack，本段才会转成运行态判据")


def main() -> None:
    ap = argparse.ArgumentParser()
    home = Path.home() / ".dsh"
    ap.add_argument("--sessions", default=str(home / "sessions"))
    ap.add_argument("--workspace-json", default=str(home / "storages" / "workspace.json"))
    ap.add_argument("--audit-project", default="dsh-rag",
                    help="第七段审计用的项目名；传空串跳过")
    ap.add_argument("--data-dir",
                    default=str(Path(__file__).resolve().parent.parent / "data"))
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
        pack_audit(args.audit_project, Path(args.data_dir))


if __name__ == "__main__":
    main()
