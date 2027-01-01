#!/usr/bin/env python3
"""ULTRON — Marvel-inspired natural language Linux AI assistant."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from actions import execute_action, get_system_stats
from brain import UltronBrain
from config import BASE_DIR, UltronConfig, load_config
from safety import assess_action
from voice import UltronVoice

RED = "\033[91m"
CYAN = "\033[96m"
YELLOW = "\033[93m"
GREEN = "\033[92m"
DIM = "\033[2m"
BOLD = "\033[1m"
RESET = "\033[0m"

BANNER = rf"""{RED}{BOLD}
  _   _ _   _____ ____   ___  _   _
 | | | | | |_   _|  _ \ / _ \| \ | |
 | | | | |   | | | |_) | | | |  \| |
 | |_| | |___| | |  _ <| |_| | |\  |
  \___/|_____|_| |_| \_\\___/|_| \_|
{RESET}{DIM}  Linux Full-Control AI Assistant  |  English · Tamil · Tanglish{RESET}
"""


class UltronCore:
    """Orchestrates understanding, safety confirmation, execution, and history."""

    def __init__(self, config: UltronConfig) -> None:
        self.config = config
        self.brain = UltronBrain(config)
        self.voice = UltronVoice(config)
        self.pending: dict[str, dict[str, Any]] = {}
        self.log: list[dict[str, Any]] = []

    def process(self, text: str, speak_reply: bool = False) -> dict[str, Any]:
        decision = self.brain.understand(text)
        risk = assess_action(decision.action, decision.params)

        if risk.level == "blocked":
            res = {
                "status": "blocked",
                "reply": f"Stop {self.config.user_title}! Safety block: {risk.reason}",
                "action": decision.action,
                "params": decision.params,
                "provider": decision.provider,
                "output": risk.reason,
                "ok": False,
            }
            self._record(text, res)
            if speak_reply:
                self.voice.speak(res["reply"])
            return res

        if risk.level == "confirm" and self.config.confirm_risky and decision.action != "reply":
            token = str(uuid.uuid4())[:8]
            self.pending[token] = {
                "user_text": text,
                "reply": decision.reply,
                "action": decision.action,
                "params": decision.params,
                "provider": decision.provider,
                "reason": risk.reason,
            }
            res = {
                "status": "needs_confirmation",
                "token": token,
                "reason": risk.reason,
                "reply": decision.reply,
                "action": decision.action,
                "params": decision.params,
                "provider": decision.provider,
                "ok": True,
            }
            if speak_reply:
                self.voice.speak(f"Confirmation venum {self.config.user_title}. {risk.reason}")
            return res

        exec_res = execute_action(
            decision.action,
            decision.params,
            timeout=self.config.command_timeout,
            allow_shell=self.config.allow_shell,
        )
        res = {
            "status": "done",
            "reply": decision.reply,
            "action": decision.action,
            "params": decision.params,
            "provider": decision.provider,
            "ok": exec_res.get("ok", True),
            "output": exec_res.get("output", ""),
        }
        if "stats" in exec_res:
            res["stats"] = exec_res["stats"]
        self._record(text, res)
        if speak_reply:
            self.voice.speak(res["reply"])
        return res

    def confirm(self, token: str, approved: bool, speak_reply: bool = False) -> dict[str, Any]:
        item = self.pending.pop(token, None)
        if not item:
            return {"status": "error", "ok": False, "reply": "Invalid or expired confirmation token."}
        if not approved:
            res = {
                "status": "cancelled",
                "ok": True,
                "reply": f"Cancelled, {self.config.user_title}.",
                "action": item["action"],
                "params": item["params"],
                "provider": item["provider"],
                "output": "User cancelled action.",
            }
            self._record(item["user_text"], res)
            if speak_reply:
                self.voice.speak(res["reply"])
            return res

        exec_res = execute_action(
            item["action"],
            item["params"],
            timeout=self.config.command_timeout,
            allow_shell=self.config.allow_shell,
        )
        res = {
            "status": "done",
            "ok": exec_res.get("ok", True),
            "reply": item["reply"] if exec_res.get("ok") else "Action failed.",
            "action": item["action"],
            "params": item["params"],
            "provider": item["provider"],
            "output": exec_res.get("output", ""),
        }
        self._record(item["user_text"], res)
        if speak_reply:
            self.voice.speak(res["reply"])
        return res

    def _record(self, user_text: str, result: dict[str, Any]) -> None:
        self.log.append(
            {
                "user": user_text,
                "reply": result.get("reply", ""),
                "action": result.get("action", ""),
                "status": result.get("status", ""),
                "ok": result.get("ok", True),
            }
        )
        self.log = self.log[-50:]


def _print_result(res: dict[str, Any]) -> None:
    status = res.get("status")
    color = RED if status == "blocked" else GREEN if res.get("ok") else YELLOW
    print(f"\n{RED}{BOLD}ULTRON>{RESET} {res.get('reply', '')}")
    action = res.get("action")
    if action and action != "reply":
        params_str = json.dumps(res.get("params", {}), ensure_ascii=False)
        print(f"{DIM}  [action: {action} {params_str} | brain: {res.get('provider')}]{RESET}")
    output = (res.get("output") or "").strip()
    if output:
        print(f"{color}{output}{RESET}")
    print()


def run_cli(core: UltronCore, voice_mode: bool = False) -> None:
    print(BANNER)
    provider = core.config.resolve_provider()
    print(f"{DIM}  Brain: {provider} | Voice out: {core.voice.tts_available()} | Mic STT: {core.voice.stt_available()}{RESET}")
    print(f"{DIM}  Type 'exit' to quit | 'stats' for live telemetry | 'run: <cmd>' for direct bash{RESET}\n")

    speak = voice_mode or core.config.voice_enabled
    if speak:
        core.voice.speak(f"ULTRON online. Vanakkam {core.config.user_title}.")

    if voice_mode and not core.voice.stt_available():
        print(f"{YELLOW}Note: SpeechRecognition not installed — using keyboard input with voice output.{RESET}")
        print(f"{DIM}Run ./install.sh to enable microphone listening.{RESET}\n")

    while True:
        try:
            if voice_mode and core.voice.stt_available():
                prompt_flag = input(f"{CYAN}[Enter = Speak | or type command]{RESET} > ").strip()
                if prompt_flag:
                    user_text = prompt_flag
                else:
                    print(f"{RED}● Listening...{RESET}")
                    heard = core.voice.listen()
                    if not heard:
                        print(f"{DIM}  (Didn't catch that, try again){RESET}")
                        continue
                    print(f"{CYAN}YOU (voice)>{RESET} {heard}")
                    user_text = heard
            else:
                user_text = input(f"{CYAN}{BOLD}YOU>{RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print(f"\n{RED}ULTRON shutting down. Bye {core.config.user_title}!{RESET}")
            break

        if not user_text:
            continue
        if user_text.lower() in {"exit", "quit", "bye"}:
            print(f"{RED}ULTRON going offline. Bye {core.config.user_title}!{RESET}")
            break

        res = core.process(user_text, speak_reply=speak)
        if res["status"] == "needs_confirmation":
            print(f"\n{YELLOW}{BOLD}⚠ CONFIRMATION REQUIRED{RESET}")
            print(f"  Reason : {res['reason']}")
            print(f"  Action : {res['action']} {json.dumps(res['params'], ensure_ascii=False)}")
            ans = input(f"{YELLOW}  Proceed? [y/N]: {RESET}").strip().lower()
            confirmed = core.confirm(res["token"], approved=ans in {"y", "yes", "ok", "haan", "aam"}, speak_reply=speak)
            _print_result(confirmed)
        else:
            _print_result(res)


def make_hud_handler(core: UltronCore, hud_html: bytes):
    class HudHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, payload: dict[str, Any], code: int = 200) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            body = self.rfile.read(length).decode("utf-8")
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                return {}

        def do_GET(self) -> None:  # noqa: N802
            if self.path in {"/", "/index.html", "/hud"}:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(hud_html)))
                self.end_headers()
                self.wfile.write(hud_html)
                return
            if self.path == "/api/stats":
                self._send_json(get_system_stats())
                return
            if self.path == "/api/config":
                self._send_json(
                    {
                        "name": core.config.assistant_name,
                        "provider": core.config.resolve_provider(),
                        "language": core.config.language,
                        "confirm_risky": core.config.confirm_risky,
                        "tts_available": core.voice.tts_available(),
                        "stt_available": core.voice.stt_available(),
                    }
                )
                return
            if self.path == "/api/history":
                self._send_json({"history": core.log})
                return
            self._send_json({"error": "Not found"}, 404)

        def do_POST(self) -> None:  # noqa: N802
            data = self._read_json()
            if self.path == "/api/chat":
                text = str(data.get("text", "")).strip()
                speak = bool(data.get("speak", False))
                res = core.process(text, speak_reply=speak)
                self._send_json(res)
                return
            if self.path == "/api/confirm":
                token = str(data.get("token", ""))
                approved = bool(data.get("approved", False))
                speak = bool(data.get("speak", False))
                res = core.confirm(token, approved=approved, speak_reply=speak)
                self._send_json(res)
                return
            self._send_json({"error": "Not found"}, 404)

    return HudHandler


def run_hud(core: UltronCore, open_browser: bool = True) -> None:
    hud_path = BASE_DIR / "hud.html"
    if not hud_path.is_file():
        print(f"{RED}hud.html missing at {hud_path}{RESET}")
        sys.exit(1)

    hud_html = hud_path.read_bytes()
    host = core.config.hud_host
    port = core.config.hud_port
    server = ThreadingHTTPServer((host, port), make_hud_handler(core, hud_html))
    url = f"http://{host}:{port}"
    print(BANNER)
    print(f"{GREEN}{BOLD}  ULTRON HUD online -> {url}{RESET}")
    print(f"{DIM}  Brain: {core.config.resolve_provider()} | Press Ctrl+C to stop.{RESET}\n")
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\n{RED}ULTRON HUD stopped.{RESET}")
    finally:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="ULTRON Linux Full-Control AI Assistant")
    parser.add_argument("-c", "--command", help="Run a single natural language command and exit")
    parser.add_argument("--voice", action="store_true", help="Enable voice output + microphone mode")
    parser.add_argument("--hud", action="store_true", help="Launch futuristic Ultron Web HUD")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser in HUD mode")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation in one-shot mode (use carefully)")
    args = parser.parse_args()

    config = load_config()
    core = UltronCore(config)

    if args.hud:
        run_hud(core, open_browser=not args.no_browser)
        return

    if args.command:
        res = core.process(args.command, speak_reply=args.voice or config.voice_enabled)
        if res["status"] == "needs_confirmation":
            if args.yes:
                res = core.confirm(res["token"], approved=True, speak_reply=args.voice or config.voice_enabled)
            else:
                print(f"{YELLOW}Confirmation required: {res['reason']}{RESET}")
                ans = input("Proceed? [y/N]: ").strip().lower()
                res = core.confirm(res["token"], approved=ans in {"y", "yes"}, speak_reply=args.voice or config.voice_enabled)
        _print_result(res)
        return

    run_cli(core, voice_mode=args.voice)


if __name__ == "__main__":
    main()
