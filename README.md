# ClaudeMonitor

An iTerm2 extension that automatically detects Claude Code sessions, groups them into a dedicated window, and provides a status bar widget for quick monitoring.

## Features

- **Auto-detection** — Monitors all terminal sessions for Claude Code activity via `jobName` and `commandLine` variables
- **Window grouping** — Automatically moves Claude Code tabs into a dedicated "Claude Sessions" window
- **Status bar widget** — Displays active Claude session count; click to open a detailed popover
- **Auto-launch** — Starts automatically with iTerm2

## Prerequisites

- **iTerm2 3.3+** (Python API support required)
- **macOS**
- **iTerm2 Python Runtime** — installed via Scripts > Manage > Install Python Runtime
- **iTerm2 Shell Integration** — installed automatically by the installer

## Installation

```bash
cd /path/to/iTermExtension01
./install.sh
```

The installer will:

1. Verify iTerm2 is installed
2. Download and configure Shell Integration for your shell
3. Check for the iTerm2 Python runtime (and warn if missing)
4. Symlink `ClaudeMonitor.py` into iTerm2's AutoLaunch directory

### Post-install setup

1. **Install the Python runtime** (if not done):
   iTerm2 > Scripts > Manage > Install Python Runtime

2. **Restart iTerm2** (or: Scripts > Manage > Reload Scripts)

3. **Enable the status bar component**:
   - Go to Profiles > Session
   - Check "Status bar enabled"
   - Click "Configure Status Bar"
   - Drag "Claude Monitor" into the status bar

## How It Works

1. ClaudeMonitor runs as a background daemon inside iTerm2
2. It watches every session's `jobName` and `commandLine` variables for the string "claude"
3. When a Claude Code session is detected, its tab is moved into a dedicated "Claude Sessions" window and titled `Claude: <directory>`
4. The status bar component updates every 2 seconds showing the count of active sessions
5. Clicking the status bar widget opens an HTML popover listing all Claude sessions with their status, name, and working directory

### Behavior notes

- When Claude exits, the tab stays in the Claude window (so you can review output)
- If you manually drag a tab out of the Claude window, the extension won't move it back
- If the Claude window is closed, a new one is created when the next Claude session is detected

## Uninstallation

```bash
rm ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch/ClaudeMonitor.py
```

Optionally remove Shell Integration:
```bash
rm ~/.iterm2_shell_integration.*
```
And remove the corresponding `source` line from your `~/.zshrc` or `~/.bash_profile`.

## Troubleshooting

**Status bar shows "Claude: 0" but Claude is running**
- Ensure Shell Integration is installed: check for `source ~/.iterm2_shell_integration.zsh` in your `~/.zshrc`
- Open a **new** terminal tab after installing Shell Integration
- The `jobName` variable only populates with Shell Integration active

**Script doesn't appear in Scripts menu**
- Ensure the Python runtime is installed: Scripts > Manage > Install Python Runtime
- Check the symlink exists: `ls -la ~/Library/Application\ Support/iTerm2/Scripts/AutoLaunch/`

**"Claude Monitor" not available in status bar configuration**
- Restart iTerm2 after installation
- Verify the script is running: Scripts > Manage > Console (check for errors)
