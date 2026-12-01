#!/usr/bin/env python3
"""
将当日三份独立早报（AI新闻 / 国内外新闻 / AI工具与Skill）合并为一份完整的《每日三合一总早报》
方便直接在对话中阅读或一键打开单个汇总文件查阅。
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

BEIJING_TZ = dt.timezone(dt.timedelta(hours=8))


def main() -> int:
    target_date = sys.argv[1] if len(sys.argv) > 1 else dt.datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
    repo_root = Path(__file__).resolve().parent.parent

    ai_file = repo_root / "AI新闻" / f"{target_date}-AI早报.md"
    world_file = repo_root / "国内外新闻" / f"{target_date}-国内外早报.md"
    tools_file = repo_root / "AI工具与Skill" / f"{target_date}-AI工具与Skill早报.md"

    missing = [str(p.relative_to(repo_root)) for p in (ai_file, world_file, tools_file) if not p.exists()]
    if missing:
        print(f"[MISSING] 尚未找到 {target_date} 的以下分报告: {', '.join(missing)}", file=sys.stderr)
        return 2

    ai_text = ai_file.read_text(encoding="utf-8").strip()
    world_text = world_file.read_text(encoding="utf-8").strip()
    tools_text = tools_file.read_text(encoding="utf-8").strip()

    combined = (
        f"# 📰 每日全局三合一总早报（{target_date}）\n"
        f"> 涵盖：**① AI 圈最热 Top 20** ｜ **② 国内 Top 20 + 国外 Top 20** ｜ **③ GitHub AI 工具与 Skill Top 20**\n\n"
        f"---\n\n"
        f"{ai_text}\n\n"
        f"---\n\n"
        f"{world_text}\n\n"
        f"---\n\n"
        f"{tools_text}\n"
    )

    summary_dir = repo_root / "三合一总览"
    summary_dir.mkdir(parents=True, exist_ok=True)
    dated_out = summary_dir / f"{target_date}-三合一总早报.md"
    latest_out = repo_root / "今日三合一总早报.md"

    dated_out.write_text(combined, encoding="utf-8")
    latest_out.write_text(combined, encoding="utf-8")
    print(f"[OK] 已生成三合一总早报: {dated_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
