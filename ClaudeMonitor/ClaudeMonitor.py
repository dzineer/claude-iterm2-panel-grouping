#!/usr/bin/env python3
"""ClaudeMonitor: iTerm2 extension to detect and group Claude Code sessions."""

import asyncio
import dataclasses
import html as html_mod
import sys
from typing import Dict, Optional, Set, Tuple

import iterm2


def log(msg: str) -> None:
    """Print to iTerm2 Script Console."""
    print(f"[ClaudeMonitor] {msg}", flush=True)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class ClaudeSessionInfo:
    session_id: str
    tab_id: str
    working_dir: str = ""
    session_name: str = ""
    status: str = "active"  # "active" | "ended"


# ---------------------------------------------------------------------------
# Global state
# ---------------------------------------------------------------------------

claude_window_id: Optional[str] = None
claude_sessions: Dict[str, ClaudeSessionInfo] = {}
moved_tab_ids: Set[str] = set()
_claude_tab_list: list = []  # Our own tracking of tabs in the Claude window
_window_lock = asyncio.Lock()


# ---------------------------------------------------------------------------
# Detection — check ALL useful session variables
# ---------------------------------------------------------------------------

def is_claude_session(variables: dict) -> bool:
    """Return True if any variable indicates a Claude Code session.

    Claude Code shows up as:
      - jobName='node', commandLine='claude ', processTitle='claude'
      - name='✳ Claude Code (claude)', autoName='✳ Claude Code'
      - Inside tmux: jobName='tmux' but name/autoName still contain 'Claude Code'
    """
    target = "claude"
    for key in ("commandLine", "processTitle", "name", "autoName", "jobName"):
        val = variables.get(key)
        if val and target in str(val).lower():
            return True
    return False


async def read_session_variables(session: iterm2.Session) -> dict:
    """Read all detection-relevant variables from a session."""
    keys = ["jobName", "commandLine", "processTitle", "name", "autoName", "path"]
    result = {}
    for key in keys:
        try:
            result[key] = await session.async_get_variable(key)
        except Exception:
            result[key] = None
    return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def find_window_and_tab_for_session(
    app: iterm2.App,
    session_id: str,
) -> Tuple[Optional[iterm2.Window], Optional[iterm2.Tab]]:
    """Find the window and tab containing a session by iterating the hierarchy.

    app.get_window_and_tab_for_session() fails when session IDs don't match
    the internal format, so we search manually.
    """
    for window in app.windows:
        for tab in window.tabs:
            for session in tab.sessions:
                if session.session_id == session_id:
                    return window, tab
    return None, None


# ---------------------------------------------------------------------------
# Window management
# ---------------------------------------------------------------------------

async def move_tab_to_claude_window(
    connection: iterm2.Connection,
    app: iterm2.App,
    session: iterm2.Session,
) -> None:
    """Move the tab containing *session* into the Claude group window.

    The entire operation is serialized via _window_lock to prevent races.
    We maintain our own _claude_tab_list rather than reading claude_window.tabs,
    because the app object's cached state is stale between rapid async_set_tabs calls.
    """
    global claude_window_id

    async with _window_lock:
        window, tab = find_window_and_tab_for_session(app, session.session_id)
        if window is None or tab is None:
            log(f"No window/tab for session {session.session_id}")
            return

        # Already in Claude window
        if claude_window_id and window.window_id == claude_window_id:
            return

        # User previously moved this tab out — respect that
        if tab.tab_id in moved_tab_ids:
            return

        # Ensure the Claude window exists
        if claude_window_id is not None:
            claude_window = app.get_window_by_id(claude_window_id)
            if claude_window is None:
                log(f"Claude window {claude_window_id} gone, creating new")
                claude_window_id = None
                _claude_tab_list.clear()
        else:
            claude_window = None

        if claude_window is None:
            log("Creating new Claude Sessions window...")
            claude_window = await iterm2.Window.async_create(connection)
            if claude_window is None:
                log("ERROR: Failed to create Claude Sessions window")
                return
            claude_window_id = claude_window.window_id
            _claude_tab_list.clear()
            log(f"Created Claude window: {claude_window_id}")

        # Build the new tab list from our own tracking
        new_tabs = _claude_tab_list + [tab]

        try:
            log(f"Setting Claude window tabs: {len(new_tabs)} tab(s) "
                f"(adding {tab.tab_id})")
            await claude_window.async_set_tabs(new_tabs)
        except Exception as exc:
            log(f"Failed to move tab {tab.tab_id}: {exc}")
            return

        _claude_tab_list.append(tab)
        moved_tab_ids.add(tab.tab_id)

        # Set a descriptive tab title
        try:
            working_dir = await session.async_get_variable("path") or ""
            dir_name = working_dir.rstrip("/").split("/")[-1] if working_dir else "unknown"
            await tab.async_set_title(f"Claude: {dir_name}")
        except Exception as exc:
            log(f"Failed to set tab title: {exc}")


# ---------------------------------------------------------------------------
# Session tracking helpers
# ---------------------------------------------------------------------------

async def on_claude_detected(
    connection: iterm2.Connection,
    app: iterm2.App,
    session: iterm2.Session,
    variables: dict,
) -> None:
    """Called when a session is identified as running Claude Code."""
    session_id = session.session_id
    working_dir = variables.get("path") or ""
    session_name = variables.get("name") or ""

    if session_id in claude_sessions:
        info = claude_sessions[session_id]
        info.working_dir = working_dir
        info.session_name = session_name
        info.status = "active"
        return

    log(f"New Claude session detected: {session_id} "
        f"name={session_name!r} dir={working_dir!r}")

    window, tab = find_window_and_tab_for_session(app, session_id)
    if tab is None:
        log(f"  Could not find tab for session {session_id}")
        return

    claude_sessions[session_id] = ClaudeSessionInfo(
        session_id=session_id,
        tab_id=tab.tab_id,
        working_dir=working_dir,
        session_name=session_name,
        status="active",
    )

    await move_tab_to_claude_window(connection, app, session)


def on_claude_lost(session_id: str) -> None:
    """Called when a session stops running Claude Code."""
    if session_id in claude_sessions:
        if claude_sessions[session_id].status != "ended":
            log(f"Claude session ended: {session_id}")
            claude_sessions[session_id].status = "ended"


async def reevaluate_session(
    connection: iterm2.Connection,
    app: iterm2.App,
    session_id: str,
) -> None:
    """Re-check whether *session_id* is a Claude session and act accordingly."""
    session = app.get_session_by_id(session_id)
    if session is None:
        on_claude_lost(session_id)
        return

    variables = await read_session_variables(session)

    if is_claude_session(variables):
        await on_claude_detected(connection, app, session, variables)
    else:
        on_claude_lost(session_id)


# ---------------------------------------------------------------------------
# Per-session monitoring
# ---------------------------------------------------------------------------

async def monitor_session(
    connection: iterm2.Connection,
    app: iterm2.App,
    session_id: str,
) -> None:
    """Watch a single session for Claude Code activity."""
    session = app.get_session_by_id(session_id)
    if session is None:
        return

    # Check initial state
    try:
        variables = await read_session_variables(session)
        if is_claude_session(variables):
            log(f"Initial scan: Claude detected in {session_id} "
                f"name={variables.get('name')!r}")
            await on_claude_detected(connection, app, session, variables)
    except Exception as exc:
        log(f"Error in initial scan of {session_id}: {exc}")

    # Watch for changes to key variables
    async def watch_variable(var_name: str) -> None:
        try:
            async with iterm2.VariableMonitor(
                connection,
                iterm2.VariableScopes.SESSION,
                var_name,
                session_id,
            ) as mon:
                while True:
                    await mon.async_get()
                    await reevaluate_session(connection, app, session_id)
        except Exception as exc:
            log(f"VariableMonitor({var_name}) ended for {session_id}: {exc}")

    # Monitor all relevant variables concurrently
    await asyncio.gather(
        watch_variable("jobName"),
        watch_variable("commandLine"),
        watch_variable("name"),
        return_exceptions=True,
    )


# ---------------------------------------------------------------------------
# Termination handler
# ---------------------------------------------------------------------------

async def handle_terminations(connection: iterm2.Connection) -> None:
    """Clean up tracking state when sessions terminate."""
    async with iterm2.SessionTerminationMonitor(connection) as mon:
        while True:
            session_id = await mon.async_get()
            if session_id in claude_sessions:
                info = claude_sessions.pop(session_id)
                moved_tab_ids.discard(info.tab_id)
                _claude_tab_list[:] = [
                    t for t in _claude_tab_list if t.tab_id != info.tab_id
                ]
                log(f"Session terminated, removed from tracking: {session_id}")


# ---------------------------------------------------------------------------
# Status bar component
# ---------------------------------------------------------------------------

def build_popover_html() -> str:
    """Build an HTML string showing all tracked Claude sessions."""
    if not claude_sessions:
        return (
            '<html><body style="font-family:-apple-system,sans-serif;'
            "padding:16px;background:#1e1e1e;color:#d4d4d4;\">"
            "<h3 style=\"margin:0;color:#e0e0e0;\">No Claude Sessions</h3>"
            '<p style="color:#888;">No active Claude Code sessions detected.</p>'
            "</body></html>"
        )

    rows = ""
    for info in sorted(claude_sessions.values(), key=lambda s: s.status):
        status_color = "#4CAF50" if info.status == "active" else "#999"
        status_label = html_mod.escape(info.status)
        dir_display = (
            html_mod.escape(info.working_dir)
            if info.working_dir
            else "<em>unknown</em>"
        )
        name_display = (
            html_mod.escape(info.session_name)
            if info.session_name
            else info.session_id[:12]
        )
        rows += (
            "<tr>"
            f'<td style="padding:6px 8px;">'
            f'<span style="color:{status_color};">&#9679;</span> {status_label}</td>'
            f'<td style="padding:6px 8px;">{name_display}</td>'
            f'<td style="padding:6px 8px;font-family:monospace;font-size:12px;">'
            f"{dir_display}</td>"
            "</tr>"
        )

    return f"""<html>
<head><style>
body {{
    font-family: -apple-system, BlinkMacSystemFont, sans-serif;
    padding: 12px; margin: 0;
    background: #1e1e1e; color: #d4d4d4; font-size: 13px;
}}
h3 {{
    margin: 0 0 12px 0; color: #e0e0e0; font-size: 15px;
    border-bottom: 1px solid #333; padding-bottom: 8px;
}}
table {{ width: 100%; border-collapse: collapse; }}
th {{
    text-align: left; padding: 6px 8px; color: #888;
    font-weight: 500; font-size: 11px;
    text-transform: uppercase; letter-spacing: 0.5px;
}}
tr:hover {{ background: #2a2a2a; }}
</style></head>
<body>
<h3>Claude Sessions ({len(claude_sessions)})</h3>
<table>
<thead><tr><th>Status</th><th>Session</th><th>Directory</th></tr></thead>
<tbody>{rows}</tbody>
</table>
</body></html>"""


async def register_status_bar(
    connection: iterm2.Connection,
    app: iterm2.App,
) -> None:
    """Register the Claude Monitor status bar component."""
    component = iterm2.StatusBarComponent(
        short_description="Claude Monitor",
        detailed_description="Shows active Claude Code sessions. Click for details.",
        knobs=[],
        exemplar="Claude: 0",
        update_cadence=2.0,
        identifier="com.dzineer.claude-monitor",
    )

    @iterm2.RPC
    async def on_click(session_id):
        try:
            html_content = build_popover_html()
            await component.async_open_popover(
                session_id, html_content, iterm2.util.Size(450, 350)
            )
        except Exception as exc:
            log(f"Popover error: {exc}")

    @iterm2.StatusBarRPC
    async def coro(knobs):
        active = sum(1 for s in claude_sessions.values() if s.status == "active")
        total = len(claude_sessions)
        if total == 0:
            return "Claude: 0"
        if active == total:
            return f"Claude: {active}"
        return f"Claude: {active}/{total}"

    await component.async_register(connection, coro, onclick=on_click)
    log("Status bar component registered")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main(connection: iterm2.Connection) -> None:
    log("Starting ClaudeMonitor...")
    app = await iterm2.async_get_app(connection)
    log(f"Connected. Found {len(app.windows)} window(s)")

    # Set tab bar to the left side (value 2 = left, 0 = top, 1 = bottom)
    try:
        current_pos = await iterm2.async_get_preference(
            connection, iterm2.PreferenceKey.TAP_BAR_POSTIION
        )
        if current_pos != 2:
            await iterm2.async_set_preference(
                connection, iterm2.PreferenceKey.TAP_BAR_POSTIION, 2
            )
            log("Tab bar moved to left side")
        else:
            log("Tab bar already on left side")
    except Exception as exc:
        log(f"Could not set tab bar position: {exc}")

    # Set left tab bar width to something reasonable
    try:
        await iterm2.async_set_preference(
            connection, iterm2.PreferenceKey.LEFT_TAB_BAR_WIDTH, 220
        )
    except Exception:
        pass

    # Ensure tab bar is always visible (not hidden when only one tab)
    try:
        await iterm2.async_set_preference(
            connection, iterm2.PreferenceKey.HIDE_TAB_BAR_WHEN_ONLY_ONE_TAB, False
        )
    except Exception:
        pass

    # Count total sessions
    total_sessions = sum(
        len(tab.sessions)
        for w in app.windows
        for tab in w.tabs
    )
    log(f"Total sessions across all windows: {total_sessions}")

    # Register the status bar component
    await register_status_bar(connection, app)

    # Per-session monitoring coroutine
    async def per_session_monitor(session_id: str) -> None:
        try:
            await monitor_session(connection, app, session_id)
        except Exception as exc:
            log(f"monitor_session({session_id}) failed: {exc}")

    # Run session monitoring and termination handling concurrently
    log("Starting session monitors...")
    await asyncio.gather(
        iterm2.EachSessionOnceMonitor.async_foreach_session_create_task(
            app, per_session_monitor
        ),
        handle_terminations(connection),
        return_exceptions=True,
    )


log("Script loaded, calling iterm2.run_forever(main)")
iterm2.run_forever(main)
