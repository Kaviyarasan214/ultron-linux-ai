#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "=== ULTRON Linux Setup ==="

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

echo "Setting up Python virtual environment (.venv)..."
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip -q

echo "Installing optional voice packages (edge-tts, SpeechRecognition, pyaudio fallback)..."
pip install -q edge-tts SpeechRecognition || true

echo ""
echo "Tip: For full Linux hardware control + voice playback, install system tools:"
if command -v apt-get >/dev/null 2>&1; then
  echo "  sudo apt-get install -y playerctl brightnessctl gnome-screenshot xclip wl-clipboard espeak-ng mpv portaudio19-dev python3-pyaudio"
elif command -v dnf >/dev/null 2>&1; then
  echo "  sudo dnf install -y playerctl brightnessctl xclip wl-clipboard espeak-ng mpv portaudio-devel python3-pyaudio"
elif command -v pacman >/dev/null 2>&1; then
  echo "  sudo pacman -S playerctl brightnessctl grim xclip wl-clipboard espeak-ng mpv portaudio python-pyaudio"
fi

echo ""
echo "Done! Run ULTRON with:"
echo "  source .venv/bin/activate"
echo "  python3 ultron.py --hud     # Futuristic Web HUD"
echo "  python3 ultron.py --voice   # Voice mode"
echo "  python3 ultron.py           # Terminal chat"
