"""Optional Voice I/O module for ULTRON (TTS + STT with safe fallbacks)."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import tempfile
from pathlib import Path

from config import UltronConfig


class UltronVoice:
    def __init__(self, config: UltronConfig) -> None:
        self.config = config
        self._edge_tts = None
        self._sr = None
        self._whisper_model = None

        try:
            import edge_tts  # type: ignore

            self._edge_tts = edge_tts
        except ImportError:
            pass

        try:
            import speech_recognition as sr  # type: ignore

            self._sr = sr
        except ImportError:
            pass

    def tts_available(self) -> bool:
        return bool(
            self._edge_tts
            or shutil.which("espeak-ng")
            or shutil.which("espeak")
            or shutil.which("spd-say")
        )

    def stt_available(self) -> bool:
        return self._sr is not None

    def speak(self, text: str) -> None:
        """Speak text aloud using deep Ultron voice when edge-tts is available."""
        clean = (text or "").strip()
        if not clean:
            return

        # 1) High-quality neural voice via edge-tts
        if self._edge_tts is not None:
            player = None
            for candidate in (
                ["mpv", "--no-video", "--really-quiet"],
                ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"],
                ["mpg123", "-q"],
            ):
                if shutil.which(candidate[0]):
                    player = candidate
                    break
            if player:
                try:
                    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                        tmp_path = Path(tmp.name)

                    async def _synth() -> None:
                        comm = self._edge_tts.Communicate(
                            text=clean,
                            voice=self.config.tts_voice,
                            rate=self.config.tts_rate,
                            pitch=self.config.tts_pitch,
                        )
                        await comm.save(str(tmp_path))

                    asyncio.run(_synth())
                    subprocess.run([*player, str(tmp_path)], check=False)
                    tmp_path.unlink(missing_ok=True)
                    return
                except Exception:
                    pass

        # 2) Offline fallback via espeak-ng / espeak / spd-say
        for cmd in (
            ["espeak-ng", "-s", "155", "-p", "28", clean],
            ["espeak", "-s", "155", "-p", "28", clean],
            ["spd-say", "-r", "-10", "-p", "-25", clean],
        ):
            if shutil.which(cmd[0]):
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                return

    def listen(self, timeout: int = 7, phrase_limit: int = 12) -> str | None:
        """Record from microphone and transcribe (supports English & Indian English/Tanglish)."""
        if self._sr is None:
            return None

        sr = self._sr
        recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.4)
                audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_limit)
        except Exception:
            return None

        # Use Tamil-India or English-India recognition depending on language preference
        lang_code = "ta-IN" if self.config.language == "tamil" else "en-IN"
        try:
            return recognizer.recognize_google(audio, language=lang_code)
        except Exception:
            try:
                return recognizer.recognize_google(audio, language="en-US")
            except Exception:
                return None
