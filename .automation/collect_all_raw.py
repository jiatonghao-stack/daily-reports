#!/usr/bin/env python3
"""
并行采集当日三大早报（AI新闻 / 国内新闻 / 国外新闻 / GitHub AI工具与Skill）原始候选池，
供当前对话 Agent 在云端尚未完成时直接本地快速合成并推送到聊天窗口。
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import json
import sys
from pathlib import Path

AUTO_DIR = Path(__file__).resolve().parent
REPO_ROOT = AUTO_DIR.parent
sys.path.insert(0, str(AUTO_DIR))

import generate_daily_report as ai_mod
import generate_github_ai_tools_report as gh_mod
import generate_world_china_report as wc_mod

BEIJING_TZ = dt.timezone(dt.timedelta(hours=8))


def _serialize(items: list[dict]) -> list[dict]:
    out = []
    for it in items:
        row = dict(it)
        if isinstance(row.get("published_at"), dt.datetime):
            row["published_at"] = row["published_at"].strftime("%Y-%m-%d %H:%M")
        out.append(row)
    return out


def main() -> int:
    now_bj = dt.datetime.now(BEIJING_TZ)
    report_date = now_bj.strftime("%Y-%m-%d")
    seen_repos, recent_wfs = gh_mod.load_recent_history(REPO_ROOT / "AI工具与Skill", report_date, 7)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        f_ai = pool.submit(ai_mod.collect_candidates, now_bj)
        f_dom = pool.submit(wc_mod.collect_pool, wc_mod.DOMESTIC_SOURCES, now_bj, 35)
        f_intl = pool.submit(wc_mod.collect_pool, wc_mod.INTERNATIONAL_SOURCES, now_bj, 35)
        f_gh = pool.submit(gh_mod.collect_candidates, now_bj, seen_repos)

        data = {
            "report_date": report_date,
            "weekday": now_bj.weekday(),
            "recent_workflows": recent_wfs,
            "ai_candidates": _serialize(f_ai.result()[:32]),
            "domestic_candidates": _serialize(f_dom.result()[:32]),
            "international_candidates": _serialize(f_intl.result()[:32]),
            "github_candidates": _serialize(f_gh.result()[:26]),
        }

    out_path = Path("/tmp/daily_raw_candidates.json")
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[OK] {report_date} 采集完成 -> {out_path} | "
        f"AI:{len(data['ai_candidates'])} 国内:{len(data['domestic_candidates'])} "
        f"国外:{len(data['international_candidates'])} GitHub:{len(data['github_candidates'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
