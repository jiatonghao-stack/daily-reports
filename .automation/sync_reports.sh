#!/bin/zsh
# 自动将云端生成的每日早报同步到本地（运行于非 TCC 受限路径，通过软链映射至 文稿/每日报告）
set -euo pipefail

export LANG="en_US.UTF-8"
export LC_ALL="en_US.UTF-8"
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"

REPO_DIR="/Users/ccjiatonghao/.daily-reports"
cd "$REPO_DIR"

if ! git remote get-url origin >/dev/null 2>&1; then
  exit 0
fi

git fetch origin main --quiet 2>/dev/null || exit 0
BEHIND=$(git rev-list --count HEAD..origin/main 2>/dev/null || echo "0")

if [[ "$BEHIND" -gt 0 ]]; then
  OLD_HEAD=$(git rev-parse --short HEAD 2>/dev/null || echo "")
  git pull --rebase --autostash origin main --quiet
  NEW_HEAD=$(git rev-parse --short HEAD 2>/dev/null || echo "")
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] Synced $BEHIND new commit(s): $OLD_HEAD -> $NEW_HEAD"
fi
