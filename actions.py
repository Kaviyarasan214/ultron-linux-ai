"""Linux system control actions for ULTRON (stdlib-first, auto-detects tools)."""

from __future__ import annotations

import datetime
import os
import platform
import shlex
import shutil
import socket
import subprocess
import time
import urllib.parse
from pathlib import Path
from typing import Any

# Friendly app name -> likely Linux binary/desktop candidates.
APP_ALIASES: dict[str, list[str]] = {
    "chrome": ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"],
    "browser": ["google-chrome", "firefox", "chromium", "brave-browser"],
    "firefox": ["firefox"],
    "brave": ["brave-browser", "brave"],
    "vscode": ["code"],
    "code": ["code"],
    "terminal": ["gnome-terminal", "konsole", "xfce4-terminal", "kitty", "alacritty", "tilix", "xterm"],
    "files": ["nautilus", "dolphin", "thunar", "nemo", "pcmanfm"],
    "file manager": ["nautilus", "dolphin", "thunar", "nemo", "pcmanfm"],
    "calculator": ["gnome-calculator", "kcalc", "galculator", "xcalc"],
    "calc": ["gnome-calculator", "kcalc", "galculator", "xcalc"],
    "settings": ["gnome-control-center", "systemsettings", "xfce4-settings-manager"],
    "spotify": ["spotify"],
    "vlc": ["vlc"],
    "discord": ["discord"],
    "telegram": ["telegram-desktop", "telegram"],
    "gimp": ["gimp"],
    "obs": ["obs"],
    "libreoffice": ["libreoffice"],
    "editor": ["gedit", "gnome-text-editor", "kate", "mousepad", "code"],
    "notepad": ["gedit", "gnome-text-editor", "kate", "mousepad"],
    "camera": ["cheese", "snapshot"],
    "monitor": ["gnome-system-monitor", "ksysguard", "htop"],
}


def _which(*names: str) -> str | None:
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def _run(cmd: list[str], timeout: int = 15) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", f"Command timed out after {timeout}s"
    except FileNotFoundError:
        return 127, "", f"Tool not found: {cmd[0]}"
    except Exception as exc:
        return 1, "", str(exc)


def _read_cpu_sample() -> tuple[int, int]:
    try:
        parts = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0].split()
        vals = [int(x) for x in parts[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals)
        return idle, total
    except Exception:
        return 0, 0


def get_system_stats() -> dict[str, Any]:
    """Read live Linux telemetry without requiring psutil."""
    # CPU percentage (quick 120ms delta)
    idle1, total1 = _read_cpu_sample()
    time.sleep(0.12)
    idle2, total2 = _read_cpu_sample()
    cpu_pct = 0.0
    if total2 > total1:
        cpu_pct = round((1.0 - (idle2 - idle1) / (total2 - total1)) * 100.0, 1)

    # RAM
    ram_total_mb = ram_used_mb = 0.0
    ram_pct = 0.0
    try:
        meminfo: dict[str, int] = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            key, rest = line.split(":", 1)
            meminfo[key] = int(rest.strip().split()[0])  # kB
        total_kb = meminfo.get("MemTotal", 0)
        avail_kb = meminfo.get("MemAvailable", meminfo.get("MemFree", 0))
        used_kb = max(total_kb - avail_kb, 0)
        ram_total_mb = round(total_kb / 1024, 1)
        ram_used_mb = round(used_kb / 1024, 1)
        ram_pct = round((used_kb / total_kb) * 100.0, 1) if total_kb else 0.0
    except Exception:
        pass

    # Disk
    disk_usage = shutil.disk_usage("/")
    disk_total_gb = round(disk_usage.total / (1024**3), 1)
    disk_used_gb = round(disk_usage.used / (1024**3), 1)
    disk_free_gb = round(disk_usage.free / (1024**3), 1)
    disk_pct = round((disk_usage.used / disk_usage.total) * 100.0, 1)

    # Battery
    battery_pct: int | None = None
    battery_status = "AC / Desktop"
    ps_dir = Path("/sys/class/power_supply")
    if ps_dir.is_dir():
        for entry in sorted(ps_dir.iterdir()):
            if entry.name.startswith("BAT"):
                cap = entry / "capacity"
                stat = entry / "status"
                if cap.is_file():
                    try:
                        battery_pct = int(cap.read_text(encoding="utf-8").strip())
                    except ValueError:
                        pass
                if stat.is_file():
                    battery_status = stat.read_text(encoding="utf-8").strip()
                break

    # Uptime
    uptime_str = "unknown"
    try:
        secs = int(float(Path("/proc/uptime").read_text(encoding="utf-8").split()[0]))
        h, rem = divmod(secs, 3600)
        m, _ = divmod(rem, 60)
        uptime_str = f"{h}h {m}m"
    except Exception:
        pass

    # Local IP
    local_ip = "offline"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
    except Exception:
        try:
            local_ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            pass

    return {
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "cpu_pct": cpu_pct,
        "ram_pct": ram_pct,
        "ram_used_mb": ram_used_mb,
        "ram_total_mb": ram_total_mb,
        "disk_pct": disk_pct,
        "disk_used_gb": disk_used_gb,
        "disk_free_gb": disk_free_gb,
        "disk_total_gb": disk_total_gb,
        "battery_pct": battery_pct,
        "battery_status": battery_status,
        "uptime": uptime_str,
        "ip": local_ip,
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def _open_app(name: str) -> dict[str, Any]:
    target = (name or "").strip().lower()
    if not target:
        return {"ok": False, "output": "App name kodunga."}

    candidates = APP_ALIASES.get(target, [target])
    for cmd_name in candidates:
        binary = shutil.which(cmd_name)
        if binary:
            subprocess.Popen(
                [binary],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return {"ok": True, "output": f"Launched {cmd_name}."}

    # Try opening as URL/file path if it looks like one
    if target.startswith(("http://", "https://")) or Path(target).expanduser().exists():
        return _open_url_or_path(target)

    # Try gtk-launch fallback
    if _which("gtk-launch"):
        rc, _, err = _run(["gtk-launch", target])
        if rc == 0:
            return {"ok": True, "output": f"Launched {target} via gtk-launch."}
        return {"ok": False, "output": f"Could not find app '{name}'. ({err})"}

    return {"ok": False, "output": f"App '{name}' install aagala illa PATH-la illa."}


def _close_app(name: str) -> dict[str, Any]:
    target = (name or "").strip().lower()
    if not target:
        return {"ok": False, "output": "Close panna app name venum."}
    candidates = APP_ALIASES.get(target, [target])
    for proc_name in candidates:
        rc, _, _ = _run(["pkill", "-if", proc_name])
        if rc == 0:
            return {"ok": True, "output": f"Closed processes matching '{proc_name}'."}
    return {"ok": False, "output": f"'{name}' run aagura mathiri theriyala."}


def _open_url_or_path(target: str) -> dict[str, Any]:
    opener = _which("xdg-open")
    if not opener:
        return {"ok": False, "output": "xdg-open not installed."}
    path = Path(target).expanduser()
    resolved = str(path) if path.exists() else target
    if not resolved.startswith(("http://", "https://", "file://", "/")):
        if "." in resolved and " " not in resolved:
            resolved = f"https://{resolved}"
    subprocess.Popen(
        [opener, resolved],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return {"ok": True, "output": f"Opened {resolved}."}


def _web_search(query: str) -> dict[str, Any]:
    q = urllib.parse.quote_plus((query or "").strip())
    return _open_url_or_path(f"https://www.google.com/search?q={q}")


def _set_volume(level: int | None = None, delta: int | None = None, mute: bool | None = None) -> dict[str, Any]:
    if _which("wpctl"):
        if mute is not None:
            val = "1" if mute else "0"
            rc, out, err = _run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", val])
            return {"ok": rc == 0, "output": "Volume mute state updated." if rc == 0 else err or out}
        if level is not None:
            lvl = max(0, min(150, int(level)))
            rc, out, err = _run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{lvl}%"])
            return {"ok": rc == 0, "output": f"Volume set to {lvl}%." if rc == 0 else err or out}
        if delta is not None:
            sign = "+" if delta >= 0 else "-"
            rc, out, err = _run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{abs(int(delta))}%{sign}"])
            return {"ok": rc == 0, "output": f"Volume adjusted by {delta:+d}%." if rc == 0 else err or out}

    if _which("pactl"):
        if mute is not None:
            val = "1" if mute else "0"
            rc, _, err = _run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", val])
            return {"ok": rc == 0, "output": "Volume mute state updated." if rc == 0 else err}
        if level is not None:
            lvl = max(0, min(150, int(level)))
            rc, _, err = _run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{lvl}%"])
            return {"ok": rc == 0, "output": f"Volume set to {lvl}%." if rc == 0 else err}
        if delta is not None:
            rc, _, err = _run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{int(delta):+d}%"])
            return {"ok": rc == 0, "output": f"Volume adjusted by {delta:+d}%." if rc == 0 else err}

    if _which("amixer"):
        if mute is not None:
            val = "mute" if mute else "unmute"
            rc, _, err = _run(["amixer", "sset", "Master", val])
            return {"ok": rc == 0, "output": f"Volume {val}d." if rc == 0 else err}
        if level is not None:
            lvl = max(0, min(100, int(level)))
            rc, _, err = _run(["amixer", "sset", "Master", f"{lvl}%"])
            return {"ok": rc == 0, "output": f"Volume set to {lvl}%." if rc == 0 else err}
        if delta is not None:
            sign = "+" if delta >= 0 else "-"
            rc, _, err = _run(["amixer", "sset", "Master", f"{abs(int(delta))}%{sign}"])
            return {"ok": rc == 0, "output": f"Volume adjusted by {delta:+d}%." if rc == 0 else err}

    return {"ok": False, "output": "Audio tool (wpctl / pactl / amixer) kandupidikka mudiyala."}


def _set_brightness(level: int | None = None, delta: int | None = None) -> dict[str, Any]:
    if _which("brightnessctl"):
        if level is not None:
            lvl = max(5, min(100, int(level)))
            rc, _, err = _run(["brightnessctl", "set", f"{lvl}%"])
            return {"ok": rc == 0, "output": f"Brightness set to {lvl}%." if rc == 0 else err}
        if delta is not None:
            val = f"+{abs(int(delta))}%" if delta >= 0 else f"{abs(int(delta))}%-"
            rc, _, err = _run(["brightnessctl", "set", val])
            return {"ok": rc == 0, "output": f"Brightness adjusted by {delta:+d}%." if rc == 0 else err}

    if _which("xbacklight"):
        if level is not None:
            lvl = max(5, min(100, int(level)))
            rc, _, err = _run(["xbacklight", "-set", str(lvl)])
            return {"ok": rc == 0, "output": f"Brightness set to {lvl}%." if rc == 0 else err}
        if delta is not None:
            flag = "-inc" if delta >= 0 else "-dec"
            rc, _, err = _run(["xbacklight", flag, str(abs(int(delta)))])
            return {"ok": rc == 0, "output": f"Brightness adjusted by {delta:+d}%." if rc == 0 else err}

    return {"ok": False, "output": "Brightness tool (brightnessctl / xbacklight) install pannunga."}


def _media_control(command: str) -> dict[str, Any]:
    if not _which("playerctl"):
        return {"ok": False, "output": "Media control-ku `playerctl` install pannunga."}
    mapping = {
        "play": "play",
        "pause": "pause",
        "toggle": "play-pause",
        "next": "next",
        "previous": "previous",
        "prev": "previous",
        "stop": "stop",
    }
    act = mapping.get(command.lower(), "play-pause")
    rc, out, err = _run(["playerctl", act])
    return {"ok": rc == 0, "output": f"Media: {act}" if rc == 0 else (err or out or "No active player")}


def _take_screenshot() -> dict[str, Any]:
    pictures = Path.home() / "Pictures" / "Ultron"
    pictures.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_file = pictures / f"ultron_{ts}.png"

    if os.getenv("WAYLAND_DISPLAY") and _which("grim"):
        rc, _, err = _run(["grim", str(out_file)])
    elif _which("gnome-screenshot"):
        rc, _, err = _run(["gnome-screenshot", "-f", str(out_file)])
    elif _which("scrot"):
        rc, _, err = _run(["scrot", str(out_file)])
    elif _which("import"):
        rc, _, err = _run(["import", "-window", "root", str(out_file)])
    else:
        return {"ok": False, "output": "Screenshot tool (gnome-screenshot / grim / scrot) install pannunga."}

    return {"ok": rc == 0, "output": f"Screenshot saved: {out_file}" if rc == 0 else err}


def _wifi_toggle(enabled: bool) -> dict[str, Any]:
    if _which("nmcli"):
        state = "on" if enabled else "off"
        rc, _, err = _run(["nmcli", "radio", "wifi", state])
        return {"ok": rc == 0, "output": f"Wi-Fi turned {state}." if rc == 0 else err}
    return {"ok": False, "output": "nmcli (NetworkManager) not found."}


def _lock_screen() -> dict[str, Any]:
    for cmd in (
        ["loginctl", "lock-session"],
        ["gnome-screensaver-command", "-l"],
        ["xdg-screensaver", "lock"],
    ):
        if _which(cmd[0]):
            rc, _, err = _run(cmd)
            if rc == 0:
                return {"ok": True, "output": "Screen locked."}
            return {"ok": False, "output": err}
    return {"ok": False, "output": "Screen lock tool not found."}


def _find_files(query: str, folder: str = "~", limit: int = 15) -> dict[str, Any]:
    root = Path(folder).expanduser()
    if not root.exists():
        return {"ok": False, "output": f"Folder not found: {root}"}
    q = (query or "").strip().lower()
    matches: list[str] = []
    skip_dirs = {".git", "node_modules", ".cache", "__pycache__", ".venv", "venv"}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs and not d.startswith(".")]
        for fname in filenames:
            if not q or q in fname.lower():
                matches.append(str(Path(dirpath) / fname))
                if len(matches) >= limit:
                    break
        if len(matches) >= limit:
            break
    if not matches:
        return {"ok": True, "output": f"'{query}' match aagura file ethuvum kidaikala."}
    return {"ok": True, "output": "\n".join(matches)}


def _list_files(folder: str = ".") -> dict[str, Any]:
    path = Path(folder).expanduser()
    if not path.exists():
        return {"ok": False, "output": f"Path not found: {path}"}
    entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:40]
    lines = [f"{'[DIR] ' if e.is_dir() else '      '}{e.name}" for e in entries]
    return {"ok": True, "output": "\n".join(lines) if lines else "(empty folder)"}


def _clipboard_set(text: str) -> dict[str, Any]:
    for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
        if _which(cmd[0]):
            proc = subprocess.run(cmd, input=text, text=True, capture_output=True, check=False)
            return {"ok": proc.returncode == 0, "output": "Copied to clipboard." if proc.returncode == 0 else proc.stderr}
    return {"ok": False, "output": "Clipboard tool (wl-copy / xclip / xsel) not found."}


def _run_shell(command: str, timeout: int = 30) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            ["bash", "-lc", command],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        output = proc.stdout.strip()
        err = proc.stderr.strip()
        combined = output
        if err:
            combined = f"{output}\n{err}".strip()
        if not combined:
            combined = f"(completed with exit code {proc.returncode})"
        # Keep output manageable for terminal / HUD / TTS
        if len(combined) > 3500:
            combined = combined[:3500] + "\n... (output truncated)"
        return {"ok": proc.returncode == 0, "exit_code": proc.returncode, "output": combined}
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": f"Command timed out after {timeout}s."}
    except Exception as exc:
        return {"ok": False, "output": str(exc)}


def _power_action(kind: str) -> dict[str, Any]:
    cmd_map = {
        "shutdown": ["systemctl", "poweroff"],
        "reboot": ["systemctl", "reboot"],
        "suspend": ["systemctl", "suspend"],
    }
    cmd = cmd_map[kind]
    rc, out, err = _run(cmd)
    return {"ok": rc == 0, "output": f"System {kind} initiated." if rc == 0 else (err or out)}


def execute_action(action: str, params: dict[str, Any], timeout: int = 30, allow_shell: bool = True) -> dict[str, Any]:
    """Dispatch a structured ULTRON action to the Linux host."""
    a = (action or "reply").strip().lower()

    if a == "reply":
        return {"ok": True, "output": ""}
    if a == "system_stats":
        stats = get_system_stats()
        batt = f"{stats['battery_pct']}% ({stats['battery_status']})" if stats["battery_pct"] is not None else stats["battery_status"]
        summary = (
            f"Host: {stats['hostname']} | OS: {stats['os']}\n"
            f"CPU: {stats['cpu_pct']}% | RAM: {stats['ram_used_mb']}/{stats['ram_total_mb']} MB ({stats['ram_pct']}%)\n"
            f"Disk: {stats['disk_used_gb']}/{stats['disk_total_gb']} GB ({stats['disk_pct']}%, {stats['disk_free_gb']} GB free)\n"
            f"Battery: {batt} | Uptime: {stats['uptime']} | IP: {stats['ip']}"
        )
        return {"ok": True, "output": summary, "stats": stats}
    if a == "open_app":
        return _open_app(str(params.get("name", "")))
    if a == "close_app":
        return _close_app(str(params.get("name", "")))
    if a == "open_url":
        return _open_url_or_path(str(params.get("url", params.get("path", ""))))
    if a == "web_search":
        return _web_search(str(params.get("query", "")))
    if a == "set_volume":
        level = params.get("level")
        delta = params.get("delta")
        mute = params.get("mute")
        return _set_volume(
            level=int(level) if level is not None else None,
            delta=int(delta) if delta is not None else None,
            mute=bool(mute) if mute is not None else None,
        )
    if a == "set_brightness":
        level = params.get("level")
        delta = params.get("delta")
        return _set_brightness(
            level=int(level) if level is not None else None,
            delta=int(delta) if delta is not None else None,
        )
    if a == "media":
        return _media_control(str(params.get("command", "toggle")))
    if a == "screenshot":
        return _take_screenshot()
    if a == "wifi":
        return _wifi_toggle(bool(params.get("enabled", True)))
    if a == "lock_screen":
        return _lock_screen()
    if a == "find_files":
        return _find_files(str(params.get("query", "")), str(params.get("folder", "~")))
    if a == "list_files":
        return _list_files(str(params.get("folder", ".")))
    if a == "clipboard_set":
        return _clipboard_set(str(params.get("text", "")))
    if a == "get_time":
        now = datetime.datetime.now().strftime("%A, %d %B %Y — %I:%M:%S %p")
        return {"ok": True, "output": now}
    if a == "power_shutdown":
        return _power_action("shutdown")
    if a == "power_reboot":
        return _power_action("reboot")
    if a == "power_suspend":
        return _power_action("suspend")
    if a == "run_shell":
        if not allow_shell:
            return {"ok": False, "output": "Shell execution disabled in config (ULTRON_ALLOW_SHELL=false)."}
        return _run_shell(str(params.get("command", "")), timeout=timeout)

    return {"ok": False, "output": f"Unknown action: {shlex.quote(a)}"}
