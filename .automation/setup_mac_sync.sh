#!/bin/zsh
# 一键安装 macOS 开机与定时自动同步服务（绕开 macOS Documents TCC 后台拦截，每 5 分钟静默同步）
set -euo pipefail

PLIST_PATH="$HOME/Library/LaunchAgents/com.ccjiatonghao.daily-ai-report-sync.plist"
SYNC_SCRIPT="/Users/ccjiatonghao/.daily-reports/.automation/sync_reports.sh"

chmod +x "$SYNC_SCRIPT"
mkdir -p "$HOME/Library/LaunchAgents"

cat > "$PLIST_PATH" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ccjiatonghao.daily-ai-report-sync</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>LANG</key>
        <string>en_US.UTF-8</string>
        <key>LC_ALL</key>
        <string>en_US.UTF-8</string>
        <key>PATH</key>
        <string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    </dict>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/zsh</string>
        <string>/Users/ccjiatonghao/.daily-reports/.automation/sync_reports.sh</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>StartInterval</key>
    <integer>300</integer>
    <key>StandardOutPath</key>
    <string>/Users/ccjiatonghao/.daily-reports/.automation/sync.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/ccjiatonghao/.daily-reports/.automation/sync.log</string>
</dict>
</plist>
EOF

UID_NUM=$(id -u)
launchctl bootout "gui/${UID_NUM}" "$PLIST_PATH" 2>/dev/null || launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl bootstrap "gui/${UID_NUM}" "$PLIST_PATH" 2>/dev/null || launchctl load "$PLIST_PATH"
launchctl kickstart -k "gui/${UID_NUM}/com.ccjiatonghao.daily-ai-report-sync"
echo "✅ 已启用无拦截 Mac 自动同步服务（每 5 分钟及开机时自动拉取最新早报至 文稿/每日报告）"
