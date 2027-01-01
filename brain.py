"""Natural Language Understanding brain for ULTRON (English, Tamil & Tanglish)."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from config import UltronConfig

SYSTEM_PROMPT = """You are ULTRON, an intelligent, witty, calm Linux desktop AI assistant inspired by Marvel (helpful and loyal to the user, NOT evil).
The user may speak in English, Tamil, or Tanglish (Tamil written in English letters).
Understand their intent naturally and respond in the user's preferred language ({language}). Address them casually as "{user_title}".

Return ONLY a single valid JSON object (no markdown fences, no extra text) with this exact schema:
{{
  "reply": "Short natural spoken response in {language}",
  "action": "<action_name>",
  "params": {{ ... }}
}}

Available actions:
- "reply": just answer/chat (no system action). params: {{}}
- "system_stats": show CPU, RAM, disk, battery, uptime, IP. params: {{}}
- "get_time": current date and time. params: {{}}
- "open_app": launch an app (chrome, firefox, vscode, terminal, files, calculator, settings, spotify, vlc, discord, telegram, etc.). params: {{"name": "app"}}
- "close_app": close a running app. params: {{"name": "app"}}
- "open_url": open a URL or local file/folder path. params: {{"url": "https://..."}}
- "web_search": Google search in browser. params: {{"query": "..."}}
- "set_volume": control volume. params: {{"level": 0-100}} OR {{"delta": +10 or -10}} OR {{"mute": true/false}}
- "set_brightness": control screen brightness. params: {{"level": 5-100}} OR {{"delta": +10 or -10}}
- "media": play/pause/next/prev/stop media. params: {{"command": "toggle|play|pause|next|prev|stop"}}
- "screenshot": take a screenshot. params: {{}}
- "wifi": enable or disable Wi-Fi. params: {{"enabled": true/false}}
- "lock_screen": lock the laptop screen. params: {{}}
- "find_files": search files by name. params: {{"query": "...", "folder": "~"}}
- "list_files": list contents of a directory. params: {{"folder": "."}}
- "clipboard_set": copy text to clipboard. params: {{"text": "..."}}
- "power_suspend": sleep/suspend the laptop. params: {{}}
- "power_reboot": reboot the laptop. params: {{}}
- "power_shutdown": shut down the laptop. params: {{}}
- "run_shell": execute a Linux bash command for anything else (installing, checking logs, git, docker, processes, networking, creating folders/files, editing, etc.). params: {{"command": "bash command"}}

Rules:
- Prefer specific structured actions over run_shell when one fits.
- Never invent destructive commands like rm -rf /.
- Keep "reply" crisp (1-2 sentences) so it sounds great when spoken aloud.
- Resolve follow-up words like "athai", "that", "it", "same app", "konjam" using conversation history.
"""


@dataclass
class BrainDecision:
    reply: str
    action: str = "reply"
    params: dict[str, Any] = field(default_factory=dict)
    provider: str = "offline"


def _extract_json(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group(0))
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    return None


def _http_json_post(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int = 25) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class UltronBrain:
    def __init__(self, config: UltronConfig) -> None:
        self.config = config
        self.history: list[dict[str, str]] = []
        self.last_app: str = ""

    def _system_prompt(self) -> str:
        return SYSTEM_PROMPT.format(
            language=self.config.language,
            user_title=self.config.user_title,
        )

    def understand(self, user_text: str) -> BrainDecision:
        text = user_text.strip()
        if not text:
            return BrainDecision(reply=f"Enna {self.config.user_title}, edhuvum sollalaye?", provider="offline")

        provider = self.config.resolve_provider()
        decision: BrainDecision | None = None

        if provider == "gemini":
            decision = self._call_gemini(text)
        elif provider == "ollama":
            decision = self._call_ollama(text)
        elif provider == "openai":
            decision = self._call_openai(text)

        if decision is None:
            decision = self._offline_parse(text)

        if decision.action in {"open_app", "close_app"} and decision.params.get("name"):
            self.last_app = str(decision.params["name"])

        self.history.append({"role": "user", "content": text})
        self.history.append({"role": "assistant", "content": decision.reply})
        self.history = self.history[-16:]
        return decision

    def _call_gemini(self, text: str) -> BrainDecision | None:
        if not self.config.gemini_api_key:
            return None
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.config.gemini_model}:generateContent?key={self.config.gemini_api_key}"
        )
        contents = []
        for msg in self.history[-8:]:
            role = "user" if msg["role"] == "user" else "model"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})
        contents.append({"role": "user", "parts": [{"text": text}]})

        payload = {
            "systemInstruction": {"parts": [{"text": self._system_prompt()}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.25,
                "responseMimeType": "application/json",
            },
        }
        try:
            res = _http_json_post(url, payload, headers={})
            raw = res["candidates"][0]["content"]["parts"][0]["text"]
            parsed = _extract_json(raw)
            if parsed:
                return BrainDecision(
                    reply=str(parsed.get("reply", "Done.")),
                    action=str(parsed.get("action", "reply")),
                    params=dict(parsed.get("params") or {}),
                    provider=f"gemini:{self.config.gemini_model}",
                )
        except Exception:
            return None
        return None

    def _call_ollama(self, text: str) -> BrainDecision | None:
        url = f"{self.config.ollama_url}/api/chat"
        messages = [{"role": "system", "content": self._system_prompt()}]
        messages.extend(self.history[-8:])
        messages.append({"role": "user", "content": text})
        payload = {
            "model": self.config.ollama_model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.2},
        }
        try:
            res = _http_json_post(url, payload, headers={}, timeout=40)
            raw = res["message"]["content"]
            parsed = _extract_json(raw)
            if parsed:
                return BrainDecision(
                    reply=str(parsed.get("reply", "Done.")),
                    action=str(parsed.get("action", "reply")),
                    params=dict(parsed.get("params") or {}),
                    provider=f"ollama:{self.config.ollama_model}",
                )
        except Exception:
            return None
        return None

    def _call_openai(self, text: str) -> BrainDecision | None:
        if not self.config.openai_api_key:
            return None
        url = f"{self.config.openai_base_url}/chat/completions"
        messages = [{"role": "system", "content": self._system_prompt()}]
        messages.extend(self.history[-8:])
        messages.append({"role": "user", "content": text})
        payload = {
            "model": self.config.openai_model,
            "messages": messages,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        try:
            res = _http_json_post(
                url,
                payload,
                headers={"Authorization": f"Bearer {self.config.openai_api_key}"},
            )
            raw = res["choices"][0]["message"]["content"]
            parsed = _extract_json(raw)
            if parsed:
                return BrainDecision(
                    reply=str(parsed.get("reply", "Done.")),
                    action=str(parsed.get("action", "reply")),
                    params=dict(parsed.get("params") or {}),
                    provider=f"openai:{self.config.openai_model}",
                )
        except Exception:
            return None
        return None

    def _offline_parse(self, text: str) -> BrainDecision:
        """Smart offline Tanglish + English command parser (works without any API key)."""
        low = text.lower().strip()
        boss = self.config.user_title

        # Direct shell escape: "run: ls -la" or "cmd: df -h" or "$ whoami"
        for prefix in ("run:", "cmd:", "shell:", "$"):
            if low.startswith(prefix):
                cmd = text[len(prefix) :].strip()
                return BrainDecision(
                    reply=f"Command execute pannuren, {boss}.",
                    action="run_shell",
                    params={"command": cmd},
                    provider="offline",
                )

        # Greetings / identity
        if re.search(r"\b(hi|hello|hey|vanakkam|ultron|wake up)\b", low) and len(low.split()) <= 4:
            return BrainDecision(
                reply=f"Vanakkam {boss}. ULTRON online. Enna panna sollureenga?",
                action="reply",
                provider="offline",
            )
        if re.search(r"\b(who are you|nee yaaru|un peru enna|what can you do)\b", low):
            return BrainDecision(
                reply=f"Naan ULTRON, unga Linux AI assistant {boss}. Apps, volume, brightness, files, screenshot, shell commands ellam control pannuven.",
                action="reply",
                provider="offline",
            )

        # Time & Date
        if re.search(r"\b(time|mani enna|date|today|enna naal)\b", low):
            return BrainDecision(reply="Ipothaiya neram idho.", action="get_time", provider="offline")

        # System stats / battery / ram / cpu / disk / ip
        if re.search(r"\b(battery|charge|cpu|ram|memory|disk|storage|status|stats|sysinfo|system info|uptime|ip address|ip enna)\b", low):
            return BrainDecision(reply=f"System status check pannuren, {boss}.", action="system_stats", provider="offline")

        # Screenshot
        if re.search(r"\b(screenshot|screen shot|capture screen|ss edu)\b", low):
            return BrainDecision(reply="Screenshot edukkuren.", action="screenshot", provider="offline")

        # Lock screen
        if re.search(r"\b(lock|lock screen|screen lock)\b", low):
            return BrainDecision(reply="Screen lock pannuren.", action="lock_screen", provider="offline")

        # Power actions
        if re.search(r"\b(shutdown|shut down|power off|poweroff|off pannu laptop|laptop off)\b", low):
            return BrainDecision(reply=f"Laptop shutdown panna confirmation venum, {boss}.", action="power_shutdown", provider="offline")
        if re.search(r"\b(reboot|restart)\b", low):
            return BrainDecision(reply=f"Laptop restart panna confirmation venum, {boss}.", action="power_reboot", provider="offline")
        if re.search(r"\b(suspend|sleep)\b", low):
            return BrainDecision(reply="Laptop sleep mode-ku poduren.", action="power_suspend", provider="offline")

        # Wi-Fi
        if "wifi" in low or "wi-fi" in low:
            if re.search(r"\b(off|disable|disconnect|stop|close|bandh|mudu)\b", low):
                return BrainDecision(reply="Wi-Fi off pannuren.", action="wifi", params={"enabled": False}, provider="offline")
            return BrainDecision(reply="Wi-Fi on pannuren.", action="wifi", params={"enabled": True}, provider="offline")

        # Volume
        if re.search(r"\b(volume|sound|audio|mute|unmute|satham)\b", low):
            if "unmute" in low:
                return BrainDecision(reply="Unmute panniten.", action="set_volume", params={"mute": False}, provider="offline")
            if "mute" in low:
                return BrainDecision(reply="Mute panniten.", action="set_volume", params={"mute": True}, provider="offline")
            num_match = re.search(r"(\d{1,3})", low)
            if num_match and not re.search(r"\b(up|down|ethu|increase|raise|kammi|kurai|lower)\b", low):
                return BrainDecision(
                    reply=f"Volume {num_match.group(1)}% vaikkuren.",
                    action="set_volume",
                    params={"level": int(num_match.group(1))},
                    provider="offline",
                )
            step = int(num_match.group(1)) if num_match else 10
            if re.search(r"\b(down|kammi|kurai|low|lower|decrease|less)\b", low):
                return BrainDecision(reply=f"Volume {step}% kammi pannuren.", action="set_volume", params={"delta": -step}, provider="offline")
            return BrainDecision(reply=f"Volume {step}% ethuren.", action="set_volume", params={"delta": step}, provider="offline")

        # Brightness
        if re.search(r"\b(brightness|bright|velicham|screen light)\b", low):
            num_match = re.search(r"(\d{1,3})", low)
            if num_match and not re.search(r"\b(up|down|ethu|increase|kammi|kurai|lower)\b", low):
                return BrainDecision(
                    reply=f"Brightness {num_match.group(1)}% vaikkuren.",
                    action="set_brightness",
                    params={"level": int(num_match.group(1))},
                    provider="offline",
                )
            step = int(num_match.group(1)) if num_match else 10
            if re.search(r"\b(down|kammi|kurai|dim|low|lower|decrease)\b", low):
                return BrainDecision(reply=f"Brightness {step}% kammi pannuren.", action="set_brightness", params={"delta": -step}, provider="offline")
            return BrainDecision(reply=f"Brightness {step}% ethuren.", action="set_brightness", params={"delta": step}, provider="offline")

        # Media
        if re.search(r"\b(next song|next track|skip)\b", low):
            return BrainDecision(reply="Next track poduren.", action="media", params={"command": "next"}, provider="offline")
        if re.search(r"\b(previous song|prev song|prev track|munnadi song)\b", low):
            return BrainDecision(reply="Previous track poduren.", action="media", params={"command": "prev"}, provider="offline")
        if re.search(r"\b(pause music|pause song|song pause|pause)\b", low):
            return BrainDecision(reply="Media pause pannuren.", action="media", params={"command": "pause"}, provider="offline")
        if re.search(r"\b(play music|resume music|resume song|play song|paatu podu)\b", low):
            return BrainDecision(reply="Media play pannuren.", action="media", params={"command": "play"}, provider="offline")

        # Websites shortcut
        sites = {
            "youtube": "https://www.youtube.com",
            "github": "https://github.com",
            "gmail": "https://mail.google.com",
            "whatsapp": "https://web.whatsapp.com",
            "chatgpt": "https://chatgpt.com",
            "google": "https://www.google.com",
        }
        for site, url in sites.items():
            if site in low and re.search(r"\b(open|launch|start|thirak|podu|go to)\b", low):
                return BrainDecision(reply=f"{site.title()} open pannuren.", action="open_url", params={"url": url}, provider="offline")

        # Web search
        search_match = re.search(r"(?:search|google|thedu)\s+(?:for\s+|pannu\s+)?(.+)", low)
        if search_match and "file" not in low:
            query = re.sub(r"\s+(nu|nu sollu|google la|la|search pannu|thedu|pannu)$", "", search_match.group(1)).strip()
            if query:
                return BrainDecision(reply=f"'{query}' Google-la search pannuren.", action="web_search", params={"query": query}, provider="offline")

        # File listing / search
        if re.search(r"\b(list files|files list|ls|show files|folder check)\b", low):
            return BrainDecision(reply="Current folder files list pannuren.", action="list_files", params={"folder": "."}, provider="offline")
        file_match = re.search(r"(?:find file|search file|file thedu|locate)\s+(.+)", low)
        if file_match:
            q = re.sub(r"\s+(thedu|pannu)$", "", file_match.group(1)).strip()
            return BrainDecision(reply=f"'{q}' file theduren.", action="find_files", params={"query": q, "folder": "~"}, provider="offline")

        # Close app (including follow-up "athai close pannu")
        if re.search(r"\b(close|kill|stop|quit|exit|mudu|bandh)\b", low):
            if re.search(r"\b(athai|it|that|same)\b", low) and self.last_app:
                return BrainDecision(reply=f"{self.last_app} close pannuren.", action="close_app", params={"name": self.last_app}, provider="offline")
            cleaned = re.sub(r"\b(close|kill|stop|quit|exit|mudu|bandh|pannu|panna|app|the|please)\b", "", low).strip()
            if cleaned:
                return BrainDecision(reply=f"{cleaned} close pannuren.", action="close_app", params={"name": cleaned}, provider="offline")

        # Open app
        if re.search(r"\b(open|launch|start|thirak)\b", low):
            cleaned = re.sub(r"\b(open|launch|start|thirak|pannu|panna|app|the|please|bro|ultron)\b", "", low).strip()
            if cleaned:
                return BrainDecision(reply=f"{cleaned} open pannuren, {boss}.", action="open_app", params={"name": cleaned}, provider="offline")

        # Helpful guidance if offline mode doesn't recognize a complex sentence
        return BrainDecision(
            reply=(
                f"Ippo offline mode-la irukken {boss}. "
                "Chrome open pannu / volume 60 / battery check / screenshot edu / `run: <cmd>` nu sollunga. "
                "Full natural AI understanding-ku `.env`-la `GEMINI_API_KEY` or `ULTRON_PROVIDER=ollama` set pannunga."
            ),
            action="reply",
            provider="offline",
        )
