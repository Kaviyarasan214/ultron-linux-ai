"""Safety guardrails for ULTRON shell and system actions."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Patterns that should always be blocked to prevent irreversible system destruction.
_BLOCKED_PATTERNS: list[tuple[str, str]] = [
    (r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+(/|/\*|~|\$HOME)\s*($|[;&|])", "Attempted recursive delete of root or home directory."),
    (r"\brm\s+-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*\s+(/|/\*|~|\$HOME)\s*($|[;&|])", "Attempted recursive delete of root or home directory."),
    (r"\brm\s+.*--no-preserve-root", "Attempted --no-preserve-root deletion."),
    (r":\s*\(\s*\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:", "Fork bomb detected."),
    (r"\bmkfs(\.[a-z0-9]+)?\b", "Disk formatting command blocked."),
    (r"\bdd\b.*\bof=/dev/(sd|nvme|hd|mmcblk)", "Direct raw write to disk device blocked."),
    (r">\s*/dev/(sd|nvme|hd|mmcblk)", "Redirecting output directly to disk device blocked."),
    (r"\bchmod\s+-[a-zA-Z]*R[a-zA-Z]*\s+777\s+/(\s|$)", "Recursive chmod 777 on root blocked."),
    (r"\bchown\s+-[a-zA-Z]*R[a-zA-Z]*\s+.*\s+/(\s|$)", "Recursive chown on root blocked."),
    (r"\b(curl|wget)\b.*\|\s*(sudo\s+)?(sh|bash|zsh)\b", "Piping remote script directly into shell is blocked."),
]

# Patterns that are allowed only after explicit user confirmation.
_CONFIRM_PATTERNS: list[tuple[str, str]] = [
    (r"(^|[;&|]\s*)sudo\b", "Runs with administrator (sudo) privileges."),
    (r"\brm\s+", "Deletes files or folders."),
    (r"\b(shred|wipefs|fdisk|parted|gdisk)\b", "Modifies or wipes disk data."),
    (r"\b(shutdown|poweroff|reboot|halt|init\s+[06])\b", "Powers off or restarts the laptop."),
    (r"\bsystemctl\s+(poweroff|reboot|suspend|hibernate|stop|disable|mask)\b", "Changes power or system service state."),
    (r"\b(apt|apt-get|dnf|yum|pacman|snap|flatpak)\s+(remove|purge|uninstall|upgrade|dist-upgrade|autoremove)\b", "Modifies or removes installed packages."),
    (r"\bkill(all)?\b|\bpkill\b", "Terminates running processes."),
    (r"\b(chmod|chown)\b", "Changes file permissions or ownership."),
    (r"\bmv\s+.*\s+/dev/null", "Moves data to /dev/null."),
    (r"\bgit\s+(reset\s+--hard|clean\s+-[a-zA-Z]*f|push\s+--force|push\s+-f)\b", "Destructive git operation."),
    (r"\bcrontab\s+-r\b", "Removes scheduled cron jobs."),
    (r"\biptables\s+-F\b|\bufw\s+disable\b", "Disables or flushes firewall rules."),
]

_CONFIRM_ACTIONS = {
    "power_shutdown": "This will shut down your laptop.",
    "power_reboot": "This will restart your laptop.",
    "power_suspend": "This will put your laptop to sleep.",
    "close_app": "This will close/terminate the running application.",
    "delete_file": "This will delete a file or directory.",
}


@dataclass
class RiskAssessment:
    level: str  # "safe" | "confirm" | "blocked"
    reason: str = ""


def assess_shell_command(command: str) -> RiskAssessment:
    cmd = (command or "").strip()
    if not cmd:
        return RiskAssessment("blocked", "Empty shell command.")

    for pattern, reason in _BLOCKED_PATTERNS:
        if re.search(pattern, cmd, re.IGNORECASE):
            return RiskAssessment("blocked", reason)

    for pattern, reason in _CONFIRM_PATTERNS:
        if re.search(pattern, cmd, re.IGNORECASE):
            return RiskAssessment("confirm", reason)

    return RiskAssessment("safe", "")


def assess_action(action: str, params: dict) -> RiskAssessment:
    if action == "run_shell":
        return assess_shell_command(str(params.get("command", "")))
    if action in _CONFIRM_ACTIONS:
        target = params.get("name") or params.get("path") or ""
        reason = _CONFIRM_ACTIONS[action]
        if target:
            reason = f"{reason} (target: {target})"
        return RiskAssessment("confirm", reason)
    return RiskAssessment("safe", "")
