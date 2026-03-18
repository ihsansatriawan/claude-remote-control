#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PLIST_NAME="com.telegram-mac-remote.bot"
PLIST_PATH="$HOME/Library/LaunchAgents/$PLIST_NAME.plist"
PYTHON_PATH="$(which python3)"
VENV_PYTHON="$SCRIPT_DIR/.venv/bin/python"

# Use venv python if available
if [ -f "$VENV_PYTHON" ]; then
    PYTHON_PATH="$VENV_PYTHON"
fi

echo "Setting up Telegram Mac Remote as LaunchAgent..."
echo "  Script dir: $SCRIPT_DIR"
echo "  Python: $PYTHON_PATH"

# Create log directory
mkdir -p "$HOME/Library/Logs/telegram-mac-remote"

# Create plist
cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$PLIST_NAME</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON_PATH</string>
        <string>-m</string>
        <string>src.main</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$SCRIPT_DIR</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>$HOME/Library/Logs/telegram-mac-remote/stdout.log</string>
    <key>StandardErrorPath</key>
    <string>$HOME/Library/Logs/telegram-mac-remote/stderr.log</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/usr/local/bin:/usr/bin:/bin:/opt/homebrew/bin</string>
    </dict>
</dict>
</plist>
EOF

echo "  Plist written to: $PLIST_PATH"

# Load the agent
launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load "$PLIST_PATH"

echo ""
echo "LaunchAgent installed and started!"
echo ""
echo "Useful commands:"
echo "  launchctl start $PLIST_NAME     # Start manually"
echo "  launchctl stop $PLIST_NAME      # Stop"
echo "  launchctl unload $PLIST_PATH    # Disable auto-start"
echo ""
echo "IMPORTANT: Make sure to:"
echo "  1. Copy config.example.yaml to config/settings.yaml and fill in your values"
echo "  2. chmod 600 config/settings.yaml"
echo "  3. Grant Accessibility permissions to Terminal/Python in System Settings > Privacy & Security"
