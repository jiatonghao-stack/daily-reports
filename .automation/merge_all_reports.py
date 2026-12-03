#!/usr/bin/env python3
"""
将每日三份独立早报（AI新闻 / 国内外新闻 / AI工具与Skill）自动合并为《每日三合一总早报》，
统一存入 `三合一总览/` 文件夹（按日期归档 + `最新早报.md`），方便用户直接在该文件夹查阅。

用法：
  python3 merge_all_reports.py            # 默认扫描并补齐/更新所有日期的三合一总早报
  python3 merge_all_reports.py --sync     # 同上（幂等增量写入，仅在内容变化时写盘）
  python3 merge_all_reports.py 2026-12-03 # 指定合并某一天（同时更新最新早报）
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})-.*\.md$")


def collect_dates(repo_root: Path) -> list[str]:
    dates: set[str] = set()
    for folder in ("AI新闻", "国内外新闻", "AI工具与Skill"):
        dpath = repo_root / folder
        if not dpath.exists():
            continue
        for f in dpath.glob("20*-*.md"):
            m = DATE_RE.match(f.name)
            if m:
                dates.add(m.group(1))
    return sorted(dates)


def build_combined_markdown(repo_root: Path, target_date: str) -> str | None:
    ai_file = repo_root / "AI新闻" / f"{target_date}-AI早报.md"
    world_file = repo_root / "国内外新闻" / f"{target_date}-国内外早报.md"
    tools_file = repo_root / "AI工具与Skill" / f"{target_date}-AI工具与Skill早报.md"

    sections: list[str] = []
    included_labels: list[str] = []
    missing_labels: list[str] = []

    if ai_file.exists():
        sections.append(ai_file.read_text(encoding="utf-8").strip())
        included_labels.append("**① AI 圈最热 Top 20**")
    else:
        missing_labels.append("AI 圈早报")

    if world_file.exists():
        sections.append(world_file.read_text(encoding="utf-8").strip())
        included_labels.append("**② 国内 Top 20 + 国外 Top 20**")
    else:
        missing_labels.append("国内外新闻早报")

    if tools_file.exists():
        sections.append(tools_file.read_text(encoding="utf-8").strip())
        included_labels.append("**③ GitHub AI 工具与 Skill Top 20**")
    else:
        missing_labels.append("GitHub AI 工具与 Skill 早报")

    if not sections:
        return None

    subtitle = " ｜ ".join(included_labels)
    note_line = ""
    if missing_labels and target_date >= "2026-11-26":
        note_line = f"> ⏳ 注：当日「{'、'.join(missing_labels)}」尚在生成同步中，稍后将自动补齐更新。\n"

    body = "\n\n---\n\n".join(sections)
    return (
        f"# 📰 每日全局三合一总早报（{target_date}）\n"
        f"> 涵盖板块：{subtitle}\n"
        f"{note_line}\n"
        f"---\n\n"
        f"{body}\n"
    )


def write_if_changed(path: Path, content: str) -> bool:
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == content:
                return False
        except Exception:
            pass
    path.write_text(content, encoding="utf-8")
    return True


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    summary_dir = repo_root / "三合一总览"
    summary_dir.mkdir(parents=True, exist_ok=True)

    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    all_dates = collect_dates(repo_root)
    if not all_dates:
        print("[WARN] 未扫描到任何日期的早报文件。", file=sys.stderr)
        return 0

    target_dates = [args[0]] if args else all_dates
    updated_count = 0

    for d in target_dates:
        combined = build_combined_markdown(repo_root, d)
        if not combined:
            continue
        dated_out = summary_dir / f"{d}-三合一总早报.md"
        if write_if_changed(dated_out, combined):
            updated_count += 1
            print(f"[OK] 已生成/更新: 三合一总览/{dated_out.name}")

    # 始终确保 `三合一总览/最新早报.md` 与根目录 `今日三合一总早报.md` 指向最新一天完整汇总
    latest_date = all_dates[-1]
    latest_combined = build_combined_markdown(repo_root, latest_date)
    if latest_combined:
        write_if_changed(summary_dir / "最新早报.md", latest_combined)
        write_if_changed(repo_root / "今日三合一总早报.md", latest_combined)

    if updated_count == 0:
        print(f"[OK] 三合一总览已是最新状态（共 {len(all_dates)} 天归档，最新日期 {latest_date}）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
