#!/bin/zsh
# 自动将云端生成的每日早报同步到本地，并自动合成《三合一总览》（运行于非 TCC 受限路径，通过软链映射至 文稿/每日报告）
set -euo pipefail

export LANG="en_US.UTF-8"
export LC_ALL="en_US.UTF-8"
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"

REPO_DIR="/Users/ccjiatonghao/.daily-reports"
cd "$REPO_DIR"

# 1. 若配置了远端仓库且网络可用，先拉取云端最新生成的分早报
if git remote get-url origin >/dev/null 2>&1; then
  if git fetch origin main --quiet 2>/dev/null; then
    BEHIND=$(git rev-list --count HEAD..origin/main 2>/dev/null || echo "0")
    if [[ "$BEHIND" -gt 0 ]]; then
      OLD_HEAD=$(git rev-parse --short HEAD 2>/dev/null || echo "")
      git pull --rebase --autostash origin main --quiet
      NEW_HEAD=$(git rev-parse --short HEAD 2>/dev/null || echo "")
      echo "[$(date '+%Y-%m-%d %H:%M:%S')] Synced $BEHIND new commit(s): $OLD_HEAD -> $NEW_HEAD"
    fi
  fi
fi

# 2. 本地自动补齐/更新 `三合一总览/` 下的每日汇总与 `最新早报.md`
/usr/bin/python3 "$REPO_DIR/.automation/merge_all_reports.py" --sync >/dev/null

# 3. 若有新增或更新的三合一汇总，自动提交并回推云端备份
git add "三合一总览" "今日三合一总早报.md" 2>/dev/null || true
if ! git diff --staged --quiet; then
  TODAY_STR=$(TZ=Asia/Shanghai date '+%Y-%m-%d')
  git commit -m "📑 自动汇总更新 ${TODAY_STR} 三合一总览" --quiet
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] Generated/updated 三合一总览 for ${TODAY_STR}"
fi

if git remote get-url origin >/dev/null 2>&1; then
  AHEAD=$(git rev-list --count origin/main..HEAD 2>/dev/null || echo "0")
  if [[ "$AHEAD" -gt 0 ]]; then
    git push origin main --quiet 2>/dev/null || true
  fi
fi
