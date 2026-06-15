@echo off
REM ═══════════════════════════════════════════════════════════════════
REM  Chess Vision AI - Windows Installer
REM ═══════════════════════════════════════════════════════════════════

echo.
echo ╔═══════════════════════════════════════╗
echo ║    Chess Vision AI - Instalador Win   ║
echo ╚═══════════════════════════════════════╝
echo.

where python >nul 2>&1 || (
  echo [ERROR] Python no encontrado. Descargalo desde https://python.org
  pause
  exit /b 1
)

echo [OK] Python encontrado.

REM Crear entorno virtual
if not exist .venv (
  echo Creando entorno virtual...
  python -m venv .venv
)

call .venv\Scripts\activate.bat

echo Actualizando pip...
pip install --upgrade pip setuptools wheel --quiet

echo Instalando dependencias...
pip install flask flask-socketio eventlet --quiet
pip install opencv-python numpy Pillow --quiet
pip install chess==1.9.4 --quiet
pip install pyttsx3 --quiet 2>nul

echo.
echo ╔═══════════════════════════════════════════════════════════╗
echo ║  IMPORTANTE - Stockfish para Windows:                    ║
echo ║                                                           ║
echo ║  1. Descarga desde: https://stockfishchess.org/download/ ║
echo ║  2. Extrae stockfish.exe a la carpeta 'engines\'         ║
echo ║  3. O establece la variable:                             ║
echo ║     set STOCKFISH_PATH=C:\ruta\a\stockfish.exe           ║
echo ╚═══════════════════════════════════════════════════════════╝
echo.
echo Para iniciar:
echo   .venv\Scripts\activate
echo   python app.py
echo.
echo Luego abre: http://localhost:5000
echo.
pause
