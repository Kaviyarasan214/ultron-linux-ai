# ULTRON — Linux Full-Control AI Assistant

Marvel movie style **ULTRON** assistant for your Linux laptop — understands **Tanglish, Tamil, and English**, speaks back, controls apps/system settings/files/bash, and comes with a futuristic **Web HUD** + safety guardrails.

## Features
- **Natural Understanding (Tanglish / Tamil / English):**
  - Supports **Gemini API**, **Ollama (100% local & free)**, **OpenAI/Groq-compatible APIs**, and a built-in **offline parser** (works with zero API key!).
- **Full Linux Control (`actions.py`):**
  - Open / close apps (`chrome`, `vscode`, `terminal`, `files`, `spotify`, `vlc`, etc.)
  - Volume (`wpctl` / `pactl` / `amixer`) & Brightness (`brightnessctl` / `xbacklight`)
  - Media (`playerctl`: play/pause/next/prev)
  - Screenshots (`grim` / `gnome-screenshot` / `scrot` / `import`)
  - Wi-Fi toggle (`nmcli`), Screen Lock (`loginctl` / `xdg-screensaver`), Power actions (sleep/reboot/shutdown)
  - File search & listing, Clipboard, Web search, URL opening
  - Live telemetry (CPU, RAM, Disk, Battery, Uptime, Local IP)
  - Arbitrary bash execution (`run_shell`) for anything else!
- **Safety Guardrails (`safety.py`):**
  - Dangerous commands (`rm -rf /`, `mkfs`, `dd` to raw disk, fork bombs) are **hard-blocked**.
  - Sensitive commands (`sudo`, `rm`, `reboot`, `shutdown`, `pkill`, package uninstall) **always ask confirmation** before running.
- **Voice Mode (`voice.py`):**
  - Deep Ultron-like neural voice via `edge-tts` (`en-US-ChristopherNeural` or Tamil `ta-IN-ValluvarNeural`), offline fallback to `espeak-ng`.
  - Mic listening via `SpeechRecognition` (or browser Web Speech API directly inside the HUD!).
- **Futuristic Web HUD (`hud.html`):**
  - Glowing animated crimson neural orb, live CPU/RAM/Disk/Battery gauges, quick Tanglish command chips, mic button, and confirmation modal.

## Quick Start (Linux)
```bash
cd ultron
chmod +x install.sh ultron.py
./install.sh          # optional (core works with Python 3.12 stdlib alone!)
```

### Pick your AI Brain (edit `.env`)
- **Best understanding (Gemini):**
  ```env
  ULTRON_PROVIDER=gemini
  GEMINI_API_KEY=your_api_key_here
  ```
- **100% Free & Offline (Ollama):**
  ```env
  ULTRON_PROVIDER=ollama
  OLLAMA_MODEL=llama3.2
  ```
- **No API key (Offline built-in parser):**
  Works automatically when no key is set!

### Run ULTRON
```bash
python3 ultron.py --hud       # Launch futuristic Web HUD at http://127.0.0.1:8787
python3 ultron.py --voice     # Voice-first terminal mode
python3 ultron.py             # Terminal chat mode
python3 ultron.py -c "battery evlo iruku"   # One-shot command
```

## Example Commands (Tanglish / English)
- `"chrome open pannu"` / `"vscode open pannu"`
- `"athai close pannu"` (closes the last opened app!)
- `"volume 70 vai"` / `"volume 10 ethu"` / `"sound kammi pannu"` / `"mute pannu"`
- `"brightness 60 vai"`
- `"battery evlo iruku"` / `"system status check pannu"`
- `"screenshot edu"`
- `"wifi off pannu"`
- `"youtube open pannu"` / `"search python tutorial"`
- `"file thedu resume"` / `"files list pannu"`
- `"next song podu"` / `"music pause pannu"`
- `"run: uname -a && df -h"` (direct bash command)
