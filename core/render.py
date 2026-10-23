"""Plain-text rendering used by ``export_board``.

The export is intentionally dependency free: a fixed width ASCII layout that
is readable in any editor and shows the board header, a per status summary and
every task with its assignee.
"""

import textwrap

WIDTH = 80
_RULE = "=" * WIDTH
_THIN = "-" * WIDTH

__all__ = ["render_board"]


def _wrap(label: str, value: str, indent: int = 6) -> list:
    """Render ``label: value`` with the value wrapped and hanging indented."""
    prefix = " " * indent
    subsequent = " " * (indent + len(label) + 2)
    lines = textwrap.wrap(
        str(value), width=WIDTH - indent - len(label) - 2, subsequent_indent=subsequent
    ) or [""]
    return [f"{prefix}{label}: {lines[0].lstrip()}"] + lines[1:]


def _task_block(task: dict, user) -> list:
    lines = [f"  #{task['id']}  {task['title']}"]
    who = f"{user['id']} ({user['name']}" if user else f"{task['user_id']} (unknown"
    if user:
        who += f" - {user['display_name']}"
    who += ")"
    lines += _wrap("Assigned", who)
    lines += _wrap("Status", task["status"])
    lines += _wrap("Created", task["creation_time"])
    if task.get("description"):
        lines += _wrap("Details", task["description"])
    return lines


def render_board(board: dict, tasks: list, team: dict, users_by_id: dict, generated_at: str) -> str:
    counts = {status: 0 for status in ("OPEN", "IN_PROGRESS", "COMPLETE")}
    for task in tasks:
        counts[task["status"]] = counts.get(task["status"], 0) + 1

    out = [_RULE, " " * 24 + "BOARD EXPORT", _RULE]
    out += _wrap("Board", f"{board['name']} (id: {board['id']})")
    if board.get("description"):
        out += _wrap("About", board["description"])
    admin = users_by_id.get(team.get("admin"))
    admin_txt = f"{admin['name']} ({admin['display_name']})" if admin else str(team.get("admin"))
    out += _wrap("Team", f"{team['name']} (id: {team['id']})")
    out += _wrap("Admin", admin_txt)
    out += _wrap("Status", board["status"])
    out += _wrap("Created", board["creation_time"])
    out += _wrap("Closed", board.get("end_time") or "-")
    out += _wrap(
        "Tasks",
        f"{len(tasks)} total   OPEN: {counts['OPEN']}   "
        f"IN_PROGRESS: {counts['IN_PROGRESS']}   COMPLETE: {counts['COMPLETE']}",
    )
    out.append("")

    for status in ("OPEN", "IN_PROGRESS", "COMPLETE"):
        section = [t for t in tasks if t["status"] == status]
        out.append(_THIN)
        out.append(f"  {status} ({len(section)})")
        out.append(_THIN)
        if not section:
            out.append("  (none)")
        for task in section:
            out += _task_block(task, users_by_id.get(task["user_id"]))
            out.append("")
    out.append(_RULE)
    out.append(f"  Generated at {generated_at} by the Factwise Team Project Planner")
    out.append(_RULE)
    return "\n".join(out) + "\n"
