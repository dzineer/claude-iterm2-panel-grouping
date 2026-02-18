#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ITERM2_SCRIPTS_DIR="$HOME/Library/Application Support/iTerm2/Scripts"
AUTOLAUNCH_DIR="$ITERM2_SCRIPTS_DIR/AutoLaunch"
SOURCE_SCRIPT="$SCRIPT_DIR/ClaudeMonitor/ClaudeMonitor.py"
TARGET_LINK="$AUTOLAUNCH_DIR/ClaudeMonitor.py"

echo "=== ClaudeMonitor Installer ==="
echo ""

# --- Step 1: Check iTerm2 ---
echo "[1/4] Checking for iTerm2..."
if [ ! -d "/Applications/iTerm.app" ]; then
    echo "  ERROR: iTerm2 not found at /Applications/iTerm.app"
    echo "  Please install iTerm2 from https://iterm2.com/ first."
    exit 1
fi
echo "  Found iTerm2."

# --- Step 2: Install Shell Integration ---
echo ""
echo "[2/4] Setting up Shell Integration..."
SHELL_NAME=$(basename "$SHELL")
INTEGRATION_FILE="$HOME/.iterm2_shell_integration.$SHELL_NAME"

if [ -f "$INTEGRATION_FILE" ]; then
    echo "  Shell Integration already installed at $INTEGRATION_FILE"
else
    echo "  Downloading iTerm2 Shell Integration for $SHELL_NAME..."
    curl -sL "https://iterm2.com/shell_integration/$SHELL_NAME" -o "$INTEGRATION_FILE"
    echo "  Downloaded to $INTEGRATION_FILE"
fi

# Determine the appropriate RC file
RC_FILE="$HOME/.${SHELL_NAME}rc"
if [ "$SHELL_NAME" = "bash" ]; then
    RC_FILE="$HOME/.bash_profile"
fi

SOURCE_LINE="test -e \"$INTEGRATION_FILE\" && source \"$INTEGRATION_FILE\""

if grep -qF "iterm2_shell_integration" "$RC_FILE" 2>/dev/null; then
    echo "  Shell Integration already sourced in $RC_FILE"
else
    echo "" >> "$RC_FILE"
    echo "# iTerm2 Shell Integration" >> "$RC_FILE"
    echo "$SOURCE_LINE" >> "$RC_FILE"
    echo "  Added Shell Integration source line to $RC_FILE"
fi

# --- Step 3: Check Python runtime ---
echo ""
echo "[3/4] Checking iTerm2 Python runtime..."
ITERM2_ENV_DIR="$HOME/Library/ApplicationSupport/iTerm2/iterm2env"
ITERM2_ENV_DIR_ALT="$HOME/Library/Application Support/iTerm2/iterm2env"

if [ -d "$ITERM2_ENV_DIR" ] || [ -d "$ITERM2_ENV_DIR_ALT" ]; then
    echo "  Python runtime found."
else
    echo "  WARNING: iTerm2 Python runtime not found."
    echo ""
    echo "  You need to install it before ClaudeMonitor can run:"
    echo "    1. Open iTerm2"
    echo "    2. Go to Scripts > Manage > Install Python Runtime"
    echo "    3. Wait for installation to complete"
    echo "    4. Run this installer again (or the symlink is already in place)"
    echo ""
    echo "  Continuing with installation anyway..."
fi

# --- Step 4: Install the script ---
echo ""
echo "[4/4] Installing ClaudeMonitor..."
mkdir -p "$AUTOLAUNCH_DIR"

if [ -L "$TARGET_LINK" ]; then
    echo "  Removing existing symlink..."
    rm "$TARGET_LINK"
elif [ -f "$TARGET_LINK" ]; then
    echo "  Backing up existing file to ${TARGET_LINK}.bak..."
    mv "$TARGET_LINK" "${TARGET_LINK}.bak"
fi

ln -s "$SOURCE_SCRIPT" "$TARGET_LINK"
echo "  Symlinked:"
echo "    $TARGET_LINK"
echo "    -> $SOURCE_SCRIPT"

echo ""
echo "=== Installation Complete ==="
echo ""
echo "Next steps:"
echo "  1. Install the Python runtime (if not done already):"
echo "     iTerm2 > Scripts > Manage > Install Python Runtime"
echo ""
echo "  2. Restart iTerm2 (or: Scripts > Manage > Reload Scripts)"
echo ""
echo "  3. Add the status bar component to your profile:"
echo "     Profiles > Session > check 'Status bar enabled'"
echo "     Click 'Configure Status Bar' > drag 'Claude Monitor' into the bar"
echo ""
echo "  4. Open a terminal and run 'claude' — ClaudeMonitor will detect it!"
echo ""
