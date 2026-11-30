#!/usr/bin/env python3
"""
每日 GitHub 好用的 AI Skill 与 AI 工具早报生成程序（跨日去重 + 组合拳场景轮换升级版）
运行环境：GitHub Actions 云端定时运行（电脑关机照常执行）/ 本地 Python 3.9+
功能：
  1. 自动扫描最近 7 天已上榜仓库做严格跨天去重，确保每天推荐的都是新鲜 AI Skill 与工具
  2. 多路并行挖掘 GitHub Trending 日榜、新晋 AI Skill / MCP 插件及轮换细分赛道高潜开源工具
  3. 并行拉取候选项目 README 核心片段，准确拆解“它是干什么的 + 具体能做出什么东西”
  4. 第四大点“工具组合拳灵感”按星期强制轮换实战主题，并读取近 3 日历史记录防止套路重复
  5. 输出到子目录：`AI工具与Skill/YYYY-MM-DD-AI工具与Skill早报.md` 与 `AI工具与Skill/最新早报.md`
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import html
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

BEIJING_TZ = dt.timezone(dt.timedelta(hours=8))
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

AI_REPO_KEYWORDS = re.compile(
    r"\b(ai|llm|llms|gpt|claude|gemini|deepseek|qwen|agent|agents|agentic|skill|skills|"
    r"mcp|rag|prompt|copilot|cursor|codex|vlm|tts|asr|voice|diffusion|video|ocr|pdf|"
    r"browser|automation|workflow|sandbox|inference|fine-tune|eval|benchmark|memory|"
    r"knowledge|chat|assistant|coding|code-gen|avatar|robotics|transformer|open-source)\b|"
    r"(大模型|智能体|提示词|技能|工作流|多模态|语音|视频生成|知识库|自动化)",
    re.IGNORECASE,
)

# 每日第四板块“工具组合拳灵感”轮换实战主题（周一 0 ~ 周日 6），彻底杜绝天天写成自媒体短视频切片
WEEKDAY_WORKFLOW_THEMES: dict[int, tuple[str, str]] = {
    0: (
        "全栈产品原型极速搭建与自动化测试闭环",
        "聚焦如何把需求拆解、前后端 UI/API 生成、代码知识图谱定位与自动化测试串联成独立开发者的极速交付流水线（禁止写成自媒体短视频剪辑套路）。",
    ),
    1: (
        "复杂办公文档解析、数据清洗与自动化业务台账流水线",
        "聚焦如何处理 PDF/合同/财报/网页表格数据提取、结构化入库、自动核对与可视化报表生成，解决真实职场繁琐文书痛点（禁止写成短视频切片套路）。",
    ),
    2: (
        "行业竞品情报监控、深度投研分析与结构化研报流水线",
        "聚焦如何把多源数据抓取、技术/商业指标对比、架构图绘制与高质量商业/学术调研报告自动产出串联起来（禁止写成短视频营销套路）。",
    ),
    3: (
        "代码安全漏洞审计、遗留系统重构与无人值守 DevOps 流水线",
        "聚焦如何把安全扫描 Skill、上下文代码图谱、CI/CD 自动排障与上线前合规检查组合成研发团队的自动化护航体系（禁止写成自媒体切片套路）。",
    ),
    4: (
        "跨浏览器/桌面软件/终端自动化操控与个人数字分身流水线",
        "聚焦如何用 MCP 插件、CLI 封装或 GUI/移动端操控工具打通原本孤立的本地软件与在线服务，实现无人值守的跨应用批处理（禁止写成短视频剪辑套路）。",
    ),
    5: (
        "高颜值技术架构可视化、演示文稿与开源项目文档打造流水线",
        "聚焦如何从源码仓库自动提炼核心逻辑、生成矢量架构图/交互式演示页面与高质量多语言文档（禁止写成短视频切片套路）。",
    ),
    6: (
        "本地私有化知识中枢、论文精读复现与专属垂类 Agent 定制流水线",
        "聚焦数据不出本地的个人/团队知识库沉淀、前沿论文代码复现以及低成本微调/封装专属领域 Skill（禁止写成自媒体短视频切片套路）。",
    ),
}

# 按日期轮换挖掘的垂直细分工具关键词，保证每天都有不同领域的黑马项目涌现
ROTATING_NICHE_QUERIES: list[tuple[str, str]] = [
    ('(pdf OR ocr OR markdown OR spreadsheet OR document) (ai OR llm OR mcp OR skill)', "📄 智能文档与数据提取神器"),
    ('(browser-use OR playwright OR scraper OR crawl OR automation) (agent OR mcp OR skill)', "🌐 浏览器与跨软件自动化工具"),
    ('(diagram OR chart OR slide OR ui OR frontend OR design) (ai OR skill OR mcp OR agent)', "🎨 智能设计与可视化工具"),
    ('(security OR audit OR test OR debug OR sre OR review) (agent OR skill OR claude OR mcp)', "🛡️ 安全审计与研发提效 Skill"),
    ('(memory OR rag OR graph OR database OR sql) (agent OR mcp OR llm)', "🧠 Agent 记忆、知识图谱与数据底座"),
    ('(terminal OR cli OR tui OR dotfiles OR shell) (ai OR agent OR llm OR codex)', "⌨️ 极客终端 AI 命令行工具"),
    ('(research OR paper OR finance OR trading OR workflow) (agent OR skill OR mcp)', "📊 深度研究与自动化工作流工具"),
]


def _ssl_context() -> ssl.SSLContext:
    return ssl.create_default_context()


def _github_headers(accept: str = "application/vnd.github+json") -> dict[str, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    gh_token = os.environ.get("GITHUB_TOKEN", "").strip()
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"
    return headers


def _http_get(url: str, headers: dict[str, str] | None = None, timeout: int = 15) -> bytes:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
            return resp.read()
    except ssl.SSLError:
        unverified = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout, context=unverified) as resp:
            return resp.read()


def _clean_text(raw: str | None, max_len: int = 320) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[#>*`~_]{2,}", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        return text[: max_len - 1].rstrip() + "…"
    return text


def load_recent_history(out_dir: Path, today_str: str, lookback_days: int = 7) -> tuple[set[str], list[str]]:
    """读取最近 N 天已生成的早报，提取已推荐过的 owner/repo 集合以及近 3 日的第四板块内容用于避重。"""
    seen_repos: set[str] = set()
    recent_workflows: list[str] = []

    if not out_dir.exists():
        return seen_repos, recent_workflows

    md_files = sorted(
        [
            p
            for p in out_dir.glob("20*-*-AI工具与Skill早报.md")
            if not p.name.startswith(today_str)
        ],
        key=lambda p: p.name,
        reverse=True,
    )

    for idx, fpath in enumerate(md_files[:lookback_days]):
        try:
            content = fpath.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        # 提取所有出现过的 GitHub 仓库链接
        for m in re.finditer(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", content):
            repo_key = m.group(1).rstrip(").,").lower()
            seen_repos.add(repo_key)

        # 提取最近 3 天的第四板块摘要，传给大模型严格避重
        if idx < 3:
            m_sec4 = re.search(r"##\s*四、[^\n]*\n+(.*)", content, flags=re.S)
            if m_sec4:
                snippet = _clean_text(m_sec4.group(1), 240)
                if snippet:
                    recent_workflows.append(f"- {fpath.name[:10]} 已写过：{snippet}")

    return seen_repos, recent_workflows


def fetch_github_trending(url: str, source_label: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        page_html = _http_get(url, timeout=15).decode("utf-8", errors="ignore")
    except Exception as exc:
        print(f"[WARN] GitHub Trending 抓取跳过 ({source_label}): {exc}", file=sys.stderr)
        return items

    articles = re.findall(r"<article[^>]*class=\"[^\"]*Box-row[^\"]*\"[^>]*>(.*?)</article>", page_html, re.S)
    for rank, art in enumerate(articles[:25], 1):
        m_repo = re.search(r"<h2[^>]*>.*?<a[^>]*href=\"/([^\"/]+/[^\"/\s]+)\"", art, re.S)
        if not m_repo:
            continue
        full_name = m_repo.group(1).strip()
        m_desc = re.search(r"<p[^>]*class=\"[^\"]*col-9[^\"]*\"[^>]*>(.*?)</p>", art, re.S)
        desc = _clean_text(m_desc.group(1) if m_desc else "", 260)
        m_lang = re.search(r"itemprop=\"programmingLanguage\"[^>]*>(.*?)<", art, re.S)
        lang = _clean_text(m_lang.group(1) if m_lang else "Unknown", 40)

        # 先剔除 <svg> 图标里的 viewBox 数字，避免误拼出 1600+ 假星数
        m_total = re.search(r"href=\"/[^\"]+/stargazers\"[^>]*>(.*?)</a>", art, re.S)
        star_inner = re.sub(r"<svg.*?</svg>", "", m_total.group(1), flags=re.S) if m_total else ""
        total_stars_str = re.sub(r"[^\d]", "", star_inner)
        total_stars = int(total_stars_str or 0)

        m_today = re.search(r"([\d,]+)\s+stars\s+today", art, re.I)
        stars_today = int(m_today.group(1).replace(",", "")) if m_today else 0

        combined = f"{full_name} {desc}"
        if not AI_REPO_KEYWORDS.search(combined):
            continue

        items.append(
            {
                "full_name": full_name,
                "url": f"https://github.com/{full_name}",
                "description": desc,
                "language": lang or "Multi",
                "stars": total_stars,
                "stars_today": stars_today,
                "topics": [],
                "category": "GitHub 今日热榜飙升",
                "score": 58 + min(stars_today // 10, 45) + max(0, 15 - rank),
            }
        )
    return items


def fetch_github_search(
    query: str,
    category: str,
    base_weight: int,
    per_page: int = 25,
    sort_by: str = "stars",
) -> list[dict[str, Any]]:
    encoded_q = urllib.parse.quote(query)
    url = f"https://api.github.com/search/repositories?q={encoded_q}&sort={sort_by}&order=desc&per_page={per_page}"
    items: list[dict[str, Any]] = []
    try:
        data = json.loads(_http_get(url, headers=_github_headers(), timeout=15).decode("utf-8"))
    except Exception as exc:
        print(f"[WARN] GitHub Search 跳过 ({category}): {exc}", file=sys.stderr)
        return items

    for rank, repo in enumerate(data.get("items", []), 1):
        full_name = repo.get("full_name") or ""
        if not full_name:
            continue
        desc = _clean_text(repo.get("description"), 260)
        stars = int(repo.get("stargazers_count") or 0)
        lang = repo.get("language") or "Markdown/Multi"
        topics = (repo.get("topics") or [])[:8]
        items.append(
            {
                "full_name": full_name,
                "url": repo.get("html_url") or f"https://github.com/{full_name}",
                "description": desc,
                "language": lang,
                "stars": stars,
                "stars_today": 0,
                "topics": topics,
                "category": category,
                "score": base_weight + min(stars // 50, 26) + max(0, 15 - rank),
            }
        )
    return items


def fetch_readme_excerpt(full_name: str) -> str:
    url = f"https://api.github.com/repos/{full_name}/readme"
    try:
        raw = _http_get(
            url,
            headers=_github_headers(accept="application/vnd.github.raw+json"),
            timeout=10,
        ).decode("utf-8", errors="ignore")
        raw = re.sub(r"<!--.*?-->", " ", raw, flags=re.S)
        lines = []
        for line in raw.splitlines():
            s = line.strip()
            if not s or s.startswith("[![") or s.startswith("<img") or s.startswith("<p align"):
                continue
            if s.startswith("|") and "---" in s:
                continue
            lines.append(s)
            if sum(len(x) for x in lines) > 900:
                break
        return _clean_text(" ".join(lines), 650)
    except Exception:
        return ""


def collect_candidates(now_bj: dt.datetime, seen_repos: set[str]) -> list[dict[str, Any]]:
    d3 = (now_bj - dt.timedelta(days=3)).strftime("%Y-%m-%d")
    d7 = (now_bj - dt.timedelta(days=7)).strftime("%Y-%m-%d")
    d21 = (now_bj - dt.timedelta(days=21)).strftime("%Y-%m-%d")
    d2 = (now_bj - dt.timedelta(days=2)).strftime("%Y-%m-%d")

    day_idx = now_bj.timetuple().tm_yday
    niche_q1, niche_cat1 = ROTATING_NICHE_QUERIES[day_idx % len(ROTATING_NICHE_QUERIES)]
    niche_q2, niche_cat2 = ROTATING_NICHE_QUERIES[(day_idx + 3) % len(ROTATING_NICHE_QUERIES)]

    search_tasks: list[tuple[str, str, int, int, str]] = [
        # 1. 近 3 周内新创建的 AI Skill / SKILL.md / Claude & Cursor & Codex Skills
        (
            f'("agent-skills" OR "claude-skills" OR "ai-skills" OR "SKILL.md" OR "codex-skills" OR "cursor-skills" OR "agent skill") created:>={d21} stars:>=10',
            "🧩 新锐 AI Skill 技能包",
            56,
            25,
            "stars",
        ),
        # 2. 近 48 小时刚刚更新的活跃中小体量 AI Skill（按最新更新排序，挖出刚冒头的宝藏 Skill）
        (
            f'("SKILL.md" OR "claude-skill" OR "agent-skill" OR "cursor-rules" OR "mcp-server") pushed:>={d2} stars:20..3500',
            "⚡ 最新活跃 AI Skill 与 MCP",
            52,
            25,
            "updated",
        ),
        # 3. 近 21 天新诞生的 MCP Server 插件
        (
            f'("mcp-server" OR "model-context-protocol" OR mcp) (ai OR agent OR claude OR cursor OR llm) created:>={d21} stars:>=12',
            "🔌 新晋 MCP 工具插件",
            53,
            25,
            "stars",
        ),
        # 4. 近 3 天刚刚诞生就快速涨星的全新 AI 黑马工具
        (
            f'(ai OR llm OR agent OR rag OR multimodal OR workflow OR coding) created:>={d3} stars:>=15',
            "🔥 72h 全新诞生 AI 黑马",
            57,
            25,
            "stars",
        ),
        # 5. 近 7 天新诞生的高热 AI 实用工具
        (
            f'(ai OR llm OR agent OR automation OR browser OR prompt OR voice) created:{d7}..{d3} stars:>=25',
            "🚀 本周新晋实用 AI 工具",
            50,
            25,
            "stars",
        ),
        # 6 & 7. 每日轮换两个垂直细分实用方向（限定中小星级区间避开万年常青老树）
        (
            f"{niche_q1} pushed:>={d3} stars:40..6000",
            niche_cat1,
            48,
            20,
            "stars",
        ),
        (
            f"{niche_q2} pushed:>={d3} stars:40..6000",
            niche_cat2,
            47,
            20,
            "updated",
        ),
    ]

    merged_map: dict[str, dict[str, Any]] = {}

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        futs = [
            pool.submit(fetch_github_trending, "https://github.com/trending?since=daily", "All Daily"),
            pool.submit(
                fetch_github_trending,
                "https://github.com/trending/python?since=daily",
                "Python Daily",
            ),
            pool.submit(
                fetch_github_trending,
                "https://github.com/trending/typescript?since=daily",
                "TypeScript Daily",
            ),
        ]
        for q, cat, weight, pp, sort_by in search_tasks:
            futs.append(pool.submit(fetch_github_search, q, cat, weight, pp, sort_by))

        for fut in concurrent.futures.as_completed(futs):
            try:
                for item in fut.result():
                    key = item["full_name"].lower()
                    if key not in merged_map:
                        merged_map[key] = item
                    else:
                        existing = merged_map[key]
                        existing["score"] = max(existing["score"], item["score"]) + 5
                        if item["stars_today"] > existing["stars_today"]:
                            existing["stars_today"] = item["stars_today"]
                        if item["stars"] > existing["stars"]:
                            existing["stars"] = item["stars"]
                        if item["topics"] and not existing["topics"]:
                            existing["topics"] = item["topics"]
            except Exception as exc:
                print(f"[WARN] 汇总任务异常: {exc}", file=sys.stderr)

    # 严格跨天去重：优先选择近 7 天从未上榜过的全新面孔！
    fresh_items = [it for k, it in merged_map.items() if k not in seen_repos]
    seen_items = [it for k, it in merged_map.items() if k in seen_repos]

    fresh_items.sort(key=lambda x: x["score"], reverse=True)
    seen_items.sort(key=lambda x: x["score"], reverse=True)

    print(
        f"[INFO] 原始去重后共 {len(merged_map)} 个项目：其中近7日未上榜全新项目 {len(fresh_items)} 个，历史已推过 {len(seen_items)} 个。"
    )

    if len(fresh_items) >= 26:
        candidates = fresh_items[:34]
    else:
        candidates = (fresh_items + seen_items)[:34]

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        readme_map = {
            pool.submit(fetch_readme_excerpt, c["full_name"]): c for c in candidates[:32]
        }
        for fut, item in readme_map.items():
            try:
                item["readme_excerpt"] = fut.result()
            except Exception:
                item["readme_excerpt"] = ""

    return candidates


def build_llm_prompt(
    candidates: list[dict[str, Any]],
    report_date: str,
    yesterday_date: str,
    weekday_idx: int,
    recent_workflows: list[str],
) -> str:
    theme_title, theme_guide = WEEKDAY_WORKFLOW_THEMES[weekday_idx % 7]
    avoid_block = (
        "\n".join(recent_workflows)
        if recent_workflows
        else "- 近期已多次写过“热点检索 + 短视频自动切片发布”套路，今日严禁再次使用类似套路。"
    )

    blocks = []
    for idx, c in enumerate(candidates, 1):
        today_str = f" | 今日新增 +{c['stars_today']} Stars" if c.get("stars_today") else ""
        topics_str = ", ".join(c.get("topics") or []) or "AI / Tool / Skill"
        readme_str = c.get("readme_excerpt") or "（详见仓库主页）"
        blocks.append(
            f"[{idx}] 仓库: {c['full_name']}\n"
            f"    链接: {c['url']}\n"
            f"    分类: {c['category']} | 语言: {c['language']} | 总 Star: {c['stars']}{today_str}\n"
            f"    标签: {topics_str}\n"
            f"    一句话简介: {c['description']}\n"
            f"    README 核心内容摘录: {readme_str}"
        )
    materials = "\n\n".join(blocks)

    return f"""你是一位极客向的资深 AI 工具猎手与全栈产品架构师。今天是北京时间 {report_date} 早上，下方候选仓库已经过**近 7 日历史去重**，请从中精选出今日最实用、最惊艳的 **Top 20 全新 AI Skill 与开源 AI 工具**，撰写中文《GitHub 每日最热 AI Skill 与实用工具早报》。

### 用户的核心诉求（每一条都必须透彻回答，拒绝笼统空话）：
1. **精选每日最热的 Top 20 新鲜项目**（兼顾“好用的 AI Skill / MCP 技能插件”与“高实用性 AI 工具/框架”，剔除纯水榜或空壳教程仓库）。
2. **用大白话讲透两个核心问题**：
   - **① 它是干什么的？**（核心功能、解决什么工作/开发痛点、适合嵌入什么环境如 Claude / Antigravity / Cursor / 本地终端 / Web 应用）。
   - **② 用它具体能做出来什么东西？**（必须结合该仓库自身的真实 README 能力，给出 2~3 个具象、可落地的产出物或实际业务效果！）。
3. **醒目标注重点推荐**：挑出你认为最值得今天立刻上手试用的项目加上 `🔥【重点推荐】` 标记，并在“今日必试精选”板块单独重点点拨。
4. **第四板块“工具组合拳灵感”今日专属轮换主题（严禁与前几日雷同！）**：
   - **今日指定实战方向**：**《{theme_title}》** — {theme_guide}
   - **近几日已写过的组合拳（今日严禁重复相同工具或相似套路）**：
{avoid_block}
5. **保留真实 GitHub 链接**：格式统一为 `[GitHub 仓库](真实URL)`，严禁编造候选池以外的链接。

### 严格输出格式（直接输出 Markdown 正文，不要包裹在最外层代码块中）：

# 🛠️ GitHub 每日最热 AI Skill 与实用工具早报（{report_date}）
> 统计周期：{yesterday_date} ~ {report_date} 早间 | 已过滤近 7 日重复项目 · 聚焦全新 AI Skill、MCP 插件与实用神器 Top 20

---

## 一、今日 GitHub AI 工具圈风向速览
（用 3~4 条精炼要点概括今天这批新冒头的工具/Skill 反映出的最新趋势。）

---

## 二、⭐ 今日必试重点推荐（主编严选 4~5 款新神器）
（挑出今天最值得优先点开试用的 4~5 个新面孔 AI Skill 或工具，清晰写明：**项目名 + 为什么值得重点关注 + 装上它能立竿见影做出什么 + `[GitHub 仓库](URL)`**。）

---

## 三、每日最热 AI Skill 与实用工具 Top 20 全景榜
（严格按 1 到 20 编号输出完整 20 个项目。特别值得推荐的在标题前加 `🔥【重点推荐】`。每个项目严格包含以下四行清晰结构：）

1. 🔥【重点推荐】**`owner/repo` — 中文一句话定位**（类型标签：`AI Skill` / `MCP 工具` / `Agent 神器` / `效率工具` 等 ｜ ⭐ 总数 / 今日热度 ｜ 语言）
   - **它是干什么的**：用通俗清晰的语言讲清它的核心机制与解决的痛点。
   - **能做出来什么东西**：列举 2~3 个具体能做出的成品、自动化效果或实际业务产出。
   - **上手链接**：[GitHub 仓库](真实URL)

（……依此类推完整列满 1~20 条……）

---

## 四、工具组合拳灵感：{theme_title}
（围绕今日指定主题《{theme_title}》，从**今日新上榜的 20 个工具/Skill** 中挑出 2~3 个进行串联，设计一套步骤清晰、能直接落地提效的全新组合工作流，严禁与近几日套路雷同。）

---
### GitHub 今日去重候选仓库池（共 {len(candidates)} 个项目，含 README 摘录）：
{materials}
"""


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int = 150) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req_headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except ssl.SSLError:
        unverified = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout, context=unverified) as resp:
            return json.loads(resp.read().decode("utf-8"))


def call_gemini(prompt: str, api_key: str) -> str:
    preferred_model = os.environ.get("GEMINI_MODEL", "").strip()
    models_to_try = [
        m for m in [preferred_model, "gemini-3.6-flash", "gemini-3.7-flash", "gemini-3.8-flash"] if m
    ]
    headers = {"x-goog-api-key": api_key}

    try:
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/models",
            headers={"User-Agent": USER_AGENT, "x-goog-api-key": api_key},
        )
        with urllib.request.urlopen(req, timeout=15, context=_ssl_context()) as resp:
            catalog = json.loads(resp.read().decode("utf-8")).get("models", [])
        discovered = [
            m["name"].split("/")[-1]
            for m in catalog
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and "flash" in m.get("name", "").lower()
            and "tts" not in m.get("name", "").lower()
            and "image" not in m.get("name", "").lower()
        ]
        for dm in reversed(discovered):
            if dm not in models_to_try:
                models_to_try.append(dm)
    except Exception as exc:
        print(f"[WARN] 模型列表自动探测跳过: {exc}", file=sys.stderr)

    last_err: Exception | None = None
    for model in models_to_try:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{urllib.parse.quote(model)}:generateContent"
        )
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.5,
                "maxOutputTokens": 32768,
                "thinkingConfig": {"thinkingBudget": 1024},
            },
        }
        try:
            try:
                data = _post_json(url, payload, headers=headers, timeout=150)
            except urllib.error.HTTPError as http_err:
                if http_err.code == 400:
                    payload["generationConfig"] = {"temperature": 0.5, "maxOutputTokens": 16384}
                    data = _post_json(url, payload, headers=headers, timeout=150)
                else:
                    raise
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            if text and "20." in text:
                print(f"[INFO] 已通过 Gemini ({model}) 完成深度精编。")
                return text
            if text:
                print(f"[WARN] Gemini ({model}) 输出疑似未满 20 条，尝试备选...", file=sys.stderr)
        except Exception as exc:
            last_err = exc
            print(f"[WARN] Gemini 模型 {model} 调用失败，尝试备选: {exc}", file=sys.stderr)
    raise RuntimeError(f"Gemini API 调用失败: {last_err}")


def call_openai_compatible(prompt: str, api_key: str, base_url: str, model: str) -> str:
    endpoint = base_url.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint = f"{endpoint}/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "你是精通开源生态的中文 AI 工具猎手与架构师。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.5,
        "max_tokens": 12000,
    }
    data = _post_json(
        endpoint,
        payload,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=150,
    )
    return data["choices"][0]["message"]["content"].strip()


def synthesize_report(
    candidates: list[dict[str, Any]],
    report_date: str,
    yesterday_date: str,
    weekday_idx: int,
    recent_workflows: list[str],
) -> str:
    prompt = build_llm_prompt(candidates, report_date, yesterday_date, weekday_idx, recent_workflows)

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    deepseek_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    dashscope_key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()

    providers: list[tuple[str, Any]] = []
    if gemini_key:
        providers.append(("Gemini", lambda: call_gemini(prompt, gemini_key)))
    if deepseek_key:
        providers.append(
            (
                "DeepSeek",
                lambda: call_openai_compatible(
                    prompt,
                    deepseek_key,
                    os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
                    os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
                ),
            )
        )
    if dashscope_key:
        providers.append(
            (
                "DashScope/Qwen",
                lambda: call_openai_compatible(
                    prompt,
                    dashscope_key,
                    "https://dashscope.aliyuncs.com/compatible-mode/v1",
                    os.environ.get("DASHSCOPE_MODEL", "qwen-plus"),
                ),
            )
        )
    if openai_key:
        providers.append(
            (
                "OpenAI-Compatible",
                lambda: call_openai_compatible(
                    prompt,
                    openai_key,
                    os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
                    os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
                ),
            )
        )

    for name, fn in providers:
        try:
            return fn()
        except Exception as exc:
            print(f"[WARN] {name} 总结失败: {exc}", file=sys.stderr)

    top20 = candidates[:20]
    lines = [
        f"# 🛠️ GitHub 每日最热 AI Skill 与实用工具早报（{report_date}）",
        f"> 统计周期：{yesterday_date} ~ {report_date} 早间 | GitHub AI 工具与 Skill Top 20",
        "",
        "## 三、每日最热 AI Skill 与实用工具 Top 20 全景榜",
    ]
    for idx, c in enumerate(top20, 1):
        prefix = "🔥【重点推荐】" if idx <= 6 else ""
        today_badge = f" / 今日 +{c['stars_today']}" if c.get("stars_today") else ""
        lines.append(
            f"{idx}. {prefix}**`{c['full_name']}`**（{c['category']} ｜ ⭐ {c['stars']}{today_badge} ｜ {c['language']}）  \n"
            f"   - **简介**：{c['description'] or c.get('readme_excerpt', '')[:160]}  \n"
            f"   - **上手链接**：[GitHub 仓库]({c['url']})"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    now_bj = dt.datetime.now(BEIJING_TZ)
    report_date = now_bj.strftime("%Y-%m-%d")
    yesterday_date = (now_bj - dt.timedelta(days=1)).strftime("%Y-%m-%d")

    repo_root = Path(__file__).resolve().parent.parent
    out_dir = repo_root / "AI工具与Skill"
    out_dir.mkdir(parents=True, exist_ok=True)
    dated_file = out_dir / f"{report_date}-AI工具与Skill早报.md"
    latest_file = out_dir / "最新早报.md"

    seen_repos, recent_workflows = load_recent_history(out_dir, report_date, lookback_days=7)
    print(f"[INFO] 已加载近 7 日历史去重库（共记录 {len(seen_repos)} 个已推荐仓库）。")

    print(f"[INFO] 正在挖掘 {yesterday_date} ~ {report_date} GitHub 全新 AI Skill 与实用工具...")
    candidates = collect_candidates(now_bj, seen_repos)
    print(f"[INFO] 共锁定 {len(candidates)} 个高热新鲜候选仓库（已补充 README 核心详情）。")

    if not candidates:
        print("[ERROR] 未能抓取到 GitHub 候选项目，请检查网络。", file=sys.stderr)
        return 1

    report_md = synthesize_report(
        candidates,
        report_date,
        yesterday_date,
        now_bj.weekday(),
        recent_workflows,
    )
    if not report_md.endswith("\n"):
        report_md += "\n"

    dated_file.write_text(report_md, encoding="utf-8")
    latest_file.write_text(report_md, encoding="utf-8")
    print(f"[OK] AI 工具与 Skill 早报已生成：\n  - {dated_file}\n  - {latest_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
