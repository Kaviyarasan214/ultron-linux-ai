"""Configuration loader for ULTRON Linux Assistant (zero external deps)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class UltronConfig:
    provider: str = "auto"  # auto | gemini | ollama | openai | offline
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    language: str = "tanglish"  # tanglish | tamil | english
    voice_enabled: bool = False
    tts_voice: str = "en-US-ChristopherNeural"
    tts_rate: str = "-6%"
    tts_pitch: str = "-12Hz"
    confirm_risky: bool = True
    allow_shell: bool = True
    command_timeout: int = 30
    hud_host: str = "127.0.0.1"
    hud_port: int = 8787
    assistant_name: str = "ULTRON"
    user_title: str = "Boss"

    def resolve_provider(self) -> str:
        if self.provider != "auto":
            return self.provider
        if self.gemini_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        return "offline"


def load_config() -> UltronConfig:
    _load_dotenv(BASE_DIR / ".env")
    return UltronConfig(
        provider=os.getenv("ULTRON_PROVIDER", "auto").strip().lower(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        ollama_url=os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.2").strip(),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
        language=os.getenv("ULTRON_LANG", "tanglish").strip().lower(),
        voice_enabled=os.getenv("ULTRON_VOICE", "false").lower() in {"1", "true", "yes"},
        tts_voice=os.getenv("ULTRON_TTS_VOICE", "en-US-ChristopherNeural").strip(),
        tts_rate=os.getenv("ULTRON_TTS_RATE", "-6%").strip(),
        tts_pitch=os.getenv("ULTRON_TTS_PITCH", "-12Hz").strip(),
        confirm_risky=os.getenv("ULTRON_CONFIRM_RISKY", "true").lower() not in {"0", "false", "no"},
        allow_shell=os.getenv("ULTRON_ALLOW_SHELL", "true").lower() not in {"0", "false", "no"},
        command_timeout=int(os.getenv("ULTRON_TIMEOUT", "30")),
        hud_host=os.getenv("ULTRON_HUD_HOST", "127.0.0.1").strip(),
        hud_port=int(os.getenv("ULTRON_HUD_PORT", "8787")),
        assistant_name=os.getenv("ULTRON_NAME", "ULTRON").strip(),
        user_title=os.getenv("ULTRON_USER_TITLE", "Boss").strip(),
    )
