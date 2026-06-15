#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#  Chess Vision AI - Linux / macOS Installer
# ═══════════════════════════════════════════════════════════════════
set -e

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
ok()   { echo -e "${GREEN}✔ $1${NC}"; }
warn() { echo -e "${YELLOW}⚠ $1${NC}"; }
err()  { echo -e "${RED}✘ $1${NC}"; }

echo ""
echo "╔═══════════════════════════════════════╗"
echo "║      Chess Vision AI - Instalador     ║"
echo "╚═══════════════════════════════════════╝"
echo ""

# ── Detect OS ───────────────────────────────────────────────────────
OS="$(uname -s)"

# ── Python check ────────────────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
  err "Python 3 no encontrado. Instálalo desde https://python.org"
  exit 1
fi
PYTHON=python3
ok "Python: $($PYTHON --version)"

# ── Virtual environment ──────────────────────────────────────────────
if [ ! -d ".venv" ]; then
  echo "Creando entorno virtual (.venv)…"
  $PYTHON -m venv .venv
fi

# Activate
source .venv/bin/activate
ok "Entorno virtual activado"

# ── Upgrade pip ──────────────────────────────────────────────────────
echo "Actualizando pip…"
pip install --upgrade pip setuptools wheel --quiet

# ── System deps (Linux) ──────────────────────────────────────────────
if [ "$OS" = "Linux" ]; then
  if command -v apt-get &>/dev/null; then
    echo "Instalando dependencias del sistema…"
    sudo apt-get update -qq
    sudo apt-get install -y -qq \
      stockfish \
      python3-dev \
      libgl1-mesa-glx \
      libglib2.0-0 \
      libespeak1 \
      espeak \
      2>/dev/null || warn "Algunas dependencias del sistema pueden faltar"
    ok "Dependencias del sistema instaladas"
  fi
fi

# ── macOS deps ───────────────────────────────────────────────────────
if [ "$OS" = "Darwin" ]; then
  if command -v brew &>/dev/null; then
    echo "Instalando dependencias con Homebrew…"
    brew install stockfish 2>/dev/null || warn "Instala Stockfish manualmente"
  else
    warn "Homebrew no encontrado. Instala Stockfish desde: https://stockfishchess.org"
  fi
fi

# ── Python packages ──────────────────────────────────────────────────
echo "Instalando paquetes Python…"
pip install flask flask-socketio eventlet --quiet
pip install "opencv-python>=4.9.0" numpy Pillow --quiet

# Chess package — try 1.9.4 wheel first (avoids Rust build)
pip install "chess==1.9.4" --quiet 2>/dev/null || \
  pip install chess --prefer-binary --quiet 2>/dev/null || \
  pip install chess --no-build-isolation --quiet || \
  { err "No se pudo instalar el paquete chess. Intenta: pip install chess==1.9.4"; exit 1; }

# pyttsx3 (TTS) - optional
pip install pyttsx3 --quiet 2>/dev/null || warn "pyttsx3 no instalado — sin voz"

ok "Paquetes Python instalados"

# ── Verify Stockfish ─────────────────────────────────────────────────
STOCKFISH_PATH=""
for candidate in \
    "/usr/games/stockfish" \
    "/usr/bin/stockfish" \
    "/usr/local/bin/stockfish" \
    "/opt/homebrew/bin/stockfish"; do
  if [ -f "$candidate" ]; then
    STOCKFISH_PATH="$candidate"
    break
  fi
done

if [ -n "$STOCKFISH_PATH" ]; then
  ok "Stockfish encontrado: $STOCKFISH_PATH"
else
  warn "Stockfish NO encontrado. Sin él no habrá análisis de IA."
  echo ""
  echo "  Linux:  sudo apt install stockfish"
  echo "  macOS:  brew install stockfish"
  echo "  Manual: https://stockfishchess.org/download/"
  echo "  Luego:  export STOCKFISH_PATH=/ruta/a/stockfish"
fi

# ── YOLO info ────────────────────────────────────────────────────────
echo ""
echo "── YOLO (opcional) ─────────────────────────────────────"
echo "  Para detección avanzada de piezas, descarga el modelo:"
echo "  https://universe.roboflow.com/chess-project/chess-pieces-detector"
echo "  Guárdalo como: models/chess_pieces.pt"
echo "  Y ejecuta: pip install ultralytics"
echo "────────────────────────────────────────────────────────"

# ── Done ─────────────────────────────────────────────────────────────
echo ""
echo "╔═══════════════════════════════════════════════════════════╗"
echo "║  ✅  Instalación completa                                ║"
echo "║                                                           ║"
echo "║  Para iniciar:                                            ║"
echo "║    source .venv/bin/activate                              ║"
echo "║    python app.py                                          ║"
echo "║                                                           ║"
echo "║  Luego abre: http://localhost:5000                       ║"
echo "╚═══════════════════════════════════════════════════════════╝"
